import type { InspectorStep } from '../api/types'
import type { MapLayers } from '../components/RailMap'

/** Map layers after replaying the backend's graph-search trace up to step `upto`.
 *  Dijkstra: settle = explored, relax = edge being relaxed (and its end joins the frontier).
 *  BFS: visit = explored, discover = frontier. DFS: enter = explored. `path` ends the trace. */
export function traceLayers(steps: InspectorStep[], upto: number, finalPath: string[] = []): MapLayers & { done: boolean } {
  const explored: string[] = []
  const frontier = new Set<string>()
  let relax: [string, string] | null = null
  let path: string[] = []
  const end = Math.min(upto, steps.length - 1)
  for (let k = 0; k <= end; k++) {
    const s = steps[k]
    const node = s.node === undefined ? undefined : String(s.node)
    relax = null
    if ((s.op === 'settle' || s.op === 'visit' || s.op === 'enter') && node) {
      explored.push(node)
      frontier.delete(node)
    } else if ((s.op === 'relax' || s.op === 'discover') && node) {
      frontier.add(node)
      if (s.via !== undefined) relax = [String(s.via), node]
    } else if (s.op === 'path') {
      path = (s.nodes as string[]) ?? finalPath
    }
  }
  const done = end >= steps.length - 1
  if (done && !path.length) path = finalPath
  return { explored, frontier: [...frontier], relax, path, done }
}
