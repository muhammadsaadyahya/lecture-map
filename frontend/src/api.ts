export type Chapter = { title: string; start: number; end: number }

export type Video = {
  video_id: string
  video_no: number
  series_no: number | null
  title: string
  duration: number
  embeddable: boolean
  chapters: Chapter[]
  indexed: boolean
}

export type Catalog = {
  channel: { name: string; url: string }
  playlist_url: string
  videos: Video[]
}

export type Moment = {
  video_id: string
  video_no: number
  series_no: number | null
  title: string
  chapter: string
  start: number
  end: number
  score: number
  embeddable: boolean
  youtube_url: string
  snippet: { start: number; text_roman: string; text_en: string | null }
}

async function call<T>(path: string, body?: unknown): Promise<T> {
  const res = await fetch(`/api${path}`, {
    method: body ? 'POST' : 'GET',
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  })
  if (!res.ok) {
    let detail = `The server answered ${res.status}.`
    try {
      const j = await res.json()
      if (typeof j.detail === 'string') detail = j.detail
    } catch { /* keep default */ }
    throw new Error(detail)
  }
  return res.json() as Promise<T>
}

export type Citation = {
  n: number
  label: string
  video_id: string
  video_no: number
  title: string
  chapter: string
  start: number
  end: number
  embeddable: boolean
  youtube_url: string
}

export type Answer = {
  question: string
  language: 'en' | 'ur'
  answer: string // contains [[n]] markers that index citations
  not_covered: boolean
  mentions_only?: boolean // not explained, only named in passing: the answer lists those times
  citations: Citation[]
  stats: { cited: number; valid: number; dropped: number }
  model: string
}

/** Anything the player can open: a search moment or an answer citation. */
export type Playable = { video_id: string; video_no: number; title: string; start: number; youtube_url: string }

export type TopicSpan = {
  start: number; end: number; peak: number; chapter: string; kind: 'main' | 'mention'
  snippet_en: string | null; snippet_start: number
}
export type TopicVideo = {
  video_id: string; video_no: number; series_no: number | null; title: string; duration: number
  embeddable: boolean; youtube_url: string; best: number
  segments: { start: number; end: number; s: number }[]
  spans: TopicSpan[]
}
export type TopicMapData = { topic: string; low_confidence: boolean; videos: TopicVideo[]; counts: { main: number; mention: number } }

export type LessonClip = {
  n: number; video_id: string; video_no: number; title: string; embeddable: boolean; label: string
  chapter: string; kind: 'main' | 'mention'; start: number; end: number; card: string; why: string; youtube_url: string
}
export type Lesson = {
  topic: string; title: string; language: 'en' | 'ur'; low_confidence: boolean; clips: LessonClip[]
  total_s: number; notes: string[]; not_covered?: boolean
}

export type SummaryPoint = { t: number; clock: string; text: string; chapter: string }
export type VideoSummary = {
  video_id: string; video_no: number; title: string; duration: number; embeddable: boolean
  overview: string; points: SummaryPoint[]
}
export type RangeSummary = { video_id: string; start: number; end: number; source: string; points: SummaryPoint[] }
export type TopicSummary = {
  topic: string; language: 'en' | 'ur'; low_confidence: boolean; summary: string; not_covered: boolean; citations: Citation[]
}

export const getVideoSummary = (video_id: string) => call<VideoSummary>(`/summary/${encodeURIComponent(video_id)}`)
export const summariseRange = (video_id: string, start: number, end: number) =>
  call<RangeSummary>('/summary/range', { video_id, start, end })
export const summariseTopic = (topic: string) => call<TopicSummary>('/summary/topic', { topic })
export const getCatalog = () => call<Catalog>('/videos')
export const buildLesson = (topic: string) => call<Lesson>('/lesson', { topic })
export const getTopicMap = (topic: string) => call<TopicMapData>('/topic-map', { topic })
export const askQuestion = (question: string, video_id: string | null) =>
  call<Answer>('/ask', { question, video_id })
export const searchMoments = (query: string, video_id: string | null) =>
  call<{ query: string; moments: Moment[]; low_confidence: boolean }>('/search', { query, video_id, top: 3 })

export function clock(s: number): string {
  const t = Math.max(0, Math.floor(s))
  const h = Math.floor(t / 3600)
  const m = Math.floor((t % 3600) / 60)
  const sec = String(t % 60).padStart(2, '0')
  return h ? `${h}:${String(m).padStart(2, '0')}:${sec}` : `${m}:${sec}`
}

/** Short display title: "Vector Stores in LangChain" from the full YouTube title. */
export function shortTitle(title: string): string {
  return title.split('|')[0].trim()
}

/** CampusX's own label: "Video 12"; the unnumbered ones are "Intro 1", "Intro 2" and "Bonus".
 *  Same rule as the backend's answer.label(), so citations and results read the same. */
export function videoLabel(v: { video_no: number }): string {
  if (v.video_no >= 3 && v.video_no <= 20) return `Video ${v.video_no - 2}`
  return v.video_no <= 2 ? `Intro ${v.video_no}` : 'Bonus'
}
