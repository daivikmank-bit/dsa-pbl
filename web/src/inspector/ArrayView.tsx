import type { InspectorStep } from '../api/types'
import { hits } from './highlight'

type Snap = Record<string, unknown>

// Boxes in a row or grid: arrays, bit arrays, seat matrix, ring buffer, deque, Fenwick cells.
export default function ArrayView({ snap, step }: { snap: Snap; step?: InspectorStep }) {
  const hot = hits(step)
  const type = snap.type as string

  if (type === 'bits') {
    const bits = String(snap.bits ?? '')
    return (
      <div className="cells">
        {bits.split('').map((b, k) => (
          <span key={k} className={`cell ${b === '1' ? 'on' : ''} ${hot.has(String(k)) ? 'hot' : ''}`}>
            {b}
          </span>
        ))}
      </div>
    )
  }

  if (type === 'ring') {
    const window = (snap.window as { slot: number; value: string | null }[] | undefined) ??
      ((snap.slots as (string | null)[]) ?? []).map((value, slot) => ({ slot, value }))
    return (
      <div>
        <p className="muted small">
          capacity {String(snap.capacity)} · size {String(snap.size)} · head {String(snap.head)} · tail{' '}
          {String(snap.tail)}
        </p>
        <div className="cells">
          {window.map((c) => (
            <span
              key={c.slot}
              className={`cell ${c.value != null ? 'on' : ''} ${c.slot === snap.head ? 'head' : ''} ${hot.has(String(c.slot)) ? 'hot' : ''}`}
              title={`slot ${c.slot}`}
            >
              {c.value ?? '·'}
            </span>
          ))}
        </div>
      </div>
    )
  }

  if (type === 'fenwick') {
    const cells = snap.cells as { index: number; covers: [number, number]; sum: number; label: string }[]
    const nodes = new Set<string>()
    const n = step?.nodes as number[] | undefined
    n?.forEach((k) => nodes.add(String(k - 1)))
    const nonzero = cells.filter((c) => c.sum !== 0 || nodes.has(String(c.index)))
    return (
      <div>
        <p className="muted small">tree[k] holds the sum of positions covers[0]..covers[1]; showing non-zero cells</p>
        <div className="cells wrap">
          {nonzero.slice(0, 80).map((c) => (
            <span key={c.index} className={`cell wide ${nodes.has(String(c.index)) ? 'hot' : ''}`} title={`covers ${c.covers[0]}–${c.covers[1]}`}>
              <small>
                {c.covers[0]}–{c.covers[1]}
              </small>
              {c.sum}
            </span>
          ))}
        </div>
      </div>
    )
  }

  if (type === 'grid') {
    const labels = (snap.row_labels as string[] | null) ?? []
    if (snap.bits) {
      const rows = snap.bits as { berth: number; bits: string }[]
      return (
        <div>
          <p className="muted small">
            {String(snap.rows)} coaches × {String(snap.cols)} berths; row {labels[snap.focus_row as number]}: one bit per
            segment
          </p>
          <div className="bitgrid">
            {rows.map((r) => (
              <div key={r.berth} className="bitrow">
                <span className="muted">{r.berth}</span>
                {r.bits.split('').map((b, k) => (
                  <i key={k} className={b === '1' ? 'on' : ''} />
                ))}
              </div>
            ))}
          </div>
        </div>
      )
    }
    const cells = snap.cells as unknown[][]
    return (
      <table className="grid-table">
        <tbody>
          {cells.slice(0, 20).map((row, r) => (
            <tr key={r}>
              {labels[r] && <th>{labels[r]}</th>}
              {row.slice(0, 20).map((v, c) => (
                <td key={c}>{v === null ? '·' : String(v)}</td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    )
  }

  // plain array / deque
  const items = ((snap.cells ?? snap.items ?? []) as unknown[]).map(String)
  const found = snap.found as number | undefined
  const lo = step?.lo as number | undefined
  const hi = step?.hi as number | undefined
  const mid = step?.mid as number | undefined
  return (
    <div className="cells wrap">
      {items.map((v, k) => (
        <span
          key={k}
          className={`cell wide ${k === found ? 'on' : ''} ${k === mid ? 'hot' : ''} ${lo !== undefined && hi !== undefined && k >= lo && k <= hi ? 'range' : ''}`}
        >
          <small>{k}</small>
          {v}
        </span>
      ))}
      {items.length === 0 && <span className="muted">empty</span>}
    </div>
  )
}
