import { forwardRef, useEffect, useImperativeHandle, useRef, type ReactNode } from 'react'

/* Minimal typing for the parts of the YouTube IFrame Player API we use. */
type YTPlayer = {
  loadVideoById: (o: { videoId: string; startSeconds?: number; endSeconds?: number }) => void
  seekTo: (s: number, allowSeekAhead: boolean) => void
  playVideo: () => void
  pauseVideo: () => void
  getCurrentTime: () => number
  unloadModule?: (name: string) => void
  destroy: () => void
}
declare global {
  interface Window {
    YT?: { Player: new (el: HTMLElement, opts: unknown) => YTPlayer; PlayerState: Record<string, number> }
    onYouTubeIframeAPIReady?: () => void
  }
}

let apiPromise: Promise<void> | null = null
function loadApi(): Promise<void> {
  if (window.YT?.Player) return Promise.resolve()
  if (!apiPromise) {
    apiPromise = new Promise((resolve) => {
      const prev = window.onYouTubeIframeAPIReady
      window.onYouTubeIframeAPIReady = () => { prev?.(); resolve() }
      const s = document.createElement('script')
      s.src = 'https://www.youtube.com/iframe_api'
      document.head.appendChild(s)
    })
  }
  return apiPromise
}

export type PlayerHandle = {
  play: (videoId: string, start: number, end?: number) => void
  time: () => number | null
  pause: () => void
  current: () => { videoId: string; start: number; end?: number } | null   // the last thing asked to play
}
type Props = { idle?: boolean; overlay?: ReactNode; onState?: (state: 'playing' | 'paused' | 'ended') => void }

export const Player = forwardRef<PlayerHandle, Props>(function Player({ idle, overlay, onState }, ref) {
  const host = useRef<HTMLDivElement>(null)
  const player = useRef<YTPlayer | null>(null)
  const pending = useRef<{ videoId: string; start: number; end?: number } | null>(null)
  const ready = useRef(false)
  const captionsOff = useRef(false)
  const stateCb = useRef(onState)
  stateCb.current = onState

  useEffect(() => {
    let cancelled = false
    loadApi().then(() => {
      if (cancelled || !host.current || !window.YT) return
      player.current = new window.YT.Player(host.current, {
        width: '100%',
        height: '100%',
        // captions default to Hindi in Devanagari, which this audience can't read: keep them off (CC still works)
        playerVars: { rel: 0, modestbranding: 1, playsinline: 1, hl: 'en', cc_load_policy: 0, cc_lang_pref: 'en' },
        events: {
          onReady: () => {
            ready.current = true
            const p = pending.current
            if (p) player.current?.loadVideoById({ videoId: p.videoId, startSeconds: p.start, endSeconds: p.end })
          },
          onStateChange: (e: { data: number }) => {
            const S = window.YT!.PlayerState
            if (e.data === S.PLAYING) {
              if (!captionsOff.current) { player.current?.unloadModule?.('captions'); captionsOff.current = true }
              stateCb.current?.('playing')
            }
            else if (e.data === S.PAUSED) stateCb.current?.('paused')
            else if (e.data === S.ENDED) stateCb.current?.('ended')
          },
        },
      })
    })
    return () => { cancelled = true; player.current?.destroy() }
  }, [])

  useImperativeHandle(ref, () => ({
    play(videoId, start, end) {
      pending.current = { videoId, start, end }
      if (ready.current) player.current?.loadVideoById({ videoId, startSeconds: start, endSeconds: end })
    },
    time() {
      return ready.current && player.current ? player.current.getCurrentTime() : null
    },
    pause() {
      if (ready.current) player.current?.pauseVideo()
    },
    current() {
      return pending.current
    },
  }), [])

  return (
    <div className={`player-frame${idle ? ' is-idle' : ''}`}>
      <div ref={host} />
      {idle && !overlay && <div className="player-idle"><p>Pick a moment and it plays here, from that exact second.</p></div>}
      {overlay && <div className="player-card">{overlay}</div>}
    </div>
  )
})
