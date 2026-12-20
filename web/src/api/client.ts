import type { ApiResult } from './types'

// Typed fetch wrapper. Requests go to /api/... which Vite proxies to FastAPI on :8000.
async function handle<T>(res: Response): Promise<ApiResult<T>> {
  if (res.ok) return res.json()
  let msg = `${res.status}`
  try {
    const body = await res.json()
    if (typeof body.detail === 'string') msg = body.detail
    else if (Array.isArray(body.detail)) msg = body.detail.map((d: { loc: string[]; msg: string }) => `${d.loc.slice(-1)[0]}: ${d.msg}`).join('; ')
  } catch {
    // not JSON
  }
  throw new Error(msg)
}

export async function apiGet<T>(path: string): Promise<ApiResult<T>> {
  return handle<T>(await fetch(`/api${path}`))
}

export async function apiPost<T>(path: string, body?: unknown): Promise<ApiResult<T>> {
  return handle<T>(
    await fetch(`/api${path}`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    }),
  )
}
