import { AnimatePresence, motion } from 'framer-motion'
import { useEffect, useMemo, useState } from 'react'
import { CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { tatkalApi, type TatkalFrame, type TatkalParams, type TatkalResult } from '../api/railfix'
import type { InspectorPayload } from '../api/types'
import HeapView from '../inspector/HeapView'
import { useInspector } from '../inspector/InspectorContext'

const DEFAULTS: TatkalParams = { users: 10000, bots: 200, seats: 400, seed: 42, server_rps: 50 }
type Mode = 'race' | 'fair'
// validated on the navy surface: distinct under protan/deutan/tritan simulation
const C: Record<Mode, string> = { fair: '#4d8dff', race: '#d9771f' }
const SPEEDS = [0.5, 1, 2, 4]

interface Run { result: TatkalResult; frames: TatkalFrame[]; inspector: InspectorPayload[] }

const clock = (ms: number) => {
  const s = Math.floor(ms / 1000)
  return `10:00:${String(s % 60).padStart(2, '0')}.${Math.floor((ms % 1000) / 100)}${s >= 60 ? ` +${Math.floor(s / 60)}m` : ''}`
}
const fmt = (n: number | null | undefined) => (n == null ? '—' : n.toLocaleString('en-IN'))

/** Requests that arrived since the previous frame, drawn as tokens. Each token stands for `per` real requests. */
function TokenStream({ prev, cur, fair }: { prev?: TatkalFrame; cur: TatkalFrame; fair: boolean }) {
  const dU = Math.max(0, (cur.req_users ?? 0) - (prev?.req_users ?? 0))
  const dB = Math.max(0, (cur.req_bots ?? 0) - (prev?.req_bots ?? 0))
  const dR = Math.max(0, cur.rejected - (prev?.rejected ?? 0))
  const total = dU + dB
  const per = Math.max(1, Math.ceil(total / 28))
  const nU = Math.round(dU / per)
  const nB = Math.round(dB / per)
  const nR = Math.min(nB + nU, Math.round(dR / per))
  const tokens = [...Array(nU).fill('u'), ...Array(nB).fill('b')]
  // interleave deterministically so bots and people arrive mixed
  const mixed = tokens.map((_, k) => tokens[(k * 7) % tokens.length])
  return (
    <div className="tokens" aria-label={`${dU} passenger and ${dB} bot requests arrived; ${dR} rejected`}>
      <div className="tok-lane">
        <AnimatePresence>
          {mixed.map((t, k) => {
            // spread the rejected count evenly through the arrivals
            const rejected = nR > 0 && (k * nR) % mixed.length < nR
            return (
              <motion.i key={`${cur.t}-${k}`} className={`tok ${t === 'b' ? 'bot' : 'user'} ${rejected ? 'rej' : ''}`}
                initial={{ x: 0, opacity: 0 }}
                animate={rejected ? { x: fair ? 150 : 210, y: [0, 0, 26], opacity: [0, 1, 0] } : { x: 300, opacity: [0, 1, 1, 0] }}
                transition={{ duration: 0.9, delay: (k / Math.max(1, mixed.length)) * 0.4, ease: 'linear' }} />
            )
          })}
        </AnimatePresence>
        <span className={`gate ${fair ? '' : 'open'}`}>{fair ? 'Deque rate limiter' : 'No limiter'}</span>
      </div>
      <div className="tiny muted">+{fmt(dU)} passenger · +{fmt(dB)} bot requests · <span className="rej-t">{fmt(dR)} rejected</span> · one dot ≈ {per} request{per > 1 ? 's' : ''}</div>
    </div>
  )
}

function Ring({ ring }: { ring: NonNullable<TatkalFrame['ring']> }) {
  const R = 46
  const frac = ring.size / Math.max(1, ring.capacity)
  const a0 = (ring.head / ring.capacity) * 2 * Math.PI
  const a1 = a0 + frac * 2 * Math.PI
  const pt = (a: number) => [60 + R * Math.sin(a), 60 - R * Math.cos(a)]
  const [x0, y0] = pt(a0)
  const [x1, y1] = pt(Math.min(a1, a0 + 2 * Math.PI - 0.001))
  return (
    <div className="ring">
      <svg viewBox="0 0 120 120" width="112" height="112" aria-label={`Circular queue: ${ring.size} of ${ring.capacity} slots used`}>
        <circle cx="60" cy="60" r={R} className="ring-bg" />
        {ring.size > 0 && <path d={`M${x0} ${y0} A${R} ${R} 0 ${frac > 0.5 ? 1 : 0} 1 ${x1} ${y1}`} className="ring-fill" />}
        <circle cx={x0} cy={y0} r="4" className="ring-head" />
        <text x="60" y="58" textAnchor="middle" className="ring-n">{fmt(ring.size)}</text>
        <text x="60" y="72" textAnchor="middle" className="ring-cap">of {fmt(ring.capacity)}</text>
      </svg>
      <div>
        <div className="upper muted">Waiting room · circular queue</div>
        <div className="tiny mono muted">head {ring.head} · tail {ring.tail}</div>
        <div className="ring-front">
          {ring.front.map((f) => <span key={f.slot} className={`tok-chip ${f.bot ? 'bot' : 'user'}`} title={`slot ${f.slot}: client ${f.client}${f.bot ? ' (bot)' : ''}`}>{f.client}</span>)}
        </div>
      </div>
    </div>
  )
}

function Limiter({ f }: { f: NonNullable<TatkalFrame['last_flag']> }) {
  return (
    <div className="limiter">
      <div className="upper muted">Last flag · sliding-window deque</div>
      <div className="small">Client <b className="mono">{f.client}</b> sent {f.times.length + 1} requests inside {f.window_ms} ms (limit {f.limit}){f.smart ? ' · smart bot' : ''}</div>
      <div className="cells">
        {f.times.map((t, k) => <span key={k} className="cell wide"><small>{k}</small>{t}</span>)}
        <span className="cell wide rejcell"><small>new</small>{f.t}</span>
      </div>
    </div>
  )
}

function SeatGrid({ seats, users, bots }: { seats: number; users: number; bots: number }) {
  return (
    <div className="seatgrid" role="img" aria-label={`${users} seats to passengers, ${bots} to bots, ${seats - users - bots} left`}>
      {Array.from({ length: seats }, (_, k) => (
        <i key={k} className={k < users ? 'u' : k < users + bots ? 'b' : ''} />
      ))}
    </div>
  )
}

function Arena({ mode, run, k }: { mode: Mode; run: Run; k: number }) {
  const f = run.frames[Math.min(k, run.frames.length - 1)]
  const prev = k > 0 ? run.frames[Math.min(k - 1, run.frames.length - 1)] : undefined
  const done = k >= run.frames.length - 1
  const r = run.result
  const fair = mode === 'fair'
  return (
    <section className={`arena-panel ${mode}`} style={{ '--c': C[mode] } as React.CSSProperties}>
      <header className="arena-head">
        <div>
          <span className="upper" style={{ color: C[mode] }}>{fair ? 'RailFix' : 'Baseline'}</span>
          <h2>{fair ? 'Fair queue' : 'Random race'}</h2>
          <p className="tiny muted">
            {fair
              ? 'Deque rate limiter drops floods · one circular-queue token per person · served first come, first served.'
              : 'Simplified experimental model: every request competes, random winners each 100 ms tick. Not a verified reconstruction of IRCTC\'s actual infrastructure.'}
          </p>
        </div>
        <span className="arena-clock num">{clock(f.t)}</span>
      </header>
      <TokenStream prev={prev} cur={f} fair={fair} />
      <div className="arena-mid">
        {f.ring ? <Ring ring={f.ring} /> : (
          <div className="pool">
            <div className="upper muted">Contention pool</div>
            <div className="big num">{fmt(f.queue)}</div>
            <div className="tiny muted">requests retrying; no order kept</div>
          </div>
        )}
        <div className="heap-mini">
          <div className="upper muted">Event min-heap · next to fire ({fmt(f.events_pending)} pending)</div>
          {f.heap_top && f.heap_top.length > 0
            ? <HeapView snap={{ type: 'heap', kind: 'min', array: f.heap_top }} />
            : <span className="muted small">empty</span>}
        </div>
      </div>
      {f.last_flag && <Limiter f={f.last_flag} />}
      <div className="upper muted">Seats · {fmt(r.seats)}</div>
      <SeatGrid seats={r.seats} users={f.booked_users} bots={f.booked_bots} />
      <dl className="metrics">
        <div><dt>Passengers booked</dt><dd className="num">{fmt(f.booked_users)}</dd></div>
        <div><dt>Bot bookings</dt><dd className={`num ${f.booked_bots > f.booked_users ? 'bad' : ''}`}>{fmt(f.booked_bots)}</dd></div>
        <div><dt>Seats left</dt><dd className="num">{fmt(f.seats_left)}</dd></div>
        <div><dt>Requests rejected</dt><dd className="num">{fmt(f.rejected)}</dd></div>
        <div><dt>Sample passenger</dt><dd className="num">{f.sample_booked ? 'booked' : f.sample_position != null ? `#${fmt(f.sample_position)} in queue` : `${f.sample_tries} tries`}</dd></div>
        <div><dt>Mean wait</dt><dd className="num">{done ? `${fmt(r.wait_ms.mean)} ms` : '…'}</dd></div>
        <div><dt>Order fairness</dt><dd className="num" title="1 − out-of-order pairs / all pairs, counted by merge sort">{done && r.order_fairness != null ? r.order_fairness.toFixed(3) : '…'}</dd></div>
        <div><dt>Bot share</dt><dd className="num">{done ? `${Math.round(r.bot_share * 100)}%` : '…'}</dd></div>
      </dl>
    </section>
  )
}

export default function TatkalArena() {
  const [p, setP] = useState<TatkalParams>(DEFAULTS)
  const [runs, setRuns] = useState<Partial<Record<Mode, Run>>>({})
  const [k, setK] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState(1)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const { show } = useInspector()
  const total = Math.max(0, ...Object.values(runs).map((r) => r!.frames.length))

  useEffect(() => {
    if (!playing) return
    const id = window.setInterval(() => {
      setK((f) => {
        if (f + 1 >= total) { setPlaying(false); return total - 1 }
        return f + 1
      })
    }, 650 / speed)
    return () => window.clearInterval(id)
  }, [playing, total, speed])

  const start = async () => {
    setBusy(true)
    setError('')
    setPlaying(false)
    try {
      const out: Partial<Record<Mode, Run>> = {}
      for (const mode of ['race', 'fair'] as Mode[]) {
        const r = await tatkalApi.simulate(p, mode)
        const f = await tatkalApi.frames(r.result.run_id)
        out[mode] = { result: r.result, frames: f.result.frames, inspector: (Array.isArray(r.inspector) ? r.inspector : r.inspector ? [r.inspector] : []) }
      }
      setRuns(out)
      setK(0)
      setPlaying(true)
      show([...(out.fair?.inspector ?? []), ...(out.race?.inspector ?? [])])
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const series = useMemo(() => {
    const rows: Record<string, number | null>[] = []
    for (let i = 0; i < total; i++) {
      const row: Record<string, number | null> = { t: (runs.fair?.frames[i] ?? runs.race?.frames[i])?.t ?? i * 250 }
      for (const m of ['race', 'fair'] as Mode[]) {
        const fr = runs[m]?.frames[i] ?? runs[m]?.frames[runs[m]!.frames.length - 1]
        row[`${m}_users`] = fr ? fr.booked_users : null
        row[`${m}_bots`] = fr ? fr.booked_bots : null
      }
      rows.push(row)
    }
    return rows.slice(0, k + 1)
  }, [runs, total, k])

  const field = (key: keyof TatkalParams, label: string, min: number, max: number) => (
    <label className="field">
      <span>{label}</span>
      <input type="number" min={min} max={max} value={p[key]} onChange={(e) => setP({ ...p, [key]: Number(e.target.value) })} />
    </label>
  )

  const chart = (key: 'users' | 'bots', title: string) => (
    <figure className="chart-card">
      <figcaption><span className="upper">{title}</span></figcaption>
      <ResponsiveContainer width="100%" height={190}>
        <LineChart data={series} margin={{ top: 8, right: 16, bottom: 0, left: -8 }}>
          <CartesianGrid stroke="#1d3a63" vertical={false} />
          <XAxis dataKey="t" tickFormatter={(t) => `${(t / 1000).toFixed(1)}s`} stroke="#8aa0bf" fontSize={11} type="number" domain={[0, 'dataMax']} />
          <YAxis stroke="#8aa0bf" fontSize={11} allowDecimals={false} />
          <Tooltip contentStyle={{ background: '#07182e', border: '1px solid #2b4c7a', fontSize: 12 }} labelFormatter={(t) => clock(Number(t))} />
          <Legend wrapperStyle={{ fontSize: 12 }} />
          <Line dataKey={`race_${key}`} name="Random race" stroke={C.race} strokeWidth={2} dot={false} isAnimationActive={false} />
          <Line dataKey={`fair_${key}`} name="Fair queue" stroke={C.fair} strokeWidth={2} dot={false} isAnimationActive={false} />
        </LineChart>
      </ResponsiveContainer>
    </figure>
  )

  return (
    <div className="screen arena-screen">
      <header className="screen-head">
        <div>
          <span className="sign">Ops · Tatkal window <span className="mono">10:00:00</span></span>
          <h1>Tatkal Arena</h1>
          <p className="lede">The same seeded crowd hits two systems. Every number and frame below comes from the backend's
            discrete-event simulation; the page only replays it.</p>
        </div>
      </header>

      <form className="arena-controls" onSubmit={(e) => { e.preventDefault(); start() }}>
        {field('users', 'Passengers', 10, 200000)}
        {field('bots', 'Bots', 0, 5000)}
        {field('seats', 'Seats', 1, 5000)}
        {field('seed', 'Seed', 0, 999999)}
        {field('server_rps', 'Server req/s', 10, 10000)}
        <button className="btn-saffron" type="submit" disabled={busy}>{busy ? 'Simulating…' : 'Open the window'}</button>
        {total > 0 && (
          <div className="arena-player" role="group" aria-label="Playback">
            <button type="button" className="btn-sm" onClick={() => { if (k >= total - 1) setK(0); setPlaying(!playing) }}>{playing ? '❚❚' : '▶'}</button>
            <input type="range" min={0} max={total - 1} value={k} onChange={(e) => { setPlaying(false); setK(Number(e.target.value)) }} aria-label="Frame" />
            <select value={speed} onChange={(e) => setSpeed(Number(e.target.value))} aria-label="Playback speed">
              {SPEEDS.map((s) => <option key={s} value={s}>{s}×</option>)}
            </select>
            <span className="num tiny muted">{k + 1}/{total}</span>
          </div>
        )}
      </form>
      {error && <p className="note bad">{error}</p>}

      {runs.race && runs.fair ? (
        <>
          <div className="arena">
            <Arena mode="race" run={runs.race} k={k} />
            <Arena mode="fair" run={runs.fair} k={k} />
          </div>
          <div className="charts">
            {chart('users', 'Passengers booked over time')}
            {chart('bots', 'Bot bookings over time')}
          </div>
          {k >= total - 1 && (
            <table className="data verdict">
              <thead><tr><th>Measured</th><th className="r">Random race</th><th className="r">Fair queue</th></tr></thead>
              <tbody>
                {([
                  ['Passengers booked', (r: TatkalResult) => fmt(r.booked_users)],
                  ['Bot bookings', (r: TatkalResult) => fmt(r.booked_bots)],
                  ['Requests rejected', (r: TatkalResult) => fmt(r.rejected)],
                  ['Sold out at', (r: TatkalResult) => (r.sold_out_at_ms == null ? 'not sold out' : clock(r.sold_out_at_ms))],
                  ['Median / p90 wait', (r: TatkalResult) => `${fmt(r.wait_ms.median)} / ${fmt(r.wait_ms.p90)} ms`],
                  ['Order fairness (1 = first come, first served)', (r: TatkalResult) => (r.order_fairness ?? 0).toFixed(3)],
                  ['Out-of-order pairs (merge-sort count)', (r: TatkalResult) => fmt(r.out_of_order_pairs)],
                ] as [string, (r: TatkalResult) => string][]).map(([label, get]) => (
                  <tr key={label}><td>{label}</td><td className="r num">{get(runs.race!.result)}</td><td className="r num">{get(runs.fair!.result)}</td></tr>
                ))}
              </tbody>
            </table>
          )}
        </>
      ) : (
        <div className="arena-empty">
          <p>Set the crowd, then <b>Open the window</b>. Both systems get identical arrivals from the same seed, so a rerun with the same inputs gives the same result.</p>
        </div>
      )}
    </div>
  )
}
