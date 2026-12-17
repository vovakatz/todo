import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ApiError } from './api'
import { startLiveStream } from './liveStream'
import type { Board, Card } from './types'

/**
 * The board, kept fresh by Server-Sent Events (see liveStream.ts). It reloads
 * (debounced) when the server says something changed, when the stream
 * (re)connects, when the tab or phone comes back into view, and when the
 * network comes back.
 * `holdUpdates(true)` defers reloads, e.g. while a card is being dragged.
 */
export function useBoard() {
  const [board, setBoard] = useState<Board | null>(null)
  const [error, setError] = useState<string | null>(null)
  const held = useRef(false)
  const pending = useRef(false)

  const reload = useCallback(async () => {
    if (held.current) {
      pending.current = true
      return
    }
    try {
      const next = await api<Board>('GET', '/api/board')
      if (held.current) {
        pending.current = true
        return
      }
      setBoard(next)
      setError(null)
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) return // App shows the sign-in page
      setError("Can't reach the board. Retrying…")
    }
  }, [])

  const setCards = useCallback((update: (cards: Card[]) => Card[]) => {
    setBoard((b) => (b ? { ...b, cards: update(b.cards) } : b))
  }, [])

  const holdUpdates = useCallback(
    (hold: boolean) => {
      held.current = hold
      if (!hold && pending.current) {
        pending.current = false
        void reload()
      }
    },
    [reload],
  )

  useEffect(() => {
    let timer: number | undefined
    const soon = () => {
      window.clearTimeout(timer)
      timer = window.setTimeout(() => void reload(), 150)
    }
    const live = startLiveStream({ open: () => new EventSource('/api/events'), onChange: soon })
    // A phone that slept may hold a stream that only looks open: start a fresh one.
    const onVisible = () => {
      if (document.visibilityState !== 'visible') return
      live.reconnect()
      soon()
    }
    const onOnline = () => {
      live.reconnect()
      soon()
    }

    void reload()
    document.addEventListener('visibilitychange', onVisible)
    window.addEventListener('online', onOnline)
    return () => {
      window.clearTimeout(timer)
      live.stop()
      document.removeEventListener('visibilitychange', onVisible)
      window.removeEventListener('online', onOnline)
    }
  }, [reload])

  return { board, error, reload, setCards, holdUpdates }
}
