import type { EChartsOption } from 'echarts'
import { base, type Palette } from '../components/Chart'
import type { Fan } from './types'

type Pt = [string, number | null]
const pts = (t: string[], v: (number | null)[], k = 1): Pt[] => t.map((x, i) => [x, v[i] == null ? null : (v[i] as number) / k])
const rgba = (hex: string, a: number) => {
  const h = hex.replace('#', '')
  const n = parseInt(h.length === 3 ? h.split('').map((c) => c + c).join('') : h, 16)
  return `rgba(${(n >> 16) & 255},${(n >> 8) & 255},${n & 255},${a})`
}
export { rgba }

const row = (color: string, name: string, val: string) =>
  `<div style="display:flex;justify-content:space-between;gap:18px"><span><span style="display:inline-block;width:8px;height:2px;background:${color};vertical-align:middle;margin-right:6px"></span>${name}</span><b style="font-weight:500">${val}</b></div>`

const stamp = (iso: string) => {
  const d = new Date(iso)
  const day = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'][d.getUTCDay()]
  const p = (n: number) => String(n).padStart(2, '0')
  return `${day} ${d.getUTCDate()}/${d.getUTCMonth() + 1} ${p(d.getUTCHours())}:${p(d.getUTCMinutes())} UTC`
}

export type FanOpts = { raw?: boolean; neso?: boolean; prev?: boolean; obs?: boolean; color?: string; zoom?: boolean }

/** Fan chart: 10-90% and 25-75% bands, median, optional raw / NESO / previous run / outturn. GW. */
export function fanOption(p: Palette, f: Fan & { obs_t?: string[] }, o: FanOpts = {}): EChartsOption {
  const c = o.color ?? p.accent
  const k = 1000
  const band = (lo: number[], hi: number[], name: string, a: number) => [
    { name: name + '_lo', type: 'line' as const, stack: name, data: pts(f.t, lo, k), lineStyle: { opacity: 0 }, symbol: 'none', silent: true, tooltip: { show: false } },
    { name, type: 'line' as const, stack: name, data: pts(f.t, hi.map((h, i) => h - lo[i]), k), lineStyle: { opacity: 0 }, symbol: 'none', areaStyle: { color: rgba(c, a) }, silent: true },
  ]
  const series: NonNullable<EChartsOption['series']> = [
    ...band(f.q10, f.q90, '10–90%', 0.13),
    ...band(f.q25, f.q75, '25–75%', 0.2),
    { name: 'Median', type: 'line', data: pts(f.t, f.q50, k), symbol: 'none', lineStyle: { color: c, width: 1.6 }, itemStyle: { color: c } },
  ]
  if (o.raw) series.push({ name: 'Raw NWP', type: 'line', data: pts(f.t, f.raw, k), symbol: 'none', lineStyle: { color: p.s[3], width: 1, type: [3, 3] }, itemStyle: { color: p.s[3] } })
  if (o.neso && f.neso.some((v) => v != null)) series.push({ name: 'NESO', type: 'line', data: pts(f.t, f.neso, k), symbol: 'none', lineStyle: { color: p.s[1], width: 1.3 }, itemStyle: { color: p.s[1] } })
  if (o.prev && f.prev.some((v) => v != null)) series.push({ name: 'Previous run', type: 'line', data: pts(f.t, f.prev, k), symbol: 'none', lineStyle: { color: p.s[2], width: 1, type: [5, 3] }, itemStyle: { color: p.s[2] } })
  if (o.obs && f.obs_t?.length) series.push({ name: 'Outturn', type: 'line', data: pts(f.obs_t, f.obs, k), symbol: 'none', lineStyle: { color: p.text, width: 1.1 }, itemStyle: { color: p.text } })
  const b = base(p)
  const idx = new Map(f.t.map((t, i) => [new Date(t).getTime(), i]))
  return {
    ...b,
    legend: { ...(b.legend as object), data: (series as { name: string }[]).map((s) => s.name).filter((n) => !n.endsWith('_lo')) },
    xAxis: { ...(b.xAxis as object), type: 'time', axisLabel: { ...(b.xAxis as { axisLabel: object }).axisLabel, hideOverlap: true, formatter: { day: '{d} {MMM}', hour: '{HH}:00' } } as never, splitLine: { show: true, lineStyle: { color: p.rule } } },
    yAxis: { ...(b.yAxis as object), type: 'value', scale: true },
    dataZoom: o.zoom ? [{ type: 'inside', filterMode: 'none' }] : undefined,
    tooltip: {
      ...(b.tooltip as object),
      formatter: (params: unknown) => {
        const ps = params as { axisValue: number; seriesName: string; value: Pt; color: string }[]
        const t = ps[0].axisValue
        const i = idx.get(t)
        const g = (v?: number | null) => (v == null ? '–' : (v / 1000).toFixed(1))
        let h = `<div style="opacity:.7;margin-bottom:4px">${stamp(new Date(t).toISOString())}</div>`
        if (i != null) {
          h += row(c, 'Median', g(f.q50[i]) + ' GW')
          h += row(rgba(c, 0.5), '10–90%', `${g(f.q10[i])} – ${g(f.q90[i])}`)
          if (o.neso && f.neso[i] != null) h += row(p.s[1], 'NESO', g(f.neso[i]))
          if (o.raw && f.raw[i] != null) h += row(p.s[3], 'Raw NWP', g(f.raw[i]))
          if (o.prev && f.prev[i] != null) h += row(p.s[2], 'Previous run', g(f.prev[i]))
        } else {
          const ob = ps.find((x) => x.seriesName === 'Outturn')
          if (ob?.value[1] != null) h += row(p.text, 'Outturn', ob.value[1].toFixed(1) + ' GW')
        }
        return h
      },
    },
    series,
  }
}

export type Line = { name: string; x: (string | number)[]; y: (number | null)[]; color?: string; dash?: boolean; width?: number; area?: boolean }

export function linesOption(p: Palette, lines: Line[], o: { time?: boolean; yName?: string; xName?: string; digits?: number; unit?: string; zero?: boolean; category?: boolean } = {}): EChartsOption {
  const b = base(p)
  const d = o.digits ?? 0
  return {
    ...b,
    xAxis: { ...(b.xAxis as object), type: o.time ? 'time' : o.category ? 'category' : 'value', name: o.xName, nameLocation: 'middle', nameGap: 26, minInterval: 1, boundaryGap: o.category ? true : undefined } as never,
    yAxis: { ...(b.yAxis as object), type: 'value', scale: !o.zero },
    grid: { left: 8, right: 16, top: window.innerWidth < 640 ? 54 : 30, bottom: o.xName ? 24 : 8, containLabel: true },
    tooltip: {
      ...(b.tooltip as object),
      valueFormatter: (v: unknown) => (v == null ? '–' : `${(v as number).toLocaleString('en-GB', { maximumFractionDigits: d, minimumFractionDigits: d })}${o.unit ?? ''}`),
    },
    series: lines.map((l, i) => {
      const col = l.color ?? p.s[i % p.s.length]
      return {
        name: l.name, type: 'line', symbol: o.time ? 'none' : 'circle', symbolSize: 5, connectNulls: false,
        data: l.x.map((x, j) => [x, l.y[j]]),
        lineStyle: { color: col, width: l.width ?? 1.5, type: l.dash ? [4, 3] : 'solid' },
        itemStyle: { color: col },
        areaStyle: l.area ? { color: rgba(col, 0.1) } : undefined,
      }
    }),
  }
}
