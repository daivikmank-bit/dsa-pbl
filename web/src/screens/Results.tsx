import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, COACH_PREFIX, duration, type Route, type RouteMode, type TrainRow } from '../api/railfix'
import NetworkMap from '../components/NetworkMap'
import { useInspector } from '../inspector/InspectorContext'

const SORTS = [
  ['departure', 'Departure'],
  ['duration', 'Duration'],
  ['arrival', 'Arrival'],
  ['distance', 'Distance'],
] as const

const MODES: [RouteMode, string][] = [
  ['fastest', 'Fastest'],
  ['cheapest', 'Cheapest'],
  ['fewest_changes', 'Fewest changes'],
]

export default function Results() {
  const [params] = useSearchParams()
  const from = params.get('from') ?? ''
  const to = params.get('to') ?? ''
  const date = params.get('date') ?? ''
  const [tab, setTab] = useState<'direct' | 'connecting'>('direct')
  const [sort, setSort] = useState('departure')
  const [mode, setMode] = useState<RouteMode>('fastest')
  const [rows, setRows] = useState<TrainRow[] | null>(null)
  const [route, setRoute] = useState<Route | null | undefined>(undefined)
  const [visited, setVisited] = useState<string[]>([])
  const [error, setError] = useState('')
  const { show } = useInspector()

  useEffect(() => {
    if (!from || !to || !date || tab !== 'direct') return
    setError('')
    api
      .searchTrains(from, to, date, sort)
      .then((r) => {
        setRows(r.result.trains)
        show(r.inspector)
      })
      .catch((e) => setError(String(e.message)))
  }, [from, to, date, sort, tab]) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    if (!from || !to || tab !== 'connecting') return
    setError('')
    api
      .routes(from, to, mode)
      .then((r) => {
        setRoute(r.result)
        const insp = Array.isArray(r.inspector) ? r.inspector[0] : r.inspector
        setVisited(((insp?.snapshot as { visited?: string[] })?.visited ?? []) as string[])
        show(r.inspector)
      })
      .catch((e) => setError(String(e.message)))
  }, [from, to, mode, tab]) // eslint-disable-line react-hooks/exhaustive-deps

  if (!from || !to || !date) {
    return (
      <div className="screen">
        <h1>Results</h1>
        <p className="muted">
          Start from <Link to="/search">Search</Link>.
        </p>
      </div>
    )
  }

  return (
    <div className="screen">
      <h1>
        {from} → {to} <span className="muted">on {date}</span>
      </h1>
      <div className="tabs" role="tablist">
        <button role="tab" aria-selected={tab === 'direct'} onClick={() => setTab('direct')}>
          Direct trains
        </button>
        <button role="tab" aria-selected={tab === 'connecting'} onClick={() => setTab('connecting')}>
          Connecting routes
        </button>
      </div>
      {error && <p className="error">{error}</p>}

      {tab === 'direct' && (
        <>
          <div className="toolbar">
            <span className="muted">Sort by</span>
            {SORTS.map(([k, label]) => (
              <button key={k} className={sort === k ? 'chip on' : 'chip'} onClick={() => setSort(k)}>
                {label}
              </button>
            ))}
          </div>
          {rows && rows.length === 0 && (
            <p className="muted">No direct train on this date. Try the Connecting routes tab.</p>
          )}
          <ul className="train-list">
            {rows?.map((r) => (
              <li key={r.train.number} className="train-card">
                <div className="train-head">
                  <strong>
                    {r.train.number} {r.train.name}
                  </strong>
                  <span className="muted">{r.train.type}</span>
                </div>
                <div className="train-times">
                  <span className="time">{r.dep}</span>
                  <span className="muted">
                    {duration(r.duration_min)} · {r.km} km · {r.stops.length - 2} stops between
                  </span>
                  <span className="time">
                    {r.arr}
                    {r.arr_day_offset > 0 && <sup>+{r.arr_day_offset}</sup>}
                  </span>
                </div>
                <div className="avail">
                  {r.availability.map((a) => (
                    <Link
                      key={a.class}
                      className={a.available > 0 ? 'class-chip ok' : 'class-chip wl'}
                      to={`/coach?train=${r.train.number}&coach=${COACH_PREFIX[a.class]}1&date=${date}&from=${from}&to=${to}`}
                    >
                      <strong>{a.class}</strong> {a.status}
                    </Link>
                  ))}
                </div>
              </li>
            ))}
          </ul>
        </>
      )}

      {tab === 'connecting' && (
        <div className="split">
          <div>
            <div className="toolbar">
              {MODES.map(([k, label]) => (
                <button key={k} className={mode === k ? 'chip on' : 'chip'} onClick={() => setMode(k)}>
                  {label}
                </button>
              ))}
            </div>
            {route === null && <p className="muted">No route found.</p>}
            {route && (
              <div className="route">
                <p>
                  <strong>{route.ride_time}</strong> on trains · {route.km} km · {route.changes} change
                  {route.changes === 1 ? '' : 's'} · about ₹{route.est_fare_sl} in Sleeper
                </p>
                <ol className="legs">
                  {route.legs.map((l, k) => (
                    <li key={k}>
                      <strong>
                        {l.train} {l.name}
                      </strong>
                      <div>
                        {l.from} {l.dep} → {l.to} {l.arr} <span className="muted">({duration(l.minutes)})</span>
                      </div>
                    </li>
                  ))}
                </ol>
                <p className="muted small">
                  Typical ride times; connection times on a given date are not checked yet.
                </p>
              </div>
            )}
          </div>
          <NetworkMap highlight={route?.path ?? []} visited={visited} endpoints={[from, to]} />
        </div>
      )}
    </div>
  )
}
