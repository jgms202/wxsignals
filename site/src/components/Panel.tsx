import type { ReactNode } from 'react'
import { fmt } from '../lib/data'

type Props = {
  title: string          // states the finding
  kicker?: string        // small mono label above the title
  units?: string
  updated?: string | null
  note?: ReactNode
  children: ReactNode
  className?: string
}

/** A ruled panel: no card shadow, no rounded corners. Title states the finding. */
export function Panel({ title, kicker, units, updated, note, children, className = '' }: Props) {
  return (
    <section className={`border border-rule bg-panel ${className}`}>
      <header className="tick px-4 pt-4 pb-3 sm:px-5">
        {kicker && <div className="label mb-1.5">{kicker}</div>}
        <h2 className="display text-[15px] font-medium leading-snug text-text sm:text-base">{title}</h2>
        <div className="num mt-1 flex flex-wrap gap-x-3 text-[10.5px] text-faint">
          {units && <span>{units}</span>}
          {updated !== undefined && <span>updated {fmt.utc(updated)}</span>}
        </div>
      </header>
      <div className="px-2 pb-3 sm:px-3">{children}</div>
      {note && <footer className="border-t border-rule px-4 py-2.5 text-xs text-muted sm:px-5">{note}</footer>}
    </section>
  )
}

export function Stat({ label, value, unit, sub, tone }: {
  label: string; value: string; unit?: string; sub?: ReactNode; tone?: 'up' | 'down' | 'accent'
}) {
  const c = tone === 'up' ? 'text-up' : tone === 'down' ? 'text-down' : tone === 'accent' ? 'text-accent' : 'text-text'
  return (
    <div className="min-w-0 border-l border-rule pl-4 first:border-l-0 first:pl-0">
      <div className="label">{label}</div>
      <div className={`num mt-1 text-2xl font-medium leading-none ${c}`}>
        {value}{unit && <span className="ml-1 text-xs text-muted">{unit}</span>}
      </div>
      {sub && <div className="mt-1.5 text-xs text-muted">{sub}</div>}
    </div>
  )
}

export function Empty({ children }: { children: ReactNode }) {
  return <div className="num px-3 py-10 text-center text-xs text-faint">{children}</div>
}
