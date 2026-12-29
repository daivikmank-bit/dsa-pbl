import { AnimatePresence, LayoutGroup, motion } from 'framer-motion'
import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { adminApi, bookingApi, type Booking, type CancelResult, type Inbox, type PassengerOut, type WaitEntry } from '../api/railfix'
import { Ticket } from './Booking'

type WL = { rac_limit: number; rac: WaitEntry[]; waitlist: WaitEntry[] }

function why(p: PassengerOut, b: Booking): string {
  if (p.status === 'CNF') {
    return p.booked_as.startsWith('CNF')
      ? `Confirmed at booking: berth ${p.berth?.coach}-${p.berth?.berth} was free on every segment ${b.from}→${b.to}.`
      : `Booked as ${p.booked_as}; promoted when a berth covering ${b.from}→${b.to} was freed.`
  }
  if (p.status === 'RAC') return 'Reservation against cancellation: you share a side lower berth and move up first when a berth frees.'
  if (p.status === 'WL') return 'Waitlisted: no berth covers your whole stretch yet. Senior and ladies quota (heap) are served before general (queue).'
  return 'Cancelled; the refund is shown on the ticket.'
}

function Lane({ title, items, label, limit, moved }: { title: string; items: WaitEntry[]; label: string; limit?: number; moved: Set<string> }) {
  return (
    <div className="lane">
      <div className="lane-head">
        <span className="upper">{title}</span>
        <span className="num tiny muted">{items.length}{limit !== undefined ? ` / ${limit}` : ''}</span>
      </div>
      <ol className="queue">
        <AnimatePresence initial={false}>
          {items.map((e, k) => (
            <motion.li key={e.id} layout layoutId={e.id} className={moved.has(e.pnr) ? 'moved' : ''}
              initial={{ opacity: 0, x: 30 }} animate={{ opacity: 1, x: 0 }}
              exit={{ opacity: 0, x: -60, transition: { duration: 0.4 } }} transition={{ type: 'spring', stiffness: 380, damping: 32 }}>
              <span className="q-pos num">{label}{k + 1}</span>
              <span className="q-name">{e.name}</span>
              <span className="q-meta mono tiny">{e.from}→{e.to}</span>
              <span className={`q-quota q-${e.quota}`}>{e.quota}</span>
            </motion.li>
          ))}
        </AnimatePresence>
        {items.length === 0 && <li className="empty muted small">Empty</li>}
      </ol>
    </div>
  )
}

export default function Pnr() {
  const [params, setParams] = useSearchParams()
  const pnr = params.get('pnr') ?? ''
  const [text, setText] = useState(pnr)
  const [b, setB] = useState<Booking | null>(null)
  const [wl, setWl] = useState<WL | null>(null)
  const [last, setLast] = useState<CancelResult | null>(null)
  const [samples, setSamples] = useState<{ pnr: string; status: string; train: string }[]>([])
  const [error, setError] = useState('')
  const [inbox, setInbox] = useState<Inbox | null>(null)
  const loadInbox = (p: string) => bookingApi.messages(p).then((r) => setInbox(r.result)).catch(() => setInbox(null))

  useEffect(() => {
    adminApi.bookings('2027-01-14', '2027-01-16').then((r) => {
      const bs = r.result.bookings
      const pickOne = (s: string) => bs.find((x) => x.status === s)
      setSamples(['WAITING', 'CONFIRMED'].map(pickOne).filter(Boolean) as typeof samples)
    }).catch(() => {})
  }, [])

  const loadWaitlist = async (bk: Booking) => {
    const w = await bookingApi.waitlist(bk.train, bk.start_date, bk.class)
    setWl(w.result)
    return w.inspector
  }

  useEffect(() => {
    if (!pnr) return
    setError('')
    setText(pnr)
    bookingApi.pnr(pnr)
      .then(async (r) => {
        setB(r.result)
        setLast(null)
        await loadWaitlist(r.result)
        await loadInbox(r.result.pnr)
      })
      .catch((e) => { setB(null); setWl(null); setError(e.message) })
  }, [pnr]) // eslint-disable-line react-hooks/exhaustive-deps

  const cancel = async (passengers?: number[]) => {
    if (!b) return
    setError('')
    try {
      const r = await bookingApi.cancel(b.pnr, passengers)
      setLast(r.result)
      setB(r.result.booking)
      await loadWaitlist(r.result.booking)
      await loadInbox(r.result.booking.pnr)
    } catch (e) {
      setError((e as Error).message)
    }
  }

  const moved = new Set(last?.promoted.map((p) => p.pnr) ?? [])

  return (
    <div className="screen pnr-screen">
      <header className="screen-head">
        <div>
          <span className="sign">PNR enquiry</span>
          <h1>Status, waitlist and why it changed</h1>
        </div>
        <form className="pnr-form" onSubmit={(e) => { e.preventDefault(); if (text.trim()) setParams({ pnr: text.trim() }) }}>
          <label className="field"><span>PNR number</span>
            <input className="pnr-input mono" value={text} onChange={(e) => setText(e.target.value.replace(/\D/g, ''))} inputMode="numeric" maxLength={10} placeholder="10 digits" /></label>
          <button className="btn-primary" type="submit">Check status</button>
        </form>
      </header>
      {samples.length > 0 && (
        <p className="small muted">Seeded examples:{' '}
          {samples.map((s) => <button key={s.pnr} className="btn-link mono" onClick={() => setParams({ pnr: s.pnr })}>{s.pnr}</button>).reduce((a: React.ReactNode[], x, k) => (k ? [...a, ' · ', x] : [x]), [])}
        </p>
      )}
      {error && <p className="note bad" role="alert">{error}</p>}

      {b && (
        <LayoutGroup>
          <div className="pnr-grid">
            <div className="stack-v">
              <Ticket b={b} highlight={last?.cancelled ?? []} />
              <section className="panel">
                <h3>What each status means for you</h3>
                <ul className="why-list">
                  {b.passengers.map((p) => (
                    <li key={p.id}><span className={`pill pill-${p.status.toLowerCase()}`}>{p.current}</span> <b>{p.name}</b> · {why(p, b)}</li>
                  ))}
                </ul>
                {b.status !== 'CANCELLED' && (
                  <div className="actions">
                    {b.passengers.map((p, k) => p.status !== 'CAN' && (
                      <button key={p.id} className="btn-sm" onClick={() => cancel([k + 1])}>Cancel {p.name.split(' ')[0]}</button>
                    ))}
                    <button className="btn-sm btn-danger" onClick={() => cancel()}>Cancel whole ticket</button>
                  </div>
                )}
              </section>
              {inbox && (
                <section className="panel">
                  <h3>Messages <span className="tiny muted">{inbox.messages.length} in inbox{inbox.unread ? ` · ${inbox.unread} new` : ''}</span></h3>
                  {inbox.messages.length === 0 ? <p className="small muted">No messages yet.</p> : (
                    <ol className="events">
                      {[...inbox.messages].reverse().map((m) => (
                        <li key={m.id}><span className={`ev ev-${m.kind === 'CANCEL' ? 'cancel' : m.kind === 'PROMOTE' ? 'up' : 'skip'}`}>{m.kind.toLowerCase()}</span> {m.text}
                          {m.at && <span className="tiny muted"> · {m.at}</span>}</li>
                      ))}
                    </ol>
                  )}
                  <p className="tiny muted">Lab 3 messaging: each event is queued in an outbox, then delivered to this PNR's bounded inbox (both queues on a circular linked list).</p>
                </section>
              )}
            </div>

            <div className="stack-v">
              {wl && (
                <section className="panel wl-board">
                  <header className="row">
                    <span className="upper">Who is waiting · {b.train} {b.class}</span>
                    <span className="tiny muted">run leaving origin {b.start_date}</span>
                  </header>
                  <div className="lanes">
                    <Lane title="RAC" items={wl.rac} label="RAC " limit={wl.rac_limit} moved={moved} />
                    <Lane title="Waitlist" items={wl.waitlist} label="WL " moved={moved} />
                  </div>
                  <p className="tiny muted">Priority quotas (SS, LD) wait in a max-heap; general passengers in a FIFO queue on a circular linked list. Heap sort merges them into the order you see.</p>
                </section>
              )}
              <AnimatePresence>
                {last && (
                  <motion.section className="panel change-log" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }}>
                    <h3>What just happened</h3>
                    <ol className="events">
                      <li><span className="ev ev-cancel">freed</span> Cancelled passenger{last.cancelled.length > 1 ? 's' : ''} {last.cancelled.join(', ')} · refund ₹{last.refund.toLocaleString('en-IN')} · their segments go back to the pool.</li>
                      {last.promoted.map((p) => (
                        <motion.li key={`${p.pnr}-${p.passenger}`} initial={{ opacity: 0, x: -10 }} animate={{ opacity: 1, x: 0 }}>
                          <span className="ev ev-up">promoted</span> PNR <span className="mono">{p.pnr}</span> P{p.passenger}: {p.from} → <b>{p.to}</b>
                          {p.berth ? <> on <b className="mono">{p.berth.coach}-{p.berth.berth} {p.berth.type}</b>, which is free for their whole stretch</> : ': a side-lower share opened up'}.
                        </motion.li>
                      ))}
                      {(last.skipped ?? []).map((s) => (
                        <li key={`${s.pnr}-${s.passenger}-skip`}>
                          <span className="ev ev-skip">skipped</span> {s.name} ({s.list}, {s.from}→{s.to}): {s.reason}.
                        </li>
                      ))}
                      {last.promoted.length === 0 && <li className="muted">Nobody waiting had a stretch that fits what was freed.</li>}
                    </ol>
                    <p className="tiny muted">Promotion is segment-wise: a later passenger whose stretch fits is moved up, instead of everyone being blocked behind the first one who does not fit.</p>
                  </motion.section>
                )}
              </AnimatePresence>
            </div>
          </div>
        </LayoutGroup>
      )}
    </div>
  )
}
