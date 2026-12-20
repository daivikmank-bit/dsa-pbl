import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { bookingApi, type Booking, type CancelResult, type WaitEntry } from '../api/railfix'
import { useInspector } from '../inspector/InspectorContext'
import { Ticket } from './Booking'

export default function Pnr() {
  const [params, setParams] = useSearchParams()
  const pnr = params.get('pnr') ?? ''
  const [text, setText] = useState(pnr)
  const [b, setB] = useState<Booking | null>(null)
  const [wl, setWl] = useState<{ rac_limit: number; rac: WaitEntry[]; waitlist: WaitEntry[] } | null>(null)
  const [last, setLast] = useState<CancelResult | null>(null)
  const [error, setError] = useState('')
  const { show } = useInspector()

  const loadWaitlist = async (bk: Booking) => {
    const w = await bookingApi.waitlist(bk.train, bk.start_date, bk.class)
    setWl(w.result)
    return w.inspector
  }

  useEffect(() => {
    if (!pnr) return
    setError('')
    bookingApi
      .pnr(pnr)
      .then(async (r) => {
        setB(r.result)
        setLast(null)
        show(r.inspector)
        await loadWaitlist(r.result)
      })
      .catch((e) => {
        setB(null)
        setWl(null)
        setError(e.message)
      })
  }, [pnr]) // eslint-disable-line react-hooks/exhaustive-deps

  const cancel = async (passengers?: number[]) => {
    if (!b) return
    setError('')
    try {
      const r = await bookingApi.cancel(b.pnr, passengers)
      setLast(r.result)
      setB(r.result.booking)
      show(r.inspector)
      await loadWaitlist(r.result.booking)
    } catch (e) {
      setError((e as Error).message)
    }
  }

  const moved = new Set(last?.promoted.map((p) => p.pnr) ?? [])

  return (
    <div className="screen">
      <h1>PNR status and waitlist</h1>
      <form className="search-form" onSubmit={(e) => { e.preventDefault(); if (text.trim()) setParams({ pnr: text.trim() }) }}>
        <label className="field">
          <span>PNR</span>
          <input value={text} onChange={(e) => setText(e.target.value)} inputMode="numeric" maxLength={10} placeholder="10-digit PNR" />
        </label>
        <button className="primary" type="submit">Check</button>
      </form>
      {error && <p className="error" role="alert">{error}</p>}
      {b && (
        <div className="split">
          <div>
            <Ticket b={b} highlight={last?.cancelled ?? []} />
            {b.status !== 'CANCELLED' && (
              <div className="actions">
                {b.passengers.map((p, k) => p.status !== 'CAN' && (
                  <button key={p.id} onClick={() => cancel([k + 1])}>Cancel {p.name}</button>
                ))}
                <button className="danger" onClick={() => cancel()}>Cancel whole ticket</button>
              </div>
            )}
            {last && (
              <div className="panel">
                <p>Refund ₹{last.refund}. {last.promoted.length === 0 ? 'Nobody was waiting for a seat that fits.' : 'Moved up:'}</p>
                <ul>
                  {last.promoted.map((p) => (
                    <li key={`${p.pnr}-${p.passenger}`} className="promoted">
                      PNR {p.pnr} passenger {p.passenger}: {p.from} → <strong>{p.to}</strong>
                      {p.berth && ` (${p.berth.coach}-${p.berth.berth} ${p.berth.type})`}
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
          {wl && (
            <div className="wl-columns">
              <div>
                <h3>RAC <span className="muted small">({wl.rac.length}/{wl.rac_limit})</span></h3>
                <WaitList items={wl.rac} moved={moved} label="RAC" />
              </div>
              <div>
                <h3>Waitlist <span className="muted small">({wl.waitlist.length})</span></h3>
                <WaitList items={wl.waitlist} moved={moved} label="WL" />
              </div>
              <p className="muted small">
                {b.train} {b.class}, run leaving origin {b.start_date}. Senior-citizen and ladies quota (heap) go before
                general (queue).
              </p>
            </div>
          )}
        </div>
      )}
    </div>
  )
}

function WaitList({ items, moved, label }: { items: WaitEntry[]; moved: Set<string>; label: string }) {
  if (!items.length) return <p className="muted">Empty</p>
  return (
    <ol className="waitlist">
      {items.map((e, k) => (
        <li key={e.id} className={moved.has(e.pnr) ? 'moved' : ''}>
          <span className="pos">{label} {k + 1}</span> {e.name} <span className="muted small">{e.from}→{e.to} · {e.quota} · {e.pnr}</span>
        </li>
      ))}
    </ol>
  )
}
