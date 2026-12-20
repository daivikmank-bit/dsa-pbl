import { createContext, useContext, useEffect, useState, type ReactNode } from 'react'

// App-wide preferences, kept in localStorage so a presenter's setup survives reloads.
interface Settings {
  dev: boolean               // Developer Mode: shows the DS Inspector and technical panels
  presentation: boolean      // projector mode: larger type, stronger contrast
  reducedMotion: boolean     // user asked for less motion (also follows the OS setting)
  set: (patch: Partial<Omit<Settings, 'set'>>) => void
}

const KEY = 'railfix.settings'
const Ctx = createContext<Settings | null>(null)

function load() {
  try {
    return JSON.parse(localStorage.getItem(KEY) ?? '{}') as Partial<Settings>
  } catch {
    return {}
  }
}

export function SettingsProvider({ children }: { children: ReactNode }) {
  const saved = load()
  const osReduced = typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
  const [state, setState] = useState({
    dev: saved.dev ?? true,
    presentation: saved.presentation ?? false,
    reducedMotion: saved.reducedMotion ?? Boolean(osReduced),
  })
  useEffect(() => {
    localStorage.setItem(KEY, JSON.stringify(state))
    const root = document.documentElement
    root.dataset.presentation = state.presentation ? 'on' : 'off'
    root.dataset.motion = state.reducedMotion ? 'reduced' : 'full'
    root.dataset.dev = state.dev ? 'on' : 'off'
  }, [state])
  const set = (patch: Partial<typeof state>) => setState((s) => ({ ...s, ...patch }))
  return <Ctx.Provider value={{ ...state, set }}>{children}</Ctx.Provider>
}

export function useSettings() {
  const c = useContext(Ctx)
  if (!c) throw new Error('useSettings outside SettingsProvider')
  return c
}
