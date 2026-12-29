import { useEffect, useState } from 'react'
import { apiGet } from '../api/client'
import type { InspectorPayload } from '../api/types'
import { useSettings } from '../app/Settings'
import ArrayView from './ArrayView'
import GraphView from './GraphView'
import HeapView from './HeapView'
import { describe, TONE_LABEL, toneOf } from './highlight'
import ListView from './ListView'
import RecursionView from './RecursionView'
import StackView from './StackView'
import TreeView from './TreeView'

export const NAMES: Record<string, string> = {
  segment_tree: 'Segment tree', seat_matrix: 'Seat matrix', trie: 'Trie', merge_sort: 'Merge sort',
  binary_search: 'Binary search', dijkstra: 'Dijkstra', bfs: 'Breadth-first search', dfs: 'Depth-first search',
  stack: 'Stack', expression_tree: 'Expression tree', hash_table: 'Hash table', bplus_tree: 'B+ tree',
  fenwick_tree: 'Fenwick tree', min_heap: 'Min-heap', max_heap: 'Max-heap', queue: 'Linked queue',
  backtracking: 'Backtracking', circular_queue: 'Circular queue', deque: 'Deque', linked_list: 'Linked list',
  interval_tree: 'Interval tree', nary_tree: 'N-ary tree', avl_tree: 'AVL tree', bst: 'Binary search tree',
}

const SPEEDS = [0.5, 1, 2, 4]

export function StructureView({ p, upto }: { p: InspectorPayload; upto: number }) {
  const snap = p.snapshot ?? {}
  const step = upto >= 0 ? p.steps[upto] : undefined
  const type = snap.type as string
  if (type === 'recursion' || p.structure === 'backtracking') return <RecursionView steps={p.steps} upto={upto} snap={snap} />
  if (type === 'graph_search') return <GraphView snap={snap} steps={p.steps} upto={upto < 0 ? p.steps.length - 1 : upto} />
  if (type === 'stack') return <StackView snap={snap} step={step} />
  if (type === 'heap') return <HeapView snap={snap} step={step} />
  if (type === 'tree') return <TreeView snap={snap} step={step} />
  if (type === 'list' || type === 'hash_table') return <ListView snap={snap} step={step} />
  return <ArrayView snap={snap} step={step} />
}

/** Replays the steps the backend traced. -1 means "final state" (the snapshot as returned). */
export function usePlayer(n: number) {
  const [upto, setUpto] = useState(-1)
  const [playing, setPlaying] = useState(false)
  const [speed, setSpeed] = useState(1)
  useEffect(() => {
    if (!playing) return
    const id = window.setInterval(() => {
      setUpto((u) => {
        if (u + 1 >= n) {
          setPlaying(false)
          return n - 1
        }
        return u + 1
      })
    }, 480 / speed)
    return () => window.clearInterval(id)
  }, [playing, n, speed])
  return {
    upto, playing, speed, setSpeed,
    play: () => { if (upto < 0 || upto >= n - 1) setUpto(0); setPlaying(true) },
    pause: () => setPlaying(false),
    next: () => { setPlaying(false); setUpto((u) => Math.min(n - 1, u + 1)) },
    prev: () => { setPlaying(false); setUpto((u) => Math.max(0, u - 1)) },
    reset: () => { setPlaying(false); setUpto(-1) },
    seek: (k: number) => { setPlaying(false); setUpto(k) },
  }
}

export function PlayerBar({ n, pl }: { n: number; pl: ReturnType<typeof usePlayer> }) {
  if (n === 0) return null
  return (
    <div className="player" role="group" aria-label="Step playback">
      <button className="btn-sm" onClick={pl.prev} disabled={pl.upto <= 0} aria-label="Previous step">◀</button>
      {pl.playing
        ? <button className="btn-sm" onClick={pl.pause} aria-label="Pause">❚❚</button>
        : <button className="btn-sm" onClick={pl.play} aria-label="Play">▶</button>}
      <button className="btn-sm" onClick={pl.next} disabled={pl.upto >= n - 1} aria-label="Next step">▶|</button>
      <button className="btn-sm" onClick={pl.reset} aria-label="Reset to final state">↺</button>
      <input type="range" min={-1} max={n - 1} value={pl.upto} onChange={(e) => pl.seek(Number(e.target.value))}
        aria-label="Step" className="scrub" />
      <select value={pl.speed} onChange={(e) => pl.setSpeed(Number(e.target.value))} aria-label="Playback speed" className="speed">
        {SPEEDS.map((s) => <option key={s} value={s}>{s}×</option>)}
      </select>
      <span className="num tiny muted">{pl.upto < 0 ? `${n} steps` : `${pl.upto + 1}/${n}`}</span>
    </div>
  )
}

interface SpaceRow { structure: string; space: string; ids: string[] }

// time/space complexity per structure, from the backend's complexity table (fetched once)
let spaceTable: Promise<SpaceRow[]> | null = null
function useSpaceOf(structure: string) {
  const [rows, setRows] = useState<SpaceRow[]>([])
  useEffect(() => {
    spaceTable ??= apiGet<{ complexity: SpaceRow[] }>('/bench').then((r) => r.result.complexity).catch(() => [])
    let live = true
    spaceTable.then((t) => { if (live) setRows(t) })
    return () => { live = false }
  }, [])
  return rows.find((r) => r.ids.includes(structure))
}

export default function StructureCard({ p }: { p: InspectorPayload }) {
  const n = p.steps.length
  const pl = usePlayer(n)
  const { reducedMotion } = useSettings()
  // a short trace replays itself as it arrives, so a keystroke visibly walks the trie
  useEffect(() => {
    if (n > 0 && n <= 40 && !reducedMotion) { pl.setSpeed(2); pl.play() }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps
  const step = pl.upto >= 0 ? p.steps[pl.upto] : undefined
  const tone = toneOf(step?.op)
  const row = useSpaceOf(p.structure)
  const counters = Object.entries(p.counters ?? {}).filter(([, v]) => v)
  return (
    <section className="icard" data-tone={tone}>
      <header className="icard-head">
        <h3>{NAMES[p.structure] ?? p.structure}</h3>
        <span className="op">{p.operation}</span>
      </header>
      <div className="icard-meta">
        {p.complexity && <span className="chip-mono" title="time for this operation">T {p.complexity}</span>}
        {row && <span className="chip-mono" title="space of the structure">S {row.space}</span>}
        {counters.map(([k, v]) => <span key={k} className="chip-mono count">{v.toLocaleString()} {k.replace(/_/g, ' ')}</span>)}
      </div>
      <PlayerBar n={n} pl={pl} />
      {step && (
        <p className={`step-line tone-${tone}`}>
          <span className="tone-dot" aria-hidden /> <span className="tiny upper">{TONE_LABEL[tone]}</span> {describe(step)}
        </p>
      )}
      <div className="icard-body">
        <StructureView p={p} upto={pl.upto} />
      </div>
    </section>
  )
}
