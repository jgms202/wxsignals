import type { EChartsOption } from 'echarts'
import { useCallback, useState } from 'react'
import { base, Chart, type Palette } from '../components/Chart'
import { PageHead } from '../components/Layout'
import { Empty, Panel } from '../components/Panel'
import { Tabs } from '../components/Tabs'
import { linesOption } from '../lib/charts'
import { useData } from '../lib/data'
import type { Skill as SkillT, SkillRow } from '../lib/types'

const TARGETS = [['net', 'Net demand'], ['demand', 'Demand'], ['wind', 'Wind'], ['solar', 'Solar']] as const
const STAGES = [
  ['mae_q50', 'Final'], ['mae_bias', '+ rolling bias'], ['mae_qm', '+ quantile map'], ['mae_raw', 'Before correction'],
  ['mae_neso', 'NESO'], ['mae_persistence', 'Persistence'], ['mae_climatology', 'Climatology'],
] as const
const num = (r: SkillRow | undefined, k: string) => (r && typeof r[k] === 'number' ? (r[k] as number) : null)

export default function Skill() {
  const { data, error } = useData<SkillT | null>('skill')
  const [tgt, setTgt] = useState<(typeof TARGETS)[number][0]>('net')
  const rows = data?.skill[tgt] ?? []
  const name = TARGETS.find((t) => t[0] === tgt)![1]
  const leads = rows.map((r) => r.lead_day)

  const mae = useCallback((p: Palette) => {
    const col = [p.accent, p.s[2], p.s[2], p.s[3], p.s[1], p.faint, p.faint]
    return linesOption(p, STAGES.filter(([k]) => rows.some((r) => num(r, k) != null)).map(([k, label]) => {
      const i = STAGES.findIndex((s) => s[0] === k)
      return { name: label, x: leads, y: rows.map((r) => num(r, k)), color: col[i], dash: i === 2 || i === 3 || i === 6, width: i === 0 ? 2.2 : 1.3 }
    }), { xName: 'lead day', yName: 'MAE, MW', unit: ' MW', zero: true })
  }, [rows, leads])

  const prob = useCallback((p: Palette) => linesOption(p, [
    { name: 'CRPS (probabilistic)', x: leads, y: rows.map((r) => num(r, 'crps')), color: p.accent, width: 2.2 },
    { name: 'MAE of the median', x: leads, y: rows.map((r) => num(r, 'mae_q50')), color: p.s[3], dash: true },
  ], { xName: 'lead day', yName: 'MW', unit: ' MW', zero: true }), [rows, leads])

  const pit = useCallback((p: Palette): EChartsOption => {
    const b = base(p)
    const want = [0.1, 0.15, 0.25, 0.25, 0.15, 0.1]
    const cats = ['<10', '10–25', '25–50', '50–75', '75–90', '>90']
    const pick = [1, 3, 7].map((l) => rows.find((r) => r.lead_day === l)).filter((r): r is SkillRow => !!r)
    return {
      ...b,
      xAxis: { ...(b.xAxis as object), type: 'category', data: cats, name: 'forecast quantile bin the outturn fell in', nameLocation: 'middle', nameGap: 26 } as never,
      yAxis: { ...(b.yAxis as object), type: 'value', axisLabel: { ...(b.yAxis as { axisLabel: object }).axisLabel, formatter: (v: number) => `${Math.round(v * 100)}%` } as never },
      grid: { left: 8, right: 16, top: 30, bottom: 24, containLabel: true },
      tooltip: { ...(b.tooltip as object), valueFormatter: (v: unknown) => `${((v as number) * 100).toFixed(1)}%` },
      series: [
        ...pick.map((r, i) => ({ name: `Lead ${r.lead_day}`, type: 'bar' as const, data: r.pit_bins, barGap: '8%', itemStyle: { color: [p.accent, p.s[1], p.s[2]][i] } })),
        { name: 'Perfectly calibrated', type: 'line' as const, step: 'middle' as const, data: want, symbol: 'none', lineStyle: { color: p.text, width: 1, type: [4, 3] }, itemStyle: { color: p.text } },
      ],
    }
  }, [rows])

  const cov = useCallback((p: Palette) => {
    const o = linesOption(p, [
      { name: 'Observed coverage of the 10–90% band', x: leads, y: rows.map((r) => (num(r, 'coverage_10_90') ?? 0) * 100), color: p.accent, width: 2.2 },
      { name: 'Target (80%)', x: leads, y: leads.map(() => 80), color: p.text, dash: true, width: 1 },
    ], { xName: 'lead day', yName: '%', unit: '%', digits: 1 })
    ;(o.yAxis as { min: number; max: number }).min = 60
    ;(o.yAxis as { min: number; max: number }).max = 100
    return o
  }, [rows, leads])

  const roll = data?.rolling?.[tgt]
  const rolling = useCallback((p: Palette) => linesOption(p, [
    { name: 'Final', x: roll!.day, y: roll!.final, color: p.accent, width: 1.8 },
    { name: 'Before correction', x: roll!.day, y: roll!.raw, color: p.s[3], dash: true },
    ...(roll!.neso.some((v) => v != null) ? [{ name: 'NESO', x: roll!.day, y: roll!.neso, color: p.s[1] }] : []),
  ], { time: true, yName: 'MAE, MW', unit: ' MW', zero: true }), [roll])

  if (!data) return (<><PageHead n="03" title="Skill" lede="Forecast error by lead time, against baselines." /><Empty>{error ?? 'No skill report yet.'}</Empty></>)

  const r1 = rows.find((r) => r.lead_day === 1)
  const f1 = num(r1, 'mae_q50'), raw1 = num(r1, 'mae_raw'), neso1 = num(r1, 'mae_neso'), onN = num(r1, 'mae_q50_on_neso_rows'), per1 = num(r1, 'mae_persistence')
  const gain = f1 != null && raw1 != null ? Math.round((1 - f1 / raw1) * 100) : null
  const vsNeso = onN != null && neso1 != null ? (onN < neso1 ? `beats NESO (${Math.round(onN)} vs ${Math.round(neso1)} MW)` : `does not beat NESO (${Math.round(onN)} vs ${Math.round(neso1)} MW)`) : 'NESO publishes no comparable forecast'
  const outer = r1 ? r1.pit_bins[0] + r1.pit_bins[5] : null
  const covs = rows.map((r) => num(r, 'coverage_10_90') ?? 0)
  const covTxt = covs.length ? `${Math.round(Math.min(...covs) * 100)}–${Math.round(Math.max(...covs) * 100)}%` : '–'

  return (
    <>
      <PageHead n="03" title="Skill" lede={`Walk-forward verification, forecasts issued ${data.period}. Models are refit each month on earlier data only. Lead day 1 is 0 to 24 hours after issue.`} />
      <Tabs value={tgt} onChange={setTgt} options={TARGETS} />
      <div className="grid gap-6 xl:grid-cols-2">
        <Panel kicker="Point forecast" units="mean absolute error, MW · lower is better"
          title={`${name}: post-processing ${gain != null && gain >= 0 ? `cuts day-1 error by ${gain}%` : `adds ${-(gain ?? 0)}% to day-1 error`} against the uncorrected forecast; at day 1 the final forecast ${vsNeso}`}
          note={<>NESO is compared on the half hours it covers only. Persistence = same half hour on the latest day known at issue{per1 != null ? ` (${Math.round(per1)} MW at day 1)` : ''}.</>}>
          <Chart option={mae} height={320} label="MAE by lead day for each stage and baseline" />
        </Panel>
        <Panel kicker="Probabilistic forecast" units="CRPS, MW · lower is better"
          title={`${name}: CRPS grows from ${Math.round(num(r1, 'crps') ?? 0).toLocaleString('en-GB')} MW at day 1 to ${Math.round(num(rows[rows.length - 1], 'crps') ?? 0).toLocaleString('en-GB')} MW at day ${rows[rows.length - 1]?.lead_day ?? '–'}`}
          note="CRPS is approximated from five quantiles (10, 25, 50, 75, 90%). It is in the same units as MAE; a point forecast's CRPS equals its MAE.">
          <Chart option={prob} height={320} label="CRPS by lead day" />
        </Panel>
        <Panel kicker="Calibration" units="share of outturns per quantile bin"
          title={`${name}: ${outer == null ? 'calibration' : outer > 0.27 ? `bands are too narrow at day 1 (${Math.round(outer * 100)}% of outturns fall outside 10–90%, target 20%)` : outer < 0.13 ? `bands are too wide at day 1 (${Math.round(outer * 100)}% fall outside 10–90%, target 20%)` : `close to calibrated at day 1 (${Math.round(outer * 100)}% fall outside 10–90%, target 20%)`}`}
          note="A PIT histogram on the six bins the five quantiles define. Too many in the outer bins means the band is too narrow.">
          <Chart option={pit} height={300} label="PIT histogram" />
        </Panel>
        <Panel kicker="Reliability" units="% of outturns inside the 10–90% band"
          title={`${name}: the 10–90% band holds ${covTxt} of outturns across leads; the target is 80%`}>
          <Chart option={cov} height={300} label="Coverage of the 10 to 90% band by lead day" />
        </Panel>
      </div>
      <Panel className="mt-6" kicker="Rolling 30-day skill, lead day 1" units="MAE, MW" title={`${name}: day-1 error through time`}
        note="Each point is the mean absolute error over the previous 30 days.">
        {roll ? <Chart option={rolling} height={260} label="Rolling 30 day MAE" /> : <Empty>No rolling series.</Empty>}
      </Panel>
    </>
  )
}
