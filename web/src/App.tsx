import { NavLink, Navigate, Route, Routes } from 'react-router-dom'
import { InspectorProvider } from './inspector/InspectorContext'
import InspectorDrawer from './inspector/InspectorDrawer'
import Admin from './screens/Admin'
import Booking from './screens/Booking'
import Coach from './screens/Coach'
import Complexity from './screens/Complexity'
import Pnr from './screens/Pnr'
import Results from './screens/Results'
import Search from './screens/Search'
import TatkalArena from './screens/TatkalArena'

const NAV = [
  { to: '/search', label: 'Search' },
  { to: '/results', label: 'Results' },
  { to: '/coach', label: 'Coach' },
  { to: '/booking', label: 'Booking' },
  { to: '/tatkal', label: 'Tatkal Arena' },
  { to: '/pnr', label: 'PNR' },
  { to: '/admin', label: 'Admin' },
  { to: '/complexity', label: 'Complexity' },
]

export default function App() {
  return (
    <InspectorProvider>
      <div className="layout">
        <header className="topbar">
          <span className="brand">RailFix</span>
          <nav>
            {NAV.map((n) => (
              <NavLink key={n.to} to={n.to}>
                {n.label}
              </NavLink>
            ))}
          </nav>
        </header>
        <main>
          <Routes>
            <Route path="/" element={<Navigate to="/search" replace />} />
            <Route path="/search" element={<Search />} />
            <Route path="/results" element={<Results />} />
            <Route path="/coach" element={<Coach />} />
            <Route path="/booking" element={<Booking />} />
            <Route path="/tatkal" element={<TatkalArena />} />
            <Route path="/pnr" element={<Pnr />} />
            <Route path="/admin" element={<Admin />} />
            <Route path="/complexity" element={<Complexity />} />
            <Route path="*" element={<Navigate to="/search" replace />} />
          </Routes>
        </main>
        <footer className="footer">Sample data: train numbers, timings and fares are made up.</footer>
      </div>
      <InspectorDrawer />
    </InspectorProvider>
  )
}
