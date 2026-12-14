import { useEffect, useRef, useState, type ReactNode } from 'react'
import { askQuestion, buildLesson, clock, getCatalog, getTopicMap, searchMoments, shortTitle, summariseTopic, videoLabel, type Answer, type Catalog, type Lesson, type Moment, type Playable, type TopicMapData, type TopicSummary } from './api'
import { AnswerNote } from './AnswerNote'
import { Atlas } from './Atlas'
import { Player, type PlayerHandle } from './Player'
import { LessonPanel } from './LessonPanel'
import { TopicMap } from './TopicMap'
import { TopicSummaryPanel, VideoNotes } from './Summary'

const EXAMPLES = ['What does a retriever do?', 'vector store aur vector database mein farq', 'How does RAG work?']

type Load<T> = { status: 'loading' } | { status: 'error'; message: string } | { status: 'done'; data: T } | null
type Tab = 'answer' | 'lesson' | 'summary' | 'moments'

export default function App() {
  const [catalog, setCatalog] = useState<Catalog | null>(null)
  const [query, setQuery] = useState('')
  const [scope, setScope] = useState<string>('')
  const [moments, setMoments] = useState<Moment[] | null>(null)
  const [weak, setWeak] = useState(false)
  const [map, setMap] = useState<TopicMapData | null>(null)
  const [lesson, setLesson] = useState<Load<Lesson>>(null)
  const [topicSum, setTopicSum] = useState<Load<TopicSummary>>(null)
  const [tab, setTab] = useState<Tab>('answer')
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
  const searched = moments !== null
  const theatre = searched || now !== null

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
    setOverlay(null)
    setTopicSum(null)
    setTab('answer')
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

  function openLesson() {
    setTab('lesson')
    if (lesson && lesson.status !== 'error') return
    setLesson({ status: 'loading' })
    buildLesson(asked)
      .then((l) => setLesson({ status: 'done', data: l }))
      .catch((e) => setLesson({ status: 'error', message: (e as Error).message }))
  }

  function openSummary() {
    setTab('summary')
    if (topicSum && topicSum.status !== 'error') return
    setTopicSum({ status: 'loading' })
    summariseTopic(asked)
      .then((d) => setTopicSum({ status: 'done', data: d }))
      .catch((e) => setTopicSum({ status: 'error', message: (e as Error).message }))
  }

  function play(m: Playable) {
    setNow(m)
    player.current?.play(m.video_id, Math.max(0, m.start - 1))
    if (window.matchMedia('(max-width: 960px)').matches) {
      setTimeout(() => document.getElementById('stage')?.scrollIntoView({ behavior: 'smooth', block: 'start' }), 30)
    }
  }

  // If the course doesn't explain the topic, the answer is the whole result: no map, moments, lesson or summary of
  // unrelated clips. Real passing mentions are already in the answer with their times. When search itself was weak,
  // wait for the answer before showing anything that could be unrelated.
  const done = answer?.status === 'done' ? answer.answer : null
  const unexplained = !!done && (done.not_covered || !!done.mentions_only)
  const weakSearch = weak || !!map?.low_confidence
  const covered = !unexplained
  const showResults = covered && (!weakSearch || !!done || answer?.status === 'error')
  useEffect(() => {
    if (covered) return
    setLesson(null)
    setOverlay(null)
    setTab('answer')
  }, [covered])
  // the best moment is the one the answer cites first (the model read the excerpts), not search's top hit
  const best = showResults && done && !done.not_covered
    ? [...done.citations].sort((x, y) => x.n - y.n).find((c) => c.embeddable) : undefined
  const findingBest = showResults && answer?.status === 'loading' && !!moments?.length
  const canLesson = showResults && !scope && !!moments?.length && (map ? map.counts.main + map.counts.mention >= 2 : true)
  // before anything plays, the player offers the two ways in
  const idleCard = !now && searched ? (
    <div className="card card-idle">
      <p className="card-step">You asked</p>
      <p className="card-title">{asked}</p>
      <p className="card-why">
        {unexplained ? (done?.mentions_only ? 'The course doesn\u2019t explain this. It\u2019s only mentioned in passing; the times are in the answer.' : 'The course doesn\u2019t explain this.')
          : !showResults ? 'Checking whether the course covers this…'
          : moments?.length ? 'Click any time in the answer or on the map below, or start here.' : 'Nothing in the course matches this.'}
      </p>
      <div className="card-actions">
        {best && <button className="btn btn-primary" onClick={() => play(best)}>Play the best moment</button>}
        {findingBest && <button className="btn btn-primary" disabled>Finding the best moment…</button>}
        {canLesson && <button className="btn btn-ghost" onClick={openLesson}>Watch it as a lesson</button>}
      </div>
    </div>
  ) : null

  const tabs: { id: Tab; label: string; open: () => void; show: boolean; count?: number }[] = [
    { id: 'answer', label: 'Answer', open: () => setTab('answer'), show: true },
    { id: 'lesson', label: 'Lesson', open: openLesson, show: canLesson },
    { id: 'summary', label: 'Summary', open: openSummary, show: showResults && !scope },
    { id: 'moments', label: 'Moments', open: () => setTab('moments'), show: showResults, count: moments?.length ?? 0 },
  ]

  return (
    <div className={`app${theatre ? ' is-theatre' : ' is-home'}`}>
      <header className="top">
        <a className="wordmark" href="./" onClick={(e) => { e.preventDefault(); window.location.href = window.location.pathname }}>LectureMap</a>
        <form className="ask" onSubmit={(e) => { e.preventDefault(); run(query) }} role="search">
          {!theatre && <label htmlFor="q" className="ask-label">Find where anything is taught in the course, and watch it from that second. Ask in English or Roman Urdu.</label>}
          <div className="ask-bar">
            <input id="q" className="ask-line" value={query} onChange={(e) => setQuery(e.target.value)}
              placeholder="Ask a question or name a topic" autoComplete="off" />
            <select className="scope" value={scope} onChange={(e) => setScope(e.target.value)} aria-label="Search in">
              <option value="">All {indexed.length || 21} videos</option>
              {indexed.map((v) => (
                <option key={v.video_id} value={v.video_id}>{videoLabel(v)}: {shortTitle(v.title)}</option>
              ))}
            </select>
            <button className="btn btn-primary ask-go" type="submit" disabled={busy || query.trim().length < 2}>
              {busy ? 'Searching…' : 'Ask'}
            </button>
          </div>
          {!theatre && (
            <p className="examples">
              <span>Try</span>
              {EXAMPLES.map((ex) => (
                <button key={ex} type="button" className="example" onClick={() => run(ex)}>{ex}</button>
              ))}
            </p>
          )}
        </form>
        {catalog && (
          <p className="credit">
            Lectures by <a href={catalog.channel.url} target="_blank" rel="noreferrer">{catalog.channel.name}</a>,
            from <a href={catalog.playlist_url} target="_blank" rel="noreferrer">Generative AI using LangChain</a>
          </p>
        )}
      </header>

      {error && <p className="error" role="alert">{error}</p>}

      {!theatre && catalog && (
        <main className="home">
          <Atlas videos={catalog.videos} onPlay={play} now={now} />
        </main>
      )}

      <main className={`theatre${searched ? '' : ' is-solo'}`} hidden={!theatre}>
        <section className="stage-col" aria-label="Video">
          <div id="stage" className="stage">
            <Player ref={player} idle={!now} overlay={overlay ?? idleCard}
              onState={(st) => { if (st === 'ended') setEndedTick((t) => t + 1) }} />
            {now && (
              <div className="stage-caption">
                <p className="stage-title"><span className="vno">{videoLabel(now)}</span> {shortTitle(now.title)}</p>
                <p className="stage-meta">From {clock(now.start)}. <a href={now.youtube_url} target="_blank" rel="noreferrer">Open on YouTube</a></p>
              </div>
            )}
          </div>
          {now && <VideoNotes video={now} onPlay={play} time={() => player.current?.time() ?? 0} />}

          <div className="below">
            {searched && !scope && showResults && (map
              ? <TopicMap map={map} topic={asked} onPlay={play} now={now} />
              : <p className="panel-note">Mapping where this comes up across the course…</p>)}
            {searched && scope && (
              <p className="panel-note">Searching only {videoLabel(videosById.get(scope) ?? { video_no: 0 })}: {shortTitle(videosById.get(scope)?.title ?? '')}</p>
            )}
            {!searched && catalog && <Atlas videos={catalog.videos} onPlay={play} now={now} />}
          </div>
        </section>

        {searched && (
          <aside className="side" aria-label="Results">
            <div className="tab-row" role="tablist" aria-label="Results" hidden={tabs.filter((t) => t.show).length < 2}>
              {tabs.filter((t) => t.show).map((t) => (
                <button key={t.id} role="tab" aria-selected={tab === t.id} className="tab" onClick={t.open}>
                  {t.label}{t.count != null && <span className="tab-count">{t.count}</span>}
                </button>
              ))}
            </div>

            <div className="tab-panel" role="tabpanel">
              {tab === 'answer' && answer && <AnswerNote state={answer} onPlay={play} />}

              {/* the lesson stays mounted while other tabs are open, so playback keeps going */}
              <div hidden={tab !== 'lesson'}>
                {lesson?.status === 'done' && !lesson.data.clips.length && (
                  <p className="panel-note">{lesson.data.notes[0] ?? 'The course doesn\u2019t teach this, so there\u2019s no lesson for it.'}</p>
                )}
                {lesson?.status === 'done' && lesson.data.clips.length > 0 && (
                  <LessonPanel lesson={lesson.data} player={player} endedTick={endedTick} setOverlay={setOverlay}
                    onExit={() => { setLesson(null); setOverlay(null); setTab('answer') }} onNow={setNow} />
                )}
                {lesson?.status === 'loading' && <p className="panel-note">Picking 4 to 6 clips and putting them in order…</p>}
                {lesson?.status === 'error' && <p className="panel-note is-error" role="alert">{lesson.message}</p>}
              </div>

              {tab === 'summary' && <TopicSummaryPanel state={topicSum} onPlay={play} />}

              {tab === 'moments' && moments && (
                <div className="results" aria-live="polite">
                  {!moments.length && <p className="panel-note">Nothing matches <q>{asked}</q>. Try other words, or search all videos.</p>}
                  {weak && moments.length > 0 && <p className="note">These are weak matches. The course may only touch on this.</p>}
                  <ol className="moments">
                    {moments.map((m) => {
                      const v = videosById.get(m.video_id)
                      const dur = v?.duration || m.end
                      const active = now?.video_id === m.video_id && now.start === m.start
                      return (
                        <li key={`${m.video_id}-${m.start}`} className={`moment${active ? ' is-playing' : ''}`}>
                          <div className="moment-top">
                            <p className="moment-title">
                              <span className="vno">{videoLabel(m)}</span>
                              <span className="vtitle">{shortTitle(m.title)}</span>
                            </p>
                            {m.embeddable ? (
                              <button className="cite" onClick={() => play(m)}>{active ? 'Playing' : `Play ${clock(m.start)}`}</button>
                            ) : (
                              <a className="cite" href={m.youtube_url} target="_blank" rel="noreferrer">YouTube {clock(m.start)}</a>
                            )}
                          </div>
                          <div className="rail" title={`Where this sits in the ${clock(dur)} video`}>
                            <span className="stroke" style={{ left: `${(m.start / dur) * 100}%`, width: `max(6px, ${((m.end - m.start) / dur) * 100}%)` }} />
                          </div>
                          <p className="where">{clock(m.start)}–{clock(m.end)}{m.chapter && <> in “{m.chapter}”</>}</p>
                          <details className="snip">
                            <summary>Read the excerpt</summary>
                            {m.snippet.text_en && <p lang="en" className="snip-main">{m.snippet.text_en}</p>}
                            <p lang="ur-Latn" className="snip-said">{m.snippet.text_en ? 'As said: ' : ''}“{m.snippet.text_roman}”</p>
                          </details>
                        </li>
                      )
                    })}
                  </ol>
                </div>
              )}
            </div>
          </aside>
        )}
      </main>

      <footer className="foot">
        Videos and teaching belong to {catalog?.channel.name ?? 'CampusX'}. LectureMap shows short excerpts only and links every moment back to YouTube.
      </footer>
    </div>
  )
}
