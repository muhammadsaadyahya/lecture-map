import { useEffect, useRef, useState, type ReactNode } from 'react'
import { askQuestion, buildLesson, clock, getCatalog, getTopicMap, searchMoments, shortTitle, summariseTopic, videoLabel, type Answer, type Catalog, type Lesson, type Moment, type Playable, type TopicMapData, type TopicSummary } from './api'
import { AnswerNote } from './AnswerNote'
import { Player, type PlayerHandle } from './Player'
import { LessonPanel } from './LessonPanel'
import { TopicMap } from './TopicMap'
import { TopicSummaryPanel, VideoNotes } from './Summary'

const EXAMPLES = ['What does a retriever do?', 'vector store aur vector database mein farq', 'How does RAG work?']

function useNarrow(query = '(max-width: 900px)') {
  const [narrow, setNarrow] = useState(() => window.matchMedia(query).matches)
  useEffect(() => {
    const mq = window.matchMedia(query)
    const on = () => setNarrow(mq.matches)
    mq.addEventListener('change', on)
    return () => mq.removeEventListener('change', on)
  }, [query])
  return narrow
}

export default function App() {
  const narrow = useNarrow()
  const [catalog, setCatalog] = useState<Catalog | null>(null)
  const [query, setQuery] = useState('')
  const [scope, setScope] = useState<string>('')
  const [moments, setMoments] = useState<Moment[] | null>(null)
  const [weak, setWeak] = useState(false)
  const [map, setMap] = useState<TopicMapData | null>(null)
  const [lesson, setLesson] = useState<{ status: 'loading' } | { status: 'error'; message: string } | { status: 'done'; lesson: Lesson } | null>(null)
  const [topicSum, setTopicSum] = useState<{ status: 'loading' } | { status: 'error'; message: string } | { status: 'done'; data: TopicSummary } | null>(null)
  const [overlay, setOverlay] = useState<ReactNode | null>(null)
  const [endedTick, setEndedTick] = useState(0)
  const [asked, setAsked] = useState('')
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [now, setNow] = useState<Playable | null>(null)
  const [answer, setAnswer] = useState<
    { status: 'loading' } | { status: 'error'; message: string } | { status: 'done'; answer: Answer } | null
  >(null)
  const runId = useRef(0)
  const player = useRef<PlayerHandle>(null)

  useEffect(() => {
    getCatalog()
      .then(setCatalog)
      .catch(() => setError('The search server is not running. Start it with: uvicorn lecturemap.api:app --app-dir backend'))
    const q = new URLSearchParams(window.location.search).get('q')
    if (q) run(q)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const videosById = new Map(catalog?.videos.map((v) => [v.video_id, v]))
  const indexed = catalog?.videos.filter((v) => v.indexed) ?? []

  async function run(q: string) {
    const text = q.trim()
    if (text.length < 2) return
    setQuery(text)
    setBusy(true)
    setError(null)
    const id = ++runId.current
    // the written answer is slower than search: start it now, show moments as soon as they arrive
    setAnswer({ status: 'loading' })
    askQuestion(text, scope || null)
      .then((a) => { if (runId.current === id) setAnswer({ status: 'done', answer: a }) })
      .catch((e) => { if (runId.current === id) setAnswer({ status: 'error', message: (e as Error).message }) })
    setMap(null)
    setLesson(null)
    setTopicSum(null)
    if (!scope) {  // the map is about the whole course; a one-video search doesn't need it
      getTopicMap(text).then((m) => { if (runId.current === id) setMap(m) }).catch(() => {})
    }
    try {
      const r = await searchMoments(text, scope || null)
      setMoments(r.moments)
      setWeak(r.low_confidence)
      setAsked(text)
      const url = new URL(window.location.href)
      url.searchParams.set('q', text)
      window.history.replaceState(null, '', url)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  function makeLesson() {
    const topic = asked
    setLesson({ status: 'loading' })
    buildLesson(topic)
      .then((l) => setLesson({ status: 'done', lesson: l }))
      .catch((e) => setLesson({ status: 'error', message: (e as Error).message }))
  }

  function makeTopicSummary() {
    const topic = asked
    setTopicSum({ status: 'loading' })
    summariseTopic(topic)
      .then((d) => setTopicSum({ status: 'done', data: d }))
      .catch((e) => setTopicSum({ status: 'error', message: (e as Error).message }))
  }

  const side = lesson ? (
    lesson.status === 'done' ? (
      <LessonPanel lesson={lesson.lesson} player={player} endedTick={endedTick} setOverlay={setOverlay}
        onExit={() => { setLesson(null); setOverlay(null) }} />
    ) : (
      <section className="lesson" aria-live="polite">
        <p className="lesson-sum">{lesson.status === 'loading' ? 'Picking clips and putting them in order…' : lesson.message}</p>
        {lesson.status === 'error' && <button className="lesson-exit" onClick={() => setLesson(null)}>Back to the map</button>}
      </section>
    )
  ) : topicSum ? (
    <TopicSummaryPanel state={topicSum} onPlay={play} onExit={() => setTopicSum(null)} />
  ) : map && moments ? <TopicMap map={map} onPlay={play} now={now} onLesson={makeLesson} onSummary={makeTopicSummary} /> : null

  function play(m: Playable) {
    setNow(m)
    player.current?.play(m.video_id, Math.max(0, m.start - 1))
    if (window.matchMedia('(max-width: 900px)').matches) {
      document.getElementById('player')?.scrollIntoView({ behavior: 'smooth', block: 'start' })
    }
  }

  return (
    <div className="page">
      <header className="masthead">
        <h1 className="wordmark">LectureMap</h1>
        {catalog && (
          <p className="credit">
            Lectures by <a href={catalog.channel.url} target="_blank" rel="noreferrer">{catalog.channel.name}</a>,
            from the playlist <a href={catalog.playlist_url} target="_blank" rel="noreferrer">Generative AI using LangChain</a>.
            {' '}{indexed.length} of {catalog.videos.length} videos searchable so far.
          </p>
        )}
      </header>

      <main className="layout">
        <section className="notebook" aria-label="Search the lectures">
          <form className="ask" onSubmit={(e) => { e.preventDefault(); run(query) }}>
            <label htmlFor="q" className="ask-label">Where is this explained?</label>
            <input
              id="q"
              className="ask-line"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Ask in English or Roman Urdu"
              autoComplete="off"
            />
            <div className="ask-row">
              <select className="scope" value={scope} onChange={(e) => setScope(e.target.value)} aria-label="Search in">
                <option value="">All searchable videos</option>
                {indexed.map((v) => (
                  <option key={v.video_id} value={v.video_id}>{videoLabel(v)}: {shortTitle(v.title)}</option>
                ))}
              </select>
              <button className="find" type="submit" disabled={busy || query.trim().length < 2}>
                {busy ? 'Searching…' : 'Ask'}
              </button>
            </div>
            {!moments && (
              <p className="examples">
                Try{' '}
                {EXAMPLES.map((ex, i) => (
                  <span key={ex}>
                    <button type="button" className="example" onClick={() => run(ex)}>{ex}</button>
                    {i < EXAMPLES.length - 1 ? ', ' : ''}
                  </span>
                ))}
              </p>
            )}
          </form>

          {error && <p className="error" role="alert">{error}</p>}

          {answer && moments && <AnswerNote state={answer} onPlay={play} />}

          {narrow && side}

          {moments && (
            <div className="results" aria-live="polite">
              <h2 className="results-head">
                {moments.length
                  ? <>Where <q>{asked}</q> is explained</>
                  : <>Nothing in the indexed videos matches <q>{asked}</q>. Try other words, or search all videos.</>}
              </h2>
              {weak && moments.length > 0 && (
                <p className="results-note">These are weak matches. The playlist may not cover this topic.</p>
              )}
              {moments.some((m) => !m.snippet.text_en) && moments.length > 0 && (
                <p className="results-note">Excerpts are what the teacher says, in Roman Urdu. English translations appear here once the translation step has run.</p>
              )}
              <ol className="moments">
                {moments.map((m) => {
                  const v = videosById.get(m.video_id)
                  const dur = v?.duration || m.end
                  const active = now?.video_id === m.video_id && now.start === m.start
                  return (
                    <li key={`${m.video_id}-${m.start}`} className={`moment${active ? ' is-playing' : ''}`}>
                      <div className="moment-title">
                        <span className="vno">{videoLabel(m)}</span>
                        <span className="vtitle">{shortTitle(m.title)}</span>
                      </div>
                      <div className="rail" title={`Where this sits in the ${clock(dur)} video`}>
                        {v?.chapters.slice(1).map((c) => (
                          <span key={c.start} className="tick" style={{ left: `${(c.start / dur) * 100}%` }} />
                        ))}
                        <span
                          className="stroke"
                          style={{ left: `${(m.start / dur) * 100}%`, width: `max(6px, ${((m.end - m.start) / dur) * 100}%)` }}
                        />
                      </div>
                      <p className="where">
                        <span className="range">{clock(m.start)}–{clock(m.end)}</span>
                        {m.chapter && <span className="chapter">in “{m.chapter}”</span>}
                      </p>
                      <blockquote className="snip">
                        {m.snippet.text_en && <p lang="en" className="snip-main">{m.snippet.text_en}</p>}
                        <p lang="ur-Latn" className={m.snippet.text_en ? 'snip-said' : 'snip-main'}>
                          {m.snippet.text_en ? <>As said: </> : null}“{m.snippet.text_roman}”
                        </p>
                      </blockquote>
                      {m.embeddable ? (
                        <button className="play" onClick={() => play(m)}>
                          {active ? 'Playing here' : `Play from ${clock(m.start)}`}
                        </button>
                      ) : (
                        <a className="play" href={m.youtube_url} target="_blank" rel="noreferrer">
                          Open on YouTube at {clock(m.start)}
                        </a>
                      )}
                    </li>
                  )
                })}
              </ol>
            </div>
          )}
        </section>

        <aside id="player" className="stage" aria-label="Video player">
          <Player ref={player} idle={!now} overlay={overlay} onState={(st) => { if (st === 'ended') setEndedTick((t) => t + 1) }} />
          {now ? (
            <div className="stage-caption">
              <p className="stage-title">{videoLabel(now)}: {shortTitle(now.title)}</p>
              <p className="stage-meta">
                From {clock(now.start)}. <a href={now.youtube_url} target="_blank" rel="noreferrer">Watch on YouTube</a>
              </p>
              <VideoNotes video={now} onPlay={play} time={() => player.current?.time() ?? 0} />
            </div>
          ) : null}
          {!narrow && side}
        </aside>
      </main>

      <footer className="foot">
        Videos and teaching belong to {catalog?.channel.name ?? 'CampusX'}. LectureMap shows short excerpts only and links every moment back to YouTube.
      </footer>
    </div>
  )
}
