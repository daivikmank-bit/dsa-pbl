import type { ApiResult } from './types'

// Typed fetch wrapper. Requests go to /api/... which Vite proxies to FastAPI on :8000.
export async function apiGet<T>(path: string): Promise<ApiResult<T>> {
  const res = await fetch(`/api${path}`)
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`)
  return res.json()
}

export async function apiPost<T>(path: string, body?: unknown): Promise<ApiResult<T>> {
  const res = await fetch(`/api${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (!res.ok) throw new Error(`${res.status} ${await res.text()}`)
  return res.json()
}
