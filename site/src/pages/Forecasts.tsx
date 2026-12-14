import type { EChartsOption } from 'echarts'
import { useCallback, useMemo } from 'react'
import { base, Chart, type Palette } from '../components/Chart'
import { PageHead } from '../components/Layout'
import { Empty, Panel } from '../components/Panel'
import { fanOption } from '../lib/charts'
import { fmt, useData } from '../lib/data'
import type { Forecast } from '../lib/types'

const T = [
  ['net', 'Net demand', 'Demand minus transmission wind: the load left for gas, imports and storage'],
  ['demand', 'Demand', 'GB national demand (INDO)'],
  ['wind', 'Wind', 'Transmission-metered wind generation'],
  ['solar', 'Solar', 'GB solar generation (PV_Live estimate)'],
] as const

function FanPanel({ fc, k, name, sub, i }: { fc: Forecast; k: (typeof T)[number][0]; name: string; sub: string; i: number }) {
  const f = fc.targets[k]
  const option = useCallback((p: Palette) => fanOption(p, f, { raw: true, neso: true, obs: true, zoom: true, color: i === 0 ? p.accent : p.s[i === 2 ? 1 : i === 3 ? 2 : 0] }), [f, i])
  const hi = Math.max(...f.q50)
  const at = f.t[f.q50.indexOf(hi)]
  const gap = f.neso.map((v, j) => (v == null ? null : f.q50[j] - v)).filter((v): v is number => v != null)
  const mean = gap.length ? gap.reduce((a, b) => a + b, 0) / gap.length : null
  const title = `${name} peaks at ${fmt.gw(hi)} GW (${fmt.utc(at)})` + (mean != null ? `; we are ${fmt.signed(mean)} MW ${mean >= 0 ? 'above' : 'below'} NESO on average` : '')
  return (
    <Panel kicker={sub} title={title} units="GW · half-hourly · UTC · scroll to zoom" updated={fc.issue_time}
      note={<>Median with 10–90% and 25–75% bands. Dotted grey: before bias correction. Blue: NESO forecast as published at issue time. White: recent outturn.</>}>
      <Chart option={option} height={300} label={`${name} fan chart`} />
    </Panel>
  )
}

export default function Forecasts() {
  const { data: fc, error } = useData<Forecast | null>('forecast')
  const net = fc?.targets.net
  const rev = useMemo(() => {
    if (!net) return null
    const d = net.t.map((t, i) => [t, net.prev[i] == null ? null : (net.q50[i] - (net.prev[i] as number)) / 1000] as [string, number | null])
    return d.some((x) => x[1] != null) ? d : null
  }, [net])
  const revOption = useCallback((p: Palette): EChartsOption => {
    const b = base(p)
    return {
      ...b,
      xAxis: { ...(b.xAxis as object), type: 'time' },
      yAxis: { ...(b.yAxis as object), type: 'value' },
      tooltip: { ...(b.tooltip as object), valueFormatter: (v: unknown) => (v == null ? '–' : `${(v as number) > 0 ? '+' : ''}${(v as number).toFixed(2)} GW`) },
      series: [{
        name: 'Revision', type: 'bar', barWidth: '100%', data: rev!.map(([t, v]) => ({ value: [t, v], itemStyle: { color: v != null && v >= 0 ? p.up : p.down } })),
      }],
    }
  }, [rev])
  const mean = rev ? rev.filter((x) => x[1] != null).reduce((a, x) => a + (x[1] as number), 0) / rev.filter((x) => x[1] != null).length : null

  if (!fc) return (<><PageHead n="03" title="Forecasts" lede="Demand, wind, solar and net demand for the next ten days." /><Empty>{error ?? 'No live forecast yet.'}</Empty></>)
  return (
    <>
      <PageHead n="03" title="Forecasts" lede={`Run ${fc.nwp_run.replace('/', ' ')}, issued ${fmt.utc(fc.issue_time)}. Median, uncertainty band, and how it compares with NESO and with our forecast before bias correction.`} />
      <div className="grid gap-6 2xl:grid-cols-2">
        {T.map(([k, name, sub], i) => <FanPanel key={k} fc={fc} k={k} name={name} sub={sub} i={i} />)}
      </div>
      <Panel className="mt-6" kicker="Run-to-run revision" units="GW · this run minus previous run · green = tighter" updated={fc.issue_time}
        title={rev && mean != null ? `Net demand moved ${fmt.signed(mean * 1000)} MW on average since ${fc.prev_run?.replace('/', ' ') ?? 'the previous run'}` : 'Revision appears after the second live run'}>
        {rev ? <Chart option={revOption} height={220} label="Net demand revision by half hour" /> : <Empty>Only one live run so far.</Empty>}
      </Panel>
      <p className="mt-4 max-w-3xl text-xs text-faint">Days 8 to 10 are outside the backtested lead times. Solar radiation from ECMWF comes as 3- and 6-hourly means and is reshaped to half hours with a clear-sky curve.</p>
    </>
  )
}
