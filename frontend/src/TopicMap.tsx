import { useState } from 'react'
import { clock, shortTitle, videoLabel, type Playable, type TopicMapData, type TopicSpan, type TopicVideo } from './api'

type Props = { map: TopicMapData; onPlay: (p: Playable) => void; now: Playable | null; onLesson?: () => void; onSummary?: () => void }

/** One ruled line per video. The highlighter wash follows how strongly each minute matches the topic;
 *  solid underlined bands are where it is explained, pencil rings are where it is only mentioned. */
export function TopicMap({ map, onPlay, now, onLesson, onSummary }: Props) {
  const [picked, setPicked] = useState<{ v: TopicVideo; sp: TopicSpan } | null>(null)
  const found = map.videos.filter((v) => v.spans.length)
  const absent = map.videos.filter((v) => !v.spans.length)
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
    <section className="tmap" aria-label={`Where ${map.topic} comes up in the course`}>
      <h2 className="tmap-head">Where this comes up across the course</h2>
      <p className="tmap-sum">
        {found.length
          ? <>Explained in {main} {main === 1 ? 'place' : 'places'}, mentioned in {mention} more, across {found.length} of {map.videos.length} videos.</>
          : <>No video spends time on this.</>}
        {map.low_confidence && found.length > 0 && <> These are weak matches, so the course may not really cover it.</>}
      </p>
      {found.length > 0 && (
        <p className="tmap-key" aria-hidden="true">
          <span className="key-main" /> explained here <span className="key-mention" /> mentioned in passing
        </p>
      )}

      <ol className="tmap-rows">
        {found.map((v) => (
          <li key={v.video_id} className="tmap-row">
            <p className="tmap-label">
              <span className="vno">{videoLabel(v)}</span>
              <span className="tmap-title">{shortTitle(v.title)}</span>
            </p>
            <div className="tmap-track" title={`${clock(v.duration)} long`}>
              {v.segments.map((s) => (
                <span key={s.start} className="tmap-wash"
                  style={{ left: `${(s.start / v.duration) * 100}%`, width: `${((s.end - s.start) / v.duration) * 100}%`, opacity: s.s * 0.55 }} />
              ))}
              {v.spans.map((sp) => {
                const key = `${v.video_id}-${sp.start}`
                const at = sp.kind === 'main' ? sp.start : sp.snippet_start
                const on = now?.video_id === v.video_id && now.start === at
                const label = `${sp.kind === 'main' ? 'Explained' : 'Mentioned'} in ${videoLabel(v)} at ${clock(at)}${sp.chapter ? `, in “${sp.chapter}”` : ''}. Play`
                return sp.kind === 'main' ? (
                  <button key={key} className={`tmap-main${on ? ' is-on' : ''}`} aria-label={label} title={label}
                    onClick={() => open(v, sp)}
                    style={{ left: `${(sp.start / v.duration) * 100}%`, width: `max(10px, ${((sp.end - sp.start) / v.duration) * 100}%)` }} />
                ) : (
                  <button key={key} className={`tmap-mention${on ? ' is-on' : ''}`} aria-label={label} title={label}
                    onClick={() => open(v, sp)}
                    style={{ left: `${(((sp.start + sp.end) / 2) / v.duration) * 100}%` }} />
                )
              })}
            </div>
          </li>
        ))}
      </ol>

      {picked && (
        <p className="tmap-picked" aria-live="polite">
          <span className="range">{videoLabel(picked.v)}, {clock(picked.sp.start)}–{clock(picked.sp.end)}</span>
          {picked.sp.chapter && <> in “{picked.sp.chapter}”</>}
          {picked.sp.snippet_en && <>: <span className="tmap-quote">“{picked.sp.snippet_en}”</span></>}
        </p>
      )}

      {found.length > 0 && (
        <p className="tmap-actions">
          {onLesson && main + mention >= 2 && (
            <button className="find tmap-lesson" onClick={onLesson}>Turn this into a lesson</button>
          )}
          {onSummary && <button className="notes-range" onClick={onSummary}>Summarise this topic</button>}
        </p>
      )}

      {absent.length > 0 && found.length > 0 && (
        <p className="tmap-absent">Not in {absent.map((v) => videoLabel(v)).join(', ')}.</p>
      )}
    </section>
  )
}
