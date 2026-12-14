import { useState } from 'react'
import { clock, shortTitle, videoLabel, type Playable, type TopicMapData, type TopicSpan, type TopicVideo } from './api'

type Props = {
  map: TopicMapData; topic: string; onPlay: (p: Playable) => void; now: Playable | null
  onLesson?: () => void; onSummary?: () => void; lessonBusy?: boolean
}

/** The hero after a search: one lane per video. The teal wash follows how strongly each minute matches;
 *  solid teal bars are where the topic is explained, saffron dots where it is only mentioned. */
export function TopicMap({ map, topic, onPlay, now, onLesson, onSummary, lessonBusy }: Props) {
  const [picked, setPicked] = useState<{ v: TopicVideo; sp: TopicSpan } | null>(null)
  const [all, setAll] = useState(false)
  const found = map.videos.filter((v) => v.spans.length)
  const rows = all ? map.videos : found
  const { main, mention } = map.counts

  function open(v: TopicVideo, sp: TopicSpan) {
    setPicked({ v, sp })
    const start = sp.kind === 'main' ? sp.start : sp.snippet_start
    const p: Playable = { video_id: v.video_id, video_no: v.video_no, title: v.title, start,
      youtube_url: `${v.youtube_url}&t=${Math.floor(start)}s` }
    if (v.embeddable) onPlay(p)
    else window.open(p.youtube_url, '_blank', 'noreferrer')
  }

  return (
    <section className="tmap" aria-label={`Where ${topic} comes up in the course`}>
      <header className="hero-head">
        <h2 className="hero-title">Where it comes up</h2>
        <p className="hero-sum">
          {found.length && main === 0
            ? <>Not explained in any video. Mentioned in passing {mention} {mention === 1 ? 'time' : 'times'}, across {found.length} of {map.videos.length} videos.</>
            : found.length
            ? <>Explained in {main} {main === 1 ? 'place' : 'places'}, mentioned in {mention} more, across {found.length} of {map.videos.length} videos.</>
            : <>No video spends time on this.</>}
          {map.low_confidence && found.length > 0 && <> These are weak matches, so the course may not really cover it.</>}
        </p>
        {found.length > 0 && (
          <div className="hero-actions">
            {onLesson && main + mention >= 2 && (
              <button type="button" className="btn btn-primary" onClick={onLesson} disabled={lessonBusy}>
                {lessonBusy ? 'Building the lesson…' : 'Turn this into a lesson'}
              </button>
            )}
            {onSummary && <button type="button" className="btn" onClick={onSummary}>Summarise this topic</button>}
          </div>
        )}
      </header>

      {found.length > 0 && (
        <>
          <p className="tmap-key" aria-hidden="true">
            <span className="key key-main" /> explained here
            <span className="key key-mention" /> mentioned in passing
            <span className="key key-wash" /> related talk
          </p>
          <ol className="lanes">
            {rows.map((v) => (
              <li key={v.video_id} className={`lane${v.spans.length ? '' : ' is-absent'}`}>
                <p className="lane-label">
                  <span className="vno">{videoLabel(v)}</span>
                  <span className="lane-title">{shortTitle(v.title)}</span>
                </p>
                <div className="lane-track" title={`${clock(v.duration)} long`}>
                  {v.segments.map((s) => (
                    <span key={s.start} className="tmap-wash"
                      style={{ left: `${(s.start / v.duration) * 100}%`, width: `${((s.end - s.start) / v.duration) * 100}%`, opacity: s.s * 0.6 }} />
                  ))}
                  {v.spans.map((sp) => {
                    const at = sp.kind === 'main' ? sp.start : sp.snippet_start
                    const on = now?.video_id === v.video_id && now.start === at
                    const label = `${sp.kind === 'main' ? 'Explained' : 'Mentioned'} in ${videoLabel(v)} at ${clock(at)}${sp.chapter ? `, in “${sp.chapter}”` : ''}. Play`
                    return sp.kind === 'main' ? (
                      <button key={sp.start} type="button" className={`tmap-main${on ? ' is-on' : ''}`} aria-label={label} title={label}
                        onClick={() => open(v, sp)}
                        style={{ left: `${(sp.start / v.duration) * 100}%`, width: `max(8px, ${((sp.end - sp.start) / v.duration) * 100}%)` }} />
                    ) : (
                      <button key={sp.start} type="button" className={`tmap-mention${on ? ' is-on' : ''}`} aria-label={label} title={label}
                        onClick={() => open(v, sp)}
                        style={{ left: `${(((sp.start + sp.end) / 2) / v.duration) * 100}%` }} />
                    )
                  })}
                </div>
                <span className="lane-len">{clock(v.duration)}</span>
              </li>
            ))}
          </ol>
          {found.length < map.videos.length && (
            <button type="button" className="link" onClick={() => setAll(!all)}>
              {all ? `Show only the ${found.length} videos where it comes up` : `Show all ${map.videos.length} videos`}
            </button>
          )}
        </>
      )}

      {picked && (
        <p className="tmap-picked" aria-live="polite">
          <span className="range">{videoLabel(picked.v)}, {clock(picked.sp.start)}–{clock(picked.sp.end)}</span>
          {picked.sp.chapter && <> in “{picked.sp.chapter}”</>}
          {picked.sp.snippet_en && <>: <span className="tmap-quote">“{picked.sp.snippet_en}”</span></>}
        </p>
      )}
    </section>
  )
}
