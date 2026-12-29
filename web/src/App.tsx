import { AnimatePresence, MotionConfig, motion } from 'framer-motion'
import { lazy, Suspense } from 'react'
import { NavLink, Navigate, Route, Routes, useLocation } from 'react-router-dom'
import { useSettings } from './app/Settings'
import { InspectorProvider, useInspector } from './inspector/InspectorContext'
import InspectorDrawer from './inspector/InspectorDrawer'
import Booking from './screens/Booking'
import Coach from './screens/Coach'
import EdgeCases from './screens/EdgeCases'
import Home from './screens/Home'
import Pnr from './screens/Pnr'
import Results from './screens/Results'
import Story from './screens/Story'

// the control-room screens carry Recharts: load them on first visit
const Admin = lazy(() => import('./screens/Admin'))
const Complexity = lazy(() => import('./screens/Complexity'))
const Database = lazy(() => import('./screens/Database'))
const TatkalArena = lazy(() => import('./screens/TatkalArena'))

// Passenger journey first, then the control-room screens.
const NAV: { to: string; label: string; code: string; ops?: boolean }[] = [
  { to: '/story', label: 'Story demo', code: '★' },
  { to: '/', label: 'Search', code: '01' },
  { to: '/results', label: 'Journeys', code: '02' },
  { to: '/coach', label: 'Coaches', code: '03' },
  { to: '/booking', label: 'Booking', code: '04' },
  { to: '/pnr', label: 'PNR', code: '05' },
  { to: '/edge-cases', label: 'Edge cases', code: '06' },
  { to: '/tatkal', label: 'Tatkal Arena', code: '07', ops: true },
  { to: '/admin', label: 'Control', code: '08', ops: true },
  { to: '/complexity', label: 'Complexity', code: '09', ops: true },
  { to: '/database', label: 'Database', code: '10', ops: true },
]

const OPS_ROUTES = ['/tatkal', '/admin', '/complexity', '/database']

function Toggle({ on, label, onChange, hint }: { on: boolean; label: string; onChange: (v: boolean) => void; hint: string }) {
  return (
    <button className="toggle" role="switch" aria-checked={on} onClick={() => onChange(!on)} title={hint}>
      <span className="toggle-track"><span className="toggle-knob" /></span>
      <span>{label}</span>
    </button>
  )
}

function TopBar() {
  const { dev, presentation, reducedMotion, set } = useSettings()
  const { open, setOpen } = useInspector()
  return (
    <header className="topbar" data-theme="ops">
      <NavLink to="/" className="brand" aria-label="RailFix home">
        <svg viewBox="0 0 32 32" width="26" height="26" aria-hidden>
          <rect x="1" y="1" width="30" height="30" rx="4" fill="none" stroke="currentColor" strokeWidth="2" />
          <path d="M7 22 L16 7 L25 22" fill="none" stroke="var(--saffron)" strokeWidth="2.4" />
          <path d="M5 25 H27 M9 22 V27 M16 22 V27 M23 22 V27" stroke="currentColor" strokeWidth="1.6" />
        </svg>
        <span>Rail<b>Fix</b></span>
      </NavLink>
      <nav className="mainnav" aria-label="Screens">
        {NAV.map((n) => (
          <NavLink key={n.to} to={n.to} end={n.to === '/'} className={n.ops ? 'ops' : ''}>
            <span className="code">{n.code}</span>{n.label}
          </NavLink>
        ))}
      </nav>
      <div className="topbar-tools">
        <Toggle on={dev} label="Developer" onChange={(v) => { set({ dev: v }); if (v) setOpen(true) }}
          hint="Developer Mode: show the DS Inspector with the backend's real snapshots and traces" />
        <Toggle on={presentation} label="Projector" onChange={(v) => set({ presentation: v })} hint="Larger type and stronger contrast" />
        <Toggle on={reducedMotion} label="Calm" onChange={(v) => set({ reducedMotion: v })} hint="Reduce motion" />
        {dev && !open && <button className="btn-sm btn-ghost" onClick={() => setOpen(true)}>Inspector</button>}
      </div>
    </header>
  )
}

function Screens() {
  const loc = useLocation()
  const { reducedMotion } = useSettings()
  const ops = OPS_ROUTES.some((r) => loc.pathname.startsWith(r))
  return (
    <AnimatePresence mode="wait" initial={false}>
      <motion.main
        key={loc.pathname}
        className={`screen-host ${ops ? 'is-ops' : ''}`}
        data-theme={ops ? 'ops' : undefined}
        initial={reducedMotion ? false : { opacity: 0, y: 8 }}
        animate={{ opacity: 1, y: 0 }}
        exit={reducedMotion ? undefined : { opacity: 0, y: -6 }}
        transition={{ duration: 0.22, ease: 'easeOut' }}
      >
        <Suspense fallback={<p className="screen muted">Loading…</p>}>
        <Routes location={loc}>
          <Route path="/" element={<Home />} />
          <Route path="/search" element={<Navigate to="/" replace />} />
          <Route path="/edge-cases" element={<EdgeCases />} />
          <Route path="/story" element={<Story />} />
          <Route path="/results" element={<Results />} />
          <Route path="/coach" element={<Coach />} />
          <Route path="/booking" element={<Booking />} />
          <Route path="/tatkal" element={<TatkalArena />} />
          <Route path="/pnr" element={<Pnr />} />
          <Route path="/admin" element={<Admin />} />
          <Route path="/complexity" element={<Complexity />} />
          <Route path="/database" element={<Database />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
        </Suspense>
      </motion.main>
    </AnimatePresence>
  )
}

function Shell() {
  const { dev, reducedMotion } = useSettings()
  const { open, fullscreen } = useInspector()
  const docked = dev && !fullscreen ? (open ? 'docked' : 'railed') : ''
  return (
    <MotionConfig reducedMotion={reducedMotion ? 'always' : 'user'}>
      <a className="skip" href="#content">Skip to content</a>
      <div className={`app ${docked}`}>
        <TopBar />
        <div id="content">
          <Screens />
        </div>
        <footer className="footer">
          <span>Sample network and timetable: train numbers, timings and fares are made up.</span>
          <span className="mono">RailFix · data structures on the line</span>
        </footer>
      </div>
      <InspectorDrawer />
    </MotionConfig>
  )
}

export default function App() {
  return (
    <InspectorProvider>
      <Shell />
    </InspectorProvider>
  )
}
