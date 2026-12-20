import { AnimatePresence, motion } from 'framer-motion'
import { useEffect, useMemo, useState } from 'react'
import { Link, useSearchParams } from 'react-router-dom'
import { api, type BerthRow, type CoachView, type GroupPlan, type Occupant } from '../api/railfix'
import type { InspectorPayload, InspectorStep } from '../api/types'
import { useSettings } from '../app/Settings'
import ArrayView from '../inspector/ArrayView'
import { describe, toneOf } from '../inspector/highlight'
import { useInspector } from '../inspector/InspectorContext'
import { PlayerBar, usePlayer } from '../inspector/StructureCard'
import TreeView from '../inspector/TreeView'

const LOWER = new Set(['LB', 'SL'])
const CLASS_NAME: Record<string, string> = { SL: 'Sleeper', '3A': 'AC 3-tier', '2A': 'AC 2-tier', '1A': 'AC First', CC: 'Chair car' }

/** What the backtracking trace says about each berth up to the current step. */
interface PlanMarks { window: Set<number>; chosen: Map<number, number>; rejected: Set<number>; prunedBays: Set<number> }

function planMarks(steps: InspectorStep[], upto: number, berthsByBay: Map<number, number[]>): PlanMarks {
  const m: PlanMarks = { window: new Set(), chosen: new Map(), rejected: new Set(), prunedBays: new Set() }
  const end = upto < 0 ? steps.length - 1 : upto
  for (let k = 0; k <= end; k++) {
    const s = steps[k]
    const last = k === end
    if (s.op === 'try_window' || s.op === 'prune_window') {
      const [a, b] = s.bays as number[]
      m.window = new Set()
      m.chosen = new Map()
      m.rejected = new Set()
      for (let bay = a; bay <= b; bay++) {
        for (const br of berthsByBay.get(bay) ?? []) m.window.add(br)
        if (s.op === 'prune_window') m.prunedBays.add(bay)
      }
    } else if (s.op === 'choose') {
      m.chosen.set(Number(s.berth), Number(s.passenger))
      m.rejected.delete(Number(s.berth))
    } else if (s.op === 'backtrack') {
      m.chosen.delete(Number(s.berth))
      if (last) m.rejected.add(Number(s.berth))
    } else if (s.op === 'prune') {
      if (last) m.rejected.add(Number(s.berth))
    }
  }
  return m
}

function Berth({ b, view, occ, picked, marks, ages, onOpen, onToggle, active }: {
  b: BerthRow; view: CoachView; occ: Occupant[]; picked: boolean; marks: PlanMarks | null; ages: number[]
  onOpen: () => void; onToggle: () => void; active: boolean
}) {
  const reused = occ.length >= 2
  const chosenBy = marks?.chosen.get(b.berth)
  const senior = chosenBy !== undefined && ages[chosenBy] >= 60
  const cls = [
    'berth', b.free ? 'free' : 'taken', reused ? 'reused' : '', picked ? 'picked' : '', active ? 'active' : '',
    marks?.window.has(b.berth) ? 'in-window' : '', chosenBy !== undefined ? 'chosen' : '', marks?.rejected.has(b.berth) ? 'rejected' : '',
    senior && LOWER.has(b.type) ? 'senior' : '',
  ].join(' ')
  return (
    <button className={cls} onClick={onOpen} onDoubleClick={() => b.free && onToggle()}
      onKeyDown={(e) => { if (e.key === ' ' && b.free) { e.preventDefault(); onToggle() } }}
      aria-pressed={picked}
      aria-label={`Berth ${b.berth}, ${b.type}, ${b.free ? 'free' : 'taken'} for your stretch${reused ? `, shared by ${occ.length} passengers on different segments` : ''}. Space to pick.`}>
      <span className="b-top"><span className="b-no num">{b.berth}</span><span className="b-type">{b.type}</span></span>
      <span className="segbar" aria-hidden>
        {b.bits.split('').map((bit, s) => (
          <i key={s} className={`${bit === '1' ? 'sold' : ''} ${s >= view.i && s < view.j ? 'mine' : ''}`} />
        ))}
      </span>
      {chosenBy !== undefined && <span className="b-pax">P{chosenBy + 1}</span>}
    </button>
  )
}

function CoachPlan({ view, occupants, picked, marks, ages, active, onOpen, onToggle }: {
  view: CoachView; occupants: Record<string, Occupant[]>; picked: number[]; marks: PlanMarks | null; ages: number[]
  active: number | null; onOpen: (b: BerthRow) => void; onToggle: (n: number) => void
}) {
  const bays: BerthRow[][] = []
  for (const b of view.berths) (bays[b.bay] ??= []).push(b)
  const cc = view.class === 'CC'
  const cell = (b: BerthRow) => (
    <Berth key={b.berth} b={b} view={view} occ={occupants[String(b.berth)] ?? []} picked={picked.includes(b.berth)}
      marks={marks} ages={ages} active={active === b.berth} onOpen={() => onOpen(b)} onToggle={() => onToggle(b.berth)} />
  )
  return (
    <div className={`coach-plan cls-${view.class}`} role="group" aria-label={`${view.coach} layout`}>
      <div className="coach-end" aria-hidden>{cc ? 'Door' : 'Door · WC'}</div>
      {bays.map((bay, k) => {
        if (cc) {
          // a row of seats: W M A | aisle | A W
          return (
            <div key={k} className={`bay cc ${marks?.prunedBays.has(k) ? 'pruned' : ''}`}>
              <span className="bay-no num">{k + 1}</span>
              <div className="seats">{bay.slice(0, 3).reverse().map(cell)}</div>
              <div className="aisle" />
              <div className="seats">{bay.slice(3).reverse().map(cell)}</div>
            </div>
          )
        }
        const main = bay.filter((b) => b.type !== 'SL' && b.type !== 'SU')
        const side = bay.filter((b) => b.type === 'SL' || b.type === 'SU')
        const half = main.length / 2
        // levels drawn top to bottom: UB, MB, LB
        const levels = (xs: BerthRow[]) => [...xs].reverse()
        return (
          <div key={k} className={`bay ${marks?.prunedBays.has(k) ? 'pruned' : ''} ${view.class === '1A' ? 'cabin' : ''}`}>
            <span className="bay-no num">{view.class === '1A' ? `Cabin ${String.fromCharCode(65 + k)}` : `Bay ${k + 1}`}</span>
            <div className="compartment">
              <div className="facing">{levels(main.slice(0, half)).map(cell)}</div>
              <div className="facing">{levels(main.slice(half)).map(cell)}</div>
            </div>
            <div className="aisle" />
            {side.length > 0 && <div className="side">{levels(side).map(cell)}</div>}
          </div>
        )
      })}
      <div className="coach-end" aria-hidden>Door</div>
    </div>
  )
}

/** One berth across the journey: who holds which segment. The segment-reuse story. */
function BerthDetail({ view, b, occ, structures }: { view: CoachView; b: BerthRow; occ: Occupant[]; structures: InspectorPayload[] }) {
  const { dev } = useSettings()
  const stops = view.stops ?? []
  const n = view.segments.length
  const pct = (i: number) => `${(i / n) * 100}%`
  const tree = structures.find((p) => p.structure === 'segment_tree')
  return (
    <motion.section key={b.berth} className="panel berth-detail" initial={{ opacity: 0, y: 6 }} animate={{ opacity: 1, y: 0 }}>
      <header className="row">
        <span className="sign">{view.coach}-{b.berth} <span className="mono">{b.type}</span></span>
        <span className={`pill ${b.free ? 'pill-cnf' : 'pill-wl'}`}>{b.free ? 'Free for your stretch' : 'Taken on part of your stretch'}</span>
        {occ.length >= 2 && <span className="pill pill-info">One berth · {occ.length} passengers</span>}
      </header>
      <div className="occ-chart" role="img" aria-label="Who holds this berth on each segment">
        <div className="occ-axis">
          {stops.map((s, k) => <span key={s} style={{ left: pct(k) }} className="mono">{s}</span>)}
        </div>
        <div className="occ-lane mine">
          <span className="occ-bar you" style={{ left: pct(view.i), width: pct(view.j - view.i) }}>Your stretch</span>
        </div>
        {occ.map((o) => (
          <div key={`${o.pnr}-${o.name}`} className="occ-lane">
            <motion.span className="occ-bar" style={{ left: pct(o.i) }} initial={{ width: 0 }} animate={{ width: pct(o.j - o.i) }} transition={{ duration: 0.45 }}>
              {o.name}, {o.age} · <span className="mono">{o.pnr}</span>
            </motion.span>
          </div>
        ))}
        {occ.length === 0 && <p className="muted small">Nobody holds this berth on any segment yet.</p>}
        <div className="occ-grid" aria-hidden>{stops.map((s, k) => <i key={s} style={{ left: pct(k) }} />)}</div>
      </div>
      {occ.length >= 2 && (
        <p className="small">
          RailFix sold this one berth {occ.length} times, because the stretches do not overlap. A seat counter that
          books whole journeys would have kept it empty from {occ[0].to} onwards.
        </p>
      )}
      {dev && (
        <div className="dev-structs">
          <div>
            <div className="upper muted">Bit array · berth {b.berth} (1 = segment sold)</div>
            <ArrayView snap={{ type: 'bits', bits: b.bits }} step={{ op: 'scan', i: [...Array(view.j - view.i)].map((_, k) => view.i + k) }} />
            <div className="tiny muted mono">your stretch = bits {view.i}…{view.j - 1}; free iff all are 0</div>
          </div>
          {tree && (
            <div>
              <div className="upper muted">Segment tree · {view.class} on this run ({tree.operation})</div>
              <TreeView snap={tree.snapshot} />
              <div className="tiny muted">Each node: most berths sold on any segment below it. Availability upper bound = capacity − max over your range.</div>
            </div>
          )}
        </div>
      )}
    </motion.section>
  )
}

function GroupPlanner({ view, date, ages, setAges, plan, onRun, pl, steps, busy }: {
  view: CoachView; date: string; ages: number[]; setAges: (a: number[]) => void
  plan: GroupPlan | null; onRun: () => void; pl: ReturnType<typeof usePlayer>; steps: InspectorStep[]; busy: boolean
}) {
  const [text, setText] = useState(ages.join(', '))
  const step = pl.upto >= 0 ? steps[pl.upto] : undefined
  const tone = toneOf(step?.op)
  const shown = steps.slice(0, (pl.upto < 0 ? steps.length - 1 : pl.upto) + 1)
  const stops = view.stops ?? []
  return (
    <section className="panel group-planner">
      <header>
        <span className="upper">Seat a family together</span>
        <h3>Backtracking over bays, lower berths for seniors first</h3>
      </header>
      <form className="row" onSubmit={(e) => {
        e.preventDefault()
        const a = text.split(/[ ,]+/).map(Number).filter((x) => x > 0 && x < 120)
        setAges(a)
        onRun()
      }}>
        <label className="field grow">
          <span>Ages (2 to 6 people)</span>
          <input value={text} onChange={(e) => setText(e.target.value)} placeholder="68, 38, 35, 9" />
        </label>
        <button className="btn-primary" disabled={busy}>Plan seats</button>
      </form>
      {plan && (
        <>
          <PlayerBar n={steps.length} pl={pl} />
          {step && <p className={`step-line tone-${tone}`} style={{ '--t': `var(--tone-${tone})` } as React.CSSProperties}><span className="tone-dot" />{describe(step)}</p>}
          <ol className="bt-log" aria-label="Backtracking steps">
            {shown.slice(-9).map((s, k) => (
              <li key={k} className={`op-${s.op}`} style={{ paddingLeft: 8 + Number(s.depth ?? 0) * 12 }}>{describe(s)}</li>
            ))}
          </ol>
          {plan.found ? (
            <div className="note ok">
              <b>{plan.coach}</b>: berths {plan.placement.map((b, k) => `${b} ${plan.types[k]}`).join(', ')} · {plan.scope?.replace('_', ' ')} ·{' '}
              {plan.calls} recursive calls{plan.tried.length > 1 ? ` across ${plan.tried.length} coaches` : ''}.
              {plan.seniors.length > 0 && <> Senior{plan.seniors.length > 1 ? 's' : ''} (P{plan.seniors.map((s) => s + 1).join(', P')}) placed on a lower berth.</>}
              <div className="row" style={{ marginTop: 8 }}>
                <Link className="btn btn-saffron btn-sm"
                  to={`/booking?train=${view.train}&from=${stops[view.i]}&to=${stops[view.j]}&date=${date}&class=${view.class}&berths=${plan.placement.map((b) => `${plan.coach}-${b}`).join(',')}&ages=${ages.join(',')}`}>
                  Book this arrangement
                </Link>
                <span className="tiny muted">A dry run: nothing is held until you book.</span>
              </div>
            </div>
          ) : (
            <div className="note bad">No coach of {view.class} has {ages.length} berths close together for this stretch ({plan.calls} calls tried).</div>
          )}
        </>
      )}
    </section>
  )
}

export default function Coach() {
  const [params, setParams] = useSearchParams()
  const train = params.get('train') ?? ''
  const coach = params.get('coach') ?? ''
  const date = params.get('date') ?? ''
  const from = params.get('from') ?? ''
  const to = params.get('to') ?? ''
  const [view, setView] = useState<CoachView | null>(null)
  const [structs, setStructs] = useState<InspectorPayload[]>([])
  const [openBerth, setOpenBerth] = useState<number | null>(null)
  const [picked, setPicked] = useState<number[]>([])
  const [ages, setAges] = useState<number[]>([68, 38, 35, 9])
  const [plan, setPlan] = useState<GroupPlan | null>(null)
  const [planSteps, setPlanSteps] = useState<InspectorStep[]>([])
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const { show } = useInspector()
  const pl = usePlayer(planSteps.length)

  useEffect(() => {
    if (!train || !coach) return
    setError('')
    setPicked([])
    api.coach(train, coach, date, from, to)
      .then((r) => {
        setView(r.result)
        const ps = (Array.isArray(r.inspector) ? r.inspector : [r.inspector]).filter(Boolean) as InspectorPayload[]
        setStructs(ps)
        show(r.inspector)
        // open the berth that best shows segment reuse
        const occ = r.result.occupants ?? {}
        const reused = Object.entries(occ).sort((a, b) => b[1].length - a[1].length)[0]
        setOpenBerth((cur) => cur && r.result.berths.some((b) => b.berth === cur) && cur !== null ? cur : reused && reused[1].length > 1 ? Number(reused[0]) : null)
      })
      .catch((e) => setError(String(e.message)))
  }, [train, coach, date, from, to]) // eslint-disable-line react-hooks/exhaustive-deps

  const berthsByBay = useMemo(() => {
    const m = new Map<number, number[]>()
    for (const b of view?.berths ?? []) m.set(b.bay, [...(m.get(b.bay) ?? []), b.berth])
    return m
  }, [view])

  if (!train || !coach) {
    return (
      <div className="screen empty-state">
        <span className="sign">Coaches</span>
        <h1>Open a train's coaches</h1>
        <p className="muted">Pick a class on a <Link to="/">journey</Link> to walk through its coaches, or try the demo train.</p>
        <Link className="btn btn-primary" to="/coach?train=20601&coach=S1&date=2027-01-15&from=NDLS&to=SBC">Open 20601 · S1</Link>
      </div>
    )
  }

  const go = (patch: Record<string, string>) => setParams({ train, coach, date, from, to, ...patch })
  const runPlan = async (a = ages) => {
    if (!view) return
    setBusy(true)
    setError('')
    try {
      const r = await api.groupPlan(train, date, view.class, from, to, a)
      setPlan(r.result)
      const ps = (Array.isArray(r.inspector) ? r.inspector : [r.inspector]).filter(Boolean) as InspectorPayload[]
      setPlanSteps(ps.find((p) => p.structure === 'backtracking')?.steps ?? [])
      show(r.inspector)
      if (r.result.found && r.result.coach && r.result.coach !== coach) go({ coach: r.result.coach })
      window.setTimeout(() => pl.play(), 60)
    } catch (e) {
      setError((e as Error).message)
    } finally {
      setBusy(false)
    }
  }

  const occupants = view?.occupants ?? {}
  const marks = plan && plan.coach === coach && planSteps.length ? planMarks(planSteps, pl.upto, berthsByBay) : null
  const open = view?.berths.find((b) => b.berth === openBerth) ?? null
  const reusedCount = Object.values(occupants).filter((o) => o.length >= 2).length
  const stops = view?.stops ?? []

  return (
    <div className="screen coach-screen">
      <header className="screen-head">
        <div>
          <span className="sign">Train {train} <span className="mono">{date}</span></span>
          <h1>{view ? `${CLASS_NAME[view.class] ?? view.class} · coach ${view.coach}` : 'Coach'}</h1>
        </div>
        {view && stops.length > 0 && (
          <div className="row stretch-pick" aria-label="Your stretch">
            <label className="field">
              <span>Board at</span>
              <select value={from} onChange={(e) => go({ from: e.target.value })}>
                {stops.slice(0, -1).map((s, k) => <option key={s} value={s} disabled={k >= stops.indexOf(to)}>{s}</option>)}
              </select>
            </label>
            <span className="arrow-r" aria-hidden>→</span>
            <label className="field">
              <span>Get off at</span>
              <select value={to} onChange={(e) => go({ to: e.target.value })}>
                {stops.slice(1).map((s) => <option key={s} value={s} disabled={stops.indexOf(s) <= stops.indexOf(from)}>{s}</option>)}
              </select>
            </label>
          </div>
        )}
      </header>
      {error && <p className="error" role="alert">{error}</p>}

      {view?.composition && (
        <nav className="consist" aria-label="Train composition">
          <div className="consist-track">
            <span className="loco" aria-hidden>{train}</span>
            {view.composition.map((c) => (
              <button key={c.coach} className={`car cls-${c.class} ${c.coach === view.coach ? 'on' : ''}`}
                onClick={() => go({ coach: c.coach })} aria-current={c.coach === view.coach}>
                <span className="mono">{c.coach}</span>
                <span className="tiny">{c.class}</span>
              </button>
            ))}
            <span className="loco tail" aria-hidden>EOG</span>
          </div>
        </nav>
      )}

      {view && (
        <>
          <div className="coach-legend row small">
            <span><b className="num">{view.free}</b> berths in {view.class} free for {stops[view.i]}→{stops[view.j]}</span>
            <span className="lg free">free for you</span>
            <span className="lg taken">taken on your stretch</span>
            <span className="lg reused">shared by several passengers ({reusedCount} in this coach)</span>
            <span className="lg mine">your segments</span>
          </div>
          <div className="coach-scroll">
            <CoachPlan view={view} occupants={occupants} picked={picked} marks={marks} ages={ages} active={openBerth}
              onOpen={(b) => setOpenBerth(b.berth)}
              onToggle={(n) => setPicked((s) => (s.includes(n) ? s.filter((x) => x !== n) : [...s, n]))} />
          </div>
          <p className="tiny muted">Click a berth to see who holds it on each segment. Double-click (or Space) a free berth to pick it.</p>

          <div className="coach-lower">
            <AnimatePresence mode="wait">
              {open ? <BerthDetail key={open.berth} view={view} b={open} occ={occupants[String(open.berth)] ?? []} structures={structs} />
                : <section className="panel muted">Choose a berth to open its segment timeline.</section>}
            </AnimatePresence>
            <div className="stack-v">
              <GroupPlanner view={view} date={date} ages={ages} setAges={(a) => { setAges(a); runPlan(a) }} plan={plan}
                onRun={() => {}} pl={pl} steps={planSteps} busy={busy} />
              <section className="panel book-box">
                <div className="upper">Book</div>
                <p className="small">{picked.length ? `Picked: ${picked.map((b) => `${view.coach}-${b}`).join(', ')}` : 'No berth picked: RailFix chooses by best fit, lower berths for seniors.'}</p>
                <Link className="btn btn-saffron"
                  to={`/booking?train=${train}&from=${from}&to=${to}&date=${date}&class=${view.class}${picked.length ? `&berths=${picked.map((b) => `${view.coach}-${b}`).join(',')}` : ''}`}>
                  {picked.length ? `Book ${picked.length} berth${picked.length > 1 ? 's' : ''}` : `Book ${view.class}`}
                </Link>
              </section>
            </div>
          </div>
        </>
      )}
    </div>
  )
}
