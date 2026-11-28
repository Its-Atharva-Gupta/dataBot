import type { DashboardResponse, Filters, Granularity } from '../api/types'
import { human } from '../lib/format'
import { useCompact } from '../lib/useCompact'

interface Props {
  filters: Filters
  granularity: Granularity | null
  options: DashboardResponse['filter_options'] | undefined
  grain: DashboardResponse['granularity'] | undefined
  hasDate: boolean
  onChange: (f: Filters) => void
  onGranularity: (g: Granularity | null) => void
}

const GRAIN_WORD: Record<Granularity, string> = { day: 'Day', week: 'Week', month: 'Month', quarter: 'Quarter', year: 'Year' }

export function isFiltered(f: Filters): boolean {
  return !!(f.date_from || f.date_to || Object.values(f.categories).some((v) => v.length))
}

/** Date range, category dropdowns and the period size. Every change updates every block. */
export function FilterBar({ filters, granularity, options, grain, hasDate, onChange, onGranularity }: Props) {
  const compact = useCompact()
  const cats = Object.entries(options?.categories ?? {})
  const filtered = isFiltered(filters) || granularity !== null
  const active = (filters.date_from ? 1 : 0) + (filters.date_to ? 1 : 0) + Object.values(filters.categories).filter((v) => v.length).length
  return (
    // On phones the filters fold away so the KPIs come first; on wider screens they are always open.
    <details className="filters-wrap" open={!compact || undefined}>
      <summary><span className="label">Filters{active ? ` · ${active} active` : ''}</span></summary>
    <form className="filters" aria-label="Filters" onSubmit={(e) => e.preventDefault()}>
      {hasDate && options?.date_min && (
        <>
          <label className="field" htmlFor="f-from">
            <span className="label">From</span>
            <input id="f-from" type="date" className={`control${filters.date_from ? ' on' : ''}`} min={options.date_min} max={options.date_max ?? undefined}
              value={filters.date_from ?? ''} onChange={(e) => onChange({ ...filters, date_from: e.target.value || null })} />
          </label>
          <label className="field" htmlFor="f-to">
            <span className="label">To</span>
            <input id="f-to" type="date" className={`control${filters.date_to ? ' on' : ''}`} min={options.date_min} max={options.date_max ?? undefined}
              value={filters.date_to ?? ''} onChange={(e) => onChange({ ...filters, date_to: e.target.value || null })} />
          </label>
        </>
      )}
      {cats.map(([col, values]) => {
        const current = filters.categories[col]?.[0] ?? ''
        return (
          <label className="field" htmlFor={`f-${col}`} key={col}>
            <span className="label">{human(col)}</span>
            <select id={`f-${col}`} className={`control${current ? ' on' : ''}`} value={current}
              onChange={(e) => onChange({ ...filters, categories: { ...filters.categories, [col]: e.target.value ? [e.target.value] : [] } })}>
              <option value="">All</option>
              {values.map((v) => <option key={v} value={v}>{v}</option>)}
            </select>
          </label>
        )
      })}
      {grain && grain.options.length > 1 && (
        <label className="field" htmlFor="f-grain">
          <span className="label">Group by</span>
          <select id="f-grain" className={`control${granularity ? ' on' : ''}`} value={granularity ?? grain.chosen}
            onChange={(e) => onGranularity(e.target.value === grain.chosen && !granularity ? null : (e.target.value as Granularity))}>
            {grain.options.map((g) => <option key={g} value={g}>{GRAIN_WORD[g]}</option>)}
          </select>
        </label>
      )}
      <button type="button" className="btn btn-ghost btn-small clear" disabled={!filtered}
        onClick={() => { onChange({ categories: {} }); onGranularity(null) }}>
        Clear filters
      </button>
    </form>
    </details>
  )
}
