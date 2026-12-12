export type Chapter = { title: string; start: number; end: number }

export type Video = {
  video_id: string
  video_no: number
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

export const getCatalog = () => call<Catalog>('/videos')
export const searchMoments = (query: string, video_id: string | null) =>
  call<{ query: string; moments: Moment[] }>('/search', { query, video_id, top: 3 })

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
