import { AnimatePresence, motion } from 'framer-motion'
import { useEffect, useId, useRef, useState } from 'react'
import { api, type Suggestion } from '../api/railfix'
import type { InspectorPayload, InspectorStep } from '../api/types'
import { useSettings } from '../app/Settings'

interface Props {
  label: string
  value: Suggestion | null
  onChange: (s: Suggestion | null) => void
  autoFocus?: boolean
}

/** What the station BST did for the last keystroke: the keys it visited in order, and its counters. */
function BstTrail({ p }: { p: InspectorPayload }) {
  const keys = p.steps.filter((s: InspectorStep) => s.op === 'visit').map((s) => String(s.key))
  const c = p.counters ?? {}
  return (
    <div className="trie-trail" aria-label="BST walk for this prefix">
      <span className="trail-label">BST</span>
      {keys.slice(0, 8).map((k, n) => (
        <motion.span key={`${n}-${k}`} className="trail-node follow"
          initial={{ opacity: 0, x: -6 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: n * 0.07 }}>
          {k}
        </motion.span>
      ))}
      <span className="trail-out">
        {keys.length > 0 ? `${keys.length} in the key range` : 'no key in range: fuzzy in-order scan'}
        {c.comparisons !== undefined && <> · {c.comparisons} comparisons</>}
        {c.visits !== undefined && <> · {c.visits} visits</>}
      </span>
    </div>
  )
}

// Autocomplete backed by a BST of station names: prefix search as a key range, one-typo fuzzy fallback.
export default function StationInput({ label, value, onChange, autoFocus }: Props) {
  const [text, setText] = useState(value ? `${value.name} (${value.code})` : '')
  const [options, setOptions] = useState<Suggestion[]>([])
  const [mode, setMode] = useState('')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const [trace, setTrace] = useState<InspectorPayload | null>(null)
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
        {dev && trace && <BstTrail p={trace} />}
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
