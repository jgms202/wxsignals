import type { Palette } from '../components/Chart'
import { linesOption, type Line } from './charts'
import type { Desk } from './types'

export const BLEND = 'blend'

/** One fixed colour per weather model, so a model looks the same on every chart. */
export function modelColor(p: Palette, id: string): string {
  return ({ ecmwf_ifs025: p.accent, ecmwf_aifs025_single: p.s[1], gfs_global: p.s[2], icon_global: p.s[3], blend: p.text } as Record<string, string>)[id] ?? p.muted
}

/** Lines per weather model in GW; the blend is drawn thicker and last. */
export function modelsOption(p: Palette, desk: Desk, target: keyof Desk['series']) {
  const s = desk.series[target]
  const lines: Line[] = desk.models
    .slice().sort((a, b) => Number(a.id === BLEND) - Number(b.id === BLEND))
    .map((m) => ({
      name: m.label, x: s.t, y: (s.by_model[m.id] ?? []).map((v) => (v == null ? null : v / 1000)),
      color: modelColor(p, m.id), width: m.id === BLEND ? 2.2 : 1.1,
    }))
  return linesOption(p, lines, { time: true, digits: 1, unit: ' GW' })
}
