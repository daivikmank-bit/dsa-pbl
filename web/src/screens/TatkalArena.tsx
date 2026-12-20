import { useEffect, useRef, useState } from 'react'
import { tatkalApi, type TatkalFrame, type TatkalParams, type TatkalResult } from '../api/railfix'
import BarChart from '../components/BarChart'
import { useInspector } from '../inspector/InspectorContext'
import type { InspectorPayload } from '../api/types'

const DEFAULTS: TatkalParams = { users: 10000, bots: 200, seats: 400, seed: 42, server_rps: 50 }
const MODES = [
  { mode: 'race' as const, title: 'Random race (today)', note: 'Every request competes; random winners each 100 ms.' },
  { mode: 'fair' as const, title: 'RailFix fair queue', note: 'Rate limiter blocks floods; one token per person; first come, first served.' },
]
const RACE = '#c0564b'
const FAIR = '#1f5fbf'

interface Run {
  result: TatkalResult
  frames: TatkalFrame[]
  inspector: InspectorPayload[]
}

function clock(ms: number) {
  const s = Math.floor(ms / 1000)
  return `10:00:${String(s % 60).padStart(2, '0')}.${Math.floor((ms % 1000) / 100)}${s >= 60 ? ` (+${Math.floor(s / 60)}m)` : ''}`
}

export default function TatkalArena() {
  const [p, setP] = useState<TatkalParams>(DEFAULTS)
  const [runs, setRuns] = useState<Record<string, Run>>({})
  const [frame, setFrame] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const { show } = useInspector()
  const timer = useRef<number | undefined>(undefined)

  const total = Math.max(0, ...Object.values(runs).map((r) => r.frames.length))
  const done = total > 0 && frame >= total - 1

  useEffect(() => {
    if (!playing) return
    timer.current = window.setInterval(() => {
      setFrame((f) => {
        if (f + 1 >= total) {
          setPlaying(false)
          return total - 1
        }
        return f + 1
      })
    }, 180)
    return () => window.clearInterval(timer.current)
  }, [playing, total])

  const start = async () => {
    setBusy(true)
    setError('')
    setPlaying(false)
    try {
      const out: Record<string, Run> = {}
      for (const { mode } of MODES) {
        const r = await tatkalApi.simulate(p, mode)
        const f = await tatkalApi.frames(r.result.run_id)
        out[mode] = { result: r.result, frames: f.result.frames, inspector: (r.inspector ?? []) as InspectorPayload[] }
      }
      setRuns(out)
      setFrame(0)
      setPlaying(true)
      show([...out.fair.inspector, ...out.race.inspector])
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const field = (k: keyof TatkalParams, label: string, min: number, max: number) => (
    <label className="field small-field">
      <span>{label}</span>
      <input type="number" min={min} max={max} value={p[k]} onChange={(e) => setP({ ...p, [k]: Number(e.target.value) })} />
    </label>
  )

  return (
    <div className="screen">
      <h1>Tatkal Rush Arena</h1>
      <div className="search-form">
        {field('users', 'Users', 1, 50000)}
        {field('bots', 'Bots', 0, 2000)}
        {field('seats', 'Seats', 1, 5000)}
        {field('server_rps', 'Server requests/s', 10, 10000)}
        {field('seed', 'Seed', 0, 999999)}
        <button className="primary" onClick={start} disabled={busy}>
          {busy ? 'Simulating…' : 'Start 10:00:00'}
        </button>
        {total > 0 && (
          <>
            <button onClick={() => { if (done) setFrame(0); setPlaying(!playing) }}>{playing ? 'Pause' : done ? 'Replay' : 'Play'}</button>
            <button onClick={() => { setPlaying(false); setFrame(total - 1) }}>Skip to end</button>
          </>
        )}
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      {total === 0 && !busy && (
        <p className="muted">Same users, same bots, same seed in both panels. Only the booking rules differ.</p>
      )}

      {total > 0 && (
        <div className="arena">
          {MODES.map(({ mode, title, note }) => {
            const run = runs[mode]
            if (!run) return null
            const f = run.frames[Math.min(frame, run.frames.length - 1)]
            const r = run.result
            const soldPct = ((r.seats - f.seats_left) / r.seats) * 100
            return (
              <section key={mode} className={`arena-panel ${mode}`}>
                <h2>{title}</h2>
                <p className="muted small">{note}</p>
                <div className="arena-clock">{clock(f.t)}</div>
                <div className="meter" aria-label={`${f.seats_left} seats left`}>
                  <div style={{ width: `${soldPct}%` }} />
                </div>
                <p className="small">{f.seats_left} of {r.seats} seats left</p>
                <dl className="stats">
                  <dt>Real users booked</dt><dd>{f.booked_users}</dd>
                  <dt>Bots booked</dt><dd className={f.booked_bots ? 'bad' : ''}>{f.booked_bots}</dd>
                  <dt>Requests</dt><dd>{f.requests.toLocaleString()}</dd>
                  <dt>Rejected</dt><dd>{f.rejected.toLocaleString()}</dd>
                  {mode === 'fair' && <><dt>Flagged as bots</dt><dd>{f.flagged}</dd></>}
                  <dt>{mode === 'fair' ? 'In waiting room' : 'Requests this tick'}</dt><dd>{f.queue.toLocaleString()}</dd>
                  <dt>Sample user (clicked at {clock(r.sample_user.arrived_ms)})</dt>
                  <dd>
                    {f.sample_booked ? 'booked ✓' : mode === 'fair'
                      ? f.sample_position ? `#${f.sample_position} in line` : 'waiting'
                      : `${f.sample_tries} failed tries`}
                  </dd>
                </dl>
                {frame >= run.frames.length - 1 && (
                  <p className="summary">
                    Sold out at {r.sold_out_at_ms != null ? clock(r.sold_out_at_ms) : '—'}. Bots took{' '}
                    <strong>{Math.round(r.bot_share * 100)}%</strong> of seats. Median wait for users who got a seat:{' '}
                    {r.wait_ms.median != null ? `${(r.wait_ms.median / 1000).toFixed(1)} s` : '—'}.
                  </p>
                )}
              </section>
            )
          })}
        </div>
      )}

      {done && runs.race && runs.fair && (
        <div className="charts">
          <BarChart
            title="Who got the seats"
            labels={['Real users', 'Bots']}
            series={[
              { name: 'Random race', color: RACE, values: [runs.race.result.booked_users, runs.race.result.booked_bots] },
              { name: 'Fair queue', color: FAIR, values: [runs.fair.result.booked_users, runs.fair.result.booked_bots] },
            ]}
          />
          <BarChart
            title="How long users who got a seat waited"
            labels={runs.race.result.wait_histogram.map((h) => h.bin)}
            series={[
              { name: 'Random race', color: RACE, values: runs.race.result.wait_histogram.map((h) => h.users) },
              { name: 'Fair queue', color: FAIR, values: runs.fair.result.wait_histogram.map((h) => h.users) },
            ]}
          />
          <p className="muted small">
            Fair mode: {runs.fair.result.flagged} flooding clients blocked by the rate limiter; {runs.fair.result.smart_bots}{' '}
            bots throttled themselves to look human and could hold one token each, like a person.
          </p>
        </div>
      )}
    </div>
  )
}
