import { motion, useReducedMotion, useScroll, useTransform } from 'framer-motion'
import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { edgeApi, type EdgeCase, type Station, type Suggestion } from '../api/railfix'
import { useSettings } from '../app/Settings'
import RailMap, { loadNetwork } from '../components/RailMap'
import StationInput from '../components/StationInput'
import TrainArt from '../components/TrainArt'

const DEFAULT_DATE = '2027-01-15'
const QUICK: [string, string, string][] = [
  ['NDLS', 'SBC', 'Delhi → Bengaluru'],
  ['CSMT', 'HWH', 'Mumbai → Howrah'],
  ['NDLS', 'MAS', 'Delhi → Chennai'],
]

const asSuggestion = (s: Station): Suggestion => ({ code: s.code, name: s.name, zone: s.zone, matched: s.name })

/** A drop-in photo: put a licensed image at web/public/media/hero.jpg and it is used; otherwise the illustration stands alone. */
function HeroPhoto() {
  const [ok, setOk] = useState(true)
  if (!ok) return null
  return <img className="hero-photo" src="/media/hero.jpg" alt="" onError={() => setOk(false)} />
}

export default function Home() {
  const [from, setFrom] = useState<Suggestion | null>(null)
  const [to, setTo] = useState<Suggestion | null>(null)
  const [date, setDate] = useState(DEFAULT_DATE)
  const [stations, setStations] = useState<Station[]>([])
  const [cases, setCases] = useState<EdgeCase[]>([])
  const navigate = useNavigate()
  const { reducedMotion } = useSettings()
  const osReduced = useReducedMotion()
  const calm = reducedMotion || osReduced
  const hero = useRef<HTMLElement>(null)
  const { scrollYProgress } = useScroll({ target: hero, offset: ['start start', 'end start'] })
  // the train pulls in as the page scrolls; the headline lifts away
  const trainX = useTransform(scrollYProgress, [0, 1], calm ? ['0%', '0%'] : ['18%', '-38%'])
  const headY = useTransform(scrollYProgress, [0, 1], calm ? [0, 0] : [0, -80])
  const headO = useTransform(scrollYProgress, [0, 0.7], calm ? [1, 1] : [1, 0.2])

  useEffect(() => {
    loadNetwork().then((n) => setStations(n.stations)).catch(() => {})
    edgeApi.list().then((r) => setCases(r.result)).catch(() => {})
  }, [])

  const same = from && to && from.code === to.code
  const ready = from && to && !same && date
  const go = () => { if (ready) navigate(`/results?from=${from.code}&to=${to.code}&date=${date}`) }
  const quick = (a: string, b: string) => {
    const f = stations.find((s) => s.code === a)
    const t = stations.find((s) => s.code === b)
    if (f && t) { setFrom(asSuggestion(f)); setTo(asSuggestion(t)) }
  }
  const pickOnMap = (s: Station) => {
    if (!from || (from && to)) { setFrom(asSuggestion(s)); setTo(null) }
    else if (s.code !== from.code) setTo(asSuggestion(s))
  }

  return (
    <div className="home">
      <section className="hero" ref={hero} data-theme="ops">
        <HeroPhoto />
        <div className="hero-grid" aria-hidden />
        <motion.div className="hero-copy" style={{ y: headY, opacity: headO }}>
          <span className="sign">Platform 01 <span className="mono">RailFix reservation</span></span>
          <h1>Every berth.<br />Every segment.<br /><span className="accent">Accounted for.</span></h1>
          <p>
            A reservation engine that books a berth for exactly the stretch you travel, then lets the next
            passenger have the rest. Search runs on a binary search tree and BFS; seats on a segment tree.
          </p>
        </motion.div>
        <motion.div className="hero-train" style={{ x: trainX }} aria-hidden>
          <TrainArt cars={5} />
        </motion.div>
        <div className="hero-track" aria-hidden />
      </section>

      <motion.form
        className="counter"
        onSubmit={(e) => { e.preventDefault(); go() }}
        initial={calm ? false : { y: 24, opacity: 0 }}
        animate={{ y: 0, opacity: 1 }}
        transition={{ delay: 0.15, duration: 0.4 }}
        aria-label="Search trains"
      >
        <div className="counter-head">
          <span className="upper">Book a journey</span>
          <span className="quick">
            {QUICK.map(([a, b, label]) => (
              <button type="button" key={label} className="btn-link" onClick={() => quick(a, b)}>{label}</button>
            ))}
          </span>
        </div>
        <div className="counter-row">
          <StationInput label="From" value={from} onChange={setFrom} />
          <button type="button" className="swap" aria-label="Swap From and To" onClick={() => { setFrom(to); setTo(from) }}>⇄</button>
          <StationInput label="To" value={to} onChange={setTo} />
          <label className="field date">
            <span>Date</span>
            <input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
          </label>
          <button type="submit" className="btn-saffron go" disabled={!ready}>Find trains</button>
        </div>
        {same && <p className="error small">From and To must be different stations.</p>}
      </motion.form>

      <section className="screen home-map">
        <div className="map-side">
          <span className="sign">Network <span className="mono">{stations.length || '…'} stations</span></span>
          <h2>Pick stations straight from the network</h2>
          <p className="muted">
            Every dot and line is a station and track from the backend's graph. Click one station for
            <b> From</b>, another for <b>To</b>. Scroll to zoom, drag to pan.
          </p>
          <dl className="kv pick">
            <dt>From</dt><dd>{from ? `${from.code} · ${from.name}` : '—'}</dd>
            <dt>To</dt><dd>{to ? `${to.code} · ${to.name}` : '—'}</dd>
          </dl>
          <div className="row">
            <button className="btn-primary" disabled={!ready} onClick={go}>Find trains</button>
            {(from || to) && <button className="btn-ghost" onClick={() => { setFrom(null); setTo(null) }}>Clear</button>}
          </div>
        </div>
        <RailMap height={620} labels="key" onStation={pickOnMap}
          endpoints={[from?.code, to?.code].filter(Boolean) as string[]}
          caption="Outline: Survey of India boundary (DataMeet, simplified); stations placed by their coordinates." />
      </section>

      {cases.length > 0 && (
        <section className="screen board-wrap">
          <div className="board" data-theme="ops">
            <div className="board-head">
              <span className="upper">Where booking breaks · and how RailFix handles it</span>
              <Link to="/edge-cases" className="btn-sm btn-ghost">All scenarios →</Link>
            </div>
            <table className="board-table">
              <thead><tr><th>No.</th><th>Scenario</th><th>Structures</th><th className="r">Run</th></tr></thead>
              <tbody>
                {cases.map((c, k) => (
                  <tr key={c.id}>
                    <td className="mono">{String(k + 1).padStart(2, '0')}</td>
                    <td>{c.title}</td>
                    <td className="mono small">{c.structures.join(' · ')}</td>
                    <td className="r"><Link to={`/edge-cases#${c.id}`}>Board →</Link></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      )}
    </div>
  )
}
