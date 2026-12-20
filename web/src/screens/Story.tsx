import { useCallback, useEffect, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { storyApi, type Booking, type StoryChapter, type StoryStep } from '../api/railfix'
import { useSettings } from '../app/Settings'
import { useInspector } from '../inspector/InspectorContext'

/** An e-ticket, as the passenger would see it once it is issued. */
function ETicket({ b, compact = false }: { b: Booking; compact?: boolean }) {
  const pill = (s: string) => (s.startsWith('CNF') ? 'pill-cnf' : s.startsWith('CAN') ? 'pill-can' : 'pill-rac')
  return (
    <article className={`eticket ${compact ? 'compact' : ''}`} aria-label={`E-ticket PNR ${b.pnr}`}>
      <header>
        <div>
          <span className="tiny upper">Electronic reservation slip</span>
          <h3>{b.train} {b.train_name}</h3>
        </div>
        <div className="eticket-pnr">
          <span className="tiny upper">PNR</span>
          <b className="mono">{b.pnr}</b>
        </div>
      </header>
      <div className="eticket-route">
        <div><b>{b.from}</b><span className="mono">{b.dep}</span></div>
        <div className="eticket-line" aria-hidden><i /></div>
        <div><b>{b.to}</b><span className="mono">{b.arr}</span></div>
      </div>
      <div className="eticket-meta small">
        <span>Journey <b>{b.date}</b></span>
        <span>Class <b>{b.class}</b></span>
        <span>Quota <b>{b.quota}</b></span>
        <span>Status <b className={b.status === 'CONFIRMED' ? 'ok' : ''}>{b.status}</b></span>
      </div>
      <table className="data">
        <thead><tr><th>#</th><th>Passenger</th><th>Age</th><th>Booked as</th><th>Now</th></tr></thead>
        <tbody>
          {b.passengers.map((p, k) => (
            <tr key={p.id}>
              <td>{k + 1}</td><td>{p.name}</td><td>{p.age}</td>
              <td className="mono small">{p.booked_as}</td>
              <td><span className={`pill ${pill(p.current)}`}>{p.current}</span></td>
            </tr>
          ))}
        </tbody>
      </table>
      <footer>
        <span>Total fare <b>₹{b.total_fare.toLocaleString('en-IN')}</b></span>
        <span className="barcode" aria-hidden />
      </footer>
    </article>
  )
}

type Visual = NonNullable<StoryStep['visual']>

const BERTH_STATE: Record<string, string> = { sold: 'Sold', held: "Rohan's hold (unpaid)", family: 'The Sharmas', free: 'Free' }

function Coaches({ v }: { v: Visual }) {
  return (
    <div className="viz-coaches">
      {v.coaches?.map((c) => (
        <div key={c.coach} className="viz-coach">
          <span className="viz-coach-name mono">{c.coach}</span>
          <div className="viz-bays">
            {c.bays.map((bay, k) => (
              <div key={k} className="viz-bay" title={`Bay ${k + 1}`}>
                {bay.map((b) => (
                  <span key={b.berth} className={`berth st-${b.state} ${v.expired?.some((e) => e.startsWith(`${c.coach}-${b.berth} `)) && b.state !== 'family' ? 'was-held' : ''}`}
                    title={`${c.coach}-${b.berth} ${b.type}: ${BERTH_STATE[b.state]}`}>
                    {b.type}
                  </span>
                ))}
                <span className="tiny muted">bay {k + 1}</span>
              </div>
            ))}
          </div>
        </div>
      ))}
      <div className="viz-legend small">
        {Object.entries(BERTH_STATE).filter(([k]) => k !== 'held' || !v.expired).map(([k, l]) => <span key={k}><i className={`berth st-${k}`} />{l}</span>)}
        {v.expired && <span><i className="berth was-held" />Rohan's hold, expired</span>}
      </div>
    </div>
  )
}

function Segments({ v }: { v: Visual }) {
  const stops = v.stops ?? []
  return (
    <div className="viz-seg">
      <div className="viz-seg-head" style={{ gridTemplateColumns: `64px repeat(${stops.length - 1}, 1fr)` }}>
        <span />
        {stops.slice(0, -1).map((s, k) => <span key={s} className="tiny mono">{s}→{stops[k + 1]}</span>)}
      </div>
      {v.berths?.map((b) => (
        <div key={b.label} className="viz-seg-row" style={{ gridTemplateColumns: `64px repeat(${b.bits.length}, 1fr)` }}>
          <span className="mono tiny">{b.label}</span>
          {[...b.bits].map((bit, k) => <i key={k} className={bit === '1' ? 'on' : ''} />)}
        </div>
      ))}
      <p className="small muted viz-caption">
        <i className="sw on" /> sold <i className="sw" /> free. Every stretch has free berths, but no row is free from start to end.
      </p>
    </div>
  )
}

function BerthLine({ v }: { v: Visual }) {
  const stops = v.stops ?? []
  const n = stops.length - 1
  const pct = (k: number) => `${(100 * k) / n}%`
  const lanes = [v.pieces?.filter((p) => p.state === 'cancelled') ?? [], v.pieces?.filter((p) => p.state !== 'cancelled') ?? []]
  return (
    <div className="viz-line">
      <div className="viz-line-track">
        <span className="mono small viz-line-label">{v.berth}</span>
        <div className="viz-line-body">
          {lanes.map((lane, li) => (
            <div key={li} className="viz-lane">
              {lane.map((p) => (
                <span key={p.name} className={`piece ps-${p.state}`} style={{ left: pct(p.a), width: pct(p.b - p.a) }}>{p.name}</span>
              ))}
            </div>
          ))}
          <div className="viz-stops">
            {stops.map((s, k) => <span key={s} className="tiny mono" style={{ left: pct(k) }}>{s}</span>)}
          </div>
        </div>
      </div>
      <div className="viz-queue">
        <span className="tiny upper muted">Waiting, in order</span>
        {v.queue?.map((q) => (
          <div key={q.name} className={`qcard ${q.ok ? 'ok' : 'qskip'}`}>
            <b>{q.name}</b><span className="small">{q.journey}</span>
            <span className="mono small">{q.was} → {q.now}</span>
            <span className="tiny">{q.ok ? 'fits the freed stretch: seated' : "doesn't fit: skipped, keeps place"}</span>
          </div>
        ))}
      </div>
    </div>
  )
}

function VisualView({ v }: { v: Visual }) {
  switch (v.kind) {
    case 'classes':
      return (
        <div className="viz-classes">
          {v.rows?.map((r) => (
            <div key={r.cls} className="viz-class">
              <b>{r.cls}</b>
              <div className="bar"><i style={{ width: `${100 - (100 * r.free) / r.capacity}%` }} /></div>
              <span className="mono small">{r.free}/{r.capacity} free end to end</span>
              <span className={`pill ${r.status.startsWith('AVAILABLE') ? 'pill-cnf' : 'pill-rac'}`}>{r.status}</span>
            </div>
          ))}
        </div>
      )
    case 'typo':
      return (
        <div className="viz-typo">
          <div className="typed"><span className="tiny upper muted">Typed</span><span className="mono">{v.typed}</span><span className="pill pill-rac">no prefix match</span></div>
          <span className="arrow">→</span>
          <div className="typed"><span className="tiny upper muted">Trie, 1 edit</span>
            <span className="mono">{[...(v.matched ?? '')].map((ch, k) => <span key={k} className={(v.typed ?? '').toLowerCase()[k] !== ch && k === [...(v.matched ?? '')].findIndex((c, j) => (v.typed ?? '').toLowerCase()[j] !== c) ? 'ins' : ''}>{ch}</span>)}</span>
            <span className="pill pill-cnf">{v.result}</span></div>
        </div>
      )
    case 'segments':
      return <Segments v={v} />
    case 'stack':
      return (
        <div className="viz-stacks">
          {v.frames?.map((f, k) => (
            <div key={k} className="viz-stack">
              <span className="tiny upper muted">{f.label}</span>
              <div className="frames">
                {f.popped && <span className="frame popped">{f.popped}</span>}
                {[...f.items].reverse().map((it) => <span key={it} className="frame">{it}</span>)}
              </div>
            </div>
          ))}
        </div>
      )
    case 'coaches':
      return <Coaches v={v} />
    case 'clicks':
      return (
        <div className="viz-clicks">
          {v.clicks?.map((c) => (
            <div key={c.label} className="click"><span className="btn-primary fake">{c.label}: Pay</span><span className="arrow">→</span><b className="mono">{c.result}</b><span className="small muted">{c.note}</span></div>
          ))}
        </div>
      )
    case 'berthline':
      return <BerthLine v={v} />
    default:
      return null
  }
}

function Notes({ s }: { s: StoryStep }) {
  const sc = s.screen
  return (
    <details className="story-notes">
      <summary>Presenter notes</summary>
      <p>{sc.lede}</p>
      {sc.compare && <p><b>Simple system:</b> {sc.compare.simple}<br /><b>RailFix:</b> {sc.compare.railfix}</p>}
      {sc.timeline && <ol>{sc.timeline.map((t) => <li key={t}>{t}</li>)}</ol>}
      {sc.facts && <p className="small">{sc.facts.map(([k, v]) => `${k}: ${v}`).join(' · ')}</p>}
      {sc.table && (
        <table className="data small">
          <thead><tr>{sc.table.columns.map((c) => <th key={c}>{c}</th>)}</tr></thead>
          <tbody>{sc.table.rows.map((r, k) => <tr key={k}>{r.map((v, j) => <td key={j}>{v}</td>)}</tr>)}</tbody>
        </table>
      )}
      {sc.fare_lines && <p className="small">Fare: {sc.fare_lines.filter((l) => l.amount).map((l) => `${l.name} ₹${l.amount}`).join(' + ')}</p>}
      <p className="small"><b>Problem:</b> {s.explain.problem}</p>
      <p className="small"><b>Fix:</b> {s.explain.fix}</p>
    </details>
  )
}

function Stage({ s }: { s: StoryStep }) {
  const sc = s.screen
  return (
    <div className="story-stage">
      {s.big && (
        <div className="story-big">
          <div className="big simple"><span className="tiny upper">Simple system</span><b>{s.big.simple[0]}</b><span>{s.big.simple[1]}</span></div>
          <div className="big railfix"><span className="tiny upper">RailFix</span><b>{s.big.railfix[0]}</b><span>{s.big.railfix[1]}</span></div>
        </div>
      )}

      {s.visual && <div className="story-visual"><VisualView v={s.visual} /></div>}

      {sc.ticket && (
        <div className="story-tickets">
          <ETicket b={sc.ticket} />
          {sc.tickets?.map((t) => <ETicket key={t.pnr} b={t} compact />)}
        </div>
      )}

      {sc.summary && (
        <div className="story-summary">
          {sc.summary.map(([a, b]) => <div key={a}><span>{a}</span><b>{b}</b></div>)}
        </div>
      )}
      {sc.summary && (
        <p className="small muted">
          Open it in the app: <Link to={`/pnr?pnr=${sc.ticket?.pnr ?? ''}`}>PNR {sc.ticket?.pnr}</Link>
          {' · '}<Link to={`/coach?train=${s.train}&coach=B3&date=${s.date}&from=NDLS&to=SBC`}>Coach B3</Link>
          {' · '}<Link to={`/coach?train=${s.train}&coach=A1&date=${s.date}&from=NDLS&to=SBC`}>Coach A1 (2A)</Link>
        </p>
      )}

      <Notes s={s} />
    </div>
  )
}

/**
 * Story mode: the Sharma family's journey, Delhi to Bengaluru, from the first keystroke to the
 * issued ticket. Each chapter runs on the live backend; the DS Inspector on the right explains
 * how that step is solved and shows the real structures behind it.
 */
export default function Story() {
  const [params, setParams] = useSearchParams()
  const [chapters, setChapters] = useState<StoryChapter[]>([])
  const [step, setStep] = useState<StoryStep | null>(null)
  // A request is identified by chapter + run count (Restart on chapter 0 runs it again). busy and the
  // error are derived from which request has finished, so the effect below never sets state up front.
  const [runs, setRuns] = useState(0)
  const [finished, setFinished] = useState('')
  const [err, setErr] = useState<{ key: string; msg: string } | null>(null)
  const { dev, set } = useSettings()
  const { show, setOpen } = useInspector()
  const raw = Math.max(0, Number(params.get('ch') ?? 0) || 0)
  const n = chapters.length ? Math.min(raw, chapters.length - 1) : raw   // ?ch=99 shows the last chapter
  const key = `${n}:${runs}`
  const busy = chapters.length > 0 && finished !== key

  // The story is told through the inspector, so Developer Mode is switched on while it is open,
  // and back off on leaving if it was off before.
  useEffect(() => {
    const turnedOn = !dev
    if (turnedOn) set({ dev: true })
    setOpen(true)
    return () => { if (turnedOn) set({ dev: false }) }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    storyApi.chapters().then((r) => setChapters(r.result))
      .catch((e) => setErr({ key: 'chapters', msg: String(e.message ?? e) }))
  }, [])

  useEffect(() => {
    if (!chapters.length) return            // wait for the chapter list, so n is clamped first
    let live = true                         // only the newest request may update the screen
    storyApi.run(n)
      .then((r) => {
        if (!live) return
        setStep(r.result)
        show(r.inspector, { ...r.result.explain, chapter: `${n + 1} · ${r.result.title}` })
      })
      .catch((e) => { if (live) setErr({ key, msg: String((e as Error).message ?? e) }) })
      .finally(() => { if (live) setFinished(key) })
    return () => { live = false }
  }, [key, chapters.length]) // eslint-disable-line react-hooks/exhaustive-deps

  const message = err && (err.key === key || err.key === 'chapters') ? err.msg : ''

  const go = useCallback((k: number) => {
    if (k < 0 || (chapters.length && k >= chapters.length)) return
    setParams({ ch: String(k) })
  }, [chapters.length, setParams])

  useEffect(() => {
    const key = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName
      if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA') return
      if (e.key === 'ArrowRight') go(n + 1)
      if (e.key === 'ArrowLeft') go(n - 1)
    }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [n, go])

  const last = chapters.length > 0 && n >= chapters.length - 1
  return (
    <div className="screen story-screen">
      <header className="screen-head">
        <div>
          <span className="sign">Story demo <span className="mono">20601 · NDLS → SBC · 5 Mar 2027</span></span>
          <h1>The Sharmas go to Bengaluru</h1>
        </div>
        <button className="btn-sm btn-ghost" onClick={() => (n === 0 ? setRuns((r) => r + 1) : go(0))} disabled={busy}>↺ Restart</button>
      </header>
      <p className="muted small">Delhi → Bengaluru, from the first keystroke to the ticket. The DS Inspector on the right shows how each step is solved. Use <kbd>←</kbd> <kbd>→</kbd>.</p>

      <ol className="story-rail" aria-label="Chapters">
        {chapters.map((c) => (
          <li key={c.id} className={c.n === n ? 'on' : c.n < n ? 'done' : ''}>
            <button onClick={() => go(c.n)} aria-current={c.n === n ? 'step' : undefined}>
              <span className="num">{c.n + 1}</span>
              <span>{c.title}</span>
            </button>
          </li>
        ))}
      </ol>

      {message && <p className="error">{message}</p>}

      <section className={`panel story-panel ${busy ? 'busy' : ''}`} aria-live="polite">
        {step && (
          <>
            <div className="story-head">
              <span className="edge-num">{step.n + 1}/{step.total}</span>
              <div>
                <span className="tiny upper muted">{step.n === 0 ? 'Setup' : 'Edge case'} · {step.title}</span>
                <h2>{step.headline}</h2>
              </div>
            </div>
            <Stage s={step} />
          </>
        )}
        {!step && !message && <p className="muted">Setting up the train…</p>}
      </section>

      <nav className="story-nav">
        <button onClick={() => go(n - 1)} disabled={n === 0 || busy}>← Back</button>
        <span className="muted small">{chapters[n]?.edge}</span>
        {last
          ? <button className="btn-saffron" onClick={() => go(0)} disabled={busy}>↺ Play again</button>
          : <button className="btn-primary" onClick={() => go(n + 1)} disabled={busy}>Next: {chapters[n + 1]?.title ?? ''} →</button>}
      </nav>
    </div>
  )
}
