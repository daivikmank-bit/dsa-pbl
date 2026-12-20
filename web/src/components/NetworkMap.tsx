import { useEffect, useMemo, useState } from 'react'
import { api, type Station, type Track } from '../api/railfix'

interface Props {
  highlight?: string[] // station codes along a path, in order
  visited?: string[] // stations a search touched
  endpoints?: string[]
  height?: number
}

let cache: Promise<{ stations: Station[]; tracks: Track[] }> | null = null
function loadNetwork() {
  cache ??= api.network().then((r) => r.result)
  return cache
}

// Offline SVG map: stations projected from lat/lon, tracks as lines.
export default function NetworkMap({ highlight = [], visited = [], endpoints = [], height = 420 }: Props) {
  const [net, setNet] = useState<{ stations: Station[]; tracks: Track[] } | null>(null)
  useEffect(() => {
    loadNetwork().then(setNet).catch(() => setNet(null))
  }, [])

  const layout = useMemo(() => {
    if (!net) return null
    const lats = net.stations.map((s) => s.lat)
    const lons = net.stations.map((s) => s.lon)
    const [minLat, maxLat] = [Math.min(...lats), Math.max(...lats)]
    const [minLon, maxLon] = [Math.min(...lons), Math.max(...lons)]
    const pad = 24
    const w = ((maxLon - minLon) / (maxLat - minLat)) * (height - 2 * pad) + 2 * pad
    const pos = new Map<string, [number, number]>()
    for (const s of net.stations) {
      pos.set(s.code, [
        pad + ((s.lon - minLon) / (maxLon - minLon)) * (w - 2 * pad),
        pad + ((maxLat - s.lat) / (maxLat - minLat)) * (height - 2 * pad),
      ])
    }
    return { w, pos }
  }, [net, height])

  if (!net || !layout) return <div className="map-placeholder muted">Loading map…</div>
  const { w, pos } = layout
  const onPath = new Set<string>()
  for (let k = 1; k < highlight.length; k++) onPath.add([highlight[k - 1], highlight[k]].sort().join('-'))
  const seen = new Set(visited)
  const ends = new Set(endpoints)

  return (
    <svg className="network-map" viewBox={`0 0 ${w} ${height}`} role="img" aria-label="Rail network map">
      {net.tracks.map((t) => {
        const [x1, y1] = pos.get(t.a)!
        const [x2, y2] = pos.get(t.b)!
        const hot = onPath.has([t.a, t.b].sort().join('-'))
        return <line key={`${t.a}-${t.b}`} x1={x1} y1={y1} x2={x2} y2={y2} className={hot ? 'track hot' : 'track'} />
      })}
      {highlight.length > 1 &&
        highlight.slice(1).map((code, k) => {
          // ride legs may skip stations: draw the path itself too
          const [x1, y1] = pos.get(highlight[k])!
          const [x2, y2] = pos.get(code)!
          return <line key={`p${k}`} x1={x1} y1={y1} x2={x2} y2={y2} className="path" />
        })}
      {net.stations.map((s) => {
        const [x, y] = pos.get(s.code)!
        const cls = ends.has(s.code) ? 'end' : highlight.includes(s.code) ? 'on' : seen.has(s.code) ? 'seen' : ''
        return (
          <g key={s.code} className={`station ${cls}`}>
            <circle cx={x} cy={y} r={ends.has(s.code) ? 6 : 4} />
            <text x={x + 7} y={y + 4}>
              {s.code}
            </text>
            <title>{`${s.name} (${s.code})`}</title>
          </g>
        )
      })}
    </svg>
  )
}
