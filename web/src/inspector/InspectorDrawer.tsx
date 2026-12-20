import { useEffect, useRef, useState } from 'react'
import { useSettings } from '../app/Settings'
import { TONE_LABEL, type Tone } from './highlight'
import { useInspector, type Explain } from './InspectorContext'
import StructureCard from './StructureCard'

const TONES: Tone[] = ['inspect', 'compare', 'success', 'reject', 'struct']

function Legend() {
  return (
    <div className="legend-row" aria-label="Colour key">
      {TONES.map((t) => (
        <span key={t} className={`legend tone-${t}`}><i />{TONE_LABEL[t]}</span>
      ))}
    </div>
  )
}

/** "How it's solved": the plain-language explanation that goes with a story step. */
function ExplainCard({ e }: { e: Explain }) {
  return (
    <section className="xcard" aria-label="How it's solved">
      <header>
        <span className="tiny upper">How it's solved</span>
        {e.chapter && <h3>{e.chapter}</h3>}
      </header>
      <p className="xshort">{e.short ?? e.fix}</p>
      <div className="xchips">
        {e.structures.map((s) => (
          <span key={s.name} className="xchip" title={s.why}><b>{s.name}</b><span className="mono">{s.complexity}</span></span>
        ))}
      </div>
      <details className="xmore">
        <summary>More</summary>
        <p><span className="xlabel bad">Simple system</span>{e.problem}</p>
        <p><span className="xlabel good">RailFix</span>{e.fix}</p>
        <table className="xtable">
          <thead><tr><th>Structure</th><th>Job here</th><th>Time</th></tr></thead>
          <tbody>
            {e.structures.map((s) => (
              <tr key={s.name}><td><b>{s.name}</b></td><td>{s.why}</td><td className="mono">{s.complexity}</td></tr>
            ))}
          </tbody>
        </table>
      </details>
    </section>
  )
}

/** The DS Inspector: docked on the right, resizable, collapsible, with a fullscreen view. */
export default function InspectorDrawer() {
  const { dev } = useSettings()
  const { open, setOpen, fullscreen, setFullscreen, width, setWidth, history, current, select } = useInspector()
  const [showHistory, setShowHistory] = useState(false)
  const drag = useRef<number | null>(null)

  useEffect(() => {
    const move = (e: PointerEvent) => {
      if (drag.current === null) return
      setWidth(Math.min(Math.max(320, window.innerWidth - e.clientX), Math.round(window.innerWidth * 0.7)))
    }
    const up = () => { drag.current = null; document.body.classList.remove('resizing') }
    window.addEventListener('pointermove', move)
    window.addEventListener('pointerup', up)
    return () => { window.removeEventListener('pointermove', move); window.removeEventListener('pointerup', up) }
  }, [setWidth])

  useEffect(() => {
    const key = (e: KeyboardEvent) => { if (e.key === 'Escape') setFullscreen(false) }
    window.addEventListener('keydown', key)
    return () => window.removeEventListener('keydown', key)
  }, [setFullscreen])

  if (!dev) return null

  if (!open) {
    return (
      <aside className="dock dock-closed" data-theme="ops" aria-label="DS Inspector (collapsed)">
        <button className="dock-rail" onClick={() => setOpen(true)} aria-label="Open the DS Inspector">
          <span>DS INSPECTOR</span>
          {current && <span className="num tiny">{current.payloads.length}</span>}
        </button>
      </aside>
    )
  }

  return (
    <aside className={`dock ${fullscreen ? 'dock-full' : ''}`} data-theme="ops" aria-label="DS Inspector" style={fullscreen ? undefined : { width }}>
      {!fullscreen && (
        <div
          className="dock-handle"
          role="separator"
          aria-orientation="vertical"
          aria-label="Resize the inspector"
          tabIndex={0}
          onPointerDown={(e) => { drag.current = e.clientX; document.body.classList.add('resizing') }}
          onKeyDown={(e) => {
            if (e.key === 'ArrowLeft') setWidth(Math.min(width + 24, window.innerWidth * 0.7))
            if (e.key === 'ArrowRight') setWidth(Math.max(width - 24, 320))
          }}
        />
      )}
      <header className="dock-head">
        <div>
          <div className="dock-title">DS Inspector</div>
          <div className="tiny muted">{current ? `${current.at} · ${current.title}` : 'Waiting for the first operation'}</div>
        </div>
        <div className="dock-actions">
          <button className="btn-sm btn-ghost" aria-pressed={showHistory} onClick={() => setShowHistory(!showHistory)}>
            History <span className="num">{history.length}</span>
          </button>
          <button className="btn-sm btn-ghost" onClick={() => setFullscreen(!fullscreen)} aria-label={fullscreen ? 'Exit fullscreen' : 'Fullscreen'}>
            {fullscreen ? '⤡' : '⤢'}
          </button>
          {!fullscreen && <button className="btn-sm btn-ghost" onClick={() => setOpen(false)} aria-label="Collapse the inspector">⟩</button>}
        </div>
      </header>
      <Legend />
      {showHistory && (
        <ol className="dock-history">
          {history.map((h) => (
            <li key={h.id}>
              <button className={current?.id === h.id ? 'on' : ''} onClick={() => select(h.id)}>
                <span className="num tiny muted">{h.at}</span> {h.title}
              </button>
            </li>
          ))}
          {history.length === 0 && <li className="muted small">Nothing yet.</li>}
        </ol>
      )}
      <div className={`dock-body ${fullscreen ? 'grid' : ''}`}>
        {!current && (
          <div className="dock-empty">
            <p>Every action in RailFix returns the data structure behind it: its real snapshot, the steps it took and the counts.</p>
            <p className="muted small">Search for a station to start.</p>
          </div>
        )}
        {current?.explain && <ExplainCard e={current.explain} />}
        {current?.payloads.map((p, k) => (
          <StructureCard key={`${current.id}-${k}-${p.structure}`} p={p} />
        ))}
      </div>
    </aside>
  )
}
