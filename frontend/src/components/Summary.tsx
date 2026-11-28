import { useEffect, useRef } from 'react'
import type { ApiError } from '../api/client'
import type { SummaryResponse } from '../api/types'

const REASON: Record<string, string> = {
  not_configured: 'no AI model is set up on this server',
  daily_cap: "the demo's daily AI limit was reached",
  visitor_cap: "you've reached today's AI limit for this demo",
  timeout: "the AI didn't answer in time",
  error: 'the AI service returned an error',
  no_facts: 'there were no figures to summarise',
}

interface Props {
  data: SummaryResponse | undefined
  loading: boolean
  stale: boolean
  error: ApiError | null
  onRetry: () => void
}

/** The summary, set like a pull quote. Every highlighted figure passed the number check. */
export function Summary({ data, loading, stale, error, onRetry }: Props) {
  const dialog = useRef<HTMLDialogElement>(null)
  const opener = useRef<HTMLButtonElement>(null)

  useEffect(() => {
    const d = dialog.current
    if (!d) return
    const back = () => opener.current?.focus()
    d.addEventListener('close', back)
    return () => d.removeEventListener('close', back)
  }, [data])

  const byAI = data && data.written_by !== 'template'
  const credit = !data ? '' : byAI
    ? `Written by ${data.written_by} from the calculated figures only. Each highlighted figure was checked against them.`
    : `Written by a template from the calculated figures${data.fallback_reason ? `, because ${REASON[data.fallback_reason] ?? 'the AI was unavailable'}` : ''}.`

  return (
    <section className="summary ink" id="summary" aria-labelledby="h-summary" aria-busy={loading || undefined}>
      <div className="wrap summary-grid">
        <div>
          <span className="label">Summary</span>
          <h2 id="h-summary">What changed, <em>in plain words.</em></h2>
          {data && <p className="summary-credit">{credit}</p>}
          {data && <p className="label summary-scope">{data.scope}</p>}
        </div>
        <div>
          {error && !data && (
            <div className="notice" data-tone="error" role="alert">
              <p>The summary couldn't be written: {error.message}</p>
              <button type="button" className="btn btn-ghost btn-small" onClick={onRetry}>Try again</button>
            </div>
          )}
          {!data && !error && <p className="summary-loading" role="status">Writing the summary</p>}
          {data && (
            <>
              <ol className={`bullets${stale ? ' is-stale' : ''}`}>
                {data.bullets.map((b, i) => <li key={i}><span>{marked(b.text, b.spans)}</span></li>)}
              </ol>
              {stale && <p className="label" role="status">Updating for the new filters</p>}
              {error && data && <p className="muted" role="status">Couldn't refresh: {error.message}</p>}
              <div className="how">
                <button ref={opener} type="button" className="btn btn-ghost" onClick={() => dialog.current?.showModal()}>
                  How this was calculated
                </button>
                <span className="label">{data.facts.length} figures checked</span>
              </div>
            </>
          )}
        </div>
      </div>

      <dialog ref={dialog} className="how-dialog" aria-labelledby="h-how" onClick={(e) => { if (e.target === dialog.current) dialog.current?.close() }}>
        {data && (
          <div className="paper dialog-inner">
            <div className="dialog-head">
              <div>
                <span className="label">Figures used in the summary</span>
                <h2 id="h-how">How this was calculated</h2>
              </div>
              <button type="button" className="close" aria-label="Close" onClick={() => dialog.current?.close()} autoFocus>
                <span aria-hidden="true">×</span>
              </button>
            </div>
            <div className="dialog-body">
              <p>
                Scope: {data.scope}. Every figure below was calculated in code (pandas) before any text was written. The
                {byAI ? ` AI (${data.written_by})` : ' template'} received only these figures, never your rows.
              </p>
              {byAI && (
                <p className="label check-stats">
                  {data.stats.generated} written · {data.stats.passed_first} passed first time · {data.stats.regenerated} rewritten ·{' '}
                  {data.stats.dropped} dropped · {data.stats.topped_up} added from the template
                </p>
              )}
              <ul className="facts">
                {data.facts.map((f) => (
                  <li key={f.id}>
                    <span className="fact-label">{f.label}</span>
                    <span className="fact-value mono">{f.display}</span>
                    <span className="fact-formula mono">{f.formula}</span>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        )}
      </dialog>
    </section>
  )
}

/** Wrap each checked figure in a highlighter mark. */
function marked(text: string, spans: { start: number; end: number }[]) {
  const parts: React.ReactNode[] = []
  let at = 0
  ;[...spans].sort((a, b) => a.start - b.start).forEach((s, i) => {
    if (s.start < at) return
    parts.push(text.slice(at, s.start))
    parts.push(<mark className="checked" key={i}>{text.slice(s.start, s.end)}</mark>)
    at = s.end
  })
  parts.push(text.slice(at))
  return parts
}
