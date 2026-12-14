import { PageHead } from '../components/Layout'
import { fmt, useData } from '../lib/data'
import type { Meta } from '../lib/types'

const SOURCES = [
  ['ECMWF open data (IFS, AIFS)', 'Live forecasts', 'CC-BY-4.0', 'Contains modified ECMWF data.', 'https://www.ecmwf.int/en/forecasts/datasets/open-data'],
  ['Elexon Insights Solution (BMRS)', 'Demand, wind, NESO forecasts, Market Index and system prices', 'BMRS data licence', 'Contains BMRS data © Elexon Limited copyright and database right.', 'https://bmrs.elexon.co.uk/'],
  ['Sheffield Solar PV_Live', 'GB solar outturn estimate', 'Free API, attribution', 'PV_Live, Sheffield Solar, University of Sheffield.', 'https://www.solar.sheffield.ac.uk/pvlive/'],
  ['Open-Meteo Previous Runs API', 'Archived ECMWF IFS forecasts for the backtest; ECMWF AIFS, NOAA GFS and DWD ICON for the multi-model board', 'CC-BY-4.0 data; API free for non-commercial use only', 'Weather data by Open-Meteo.com, from ECMWF, NOAA NCEP and Deutscher Wetterdienst. Must be replaced before any commercial use.', 'https://open-meteo.com/'],
  ['Copernicus ERA5', 'Long climatology (planned)', 'Copernicus licence', 'Not yet used.', 'https://cds.climate.copernicus.eu/'],
] as const

export default function Data() {
  const { data: meta } = useData<Meta>('meta')
  return (
    <>
      <PageHead n="08" title="Data & attribution" lede="Free and open data only. Every source, its licence and the credit it requires." />
      <div className="overflow-x-auto border border-rule bg-panel">
        <table className="min-w-[720px] text-[13px]">
          <thead>
            <tr className="label border-b border-rule">
              {['Source', 'Used for', 'Licence', 'Attribution'].map((h) => <th key={h} className="px-4 py-3">{h}</th>)}
            </tr>
          </thead>
          <tbody>
            {SOURCES.map(([name, use, lic, attr, url]) => (
              <tr key={name} className="border-b border-rule align-top last:border-0">
                <td className="px-4 py-3 font-medium"><a href={url} className="underline decoration-rule-strong underline-offset-4 hover:decoration-accent">{name}</a></td>
                <td className="px-4 py-3 text-muted">{use}</td>
                <td className="px-4 py-3 text-muted">{lic}</td>
                <td className="px-4 py-3 text-muted">{attr}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <div className="mt-6 grid gap-6 md:grid-cols-2">
        <div className="border border-rule bg-panel p-5">
          <div className="label mb-3">Freshness</div>
          <table className="text-[13px]">
            <tbody>
              {(meta?.freshness ?? []).map((f) => (
                <tr key={f.source} className="border-b border-rule last:border-0">
                  <td className="py-2 pr-4">{f.source}</td>
                  <td className="num py-2 pr-4 text-muted">{fmt.utc(f.latest)}</td>
                  <td className={`label py-2 text-right ${f.ok ? 'text-up' : 'text-down'}`}>{f.ok ? 'ok' : 'late'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="border border-rule bg-panel p-5 text-[13px] leading-relaxed text-muted">
          <div className="label mb-3">What is not published</div>
          <p>No power exchange or ENTSO-E price series is shown or redistributed. Market results appear only as derived statistics: correlations, hit rates and paper P&amp;L.</p>
          <p className="mt-3">Raw weather fields are not redistributed. The site holds only GB-level series derived from them.</p>
          <p className="mt-3">Code: <a className="underline decoration-rule-strong underline-offset-4" href={meta ? `https://github.com/${meta.repo}` : '#'}>{meta?.repo ?? 'GitHub'}</a>. The signal log lives on the <span className="num">data</span> branch.</p>
        </div>
      </div>
    </>
  )
}
