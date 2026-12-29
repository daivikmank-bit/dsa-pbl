import { useCallback, useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { apiGet, apiPost } from '../api/client'
import type { InspectorPayload } from '../api/types'
import { useInspector } from '../inspector/InspectorContext'

// The database behind the structures: the SQLite file, its live event log, and one
// run's RAC / waitlist read twice (from the queue + heap, and from the tables).

interface Status {
  path: string; bytes: number; bookings: number; passengers: number; events: number
  by_status: Record<string, number>; loaded_from: string; load_seconds: number
  bookings_in_memory: number; last_sql: string[]
}
interface DbEvent { id: number; at: string; kind: string; pnr: string | null; detail: string }
interface MemRow { id: string; pnr: string; name: string; quota: string; from: string; to: string; list: string; position: number }
interface DbRow { pnr: string; idx: number; name: string; status: string; seq: number; quota: string; from_code: string; to_code: string }
interface Waitlist { train: string; start_date: string; class: string; rac_limit: number; memory: MemRow[]; database: DbRow[] }
interface Consistency {
  bookings_in_memory: number; bookings_in_database: number; waiting_passengers: number
  mismatched: string[]; only_in_memory: string[]; only_in_database: string[]; consistent: boolean
}

const DEMO = { train: '20601', start_date: '2027-01-15', cls: '2A', cancel: '7120115000' }
const KIND_TONE: Record<string, string> = {
  BOOK: 'k-book', CANCEL: 'k-cancel', PROMOTE: 'k-promote', SKIP: 'k-skip', HOLD_EXPIRED: 'k-cancel', RESET: 'k-reset', PURGE: 'k-reset',
}

const kb = (n: number) => (n > 1e6 ? `${(n / 1e6).toFixed(1)} MB` : `${Math.round(n / 1024)} KB`)

export default function Database() {
  const [status, setStatus] = useState<Status | null>(null)
  const [events, setEvents] = useState<DbEvent[]>([])
  const [wl, setWl] = useState<Waitlist | null>(null)
  const [check, setCheck] = useState<Consistency | null>(null)
  const [run, setRun] = useState({ train: DEMO.train, start_date: DEMO.start_date, cls: DEMO.cls })
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const [live, setLive] = useState(true)
  const { show } = useInspector()

  const refresh = useCallback(async (withInspector = false) => {
    try {
      const q = new URLSearchParams(run).toString()
      const [s, e, w] = await Promise.all([
        apiGet<Status>('/db/status'),
        apiGet<{ events: DbEvent[] }>('/db/events?limit=40'),
        apiGet<Waitlist>(`/db/waitlist?${q}`),
      ])
      setStatus(s.result); setEvents(e.result.events); setWl(w.result); setErr('')
      if (withInspector && w.inspector) show(w.inspector as InspectorPayload | InspectorPayload[])
    } catch (x) {
      setErr(String((x as Error).message ?? x))
    }
  }, [run, show])

  useEffect(() => { refresh(true) }, [refresh])
  useEffect(() => {
    if (!live) return
    const t = window.setInterval(() => refresh(false), 1500)
    return () => window.clearInterval(t)
  }, [live, refresh])

  async function act(fn: () => Promise<unknown>) {
    setBusy(true)
    try { await fn(); setCheck(null); await refresh(true) } catch (x) { setErr(String((x as Error).message ?? x)) } finally { setBusy(false) }
  }

  const rac = wl?.memory.filter((r) => r.list === 'RAC') ?? []
  const wait = wl?.memory.filter((r) => r.list === 'WL') ?? []
  const dbRac = wl?.database.filter((r) => r.status === 'RAC') ?? []
  const dbWait = wl?.database.filter((r) => r.status === 'WL') ?? []

  return (
    <div className="screen db-screen">
      <div className="screen-head">
        <h1>Database</h1>
        <label className="toggle-inline small"><input type="checkbox" checked={live} onChange={(e) => setLive(e.target.checked)} /> live (1.5 s)</label>
      </div>
      <p className="lede">
        SQLite keeps every booking so it survives a restart. The hand-written structures still answer every
        search, seat and promotion; at start-up they are rebuilt from these tables.
      </p>
      {err && <p className="error">{err}</p>}

      {status && (
        <dl className="metrics db-metrics">
          <div><dt>File</dt><dd className="mono small">{status.path.split('/').slice(-2).join('/')} · {kb(status.bytes)}</dd></div>
          <div><dt>Loaded from</dt><dd>{status.loaded_from} <span className="small muted">{status.load_seconds}s</span></dd></div>
          <div><dt>Bookings (disk / memory)</dt><dd>{status.bookings.toLocaleString('en-IN')} / {status.bookings_in_memory.toLocaleString('en-IN')}</dd></div>
          <div><dt>Passengers</dt><dd>{status.passengers.toLocaleString('en-IN')} <span className="small muted">
            {['CNF', 'RAC', 'WL', 'CAN'].map((k) => `${k} ${status.by_status[k] ?? 0}`).join(' · ')}</span></dd></div>
        </dl>
      )}

      <div className="db-actions">
        <button disabled={busy} onClick={() => act(async () => {
          const r = await apiGet<Consistency>('/db/consistency'); setCheck(r.result)
        })}>Check memory = disk</button>
        <button disabled={busy} className="btn-ghost" onClick={() => act(() => apiPost(`/pnr/${DEMO.cancel}/cancel`))}>
          Cancel demo ticket {DEMO.cancel}
        </button>
        <Link className="btn-sm btn-ghost" to={`/pnr?pnr=${DEMO.cancel}`}>Open in PNR screen</Link>
        <button disabled={busy} className="btn-ghost" onClick={() => act(() => apiPost('/demo/reset'))}>Reset to seed</button>
        {check && (
          <span className={`db-check ${check.consistent ? 'ok' : 'bad'}`}>
            {check.consistent
              ? `✓ ${check.bookings_in_database.toLocaleString('en-IN')} bookings, ${check.waiting_passengers} waiting: memory and disk match`
              : `✗ ${check.mismatched.length} mismatched, ${check.only_in_memory.length} only in memory, ${check.only_in_database.length} only on disk`}
          </span>
        )}
      </div>

      <section className="panel">
        <div className="db-run">
          <h2>Waiting list, twice</h2>
          <input aria-label="Train" value={run.train} onChange={(e) => setRun({ ...run, train: e.target.value })} size={6} />
          <input aria-label="Run date" type="date" value={run.start_date} onChange={(e) => setRun({ ...run, start_date: e.target.value })} />
          <select aria-label="Class" value={run.cls} onChange={(e) => setRun({ ...run, cls: e.target.value })}>
            {['SL', '3A', '2A', '1A', 'CC'].map((c) => <option key={c}>{c}</option>)}
          </select>
        </div>
        <div className="db-twin">
          <div>
            <h3 className="upper small">Structures <span className="muted">RAC queue · quota max-heap · general queue</span></h3>
            <Rows title={`RAC (${rac.length}/${wl?.rac_limit ?? 0})`} rows={rac.map((r) => [`RAC ${r.position}`, r.name, r.quota, `${r.from}→${r.to}`, r.pnr])} />
            <Rows title={`Waitlist (${wait.length})`} rows={wait.map((r) => [`WL ${r.position}`, r.name, r.quota, `${r.from}→${r.to}`, r.pnr])} />
          </div>
          <div>
            <h3 className="upper small">Tables <span className="muted mono">passengers ⋈ bookings ORDER BY status, seq</span></h3>
            <Rows title={`status = 'RAC' (${dbRac.length})`} rows={dbRac.map((r) => [`seq ${r.seq}`, r.name, r.quota, `${r.from_code}→${r.to_code}`, r.pnr])} />
            <Rows title={`status = 'WL' (${dbWait.length})`} rows={dbWait.map((r) => [`seq ${r.seq}`, r.name, r.quota, `${r.from_code}→${r.to_code}`, r.pnr])} />
            <p className="muted small">The table keeps arrival order (seq); the heap turns it into promotion order (SS, then LD, then GN).</p>
          </div>
        </div>
      </section>

      <section className="panel">
        <h2>Event log <span className="muted small">table events, newest first</span></h2>
        {status && status.last_sql.length > 0 && (
          <pre className="db-sql">{`-- last write, one transaction\nBEGIN;\n${status.last_sql.map((s) => `  ${s};`).join('\n')}\nCOMMIT;`}</pre>
        )}
        <table className="data db-events">
          <thead><tr><th>#</th><th>time</th><th>kind</th><th>PNR</th><th>detail</th></tr></thead>
          <tbody>
            {events.map((e) => (
              <tr key={e.id}>
                <td className="num">{e.id}</td>
                <td className="mono small">{e.at.slice(11, 23)}</td>
                <td><span className={`db-kind ${KIND_TONE[e.kind] ?? ''}`}>{e.kind}</span></td>
                <td className="mono">{e.pnr ? <Link to={`/pnr?pnr=${e.pnr}`}>{e.pnr}</Link> : ''}</td>
                <td className="small">{e.detail}</td>
              </tr>
            ))}
            {events.length === 0 && <tr><td colSpan={5} className="muted">No events yet</td></tr>}
          </tbody>
        </table>
      </section>
    </div>
  )
}

function Rows({ title, rows }: { title: string; rows: string[][] }) {
  return (
    <table className="data db-rows">
      <caption className="small">{title}</caption>
      <tbody>
        {rows.map((r) => (
          <tr key={r[0] + r[4] + r[1]}>
            <td className="num">{r[0]}</td><td>{r[1]}</td><td><span className={`q-quota q-${r[2]}`}>{r[2]}</span></td>
            <td className="mono small">{r[3]}</td><td className="mono small muted">{r[4]}</td>
          </tr>
        ))}
        {rows.length === 0 && <tr><td colSpan={5} className="muted small">empty</td></tr>}
      </tbody>
    </table>
  )
}
