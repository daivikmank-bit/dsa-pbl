import type { InspectorStep } from '../api/types'
import TreeView from './TreeView'

// Heap as a tree and as its array, side by side; swapped slots light up.
export default function HeapView({ snap, step }: { snap: Record<string, unknown>; step?: InspectorStep }) {
  const arr = ((snap.array as unknown[]) ?? []).map((v) => (Array.isArray(v) ? v.join(',') : String(v)))
  const build = (k: number): Record<string, unknown> | null =>
    k < arr.length ? { id: String(k), label: arr[k], children: [build(2 * k + 1), build(2 * k + 2)].filter(Boolean) } : null
  const hot = new Set([step?.i, step?.j, step?.index].filter((x) => x !== undefined).map(String))
  return (
    <div>
      <p className="muted small">
        {snap.kind === 'max' ? 'max' : 'min'}-heap · {arr.length} shown{snap.truncated ? ' (first 31)' : ''} · parent of k is (k−1)/2
      </p>
      {arr.length <= 31 && arr.length > 0 && <TreeView snap={{ kind: 'heap', root: build(0) }} step={step ? { op: step.op, node: [...hot] } : undefined} />}
      <div className="cells wrap">
        {arr.map((v, k) => (
          <span key={k} className={`cell wide ${hot.has(String(k)) ? 'hot' : ''} ${k === 0 ? 'on' : ''}`}>
            <small>{k}</small>
            {v}
          </span>
        ))}
        {arr.length === 0 && <span className="muted">empty heap</span>}
      </div>
    </div>
  )
}
