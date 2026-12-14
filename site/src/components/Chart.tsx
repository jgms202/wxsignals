import type { EChartsOption } from 'echarts'
import { BarChart, CustomChart, HeatmapChart, LineChart, ScatterChart } from 'echarts/charts'
import {
  AxisPointerComponent, DataZoomComponent, GridComponent, LegendComponent, MarkLineComponent,
  MarkAreaComponent, TooltipComponent, VisualMapComponent,
} from 'echarts/components'
import * as echarts from 'echarts/core'
import { CanvasRenderer } from 'echarts/renderers'
import { useEffect, useRef } from 'react'
import { cssVar } from '../lib/theme'

echarts.use([
  LineChart, BarChart, ScatterChart, HeatmapChart, CustomChart, GridComponent, TooltipComponent,
  LegendComponent, DataZoomComponent, MarkLineComponent, MarkAreaComponent, AxisPointerComponent,
  VisualMapComponent, CanvasRenderer,
])

export type Palette = {
  text: string; muted: string; faint: string; rule: string; panel: string; accent: string
  up: string; down: string; s: string[]
}

export function palette(): Palette {
  return {
    text: cssVar('--text'), muted: cssVar('--muted'), faint: cssVar('--faint'), rule: cssVar('--rule'),
    panel: cssVar('--panel-2'), accent: cssVar('--accent'), up: cssVar('--up'), down: cssVar('--down'),
    s: [cssVar('--s1'), cssVar('--s2'), cssVar('--s3'), cssVar('--s4')],
  }
}

/** Shared look for every chart: hairline axes, mono ticks, quiet tooltip. */
export function base(p: Palette): EChartsOption {
  const mono = "'JetBrains Mono Variable', ui-monospace, monospace"
  const axis = {
    axisLine: { lineStyle: { color: p.rule } },
    axisTick: { show: false },
    axisLabel: { color: p.muted, fontFamily: mono, fontSize: 10.5 },
    splitLine: { lineStyle: { color: p.rule, type: [2, 4] as number[] } },
    nameTextStyle: { color: p.muted, fontFamily: mono, fontSize: 10.5 },
  }
  return {
    animation: false,
    textStyle: { fontFamily: "'Inter Variable', sans-serif", color: p.text },
    grid: { left: 8, right: 12, top: 28, bottom: 8, containLabel: true },
    tooltip: {
      trigger: 'axis',
      backgroundColor: p.panel,
      borderColor: p.rule,
      borderWidth: 1,
      padding: [8, 10],
      textStyle: { color: p.text, fontFamily: mono, fontSize: 11.5 },
      axisPointer: { type: 'line', lineStyle: { color: p.faint, type: 'solid', width: 1 } },
      extraCssText: 'box-shadow:none;border-radius:2px;',
    },
    legend: {
      top: 0, left: 0, itemWidth: 14, itemHeight: 2, icon: 'rect', itemGap: 16,
      textStyle: { color: p.muted, fontSize: 11.5 }, inactiveColor: p.faint,
    },
    xAxis: { ...axis, splitLine: { show: false } },
    yAxis: { ...axis, axisLine: { show: false } },
  }
}

type Props = { option: (p: Palette) => EChartsOption; height?: number; label: string }

export function Chart({ option, height = 280, label }: Props) {
  const el = useRef<HTMLDivElement>(null)
  useEffect(() => {
    if (!el.current) return
    const chart = echarts.init(el.current, undefined, { renderer: 'canvas' })
    const draw = () => {
      const o = option(palette())
      // On a narrow screen the legend wraps: give each extra row its own space.
      const w = chart.getWidth()
      const names = ((o.series as { name?: string }[] | undefined) ?? [])
        .map((x) => x.name ?? '').filter((n) => n && !n.endsWith('_lo'))
      const rows = Math.ceil(names.reduce((a, n) => a + n.length * 7 + 44, 0) / Math.max(w - 16, 1))
      const g = o.grid as { top?: number } | undefined
      if (g && rows > 1) o.grid = { ...g, top: (g.top ?? 28) + (rows - 1) * 24 }
      chart.setOption(o, true)
    }
    draw()
    const ro = new ResizeObserver(() => chart.resize())
    ro.observe(el.current)
    window.addEventListener('themechange', draw)
    return () => {
      ro.disconnect()
      window.removeEventListener('themechange', draw)
      chart.dispose()
    }
  }, [option])
  return <div ref={el} role="img" aria-label={label} style={{ height, width: '100%' }} />
}
