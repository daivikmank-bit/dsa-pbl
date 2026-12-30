import { useEffect, useState } from 'react'
import { benchApi, type BenchResult, type BenchRow, type ComplexityRow } from '../api/railfix'

const OURS = '#4d8dff'
const NAIVE = '#d9771f'

const fmtUs = (v: number) => (v >= 100 ? `${Math.round(v).toLocaleString('en-IN')}` : v >= 10 ? v.toFixed(1) : v.toFixed(2))
const fmtN = (n: number) => (n >= 1000 ? `${n / 1000}k` : String(n))

// Per-op time against n, both axes on a log scale: a flat line is O(1) or O(log n),
// a line climbing one decade per decade of n is O(n).
function LogChart({ rows, title }: { rows: BenchRow[]; title: string }) {
  const W = 310, H = 170, L = 44, R = 30, T = 10, B = 28
  const vals = rows.flatMap((r) => [r.op_us, r.naive_us ?? r.op_us])
  const lo = Math.floor(Math.log10(Math.min(...vals)))
  const hi = Math.max(lo + 1, Math.ceil(Math.log10(Math.max(...vals))))
  const nlo = Math.log10(rows[0].n), nhi = Math.log10(rows[rows.length - 1].n)
  const x = (n: number) => L + ((Math.log10(n) - nlo) / Math.max(1e-9, nhi - nlo)) * (W - L - R)
  const y = (v: number) => T + (1 - (Math.log10(v) - lo) / (hi - lo)) * (H - T - B)
  const line = (pick: (r: BenchRow) => number | null) =>
    rows.filter((r) => pick(r) != null).map((r) => `${x(r.n)},${y(pick(r) as number)}`).join(' ')
  const decades: number[] = []
  for (let d = lo; d <= hi; d++) decades.push(d)
  return (
    <svg viewBox={`0 0 ${W} ${H}`} width="100%" style={{ maxWidth: 420 }} role="img" aria-label={title}>
      {decades.map((d) => (
        <g key={d}>
          <line x1={L} x2={W - R} y1={y(10 ** d)} y2={y(10 ** d)} className="gridline" />
          <text x={L - 4} y={y(10 ** d) + 3} textAnchor="end" className="axis">{fmtUs(10 ** d)}</text>
        </g>
      ))}
      {rows.map((r) => (
        <text key={r.n} x={x(r.n)} y={H - 10} textAnchor="middle" className="axis">n = {fmtN(r.n)}</text>
      ))}
      <polyline points={line((r) => r.naive_us)} fill="none" stroke={NAIVE} strokeWidth={2} />
      <polyline points={line((r) => r.op_us)} fill="none" stroke={OURS} strokeWidth={2} />
      {rows.map((r) => (
        <g key={r.n}>
          {r.naive_us != null && (
            <circle cx={x(r.n)} cy={y(r.naive_us)} r={3.5} fill={NAIVE}><title>{`naive, n=${r.n}: ${fmtUs(r.naive_us)} µs`}</title></circle>
          )}
          <circle cx={x(r.n)} cy={y(r.op_us)} r={3.5} fill={OURS}><title>{`RailFix, n=${r.n}: ${fmtUs(r.op_us)} µs`}</title></circle>
        </g>
      ))}
    </svg>
  )
}

function BenchCard({ b }: { b: BenchResult['benchmarks'][number] }) {
  const g = b.growth
  const last = b.rows[b.rows.length - 1]
  const lastNaive = [...b.rows].reverse().find((r) => r.naive_us != null)
  return (
    <section className="panel bench-card">
      <h2>{b.name} <span className="mono small bigo">{b.complexity}</span></h2>
      <p className="muted small">{b.op} · naive: {b.naive}</p>
      <LogChart rows={b.rows} title={`${b.name} time per operation`} />
      <p className="small">
        1k → {fmtN(g.to)}: <b>{g.measured}×</b> slower (Big-O predicts ≈{g.expected}×)
        {g.naive_measured != null && <> · naive <b>{g.naive_measured}×</b> up to {fmtN(g.naive_to ?? 0)} (≈{g.naive_expected}×)</>}
      </p>
      {lastNaive && (
        <p className="small">
          At {fmtN(lastNaive.n)}: {fmtUs(lastNaive.op_us)} µs vs {fmtUs(lastNaive.naive_us as number)} µs,{' '}
          <b>{Math.round((lastNaive.naive_us as number) / lastNaive.op_us)}× faster</b>
          {last !== lastNaive && <> · {fmtN(last.n)}: {fmtUs(last.op_us)} µs</>}
        </p>
      )}
      {b.note && <p className="muted small">{b.note}</p>}
    </section>
  )
}

export default function Complexity() {
  const [table, setTable] = useState<ComplexityRow[]>([])
  const [bench, setBench] = useState<BenchResult | null>(null)
  const [err, setErr] = useState('')
  useEffect(() => {
    benchApi.get().then((r) => { setTable(r.result.complexity); setBench(r.result.bench) }).catch((e) => setErr(String(e.message ?? e)))
  }, [])
  return (
    <div className="screen complexity-screen">
      <div className="screen-head">
        <h1>Complexity</h1>
        <button className="no-print" onClick={() => window.print()}>Print table</button>
      </div>
      {err && <p className="error">{err}</p>}
      {bench ? (
        <>
          <p className="muted no-print">
            Measured by <code>scripts/bench.py</code> on {bench.generated} ({bench.machine}). Time per operation in µs, log
            scales. <span style={{ color: OURS }}>■ RailFix structure</span> <span style={{ color: NAIVE }}>■ naive Python list version</span>
          </p>
          <div className="bench-grid no-print">
            {bench.benchmarks.map((b) => <BenchCard key={b.id} b={b} />)}
            <section className="panel bench-card">
              <h2>Balanced build vs sorted inserts <span className="muted small">same BST, keys 0..n−1</span></h2>
              <table className="fare">
                <thead><tr><th>n</th><th>Balanced ms</th><th>height</th><th>Sorted-insert ms</th><th>height</th></tr></thead>
                <tbody>
                  {bench.sorted_inserts.map((r) => (
                    <tr key={r.n}><td>{r.n.toLocaleString('en-IN')}</td><td>{r.balanced_ms}</td><td>{r.balanced_height}</td>
                      <td>{r.bst_ms.toLocaleString('en-IN')}</td><td>{r.bst_height}</td></tr>
                  ))}
                </tbody>
              </table>
              <p className="small">Built middle key first the tree stays ⌈log₂(n+1)⌉ high; inserted in sorted order it becomes a chain, so doubling n quadruples the time (n²).</p>
            </section>
          </div>
        </>
      ) : (
        !err && <p className="muted">No benchmark results yet: run <code>python scripts/bench.py</code>.</p>
      )}
      <section className="panel print-table">
        <h2>Complexity table</h2>
        <p className="muted small">Hand-written in core/ (no heapq, bisect, collections or built-in sorting). n = items, k = items returned, L = word length, V/E = stations/tracks.</p>
        <table className="ctable">
          <thead><tr><th>Lab</th><th>Structure</th><th>Used for</th><th>Operations (time)</th><th>Space</th></tr></thead>
          <tbody>
            {table.map((r) => (
              <tr key={r.structure}>
                <td className="small">{r.lab}</td>
                <td><b>{r.structure}</b><br /><span className="mono small muted">{r.file}</span></td>
                <td>{r.used_for}</td><td className="mono small">{r.operations}</td><td className="mono small">{r.space}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </section>
    </div>
  )
}
