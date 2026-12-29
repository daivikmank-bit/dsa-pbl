import type { InspectorStep } from '../api/types'
import { hits } from './highlight'

// Nodes and arrows: linked lists, the circular-list queue, and open-addressing hash slots.
export default function ListView({ snap, step }: { snap: Record<string, unknown>; step?: InspectorStep }) {
  const hot = hits(step)
  if (snap.type === 'hash_table') {
    const slots = (snap.slots as { index: number; key: string | null; state: string }[]) ?? []
    const path = (snap.probe_path as number[]) ?? []
    return (
      <div>
        <p className="muted small">
          {String(snap.probing)} probing · {String(snap.size)} keys · {String(snap.capacity)} slots · load{' '}
          {String(snap.load_factor)} · {String(snap.tombstones)} deleted · longest probe {String(snap.longest_probe)}
        </p>
        {path.length > 0 && <p className="muted small">last probe path: {path.join(' → ')}</p>}
        <div className="chain">
          {slots.map((b) => (
            <span key={b.index} title={b.state}
              className={`lnode ${hot.has(String(b.index)) || path.includes(b.index) || (b.key && hot.has(b.key)) ? 'hot' : ''}`}>
              <span className="bucket">[{b.index}]</span>{' '}
              {b.state === 'empty' ? <span className="muted">∅</span> : b.state === 'deleted' ? <span className="muted">✝</span> : b.key}
            </span>
          ))}
        </div>
      </div>
    )
  }
  const nodes = (snap.nodes as { id: number; label: string }[]) ?? []
  return (
    <div className="llist">
      <span className="muted small">head</span>
      {nodes.map((n) => (
        <span key={n.id} className={`lnode ${hot.has(String(n.id)) || hot.has(n.label) ? 'hot' : ''}`}>
          {n.label}
          <span className="arrow">{snap.doubly ? '⇄' : '→'}</span>
        </span>
      ))}
      {nodes.length === 0 ? <span className="muted">empty</span> : <span className="muted small">{snap.circular ? '↺ back to head' : 'null'}</span>}
    </div>
  )
}
