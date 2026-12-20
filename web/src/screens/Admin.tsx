import { useEffect, useState, type ReactNode } from 'react'
import { adminApi, api, type Slot, type Station, type Track, type ZoneNode } from '../api/railfix'
import type { ApiResult } from '../api/types'
import BarChart from '../components/BarChart'
import NetworkMap from '../components/NetworkMap'
import { useInspector } from '../inspector/InspectorContext'

function Card({ title, sub, children }: { title: string; sub: string; children: ReactNode }) {
  return (
    <section className="panel admin-card">
      <h2>{title} <span className="muted small">{sub}</span></h2>
      {children}
    </section>
  )
}

export default function Admin() {
  const { show } = useInspector()
  const [history, setHistory] = useState<string[]>([])
  const [error, setError] = useState('')
  const [net, setNet] = useState<{ stations: Station[]; tracks: Track[] } | null>(null)
  const [version, setVersion] = useState(0) // bump to reload sections after undo

  // run an API call, show its inspector, refresh the undo history
  const call = async <T,>(fn: () => Promise<ApiResult<T>>): Promise<T | null> => {
    setError('')
    try {
      const r = await fn()
      show(r.inspector)
      const h = await adminApi.history()
      setHistory(h.result)
      return r.result
    } catch (e) {
      setError((e as Error).message)
      return null
    }
  }

  useEffect(() => {
    api.network().then((r) => setNet(r.result))
    adminApi.history().then((r) => setHistory(r.result))
  }, [])

  const undo = async () => {
    const r = await call(adminApi.undo)
    if (r) setVersion((v) => v + 1)
  }

  return (
    <div className="screen">
      <div className="admin-head">
        <h1>Admin</h1>
        <div className="actions">
          <button onClick={undo} disabled={!history.length}>Undo{history.length ? `: ${history[history.length - 1]}` : ''}</button>
          <span className="muted small">{history.length} change{history.length === 1 ? '' : 's'} on the undo stack</span>
        </div>
      </div>
      {error && <p className="error" role="alert">{error}</p>}
      <div className="admin-grid">
        <Reports call={call} />
        <Platforms call={call} stations={net?.stations ?? []} version={version} />
        <BlockTrack call={call} tracks={net?.tracks ?? []} version={version} />
        <Trains call={call} />
        <Zones call={call} />
      </div>
    </div>
  )
}

type Call = <T>(fn: () => Promise<ApiResult<T>>) => Promise<T | null>

function Reports({ call }: { call: Call }) {
  const [from, setFrom] = useState('2027-01-08')
  const [to, setTo] = useState('2027-01-21')
  const [rev, setRev] = useState<Awaited<ReturnType<typeof adminApi.revenue>>['result'] | null>(null)
  const [rows, setRows] = useState<Awaited<ReturnType<typeof adminApi.bookings>>['result'] | null>(null)
  const run = async () => {
    setRev(await call(() => adminApi.revenue(from, to)))
    setRows(await call(() => adminApi.bookings(from, to)))
  }
  return (
    <Card title="Bookings and revenue" sub="Fenwick tree per day · B+ tree date range">
      <div className="search-form">
        <label className="field"><span>From</span><input type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></label>
        <label className="field"><span>To</span><input type="date" value={to} onChange={(e) => setTo(e.target.value)} /></label>
        <button className="primary" onClick={run}>Run</button>
      </div>
      {rev && (
        <>
          <p>
            <strong>{rev.total_bookings.toLocaleString()}</strong> bookings ·{' '}
            <strong>₹{rev.total_revenue.toLocaleString('en-IN')}</strong> revenue after refunds
          </p>
          <BarChart title="Revenue per journey day (₹ thousand)" labels={rev.days.map((d) => d.date.slice(8))}
            series={[{ name: 'Revenue', color: '#1f5fbf', values: rev.days.map((d) => Math.round(d.revenue / 1000)) }]} />
        </>
      )}
      {rows && (
        <details>
          <summary>{rows.count} bookings from the B+ tree leaf scan (first 50)</summary>
          <table className="pax-status">
            <thead><tr><th>PNR</th><th>Date</th><th>Train</th><th>Route</th><th>Class</th><th>Pax</th><th>Status</th></tr></thead>
            <tbody>
              {rows.bookings.slice(0, 50).map((b) => (
                <tr key={b.pnr}><td className="mono">{b.pnr}</td><td>{b.date}</td><td>{b.train}</td><td>{b.from}→{b.to}</td><td>{b.class}</td><td>{b.passengers}</td><td>{b.status}</td></tr>
              ))}
            </tbody>
          </table>
        </details>
      )}
    </Card>
  )
}

function Platforms({ call, stations, version }: { call: Call; stations: Station[]; version: number }) {
  const [code, setCode] = useState('NDLS')
  const [data, setData] = useState<{ name: string; platforms: { platform: number; slots: Slot[] }[] } | null>(null)
  const [form, setForm] = useState({ platform: 1, train: '12345', start: '10:00', end: '10:30' })
  const [msg, setMsg] = useState('')
  const load = async (c = code) => setData(await call(() => adminApi.platforms(c)))
  useEffect(() => { load() }, [version]) // eslint-disable-line react-hooks/exhaustive-deps
  const assign = async () => {
    const r = await call(() => adminApi.assign(code, form))
    if (r) {
      setMsg(r.ok ? `Assigned ${form.train} to platform ${form.platform}.` : r.message ?? 'Clash')
      if (r.ok) load()
    }
  }
  return (
    <Card title="Platform timeline" sub="interval tree per platform">
      <div className="search-form">
        <label className="field"><span>Station</span>
          <select value={code} onChange={(e) => { setCode(e.target.value); load(e.target.value) }}>
            {stations.map((s) => <option key={s.code} value={s.code}>{s.code} · {s.name}</option>)}
          </select>
        </label>
      </div>
      {data && (
        <svg viewBox={`0 0 480 ${data.platforms.length * 20 + 22}`} className="timeline" width="100%" role="img" aria-label={`Platform timeline for ${data.name}`}>
          {[0, 6, 12, 18, 24].map((h) => (
            <g key={h}><line x1={34 + h * 18} x2={34 + h * 18} y1={0} y2={data.platforms.length * 20} className="gridline" />
              <text x={34 + h * 18} y={data.platforms.length * 20 + 15} className="axis" textAnchor="middle">{String(h).padStart(2, '0')}:00</text></g>
          ))}
          {data.platforms.map((p, k) => (
            <g key={p.platform} transform={`translate(0, ${k * 20})`}>
              <text x={28} y={14} className="axis" textAnchor="end">P{p.platform}</text>
              {p.slots.map((s, n) => (
                <rect key={n} x={34 + (s.from / 60) * 18} y={3} width={Math.max(5, ((s.to - s.from) / 60) * 18)} height={14} rx={2}
                  className={s.name === 'manual slot' ? 'slot manual' : 'slot'}>
                  <title>{`${s.train} ${s.name}: ${s.from_hhmm}–${s.to_hhmm}`}</title>
                </rect>
              ))}
            </g>
          ))}
        </svg>
      )}
      <div className="search-form">
        <label className="field small-field"><span>Platform</span><input type="number" min={1} value={form.platform} onChange={(e) => setForm({ ...form, platform: Number(e.target.value) })} /></label>
        <label className="field small-field"><span>Train</span><input value={form.train} onChange={(e) => setForm({ ...form, train: e.target.value })} /></label>
        <label className="field small-field"><span>From</span><input type="time" value={form.start} onChange={(e) => setForm({ ...form, start: e.target.value })} /></label>
        <label className="field small-field"><span>To</span><input type="time" value={form.end} onChange={(e) => setForm({ ...form, end: e.target.value })} /></label>
        <button onClick={assign}>Assign</button>
      </div>
      {msg && <p className={msg.startsWith('Assigned') ? 'small' : 'error small'}>{msg}</p>}
    </Card>
  )
}

function BlockTrack({ call, tracks, version }: { call: Call; tracks: Track[]; version: number }) {
  const [pick, setPick] = useState('ASR-CDG')
  const [state, setState] = useState<{ blocked: string[][]; cut_off: string[]; affected_trains: string[] } | null>(null)
  useEffect(() => { adminApi.network().then((r) => setState(r.result)) }, [version])
  const block = async () => {
    const [a, b] = pick.split('-')
    const r = await call(() => adminApi.block(a, b))
    if (r) setState(r)
  }
  return (
    <Card title="Block a track" sub="recursive DFS finds cut-off stations">
      <div className="search-form">
        <label className="field"><span>Track</span>
          <select value={pick} onChange={(e) => setPick(e.target.value)}>
            {tracks.map((t) => <option key={`${t.a}-${t.b}`} value={`${t.a}-${t.b}`}>{t.a} – {t.b} ({t.km} km)</option>)}
          </select>
        </label>
        <button className="danger" onClick={block}>Block</button>
      </div>
      {state && (
        <>
          <p className="small">
            Blocked: {state.blocked.length ? state.blocked.map((p) => p.join('–')).join(', ') : 'none'} ·
            Cut off: <strong>{state.cut_off.length ? state.cut_off.join(', ') : 'none'}</strong> ·
            Trains affected: {state.affected_trains.length ? state.affected_trains.join(', ') : 'none'}
          </p>
          <NetworkMap endpoints={state.cut_off} visited={state.blocked.flat()} height={300} />
        </>
      )}
    </Card>
  )
}

function Trains({ call }: { call: Call }) {
  const [form, setForm] = useState({ number: '20699', name: 'Demo Link Express', type: 'Express', route: 'NDLS AGC VGLJ BPL', departs: '07:00' })
  const [res, setRes] = useState<Awaited<ReturnType<typeof adminApi.addTrain>>['result'] | null>(null)
  const [n, setN] = useState(1000)
  const [cmp, setCmp] = useState<Awaited<ReturnType<typeof adminApi.compare>>['result'] | null>(null)
  const add = async () =>
    setRes(await call(() => adminApi.addTrain({ ...form, route: form.route.split(/[\s,]+/).filter(Boolean) })))
  return (
    <Card title="Train index" sub="AVL tree vs a plain BST">
      <div className="search-form">
        <label className="field small-field"><span>Number</span><input value={form.number} onChange={(e) => setForm({ ...form, number: e.target.value })} /></label>
        <label className="field"><span>Name</span><input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
        <label className="field small-field"><span>Type</span>
          <select value={form.type} onChange={(e) => setForm({ ...form, type: e.target.value })}>
            {['Express', 'Superfast', 'Mail', 'Rajdhani', 'Shatabdi'].map((t) => <option key={t}>{t}</option>)}
          </select>
        </label>
        <label className="field"><span>Route (station codes)</span><input value={form.route} onChange={(e) => setForm({ ...form, route: e.target.value })} /></label>
        <label className="field small-field"><span>Departs</span><input type="time" value={form.departs} onChange={(e) => setForm({ ...form, departs: e.target.value })} /></label>
        <button className="primary" onClick={add}>Add train</button>
      </div>
      {res && (
        <p className="small">
          Added {res.train.number}. AVL height <strong>{res.avl.height}</strong> ({res.avl.comparisons} comparisons,{' '}
          {res.avl.rotations} rotations) vs BST height <strong>{res.bst.height}</strong> ({res.bst.comparisons} comparisons):
          train numbers arrive in sorted order, so the plain BST is a chain.
        </p>
      )}
      <div className="search-form">
        <label className="field small-field"><span>Sorted inserts</span><input type="number" min={1} max={2000} value={n} onChange={(e) => setN(Number(e.target.value))} /></label>
        <button onClick={async () => setCmp(await call(() => adminApi.compare(n)))}>Compare</button>
      </div>
      {cmp && (
        <BarChart title={`Inserting 1..${cmp.n} in order`} labels={['Height', 'Compares ÷100']}
          series={[
            { name: 'BST', color: '#c0564b', values: [cmp.bst.height, Math.round(cmp.bst.comparisons / 100)] },
            { name: 'AVL', color: '#1f5fbf', values: [cmp.avl.height, Math.round(cmp.avl.comparisons / 100)] },
          ]} />
      )}
    </Card>
  )
}

function Zones({ call }: { call: Call }) {
  const [tree, setTree] = useState<ZoneNode | null>(null)
  const [path, setPath] = useState<string[]>([])
  useEffect(() => { call(() => adminApi.zones()).then((r) => r && setTree(r.tree)) }, []) // eslint-disable-line react-hooks/exhaustive-deps
  const focus = async (id: string) => {
    const r = await call(() => adminApi.zones(id))
    if (r?.path) setPath(r.path)
  }
  const render = (n: ZoneNode, depth: number): ReactNode => (
    <li key={n.id}>
      <button className={`link ${path.includes(n.id) ? 'on-path' : ''}`} onClick={() => focus(n.id)}>
        {n.label}
      </button>{' '}
      {n.children.length > 0 && <span className="muted small">({n.count - 1})</span>}
      {n.children.length > 0 && (depth < 1 || path.includes(n.id)) && <ul>{n.children.map((c) => render(c, depth + 1))}</ul>}
    </li>
  )
  return (
    <Card title="Zones" sub="n-ary tree: zone → division → station">
      {tree && <ul className="zone-tree">{render(tree, 0)}</ul>}
      {path.length > 0 && <p className="small">Path: {path.join(' → ')}</p>}
    </Card>
  )
}
