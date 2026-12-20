import type { InspectorStep } from '../api/types'

// Values in a step that may name a node, slot, index or key.
const KEYS = ['node', 'key', 'i', 'j', 'index', 'slot', 'bucket', 'new_root', 'value', 'item', 'berth', 'lo', 'hi']

export function hits(step: InspectorStep | undefined): Set<string> {
  const out = new Set<string>()
  if (!step) return out
  for (const k of KEYS) {
    const v = step[k]
    if (v === undefined || v === null) continue
    if (Array.isArray(v)) v.forEach((x) => out.add(String(x)))
    else out.add(String(v))
  }
  return out
}

export function describe(step: InspectorStep): string {
  const parts = Object.entries(step)
    .filter(([k]) => k !== 'op')
    .map(([k, v]) => `${k}=${Array.isArray(v) ? `[${v.slice(0, 6).join(', ')}${v.length > 6 ? '…' : ''}]` : String(v)}`)
  return `${step.op}${parts.length ? ' · ' + parts.join(' ') : ''}`
}
