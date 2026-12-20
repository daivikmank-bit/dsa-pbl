import type { InspectorStep } from '../api/types'
import { hits } from './highlight'

// Nodes and arrows: linked lists, queues, hash-table chains.
export default function ListView({ snap, step }: { snap: Record<string, unknown>; step?: InspectorStep }) {
  const hot = hits(step)
  if (snap.type === 'hash_table') {
    const buckets = snap.buckets as { index: number; chain: string[] }[]
    return (
      <div>
        <p className="muted small">
          {String(snap.size)} keys · {String(snap.capacity)} buckets · load {String(snap.load_factor)} · longest chain{' '}
          {String(snap.longest_chain)}
        </p>
        {buckets.map((b) => (
          <div key={b.index} className={`chain ${hot.has(String(b.index)) ? 'hot' : ''}`}>
            <span className="bucket">[{b.index}]</span>
            {b.chain.length === 0 ? <span className="muted">∅</span> : b.chain.map((k, n) => (
              <span key={n} className={`lnode ${hot.has(k) ? 'hot' : ''}`}>{k}</span>
            ))}
          </div>
        ))}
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
      {nodes.length === 0 ? <span className="muted">empty</span> : <span className="muted small">null</span>}
    </div>
  )
}
