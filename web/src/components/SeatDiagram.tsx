import { useEffect, useRef, useState } from 'react'
import { api, type CoachView } from '../api/railfix'
import { allotted, CoachPlan } from './CoachPlan'

type Seat = { coach: string; berth: number; type: string } | null

/** The train's coaches with the allotted ones lit, then each allotted coach drawn berth by berth,
 *  passengers marked P1, P2, ... on their berths. */
export default function SeatDiagram({ seats, names, ages = [], train, date, from, to }: {
  seats: Seat[]; names: string[]; ages?: number[]; train: string; date: string; from: string; to: string
}) {
  const coaches = [...new Set(seats.filter(Boolean).map((s) => s!.coach))]
  const [views, setViews] = useState<Record<string, CoachView>>({})
  const key = coaches.join(',')
  const box = useRef<HTMLDivElement>(null)

  useEffect(() => {
    let live = true
    Promise.all(coaches.map((c) => api.coach(train, c, date, from, to).then((r) => [c, r.result] as const)))
      .then((rows) => { if (live) setViews(Object.fromEntries(rows)) })
      .catch(() => {})
    return () => { live = false }
  }, [key, train, date, from, to]) // eslint-disable-line react-hooks/exhaustive-deps

  // open each coach scrolled to its first allotted berth
  useEffect(() => {
    box.current?.querySelectorAll<HTMLElement>('.seat-diagram-scroll').forEach((el) => {
      const hit = el.querySelector<HTMLElement>('.berth.chosen')
      if (!hit) return
      const at = hit.getBoundingClientRect().left - el.getBoundingClientRect().left + el.scrollLeft
      el.scrollLeft = Math.max(0, at - el.clientWidth / 3)
    })
  }, [views])

  if (coaches.length === 0) return null
  const first = views[coaches[0]]
  const inCoach = (c: string) => new Map(seats.flatMap((s, k) => (s && s.coach === c ? [[s.berth, k] as [number, number]] : [])))

  return (
    <div className="seat-diagram" ref={box}>
      {first?.composition && (
        <div className="consist" aria-label="Where your coaches are in the train">
          <div className="consist-track">
            <span className="loco" aria-hidden>{train}</span>
            {first.composition.map((c) => {
              const n = seats.filter((s) => s?.coach === c.coach).length
              return (
                <span key={c.coach} className={`car cls-${c.class} ${n ? 'on' : ''}`} aria-current={n > 0}>
                  <span className="mono">{c.coach}</span>
                  <span className="tiny">{n ? `· ${n} of you` : c.class}</span>
                </span>
              )
            })}
            <span className="loco tail" aria-hidden>EOG</span>
          </div>
        </div>
      )}
      {coaches.map((c) => views[c] && (
        <div key={c} className="seat-diagram-coach">
          <div className="small"><b className="mono">Coach {c}</b></div>
          <div className="seat-diagram-scroll">
            <CoachPlan view={views[c]} occupants={{}} picked={[]} marks={allotted(inCoach(c))}
              ages={ages} active={null} onOpen={() => {}} onToggle={() => {}} />
          </div>
        </div>
      ))}
      <ol className="seat-key small">
        {seats.map((s, k) => (
          <li key={k}><span className="b-pax-key">P{k + 1}</span> {names[k] ?? `Passenger ${k + 1}`}:{' '}
            {s ? <b className="mono">{s.coach}-{s.berth} {s.type}</b> : <span className="bad-text">waitlist</span>}</li>
        ))}
      </ol>
    </div>
  )
}
