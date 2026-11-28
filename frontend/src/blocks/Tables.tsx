import type { BlockData, BlockSpec } from '../api/types'
import { fmt, human, pct, tone } from '../lib/format'

interface Row { name: string; value: number; rank: number; share?: number; change_pct?: number | null }

/** Top and bottom performers: ranked, with share of total and change vs the previous period. */
export function Performers({ block, data }: { block: BlockSpec; data: BlockData }) {
  const unit = data.measure?.unit ?? null
  const cat = human(block.category as string)
  const hasShare = data.top?.[0]?.share !== undefined
  const hasChange = !!data.change_label
  const table = (caption: string, rows: Row[]) => (
    <div className="table-scroll" tabIndex={0} role="region" aria-label={`${caption} by ${cat}`}>
      <table className="data">
        <caption className="label">{caption}</caption>
        <thead>
          <tr>
            <th scope="col">{cat}</th>
            <th scope="col">{data.measure?.name ? human(data.measure.agg === 'mean' ? `Avg ${data.measure.name}` : data.measure.name) : 'Value'}</th>
            {hasShare && <th scope="col">Share</th>}
            {hasChange && <th scope="col">{data.change_label}</th>}
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.name}>
              <th scope="row"><span className="rank">{String(r.rank).padStart(2, '0')}</span>{r.name}</th>
              <td>{fmt(r.value, unit)}</td>
              {hasShare && <td>{pct(r.share)}</td>}
              {hasChange && (
                <td className={r.change_pct == null ? '' : tone(r.change_pct < 0 ? 'down' : r.change_pct > 0 ? 'up' : 'flat', data.measure?.better)}>
                  {r.change_pct == null ? 'n/a' : pct(r.change_pct, true)}
                </td>
              )}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
  return (
    <div className="perf">
      {table(`Top ${data.top.length}`, data.top)}
      {data.bottom.length > 0 && table(`Bottom ${data.bottom.length}`, data.bottom)}
    </div>
  )
}

/** Aggregated table, optionally pivoted. Never lists raw rows. */
export function TableBlock({ data }: { data: BlockData }) {
  const unit = data.measure?.unit ?? null
  const columns: string[] = data.columns
  const rows: (string | number | null)[][] = data.rows
  return (
    <>
      <div className="table-scroll" tabIndex={0} role="region" aria-label="Table">
        <table className="data">
          <thead>
            <tr>{columns.map((c, i) => <th scope="col" key={i}>{human(c)}</th>)}</tr>
          </thead>
          <tbody>
            {rows.map((r, i) => (
              <tr key={i}>
                <th scope="row">{r[0]}</th>
                {r.slice(1).map((v, j) => <td key={j}>{typeof v === 'number' ? fmt(v, unit) : v ?? 'n/a'}</td>)}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {data.total_rows > rows.length && <p className="block-note">Showing the top {rows.length} of {data.total_rows}.</p>}
    </>
  )
}

/** The "View as table" version of any chart. */
export function PlainTable({ columns, rows, label }: { columns: string[]; rows: (string | number)[][]; label: string }) {
  return (
    <div className="table-scroll" tabIndex={0} role="region" aria-label={label}>
      <table className="data">
        <thead><tr>{columns.map((c, i) => <th scope="col" key={i}>{c}</th>)}</tr></thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              <th scope="row">{r[0]}</th>
              {r.slice(1).map((v, j) => <td key={j}>{v}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
