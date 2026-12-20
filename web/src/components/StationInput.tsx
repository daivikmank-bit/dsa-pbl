import { useEffect, useRef, useState } from 'react'
import { api, type Suggestion } from '../api/railfix'
import { useInspector } from '../inspector/InspectorContext'

interface Props {
  label: string
  value: Suggestion | null
  onChange: (s: Suggestion | null) => void
}

// Autocomplete backed by the trie: prefix search, one-typo fuzzy fallback.
export default function StationInput({ label, value, onChange }: Props) {
  const [text, setText] = useState(value ? `${value.name} (${value.code})` : '')
  const [options, setOptions] = useState<Suggestion[]>([])
  const [mode, setMode] = useState('')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const { show } = useInspector()
  const timer = useRef<number | undefined>(undefined)

  useEffect(() => {
    if (value) setText(`${value.name} (${value.code})`)
  }, [value])

  const query = (q: string) => {
    window.clearTimeout(timer.current)
    if (!q.trim()) {
      setOptions([])
      return
    }
    timer.current = window.setTimeout(async () => {
      try {
        const res = await api.suggest(q)
        setOptions(res.result.stations)
        setMode(res.result.mode)
        setActive(0)
        setOpen(true)
        show(res.inspector)
      } catch {
        setOptions([])
      }
    }, 150)
  }

  const pick = (s: Suggestion) => {
    onChange(s)
    setText(`${s.name} (${s.code})`)
    setOpen(false)
  }

  return (
    <label className="field station-input">
      <span>{label}</span>
      <input
        value={text}
        placeholder="Station name or code"
        onChange={(e) => {
          setText(e.target.value)
          onChange(null)
          query(e.target.value)
        }}
        onFocus={() => options.length && setOpen(true)}
        onBlur={() => window.setTimeout(() => setOpen(false), 120)}
        onKeyDown={(e) => {
          if (!open || !options.length) return
          if (e.key === 'ArrowDown') setActive((a) => Math.min(a + 1, options.length - 1))
          else if (e.key === 'ArrowUp') setActive((a) => Math.max(a - 1, 0))
          else if (e.key === 'Enter') {
            e.preventDefault()
            pick(options[active])
          } else return
          e.preventDefault()
        }}
        role="combobox"
        aria-expanded={open}
        aria-autocomplete="list"
      />
      {open && options.length > 0 && (
        <ul className="suggestions" role="listbox">
          {mode === 'fuzzy' && <li className="hint">Did you mean…</li>}
          {options.map((s, k) => (
            <li
              key={s.code}
              role="option"
              aria-selected={k === active}
              className={k === active ? 'active' : ''}
              onMouseDown={() => pick(s)}
            >
              <strong>{s.code}</strong> {s.name} <span className="muted">{s.zone}</span>
            </li>
          ))}
        </ul>
      )}
    </label>
  )
}
