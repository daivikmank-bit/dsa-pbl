import type { BerthRow, CoachView, Occupant } from '../api/railfix'

// The spatial layout of one coach: bays of facing berths plus the side berths, or rows of
// chair-car seats. Used by the Coach screen (with the backtracking trace) and by Booking
// (to show the berths a passenger is getting).

const LOWER = new Set(['LB', 'SL'])

/** What the backtracking trace says about each berth up to the current step. */
export interface PlanMarks { window: Set<number>; chosen: Map<number, number>; rejected: Set<number>; prunedBays: Set<number> }

/** Marks for a fixed allotment: berth -> passenger index, no search state. */
export const allotted = (chosen: Map<number, number>): PlanMarks => ({ window: new Set(), chosen, rejected: new Set(), prunedBays: new Set() })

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

export function CoachPlan({ view, occupants, picked, marks, ages, active, onOpen, onToggle }: {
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

