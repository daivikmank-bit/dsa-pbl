// Original side-profile illustration of a semi-high-speed electric train set: aerodynamic
// driving car, pearl body, rail-blue window band, saffron waist stripe. Drawn in code so the
// demo runs offline with no image licence questions.
export default function TrainArt({ cars = 4, className }: { cars?: number; className?: string }) {
  const CAR = 300
  const NOSE = 170
  const W = NOSE + cars * CAR + 20
  const H = 120
  const top = 22
  const bottom = 92
  return (
    <svg viewBox={`0 0 ${W} ${H}`} className={className} role="img" aria-label="Illustration of an electric train set">
      <defs>
        <linearGradient id="ta-body" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#ffffff" />
          <stop offset="0.7" stopColor="#e6ebf2" />
          <stop offset="1" stopColor="#c5ceda" />
        </linearGradient>
        <linearGradient id="ta-glass" x1="0" y1="0" x2="0" y2="1">
          <stop offset="0" stopColor="#1f3f73" />
          <stop offset="1" stopColor="#0a1f3d" />
        </linearGradient>
      </defs>
      {/* trailing cars, drawn from the back so the nose overlaps */}
      {Array.from({ length: cars }, (_, k) => {
        const x = NOSE + k * CAR
        return (
          <g key={k}>
            <rect x={x} y={top} width={CAR - 6} height={bottom - top} rx="7" fill="url(#ta-body)" stroke="#9aa9bf" strokeWidth="1" />
            <rect x={x + 8} y={top + 14} width={CAR - 22} height="20" rx="3" fill="url(#ta-glass)" />
            {Array.from({ length: 9 }, (_, w) => (
              <rect key={w} x={x + 14 + w * 31} y={top + 17} width="24" height="14" rx="2" fill="#2c5592" opacity="0.85" />
            ))}
            <rect x={x} y={top + 44} width={CAR - 6} height="5" fill="#ff9933" />
            <rect x={x} y={top + 51} width={CAR - 6} height="2" fill="#1748a6" />
            <rect x={x + CAR / 2 - 16} y={top + 8} width="26" height={bottom - top - 14} rx="2" fill="none" stroke="#9aa9bf" />
            <text x={x + 20} y={bottom - 10} fontFamily="JetBrains Mono Variable, monospace" fontSize="10" fill="#5d6d85">C{k + 1}</text>
            {[x + 44, x + CAR - 70].map((bx) => (
              <g key={bx}>
                <rect x={bx - 26} y={bottom} width="52" height="8" rx="2" fill="#33445e" />
                <circle cx={bx - 14} cy={bottom + 12} r="8" fill="#1b2a40" stroke="#5d6d85" />
                <circle cx={bx + 14} cy={bottom + 12} r="8" fill="#1b2a40" stroke="#5d6d85" />
              </g>
            ))}
            {k === 1 && <path d={`M${x + 120} ${top} l14 -14 h26 l-10 14`} fill="none" stroke="#5d6d85" strokeWidth="2" />}
          </g>
        )
      })}
      {/* driving car with the aerodynamic nose */}
      <g>
        <path d={`M${NOSE + 4} ${top} H70 C38 ${top} 18 ${top + 22} 8 ${bottom - 18} C4 ${bottom - 6} 10 ${bottom} 22 ${bottom} H${NOSE + 4} Z`}
          fill="url(#ta-body)" stroke="#9aa9bf" strokeWidth="1" />
        <path d={`M${NOSE} ${top + 14} H78 C58 ${top + 14} 40 ${top + 24} 30 ${top + 36} H${NOSE} Z`} fill="url(#ta-glass)" />
        <path d={`M${NOSE + 4} ${top + 44} H24 C20 ${top + 48} 18 ${top + 50} 17 ${top + 52} H${NOSE + 4} Z`} fill="#ff9933" />
        <rect x="16" y={top + 54} width={NOSE - 12} height="2" fill="#1748a6" />
        <ellipse cx="22" cy={bottom - 12} rx="6" ry="3" fill="#ffe7c2" />
        <rect x={NOSE - 60} y={top + 8} width="26" height={bottom - top - 14} rx="2" fill="none" stroke="#9aa9bf" />
        <rect x="70" y={bottom} width="52" height="8" rx="2" fill="#33445e" />
        <circle cx="82" cy={bottom + 12} r="8" fill="#1b2a40" stroke="#5d6d85" />
        <circle cx="110" cy={bottom + 12} r="8" fill="#1b2a40" stroke="#5d6d85" />
      </g>
    </svg>
  )
}
