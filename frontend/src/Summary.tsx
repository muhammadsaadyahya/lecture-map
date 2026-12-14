import { useEffect, useState } from 'react'
import { clock, getVideoSummary, summariseRange, type Playable, type RangeSummary, type SummaryPoint, type TopicSummary, type VideoSummary } from './api'
import { withCitations } from './AnswerNote'

const RANGE_S = 600

type Load<T> = { status: 'loading' } | { status: 'error'; message: string } | { status: 'done'; data: T } | null

function Points({ points, video, onPlay }: { points: SummaryPoint[]; video: Playable; onPlay: (p: Playable) => void }) {
  return (
    <ol className="notes-points">
      {points.map((p) => (
        <li key={p.t}>
          <button type="button" className="cite" onClick={() => onPlay({ ...video, start: p.t,
            youtube_url: `https://www.youtube.com/watch?v=${video.video_id}&t=${Math.floor(p.t)}s` })}>
            {p.clock}
          </button>{' '}
          {p.text}
        </li>
      ))}
    </ol>
  )
}

/** Under the player: what the open video covers (built once, offline), and a summary of the next 10 minutes. */
export function VideoNotes({ video, onPlay, time }: { video: Playable; onPlay: (p: Playable) => void; time: () => number }) {
  const [sum, setSum] = useState<Load<VideoSummary>>(null)
  const [range, setRange] = useState<Load<RangeSummary>>(null)

  useEffect(() => {
    let live = true
    setSum({ status: 'loading' })
    setRange(null)
    getVideoSummary(video.video_id)
      .then((d) => { if (live) setSum({ status: 'done', data: d }) })
      .catch((e) => { if (live) setSum({ status: 'error', message: (e as Error).message }) })
    return () => { live = false }
  }, [video.video_id])

  function summariseHere() {
    const start = Math.max(0, Math.floor(time() || video.start))
    setRange({ status: 'loading' })
    summariseRange(video.video_id, start, start + RANGE_S)
      .then((d) => setRange({ status: 'done', data: d }))
      .catch((e) => setRange({ status: 'error', message: (e as Error).message }))
  }

  return (
    <section className="notes" aria-label="What this video covers">
      {sum?.status === 'done' && (
        <details className="notes-video">
          <summary>What this video covers ({sum.data.points.length} points)</summary>
          <p className="notes-overview">{sum.data.overview}</p>
          <Points points={sum.data.points} video={video} onPlay={onPlay} />
        </details>
      )}
      {sum?.status === 'error' && <p className="notes-note">No summary for this video yet.</p>}

      <button type="button" className="notes-range" onClick={summariseHere} disabled={range?.status === 'loading'}>
        {range?.status === 'loading' ? 'Summarising…' : 'Summarise 10 minutes from here'}
      </button>
      {range?.status === 'error' && <p className="notes-note" role="alert">{range.message}</p>}
      {range?.status === 'done' && (
        <div className="notes-rangebox" aria-live="polite">
          <p className="notes-note">{clock(range.data.start)} to {clock(range.data.end)}:</p>
          {range.data.points.length
            ? <Points points={range.data.points} video={video} onPlay={onPlay} />
            : <p className="notes-note">Nothing to summarise here.</p>}
        </div>
      )}
    </section>
  )
}

type TopicProps = { state: Load<TopicSummary>; onPlay: (p: Playable) => void; onExit: () => void }

/** In place of the topic map: what the whole course says about the topic, every point cited and checked. */
export function TopicSummaryPanel({ state, onPlay, onExit }: TopicProps) {
  if (!state) return null
  return (
    <section className="tsum" aria-live="polite">
      {state.status === 'loading' && <p className="tmap-sum">Reading the strongest moments on this topic…</p>}
      {state.status === 'error' && <p className="tmap-sum" role="alert">{state.message}</p>}
      {state.status === 'done' && (
        <>
          <h2 className="tmap-head">What the course says about {state.data.topic}</h2>
          {state.data.not_covered ? (
            <p className="tmap-sum">{state.data.summary}</p>
          ) : (
            <ul className="answer-text tsum-points">
              {state.data.summary.split('\n').map((l) => l.trim()).filter(Boolean).map((l, i) => (
                <li key={i}>{withCitations(l.replace(/^[-*•]\s*/, ''), new Map(state.data.citations.map((c) => [c.n, c])), onPlay)}</li>
              ))}
            </ul>
          )}
          {state.data.low_confidence && !state.data.not_covered && (
            <p className="results-note">These come from weak matches, so the course may not really cover this.</p>
          )}
        </>
      )}
      <button type="button" className="lesson-exit" onClick={onExit}>Back to the map</button>
    </section>
  )
}
