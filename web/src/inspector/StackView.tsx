import type { InspectorStep } from '../api/types'

// Vertical stack, top highlighted.
export default function StackView({ snap, step }: { snap: Record<string, unknown>; step?: InspectorStep }) {
  const items = (snap.items as unknown[]) ?? []
  const active = step?.index as number | undefined
  return (
    <div className="stack">
      {items.length === 0 && <div className="muted">empty stack</div>}
      {[...items].reverse().map((v, r) => {
        const k = items.length - 1 - r
        return (
          <div key={k} className={`stack-item ${k === items.length - 1 ? 'top' : ''} ${k === active ? 'hot' : ''}`}>
            <small>{k}</small> {String(v)}
            {k === items.length - 1 && <span className="tag">top</span>}
          </div>
        )
      })}
      <div className="stack-base" />
    </div>
  )
}
