import { useLayoutEffect, useRef } from 'react'
import type { InspectorStep } from '../api/types'
import { hits } from './highlight'
import { layoutTree, type TNode } from './treeLayout'

type Raw = Record<string, unknown> | null

// Turn any tree snapshot from the API into a common shape.
function convert(raw: Raw, kind: string): TNode | null {
  if (!raw) return null
  const kids = ((raw.children as Raw[]) ?? []).map((c) => convert(c, kind)).filter(Boolean) as TNode[]
  const id = String(raw.id ?? raw.label)
  switch (kind) {
    case 'bplus':
      return { id, label: (raw.keys as unknown[]).map(String).join(' | ') || '∅', children: kids, flags: raw.leaf ? ['leaf'] : [] }
    case 'segment':
      return { id, label: String(raw.label), sub: `max ${raw.max}${raw.lazy ? ` +${raw.lazy}` : ''}`, children: kids }
    case 'avl':
      return { id: String(raw.label), label: String(raw.label), sub: `bal ${raw.balance}`, children: kids }
    case 'bst':
      return { id: String(raw.label), label: String(raw.label), children: kids }
    case 'expression':
      return { id, label: String(raw.label), sub: raw.value == null ? undefined : String(Math.round(Number(raw.value) * 100) / 100), children: kids }
    case 'trie':
      return { id, label: String(raw.label), children: kids, flags: raw.terminal ? ['end'] : [] }
    case 'nary':
      return { id, label: String(raw.label), sub: `${raw.count}`, children: kids }
    case 'interval':
      return { id, label: String(raw.label), sub: `max ${raw.max_hi}`, children: kids }
    default:
      return { id, label: String(raw.label ?? raw.id), children: kids }
  }
}

export default function TreeView({ snap, step }: { snap: Record<string, unknown>; step?: InspectorStep }) {
  const kind = String(snap.kind ?? '')
  const root = convert(snap.root as Raw, kind)
  const box = useRef<HTMLDivElement>(null)
  const rootX = useRef(0)
  // wide trees open centred on the root rather than on the leftmost leaves
  useLayoutEffect(() => {
    const el = box.current
    if (el && el.scrollWidth > el.clientWidth) el.scrollLeft = rootX.current - el.clientWidth / 2
  }, [snap])
  if (!root) return <p className="muted">empty tree</p>
  const { placed, width, depth } = layoutTree(root)
  const hot = hits(step)
  const path = new Set(((snap.path as unknown[]) ?? []).map(String))
  // Space columns by the longest (truncated) label so neighbours never overlap.
  let longest = 0
  for (const p of placed) longest = Math.max(longest, Math.min(14, p.node.label.length))
  const dx = Math.max(kind === 'bplus' ? 70 : kind === 'nary' ? 90 : 46, longest * 7 + 18)
  const dy = 58
  const W = width * dx + 20
  rootX.current = placed[0].x * dx + 10 + dx / 2
  const H = (depth + 1) * dy + 10
  const info = [
    snap.height !== undefined && `height ${snap.height}`,
    snap.size !== undefined && `${snap.size} keys`,
    snap.order !== undefined && `order ${snap.order}`,
    snap.infix && `${snap.infix}`,
  ].filter(Boolean)
  return (
    <div>
      {info.length > 0 && <p className="muted small">{info.join(' · ')}</p>}
      {Array.isArray(snap.postfix) && <p className="small mono">postfix: {(snap.postfix as string[]).join(' ')}</p>}
      <div className="tree-scroll" ref={box}>
        <svg width={W} height={H} className="tree">
          {placed.map(
            (p) =>
              p.parent && (
                <line key={`e${p.node.id}-${p.x}`} x1={p.parent.x * dx + 10 + dx / 2} y1={p.parent.y * dy + 22}
                  x2={p.x * dx + 10 + dx / 2} y2={p.y * dy + 8} className="edge" />
              ),
          )}
          {placed.map((p) => {
            const isHot = hot.has(p.node.id) || hot.has(p.node.label)
            const onPath = path.has(p.node.id)
            const w = Math.max(28, Math.min(dx - 6, p.node.label.length * 7 + 12))
            return (
              <g key={`n${p.node.id}-${p.x}`} transform={`translate(${p.x * dx + 10 + dx / 2}, ${p.y * dy + 16})`}
                className={`tnode ${isHot ? 'hot' : ''} ${onPath ? 'path' : ''} ${p.node.flags?.join(' ') ?? ''}`}>
                <rect x={-w / 2} y={-11} width={w} height={22} rx={kind === 'bplus' ? 3 : 11} />
                <text textAnchor="middle" y={4}>{p.node.label.length > 14 ? p.node.label.slice(0, 13) + '…' : p.node.label}</text>
                {p.node.sub && <text textAnchor="middle" y={22} className="sub">{p.node.sub}</text>}
                <title>{p.node.label}</title>
              </g>
            )
          })}
        </svg>
      </div>
      {Array.isArray(snap.leaves) && (
        <p className="small mono">leaves: [{(snap.leaves as number[]).join(', ')}]</p>
      )}
    </div>
  )
}
