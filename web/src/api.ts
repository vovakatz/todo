export class ApiError extends Error {
  status: number
  detail: string

  constructor(status: number, detail: string) {
    super(detail)
    this.status = status
    this.detail = detail
  }
}

type Method = 'GET' | 'POST' | 'PATCH' | 'DELETE'

let unauthorizedHandler: (() => void) | null = null

/** Called whenever the server answers 401 (signed out, or removed from the family list). */
export function setUnauthorizedHandler(fn: () => void): void {
  unauthorizedHandler = fn
}

function detailOf(data: unknown, fallback: string): string {
  const detail = (data as { detail?: unknown } | null)?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail)) {
    // FastAPI validation errors: [{msg: "Value error, Title is required"}, ...]
    return detail
      .map((d) => String((d as { msg?: unknown }).msg ?? '').replace(/^Value error, /, ''))
      .filter(Boolean)
      .join(' ')
  }
  return fallback
}

export async function api<T>(method: Method, path: string, body?: unknown): Promise<T> {
  const res = await fetch(path, {
    method,
    credentials: 'same-origin',
    headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    body: body === undefined ? undefined : JSON.stringify(body),
  })
  if (res.status === 401) unauthorizedHandler?.()
  if (!res.ok) {
    let data: unknown = null
    try {
      data = await res.json()
    } catch {
      // not JSON
    }
    throw new ApiError(res.status, detailOf(data, res.statusText || `Error ${res.status}`))
  }
  if (res.status === 204) return undefined as T
  return (await res.json()) as T
}
