import { AnimatePresence, motion } from 'framer-motion'
import { useEffect, useRef, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import SeatDiagram from '../components/SeatDiagram'
import { bookingApi, type Booking as BookingT, type Fare, type PassengerIn, type SeatView, type SessionState } from '../api/railfix'
import type { InspectorPayload } from '../api/types'
import { useSettings } from '../app/Settings'
import { PlayerBar, usePlayer } from '../inspector/StructureCard'
import TreeView from '../inspector/TreeView'

const PREFS: Record<string, string[]> = {
  SL: ['LB', 'MB', 'UB', 'SL', 'SU'], '3A': ['LB', 'MB', 'UB', 'SL', 'SU'], '2A': ['LB', 'UB', 'SL', 'SU'],
  '1A': ['LB', 'UB'], CC: ['W', 'M', 'A'],
}
const PREF_NAME: Record<string, string> = { LB: 'Lower', MB: 'Middle', UB: 'Upper', SL: 'Side lower', SU: 'Side upper', W: 'Window', M: 'Middle', A: 'Aisle' }
const STEPS = ['Passengers', 'Fare', 'Confirmation', 'Ticket']
const STACK_LABEL: Record<string, string> = { train: 'Train chosen', passengers: 'Passengers', review: 'Fare reviewed' }
const blank = (age = 30): PassengerIn => ({ name: '', age, gender: 'M', pref: null })
const list = (p: InspectorPayload | InspectorPayload[] | undefined) => (Array.isArray(p) ? p : p ? [p] : [])

function Stepper({ at }: { at: number }) {
  return (
    <ol className="stepper" aria-label="Booking steps">
      {STEPS.map((s, k) => (
        <li key={s} className={k === at ? 'current' : k < at ? 'done' : ''} aria-current={k === at ? 'step' : undefined}>
          <span className="num">{String(k + 1).padStart(2, '0')}</span>{s}
        </li>
      ))}
    </ol>
  )
}

/** The session's real stack (history from the backend). Pops animate when the passenger goes Back. */
function BookingStack({ items, popped }: { items: string[]; popped: string | null }) {
  return (
    <div className="bstack" aria-label="Booking stack">
      <div className="upper muted">Booking stack · top first</div>
      <ul>
        <AnimatePresence initial={false}>
          {[...items].reverse().map((s, k) => (
            <motion.li key={s} layout initial={{ opacity: 0, y: -14 }} animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, x: 40, transition: { duration: 0.35 } }} className={k === 0 ? 'top' : ''}>
              <span className="mono tiny">{items.length - 1 - k}</span> {STACK_LABEL[s] ?? s}
              {k === 0 && <span className="tag">top</span>}
            </motion.li>
          ))}
        </AnimatePresence>
      </ul>
      {popped && <p className="tiny pop-note">Back popped “{STACK_LABEL[popped] ?? popped}” in O(1)</p>}
    </div>
  )
}

function HoldClock({ seconds }: { seconds: number }) {
  const [left, setLeft] = useState(seconds)
  useEffect(() => {
    setLeft(seconds)
    const id = window.setInterval(() => setLeft((s) => Math.max(0, s - 1)), 1000)
    return () => window.clearInterval(id)
  }, [seconds])
  return <span className="num">{Math.floor(left / 60)}:{String(left % 60).padStart(2, '0')}</span>
}

function FareTree({ p }: { p: InspectorPayload }) {
  const pl = usePlayer(p.steps.length)
  const step = pl.upto >= 0 ? p.steps[pl.upto] : undefined
  return (
    <div className="fare-tree icard" data-theme="ops" data-tone={step?.op === 'eval' ? 'success' : 'inspect'}>
      <div className="row"><span className="upper">Expression tree · {p.operation}</span><span className="chip-mono">T {p.complexity}</span></div>
      <PlayerBar n={p.steps.length} pl={pl} />
      <TreeView snap={p.snapshot} step={step} />
    </div>
  )
}

export function Ticket({ b, highlight = [] }: { b: BookingT; highlight?: number[] }) {
  const status = b.status.toLowerCase()
  return (
    <motion.article className={`ticket t-${status}`} initial={{ opacity: 0, y: 16, rotateX: 8 }} animate={{ opacity: 1, y: 0, rotateX: 0 }}
      transition={{ duration: 0.5, ease: 'easeOut' }} aria-label={`Ticket PNR ${b.pnr}`}>
      <header className="ticket-band" data-theme="ops">
        <span className="brandmark">Rail<b>Fix</b> · Electronic reservation slip</span>
        <span className={`pill ${b.status === 'CONFIRMED' ? 'pill-cnf' : b.status === 'CANCELLED' ? 'pill-can' : 'pill-rac'}`}>{b.status}</span>
      </header>
      <div className="ticket-main">
        <div className="t-route">
          <div><span className="code">{b.from}</span><span className="time num">{b.dep}</span></div>
          <div className="t-line" aria-hidden><span /></div>
          <div className="r"><span className="code">{b.to}</span><span className="time num">{b.arr}</span></div>
        </div>
        <dl className="t-facts">
          <div><dt>PNR</dt><dd className="mono pnr">{b.pnr}</dd></div>
          <div><dt>Train</dt><dd><b className="mono">{b.train}</b> {b.train_name}</dd></div>
          <div><dt>Date</dt><dd className="num">{b.date}</dd></div>
          <div><dt>Class · quota</dt><dd>{b.class} · {b.quota}{b.tatkal ? ' · Tatkal' : ''}</dd></div>
        </dl>
      </div>
      <div className="perforation" aria-hidden />
      <table className="data t-pax">
        <thead><tr><th>#</th><th>Passenger</th><th>Age</th><th>Booked as</th><th>Current</th></tr></thead>
        <tbody>
          {b.passengers.map((p, k) => (
            <tr key={p.id} className={highlight.includes(k + 1) ? 'moved' : ''}>
              <td className="num">{k + 1}</td><td>{p.name}</td><td className="num">{p.age}</td>
              <td className="mono">{p.booked_as}</td>
              <td><span className={`pill pill-${p.status.toLowerCase()}`}>{p.current}</span></td>
            </tr>
          ))}
        </tbody>
      </table>
      <footer className="ticket-foot">
        <span>Paid <b className="num">₹{b.total_fare.toLocaleString('en-IN')}</b>{b.refunded ? <> · refunded <b className="num">₹{b.refunded.toLocaleString('en-IN')}</b></> : null}</span>
        <Link to={`/pnr?pnr=${b.pnr}`}>Track this PNR →</Link>
      </footer>
    </motion.article>
  )
}

type Where = { names: string[]; ages: number[]; train: string; date: string; from: string; to: string }

/** The berths the hold would take, shown before the fare (a dry run: nothing is held yet). */
function SeatPreview({ v, where }: { v: SeatView; where: Where }) {
  if (v.error) return <div className="note bad">{v.error}. Go Back and pick again.</div>
  return (
    <div className={`note ${v.held.length ? 'ok' : 'bad'}`}>
      <div className="upper tiny muted">Your seats</div>
      {v.held.length > 0
        ? <div><b className="mono">{v.held.join(', ')}</b>{v.waiting > 0 && <> · {v.waiting} passenger(s) would be waitlisted</>}</div>
        : <div>No berth is free for this stretch: everyone would go on the waitlist.</div>}
      {v.together && (v.together.same_bay
        ? <div><b>Seated together</b>: all {v.held.length} in one bay.</div>
        : <div className="bad-text"><b>Not together</b>: the best available is {v.together.bays} bays{v.waiting > 0 ? ' and a waitlist' : ''}. Go Back to try another train or class.</div>)}
      {v.seats && <SeatDiagram seats={v.seats} {...where} />}
      <div className="tiny muted">Not held yet: "Hold berths and continue" reserves them for 10 minutes. If someone books first, you get the next best and see it before paying.</div>
    </div>
  )
}

export default function Booking() {
  const [params] = useSearchParams()
  const choice = {
    train: params.get('train') ?? '', from: params.get('from') ?? '', to: params.get('to') ?? '',
    date: params.get('date') ?? '', class: params.get('class') ?? '',
  }
  const together0 = params.get('together') === '1'
  const berths = (params.get('berths') ?? '').split(',').filter(Boolean)
  const ages0 = (params.get('ages') ?? '').split(',').map(Number).filter((a) => a > 0)
  const [session, setSession] = useState<SessionState | null>(null)
  const [people, setPeople] = useState<PassengerIn[]>(
    ages0.length ? ages0.map((a) => blank(a)) : together0 ? [blank(), blank(), blank(), blank()] : berths.length ? berths.map(() => blank()) : [blank()],
  )
  const [quota, setQuota] = useState<'GN' | 'SS' | 'LD'>('GN')
  const [tatkal, setTatkal] = useState(false)
  const [together, setTogether] = useState(together0 || ages0.length > 1)
  const [fare, setFare] = useState<Fare | null>(null)
  const [fareTree, setFareTree] = useState<InspectorPayload | null>(null)
  const [ticket, setTicket] = useState<BookingT | null>(null)
  const [popped, setPopped] = useState<string | null>(null)
  const [paying, setPaying] = useState(false)
  const [error, setError] = useState('')
  const [busy, setBusy] = useState(false)
  const { dev } = useSettings()
  const started = useRef(false)

  const run = async (fn: () => Promise<void>) => {
    setBusy(true)
    setError('')
    try { await fn() } catch (e) { setError((e as Error).message) } finally { setBusy(false) }
  }

  useEffect(() => {
    if (!choice.train || started.current) return
    started.current = true
    // the Train step is already chosen on the journey screen: push it straight away
    run(async () => {
      const r = await bookingApi.start()
      const t = await bookingApi.step(r.result.id, 'train', choice)
      setSession(t.result)
    })
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  if (!choice.train) {
    return (
      <div className="screen empty-state">
        <span className="sign">Booking</span>
        <h1>Choose a train first</h1>
        <p className="muted">Pick a class on a <Link to="/">journey</Link>, or a berth in the coach explorer.</p>
      </div>
    )
  }

  const at = ticket ? 3 : session?.step === 'review' ? 1 : session?.step === 'confirm' ? 2 : 0

  const push = (kind: string, data: unknown) =>
    run(async () => {
      const r = await bookingApi.step(session!.id, kind, data)
      setSession(r.result)
      setPopped(null)
      if (kind === 'passengers') {
        const f = await bookingApi.fare(session!.id)
        setFare(f.result)
        setFareTree(list(f.inspector).find((p) => p.structure === 'expression_tree') ?? null)
      }
    })

  const back = () =>
    run(async () => {
      const top = session!.history[session!.history.length - 1]
      const r = await bookingApi.back(session!.id)
      setSession(r.result)
      setPopped(top)
    })

  const pay = () =>
    run(async () => {
      setPaying(true)
      await new Promise((res) => window.setTimeout(res, 900)) // mock gateway: nothing is charged
      const r = await bookingApi.confirm(session!.id)
      setTicket(r.result)
      setPaying(false)
    }).finally(() => setPaying(false))

  const setP = (k: number, patch: Partial<PassengerIn>) => setPeople((ps) => ps.map((p, i) => (i === k ? { ...p, ...patch } : p)))
  const hold = session?.review?.hold
  const booked = session?.passengers?.passengers ?? []
  const where: Where = { names: booked.map((p) => p.name), ages: booked.map((p) => p.age), train: choice.train, date: choice.date, from: choice.from, to: choice.to }
  const total = session?.review?.fare.total ?? fare?.total

  return (
    <div className="screen booking">
      <header className="screen-head">
        <div>
          <span className="sign">Booking <span className="mono">{session?.id ?? '…'}</span></span>
          <h1>{ticket ? 'You are booked' : 'Book your journey'}</h1>
        </div>
        <Stepper at={at} />
      </header>
      {error && <p className="note bad" role="alert">{error}</p>}

      <div className="booking-grid">
        <div className="booking-main">
          <AnimatePresence mode="wait">
            {!ticket && session?.step === 'passengers' && (
              <motion.section key="pax" className="panel" initial={{ opacity: 0, x: 20 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -20 }}>
                <h2>Who is travelling</h2>
                <div className="pax-list">
                  {people.map((p, k) => (
                    <fieldset key={k} className="pax-row">
                      <legend className="num">P{k + 1}</legend>
                      <label className="field grow"><span>Name</span>
                        <input value={p.name} onChange={(e) => setP(k, { name: e.target.value })} placeholder="Full name" /></label>
                      <label className="field age"><span>Age</span>
                        <input type="number" min={1} max={120} value={p.age} onChange={(e) => setP(k, { age: Number(e.target.value) })} /></label>
                      <label className="field"><span>Gender</span>
                        <select value={p.gender} onChange={(e) => setP(k, { gender: e.target.value as PassengerIn['gender'] })}>
                          <option value="M">Male</option><option value="F">Female</option><option value="O">Other</option>
                        </select></label>
                      <div className="field"><span>Berth preference</span>
                        <div className="pref-chips" role="radiogroup" aria-label={`Passenger ${k + 1} preference`}>
                          <button type="button" role="radio" aria-checked={!p.pref} onClick={() => setP(k, { pref: null })}>Any</button>
                          {(PREFS[choice.class] ?? []).map((t) => (
                            <button type="button" key={t} role="radio" aria-checked={p.pref === t} onClick={() => setP(k, { pref: t })} title={PREF_NAME[t]}>{t}</button>
                          ))}
                        </div>
                      </div>
                      {p.age >= 60 && <span className="pill pill-info senior-tag">Senior · lower berth first</span>}
                      {people.length > 1 && <button type="button" className="btn-link remove" onClick={() => setPeople((ps) => ps.filter((_, i) => i !== k))}>Remove</button>}
                    </fieldset>
                  ))}
                </div>
                {people.length < 6 && <button className="btn-sm btn-ghost" onClick={() => setPeople((ps) => [...ps, blank()])}>+ Add passenger</button>}
                <div className="options row">
                  <label className="field"><span>Quota</span>
                    <select value={quota} onChange={(e) => setQuota(e.target.value as 'GN' | 'SS' | 'LD')}>
                      <option value="GN">General</option><option value="SS">Senior citizen</option><option value="LD">Ladies</option>
                    </select></label>
                  <label className="check"><input type="checkbox" checked={tatkal} onChange={(e) => setTatkal(e.target.checked)} /> Tatkal</label>
                  <label className="check"><input type="checkbox" checked={together} onChange={(e) => setTogether(e.target.checked)} /> Seat us together</label>
                </div>
                {berths.length > 0 && (
                  <p className={berths.length === people.length ? 'note info' : 'note bad'}>
                    Berths picked in the coach explorer: <b className="mono">{berths.join(', ')}</b> (one per passenger, in order).
                  </p>
                )}
                <div className="actions">
                  <button disabled={busy || session.history.length <= 1} onClick={back}>Back</button>
                  <button className="btn-primary" disabled={busy || people.some((p) => !p.name.trim()) || (berths.length > 0 && berths.length !== people.length)}
                    onClick={() => push('passengers', { passengers: people, quota, tatkal, together, berths: berths.length ? berths : null })}>
                    Continue to fare
                  </button>
                </div>
              </motion.section>
            )}

            {!ticket && session?.step === 'review' && fare && (
              <motion.section key="fare" className="panel" initial={{ opacity: 0, x: 20 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -20 }}>
                {session.passengers?.seat_preview && <SeatPreview v={session.passengers.seat_preview} where={where} />}
                <h2>Fare, line by line</h2>
                <table className="data fare-table">
                  <tbody>
                    {fare.lines.map((l) => (
                      <tr key={l.name} className={l.amount === 0 ? 'zero' : ''}>
                        <td>{l.name}<div className="mono tiny muted">{l.formula}</div></td>
                        <td className="r num">₹{l.amount.toLocaleString('en-IN')}</td>
                      </tr>
                    ))}
                    <tr><td>Per passenger · {fare.km.toLocaleString('en-IN')} km</td><td className="r num">₹{fare.per_passenger.toLocaleString('en-IN')}</td></tr>
                    <tr className="total"><td>Total for {fare.passengers}</td><td className="r num">₹{fare.total?.toLocaleString('en-IN')}</td></tr>
                  </tbody>
                </table>
                <p className="muted tiny">Each line is an expression tree evaluated post-order on the server; the formulas are its in-order form.</p>
                {dev && fareTree && <FareTree p={fareTree} />}
                <div className="actions">
                  <button disabled={busy} onClick={back}>Back</button>
                  <button className="btn-primary" disabled={busy} onClick={() => push('review', {})}>Hold berths and continue</button>
                </div>
              </motion.section>
            )}

            {!ticket && session?.step === 'confirm' && (
              <motion.section key="confirm" className="panel" initial={{ opacity: 0, x: 20 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, x: -20 }}>
                <h2>Confirm and pay</h2>
                {hold && (hold.held.length > 0 ? (
                  <div className="note ok hold">
                    <div>
                      <b>Held for you</b>: <span className="mono">{hold.held.join(', ')}</span>
                      {hold.waiting > 0 && <> · {hold.waiting} passenger(s) would be waitlisted</>}
                      {hold.together && (hold.together.same_bay
                        ? <div><b>Seated together</b>: all {hold.held.length} in one bay.</div>
                        : <div className="bad-text"><b>Not together</b>: the best we can hold is {hold.together.bays} bays{hold.waiting > 0 ? ' and a waitlist' : ''}. Go Back to try another train or class before paying.</div>)}
                      {hold.seats && <SeatDiagram seats={hold.seats} {...where} />}
                      <div className="tiny muted">Nobody else can take {hold.held.length === 1 ? 'it' : 'them'} while you pay. The hold sits in a min-heap keyed by expiry time.</div>
                    </div>
                    <span className="hold-clock"><HoldClock seconds={hold.seconds_left} /></span>
                  </div>
                ) : (
                  <div className="note bad">No berth is free for this trip right now: you would be <b>waitlisted</b>. Nothing has been charged.</div>
                ))}
                {session.hold_expired && <div className="note bad">Your hold expired; berths will be allocated again when you pay.</div>}
                <div className="mock-pay">
                  <div>
                    <div className="upper muted">Amount</div>
                    <div className="big num">₹{total?.toLocaleString('en-IN')}</div>
                  </div>
                  <div className="tiny muted">Demonstration payment: no card details, no money moves. Paying twice books once.</div>
                </div>
                <div className="actions">
                  <button disabled={busy} onClick={back}>Back</button>
                  <button className="btn-saffron" disabled={busy} onClick={pay}>
                    {paying ? <><span className="spinner" aria-hidden /> Processing…</> : `Pay ₹${total?.toLocaleString('en-IN')} (mock)`}
                  </button>
                </div>
              </motion.section>
            )}
          </AnimatePresence>
          {ticket && <Ticket b={ticket} />}
          {!session && !error && <p className="muted">Opening a booking session…</p>}
        </div>

        <aside className="journey-summary">
          <div className="js-route">
            <span className="code">{choice.from}</span>
            <span className="t-line" aria-hidden><span /></span>
            <span className="code">{choice.to}</span>
          </div>
          <dl className="kv">
            <dt>Train</dt><dd>{choice.train}</dd>
            <dt>Date</dt><dd>{choice.date}</dd>
            <dt>Class</dt><dd>{choice.class}</dd>
            <dt>Passengers</dt><dd>{session?.passengers?.passengers.length ?? people.length}</dd>
            {total !== undefined && <><dt>Total</dt><dd>₹{total.toLocaleString('en-IN')}</dd></>}
            {hold && hold.held.length > 0 && !ticket && <><dt>Hold</dt><dd><HoldClock seconds={hold.seconds_left} /></dd></>}
          </dl>
          {session && !ticket && (dev || popped) && <BookingStack items={session.history} popped={popped} />}
          <Link to={`/coach?train=${choice.train}&coach=${{ SL: 'S', '3A': 'B', '2A': 'A', '1A': 'H', CC: 'C' }[choice.class] ?? 'S'}1&date=${choice.date}&from=${choice.from}&to=${choice.to}`} className="small">See the coaches →</Link>
        </aside>
      </div>
    </div>
  )
}
