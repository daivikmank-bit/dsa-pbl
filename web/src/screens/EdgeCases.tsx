import { useEffect, useState } from 'react'
import { Link } from 'react-router-dom'
import { edgeApi, type EdgeCase, type EdgeSide } from '../api/railfix'
import { useInspector } from '../inspector/InspectorContext'

function Side({ kind, side }: { kind: 'simple' | 'railfix'; side: EdgeSide }) {
  return (
    <div className={`edge-side ${kind}`}>
      <h3>{kind === 'simple' ? 'Simple system' : 'RailFix'}</h3>
      <p>{side.outcome}</p>
      <table>
        <tbody>
          {side.metrics.map(([k, v]) => (
            <tr key={k}><td>{k}</td><td><b>{typeof v === 'number' ? v.toLocaleString('en-IN') : v}</b></td></tr>
          ))}
        </tbody>
      </table>
      {side.timeline && (
        <ol className="small timeline-list">{side.timeline.map((t) => <li key={t}>{t}</li>)}</ol>
      )}
      {side.legs && (
        <ul className="small">
          {side.legs.map((l) => <li key={l.pnr}>{l.from}→{l.to} on {l.berth}: {l.status} ({l.pnr})</li>)}
        </ul>
      )}
    </div>
  )
}

function CaseCard({ c, n, active, onRun }: { c: EdgeCase; n: number; active: boolean; onRun: (id: string) => Promise<void> }) {
  const [busy, setBusy] = useState(false)
  const run = async () => { setBusy(true); try { await onRun(c.id) } finally { setBusy(false) } }
  return (
    <section className={`panel edge-card ${active ? 'active' : ''}`} id={c.id}>
      <div className="edge-head">
        <span className="edge-num">{n}</span>
        <div>
          <h2>{c.title}</h2>
          <div className="edge-tags">{c.structures.map((s) => <span key={s} className="edge-tag">{s}</span>)}</div>
        </div>
        <button className="btn-primary" onClick={run} disabled={busy}>{busy ? 'Running…' : c.simple ? 'Run again' : 'Run it'}</button>
      </div>
      <div className="edge-why">
        <p><span className="label bad">What goes wrong</span>{c.problem}</p>
        <p><span className="label good">RailFix fix</span>{c.fix}</p>
      </div>
      {c.simple && c.railfix && (
        <>
          {c.setup && <ul className="edge-setup small">{c.setup.map((s) => <li key={s}>{s}</li>)}</ul>}
          <div className="edge-compare">
            <Side kind="simple" side={c.simple} />
            <Side kind="railfix" side={c.railfix} />
          </div>
          {c.links && c.links.length > 0 && (
            <p className="edge-links small">
              See it in the app: {c.links.map((l) => <Link key={l.to} to={l.to}>{l.label}</Link>)}
            </p>
          )}
        </>
      )}
    </section>
  )
}

export default function EdgeCases() {
  const [cases, setCases] = useState<EdgeCase[]>([])
  const [active, setActive] = useState<string | null>(null)
  const [err, setErr] = useState('')
  const { show } = useInspector()
  useEffect(() => {
    edgeApi.list().then((r) => {
      setCases(r.result)
      // arriving from a link such as /edge-cases#family-split: scroll to that scenario once it exists
      const id = window.location.hash.slice(1)
      if (id) window.setTimeout(() => document.getElementById(id)?.scrollIntoView({ block: 'start' }), 50)
    }).catch((e) => setErr(String(e.message ?? e)))
  }, [])
  const onRun = async (id: string) => {
    setErr('')
    try {
      const r = await edgeApi.run(id)
      setCases((cs) => cs.map((c) => (c.id === id ? r.result : c)))
      setActive(id)
      show(r.inspector)
    } catch (e) {
      setErr(String((e as Error).message ?? e))
    }
  }
  return (
    <div className="screen edge-screen">
      <header className="screen-head">
        <div>
          <span className="sign">Edge cases <span className="mono">{cases.length} scenarios</span></span>
          <h1>Where booking breaks</h1>
        </div>
      </header>
      <p className="muted lede">
        Nine situations where a simple reservation system lets passengers down. Each <b>Run it</b> sets the
        situation up on the live app (its own run of train 20601, so the Coach and PNR screens show it) and
        compares a simple model of the failure with what RailFix does, on the same data.
      </p>
      {err && <p className="error">{err}</p>}
      <nav className="edge-index small">
        {cases.map((c, k) => <a key={c.id} href={`#${c.id}`}>{k + 1}. {c.title}</a>)}
      </nav>
      {cases.map((c, k) => <CaseCard key={c.id} c={c} n={k + 1} active={active === c.id} onRun={onRun} />)}
      <p className="muted small">
        "Simple system" is a deliberately naive model (seat counters, first free berth, strict first-in-line
        waitlist, no hold before payment, exact-prefix search, direct trains only) run by RailFix on the same
        data. It shows the failure passengers report; it is not anyone's actual code.
      </p>
    </div>
  )
}
