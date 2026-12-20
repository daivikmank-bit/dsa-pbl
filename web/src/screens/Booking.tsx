import { useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { bookingApi, type Booking as BookingT, type Fare, type PassengerIn, type SessionState } from '../api/railfix'
import { useInspector } from '../inspector/InspectorContext'

const PREFS: Record<string, string[]> = {
  SL: ['LB', 'MB', 'UB', 'SL', 'SU'], '3A': ['LB', 'MB', 'UB', 'SL', 'SU'], '2A': ['LB', 'UB', 'SL', 'SU'],
  '1A': ['LB', 'UB'], CC: ['W', 'M', 'A'],
}
const STEPS = ['Train', 'Passengers', 'Fare', 'Confirm', 'Ticket']
const blank = (): PassengerIn => ({ name: '', age: 30, gender: 'M', pref: null })

export default function Booking() {
  const [params] = useSearchParams()
  const choice = {
    train: params.get('train') ?? '', from: params.get('from') ?? '', to: params.get('to') ?? '',
    date: params.get('date') ?? '', class: params.get('class') ?? '',
  }
  const together0 = params.get('together') === '1'
  const berths = (params.get('berths') ?? '').split(',').filter(Boolean)
  const [session, setSession] = useState<SessionState | null>(null)
  const [people, setPeople] = useState<PassengerIn[]>(
    together0 ? [blank(), blank(), blank(), blank()] : berths.length ? berths.map(blank) : [blank()],
  )
  const [quota, setQuota] = useState<'GN' | 'SS' | 'LD'>('GN')
  const [tatkal, setTatkal] = useState(false)
  const [together, setTogether] = useState(together0)
  const [fare, setFare] = useState<Fare | null>(null)
  const [ticket, setTicket] = useState<BookingT | null>(null)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const { show } = useInspector()

  const run = async (fn: () => Promise<void>) => {
    setBusy(true)
    setError('')
    try {
      await fn()
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  useEffect(() => {
    run(async () => {
      const r = await bookingApi.start()
      setSession(r.result)
      show(r.inspector)
    })
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  if (!choice.train) {
    return (
      <div className="screen">
        <h1>Booking</h1>
        <p className="muted">
          Choose a train and class from <Link to="/search">Search</Link> first.
        </p>
      </div>
    )
  }

  const stepIndex = ticket ? 4 : session ? ['train', 'passengers', 'review', 'confirm'].indexOf(session.step) : 0

  const push = (kind: string, data: unknown) =>
    run(async () => {
      const r = await bookingApi.step(session!.id, kind, data)
      setSession(r.result)
      show(r.inspector)
      if (kind === 'passengers') {
        const f = await bookingApi.fare(session!.id)
        setFare(f.result)
        show([...(Array.isArray(r.inspector) ? r.inspector : r.inspector ? [r.inspector] : []), ...(Array.isArray(f.inspector) ? f.inspector : f.inspector ? [f.inspector] : [])])
      }
    })

  const back = () =>
    run(async () => {
      const r = await bookingApi.back(session!.id)
      setSession(r.result)
      show(r.inspector)
    })

  const confirm = () =>
    run(async () => {
      const r = await bookingApi.confirm(session!.id)
      setTicket(r.result)
      show(r.inspector)
    })

  const setP = (k: number, patch: Partial<PassengerIn>) =>
    setPeople((ps) => ps.map((p, i) => (i === k ? { ...p, ...patch } : p)))

  return (
    <div className="screen">
      <h1>
        Book {choice.train} <span className="muted">{choice.from} → {choice.to} · {choice.date} · {choice.class}</span>
      </h1>
      <ol className="stepper">
        {STEPS.map((s, k) => (
          <li key={s} className={k === stepIndex ? 'current' : k < stepIndex ? 'done' : ''}>
            {s}
          </li>
        ))}
      </ol>
      {error && <p className="error" role="alert">{error}</p>}
      {session && session.history.length > 0 && !ticket && (
        <p className="muted small">Steps on the stack: {session.history.join(' → ')}</p>
      )}

      {!ticket && session?.step === 'train' && (
        <div className="panel">
          <p>
            Train <strong>{choice.train}</strong>, {choice.class} class, {choice.from} → {choice.to} on {choice.date}.
          </p>
          <button className="primary" disabled={busy} onClick={() => push('train', choice)}>
            Continue
          </button>
        </div>
      )}

      {!ticket && session?.step === 'passengers' && (
        <div className="panel">
          <table className="pax">
            <thead>
              <tr><th>Name</th><th>Age</th><th>Gender</th><th>Berth preference</th><th /></tr>
            </thead>
            <tbody>
              {people.map((p, k) => (
                <tr key={k}>
                  <td><input aria-label={`Passenger ${k + 1} name`} value={p.name} onChange={(e) => setP(k, { name: e.target.value })} /></td>
                  <td><input aria-label={`Passenger ${k + 1} age`} type="number" min={1} max={120} value={p.age} onChange={(e) => setP(k, { age: Number(e.target.value) })} /></td>
                  <td>
                    <select aria-label={`Passenger ${k + 1} gender`} value={p.gender} onChange={(e) => setP(k, { gender: e.target.value as PassengerIn['gender'] })}>
                      <option value="M">Male</option><option value="F">Female</option><option value="O">Other</option>
                    </select>
                  </td>
                  <td>
                    <select aria-label={`Passenger ${k + 1} berth preference`} value={p.pref ?? ''} onChange={(e) => setP(k, { pref: e.target.value || null })}>
                      <option value="">No preference</option>
                      {(PREFS[choice.class] ?? []).map((t) => <option key={t}>{t}</option>)}
                    </select>
                  </td>
                  <td>{people.length > 1 && <button className="link" onClick={() => setPeople((ps) => ps.filter((_, i) => i !== k))}>Remove</button>}</td>
                </tr>
              ))}
            </tbody>
          </table>
          {people.length < 6 && <button className="link" onClick={() => setPeople((ps) => [...ps, blank()])}>+ Add passenger</button>}
          <div className="options">
            <label>Quota{' '}
              <select value={quota} onChange={(e) => setQuota(e.target.value as 'GN' | 'SS' | 'LD')}>
                <option value="GN">General</option><option value="SS">Senior citizen</option><option value="LD">Ladies</option>
              </select>
            </label>
            <label><input type="checkbox" checked={tatkal} onChange={(e) => setTatkal(e.target.checked)} /> Tatkal</label>
            <label><input type="checkbox" checked={together} onChange={(e) => setTogether(e.target.checked)} /> Seat us together</label>
          </div>
          {berths.length > 0 ? (
            <p className={berths.length === people.length ? 'muted small' : 'error small'}>
              Berths picked on the coach screen: {berths.join(', ')} (one per passenger, in order).
            </p>
          ) : (
            <p className="muted small">Passengers aged 60+ get a lower berth first.</p>
          )}
          <div className="actions">
            <button disabled={busy} onClick={back}>Back</button>
            <button className="primary" disabled={busy || (berths.length > 0 && berths.length !== people.length)}
              onClick={() => push('passengers', { passengers: people, quota, tatkal, together, berths: berths.length ? berths : null })}>
              Continue
            </button>
          </div>
        </div>
      )}

      {!ticket && session?.step === 'review' && fare && (
        <div className="panel">
          <h2>Fare</h2>
          <table className="fare">
            <tbody>
              {fare.lines.map((l) => (
                <tr key={l.name}><td>{l.name}<div className="muted small mono">{l.formula}</div></td><td>₹{l.amount}</td></tr>
              ))}
              <tr><td>Per passenger ({fare.km} km)</td><td>₹{fare.per_passenger}</td></tr>
              <tr className="total"><td>Total for {fare.passengers}</td><td>₹{fare.total}</td></tr>
            </tbody>
          </table>
          <div className="actions">
            <button disabled={busy} onClick={back}>Back</button>
            <button className="primary" disabled={busy} onClick={() => push('review', {})}>Continue</button>
          </div>
        </div>
      )}

      {!ticket && session?.step === 'confirm' && (
        <div className="panel">
          <h2>Confirm</h2>
          <p>
            {session.passengers?.passengers.length} passenger(s), {choice.class}, total ₹{session.review?.fare.total}.
            Payment is a mock button: no money moves.
          </p>
          <div className="actions">
            <button disabled={busy} onClick={back}>Back</button>
            <button className="primary" disabled={busy} onClick={confirm}>Pay and book</button>
          </div>
        </div>
      )}

      {ticket && <Ticket b={ticket} />}
    </div>
  )
}

export function Ticket({ b, highlight = [] }: { b: BookingT; highlight?: number[] }) {
  return (
    <div className="ticket">
      <div className="ticket-head">
        <div>
          <div className="muted small">PNR</div>
          <div className="pnr">{b.pnr}</div>
        </div>
        <span className={`status s-${b.status.toLowerCase()}`}>{b.status}</span>
      </div>
      <p>
        <strong>{b.train} {b.train_name}</strong> · {b.class} · {b.quota}{b.tatkal ? ' · Tatkal' : ''}
        <br />
        {b.from} {b.dep} → {b.to} {b.arr} · {b.date}
      </p>
      <table className="pax-status">
        <thead><tr><th>#</th><th>Name</th><th>Age</th><th>Booked as</th><th>Now</th></tr></thead>
        <tbody>
          {b.passengers.map((p, k) => (
            <tr key={p.id} className={highlight.includes(k + 1) ? 'moved' : ''}>
              <td>{k + 1}</td><td>{p.name}</td><td>{p.age}</td><td>{p.booked_as}</td><td><strong>{p.current}</strong></td>
            </tr>
          ))}
        </tbody>
      </table>
      <p className="muted small">
        Paid ₹{b.total_fare}{b.refunded ? ` · refunded ₹${b.refunded}` : ''} · <Link to={`/pnr?pnr=${b.pnr}`}>Open in PNR status</Link>
      </p>
    </div>
  )
}
