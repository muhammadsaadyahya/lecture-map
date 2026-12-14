import { clock, shortTitle, videoLabel, type Playable, type Video } from './api'

type Props = { videos: Video[]; onPlay: (p: Playable) => void; now: Playable | null }

/** The landing hero: the whole course as one lane per video, cut into its YouTube chapters.
 *  Click a chapter to play it from its first second. */
export function Atlas({ videos, onPlay, now }: Props) {
  const hours = videos.reduce((s, v) => s + v.duration, 0) / 3600
  return (
    <section className="atlas" aria-label="The whole course">
      <header className="hero-head">
        <h2 className="hero-title">The course, chapter by chapter</h2>
        <p className="hero-sum">{videos.length} videos, {Math.round(hours)} hours. Ask a question to see where it's taught, or click a chapter to start there.</p>
      </header>
      <ol className="lanes">
        {videos.map((v) => {
          const chapters = v.chapters.length ? v.chapters : [{ title: shortTitle(v.title), start: 0, end: v.duration }]
          return (
            <li key={v.video_id} className="lane">
              <p className="lane-label">
                <span className="vno">{videoLabel(v)}</span>
                <span className="lane-title">{shortTitle(v.title)}</span>
              </p>
              <div className="lane-track">
                {chapters.map((c, i) => {
                  const on = now?.video_id === v.video_id && now.start >= c.start && now.start < c.end
                  const label = `${videoLabel(v)}, “${c.title}” at ${clock(c.start)}. Play`
                  return (
                    <button key={c.start} type="button" className={`lane-chapter${i % 2 ? ' is-alt' : ''}${on ? ' is-on' : ''}`}
                      style={{ left: `${(c.start / v.duration) * 100}%`, width: `${((c.end - c.start) / v.duration) * 100}%` }}
                      title={label} aria-label={label}
                      onClick={() => v.embeddable
                        ? onPlay({ video_id: v.video_id, video_no: v.video_no, title: v.title, start: c.start,
                            youtube_url: `https://www.youtube.com/watch?v=${v.video_id}&t=${Math.floor(c.start)}s` })
                        : window.open(`https://www.youtube.com/watch?v=${v.video_id}&t=${Math.floor(c.start)}s`, '_blank', 'noreferrer')} />
                  )
                })}
              </div>
              <span className="lane-len">{clock(v.duration)}</span>
            </li>
          )
        })}
      </ol>
    </section>
  )
}
