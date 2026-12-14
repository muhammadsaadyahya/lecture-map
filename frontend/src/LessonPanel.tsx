import { useEffect, useMemo, useRef, useState, type ReactNode, type RefObject } from 'react'
import { clock, type Lesson, type LessonClip, type Playable } from './api'
import type { PlayerHandle } from './Player'

type Props = {
  lesson: Lesson
  player: RefObject<PlayerHandle | null>
  endedTick: number                      // App bumps this when the player reports "ended"
  setOverlay: (n: ReactNode | null) => void
  onExit: () => void
  onNow: (p: Playable) => void          // tell the page which clip is on screen (caption, notes, no idle card)
}

const CARD_MS = 3500
// each clip runs 10 s past its verified end, so the lecturer's sentence (or the code on screen) isn't cut off
const TAIL_S = 10

function Card({ clip, of, children }: { clip: LessonClip; of: number; children?: ReactNode }) {
  return (
    <div className="card">
      <p className="card-step">{clip.n} of {of}</p>
      <p className="card-title">{clip.card}</p>
      <p className="card-where">{clip.label}, {clock(clip.start)}–{clock(clip.end)}{clip.chapter ? `, “${clip.chapter}”` : ''}</p>
      {clip.why && <p className="card-why">{clip.why}</p>}
      {children}
    </div>
  )
}

/** Plays the lesson's clips back to back: a title card, then the clip up to its end time, then the next. */
export function LessonPanel({ lesson, player, endedTick, setOverlay, onExit, onNow }: Props) {
  const clips = useMemo(() => lesson.clips.map((c) => ({ ...c, end: c.end + TAIL_S })), [lesson.clips])
  const [idx, setIdx] = useState(-1)
  const [phase, setPhase] = useState<'ready' | 'card' | 'playing' | 'done'>('ready')
  const [within, setWithin] = useState(0)
  const timer = useRef<number | undefined>(undefined)
  const lastTick = useRef(endedTick)
  const advanced = useRef(-1)          // the clip index we already moved on from: never advance twice
  const startedAt = useRef(0)

  const total = clips.reduce((s, c) => s + (c.end - c.start), 0)

  function playClip(i: number) {
    window.clearTimeout(timer.current)
    const c = clips[i]
    setIdx(i)
    setWithin(0)
    if (!c.embeddable) {
      setPhase('card')
      setOverlay(
        <Card clip={c} of={clips.length}>
          <p className="card-why">This video can’t play here. <a href={c.youtube_url} target="_blank" rel="noreferrer">Open it on YouTube at {clock(c.start)}</a>, then come back for the next clip.</p>
        </Card>,
      )
      return
    }
    setOverlay(null)
    setPhase('playing')
    advanced.current = -1
    startedAt.current = Date.now()
    onNow({ video_id: c.video_id, video_no: c.video_no, title: c.title, start: c.start, youtube_url: c.youtube_url })
    player.current?.play(c.video_id, c.start, c.end)
  }

  function showCard(i: number) {
    window.clearTimeout(timer.current)
    player.current?.pause()
    setIdx(i)
    setWithin(0)
    setPhase('card')
    setOverlay(<Card clip={clips[i]} of={clips.length} />)
    timer.current = window.setTimeout(() => playClip(i), CARD_MS)
  }

  function finish() {
    window.clearTimeout(timer.current)
    setPhase('done')
    setOverlay(
      <div className="card">
        <p className="card-step">Lesson finished</p>
        <p className="card-title">{lesson.title}</p>
        <p className="card-why">{clips.length} clips, {Math.round(total / 60)} minutes. Pick any clip below to watch it again.</p>
      </div>,
    )
  }

  const next = () => (idx + 1 < clips.length ? showCard(idx + 1) : finish())

  // the clip is over: move on once, whichever signal comes first
  function clipEnded() {
    const cur = player.current?.current()
    if (phase !== 'playing' || advanced.current === idx || cur?.end !== clips[idx]?.end) return
    advanced.current = idx
    next()
  }

  // the player reached a clip's end time
  useEffect(() => {
    if (endedTick === lastTick.current) return
    lastTick.current = endedTick
    clipEnded()
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [endedTick])

  // progress inside the current clip
  useEffect(() => {
    if (phase !== 'playing') return
    const c = clips[idx]
    const t = window.setInterval(() => {
      const now = player.current?.time()
      if (now == null) return
      setWithin(Math.min(1, Math.max(0, (now - c.start) / (c.end - c.start))))
      // YouTube usually just pauses at endSeconds instead of reporting "ended", so watch the time too.
      // Only once this clip is really playing: right after a switch the player can still report the old time.
      // and only while the player still shows this clip (the learner may have clicked another moment)
      const cur = player.current?.current()
      const inClip = cur?.videoId === c.video_id && cur.end === c.end && now >= c.start - 2 && Date.now() - startedAt.current > 2500
      if (inClip && now >= c.end - 0.75) clipEnded()
    }, 500)
    return () => window.clearInterval(t)
  }, [phase, idx, clips, player])

  // leaving the lesson clears the card
  useEffect(() => () => { window.clearTimeout(timer.current); setOverlay(null) }, [setOverlay])

  const doneBefore = (i: number) => i < idx || phase === 'done'

  return (
    <section className="lesson" aria-label={`Lesson: ${lesson.title}`}>
      <p className="panel-kicker">Lesson</p>
      <h2 className="lesson-head">{lesson.title}</h2>
      <p className="lesson-sum">
        {clips.length} clips, {Math.round(total / 60)} minutes, from basics to more advanced.
        {lesson.low_confidence && <> The course only touches on this, so the clips may be thin.</>}
      </p>
      {lesson.notes.map((n) => <p key={n} className="lesson-note">{n}</p>)}

      <div className="lesson-bar" role="progressbar" aria-label="Lesson progress"
        aria-valuemin={0} aria-valuemax={clips.length} aria-valuenow={Math.max(0, idx) + (phase === 'done' ? 1 : within)}>
        {clips.map((c, i) => (
          <span key={c.n} className="lesson-seg" style={{ flexGrow: c.end - c.start }}>
            <span className="lesson-fill" style={{ width: `${doneBefore(i) ? 100 : i === idx ? within * 100 : 0}%` }} />
          </span>
        ))}
      </div>

      <div className="lesson-controls">
        {phase === 'ready' ? (
          <button className="btn btn-primary" onClick={() => showCard(0)} disabled={!clips.length}>Start the lesson</button>
        ) : (
          <>
            <button className="btn" onClick={() => showCard(Math.max(0, idx - 1))} disabled={idx <= 0}>Previous clip</button>
            <button className="btn" onClick={next} disabled={phase === 'done'}>{idx + 1 < clips.length ? 'Next clip' : 'Finish'}</button>
          </>
        )}
        <button className="link" onClick={onExit}>Close the lesson</button>
      </div>

      <ol className="lesson-clips">
        {clips.map((c, i) => (
          <li key={c.n} className={`lesson-clip${i === idx && phase !== 'done' ? ' is-now' : ''}${doneBefore(i) ? ' is-done' : ''}`}>
            <button className="lesson-jump" onClick={() => playClip(i)}>
              <span className="lesson-card">{c.card}</span>
              <span className="lesson-where">{c.label}, {clock(c.start)}–{clock(c.end)}</span>
            </button>
            {c.why && <p className="lesson-why">{c.why}</p>}
          </li>
        ))}
      </ol>
    </section>
  )
}
