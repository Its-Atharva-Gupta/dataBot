import type { Column, ColumnType, DashboardSpec, MeasureSpec } from '../api/types'
import { human } from '../lib/format'
import { useCompact } from '../lib/useCompact'

interface Props {
  columns: Column[]
  spec: DashboardSpec | null
  busy: boolean
  onTypes: (types: Record<string, ColumnType>) => void
  onMeasure: (m: MeasureSpec) => void
}

const TYPES: ColumnType[] = ['date', 'number', 'category', 'text']

/** What detection decided for each column, why, and a way to correct it. */
export function ColumnReview({ columns, spec, busy, onTypes, onMeasure }: Props) {
  const compact = useCompact()
  const numbers = columns.filter((c) => c.type === 'number')
  const changed = columns.filter((c) => c.type !== c.detected_type).length
  const m = spec?.measure
  const measureValue = m ? (m.agg === 'count' ? '__count' : m.column ?? '') : ''
  return (
    <details className="review" open={!compact}>
      <summary>
        <span className="label">
          {columns.length} detected columns{changed ? ` · ${changed} changed by you` : ''} · check the types and the main number
        </span>
      </summary>
      <div className="review-head">
        {spec && (
          <div className="measure">
            <label className="field" htmlFor="measure">
              <span className="label">Main number</span>
              <select id="measure" className="control" disabled={busy} value={measureValue}
                onChange={(e) => {
                  const v = e.target.value
                  if (v === '__count') onMeasure({ column: null, agg: 'count' })
                  else onMeasure({ column: v, agg: m?.agg === 'count' ? 'sum' : m?.agg ?? 'sum' })
                }}>
                {numbers.map((c) => <option key={c.name} value={c.name}>{human(c.name)}</option>)}
                <option value="__count">Count of rows</option>
              </select>
            </label>
            <label className="field" htmlFor="agg">
              <span className="label">Combine as</span>
              <select id="agg" className="control" disabled={busy || m?.agg === 'count'} value={m?.agg === 'count' ? 'sum' : m?.agg}
                onChange={(e) => onMeasure({ column: m?.column ?? null, agg: e.target.value as 'sum' | 'mean' })}>
                <option value="sum">Total (sum)</option>
                <option value="mean">Average</option>
              </select>
            </label>
          </div>
        )}
      </div>
      <ul className="columns">
        {columns.map((c) => (
          <li key={c.name} className={c.type !== c.detected_type ? 'changed' : undefined}>
            <label className="sr-only" htmlFor={`type-${c.name}`}>Type of {c.name}</label>
            <select id={`type-${c.name}`} className="type-select" disabled={busy} value={c.type}
              onChange={(e) => onTypes({ [c.name]: e.target.value as ColumnType })}>
              {TYPES.map((t) => <option key={t} value={t}>{t}{t === c.detected_type && c.type !== t ? ' (detected)' : ''}</option>)}
            </select>
            <strong className="col-name">{c.name}</strong>
            <span className="col-eg mono">{c.examples.join(' · ') || 'empty'}</span>
            <span className="col-why">{c.reason}</span>
            {c.notes.map((n) => <span key={n} className="col-note">{n}</span>)}
          </li>
        ))}
      </ul>
    </details>
  )
}
