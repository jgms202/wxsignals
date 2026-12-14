import { useEffect, useState } from 'react'
import { NavLink, Outlet, useLocation } from 'react-router-dom'
import { fmt, useData } from '../lib/data'
import { useTheme } from '../lib/theme'
import type { Meta } from '../lib/types'

const NAV = [
  ['/', 'Desk'], ['/models', 'Models'], ['/forecasts', 'Forecasts'], ['/skill', 'Skill'],
  ['/backtest', 'Signal test'], ['/live', 'Signal log'], ['/method', 'Methodology'], ['/data', 'Data & attribution'],
] as const

function Clock() {
  const [now, set] = useState(() => new Date())
  useEffect(() => {
    const id = setInterval(() => set(new Date()), 30_000)
    return () => clearInterval(id)
  }, [])
  return <span className="num text-xs text-muted">{now.toISOString().slice(11, 16)} UTC</span>
}

/** The last four ECMWF runs as a strip of cells: the "run clock". */
function RunClock({ meta }: { meta?: Meta }) {
  const runs = meta?.runs ?? []
  return (
    <div className="flex items-center gap-2" title="Last four ECMWF runs">
      <span className="label hidden md:inline">Runs</span>
      <div className="flex gap-1">
        {runs.slice(-4).map((r) => {
          const c = r.status === 'ok' ? 'bg-accent' : r.status === 'pending' ? 'bg-rule-strong pulse' : 'bg-down'
          return (
            <div key={r.run + r.model} className="flex flex-col items-center gap-1" title={`${r.model} ${fmt.utc(r.run)}: ${r.status}`}>
              <span className={`block h-1.5 w-7 ${c}`} />
              <span className="num text-[9.5px] leading-none text-faint">{r.run.slice(8, 10)}/{r.run.slice(11, 13)}Z</span>
            </div>
          )
        })}
        {!runs.length && <span className="num text-[10.5px] text-faint">no runs yet</span>}
      </div>
    </div>
  )
}

function Contours() {
  // Decorative isobars behind the masthead.
  return (
    <svg aria-hidden className="pointer-events-none absolute inset-0 h-full w-full" preserveAspectRatio="none" viewBox="0 0 1200 120">
      {[0, 1, 2, 3, 4, 5].map((i) => (
        <path key={i} fill="none" stroke="var(--contour)" strokeWidth="1"
          d={`M-20 ${30 + i * 16} C 200 ${-10 + i * 22}, 380 ${110 - i * 6}, 620 ${50 + i * 12} S 1000 ${10 + i * 20}, 1220 ${70 + i * 8}`} />
      ))}
    </svg>
  )
}

export function Layout() {
  const { data: meta } = useData<Meta>('meta')
  const [theme, toggle] = useTheme()
  const [open, setOpen] = useState(false)
  const loc = useLocation()
  useEffect(() => setOpen(false), [loc.pathname])

  return (
    <div className="mx-auto flex min-h-screen max-w-[1480px] flex-col lg:flex-row">
      <aside className="shrink-0 border-b border-rule lg:sticky lg:top-0 lg:h-screen lg:w-56 lg:border-b-0 lg:border-r">
        <div className="relative flex items-center justify-between overflow-hidden px-4 py-4 lg:block lg:px-5 lg:py-6">
          <Contours />
          <NavLink to="/" className="relative block no-underline">
            <div className="display text-xl font-semibold tracking-tight">iso<span className="text-accent">bar</span></div>
            <div className="label mt-1 hidden lg:block">GB weather → power</div>
          </NavLink>
          <button className="label relative border border-rule px-3 py-2 lg:hidden" onClick={() => setOpen(!open)} aria-expanded={open}>
            Menu
          </button>
        </div>
        <nav className={`${open ? 'block' : 'hidden'} border-t border-rule pb-2 lg:block`}>
          {NAV.map(([to, name], i) => (
            <NavLink key={to} to={to} end={to === '/'}
              className={({ isActive }) =>
                `flex items-baseline gap-3 border-l-2 px-4 py-2.5 text-[13px] no-underline lg:px-5 ${
                  isActive ? 'border-accent bg-panel text-text' : 'border-transparent text-muted hover:text-text'}`}>
              <span className="num text-[10px] text-faint">{String(i + 1).padStart(2, '0')}</span>
              {name}
            </NavLink>
          ))}
        </nav>
        <div className="hidden px-5 pt-6 text-[11px] leading-relaxed text-faint lg:block">
          Research and educational use only. Not investment advice. Paper trading; no real orders.
        </div>
      </aside>

      <div className="min-w-0 flex-1">
        <div className="sticky top-0 z-20 flex items-center justify-between gap-4 border-b border-rule bg-ink/90 px-4 py-2.5 backdrop-blur sm:px-6">
          <RunClock meta={meta} />
          <div className="flex items-center gap-4">
            <span className="num hidden text-xs text-muted sm:inline">
              model {meta?.model_version ?? '–'} · {meta?.git_sha?.slice(0, 7) ?? '–'}
            </span>
            <Clock />
            <button onClick={toggle} className="label border border-rule px-2.5 py-1.5 hover:border-rule-strong" aria-label="Toggle light and dark theme">
              {theme === 'dark' ? 'Light' : 'Dark'}
            </button>
          </div>
        </div>
        {meta?.stale && (
          <div role="alert" className="border-b border-down/50 bg-down/10 px-4 py-2.5 text-[13px] text-text sm:px-6">
            <span className="label mr-3 text-down">Stale</span>
            {meta.stale_reasons.join(' · ') || 'The pipeline has not updated on schedule.'} Numbers below may be out of date.
          </div>
        )}
        <main className="px-4 py-6 sm:px-6 sm:py-8"><Outlet /></main>
        <footer className="border-t border-rule px-4 py-6 text-xs leading-relaxed text-muted sm:px-6">
          <p className="max-w-3xl">
            Research and educational use only. Not investment advice. No real orders are placed.
            Contains modified <a href="https://www.ecmwf.int/en/forecasts/datasets/open-data">ECMWF data</a> (CC-BY-4.0).
            Contains BMRS data © Elexon Limited copyright and database right. Solar outturn: Sheffield Solar PV_Live.
            Historical forecasts: Open-Meteo (non-commercial use).
          </p>
          <p className="num mt-2 text-faint">built {fmt.utc(meta?.generated_at)}</p>
        </footer>
      </div>
    </div>
  )
}

export function PageHead({ n, title, lede }: { n: string; title: string; lede: string }) {
  return (
    <div className="mb-6 max-w-3xl sm:mb-8">
      <div className="label"><span className="text-accent">{n}</span> / {title}</div>
      <p className="display mt-2 text-xl font-medium leading-snug sm:text-2xl">{lede}</p>
    </div>
  )
}
