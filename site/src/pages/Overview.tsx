import { useCallback } from 'react'
import { Link } from 'react-router-dom'
import { Chart, type Palette } from '../components/Chart'
import { PageHead } from '../components/Layout'
import { Empty, Panel, Stat } from '../components/Panel'
import { fanOption } from '../lib/charts'
import { fmt, useData } from '../lib/data'
import type { Forecast, Live, Meta } from '../lib/types'

const DOW = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
const dayLabel = (d: string) => {
  const x = new Date(d + 'T00:00:00Z')
  return `${DOW[x.getUTCDay()]} ${x.getUTCDate()}`
}

type Daily = Forecast['daily'][number] & { surprise?: number | null; surprise_wind?: number | null }

/** Lead-time ribbon: one cell per delivery day, shaded by value. */
function Ribbon({ label, days, value, text, diverging }: {
  label: string; days: Daily[]; value: (d: Daily) => number | null; text: (d: Daily) => string; diverging?: boolean
}) {
  return (
    <div className="grid items-center gap-x-3" style={{ gridTemplateColumns: `92px repeat(${days.length}, minmax(0,1fr))` }}>
      <div className="label truncate">{label}</div>
      {days.map((d) => {
        const v = value(d)
        const a = v == null ? 0 : Math.min(1, Math.abs(v))
        const bg = v == null ? 'transparent'
          : diverging ? `color-mix(in srgb, var(${v >= 0 ? '--up' : '--down'}) ${Math.round(a * 55)}%, transparent)`
          : `color-mix(in srgb, var(--accent) ${Math.round(a * 70)}%, transparent)`
        return (
          <div key={d.day} title={`${d.day}: ${text(d)}`}
            className={`num flex h-9 items-center justify-center border-l border-ink text-[11px] ${d.backtested ? '' : 'opacity-60'}`}
            style={{ background: bg }}>
            {text(d)}
          </div>
        )
      })}
    </div>
  )
}

export default function Overview() {
  const { data: meta } = useData<Meta>('meta')
  const { data: fc, error } = useData<Forecast | null>('forecast')
  const { data: live } = useData<Live>('live')
  const net = fc?.targets.net
  const option = useCallback((p: Palette) => fanOption(p, net!, { obs: true, neso: true }), [net])

  const days = (fc?.daily ?? []) as Daily[]
  const peak = days.length ? days.reduce((a, b) => (b.net_peak > a.net_peak ? b : a)) : undefined
  const low = days.length ? days.reduce((a, b) => (b.net_mean < a.net_mean ? b : a)) : undefined
  const title = peak && low
    ? `Net demand peaks at ${fmt.gw(peak.net_peak)} GW on ${dayLabel(peak.day)}; ${dayLabel(low.day)} is the slackest day at ${fmt.gw(low.net_mean)} GW mean`
    : 'Net demand outlook'

  const sigs = days.flatMap((d) => [
    d.surprise != null ? { day: d.day, name: 'Surprise vs NESO', v: d.surprise, z: d.surprise / 2000, unit: 'MW' } : null,
    d.surprise_wind != null ? { day: d.day, name: 'Wind surprise vs NESO', v: d.surprise_wind, z: d.surprise_wind / 2000, unit: 'MW' } : null,
    d.revision != null ? { day: d.day, name: 'Revision since last run', v: d.revision, z: d.revision / 2000, unit: 'MW' } : null,
    d.tightness != null ? { day: d.day, name: 'Tightness', v: d.tightness, z: (d.tightness - 0.5) * 2, unit: 'pct' } : null,
  ]).filter((x): x is NonNullable<typeof x> => x != null).sort((a, b) => Math.abs(b.z) - Math.abs(a.z)).slice(0, 6)

  const s = live?.summary
  return (
    <>
      <PageHead n="01" title="Overview" lede="How tight will the GB power system be over the next ten days, and where do we differ from the system operator?" />

      <div className="mb-6 grid grid-cols-2 gap-x-4 gap-y-6 border border-rule bg-panel p-4 sm:p-5 lg:grid-cols-4">
        <Stat label="Latest run" value={fc ? fc.nwp_run.split('/')[1]?.slice(5).replace('T', ' ') ?? '–' : '–'}
          sub={fc ? `${fc.nwp_run.split('/')[0].toUpperCase()} · issued ${fmt.ago(fc.issue_time)}` : 'no live run yet'} tone="accent" />
        <Stat label="Peak net demand" value={fmt.gw(peak?.net_peak)} unit="GW"
          sub={peak ? `${dayLabel(peak.day)} · ${fmt.gw(peak.net_peak_q10)}–${fmt.gw(peak.net_peak_q90)} (10–90%)` : undefined} />
        <Stat label="Data status" value={meta ? (meta.stale ? 'STALE' : 'LIVE') : '–'} tone={meta?.stale ? 'down' : 'up'}
          sub={meta ? `${meta.freshness.filter((f) => f.ok).length}/${meta.freshness.length} sources on time` : undefined} />
        <Stat label="Live paper P&L" value={s?.n_scored ? fmt.gbp(s.total_gbp) : '–'}
          tone={s?.total_gbp == null ? undefined : s.total_gbp >= 0 ? 'up' : 'down'}
          sub={s ? `${s.n_signals.toLocaleString('en-GB')} signals logged · ${s.n_scored.toLocaleString('en-GB')} scored` : undefined} />
      </div>

      <div className="grid gap-6 xl:grid-cols-[1fr_340px]">
        <Panel kicker="Net demand = demand − wind" title={title} units="GW · half-hourly · UTC" updated={fc?.issue_time}
          note={<>Band: 10–90% and 25–75% from past forecast errors. Blue: NESO, where published. <Link to="/forecasts" className="text-text underline decoration-rule-strong underline-offset-4">All variables →</Link></>}>
          {net ? <Chart option={option} height={340} label="Net demand fan chart for the next ten days" /> : <Empty>{error ?? 'No live forecast yet. The first scheduled run will fill this.'}</Empty>}
        </Panel>

        <Panel kicker="Signals" title={sigs.length ? `Strongest: ${sigs[0].name.toLowerCase()} for ${dayLabel(sigs[0].day)}` : 'Top signals'} units="positive = tighter system" updated={fc?.issue_time}>
          {sigs.length ? (
            <table className="text-[13px]">
              <tbody>
                {sigs.map((x) => (
                  <tr key={x.day + x.name} className="border-b border-rule last:border-0">
                    <td className="num py-2.5 pl-2 pr-3 text-muted">{dayLabel(x.day)}</td>
                    <td className="py-2.5 pr-3">{x.name}</td>
                    <td className={`num py-2.5 pr-2 text-right ${x.z >= 0 ? 'text-up' : 'text-down'}`}>
                      {x.unit === 'pct' ? `P${Math.round(x.v * 100)}` : fmt.signed(x.v)}
                      {x.unit === 'MW' && <span className="ml-1 text-[10px] text-faint">MW</span>}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : <Empty>No signals yet.</Empty>}
        </Panel>
      </div>

      <Panel className="mt-6" kicker="Lead-time ribbon" title="Day by day: level, tightness and what changed since the last run" units="daily means · faded = beyond backtested leads (8+ days)" updated={fc?.issue_time}>
        {days.length ? (
          <div className="overflow-x-auto px-2 pb-1">
            <div className="min-w-[640px] space-y-1">
              <div className="grid gap-x-3" style={{ gridTemplateColumns: `92px repeat(${days.length}, minmax(0,1fr))` }}>
                <div />
                {days.map((d) => <div key={d.day} className="label pb-1 text-center">{dayLabel(d.day)}</div>)}
              </div>
              <Ribbon label="Net GW" days={days} value={(d) => (d.net_mean - 5000) / 30000} text={(d) => fmt.gw(d.net_mean)} />
              <Ribbon label="Wind GW" days={days} value={(d) => d.wind_mean / 20000} text={(d) => fmt.gw(d.wind_mean)} />
              <Ribbon label="Tightness" days={days} diverging value={(d) => (d.tightness == null ? null : (d.tightness - 0.5) * 2)} text={(d) => (d.tightness == null ? '–' : `P${Math.round(d.tightness * 100)}`)} />
              <Ribbon label="Revision" days={days} diverging value={(d) => (d.revision == null ? null : d.revision / 3000)} text={(d) => (d.revision == null ? '–' : fmt.signed(d.revision / 1000, 1))} />
            </div>
          </div>
        ) : <Empty>No forecast yet.</Empty>}
      </Panel>

      <div className="mt-6 grid gap-6 md:grid-cols-3">
        {[
          ['/skill', 'Skill', 'Does the forecast beat its own uncorrected version, persistence and NESO?'],
          ['/backtest', 'Backtest', 'Do the signals line up with price moves? Shown against a zero-skill baseline.'],
          ['/live', 'Live record', 'Every signal, logged before the outcome, with the git commit that timestamps it.'],
        ].map(([to, t, d]) => (
          <Link key={to} to={to} className="group border border-rule bg-panel p-5 no-underline hover:border-rule-strong">
            <div className="label text-accent">{t}</div>
            <p className="mt-2 text-[13px] leading-relaxed text-muted group-hover:text-text">{d}</p>
          </Link>
        ))}
      </div>
    </>
  )
}
