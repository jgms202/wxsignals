import { useEffect, useState } from 'react'

const cache = new Map<string, Promise<unknown>>()

export function load<T>(name: string): Promise<T> {
  if (!cache.has(name)) {
    cache.set(
      name,
      fetch(`./data/${name}.json`).then((r) => {
        if (!r.ok) throw new Error(`${name}.json: HTTP ${r.status}`)
        return r.json()
      }),
    )
  }
  return cache.get(name) as Promise<T>
}

export function useData<T>(name: string): { data?: T; error?: string } {
  const [state, set] = useState<{ data?: T; error?: string }>({})
  useEffect(() => {
    let live = true
    load<T>(name)
      .then((data) => live && set({ data }))
      .catch((e: Error) => live && set({ error: e.message }))
    return () => {
      live = false
    }
  }, [name])
  return state
}

export const fmt = {
  mw: (v?: number | null) => (v == null || !isFinite(v) ? '–' : Math.round(v).toLocaleString('en-GB')),
  gw: (v?: number | null, d = 1) => (v == null || !isFinite(v) ? '–' : (v / 1000).toFixed(d)),
  signed: (v?: number | null, d = 0) =>
    v == null || !isFinite(v) ? '–' : `${v > 0 ? '+' : v < 0 ? '−' : ''}${Math.abs(v).toLocaleString('en-GB', { maximumFractionDigits: d, minimumFractionDigits: d })}`,
  pct: (v?: number | null, d = 0) => (v == null || !isFinite(v) ? '–' : `${(v * 100).toFixed(d)}%`),
  gbp: (v?: number | null) =>
    v == null || !isFinite(v) ? '–' : `${v < 0 ? '−' : ''}£${Math.abs(Math.round(v)).toLocaleString('en-GB')}`,
  utc: (iso?: string | null) => {
    if (!iso) return '–'
    const d = new Date(iso)
    const p = (n: number) => String(n).padStart(2, '0')
    const mon = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'][d.getUTCMonth()]
    return `${d.getUTCDate()} ${mon} ${p(d.getUTCHours())}:${p(d.getUTCMinutes())} UTC`
  },
  ago: (iso?: string | null) => {
    if (!iso) return '–'
    const h = (Date.now() - new Date(iso).getTime()) / 3.6e6
    return h < 1 ? `${Math.max(1, Math.round(h * 60))} min ago` : h < 48 ? `${Math.round(h)} h ago` : `${Math.round(h / 24)} d ago`
  },
}
