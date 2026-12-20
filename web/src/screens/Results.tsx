import { AnimatePresence, motion } from 'framer-motion'
import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, COACH_PREFIX, duration, type Availability, type Route, type RouteMode, type TrainRow } from '../api/railfix'
import type { InspectorPayload } from '../api/types'
import RailMap from '../components/RailMap'
import { traceLayers } from '../inspector/graphTrace'
import { useInspector } from '../inspector/InspectorContext'
import { PlayerBar, usePlayer } from '../inspector/StructureCard'

const SORTS = [['departure', 'Departure'], ['duration', 'Duration'], ['arrival', 'Arrival'], ['distance', 'Distance']] as const
const MODES: [RouteMode, string, string][] = [
  ['fastest', 'Fastest', 'Dijkstra on minutes, plus a penalty per change'],
  ['cheapest', 'Cheapest', 'Dijkstra on fare plus a charge per ticket'],
  ['fewest_changes', 'Fewest changes', 'Breadth-first search: one edge = one train'],
]

const fmtDate = (d: string) =>
  new Date(`${d}T00:00:00`).toLocaleDateString('en-IN', { weekday: 'short', day: 'numeric', month: 'short', year: 'numeric' })

function ClassTile({ a, to }: { a: Availability; to: string }) {
  const kind = a.status.startsWith('AVAILABLE') ? 'ok' : a.status === 'BERTH CHANGE' ? 'split' : 'wl'
  return (
    <Link to={to} className={`class-tile ${kind}`} title={kind === 'split'
      ? `${a.upper_bound} berth-segments free, but no single berth covers the whole trip. RailFix can offer a planned berth change.`
      : `Open ${a.class} coaches`}>
      <span className="cls">{a.class}</span>
      <span className="st">{kind === 'ok' ? <><b className="num">{a.available}</b> avl</> : kind === 'split' ? 'Berth change' : 'Waitlist'}</span>
      {a.fare !== undefined && <span className="fare num">₹{a.fare.toLocaleString('en-IN')}</span>}
    </Link>
  )
}

function JourneyCard({ r, date, selected, onSelect }: { r: TrainRow; date: string; selected: boolean; onSelect: () => void }) {
  const between = r.stops.length - 2
  return (
    <motion.li layout className={`journey ${selected ? 'selected' : ''}`}>
      <button className="journey-hit" onClick={onSelect} aria-pressed={selected} aria-label={`Show ${r.train.number} ${r.train.name} on the map`} />
      <div className="j-id">
        <span className="j-num mono">{r.train.number}</span>
        <span className="j-name">{r.train.name}</span>
        <span className="j-type">{r.train.type}</span>
        <span className="j-days">
          {['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'].map((d) => (
            <i key={d} className={r.train.runs_on.includes(d) ? 'on' : ''} title={d}>{d[0]}</i>
          ))}
        </span>
      </div>
      <div className="j-times">
        <div className="j-end">
          <span className="t num">{r.dep}</span>
          <span className="stn mono">{r.from}</span>
        </div>
        <div className="j-line">
          <span className="dur num">{duration(r.duration_min)}</span>
          <span className="line">
            {r.stops.map((s, k) => <i key={s} style={{ left: `${(k / (r.stops.length - 1)) * 100}%` }} title={s} />)}
          </span>
          <span className="tiny muted">{r.km.toLocaleString('en-IN')} km · {between} stop{between === 1 ? '' : 's'}</span>
        </div>
        <div className="j-end r">
          <span className="t num">{r.arr}{r.arr_day_offset > 0 && <sup>+{r.arr_day_offset}</sup>}</span>
          <span className="stn mono">{r.to}</span>
        </div>
      </div>
      <div className="j-classes">
        {r.availability.map((a) => (
          <ClassTile key={a.class} a={a}
            to={`/coach?train=${r.train.number}&coach=${COACH_PREFIX[a.class]}1&date=${date}&from=${r.from}&to=${r.to}`} />
        ))}
      </div>
    </motion.li>
  )
}

interface ModeResult { route: Route | null; trace: InspectorPayload | null; all: InspectorPayload[] }

function Connecting({ from, to }: { from: string; to: string }) {
  const [res, setRes] = useState<Partial<Record<RouteMode, ModeResult>>>({})
  const [mode, setMode] = useState<RouteMode>('fastest')
  const [error, setError] = useState('')
  const { show } = useInspector()

  useEffect(() => {
    setError('')
    Promise.all(MODES.map(([m]) => api.routes(from, to, m).then((r) => {
      const all = (Array.isArray(r.inspector) ? r.inspector : [r.inspector]).filter(Boolean) as InspectorPayload[]
      const trace = all.find((p) => (p.snapshot as { type?: string }).type === 'graph_search') ?? null
      return [m, { route: r.result, trace, all }] as const
    })))
      .then((rows) => {
        setRes(Object.fromEntries(rows))
        const first = rows.find(([m]) => m === 'fastest')
        if (first) show(first[1].all)
      })
      .catch((e) => setError(String(e.message)))
  }, [from, to]) // eslint-disable-line react-hooks/exhaustive-deps

  const cur = res[mode]
  const steps = cur?.trace?.steps ?? []
  const pl = usePlayer(steps.length)
  const finalPath = cur?.route?.path ?? []
  const layers = pl.upto < 0
    ? { explored: ((cur?.trace?.snapshot as { visited?: string[] })?.visited ?? []), frontier: [], relax: null, path: finalPath, done: true }
    : traceLayers(steps, pl.upto, finalPath)
  const alternatives = MODES.filter(([m]) => m !== mode).map(([m]) => res[m]?.route?.path ?? []).filter((p) => p.length > 1)
  const pick = (m: RouteMode) => { setMode(m); pl.reset(); const r = res[m]; if (r) show(r.all) }

  const best = useMemo(() => {
    const rs = MODES.map(([m]) => res[m]?.route).filter(Boolean) as Route[]
    return {
      fare: Math.min(...rs.map((r) => r.est_fare_sl)),
      changes: Math.min(...rs.map((r) => r.changes)),
    }
  }, [res])

  if (error) return <p className="error">{error}</p>
  return (
    <div className="connect">
      <div className="connect-list">
        <div className="mode-tiles" role="tablist" aria-label="Routing objective">
          {MODES.map(([m, label, how]) => {
            const r = res[m]?.route
            return (
              <button key={m} role="tab" aria-selected={mode === m} className={`mode-tile ${mode === m ? 'on' : ''}`} onClick={() => pick(m)}>
                <span className="upper">{label}</span>
                {r === undefined ? <span className="muted small">searching…</span> : r === null ? <span className="muted small">no route</span> : (
                  <>
                    <span className="big num">{r.ride_time}</span>
                    <span className="small">
                      <span className={r.changes === best.changes ? 'win' : ''}>{r.changes} change{r.changes === 1 ? '' : 's'}</span> ·{' '}
                      <span className={r.est_fare_sl === best.fare ? 'win' : ''}>₹{r.est_fare_sl.toLocaleString('en-IN')}</span> · {r.km} km
                    </span>
                  </>
                )}
                <span className="tiny muted">{how}</span>
              </button>
            )
          })}
        </div>
        <AnimatePresence mode="wait">
          {cur?.route && (
            <motion.ol key={mode} className="legs-v" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
              {cur.route.legs.map((l, k) => (
                <li key={k}>
                  <div className="leg-stn"><span className="t num">{l.dep}</span><span className="mono">{l.from}</span></div>
                  <div className="leg-body">
                    <b className="mono">{l.train}</b> {l.name}
                    <div className="tiny muted">{duration(l.minutes)} · {l.km} km · {l.stops.length - 2} stops between</div>
                  </div>
                  {k === cur.route!.legs.length - 1 && <div className="leg-stn last"><span className="t num">{l.arr}</span><span className="mono">{l.to}</span></div>}
                  {k < cur.route!.legs.length - 1 && <div className="change">Change at <b className="mono">{l.to}</b> · arrive {l.arr}</div>}
                </li>
              ))}
            </motion.ol>
          )}
        </AnimatePresence>
        <p className="muted tiny">Typical ride times; connection times on a given date are not checked yet.</p>
      </div>
      <div className="connect-map">
        <div className="replay">
          <span className="upper">Search replay</span>
          <span className="tiny muted">{steps.length} steps traced by the backend</span>
          <PlayerBar n={steps.length} pl={pl} />
        </div>
        <RailMap height={560} labels="key" {...layers} alternatives={layers.done ? alternatives : []}
          endpoints={[from, to]} caption={pl.upto < 0 ? 'Final state: every station the search settled, and the chosen path.' : undefined} />
        <div className="map-key">
          <span><i style={{ '--k': 'var(--saffron)' } as React.CSSProperties} />selected route</span>
          <span><i className="dash" style={{ '--k': 'var(--rail-blue)' } as React.CSSProperties} />other objectives</span>
          <span><i className="dot" style={{ '--k': 'var(--tone-inspect)' } as React.CSSProperties} />settled</span>
          <span><i className="dot" style={{ '--k': 'var(--tone-compare)' } as React.CSSProperties} />frontier</span>
          <span><i style={{ '--k': 'var(--tone-compare)' } as React.CSSProperties} />edge being relaxed</span>
        </div>
      </div>
    </div>
  )
}

export default function Results() {
  const [params, setParams] = useSearchParams()
  const from = params.get('from') ?? ''
  const to = params.get('to') ?? ''
  const date = params.get('date') ?? ''
  const tab = params.get('tab') === 'connecting' ? 'connecting' : 'direct'
  const [sort, setSort] = useState('departure')
  const [rows, setRows] = useState<TrainRow[] | null>(null)
  const [sel, setSel] = useState<string | null>(null)
  const [error, setError] = useState('')
  const { show } = useInspector()

  useEffect(() => {
    if (!from || !to || !date || tab !== 'direct') return
    setError('')
    api.searchTrains(from, to, date, sort)
      .then((r) => {
        setRows(r.result.trains)
        setSel((s) => s ?? r.result.trains[0]?.train.number ?? null)
        show(r.inspector)
      })
      .catch((e) => setError(String(e.message)))
  }, [from, to, date, sort, tab]) // eslint-disable-line react-hooks/exhaustive-deps

  if (!from || !to || !date) {
    return (
      <div className="screen empty-state">
        <span className="sign">Journeys</span>
        <h1>No journey yet</h1>
        <p className="muted">Choose two stations on the <Link to="/">search screen</Link>.</p>
      </div>
    )
  }

  const selected = rows?.find((r) => r.train.number === sel)
  const setTab = (t: string) => setParams({ from, to, date, ...(t === 'connecting' ? { tab: t } : {}) })

  return (
    <div className="screen results">
      <header className="route-board">
        <div className="rb-stn"><span className="mono big">{from}</span></div>
        <div className="rb-arrow" aria-hidden><span /></div>
        <div className="rb-stn"><span className="mono big">{to}</span></div>
        <div className="rb-meta">
          <span className="upper">Departing</span>
          <span>{fmtDate(date)}</span>
        </div>
        <Link to="/" className="btn-sm btn-ghost">Change search</Link>
      </header>

      <div className="tabbar">
        <div className="seg" role="tablist">
          <button role="tab" aria-selected={tab === 'direct'} onClick={() => setTab('direct')}>Direct trains</button>
          <button role="tab" aria-selected={tab === 'connecting'} onClick={() => setTab('connecting')}>Connecting journeys</button>
        </div>
        {tab === 'direct' && (
          <div className="row sorts">
            <span className="upper muted">Merge sort by</span>
            <div className="seg">
              {SORTS.map(([k, label]) => (
                <button key={k} aria-pressed={sort === k} onClick={() => setSort(k)}>{label}</button>
              ))}
            </div>
          </div>
        )}
      </div>
      {error && <p className="error">{error}</p>}

      {tab === 'direct' && (
        <div className="direct">
          <div>
            {rows && rows.length === 0 && (
              <div className="note info">No direct train on this date. <button className="btn-link" onClick={() => setTab('connecting')}>See connecting journeys</button></div>
            )}
            <motion.ul layout className="journeys">
              {rows?.map((r) => (
                <JourneyCard key={r.train.number} r={r} date={date} selected={r.train.number === sel} onSelect={() => setSel(r.train.number)} />
              ))}
            </motion.ul>
            <p className="muted tiny">
              Availability is exact for your stretch: the segment tree gives an upper bound in O(log n), then the
              berths are checked one by one. "Berth change" means seats exist only as pieces of different berths.
            </p>
          </div>
          <aside className="direct-map">
            <RailMap height={520} labels="key" compact
              path={selected?.stops ?? []}
              alternatives={(rows ?? []).filter((r) => r.train.number !== sel).map((r) => r.stops)}
              endpoints={[from, to]}
              caption={selected ? `${selected.train.number} ${selected.train.name}: ${selected.stops.join(' · ')}` : undefined} />
            <div className="map-key">
              <span><i style={{ '--k': 'var(--saffron)' } as React.CSSProperties} />selected train</span>
              <span><i className="dash" style={{ '--k': 'var(--rail-blue)' } as React.CSSProperties} />other trains</span>
            </div>
          </aside>
        </div>
      )}

      {tab === 'connecting' && <Connecting from={from} to={to} />}
    </div>
  )
}
