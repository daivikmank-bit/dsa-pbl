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

/* One colour language for every structure, keyed by the operation the backend traced:
   blue = inspected, green = success, amber = comparison, red = rejected / backtrack,
   purple = structural change. */
export type Tone = 'inspect' | 'success' | 'compare' | 'reject' | 'struct'

const TONES: [Tone, RegExp][] = [
  ['reject', /backtrack|prune|clash|reject|flag|block|miss|fail|skip|evict/],
  ['struct', /rotate|split|merge|swap|resize|rehash|sift|heapify|range_add|update|set_range|clear|insert|delete|remove|push|enqueue|link|borrow/],
  ['compare', /compare|relax|try|probe|check|discover|scan|query|test/],
  ['success', /choose|place|found|settle|path|book|done|hit|leaf|assign|promote|confirm/],
  ['inspect', /.*/],
]

export function toneOf(op: string | undefined): Tone {
  if (!op) return 'inspect'
  for (const [tone, re] of TONES) if (re.test(op)) return tone
  return 'inspect'
}

export const TONE_LABEL: Record<Tone, string> = {
  inspect: 'inspected', success: 'success', compare: 'comparison', reject: 'rejected', struct: 'structural change',
}
