import { useEffect, useRef } from 'react'
import type { EChartsCoreOption, ECharts } from 'echarts/core'
import { echarts } from './echarts'

interface Props {
  option: EChartsCoreOption
  height: number
  label: string            // accessible description of what the chart shows
  onReady?: (chart: ECharts) => void
  onKeyDown?: (e: React.KeyboardEvent<HTMLDivElement>, chart: ECharts) => void
  keyboardHint?: string
}

/** One ECharts instance per block, resized with its container. */
export function EChart({ option, height, label, onReady, onKeyDown, keyboardHint }: Props) {
  const el = useRef<HTMLDivElement>(null)
  const chart = useRef<ECharts | null>(null)

  useEffect(() => {
    if (!el.current) return
    const c = echarts.init(el.current, undefined, { renderer: 'svg' })
    chart.current = c
    const ro = new ResizeObserver(() => c.resize())
    ro.observe(el.current)
    return () => {
      ro.disconnect()
      c.dispose()
      chart.current = null
    }
  }, [])

  useEffect(() => {
    const c = chart.current
    if (!c) return
    c.setOption(option, { notMerge: true })
    onReady?.(c)
  }, [option, onReady])

  return (
    <div
      ref={el}
      className="echart"
      style={{ height }}
      role="img"
      aria-label={keyboardHint ? `${label}. ${keyboardHint}` : label}
      tabIndex={onKeyDown ? 0 : undefined}
      onKeyDown={onKeyDown ? (e) => chart.current && onKeyDown(e, chart.current) : undefined}
    />
  )
}
