import type { EChartsOption } from 'echarts'
import { useCallback, useState } from 'react'
import { base, Chart, type Palette } from '../components/Chart'
import { PageHead } from '../components/Layout'
import { Empty, Panel } from '../components/Panel'
import { Tabs } from '../components/Tabs'
import { rgba } from '../lib/charts'
import { fmt, useData } from '../lib/data'
import type { Backtest as BT, SignalResult, StratStats } from '../lib/types'

const SIG = [
  ['surprise', 'Surprise vs NESO'], ['surprise_wind', 'Wind surprise'], ['revision', 'Revision'], ['tightness', 'Tightness'],
] as const
type Key = (typeof SIG)[number][0]
const label = (k: string) => SIG.find((s) => s[0] === k)?.[1] ?? k

export function verdict(s: StratStats): { text: string; tone: 'up' | 'down' | 'muted' } {
  if (s.total_gbp == null || s.shuffle_p_value == null) return { text: 'Not enough data', tone: 'muted' }
  if (s.shuffle_p_value < 0.05 && s.total_gbp > 0) return { text: 'Beats zero skill', tone: 'up' }
  if (s.total_gbp > 0 && s.shuffle_p_value < 0.2) return { text: 'Weak, not significant', tone: 'muted' }
  return { text: 'No edge', tone: 'down' }
}
const tone = { up: 'text-up', down: 'text-down', muted: 'text-muted' }

function Equity({ r, name, updated }: { r: SignalResult; name: string; updated?: string }) {
  const option = useCallback((p: Palette): EChartsOption => {
    const b = base(p)
    const e = r.equity
    const band = e.p05 && e.p95 ? [
      { name: 'lo', type: 'line' as const, stack: 'z', data: e.day.map((d, i) => [d, e.p05![i]]), symbol: 'none', lineStyle: { opacity: 0 }, silent: true, tooltip: { show: false } },
      { name: 'Zero skill, 5–95%', type: 'line' as const, stack: 'z', data: e.day.map((d, i) => [d, e.p95![i] - e.p05![i]]), symbol: 'none', lineStyle: { opacity: 0 }, areaStyle: { color: rgba(p.s[3], 0.18) }, itemStyle: { color: p.s[3] }, silent: true, tooltip: { show: false } },
      { name: 'Zero skill, median', type: 'line' as const, data: e.day.map((d, i) => [d, e.p50![i]]), symbol: 'none', lineStyle: { color: p.s[3], width: 1, type: [4, 3] as number[] }, itemStyle: { color: p.s[3] } },
    ] : []
    return {
      ...b,
      legend: { ...(b.legend as object), data: ['Paper strategy', 'Zero skill, 5–95%', 'Zero skill, median'] },
      xAxis: { ...(b.xAxis as object), type: 'time' },
      yAxis: { ...(b.yAxis as object), type: 'value', axisLabel: { ...(b.yAxis as { axisLabel: object }).axisLabel, formatter: (v: number) => `${(v / 1000).toFixed(0)}k` } as never },
      tooltip: { ...(b.tooltip as object), valueFormatter: (v: unknown) => fmt.gbp(v as number) },
      series: [...band, { name: 'Paper strategy', type: 'line', data: e.day.map((d, i) => [d, e.cum_pnl[i]]), symbol: 'none', lineStyle: { color: p.accent, width: 1.8 }, itemStyle: { color: p.accent } }],
    }
  }, [r])
  const s = r.strategy
  const v = verdict(s)
  const title = s.total_gbp == null ? `${name}: not enough data`
    : `${name}: ${fmt.gbp(s.total_gbp)} over ${s.days} days, ${v.tone === 'up' ? 'above' : 'inside'} the zero-skill range (p = ${s.shuffle_p_value?.toFixed(3)})`
  return (
    <Panel kicker="Equity curve vs shuffled baseline" title={title} units="cumulative paper P&L, £ · 10 MW limit · £1/MWh cost" updated={updated}
      note="Grey band: 1,000 runs with the same signal shuffled across days. A curve inside the band is what luck looks like.">
      {r.equity.day.length ? <Chart option={option} height={320} label={`${name} equity curve`} /> : <Empty>No trades.</Empty>}
    </Panel>
  )
}

function ByLead({ r, name }: { r: SignalResult; name: string }) {
  const option = useCallback((p: Palette): EChartsOption => {
    const b = base(p)
    const x = r.by_lead.map((a) => String(a.lead_day))
    return {
      ...b,
      xAxis: { ...(b.xAxis as object), type: 'category', data: x, name: 'lead day', nameLocation: 'middle', nameGap: 26 } as never,
      yAxis: { ...(b.yAxis as object), type: 'value', min: 0.3, max: 0.7, axisLabel: { ...(b.yAxis as { axisLabel: object }).axisLabel, formatter: (v: number) => `${Math.round(v * 100)}%` } as never },
      grid: { left: 8, right: 16, top: 30, bottom: 24, containLabel: true },
      tooltip: {
        ...(b.tooltip as object),
        formatter: (ps: unknown) => {
          const i = (ps as { dataIndex: number }[])[0].dataIndex
          const a = r.by_lead[i]
          return `lead day ${a.lead_day} · ${a.n} days<br/>hit rate ${(a.hit_rate * 100).toFixed(1)}% (${(a.hit_lo * 100).toFixed(0)}–${(a.hit_hi * 100).toFixed(0)}%)<br/>Pearson ${a.pearson.toFixed(3)} (p ${a.pearson_p.toFixed(3)})<br/>Spearman ${a.spearman.toFixed(3)} (p ${a.spearman_p.toFixed(3)})`
        },
      },
      series: [
        { name: '95% interval', type: 'custom', data: r.by_lead.map((a, i) => [i, a.hit_lo, a.hit_hi]), itemStyle: { color: p.muted },
          renderItem: (_: unknown, api: { value: (i: number) => number; coord: (v: number[]) => number[]; style: () => object }) => {
            const lo = api.coord([api.value(0), api.value(1)]), hi = api.coord([api.value(0), api.value(2)])
            return { type: 'group', children: [
              { type: 'line', shape: { x1: lo[0], y1: lo[1], x2: hi[0], y2: hi[1] }, style: { stroke: p.muted, lineWidth: 1 } },
              { type: 'line', shape: { x1: lo[0] - 5, y1: lo[1], x2: lo[0] + 5, y2: lo[1] }, style: { stroke: p.muted, lineWidth: 1 } },
              { type: 'line', shape: { x1: hi[0] - 5, y1: hi[1], x2: hi[0] + 5, y2: hi[1] }, style: { stroke: p.muted, lineWidth: 1 } },
            ] }
          } } as never,
        { name: 'Directional hit rate', type: 'scatter', symbolSize: 9, data: r.by_lead.map((a) => a.hit_rate), itemStyle: { color: p.accent },
          markLine: { silent: true, symbol: 'none', lineStyle: { color: p.text, type: [4, 3], width: 1 }, label: { show: false }, data: [{ yAxis: 0.5 }] } },
      ],
    }
  }, [r])
  const sig = r.by_lead.filter((a) => a.hit_lo > 0.5)
  const title = !r.by_lead.length ? `${name}: no data by lead`
    : sig.length ? `${name}: direction is right more often than chance at lead day${sig.length > 1 ? 's' : ''} ${sig.map((a) => a.lead_day).join(', ')}`
    : `${name}: the hit rate is not distinguishable from 50% at any lead`
  return (
    <Panel kicker="Does the sign of the signal match the sign of the price move?" title={title} units="hit rate on daily means · Wilson 95% interval"
      note="Target: system price minus Market Index price, daily mean. Days, not half hours, are the sample: half hours within a day move together.">
      {r.by_lead.length ? <Chart option={option} height={300} label={`${name} hit rate by lead`} /> : <Empty>No data.</Empty>}
    </Panel>
  )
}

function Metrics({ bt }: { bt: BT }) {
  return (
    <div className="overflow-x-auto border border-rule bg-panel">
      <table className="min-w-[760px] text-[13px]">
        <thead>
          <tr className="label border-b border-rule">
            {['Signal', 'Verdict', 'P&L', 'Sharpe', 'Max drawdown', 'Day hit rate', 'Turnover', 'Zero-skill 95%', 'p'].map((h, i) => (
              <th key={h} className={`px-4 py-3 ${i > 1 ? 'text-right' : ''}`}>{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {Object.entries(bt.signals).map(([k, r]) => {
            const s = r.strategy, v = verdict(s)
            return (
              <tr key={k} className="num border-b border-rule last:border-0">
                <td className="px-4 py-3 font-sans">{label(k)}</td>
                <td className={`px-4 py-3 font-sans ${tone[v.tone]}`}>{v.text}</td>
                <td className={`px-4 py-3 text-right ${(s.total_gbp ?? 0) >= 0 ? 'text-up' : 'text-down'}`}>{fmt.gbp(s.total_gbp)}</td>
                <td className="px-4 py-3 text-right">{s.sharpe?.toFixed(2) ?? '–'}</td>
                <td className="px-4 py-3 text-right">{fmt.gbp(s.max_drawdown_gbp)}</td>
                <td className="px-4 py-3 text-right">{fmt.pct(s.day_hit_rate, 1)}</td>
                <td className="px-4 py-3 text-right">{s.turnover?.toFixed(3) ?? '–'}</td>
                <td className="px-4 py-3 text-right text-muted">{fmt.gbp(s.shuffle_total_p95)}</td>
                <td className="px-4 py-3 text-right">{s.shuffle_p_value?.toFixed(3) ?? '–'}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}

function Splits({ r }: { r: SignalResult }) {
  const groups = [['season', 'Season'], ['year', 'Year'], ['wind_regime', 'Wind regime']] as const
  return (
    <div className="grid gap-6 md:grid-cols-3">
      {groups.map(([g, t]) => (
        <div key={g} className="border border-rule bg-panel p-4">
          <div className="label mb-3">{t}</div>
          <table className="text-[13px]">
            <tbody>
              {Object.entries(r.splits[g]).map(([k, s]) => (
                <tr key={k} className="num border-b border-rule last:border-0">
                  <td className="py-2 font-sans">{k}</td>
                  <td className={`py-2 text-right ${(s.total_gbp ?? 0) >= 0 ? 'text-up' : 'text-down'}`}>{fmt.gbp(s.total_gbp)}</td>
                  <td className="py-2 pl-3 text-right text-muted">{s.sharpe != null ? `S ${s.sharpe.toFixed(1)}` : ''}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ))}
    </div>
  )
}

export default function Backtest() {
  const { data: bt, error } = useData<BT | null>('backtest')
  const { data: held } = useData<BT | null>('heldout')
  const [k, setK] = useState<Key>('surprise')
  if (!bt) return (<><PageHead n="05" title="Signal test" lede="Do the signals line up with price moves?" /><Empty>{error ?? 'No backtest yet.'}</Empty></>)
  const r = bt.signals[k]
  const good = Object.values(bt.signals).filter((x) => verdict(x.strategy).tone === 'up').length
  return (
    <>
      <PageHead n="05" title="Signal test" lede={`${good} of ${Object.keys(bt.signals).length} signals beat a zero-skill baseline in development (${bt.period.from} to ${bt.period.to}). Point-in-time data, monthly walk-forward, no parameter fitted to prices.`} />
      <Metrics bt={bt} />
      <p className="mb-8 mt-3 max-w-3xl text-xs text-faint">
        Paper position: up to {bt.config.position_limit_mw} MW in the system price minus Market Index spread, sized by the signal, {fmt.gbp(bt.config.cost_gbp_per_mwh)}/MWh cost.
        The Market Index is not a price that could be dealt at issue time, so this tests information, not an executable trade.
      </p>
      <Tabs value={k} onChange={setK} options={SIG} />
      <div className="grid gap-6 xl:grid-cols-2">
        <Equity r={r} name={label(k)} />
        <ByLead r={r} name={label(k)} />
      </div>
      <div className="mb-3 mt-8 label">Where it works and where it fails · {label(k)}</div>
      <Splits r={r} />

      <div className="mt-12 border-t-2 border-accent pt-6">
        <div className="label text-accent">Held-out period</div>
        {held ? (
          <>
            <p className="display mt-2 max-w-3xl text-lg font-medium">
              Evaluated once, on {fmt.utc(held.first_run?.utc)}, at commit <span className="num">{held.first_run?.git_sha.slice(0, 7)}</span>. {held.period.from} to {held.period.to}; never used for any choice above.
            </p>
            <div className="mt-5"><Metrics bt={held} /></div>
            <div className="mt-6 grid gap-6 xl:grid-cols-2">
              <Equity r={held.signals[k]} name={`${label(k)}, held out`} updated={held.first_run?.utc} />
              <ByLead r={held.signals[k]} name={`${label(k)}, held out`} />
            </div>
          </>
        ) : <p className="mt-2 text-[13px] text-muted">Not evaluated yet. It is run once, after the development results are final.</p>}
      </div>
    </>
  )
}
