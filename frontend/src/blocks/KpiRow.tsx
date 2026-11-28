import type { BlockData, Kpi } from '../api/types'
import { tone } from '../lib/format'

const REASON: Record<string, string> = {
  no_previous: 'No earlier period to compare with',
  previous_zero: 'The previous period was 0',
  no_latest: 'No data in the latest period',
}

/** The focal point of every dashboard: 2 to 4 headline figures, each with its formula. */
export function KpiRow({ data }: { data: BlockData }) {
  const kpis: Kpi[] = data.kpis ?? []
  return (
    <dl className="kpis" style={{ ['--kpi-count' as string]: kpis.length }}>
      {kpis.map((k) => {
        const dir = k.change?.direction
        const isChange = k.kind === 'change'
        const cls = isChange ? tone(dir, data.measure?.better) : ''  // green means good news, whatever the sign
        const glyph = isChange && dir === 'down' ? '▼ ' : isChange && dir === 'up' ? '▲ ' : ''
        const shown = isChange && k.value !== null ? k.display.replace(/^[+−-]/, '') : k.display
        const note = isChange && k.value === null ? REASON[k.change?.reason ?? ''] ?? k.note : k.note
        return (
          <div className="kpi" key={k.kind} title={k.formula}>
            <dt className="label">{k.label}</dt>
            <dd>
              <span className={`kpi-value ${cls}`}>
                {glyph && <span aria-hidden="true">{glyph}</span>}
                {glyph && <span className="sr-only">{dir === 'down' ? 'down ' : 'up '}</span>}
                {shown}
              </span>
              {note && <span className="kpi-note">{note}</span>}
            </dd>
          </div>
        )
      })}
    </dl>
  )
}
