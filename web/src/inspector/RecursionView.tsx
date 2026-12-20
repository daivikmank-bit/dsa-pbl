import type { InspectorStep } from '../api/types'
import { describe } from './highlight'

// Call stack over time: each step at its depth; backtracks in red, prunes in amber.
export default function RecursionView({ steps, upto, snap }: { steps: InspectorStep[]; upto: number; snap: Record<string, unknown> }) {
  const shown = steps.slice(0, upto + 1).filter((s) => s.depth !== undefined || s.op === 'try_window' || s.op === 'prune_window')
  const summary = [snap.coach && `coach ${snap.coach}`, snap.scope && `${String(snap.scope).replace('_', ' ')}`,
    snap.calls !== undefined && `${snap.calls} calls`, snap.result as string].filter(Boolean)
  return (
    <div>
      {summary.length > 0 && <p className="muted small">{summary.join(' · ')}</p>}
      <div className="recursion">
        {shown.slice(-40).map((s, k) => (
          <div key={k} className={`frame op-${s.op}`} style={{ marginLeft: Number(s.depth ?? 0) * 14 }}>
            {describe(s)}
          </div>
        ))}
        {shown.length === 0 && <span className="muted">Press Play to replay the search.</span>}
      </div>
    </div>
  )
}
