import { AnimatePresence, motion } from 'framer-motion'
import { useEffect, useId, useRef, useState } from 'react'
import { api, type Suggestion } from '../api/railfix'
import type { InspectorPayload, InspectorStep } from '../api/types'
import { useSettings } from '../app/Settings'
import { useInspector } from '../inspector/InspectorContext'

interface Props {
  label: string
  value: Suggestion | null
  onChange: (s: Suggestion | null) => void
  autoFocus?: boolean
}

/** The trie walk the backend traced for the last keystroke: one chip per node followed. */
function TrieTrail({ p }: { p: InspectorPayload }) {
  // the backend traces the walk twice (count, then collect); show the first pass and its outcome
  const steps: InspectorStep[] = []
  for (const s of p.steps) {
    if (s.op === 'collect' || s.op === 'miss') { steps.push(s); break }
    steps.push(s)
  }
  const end = steps[steps.length - 1]
  const visits = p.counters?.visits
  return (
    <div className="trie-trail" aria-label="Trie traversal for this prefix">
      <span className="trail-label">Trie</span>
      <span className="trail-node root">·</span>
      {steps.filter((s) => s.op === 'follow' || s.op === 'miss').map((s, k) => (
        <motion.span key={`${k}-${String(s.char)}-${s.op}`} className={`trail-node ${s.op}`}
          initial={{ opacity: 0, x: -6 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: k * 0.07 }}>
          {String(s.char) === ' ' ? '␣' : String(s.char)}
        </motion.span>
      ))}
      <span className="trail-out">
        {end?.op === 'collect' ? `${end.found} under this node` : end?.op === 'miss' ? 'no such branch: fuzzy search' : ''}
        {visits !== undefined && <> · {visits} visits</>}
        {p.counters?.pruned ? <> · {p.counters.pruned} pruned</> : null}
      </span>
    </div>
  )
}

// Autocomplete backed by the trie: prefix search, one-typo fuzzy fallback.
export default function StationInput({ label, value, onChange, autoFocus }: Props) {
  const [text, setText] = useState(value ? `${value.name} (${value.code})` : '')
  const [options, setOptions] = useState<Suggestion[]>([])
  const [mode, setMode] = useState('')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const [trace, setTrace] = useState<InspectorPayload | null>(null)
  const { show } = useInspector()
  const { dev } = useSettings()
  const timer = useRef<number | undefined>(undefined)
  const id = useId()

  useEffect(() => {
    if (value) setText(`${value.name} (${value.code})`)
  }, [value])

  const query = (q: string) => {
    window.clearTimeout(timer.current)
    if (!q.trim()) {
      setOptions([])
      setTrace(null)
      return
    }
    timer.current = window.setTimeout(async () => {
      try {
        const res = await api.suggest(q)
        setOptions(res.result.stations)
        setMode(res.result.mode)
        setActive(0)
        setOpen(true)
        const p = Array.isArray(res.inspector) ? res.inspector[0] : res.inspector
        setTrace(p ?? null)
        show(res.inspector)
      } catch {
        setOptions([])
      }
    }, 140)
  }

  const pick = (s: Suggestion) => {
    onChange(s)
    setText(`${s.name} (${s.code})`)
    setOpen(false)
  }

  return (
    <div className="station-input">
      <label className="field" htmlFor={id}>
        <span>{label}</span>
      </label>
      <div className="si-box">
        <div className="si-field">
        <input
          id={id}
          value={text}
          autoFocus={autoFocus}
          placeholder="Station name or code"
          autoComplete="off"
          onChange={(e) => {
            setText(e.target.value)
            onChange(null)
            query(e.target.value)
          }}
          onFocus={(e) => { e.target.select(); if (options.length) setOpen(true) }}
          onBlur={() => window.setTimeout(() => setOpen(false), 120)}
          onKeyDown={(e) => {
            if (e.key === 'Escape') { setOpen(false); return }
            if (!open || !options.length) return
            if (e.key === 'ArrowDown') setActive((a) => Math.min(a + 1, options.length - 1))
            else if (e.key === 'ArrowUp') setActive((a) => Math.max(a - 1, 0))
            else if (e.key === 'Enter' || e.key === 'Tab') {
              if (e.key === 'Enter') e.preventDefault()
              pick(options[active])
              return
            } else return
            e.preventDefault()
          }}
          role="combobox"
          aria-expanded={open}
          aria-controls={`${id}-list`}
          aria-activedescendant={open && options[active] ? `${id}-${options[active].code}` : undefined}
          aria-autocomplete="list"
        />
        {value && <span className="si-code mono" aria-hidden>{value.code}</span>}
        </div>
        {dev && trace && <TrieTrail p={trace} />}
        <AnimatePresence>
          {open && (options.length > 0 || mode === 'fuzzy') && (
            <motion.ul id={`${id}-list`} className="suggestions" role="listbox"
              initial={{ opacity: 0, y: -4 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} transition={{ duration: 0.12 }}>
              {mode === 'fuzzy' && <li className="hint">{options.length ? 'No exact prefix. Did you mean…' : 'No station within one typo.'}</li>}
              {options.map((s, k) => (
                <li key={s.code} id={`${id}-${s.code}`} role="option" aria-selected={k === active}
                  className={k === active ? 'active' : ''} onMouseDown={() => pick(s)} onMouseEnter={() => setActive(k)}>
                  <span className="mono code">{s.code}</span>
                  <span className="nm">{s.name}</span>
                  <span className="zone">{s.zone}</span>
                </li>
              ))}
            </motion.ul>
          )}
        </AnimatePresence>
      </div>
    </div>
  )
}
