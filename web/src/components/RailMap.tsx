import * as d3 from 'd3'
import { useEffect, useMemo, useRef, useState } from 'react'
import { api, type Station, type Track } from '../api/railfix'
import { INDIA_OUTLINE, SRI_LANKA } from './indiaOutline'

export interface MapLayers {
  path?: string[]                 // selected route, station codes in order
  alternatives?: string[][]       // other candidate routes (drawn faint, dashed)
  explored?: string[]             // stations an algorithm has settled / visited
  frontier?: string[]             // discovered but not yet settled
  relax?: [string, string] | null // the edge being relaxed right now
  endpoints?: string[]
  cutOff?: string[]
  blocked?: [string, string][]
  selected?: string[]             // stations the passenger picked
}

interface Props extends MapLayers {
  height?: number
  compact?: boolean
  labels?: 'all' | 'key' | 'none'
  onStation?: (s: Station) => void
  caption?: string
}

let cache: Promise<{ stations: Station[]; tracks: Track[] }> | null = null
export function loadNetwork() {
  cache ??= api.network().then((r) => r.result)
  return cache
}

const W = 600

/** Offline rail map: Mercator fitted to a schematic India outline, D3 zoom and pan. */
export default function RailMap({
  path = [], alternatives = [], explored = [], frontier = [], relax = null, endpoints = [], cutOff = [],
  blocked = [], selected = [], height = 560, compact = false, labels = 'key', onStation, caption,
}: Props) {
  const [net, setNet] = useState<{ stations: Station[]; tracks: Track[] } | null>(null)
  const [hover, setHover] = useState<Station | null>(null)
  const [zoom, setZoom] = useState<d3.ZoomTransform>(d3.zoomIdentity)
  const svgRef = useRef<SVGSVGElement>(null)
  const zoomRef = useRef<d3.ZoomBehavior<SVGSVGElement, unknown> | null>(null)

  useEffect(() => { loadNetwork().then(setNet).catch(() => setNet(null)) }, [])

  const geo = useMemo(() => {
    const outline: GeoJSON.Feature = {
      type: 'Feature', properties: {},
      geometry: { type: 'Polygon', coordinates: [INDIA_OUTLINE] },
    }
    const projection = d3.geoMercator().fitExtent([[16, 16], [W - 16, height - 16]], outline)
    const line = d3.geoPath(projection)
    const lanka: GeoJSON.Feature = { type: 'Feature', properties: {}, geometry: { type: 'Polygon', coordinates: [SRI_LANKA] } }
    return { projection, outline: line(outline) ?? '', lanka: line(lanka) ?? '' }
  }, [height])

  useEffect(() => {
    if (!svgRef.current || compact) return
    const z = d3.zoom<SVGSVGElement, unknown>().scaleExtent([1, 6])
      .translateExtent([[0, 0], [W, height]])
      .on('zoom', (e) => setZoom(e.transform))
    zoomRef.current = z
    const sel = d3.select(svgRef.current)
    sel.call(z)
    sel.on('dblclick.zoom', null)
    return () => { sel.on('.zoom', null) }
  }, [compact, height])

  if (!net) return <div className="map-loading" style={{ height }}>Loading the network…</div>

  const pos = new Map<string, [number, number]>()
  for (const s of net.stations) pos.set(s.code, geo.projection([s.lon, s.lat]) as [number, number])
  const key = (a: string, b: string) => [a, b].sort().join('-')
  const onPath = new Set<string>()
  for (let k = 1; k < path.length; k++) onPath.add(key(path[k - 1], path[k]))
  const blockedSet = new Set(blocked.map(([a, b]) => key(a, b)))
  const exploredSet = new Set(explored)
  const frontierSet = new Set(frontier)
  const ends = new Set(endpoints)
  const cut = new Set(cutOff)
  const picked = new Set(selected)
  const k = zoom.k
  const showLabel = (code: string) =>
    labels === 'all' || (labels === 'key' && (ends.has(code) || path.includes(code) || picked.has(code) || cut.has(code) || k > 2.2))

  const polyline = (codes: string[]) => codes.map((c) => pos.get(c)).filter(Boolean).map((p) => p!.join(',')).join(' ')

  return (
    <figure className={`railmap ${compact ? 'compact' : ''}`}>
      <svg ref={svgRef} viewBox={`0 0 ${W} ${height}`} role="img"
        aria-label={caption ?? 'Rail network map: stations as dots, tracks as lines'}>
        <g transform={zoom.toString()}>
          <path d={geo.outline} className="land" />
          <path d={geo.lanka} className="land faint" />
          {net.tracks.map((t) => {
            const [x1, y1] = pos.get(t.a)!
            const [x2, y2] = pos.get(t.b)!
            const kk = key(t.a, t.b)
            const cls = blockedSet.has(kk) ? 'track blocked' : onPath.has(kk) ? 'track on' : 'track'
            return <line key={kk} x1={x1} y1={y1} x2={x2} y2={y2} className={cls} strokeWidth={1.4 / k} />
          })}
          {alternatives.map((alt, n) => (
            <polyline key={`alt${n}`} points={polyline(alt)} className="route alt" strokeWidth={2 / k} />
          ))}
          {path.length > 1 && <polyline points={polyline(path)} className="route main" strokeWidth={3.2 / k} />}
          {relax && pos.get(relax[0]) && pos.get(relax[1]) && (
            <line x1={pos.get(relax[0])![0]} y1={pos.get(relax[0])![1]} x2={pos.get(relax[1])![0]} y2={pos.get(relax[1])![1]}
              className="route relax" strokeWidth={3 / k} />
          )}
          {net.stations.map((s) => {
            const [x, y] = pos.get(s.code)!
            const cls = cut.has(s.code) ? 'cut' : ends.has(s.code) || picked.has(s.code) ? 'end'
              : path.includes(s.code) ? 'on' : frontierSet.has(s.code) ? 'frontier' : exploredSet.has(s.code) ? 'explored' : ''
            const r = (ends.has(s.code) || picked.has(s.code) ? 6 : path.includes(s.code) ? 4.6 : 3.4) / Math.sqrt(k)
            return (
              <g key={s.code} className={`stn ${cls} ${onStation ? 'clickable' : ''}`}
                onMouseEnter={() => setHover(s)} onMouseLeave={() => setHover(null)}
                onClick={() => onStation?.(s)}
                tabIndex={onStation ? 0 : -1}
                onKeyDown={(e) => { if (onStation && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); onStation(s) } }}
                role={onStation ? 'button' : undefined}
                aria-label={onStation ? `${s.name} (${s.code})` : undefined}>
                <circle cx={x} cy={y} r={r} />
                {showLabel(s.code) && <text x={x + 8 / k} y={y + 4 / k} style={{ fontSize: `${11 / k}px` }}>{s.code}</text>}
              </g>
            )
          })}
        </g>
      </svg>
      {!compact && (
        <div className="map-hud">
          {hover ? (
            <span><b className="mono">{hover.code}</b> {hover.name} · {hover.zone}{hover.platforms ? ` · ${hover.platforms} platforms` : ''}</span>
          ) : (
            <span className="muted">{net.stations.length} stations · {net.tracks.length} tracks · scroll to zoom, drag to pan</span>
          )}
          {k > 1 && <button className="btn-sm" onClick={() => svgRef.current && zoomRef.current && d3.select(svgRef.current).call(zoomRef.current.transform, d3.zoomIdentity)}>Reset view</button>}
        </div>
      )}
      {caption && <figcaption className="tiny muted">{caption}</figcaption>}
    </figure>
  )
}
