import type { ReactNode } from 'react'
import { PageHead } from '../components/Layout'

function Sec({ n, title, children }: { n: string; title: string; children: ReactNode }) {
  return (
    <section className="grid gap-x-8 gap-y-2 border-t border-rule py-6 md:grid-cols-[200px_1fr]">
      <div>
        <div className="num text-[10.5px] text-accent">{n}</div>
        <h2 className="display mt-1 text-base font-medium">{title}</h2>
      </div>
      <div className="max-w-2xl space-y-3 text-[13.5px] leading-relaxed text-muted [&_b]:font-medium [&_b]:text-text">{children}</div>
    </section>
  )
}

export default function Method() {
  return (
    <>
      <PageHead n="07" title="Methodology" lede="Weather forecast in, power-system forecast out, a signal logged before the outcome is known. Here is each step, and where it is weak." />
      <Sec n="A" title="What is forecast">
        <p><b>Demand</b> is GB national demand (Elexon INDO): what the transmission system sees. Rooftop solar and small wind are already netted off it. <b>Wind</b> is transmission-metered wind. <b>Solar</b> is the Sheffield Solar PV_Live estimate. <b>Net demand</b> is demand minus wind: the load left for gas, imports and storage, and the main weather-driven price driver.</p>
        <p>Solar is forecast and shown, but not subtracted again, because national demand already contains its effect.</p>
      </Sec>
      <Sec n="B" title="Weather inputs">
        <p>ECMWF IFS forecasts, sampled at 34 points: 11 population centres (2 m temperature, cloud), 15 wind clusters onshore and offshore (100 m wind speed) and 8 solar clusters (surface solar radiation). Each group is averaged with fixed weights that approximate population or installed capacity. The weights are hand-set for now; a capacity register (REPD) will replace them.</p>
        <p>The backtest uses archived IFS forecasts from Open-Meteo, lead days 1 to 7, from March 2024. Live runs use ECMWF open data directly at the same points.</p>
      </Sec>
      <Sec n="B2" title="Several weather models">
        <p>The Desk and Models pages also run ECMWF AIFS, NOAA GFS and DWD ICON through the same conversion. The power models are fitted once, on the best weather estimate, so every weather model is treated alike. Each then gets its own rolling bias correction. The <b>blend</b> is the plain mean of the corrected models; nothing is fitted to choose weights.</p>
        <p>The league table scores each model against outturn on the half hours all of them forecast. These models come from the Open-Meteo archive, from March 2026, so the record is short. ICON has lead days 1 to 6 only. The Met Office model is not included: its past runs are not in the archive for 100 m wind.</p>
        <p>The written brief is built from fixed sentence templates and the numbers on the page. No language model writes it.</p>
      </Sec>
      <Sec n="C" title="Models">
        <p><b>Demand:</b> gradient-boosted trees on temperature, heating and cooling degrees, cloud, radiation, wind and calendar (hour, weekday, bank holidays, clock change). <b>Wind:</b> an empirical fleet power curve, a monotone (isotonic) fit from weighted wind speed to outturn, refit on the last 12 months so it follows new capacity. <b>Solar:</b> radiation × installed capacity × an efficiency learned for each month and half hour.</p>
        <p>These are trained on the best available weather estimate, then fed the forecast. That gives the <b>raw</b> stage.</p>
      </Sec>
      <Sec n="D" title="Bias correction">
        <p>Three stages are scored against raw. <b>Rolling bias:</b> a linear correction per lead day and half hour over the last 45 days. <b>Quantile mapping:</b> matches the forecast distribution to the observed one. <b>Final:</b> quantile gradient boosting on the raw forecast, the bias-corrected value, the latest outturn and the weather, trained only on earlier out-of-sample forecasts. It gives the median and the 10 to 90% range.</p>
        <p>No long archive of ECMWF ensembles is free to use at this scale, so the backtest band comes from past forecast errors, not ensemble spread. The live system archives the real ensemble from day one and will switch to EMOS (a Gaussian fit on ensemble mean and spread) once enough has built up.</p>
      </Sec>
      <Sec n="E" title="No lookahead">
        <p>Every input carries the time it was published. Every forecast carries its issue time. A row may use an input only if it was published at or before the issue time, and a test fails the build otherwise.</p>
        <p>In the backtest, a forecast for delivery day D at lead day L is issued at 00:00 UTC on day D − (L − 1), and uses the weather forecast as it stood 24 × L hours before each half hour. That is older than a real desk would have, so backtest skill is a conservative estimate.</p>
        <p>Models are refit each month on data published before that month. No random cross-validation.</p>
      </Sec>
      <Sec n="F" title="Signals">
        <p>All signals are signed so that positive means a tighter system. <b>Surprise:</b> our net demand minus NESO's (their demand forecast minus their wind forecast), as published at issue time. <b>Wind surprise:</b> NESO wind minus ours. <b>Revision:</b> the change in our net demand forecast since the previous day's run. <b>Tightness:</b> forecast net demand as a percentile of past outturn for the same half hour and season.</p>
      </Sec>
      <Sec n="G" title="Market test">
        <p>The target is the system (imbalance) price minus the Market Index price for the same half hour: the move from the short-term market to delivery. The paper strategy holds up to 10 MW in that spread, sized by the signal, with a £1/MWh cost. Its result is shown against 1,000 shuffles of the same signal across days, which is what zero skill looks like.</p>
        <p>The last six months of history are held out. They were evaluated once, after everything else was fixed; the date and code version are on the Backtest page.</p>
      </Sec>
      <Sec n="H" title="Known limits">
        <p><b>The price target is weak.</b> The Market Index is a volume-weighted index of trades near delivery, not a price that could be dealt at issue time. The day-ahead auction price is not free to publish, so it is not used. Read the backtest as a test of information, not of a tradable strategy.</p>
        <p><b>Short history.</b> Under three years, one held-out half year. Intervals are wide.</p>
        <p><b>Coarse weather sampling.</b> 34 points, hand-set weights, no curtailment model. Wind outturn is after curtailment, so high-wind hours are under-read.</p>
        <p><b>Leads 8 to 10 days are not backtested.</b> They are shown live and marked as such.</p>
        <p><b>Backtest and live differ in timing.</b> Backtest issues are at 00:00 UTC once a day; live issues follow the 00Z and 12Z runs. The live record is the fair test.</p>
      </Sec>
    </>
  )
}
