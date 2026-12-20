import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, type BerthRow, type CoachView } from '../api/railfix'
import { useInspector } from '../inspector/InspectorContext'

export default function Coach() {
  const [params, setParams] = useSearchParams()
  const train = params.get('train') ?? ''
  const coach = params.get('coach') ?? ''
  const date = params.get('date') ?? ''
  const from = params.get('from') ?? ''
  const to = params.get('to') ?? ''
  const [view, setView] = useState<CoachView | null>(null)
  const [hover, setHover] = useState<BerthRow | null>(null)
  const [selected, setSelected] = useState<number[]>([])
  const [error, setError] = useState('')
  const { show } = useInspector()

  useEffect(() => {
    if (!train || !coach) return
    setError('')
    setSelected([])
    api
      .coach(train, coach, date, from, to)
      .then((r) => {
        setView(r.result)
        show(r.inspector)
      })
      .catch((e) => setError(String(e.message)))
  }, [train, coach, date, from, to]) // eslint-disable-line react-hooks/exhaustive-deps

  if (!train) {
    return (
      <div className="screen">
        <h1>Coach view</h1>
        <p className="muted">
          Pick a class on the <Link to="/search">results</Link> page to open its coaches.
        </p>
      </div>
    )
  }

  const bays: BerthRow[][] = []
  for (const b of view?.berths ?? []) (bays[b.bay] ??= []).push(b)

  return (
    <div className="screen">
      <h1>
        {train} · {coach} <span className="muted">{from} → {to} on {date}</span>
      </h1>
      {error && <p className="error">{error}</p>}
      {view && (
        <>
          <div className="tabs" role="tablist">
            {view.coaches.map((c) => (
              <button
                key={c}
                role="tab"
                aria-selected={c === view.coach}
                onClick={() => setParams({ train, coach: c, date, from, to })}
              >
                {c}
              </button>
            ))}
          </div>
          <p className="muted">
            {view.free} berths in {view.class} are free for your whole stretch. Each berth's bar shows the route
            segments it is sold for; your stretch is outlined.
          </p>
          <div className="bays">
            {bays.map((bay, k) => (
              <div key={k} className="bay">
                <span className="bay-label">Bay {k + 1}</span>
                {bay.map((b) => (
                  <button
                    key={b.berth}
                    className={`berth ${b.free ? 'free' : 'taken'} ${selected.includes(b.berth) ? 'selected' : ''}`}
                    disabled={!b.free}
                    onMouseEnter={() => setHover(b)}
                    onMouseLeave={() => setHover(null)}
                    onFocus={() => setHover(b)}
                    onClick={() =>
                      setSelected((s) => (s.includes(b.berth) ? s.filter((x) => x !== b.berth) : [...s, b.berth]))
                    }
                    aria-label={`Berth ${b.berth} ${b.type} ${b.free ? 'free' : 'taken'} for your stretch`}
                  >
                    <span className="berth-no">{b.berth}</span>
                    <span className="berth-type">{b.type}</span>
                    <span className="segbar">
                      {b.bits.split('').map((bit, s) => (
                        <i
                          key={s}
                          className={`${bit === '1' ? 'sold' : ''} ${s >= view.i && s < view.j ? 'mine' : ''}`}
                        />
                      ))}
                    </span>
                  </button>
                ))}
              </div>
            ))}
          </div>
          <div className="berth-detail">
            {hover ? (
              <>
                <strong>
                  {view.coach}-{hover.berth} ({hover.type})
                </strong>
                <ul>
                  {view.segments.map((seg, s) => (
                    <li key={seg} className={hover.bits[s] === '1' ? 'sold' : ''}>
                      {seg}: {hover.bits[s] === '1' ? 'sold' : 'free'}
                    </li>
                  ))}
                </ul>
              </>
            ) : (
              <span className="muted">Hover a berth to see which segments are sold.</span>
            )}
          </div>
          <div className="actions">
            <Link className="button primary" to={`/booking?train=${train}&from=${from}&to=${to}&date=${date}&class=${view.class}${selected.length ? `&berths=${selected.map((b) => `${view.coach}-${b}`).join(',')}` : ''}`}>
              {selected.length ? `Book ${selected.map((b) => `${view.coach}-${b}`).join(', ')}` : `Book ${view.class}`}
            </Link>
            <Link className="button" to={`/booking?train=${train}&from=${from}&to=${to}&date=${date}&class=${view.class}&together=1`}>
              Seat my family together
            </Link>
            <span className="muted small">
              {selected.length ? 'One picked berth per passenger.' : 'Pick berths, or let RailFix choose by best fit (lower berths for seniors).'}
            </span>
          </div>
        </>
      )}
    </div>
  )
}
