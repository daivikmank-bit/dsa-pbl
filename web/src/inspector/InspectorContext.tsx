import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { apiGet } from '../api/client'
import type { InspectorPayload } from '../api/types'

// A plain-language account of how the current step is solved, shown above the structure cards.
export interface Explain {
  chapter?: string           // e.g. "4 · Review before paying"
  short?: string             // one sentence, shown first
  problem: string            // what a simple system gets wrong here
  fix: string                // how RailFix solves it
  structures: { name: string; why: string; complexity: string }[]
}

// Everything the backend returned in `inspector`, plus a history of past operations.
export interface InspectorEntry {
  id: number
  at: string                 // wall-clock time the response arrived
  title: string              // the first operation, for the history list
  payloads: InspectorPayload[]
  explain?: Explain
}

export interface SpaceRow {
  structure: string
  operations: string
  space: string
  ids: string[]
}

interface InspectorState {
  open: boolean
  setOpen: (open: boolean) => void
  fullscreen: boolean
  setFullscreen: (v: boolean) => void
  width: number
  setWidth: (w: number) => void
  history: InspectorEntry[]
  current: InspectorEntry | null
  select: (id: number) => void
  show: (p: InspectorPayload | InspectorPayload[] | undefined | null, explain?: Explain) => void
  complexityOf: (structure: string) => SpaceRow | undefined
}

const Ctx = createContext<InspectorState | null>(null)
const MAX_HISTORY = 30

export function InspectorProvider({ children }: { children: ReactNode }) {
  // narrow screens start with the inspector folded away so the page stays usable
  const [open, setOpen] = useState(() => typeof window === 'undefined' || window.innerWidth >= 1100)
  const [fullscreen, setFullscreen] = useState(false)
  const [width, setWidth] = useState(() => Number(localStorage.getItem('railfix.dock') ?? 440))
  const [history, setHistory] = useState<InspectorEntry[]>([])
  const [currentId, setCurrentId] = useState<number | null>(null)
  const [table, setTable] = useState<SpaceRow[]>([])
  const seq = useRef(0)

  useEffect(() => {
    // time/space complexity per structure, from the backend's complexity table
    apiGet<{ complexity: SpaceRow[] }>('/bench').then((r) => setTable(r.result.complexity)).catch(() => {})
  }, [])

  useEffect(() => {
    localStorage.setItem('railfix.dock', String(width))
    document.documentElement.style.setProperty('--dock', `${width}px`)
  }, [width])

  const show = useCallback((p: InspectorPayload | InspectorPayload[] | undefined | null, explain?: Explain) => {
    if (!p) return
    const payloads = (Array.isArray(p) ? p : [p]).filter(Boolean)
    if (!payloads.length) return
    seq.current += 1
    const entry: InspectorEntry = {
      id: seq.current,
      at: new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit', second: '2-digit' }),
      title: explain?.chapter ?? payloads.map((x) => x.operation ?? x.structure).slice(0, 2).join(' · '),
      payloads,
      explain,
    }
    setHistory((h) => [entry, ...h].slice(0, MAX_HISTORY))
    setCurrentId(entry.id)
  }, [])

  const current = history.find((h) => h.id === currentId) ?? history[0] ?? null
  const complexityOf = (structure: string) => table.find((r) => r.ids.includes(structure))

  return (
    <Ctx.Provider
      value={{ open, setOpen, fullscreen, setFullscreen, width, setWidth, history, current,
        select: setCurrentId, show, complexityOf }}
    >
      {children}
    </Ctx.Provider>
  )
}

export function useInspector() {
  const c = useContext(Ctx)
  if (!c) throw new Error('useInspector outside InspectorProvider')
  return c
}
