import { useEffect, useState } from 'react'
import type { InspectorPayload } from '../api/types'
import ArrayView from './ArrayView'
import GraphView from './GraphView'
import HeapView from './HeapView'
import { describe } from './highlight'
import ListView from './ListView'
import RecursionView from './RecursionView'
import StackView from './StackView'
import TreeView from './TreeView'

const NAMES: Record<string, string> = {
  segment_tree: 'Segment tree', seat_matrix: 'Seat matrix', trie: 'Trie', merge_sort: 'Merge sort',
  binary_search: 'Binary search', dijkstra: 'Dijkstra', bfs: 'Breadth-first search', dfs: 'Depth-first search',
  stack: 'Stack', expression_tree: 'Expression tree', hash_table: 'Hash table', bplus_tree: 'B+ tree',
  fenwick_tree: 'Fenwick tree', min_heap: 'Min-heap', max_heap: 'Max-heap', queue: 'Queue',
  backtracking: 'Backtracking', circular_queue: 'Circular queue', deque: 'Deque', linked_list: 'Linked list',
  interval_tree: 'Interval tree', nary_tree: 'N-ary tree', avl_tree: 'AVL tree', bst: 'Binary search tree',
}

function View({ p, upto }: { p: InspectorPayload; upto: number }) {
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

export default function StructureCard({ p }: { p: InspectorPayload }) {
  const [upto, setUpto] = useState(-1) // -1 = final state
  const [playing, setPlaying] = useState(false)
  const n = p.steps.length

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
    }, 450)
    return () => window.clearInterval(id)
  }, [playing, n])

  const counters = Object.entries(p.counters ?? {})
  return (
    <section className="inspector-card">
      <header>
        <h3>{NAMES[p.structure] ?? p.structure}</h3>
        <span className="complexity">{p.complexity}</span>
      </header>
      <p className="op">
        {p.operation}
        {counters.length > 0 && (
          <span className="muted"> · {counters.map(([k, v]) => `${v} ${k.replace('_', ' ')}`).join(', ')}</span>
        )}
      </p>
      {n > 0 && (
        <div className="player">
          <button onClick={() => { setPlaying(false); setUpto((u) => Math.min(n - 1, u + 1)) }} disabled={upto >= n - 1}>
            Step
          </button>
          <button onClick={() => { if (upto >= n - 1) setUpto(-1); setPlaying(!playing) }}>{playing ? 'Pause' : 'Play'}</button>
          <button onClick={() => { setPlaying(false); setUpto(-1) }}>Reset</button>
          <span className="muted small">{upto < 0 ? `${n} steps` : `step ${upto + 1}/${n}`}</span>
        </div>
      )}
      {upto >= 0 && <p className="step-line mono small">{describe(p.steps[upto])}</p>}
      <View p={p} upto={upto} />
    </section>
  )
}
