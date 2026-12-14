import { useCallback, useState } from 'react'
import { Chart, type Palette } from '../components/Chart'
import { PageHead } from '../components/Layout'
import { Empty, Panel } from '../components/Panel'
import { Tabs } from '../components/Tabs'
import { fmt, useData } from '../lib/data'
import { BLEND, modelsOption } from '../lib/models'
import type { Desk, LeagueRow } from '../lib/types'

const TARGETS = [['net', 'Net demand'], ['demand', 'Demand'], ['wind', 'Wind'], ['solar', 'Solar']] as const
const WINDOWS = [['30', 'Last 30 days'], ['90', 'Last 90 days']] as const
type T = (typeof TARGETS)[number][0]

function League({ rows, labels }: { rows: LeagueRow[]; labels: Record<string, string> }) {
  const leads = [...new Set(rows.map((r) => r.lead_day))].sort((a, b) => a - b)
  const models = Object.keys(labels).filter((m) => rows.some((r) => r.model === m))
  const cell = (m: string, l: number) => rows.find((r) => r.model === m && r.lead_day === l)
  const best = (l: number) => {
    const c = rows.filter((r) => r.lead_day === l && r.model !== BLEND)
    return c.length ? c.reduce((a, b) => (b.mae_bias < a.mae_bias ? b : a)).model : null
  }
  return (
    <div className="overflow-x-auto">
      <table className="min-w-[620px] text-[13px]">
        <thead>
          <tr className="border-b border-rule">
            <th className="label py-2.5 pl-3 pr-3">Model</th>
            {leads.map((l) => <th key={l} className="label py-2.5 pr-3 text-right">Day {l}</th>)}
          </tr>
        </thead>
        <tbody>
          {models.map((m) => (
            <tr key={m} className={`border-b border-rule last:border-0 ${m === BLEND ? 'bg-panel-2' : ''}`}>
              <td className="py-2.5 pl-3 pr-3">{labels[m]}</td>
              {leads.map((l) => {
                const c = cell(m, l)
                const top = best(l) === m
                return (
                  <td key={l} className="num py-2.5 pr-3 text-right" title={c ? `before correction ${fmt.mw(c.mae_raw)} MW · mean bias ${fmt.signed(c.bias_mean)} MW · ${c.n.toLocaleString('en-GB')} half hours` : 'no forecast at this lead'}>
                    {c ? <span className={top ? 'font-semibold text-accent' : ''}>{fmt.mw(c.mae_bias)}</span> : <span className="text-faint">–</span>}
                    {c && <div className="text-[10.5px] text-faint">{fmt.mw(c.mae_raw)}</div>}
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

export default function Models() {
  const { data: desk, error } = useData<Desk | null>('desk')
  const [tgt, setTgt] = useState<T>('wind')
  const [win, setWin] = useState<'30' | '90'>('30')
  const option = useCallback((p: Palette) => modelsOption(p, desk!, tgt), [desk, tgt])
  if (!desk) return <><PageHead n="02" title="Models" lede="Four weather models, one conversion to power, scored the same way." /><Empty>{error ?? 'No multi-model run yet.'}</Empty></>

  const labels = Object.fromEntries(desk.models.map((m) => [m.id, m.label]))
  const name = TARGETS.find(([k]) => k === tgt)![1]
  const rows = desk.league.filter((r) => r.target === tgt && r.window_days === Number(win))
  const d1 = rows.filter((r) => r.lead_day === 1 && r.model !== BLEND).sort((a, b) => a.mae_bias - b.mae_bias)
  const blend1 = rows.find((r) => r.lead_day === 1 && r.model === BLEND)
  const leagueTitle = d1.length
    ? `${name}: ${labels[d1[0].model]} has the lowest day-1 error over ${win} days (${fmt.mw(d1[0].mae_bias)} MW)${blend1 ? `; the blend scores ${fmt.mw(blend1.mae_bias)} MW` : ''}`
    : `${name}: not enough scored forecasts yet`
  const s = desk.series[tgt]
  const spread = s.t.map((_, i) => (s.hi[i] != null && s.lo[i] != null ? (s.hi[i] as number) - (s.lo[i] as number) : 0))
  const iMax = spread.indexOf(Math.max(...spread))
  const chartTitle = spread.length
    ? `${name}: models are furthest apart on ${fmt.utc(s.t[iMax])}, by ${fmt.gw(spread[iMax])} GW`
    : `${name} by model`

  return (
    <>
      <PageHead n="02" title="Models" lede="Four weather models, one conversion to power, scored the same way. Where they agree, and which has been right lately." />
      <Tabs value={tgt} onChange={setTgt} options={TARGETS} />
      <Panel kicker="Latest run of each model" title={chartTitle} units="GW · hourly · UTC · after bias correction" updated={desk.issue_time}
        note="Each weather model is converted to power by the same fitted models, then corrected for its own recent bias. Blend: plain mean of the models, not fitted.">
        <Chart option={option} height={360} label={`${name} forecast by weather model`} />
      </Panel>

      <div className="mt-8"><Tabs value={win} onChange={setWin} options={WINDOWS} /></div>
      <Panel kicker="Verification league table" title={leagueTitle} units="mean absolute error, MW · large figure after bias correction, small figure before · lower is better" updated={desk.issue_time}
        note="Scored against outturn on the half hours that every model forecast, so the comparison is like for like. Best single model per lead day is highlighted. Forecast age: lead day N is the forecast as it stood 24 × N hours before the half hour.">
        {rows.length ? <League rows={rows} labels={labels} /> : <Empty>No scored forecasts in this window.</Empty>}
      </Panel>
    </>
  )
}
