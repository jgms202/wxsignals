import { lazy, Suspense } from 'react'
import { HashRouter, Navigate, Route, Routes } from 'react-router-dom'
import { Layout } from './components/Layout'
import Data from './pages/Data'
import Method from './pages/Method'

// Chart pages are lazy so the first paint does not wait for the chart library.
const Overview = lazy(() => import('./pages/Overview'))
const Forecasts = lazy(() => import('./pages/Forecasts'))
const Skill = lazy(() => import('./pages/Skill'))
const Backtest = lazy(() => import('./pages/Backtest'))
const Live = lazy(() => import('./pages/Live'))
const Models = lazy(() => import('./pages/Models'))

const wait = <div className="num py-16 text-center text-xs text-faint">loading…</div>

export default function App() {
  // HashRouter: deep links work on GitHub Pages without a 404 redirect trick.
  return (
    <HashRouter>
      <Routes>
        <Route element={<Layout />}>
          <Route index element={<Suspense fallback={wait}><Overview /></Suspense>} />
          <Route path="models" element={<Suspense fallback={wait}><Models /></Suspense>} />
          <Route path="forecasts" element={<Suspense fallback={wait}><Forecasts /></Suspense>} />
          <Route path="skill" element={<Suspense fallback={wait}><Skill /></Suspense>} />
          <Route path="backtest" element={<Suspense fallback={wait}><Backtest /></Suspense>} />
          <Route path="live" element={<Suspense fallback={wait}><Live /></Suspense>} />
          <Route path="method" element={<Method />} />
          <Route path="data" element={<Data />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </HashRouter>
  )
}
