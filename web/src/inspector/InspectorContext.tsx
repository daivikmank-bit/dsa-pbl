import { createContext, useContext, useState, type ReactNode } from 'react'
import type { InspectorPayload } from '../api/types'

interface InspectorState {
  open: boolean
  setOpen: (open: boolean) => void
  payloads: InspectorPayload[]
  show: (p: InspectorPayload | InspectorPayload[] | undefined) => void
}

const Ctx = createContext<InspectorState | null>(null)

export function InspectorProvider({ children }: { children: ReactNode }) {
  const [open, setOpen] = useState(true)
  const [payloads, setPayloads] = useState<InspectorPayload[]>([])
  const show = (p: InspectorPayload | InspectorPayload[] | undefined) => {
    if (!p) return
    setPayloads(Array.isArray(p) ? p : [p])
  }
  return <Ctx.Provider value={{ open, setOpen, payloads, show }}>{children}</Ctx.Provider>
}

export function useInspector() {
  const c = useContext(Ctx)
  if (!c) throw new Error('useInspector outside InspectorProvider')
  return c
}
