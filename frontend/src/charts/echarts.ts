// Tree-shaken ECharts with the SVG renderer: crisp Plex Mono labels at true pixel size on phones.
import { BarChart, HeatmapChart, LineChart, PieChart, ScatterChart } from 'echarts/charts'
import {
  AriaComponent, GridComponent, LegendComponent, TooltipComponent, VisualMapComponent,
} from 'echarts/components'
import * as echarts from 'echarts/core'
import { SVGRenderer } from 'echarts/renderers'

echarts.use([
  BarChart, LineChart, PieChart, ScatterChart, HeatmapChart,
  GridComponent, TooltipComponent, LegendComponent, VisualMapComponent, AriaComponent, SVGRenderer,
])

export { echarts }

/** Values from styles/tokens.css. Charts can't read CSS variables, so they are listed once here. */
export const C = {
  ink: '#0c0c0d',
  onPaper: '#0d0d0e',
  muted: '#5f5c56',
  grid: '#e2ded3',
  base: '#a9a497',
  paper: '#f4f2ec',
  accent: '#d4df45',
  mark: '#2b2b2e',
  mark2: '#6c685f',
  other: '#8f8a7d',
  series: ['#3e64c4', '#848e0c', '#7a4f9f', '#c3502f', '#00939c'],
  // one-hue sequential ramp, paper to deep blue, for heatmaps
  ramp: ['#e9e6dc', '#c7d0e6', '#93a7d8', '#5f7fc6', '#2f52a6', '#1d3a7d'],
}

export const MONO = '"IBM Plex Mono", ui-monospace, Menlo, monospace'
export const SANS = '"IBM Plex Sans", "Helvetica Neue", Arial, sans-serif'

/** Colour follows the entity, never its rank: "Other" is always neutral. */
export function seriesColor(name: string, index: number): string {
  return name === 'Other' ? C.other : C.series[index % C.series.length]
}

export const axisLabel = { color: C.muted, fontFamily: MONO, fontSize: 12 }

export const tooltipBase = {
  backgroundColor: C.ink,
  borderWidth: 0,
  padding: [8, 10],
  textStyle: { color: '#eeede8', fontFamily: MONO, fontSize: 12.5 },
  extraCssText: 'border-radius:1px;box-shadow:none;',
  confine: true,
}
