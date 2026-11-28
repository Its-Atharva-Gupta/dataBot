// Chart options for each block type, plus the same data as a table ("View as table") and a one-line
// description for screen readers. Charts follow the dataviz rules: thin marks, one axis, colour follows
// the entity, "Other" neutral, recessive grid, a legend for 2+ series.
import type { EChartsCoreOption } from 'echarts/core'
import type { BlockData, BlockSpec } from '../api/types'
import { C, MONO, SANS, axisLabel, seriesColor, tooltipBase } from '../charts/echarts'
import { fmt, human, pct, short } from '../lib/format'

export interface Built {
  option: EChartsCoreOption
  height: number
  label: string
  table: { columns: string[]; rows: (string | number)[][] }
  note?: string
  keyboard?: { count: number }   // charts readable with arrow keys
}

const grid = (compact: boolean, extra: Record<string, unknown> = {}) => ({
  left: 8, right: compact ? 14 : 18, top: 16, bottom: 8, containLabel: true, ...extra,  // room for the end point's marker
})
const valueAxis = (unit: string | null, extra: Record<string, unknown> = {}) => ({
  type: 'value',
  axisLabel: { ...axisLabel, formatter: (v: number) => short(v, unit) },
  splitLine: { lineStyle: { color: C.grid } },
  axisLine: { show: false },
  axisTick: { show: false },
  ...extra,
})
const legend = (names: string[]) => ({
  show: names.length > 1, top: 0, left: 0, icon: 'rect', itemWidth: 10, itemHeight: 10, itemGap: 16,
  textStyle: { color: C.muted, fontFamily: MONO, fontSize: 12 }, data: names,
})
const tip = (lines: string[]) => lines.join('<br>')

export function build(block: BlockSpec, d: BlockData, compact: boolean): Built | null {
  const unit = d.measure?.unit ?? null
  const measure = d.measure?.agg === 'count' ? 'Rows' : d.measure?.agg === 'mean' ? `Average ${human(d.measure?.column)}` : human(d.measure?.column)
  switch (block.type) {
    case 'trend': return trend(block, d, unit, measure, compact)
    case 'bar': return bar(block, d, unit, measure, compact)
    case 'donut': return donut(block, d, unit, measure, compact)
    case 'stacked': return stacked(block, d, unit, measure, compact)
    case 'histogram': return histogram(block, d, compact)
    case 'heatmap': return heatmap(block, d, unit, measure, compact)
    case 'scatter': return scatter(block, d, compact)
    default: return null
  }
}

function trend(_block: BlockSpec, d: BlockData, unit: string | null, measure: string, compact: boolean): Built {
  const pts: { label: string; short: string; value: number | null; partial: boolean }[] = d.points
  const series: { name: string; values: (number | null)[] }[] | null = d.series
  const last = pts.length - 1
  const lines = series && series.length > 1
    ? series.map((s, i) => ({
        name: s.name, type: 'line', data: s.values, showSymbol: false, symbolSize: 8,
        lineStyle: { width: 2, color: seriesColor(s.name, i) }, itemStyle: { color: seriesColor(s.name, i) },
        emphasis: { focus: 'series' },
      }))
    : [{
        name: measure, type: 'line',
        data: pts.map((p, i) => ({
          value: p.value,
          symbol: i === last ? 'circle' : p.partial ? 'emptyCircle' : 'none',
          symbolSize: i === last ? 12 : 8,
          itemStyle: i === last ? { color: C.accent, borderColor: C.onPaper, borderWidth: 2 } : { color: C.onPaper },
        })),
        lineStyle: { width: 2, color: C.onPaper }, itemStyle: { color: C.onPaper }, showSymbol: true,
      }]
  const partial = pts.some((p) => p.partial)
  const values = pts.map((p) => p.value).filter((v): v is number => v !== null)
  const hi = pts.reduce((a, p) => ((p.value ?? -Infinity) > (a.value ?? -Infinity) ? p : a), pts[0])
  return {
    height: compact ? 240 : 300,
    keyboard: { count: pts.length },
    label: `Line chart of ${measure} by ${d.granularity}, ${pts[0]?.label} to ${pts[last]?.label}. Highest: ${hi?.label}, ${fmt(hi?.value, unit)}. Latest: ${pts[last]?.label}, ${fmt(pts[last]?.value, unit)}.`,
    note: partial ? 'Hollow points are partial periods: the data starts or ends inside them.' : undefined,
    option: {
      animation: false,
      grid: grid(compact, { top: series && series.length > 1 ? 40 : 16 }),
      legend: legend(series && series.length > 1 ? series.map((s) => s.name) : []),
      tooltip: {
        ...tooltipBase, trigger: 'axis',
        axisPointer: { type: 'line', lineStyle: { color: C.base, type: 'dashed' } },
        formatter: (ps: any[]) => {
          const i = ps[0]?.dataIndex ?? 0
          const p = pts[i]
          const rows = ps.map((x) => `${ps.length > 1 ? `${x.seriesName} ` : ''}${fmt(x.value?.value ?? x.value, unit)}`)
          const prev = i > 0 ? pts[i - 1].value : null
          const ch = !series && prev && p.value !== null ? `<br>${pct(((p.value - prev) / Math.abs(prev)) * 100, true)} on ${pts[i - 1].label}` : ''
          return tip([`<b>${p.label}${p.partial ? ' (partial)' : ''}</b>`, ...rows]) + ch
        },
      },
      xAxis: {
        type: 'category', data: pts.map((p) => p.short), boundaryGap: false,
        axisLabel: { ...axisLabel, hideOverlap: true }, axisLine: { lineStyle: { color: C.base } }, axisTick: { show: false },
      },
      yAxis: valueAxis(unit, { scale: values.length > 1 && Math.min(...values) > 0 }),
      series: lines,
    },
    table: series && series.length > 1
      ? { columns: ['Period', ...series.map((s) => s.name)], rows: pts.map((p, i) => [p.label, ...series.map((s) => fmt(s.values[i], unit))]) }
      : { columns: ['Period', measure], rows: pts.map((p) => [p.label + (p.partial ? ' (partial)' : ''), fmt(p.value, unit)]) },
  }
}

function bar(block: BlockSpec, d: BlockData, unit: string | null, measure: string, compact: boolean): Built {
  const items: { name: string; value: number; share?: number }[] = [...d.items, ...(d.other ? [d.other] : [])]
  const cat = human(block.category as string)
  return {
    height: items.length * (compact ? 36 : 40) + 24,
    label: `Bar chart of ${measure} by ${cat}. ${items.slice(0, 3).map((i) => `${i.name} ${fmt(i.value, unit)}`).join(', ')}.`,
    note: d.other ? `Other groups ${d.other.count} more ${cat} values.` : undefined,
    option: {
      animation: false,
      grid: grid(compact, { right: 70, top: 4 }),
      tooltip: {
        ...tooltipBase, trigger: 'item',
        formatter: (p: any) => tip([`<b>${p.name}</b>`, fmt(p.value, unit), ...(items[p.dataIndex]?.share !== undefined ? [`${pct(items[p.dataIndex].share)} of total`] : [])]),
      },
      xAxis: { ...valueAxis(unit), show: false },
      yAxis: {
        type: 'category', inverse: true, data: items.map((i) => i.name),
        axisLabel: { color: C.onPaper, fontFamily: SANS, fontSize: 13, width: compact ? 90 : 140, overflow: 'truncate' },
        axisLine: { show: false }, axisTick: { show: false },
      },
      series: [{
        type: 'bar', barWidth: compact ? 18 : 22,
        data: items.map((it, i) => ({
          value: it.value,
          itemStyle: { color: it.name === 'Other' ? C.other : i === 0 ? C.mark : C.mark2, borderRadius: [0, 2, 2, 0] },
        })),
        label: { show: true, position: 'right', color: C.onPaper, fontFamily: MONO, fontSize: 12, formatter: (p: any) => fmt(p.value, unit) },
      }],
    },
    table: { columns: [cat, measure, ...(items[0]?.share !== undefined ? ['Share'] : [])], rows: items.map((i) => [i.name, fmt(i.value, unit), ...(i.share !== undefined ? [pct(i.share)] : [])]) },
  }
}

function donut(block: BlockSpec, d: BlockData, unit: string | null, measure: string, compact: boolean): Built {
  const items: { name: string; value: number; share: number }[] = d.items
  const cat = human(block.category as string)
  return {
    height: compact ? 260 : 280,
    label: `Donut chart of ${measure} by ${cat}: ${items.map((i) => `${i.name} ${pct(i.share)}`).join(', ')}.`,
    option: {
      animation: false,
      tooltip: { ...tooltipBase, trigger: 'item', formatter: (p: any) => tip([`<b>${p.name}</b>`, fmt(p.value, unit), `${pct(items[p.dataIndex].share)} of total`]) },
      legend: { ...legend(items.map((i) => i.name)), show: true, top: 'bottom', left: 'center',
        formatter: (name: string) => `${name} ${pct(items.find((i) => i.name === name)?.share)}` },
      series: [{
        type: 'pie', radius: ['50%', '74%'], center: ['50%', '44%'], avoidLabelOverlap: true,
        itemStyle: { borderColor: C.paper, borderWidth: 2 },
        label: { show: !compact, color: C.onPaper, fontFamily: MONO, fontSize: 12, formatter: (p: any) => pct(items[p.dataIndex].share) },
        data: items.map((it, i) => ({ name: it.name, value: it.value, itemStyle: { color: seriesColor(it.name, i) } })),
      }],
    },
    table: { columns: [cat, measure, 'Share'], rows: items.map((i) => [i.name, fmt(i.value, unit), pct(i.share)]) },
  }
}

function stacked(block: BlockSpec, d: BlockData, unit: string | null, measure: string, compact: boolean): Built {
  const series: { name: string; values: number[] }[] = d.series
  const x: string[] = d.x
  return {
    height: compact ? 260 : 300,
    label: `Stacked bars of ${measure}: ${human(block.series as string)} within each ${human(block.x as string)}, ${x[0]} to ${x[x.length - 1]}.`,
    note: d.truncated ? 'Showing the most recent 24 periods.' : undefined,
    option: {
      animation: false,
      grid: grid(compact, { top: 40 }),
      legend: { ...legend(series.map((s) => s.name)), show: true },
      tooltip: {
        ...tooltipBase, trigger: 'axis', axisPointer: { type: 'shadow', shadowStyle: { color: 'rgba(13,13,14,0.05)' } },
        formatter: (ps: any[]) => tip([`<b>${d.x_full[ps[0].dataIndex]}</b>`, ...ps.slice().reverse().map((p) => `${p.seriesName} ${fmt(p.value, unit)}`),
          `Total ${fmt(d.totals[ps[0].dataIndex], unit)}`]),
      },
      xAxis: { type: 'category', data: x, axisLabel: { ...axisLabel, hideOverlap: true }, axisLine: { lineStyle: { color: C.base } }, axisTick: { show: false } },
      yAxis: valueAxis(unit),
      series: series.map((s, i) => ({
        name: s.name, type: 'bar', stack: 'total', data: s.values, barMaxWidth: 56,
        itemStyle: { color: seriesColor(s.name, i), borderColor: C.paper, borderWidth: 1 },
        emphasis: { focus: 'series' },
      })),
    },
    table: { columns: [human(block.x as string), ...series.map((s) => s.name), 'Total'], rows: x.map((_, i) => [d.x_full[i], ...series.map((s) => fmt(s.values[i], unit)), fmt(d.totals[i], unit)]) },
  }
}

function histogram(block: BlockSpec, d: BlockData, compact: boolean): Built {
  const bins: { label: string; count: number }[] = d.bins
  const col = human(block.column as string)
  const st = d.stats
  const unit = d.measure?.unit ?? null
  return {
    height: compact ? 240 : 280,
    label: `Histogram of ${col}: ${st.count} values from ${fmt(st.min, unit)} to ${fmt(st.max, unit)}, median ${fmt(st.median, unit)}.`,
    note: `Median ${fmt(st.median, unit)} · average ${fmt(st.mean, unit)} · ${fmt(st.count)} values`,
    option: {
      animation: false,
      grid: grid(compact),
      tooltip: { ...tooltipBase, trigger: 'item', formatter: (p: any) => tip([`<b>${col} ${bins[p.dataIndex].label}</b>`, `${fmt(p.value)} rows`]) },
      xAxis: { type: 'category', data: bins.map((b) => b.label), axisLabel: { ...axisLabel, hideOverlap: true }, axisLine: { lineStyle: { color: C.base } }, axisTick: { show: false } },
      yAxis: { ...valueAxis(null), minInterval: 1 },
      series: [{ type: 'bar', data: bins.map((b) => b.count), barCategoryGap: d.discrete ? '30%' : '4%', itemStyle: { color: C.mark2 }, emphasis: { itemStyle: { color: C.mark } } }],
    },
    table: { columns: [col, 'Rows'], rows: bins.map((b) => [b.label, fmt(b.count)]) },
  }
}

function heatmap(_block: BlockSpec, d: BlockData, unit: string | null, measure: string, compact: boolean): Built {
  const xs: string[] = d.x
  const ys: string[] = d.y
  const cells: [number, number, number | null][] = d.cells
  const lookup = new Map(cells.map(([x, y, v]) => [`${x}:${y}`, v]))
  return {
    height: Math.max(compact ? 220 : 240, ys.length * (compact ? 28 : 34) + 70),
    label: `Heatmap of ${measure} by ${ys.length} rows and ${xs.length} columns. Highest: ${fmt(d.max, unit)}.`,
    option: {
      animation: false,
      grid: grid(compact, { bottom: 44 }),
      tooltip: { ...tooltipBase, trigger: 'item', formatter: (p: any) => tip([`<b>${ys[p.value[1]]} · ${xs[p.value[0]]}</b>`, fmt(p.value[2], unit)]) },
      xAxis: { type: 'category', data: xs, axisLabel: { ...axisLabel, hideOverlap: true }, axisLine: { show: false }, axisTick: { show: false }, splitArea: { show: false } },
      yAxis: { type: 'category', data: ys, inverse: true, axisLabel: { ...axisLabel, color: C.onPaper, width: compact ? 80 : 120, overflow: 'truncate' }, axisLine: { show: false }, axisTick: { show: false } },
      visualMap: {
        min: d.min ?? 0, max: d.max ?? 1, calculable: false, orient: 'horizontal', left: 'center', bottom: 0, itemWidth: 12, itemHeight: 140,
        inRange: { color: C.ramp }, textStyle: { color: C.muted, fontFamily: MONO, fontSize: 11 }, formatter: (v: number) => short(v, unit),
      },
      series: [{ type: 'heatmap', data: cells, itemStyle: { borderColor: C.paper, borderWidth: 2 }, emphasis: { itemStyle: { borderColor: C.onPaper, borderWidth: 1 } } }],
    },
    table: { columns: ['', ...xs], rows: ys.map((y, yi) => [y, ...xs.map((_, xi) => fmt(lookup.get(`${xi}:${yi}`) ?? null, unit))]) },
  }
}

function scatter(block: BlockSpec, d: BlockData, compact: boolean): Built {
  const groups: string[] | null = d.groups
  const pts: number[][] = d.points
  const xName = human(block.x as string)
  const yName = human(block.y as string)
  const series = groups
    ? groups.map((g, gi) => ({ name: g, type: 'scatter', symbolSize: 6, data: pts.filter((p) => p[2] === gi).map((p) => [p[0], p[1]]),
        itemStyle: { color: seriesColor(g, gi), opacity: 0.7 } }))
    : [{ name: yName, type: 'scatter', symbolSize: 6, data: pts, itemStyle: { color: C.mark2, opacity: 0.6 } }]
  const r = d.r as number | null
  return {
    height: compact ? 260 : 300,
    label: `Scatter plot of ${yName} against ${xName}, ${d.shown} points${r !== null ? `, correlation ${r.toFixed(2)}` : ''}.`,
    note: [r !== null ? `Correlation r = ${r.toFixed(2)} over ${fmt(d.total)} rows` : null, d.shown < d.total ? `showing a sample of ${fmt(d.shown)}` : null].filter(Boolean).join(' · '),
    option: {
      animation: false,
      grid: grid(compact, { top: groups ? 40 : 16 }),
      legend: legend(groups ?? []),
      tooltip: { ...tooltipBase, trigger: 'item', formatter: (p: any) => tip([`${xName} ${fmt(p.value[0])}`, `${yName} ${fmt(p.value[1])}`]) },
      xAxis: { ...valueAxis(null), name: xName, nameLocation: 'middle', nameGap: 28, nameTextStyle: { ...axisLabel } },
      yAxis: valueAxis(null),
      series,
    },
    table: { columns: [xName, yName], rows: pts.slice(0, 200).map((p) => [fmt(p[0]), fmt(p[1])]) },
  }
}
