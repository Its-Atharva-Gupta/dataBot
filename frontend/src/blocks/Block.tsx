import { useCallback, useMemo, useState } from 'react'
import type { ECharts } from 'echarts/core'
import type { BlockData, BlockSpec } from '../api/types'
import { EChart } from '../charts/EChart'
import { useCompact } from '../lib/useCompact'
import { KpiRow } from './KpiRow'
import { build } from './options'
import { Performers, PlainTable, TableBlock } from './Tables'

interface Props {
  block: BlockSpec
  data: BlockData | undefined
  loading: boolean
  isNew: boolean
  onRemove?: () => void
}

const SPAN: Record<string, number> = { full: 12, 'two-thirds': 8, half: 6, third: 4 }

/** One block on the grid: its question as the title, the chart (or its table), and a footnote. */
export function Block({ block, data, loading, isNew, onRemove }: Props) {
  const compact = useCompact()
  const [asTable, setAsTable] = useState(false)
  const [tipIndex, setTipIndex] = useState(-1)
  const built = useMemo(() => (data && !data.empty ? build(block, data, compact) : null), [block, data, compact])

  const onKeyDown = useCallback((e: React.KeyboardEvent, chart: ECharts) => {
    const count = built?.keyboard?.count ?? 0
    if (!count) return
    if (e.key === 'ArrowRight' || e.key === 'ArrowLeft') {
      e.preventDefault()
      const next = tipIndex < 0 ? count - 1 : Math.max(0, Math.min(count - 1, tipIndex + (e.key === 'ArrowRight' ? 1 : -1)))
      setTipIndex(next)
      chart.dispatchAction({ type: 'showTip', seriesIndex: 0, dataIndex: next })
    } else if (e.key === 'Escape') {
      setTipIndex(-1)
      chart.dispatchAction({ type: 'hideTip' })
    }
  }, [built, tipIndex])

  const isKpi = block.type === 'kpi_row'
  const hasTableView = !!built
  let body: React.ReactNode
  if (!data) {
    body = <div className="block-state" style={{ minHeight: isKpi ? 120 : 240 }}><span className="label">Calculating</span></div>
  } else if (data.empty) {
    body = <div className="block-state" style={{ minHeight: isKpi ? 120 : 160 }}><p>No rows match these filters for this view.</p></div>
  } else if (isKpi) {
    body = <KpiRow data={data} />
  } else if (block.type === 'performers') {
    body = <Performers block={block} data={data} />
  } else if (block.type === 'table') {
    body = <TableBlock data={data} />
  } else if (built && asTable) {
    body = <PlainTable columns={built.table.columns} rows={built.table.rows} label={`${block.question}, as a table`} />
  } else if (built) {
    body = (
      <EChart option={built.option} height={built.height} label={built.label}
        onKeyDown={built.keyboard ? onKeyDown : undefined}
        keyboardHint={built.keyboard ? 'Use the left and right arrow keys to read each point.' : undefined} />
    )
  }

  return (
    <section
      className={`block block-${block.type}${isNew ? ' is-new' : ''}${loading && data ? ' is-updating' : ''}`}
      style={{ ['--span' as string]: SPAN[block.size] ?? 12 }}
      aria-labelledby={`q-${block.id}`}
      aria-busy={loading || undefined}
      data-block-id={block.id}
      data-size={block.size}
    >
      <header className="block-head">
        <h2 id={`q-${block.id}`} className={isKpi ? 'sr-only' : 'block-title'}>{block.question}</h2>
        {(hasTableView || onRemove) && (
          <div className="block-tools">
            {hasTableView && (
              <button type="button" className="tool" aria-pressed={asTable} onClick={() => setAsTable((v) => !v)}>
                {asTable ? 'View as chart' : 'View as table'}
              </button>
            )}
            {onRemove && <button type="button" className="tool" onClick={onRemove}>Remove this view</button>}
          </div>
        )}
      </header>
      <div className="block-body">{body}</div>
      {built?.note && !asTable && <p className="block-note">{built.note}</p>}
    </section>
  )
}
