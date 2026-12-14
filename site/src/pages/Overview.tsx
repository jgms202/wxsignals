import { useCallback } from 'react'
import { Link } from 'react-router-dom'
import { Chart, type Palette } from '../components/Chart'
import { PageHead } from '../components/Layout'
import { Empty, Panel, Stat } from '../components/Panel'
import { fanOption } from '../lib/charts'
import { fmt, useData } from '../lib/data'
import { BLEND, modelsOption } from '../lib/models'
import type { Desk, DeskCell, DeskDay, Forecast, Meta } from '../lib/types'

const DOW = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat']
const dayLabel = (d: string) => {
  const x = new Date(d + 'T00:00:00Z')
  return `${DOW[x.getUTCDay()]} ${x.getUTCDate()}`
}

/** One row of the day-by-day board: a cell per delivery day, shaded by value. */
function Ribbon({ label, days, value, text, diverging }: {
  label: string; days: DeskDay[]; value: (d: DeskDay) => number | null; text: (d: DeskDay) => string; diverging?: boolean
}) {
  return (
    <div className="grid items-center gap-x-3" style={{ gridTemplateColumns: `104px repeat(${days.length}, minmax(0,1fr))` }}>
      <div className="label truncate">{label}</div>
      {days.map((d) => {
        const v = value(d)
        const a = v == null ? 0 : Math.min(1, Math.abs(v))
        const bg = v == null ? 'transparent'
          : diverging ? `color-mix(in srgb, var(${v >= 0 ? '--up' : '--down'}) ${Math.round(a * 55)}%, transparent)`
          : `color-mix(in srgb, var(--accent) ${Math.round(a * 70)}%, transparent)`
        return (
          <div key={d.day} title={`${d.day}: ${text(d)}`} className="num flex h-9 items-center justify-center border-l border-ink text-[11px]" style={{ background: bg }}>
            {text(d)}
          </div>
        )
      })}
    </div>
  )
}

export default function Overview() {
  const { data: meta } = useData<Meta>('meta')
  const { data: desk, error: deskErr } = useData<Desk | null>('desk')
  const { data: fc } = useData<Forecast | null>('forecast')
  const mm = useCallback((p: Palette) => modelsOption(p, desk!, 'net'), [desk])
  const net = fc?.targets.net
  const fan = useCallback((p: Palette) => fanOption(p, net!, { obs: true, neso: true }), [net])

  const days = desk?.daily ?? []
  const b = (d: DeskDay): DeskCell => d.by_model[BLEND] ?? {}
  const week = days.slice(0, 7)
  const peak = week.length ? week.reduce((x, y) => ((b(y).net_peak ?? 0) > (b(x).net_peak ?? 0) ? y : x)) : undefined
  const split = days.filter((d) => d.wind_spread != null)
  const worst = split.length ? split.reduce((x, y) => ((y.wind_spread ?? 0) > (x.wind_spread ?? 0) ? y : x)) : undefined
  const nModels = desk ? desk.models.filter((m) => m.id !== BLEND).length : 0
  const hasChange = days.some((d) => b(d).d_net != null)
  const mmTitle = worst
    ? `Net demand by weather model: the widest wind split is ${dayLabel(worst.day)}, ${fmt.gw(worst.wind_spread)} GW between models`
    : 'Net demand by weather model'

  return (
    <>
      <PageHead n="01" title="Desk" lede="GB power weather for the next ten days: what the models say, what changed since the last run, and how far they agree." />

      <div className="mb-6 grid grid-cols-2 gap-x-4 gap-y-6 border border-rule bg-panel p-4 sm:p-5 lg:grid-cols-4">
        <Stat label="Latest snapshot" value={desk ? fmt.utc(desk.issue_time).replace(' UTC', '') : '–'} sub={desk ? `UTC · ${fmt.ago(desk.issue_time)}` : 'no run yet'} tone="accent" />
        <Stat label="Peak net demand, 7 days" value={fmt.gw(peak ? b(peak).net_peak : null)} unit="GW" sub={peak ? `${dayLabel(peak.day)} · model blend` : undefined} />
        <Stat label="Widest wind split" value={fmt.gw(worst?.wind_spread)} unit="GW" sub={worst ? `${dayLabel(worst.day)} · ${nModels} models` : undefined} />
        <Stat label="Data status" value={meta ? (meta.stale ? 'STALE' : 'LIVE') : '–'} tone={meta?.stale ? 'down' : 'up'}
          sub={meta ? `${meta.freshness.filter((f) => f.ok).length}/${meta.freshness.length} sources on time` : undefined} />
      </div>

      <Panel kicker="Brief" title="What matters in this run" units="written from the numbers on this page by fixed rules, not by a language model" updated={desk?.issue_time}>
        {desk?.brief.length ? (
          <dl className="divide-y divide-rule px-2 text-[13.5px] leading-relaxed sm:px-2">
            {desk.brief.map((x) => (
              <div key={x.tag} className="grid gap-x-4 py-3 sm:grid-cols-[110px_1fr]">
                <dt className="label pt-1 !text-accent">{x.tag}</dt>
                <dd>{x.text}</dd>
              </div>
            ))}
          </dl>
        ) : <Empty>{deskErr ?? 'No multi-model run yet.'}</Empty>}
      </Panel>

      <Panel className="mt-6" kicker="Day by day" title={hasChange ? 'Levels, change since the last snapshot, and model agreement' : 'Levels and model agreement; change appears after the next run'}
        units={`daily means · model blend · change against ${desk?.prev_issue ? fmt.utc(desk.prev_issue) : 'the previous snapshot'}`} updated={desk?.issue_time}
        note="Change: green means a tighter system (more net demand, less wind). Wind split: highest minus lowest model.">
        {days.length ? (
          <div className="overflow-x-auto px-2 pb-1">
            <div className="min-w-[680px] space-y-1">
              <div className="grid gap-x-3" style={{ gridTemplateColumns: `104px repeat(${days.length}, minmax(0,1fr))` }}>
                <div />
                {days.map((d) => <div key={d.day} className="label pb-1 text-center">{dayLabel(d.day)}</div>)}
              </div>
              <Ribbon label="Net GW" days={days} value={(d) => (b(d).net == null ? null : ((b(d).net as number) - 5000) / 30000)} text={(d) => fmt.gw(b(d).net)} />
              <Ribbon label="Net change" days={days} diverging value={(d) => (b(d).d_net == null ? null : (b(d).d_net as number) / 3000)} text={(d) => (b(d).d_net == null ? '–' : fmt.signed((b(d).d_net as number) / 1000, 1))} />
              <Ribbon label="Wind GW" days={days} value={(d) => (b(d).wind == null ? null : (b(d).wind as number) / 20000)} text={(d) => fmt.gw(b(d).wind)} />
              <Ribbon label="Wind change" days={days} diverging value={(d) => (b(d).d_wind == null ? null : -(b(d).d_wind as number) / 3000)} text={(d) => (b(d).d_wind == null ? '–' : fmt.signed((b(d).d_wind as number) / 1000, 1))} />
              <Ribbon label="Wind split" days={days} value={(d) => (d.wind_spread == null ? null : d.wind_spread / 8000)} text={(d) => fmt.gw(d.wind_spread)} />
              <Ribbon label="Temp °C" days={days} value={() => 0} text={(d) => (b(d).t2m == null ? '–' : (b(d).t2m as number).toFixed(1))} />
            </div>
          </div>
        ) : <Empty>No multi-model run yet.</Empty>}
      </Panel>

      <Panel className="mt-6" kicker="Net demand = demand − wind" title={mmTitle} units="GW · hourly · UTC · after bias correction" updated={desk?.issue_time}
        note={<>Thick line: plain mean of the models. <Link to="/models" className="text-text underline decoration-rule-strong underline-offset-4">Each variable and the league table →</Link></>}>
        {desk ? <Chart option={mm} height={340} label="Net demand forecast by weather model" /> : <Empty>No multi-model run yet.</Empty>}
      </Panel>

      <Panel className="mt-6" kicker="ECMWF IFS with uncertainty" title="Net demand from the main model, with its 10–90% range and NESO's forecast" units="GW · half-hourly · UTC" updated={fc?.issue_time}
        note={<>Band from past forecast errors. Blue: NESO, where published. <Link to="/forecasts" className="text-text underline decoration-rule-strong underline-offset-4">All variables →</Link></>}>
        {net ? <Chart option={fan} height={300} label="Net demand fan chart for the next ten days" /> : <Empty>No live forecast yet.</Empty>}
      </Panel>

      <div className="mt-6 grid gap-6 md:grid-cols-3">
        {[
          ['/models', 'Models', 'Which weather model has been closest lately, by lead day, before and after bias correction?'],
          ['/skill', 'Skill', 'How good is the main forecast against persistence, climatology and NESO?'],
          ['/backtest', 'Signal test', 'We tested four trading signals against prices. None worked. Here is the evidence.'],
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
