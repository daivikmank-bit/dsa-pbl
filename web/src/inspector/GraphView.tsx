import type { InspectorStep } from '../api/types'
import RailMap from '../components/RailMap'
import { traceLayers } from './graphTrace'

// Graph search replayed on the map: explored (blue), frontier (amber), the edge being
// relaxed (amber line), and the final path (saffron) once the trace reaches it.
export default function GraphView({ snap, steps, upto }: { snap: Record<string, unknown>; steps: InspectorStep[]; upto: number }) {
  const cut = (snap.cut_off as string[]) ?? []
  const L = traceLayers(steps, upto, (snap.path as string[]) ?? [])
  return (
    <div>
      <p className="tiny muted">
        {L.explored?.length ?? 0} settled · {L.frontier?.length ?? 0} on the frontier
        {L.done && L.path?.length ? ` · path ${L.path.join(' → ')}` : ''}
        {cut.length ? ` · cut off: ${cut.join(', ')}` : ''}
      </p>
      <RailMap compact height={300} labels="key" {...L} cutOff={cut}
        endpoints={L.path && L.path.length ? [L.path[0], L.path[L.path.length - 1]] : []} />
    </div>
  )
}
