import { useCallback } from 'react'
import { Chart, type Palette } from '../components/Chart'
import { PageHead } from '../components/Layout'
import { Empty, Panel, Stat } from '../components/Panel'
import { linesOption } from '../lib/charts'
import { fmt, useData } from '../lib/data'
import type { Live as LiveT, Meta } from '../lib/types'

const NAME: Record<string, string> = { surprise: 'Surprise vs NESO', surprise_wind: 'Wind surprise', revision: 'Revision', tightness: 'Tightness' }

export default function Live() {
  const { data: live, error } = useData<LiveT>('live')
  const { data: meta } = useData<Meta>('meta')
  const cum = live?.cum
  const option = useCallback((p: Palette) => linesOption(p, [{ name: 'Cumulative paper P&L', x: cum!.day, y: cum!.pnl, color: p.accent, width: 1.8, area: true }], { time: true, yName: '£', unit: '', zero: true }), [cum])
  if (!live) return (<><PageHead n="05" title="Live record" lede="Every signal, logged before the outcome." /><Empty>{error ?? 'loading…'}</Empty></>)
  const s = live.summary
  const repo = meta?.repo ?? 'jgms202/wxsignals'
  return (
    <>
      <PageHead n="05" title="Live record" lede="Every signal is written to an append-only log and committed to git before its outcome exists. Nothing here can be edited after the fact without the commit history showing it." />
      <div className="mb-6 grid grid-cols-2 gap-x-4 gap-y-6 border border-rule bg-panel p-4 sm:p-5 lg:grid-cols-4">
        <Stat label="Live since" value={live.go_live ? fmt.utc(live.go_live).slice(0, -10) : '–'} sub={live.go_live ? fmt.ago(live.go_live) : 'not started'} tone="accent" />
        <Stat label="Signals logged" value={s.n_signals.toLocaleString('en-GB')} sub={`${live.days.length} day file${live.days.length === 1 ? '' : 's'}`} />
        <Stat label="Scored" value={s.n_scored.toLocaleString('en-GB')} sub={s.hit_rate != null ? `${fmt.pct(s.hit_rate, 1)} of half hours profitable` : 'outcomes arrive a day after delivery'} />
        <Stat label="Live paper P&L" value={s.n_scored ? fmt.gbp(s.total_gbp) : '–'} tone={s.total_gbp == null ? undefined : s.total_gbp >= 0 ? 'up' : 'down'} sub="all four signals, 10 MW limit each" />
      </div>

      <Panel kicker="Since go-live" title={cum?.day.length ? `Live paper P&L stands at ${fmt.gbp(cum.pnl[cum.pnl.length - 1])} after ${cum.day.length} scored delivery day${cum.day.length === 1 ? '' : 's'}` : 'No scored signals yet: the first outcomes arrive the day after the first delivery day'}
        units="cumulative £ · by delivery day" updated={meta?.generated_at}
        note="Rule fixed before go-live: the position for each half hour of day D+1 comes from the first signal logged by the IFS 00Z run on day D. Same formula and costs as the backtest.">
        {cum?.day.length ? <Chart option={option} height={260} label="Cumulative live paper P&L" /> : <Empty>Waiting for the first outcomes.</Empty>}
      </Panel>

      <div className="mt-6 grid gap-6 xl:grid-cols-[1fr_1.2fr]">
        <div className="border border-rule bg-panel">
          <div className="tick px-5 pb-3 pt-4">
            <div className="label mb-1.5">Verify it yourself</div>
            <h2 className="display text-base font-medium">Daily log files, their SHA-256 and the commit that timestamps them</h2>
          </div>
          <div className="max-h-[420px] overflow-auto">
            <table className="text-[12.5px]">
              <thead><tr className="label border-y border-rule"><th className="px-5 py-2">Day</th><th className="px-2 py-2 text-right">Rows</th><th className="px-2 py-2">SHA-256</th><th className="px-5 py-2">Commit</th></tr></thead>
              <tbody>
                {live.days.map((d) => (
                  <tr key={d.day} className="num border-b border-rule last:border-0">
                    <td className="px-5 py-2"><a className="underline decoration-rule-strong underline-offset-4" href={`https://github.com/${repo}/blob/data/log/signals/${d.day}.csv`}>{d.day}</a></td>
                    <td className="px-2 py-2 text-right">{d.n}</td>
                    <td className="px-2 py-2 text-muted" title={d.sha256}>{d.sha256.slice(0, 16)}…</td>
                    <td className="px-5 py-2">{d.commit ? <a className="underline decoration-rule-strong underline-offset-4" href={`https://github.com/${repo}/commit/${d.commit}`}>{d.commit.slice(0, 7)}</a> : '–'}</td>
                  </tr>
                ))}
                {!live.days.length && <tr><td colSpan={4}><Empty>No log files yet.</Empty></td></tr>}
              </tbody>
            </table>
          </div>
          <p className="border-t border-rule px-5 py-3 text-xs text-muted">Check: <span className="num">shasum -a 256 log/signals/DAY.csv</span> on the <span className="num">data</span> branch. Rows are only appended; a correction is a new row that names the old one.</p>
        </div>

        <div className="border border-rule bg-panel">
          <div className="tick px-5 pb-3 pt-4">
            <div className="label mb-1.5">Signal log · daily means · newest first</div>
            <h2 className="display text-base font-medium">{live.n_total.toLocaleString('en-GB')} rows logged in total; half-hourly rows are in the files</h2>
          </div>
          <div className="max-h-[420px] overflow-auto">
            <table className="min-w-[560px] text-[12.5px]">
              <thead><tr className="label border-y border-rule"><th className="px-5 py-2">Logged</th><th className="px-2 py-2">Delivery</th><th className="px-2 py-2">Signal</th><th className="px-2 py-2 text-right">Value</th><th className="px-2 py-2 text-right">Spread</th><th className="px-5 py-2 text-right">P&L</th></tr></thead>
              <tbody>
                {live.rows.map((r) => (
                  <tr key={r.signal_id} className="num border-b border-rule last:border-0" title={`${r.signal_id} · ${r.nwp_run} · model ${r.model_version} · ${r.git_sha.slice(0, 7)}`}>
                    <td className="px-5 py-2 text-muted">{fmt.utc(r.created_at)}</td>
                    <td className="px-2 py-2">{r.delivery_period.slice(5, 10)}</td>
                    <td className="px-2 py-2 font-sans">{NAME[r.signal_name] ?? r.signal_name}</td>
                    <td className={`px-2 py-2 text-right ${(r.signal_name === 'tightness' ? r.value - 0.5 : r.value) >= 0 ? 'text-up' : 'text-down'}`}>{r.signal_name === 'tightness' ? `P${Math.round(r.value * 100)}` : fmt.signed(r.value)}</td>
                    <td className="px-2 py-2 text-right text-muted">{r.outcome == null ? 'pending' : fmt.signed(r.outcome, 1)}</td>
                    <td className={`px-5 py-2 text-right ${r.pnl == null ? 'text-faint' : r.pnl >= 0 ? 'text-up' : 'text-down'}`}>{r.pnl == null ? '–' : fmt.gbp(r.pnl)}</td>
                  </tr>
                ))}
                {!live.rows.length && <tr><td colSpan={6}><Empty>No signals logged yet.</Empty></td></tr>}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </>
  )
}
