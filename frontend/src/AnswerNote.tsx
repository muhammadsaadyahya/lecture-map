import { Fragment, type ReactNode } from 'react'
import { clock, videoLabel, type Answer, type Citation } from './api'

type Props = {
  state: { status: 'loading' } | { status: 'error'; message: string } | { status: 'done'; answer: Answer }
  onPlay: (c: Citation) => void
}

/** Turn "text [[1]] more [[2]]" into text with clickable, highlighted timestamps. */
export function withCitations(line: string, cites: Map<number, Citation>, onPlay: Props['onPlay']): ReactNode[] {
  return line.split(/(\[\[\d+\]\])/).map((part, i) => {
    const m = part.match(/^\[\[(\d+)\]\]$/)
    if (!m) return <Fragment key={i}>{part}</Fragment>
    const c = cites.get(Number(m[1]))
    if (!c) return null
    const text = `${videoLabel(c)}, ${clock(c.start)}`
    return c.embeddable ? (
      <button key={i} type="button" className="cite" onClick={() => onPlay(c)} title={`Play ${c.title.split('|')[0].trim()} from ${clock(c.start)}`}>
        {text}
      </button>
    ) : (
      <a key={i} className="cite" href={c.youtube_url} target="_blank" rel="noreferrer">{text}</a>
    )
  })
}

export function AnswerNote({ state, onPlay }: Props) {
  if (state.status === 'loading') {
    return <section className="answer is-loading" aria-live="polite"><p className="panel-note">Writing an answer from the lectures…</p></section>
  }
  if (state.status === 'error') {
    return <section className="answer is-error" role="alert"><p className="panel-note is-error">{state.message}</p></section>
  }
  const a = state.answer
  if (a.not_covered) {
    return (
      <section className="answer is-empty" aria-live="polite">
        <p className="answer-text">{a.answer}</p>
        <p className="panel-note">Try asking about something the course teaches, such as retrievers or prompt templates.</p>
      </section>
    )
  }
  const cites = new Map(a.citations.map((c) => [c.n, c]))
  const lines = a.answer.split('\n').map((l) => l.trim()).filter(Boolean)
  const bullets = lines.length > 1 && lines.every((l) => /^[-*•]\s/.test(l))
  return (
    <section className="answer" aria-live="polite">
      <p className="panel-note">Written only from what the lectures say. Click a time to watch it.</p>
      {bullets ? (
        <ul className="answer-text">
          {lines.map((l, i) => <li key={i}>{withCitations(l.replace(/^[-*•]\s/, ''), cites, onPlay)}</li>)}
        </ul>
      ) : (
        lines.map((l, i) => <p key={i} className="answer-text">{withCitations(l, cites, onPlay)}</p>)
      )}
    </section>
  )
}
