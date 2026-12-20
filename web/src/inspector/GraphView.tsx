import type { InspectorStep } from '../api/types'
import NetworkMap from '../components/NetworkMap'

const VISIT_OPS = ['settle', 'visit', 'enter']

// Search on the map: visited stations grow as you step; the final path is drawn at the end.
export default function GraphView({ snap, steps, upto }: { snap: Record<string, unknown>; steps: InspectorStep[]; upto: number }) {
  const visited = steps.slice(0, upto + 1).filter((s) => VISIT_OPS.includes(s.op)).map((s) => String(s.node))
  const done = upto >= steps.length - 1
  const path = done ? ((snap.path as string[]) ?? []) : []
  const cut = (snap.cut_off as string[]) ?? []
  return (
    <div>
      <p className="muted small">
        {visited.length} stations reached{done && path.length ? ` · path ${path.join(' → ')}` : ''}
        {cut.length ? ` · cut off: ${cut.join(', ')}` : ''}
      </p>
      <NetworkMap highlight={path} visited={visited} endpoints={cut.length ? cut : path.length ? [path[0], path[path.length - 1]] : []} height={260} />
    </div>
  )
}
