export type RunState = { run: string; model: string; status: 'ok' | 'late' | 'failed' | 'pending'; issued?: string }
export type Meta = {
  generated_at: string
  model_version: string
  git_sha: string
  repo: string
  stale: boolean
  stale_reasons: string[]
  latest_run: string | null
  latest_issue: string | null
  runs: RunState[]
  freshness: { source: string; latest: string | null; ok: boolean }[]
  go_live: string | null
}
export type Fan = {
  t: string[]; q10: number[]; q25: number[]; q50: number[]; q75: number[]; q90: number[]
  raw: (number | null)[]; neso: (number | null)[]; prev: (number | null)[]; obs: (number | null)[]
  band: string
}
export type Forecast = {
  issue_time: string; nwp_run: string; prev_run: string | null
  targets: Record<'demand' | 'wind' | 'solar' | 'net', Fan>
  daily: { day: string; lead_day: number; net_mean: number; net_peak: number; net_peak_q10: number; net_peak_q90: number; tightness: number | null; revision: number | null; wind_mean: number; backtested: boolean }[]
  signals: { name: string; delivery: string; value: number; units: string; note: string }[]
}
export type SkillRow = Record<string, number | number[] | undefined> & { lead_day: number; pit_bins: number[] }
export type Skill = {
  period: string
  skill: Record<string, SkillRow[]>
  rolling: Record<string, { day: string[]; final: (number | null)[]; raw: (number | null)[]; neso: (number | null)[] }>
}
export type StratStats = {
  days?: number; total_gbp?: number; sharpe?: number; max_drawdown_gbp?: number; day_hit_rate?: number
  turnover?: number; gross_gbp?: number; shuffle_p_value?: number; shuffle_total_p50?: number
  shuffle_total_p95?: number; shuffle_sharpe_p95?: number
}
export type Assoc = {
  lead_day: number; n: number; pearson: number; pearson_p: number; spearman: number; spearman_p: number
  hit_rate: number; hit_lo: number; hit_hi: number
}
export type SignalResult = {
  units: string
  by_lead: Assoc[]
  strategy: StratStats
  equity: { day: string[]; cum_pnl: number[]; p05?: number[]; p50?: number[]; p95?: number[] }
  splits: Record<'season' | 'year' | 'wind_regime', Record<string, StratStats>>
}
export type Backtest = {
  signals: Record<string, SignalResult>
  period: { from: string; to: string; days: number }
  config: { position_limit_mw: number; cost_gbp_per_mwh: number; signal_scale_mw: number; n_shuffles: number }
  first_run?: { utc: string; git_sha: string }
}
export type LiveRow = {
  signal_id: string; issue_time: string; nwp_run: string; delivery_period: string; signal_name: string
  value: number; created_at: string; git_sha: string; model_version: string
  outcome: number | null; pnl: number | null; scored_at: string | null
}
export type Live = {
  go_live: string | null
  rows: LiveRow[]
  n_total: number
  days: { day: string; n: number; sha256: string; commit: string | null; pnl: number | null }[]
  cum: { day: string[]; pnl: number[] }
  summary: { n_signals: number; n_scored: number; hit_rate: number | null; total_gbp: number | null }
}

export type DeskCell = { net?: number; net_peak?: number; wind?: number; demand?: number; t2m?: number; d_net?: number; d_wind?: number; d_demand?: number }
export type DeskDay = {
  day: string; lead_day?: number; by_model: Record<string, DeskCell>
  wind_spread?: number | null; net_spread?: number | null; wind_outlier?: string; wind_outlier_side?: string; n_models?: number
}
export type LeagueRow = { window_days: number; target: string; lead_day: number; model: string; n: number; mae_raw: number; mae_bias: number; bias_mean: number }
export type Desk = {
  issue_time: string; prev_issue: string | null
  models: { id: string; label: string }[]
  series: Record<'demand' | 'wind' | 'solar' | 'net', { t: string[]; by_model: Record<string, (number | null)[]>; lo: (number | null)[]; hi: (number | null)[] }>
  daily: DeskDay[]
  league: LeagueRow[]
  brief: { tag: string; text: string }[]
}
