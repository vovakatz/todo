// Live updates from GET /api/events, kept alive across server restarts.
//
// EventSource retries by itself after a dropped connection, but gives up for
// good when the server answers with an error (401, or 502 from the NAS proxy
// while the container restarts). Then we reopen it ourselves, backing off.

export interface StreamLike {
  readyState: number
  close(): void
  addEventListener(type: string, listener: () => void): void
}

const CLOSED = 2

export function backoffDelay(attempt: number): number {
  return Math.min(30_000, 2_000 * 2 ** attempt)
}

export function startLiveStream(options: { open: () => StreamLike; onChange: () => void }) {
  let source: StreamLike | null = null
  let timer: ReturnType<typeof setTimeout> | undefined
  let attempt = 0
  let stopped = false

  const connect = () => {
    clearTimeout(timer)
    source?.close()
    const current = options.open()
    source = current
    current.addEventListener('board-changed', options.onChange)
    current.addEventListener('open', () => {
      attempt = 0
      options.onChange()
    })
    current.addEventListener('error', () => {
      if (current !== source || current.readyState !== CLOSED || stopped) return
      options.onChange() // a reload also tells the app if we were signed out
      timer = setTimeout(connect, backoffDelay(attempt++))
    })
  }

  connect()
  return {
    /** Open a fresh stream now, e.g. when the page becomes visible again. */
    reconnect: () => {
      if (!stopped) connect()
    },
    stop: () => {
      stopped = true
      clearTimeout(timer)
      source?.close()
    },
  }
}
