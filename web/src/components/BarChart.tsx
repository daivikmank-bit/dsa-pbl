// Small grouped bar chart in SVG (no chart library needed offline).
export interface Series {
  name: string
  color: string
  values: number[]
}

interface Props {
  labels: string[]
  series: Series[]
  height?: number
  format?: (v: number) => string
  title: string
}

export default function BarChart({ labels, series, height = 200, format = (v) => String(v), title }: Props) {
  const max = Math.max(1, ...series.flatMap((s) => s.values))
  const groupW = Math.max(36, 26 * series.length + 12)
  const left = 44
  const W = left + labels.length * groupW + 8
  const plotH = height - 36
  const ticks = [0, 0.5, 1].map((f) => Math.round(max * f))
  return (
    <figure className="chart">
      <figcaption>{title}</figcaption>
      <div className="legend">
        {series.map((s) => (
          <span key={s.name}><i style={{ background: s.color }} /> {s.name}</span>
        ))}
      </div>
      <svg viewBox={`0 0 ${W} ${height}`} width="100%" style={{ maxWidth: W * 1.6 }} role="img" aria-label={title}>
        {ticks.map((t) => {
          const y = 8 + plotH - (t / max) * plotH
          return (
            <g key={t}>
              <line x1={left} x2={W} y1={y} y2={y} className="gridline" />
              <text x={left - 4} y={y + 3} textAnchor="end" className="axis">{format(t)}</text>
            </g>
          )
        })}
        {labels.map((label, g) => (
          <g key={label} transform={`translate(${left + g * groupW + 6}, 0)`}>
            {series.map((s, k) => {
              const v = s.values[g] ?? 0
              const h = (v / max) * plotH
              return (
                <rect key={s.name} x={k * 24} y={8 + plotH - h} width={20} height={Math.max(0, h)} fill={s.color} rx={2}>
                  <title>{`${s.name}, ${label}: ${format(v)}`}</title>
                </rect>
              )
            })}
            <text x={(series.length * 24) / 2 - 2} y={height - 12} textAnchor="middle" className="axis">{label}</text>
          </g>
        ))}
      </svg>
    </figure>
  )
}
