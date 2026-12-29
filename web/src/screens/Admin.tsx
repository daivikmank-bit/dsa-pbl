import { AnimatePresence, motion } from 'framer-motion'
import { useEffect, useState, type ReactNode } from 'react'
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { adminApi, type Slot, type Station, type Track, type ZoneNode } from '../api/railfix'
import type { ApiResult, InspectorPayload } from '../api/types'
import { useSettings } from '../app/Settings'
import RailMap, { loadNetwork } from '../components/RailMap'
import StructureCard from '../inspector/StructureCard'

type Call = <T>(fn: () => Promise<ApiResult<T>>, keep?: (p: InspectorPayload[]) => void) => Promise<T | null>
const asList = (p: ApiResult<unknown>['inspector']) => (Array.isArray(p) ? p : p ? [p] : [])
const AXIS = '#8aa0bf'
const GRID = '#1d3a63'

function Card({ title, sub, code, children, structs, wide }: {
  title: string; sub: string; code: string; children: ReactNode; structs?: InspectorPayload[]; wide?: boolean
}) {
  const { dev } = useSettings()
  const [open, setOpen] = useState(true)
  return (
    <section className={`ops-card ${wide ? 'wide' : ''}`}>
      <header className="ops-card-head">
        <span className="ops-code mono">{code}</span>
        <div>
          <h2>{title}</h2>
          <span className="tiny muted">{sub}</span>
        </div>
        {dev && structs && structs.length > 0 && (
          <button className="btn-sm btn-ghost" aria-pressed={open} onClick={() => setOpen(!open)}>{open ? 'Hide' : 'Show'} structure</button>
        )}
      </header>
      {children}
      {dev && open && structs && structs.length > 0 && (
        <div className="ops-structs">{structs.map((p, k) => <StructureCard key={`${p.structure}-${k}-${p.operation}`} p={p} />)}</div>
      )}
    </section>
  )
}

function Kpi({ label, value, tone }: { label: string; value: ReactNode; tone?: 'bad' | 'ok' }) {
  return <div className={`kpi ${tone ?? ''}`}><span className="upper">{label}</span><span className="kpi-v num">{value}</span></div>
}

export default function Admin() {
  const [history, setHistory] = useState<string[]>([])
  const [error, setError] = useState('')
  const [net, setNet] = useState<{ stations: Station[]; tracks: Track[] } | null>(null)
  const [health, setHealth] = useState<{ blocked: string[][]; cut_off: string[]; affected_trains: string[]; components: number } | null>(null)
  const [kpi, setKpi] = useState<{ bookings: number; revenue: number } | null>(null)
  const [version, setVersion] = useState(0)
  const [undone, setUndone] = useState<string | null>(null)

  const call: Call = async (fn, keep) => {
    setError('')
    try {
      const r = await fn()
      keep?.(asList(r.inspector))
      const h = await adminApi.history()
      setHistory(h.result)
      return r.result
    } catch (e) {
      setError((e as Error).message)
      return null
    }
  }

  useEffect(() => {
    loadNetwork().then(setNet).catch(() => {})
    adminApi.history().then((r) => setHistory(r.result))
  }, [])
  useEffect(() => { adminApi.network().then((r) => setHealth(r.result)) }, [version])

  const undo = async () => {
    const r = await call(adminApi.undo)
    if (r) { setUndone(r.undone); setVersion((v) => v + 1) }
  }

  return (
    <div className="screen admin-screen">
      <header className="screen-head">
        <div>
          <span className="sign">Control room <span className="mono">divisional ops</span></span>
          <h1>Network control</h1>
        </div>
        <div className="undo-box">
          <button className="btn-saffron" onClick={undo} disabled={!history.length}>Undo</button>
          <div>
            <div className="tiny muted">Undo stack · {history.length} change{history.length === 1 ? '' : 's'}</div>
            <ol className="undo-stack">
              <AnimatePresence initial={false}>
                {[...history].reverse().slice(0, 3).map((h, k) => (
                  <motion.li key={`${h}-${history.length - k}`} layout initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, x: 30 }} className={k === 0 ? 'top' : ''}>{h}</motion.li>
                ))}
              </AnimatePresence>
            </ol>
          </div>
        </div>
      </header>
      {undone && <p className="note info small">Undid: {undone}</p>}
      {error && <p className="note bad" role="alert">{error}</p>}

      <div className="kpis">
        <Kpi label="Bookings · range" value={kpi ? kpi.bookings.toLocaleString('en-IN') : '…'} />
        <Kpi label="Revenue · range" value={kpi ? `₹${(kpi.revenue / 100000).toFixed(2)} L` : '…'} />
        <Kpi label="Stations · tracks" value={net ? `${net.stations.length} · ${net.tracks.length}` : '…'} />
        <Kpi label="Network components" value={health?.components ?? '…'} tone={health && health.components > 1 ? 'bad' : 'ok'} />
        <Kpi label="Blocked tracks" value={health?.blocked.length ?? '…'} tone={health && health.blocked.length ? 'bad' : undefined} />
        <Kpi label="Stations cut off" value={health?.cut_off.length ?? '…'} tone={health && health.cut_off.length ? 'bad' : 'ok'} />
      </div>

      <div className="ops-grid">
        <Reports call={call} onTotals={setKpi} />
        <Network call={call} net={net} health={health} setHealth={setHealth} />
        <Platforms call={call} stations={net?.stations ?? []} version={version} />
        <Trains call={call} />
        <Zones call={call} />
      </div>
    </div>
  )
}

function Reports({ call, onTotals }: { call: Call; onTotals: (k: { bookings: number; revenue: number }) => void }) {
  const [from, setFrom] = useState('2027-01-08')
  const [to, setTo] = useState('2027-01-21')
  const [rev, setRev] = useState<Awaited<ReturnType<typeof adminApi.revenue>>['result'] | null>(null)
  const [rows, setRows] = useState<Awaited<ReturnType<typeof adminApi.bookings>>['result'] | null>(null)
  const [structs, setStructs] = useState<InspectorPayload[]>([])
  const run = async () => {
    let got: InspectorPayload[] = []
    const r = await call(() => adminApi.revenue(from, to), (p) => { got = p })
    const b = await call(() => adminApi.bookings(from, to), (p) => { got = [...got, ...p] })
    setStructs(got)
    setRev(r)
    setRows(b)
    if (r) onTotals({ bookings: r.total_bookings, revenue: r.total_revenue })
  }
  useEffect(() => { run() }, []) // eslint-disable-line react-hooks/exhaustive-deps
  return (
    <Card code="R1" title="Revenue and bookings" sub="array of daily totals · BST range query (in-order) for the date range" structs={structs} wide>
      <form className="row" onSubmit={(e) => { e.preventDefault(); run() }}>
        <label className="field"><span>From</span><input type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></label>
        <label className="field"><span>To</span><input type="date" value={to} onChange={(e) => setTo(e.target.value)} /></label>
        <button className="btn-primary">Query range</button>
        {rev && <span className="small muted"><b className="num">{rev.total_bookings.toLocaleString('en-IN')}</b> bookings · <b className="num">₹{rev.total_revenue.toLocaleString('en-IN')}</b> after refunds</span>}
      </form>
      {rev && (
        <div className="grid-2 charts-2">
          <figure className="chart-card">
            <figcaption className="upper">Revenue per journey day · ₹</figcaption>
            <ResponsiveContainer width="100%" height={200}>
              <BarChart data={rev.days} margin={{ top: 8, right: 8, left: 8, bottom: 0 }}>
                <CartesianGrid stroke={GRID} vertical={false} />
                <XAxis dataKey="date" tickFormatter={(d) => String(d).slice(8)} stroke={AXIS} fontSize={11} />
                <YAxis stroke={AXIS} fontSize={11} tickFormatter={(v) => `${Math.round(v / 1000)}k`} />
                <Tooltip cursor={{ fill: '#12305a' }} contentStyle={{ background: '#07182e', border: '1px solid #2b4c7a', fontSize: 12 }}
                  formatter={(v) => [`₹${Number(v).toLocaleString('en-IN')}`, 'Revenue']} />
                <Bar dataKey="revenue" fill="#4d8dff" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </figure>
          <figure className="chart-card">
            <figcaption className="upper">Bookings per journey day</figcaption>
            <ResponsiveContainer width="100%" height={200}>
              <BarChart data={rev.days} margin={{ top: 8, right: 8, left: -12, bottom: 0 }}>
                <CartesianGrid stroke={GRID} vertical={false} />
                <XAxis dataKey="date" tickFormatter={(d) => String(d).slice(8)} stroke={AXIS} fontSize={11} />
                <YAxis stroke={AXIS} fontSize={11} allowDecimals={false} />
                <Tooltip cursor={{ fill: '#12305a' }} contentStyle={{ background: '#07182e', border: '1px solid #2b4c7a', fontSize: 12 }} formatter={(v) => [v, 'Bookings']} />
                <Bar dataKey="bookings" fill="#c5ceda" radius={[3, 3, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </figure>
        </div>
      )}
      {rows && (
        <details className="leafscan">
          <summary>{rows.count.toLocaleString('en-IN')} bookings from the BST range query · first 40</summary>
          <div className="table-scroll">
            <table className="data">
              <thead><tr><th>PNR</th><th>Date</th><th>Train</th><th>Route</th><th>Class</th><th className="r">Pax</th><th>Status</th><th className="r">Fare</th></tr></thead>
              <tbody>
                {rows.bookings.slice(0, 40).map((b) => (
                  <tr key={b.pnr}><td className="mono">{b.pnr}</td><td className="num">{b.date}</td><td className="mono">{b.train}</td><td>{b.from}→{b.to}</td><td>{b.class}</td><td className="r num">{b.passengers}</td><td>{b.status}</td><td className="r num">₹{b.fare.toLocaleString('en-IN')}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      )}
    </Card>
  )
}

function Network({ call, net, health, setHealth }: {
  call: Call; net: { stations: Station[]; tracks: Track[] } | null
  health: { blocked: string[][]; cut_off: string[]; affected_trains: string[]; components: number } | null
  setHealth: (h: { blocked: string[][]; cut_off: string[]; affected_trains: string[]; components: number }) => void
}) {
  const [pick, setPick] = useState('ASR-CDG')
  const [structs, setStructs] = useState<InspectorPayload[]>([])
  const [a, setA] = useState<string | null>(null)
  const block = async (key = pick) => {
    const [x, y] = key.split('-')
    const r = await call(() => adminApi.block(x, y), setStructs)
    if (r) setHealth(r)
  }
  const onStation = (s: Station) => {
    if (!a) { setA(s.code); return }
    const t = net?.tracks.find((t) => (t.a === a && t.b === s.code) || (t.b === a && t.a === s.code))
    setA(null)
    if (t) { setPick(`${t.a}-${t.b}`); block(`${t.a}-${t.b}`) }
  }
  return (
    <Card code="N1" title="Network health · track blocks" sub="recursive DFS recounts connected components after every block" structs={structs} wide>
      <div className="net-layout">
        <div className="stack-v">
          <form className="row" onSubmit={(e) => { e.preventDefault(); block() }}>
            <label className="field grow"><span>Track</span>
              <select value={pick} onChange={(e) => setPick(e.target.value)}>
                {(net?.tracks ?? []).map((t) => <option key={`${t.a}-${t.b}`} value={`${t.a}-${t.b}`}>{t.a} – {t.b} · {t.km} km</option>)}
              </select>
            </label>
            <button className="btn-danger">Block</button>
          </form>
          <p className="tiny muted">Or click two adjacent stations on the map. Undo reopens the last block.</p>
          {health && (
            <dl className="kv">
              <dt>Blocked</dt><dd>{health.blocked.length ? health.blocked.map((p) => p.join('–')).join(', ') : 'none'}</dd>
              <dt>Cut off</dt><dd className={health.cut_off.length ? 'bad' : ''}>{health.cut_off.length ? health.cut_off.join(', ') : 'none'}</dd>
              <dt>Trains affected</dt><dd>{health.affected_trains.length ? health.affected_trains.join(', ') : 'none'}</dd>
              <dt>Components</dt><dd>{health.components}</dd>
            </dl>
          )}
          {a && <p className="note info small">From <b className="mono">{a}</b>: now click the neighbouring station.</p>}
        </div>
        <RailMap height={460} labels="key" onStation={onStation} selected={a ? [a] : []}
          blocked={(health?.blocked ?? []) as [string, string][]} cutOff={health?.cut_off ?? []} />
      </div>
    </Card>
  )
}

function Platforms({ call, stations, version }: { call: Call; stations: Station[]; version: number }) {
  const [code, setCode] = useState('NDLS')
  const [data, setData] = useState<{ name: string; platforms: { platform: number; slots: Slot[] }[] } | null>(null)
  const [form, setForm] = useState({ platform: 1, train: '12345', start: '10:00', end: '10:30' })
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null)
  const [structs, setStructs] = useState<InspectorPayload[]>([])
  const load = async (c = code) => setData(await call(() => adminApi.platforms(c), setStructs))
  useEffect(() => { load() }, [version]) // eslint-disable-line react-hooks/exhaustive-deps
  const assign = async () => {
    const r = await call(() => adminApi.assign(code, form), setStructs)
    if (r) {
      setMsg({ ok: r.ok, text: r.ok ? `Assigned ${form.train} to platform ${form.platform}, ${form.start}–${form.end}.` : r.message ?? 'Clash' })
      if (r.ok) load()
    }
  }
  const toMin = (t: string) => Number(t.slice(0, 2)) * 60 + Number(t.slice(3))
  const H = (data?.platforms.length ?? 0) * 22
  const x = (m: number) => 40 + (m / 60) * 18.5
  return (
    <Card code="P1" title="Platform timelines" sub="BST of time slots per platform: floor + range query for overlaps before every assignment" structs={structs}>
      <div className="row">
        <label className="field grow"><span>Station</span>
          <select value={code} onChange={(e) => { setCode(e.target.value); load(e.target.value) }}>
            {stations.map((s) => <option key={s.code} value={s.code}>{s.code} · {s.name}</option>)}
          </select>
        </label>
      </div>
      {data && (
        <svg viewBox={`0 0 490 ${H + 24}`} className="timeline" width="100%" role="img" aria-label={`Platform occupancy at ${data.name}`}>
          {[0, 3, 6, 9, 12, 15, 18, 21, 24].map((h) => (
            <g key={h}>
              <line x1={x(h * 60)} x2={x(h * 60)} y1={0} y2={H} className="gridline" />
              <text x={x(h * 60)} y={H + 16} className="axis" textAnchor="middle">{String(h).padStart(2, '0')}</text>
            </g>
          ))}
          {data.platforms.map((p, k) => (
            <g key={p.platform} transform={`translate(0, ${k * 22})`}>
              <text x={30} y={15} className="axis" textAnchor="end">PF{p.platform}</text>
              <line x1={x(0)} x2={x(1440)} y1={11} y2={11} className="pf-rail" />
              {p.slots.map((s, n) => (
                <rect key={n} x={x(s.from)} y={4} width={Math.max(4, x(s.to) - x(s.from))} height={14} rx={2} className={s.name === 'manual slot' ? 'slot manual' : 'slot'}>
                  <title>{`${s.train} ${s.name}: ${s.from_hhmm}–${s.to_hhmm}`}</title>
                </rect>
              ))}
              {msg && !msg.ok && form.platform === p.platform && (
                <rect x={x(toMin(form.start))} y={2} width={Math.max(4, x(toMin(form.end)) - x(toMin(form.start)))} height={18} className="slot clash" />
              )}
            </g>
          ))}
        </svg>
      )}
      <form className="row" onSubmit={(e) => { e.preventDefault(); assign() }}>
        <label className="field sm"><span>Platform</span><input type="number" min={1} value={form.platform} onChange={(e) => setForm({ ...form, platform: Number(e.target.value) })} /></label>
        <label className="field sm"><span>Train</span><input value={form.train} onChange={(e) => setForm({ ...form, train: e.target.value })} /></label>
        <label className="field sm"><span>From</span><input type="time" value={form.start} onChange={(e) => setForm({ ...form, start: e.target.value })} /></label>
        <label className="field sm"><span>To</span><input type="time" value={form.end} onChange={(e) => setForm({ ...form, end: e.target.value })} /></label>
        <button className="btn-primary">Assign</button>
      </form>
      {msg && <p className={`note small ${msg.ok ? 'ok' : 'bad'}`}>{msg.text}</p>}
    </Card>
  )
}

function Trains({ call }: { call: Call }) {
  const [form, setForm] = useState({ number: '20699', name: 'Demo Link Express', type: 'Express', route: 'NDLS AGC VGLJ BPL', departs: '07:00' })
  const [res, setRes] = useState<Awaited<ReturnType<typeof adminApi.addTrain>>['result'] | null>(null)
  const [n, setN] = useState(1000)
  const [cmp, setCmp] = useState<Awaited<ReturnType<typeof adminApi.compare>>['result'] | null>(null)
  const [structs, setStructs] = useState<InspectorPayload[]>([])
  const add = async () => setRes(await call(() => adminApi.addTrain({ ...form, route: form.route.split(/[\s,]+/).filter(Boolean) }), setStructs))
  return (
    <Card code="T1" title="Train index" sub="BST built middle-first (balanced) against a BST fed keys in sorted order" structs={structs}>
      <form className="row" onSubmit={(e) => { e.preventDefault(); add() }}>
        <label className="field sm"><span>Number</span><input value={form.number} onChange={(e) => setForm({ ...form, number: e.target.value })} /></label>
        <label className="field grow"><span>Name</span><input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></label>
        <label className="field sm"><span>Type</span>
          <select value={form.type} onChange={(e) => setForm({ ...form, type: e.target.value })}>
            {['Express', 'Superfast', 'Mail', 'Rajdhani', 'Shatabdi'].map((t) => <option key={t}>{t}</option>)}
          </select></label>
        <label className="field grow"><span>Route</span><input value={form.route} onChange={(e) => setForm({ ...form, route: e.target.value })} /></label>
        <label className="field sm"><span>Departs</span><input type="time" value={form.departs} onChange={(e) => setForm({ ...form, departs: e.target.value })} /></label>
        <button className="btn-primary">Add train</button>
      </form>
      {res && (
        <p className="small">Added <b className="mono">{res.train.number}</b>. Train index height <b>{res.balanced.height}</b> ({res.balanced.comparisons} comparisons) · same keys inserted in sorted order: height <b>{res.bst.height}</b> ({res.bst.comparisons} comparisons).</p>
      )}
      <form className="row" onSubmit={async (e) => { e.preventDefault(); setCmp(await call(() => adminApi.compare(n), setStructs)) }}>
        <label className="field sm"><span>Sorted inserts</span><input type="number" min={1} max={2000} value={n} onChange={(e) => setN(Number(e.target.value))} /></label>
        <button>Compare heights</button>
      </form>
      {cmp && (
        <div className="height-bars" role="img" aria-label={`After ${cmp.n} sorted inserts: BST height ${cmp.bst.height}, balanced build height ${cmp.balanced.height}`}>
          {([['Sorted inserts', cmp.bst.height, cmp.bst.comparisons], ['Balanced build', cmp.balanced.height, cmp.balanced.comparisons]] as [string, number, number][]).map(([label, h, c]) => (
            <div key={label} className="hb-row">
              <span className="hb-l">{label}</span>
              <motion.span className={`hb-bar ${label === 'Balanced build' ? 'avl' : ''}`} initial={{ width: 0 }} animate={{ width: `${(h / Math.max(cmp.bst.height, cmp.balanced.height)) * 100}%` }} />
              <span className="num small">height {h} · {c.toLocaleString('en-IN')} comparisons</span>
            </div>
          ))}
          <p className="tiny muted">Keys 1..{cmp.n} arrive in order: inserted one by one the BST degenerates into a chain; building middle key first keeps it at ⌈log₂(n+1)⌉.</p>
        </div>
      )}
    </Card>
  )
}

function Zones({ call }: { call: Call }) {
  const [tree, setTree] = useState<ZoneNode | null>(null)
  const [info, setInfo] = useState<Awaited<ReturnType<typeof adminApi.zones>>['result'] | null>(null)
  const [path, setPath] = useState<string[]>([])
  const [structs, setStructs] = useState<InspectorPayload[]>([])
  useEffect(() => { call(() => adminApi.zones(), setStructs).then((r) => { if (r) { setTree(r.tree); setInfo(r) } }) }, []) // eslint-disable-line react-hooks/exhaustive-deps
  const focus = async (id: string) => {
    const r = await call(() => adminApi.zones(id), setStructs)
    if (r?.path) setPath(r.path)
  }
  const render = (n: ZoneNode, depth: number): ReactNode => (
    <li key={n.id}>
      <button className={`zt-node d${depth} ${path.includes(n.id) ? 'on' : ''}`} onClick={() => focus(n.id)}>
        <span>{n.label}</span>{n.children.length > 0 && <span className="num tiny muted">{n.count - 1}</span>}
      </button>
      {n.children.length > 0 && (depth < 1 || path.includes(n.id)) && <ul>{n.children.map((c) => render(c, depth + 1))}</ul>}
    </li>
  )
  return (
    <Card code="Z1" title="Zones and divisions" sub="binary tree (left = first child, right = next sibling): railway → zone → division → station" structs={structs}>
      {tree && <ul className="zone-tree">{render(tree, 0)}</ul>}
      {path.length > 0 && <p className="small mono">{path.join(' → ')}</p>}
      {info && (
        <div className="small">
          <p className="muted">{info.nodes} nodes · binary height {info.binary_height} · {info.leaves} leaves</p>
          {(['preorder', 'inorder', 'postorder', 'levelorder'] as const).map((k) => (
            <p key={k} className="tiny mono"><b>{k}</b>: {info.traversals[k].join(' ')} …</p>
          ))}
        </div>
      )}
    </Card>
  )
}
