import { useCallback, useEffect, useRef, useState } from 'react'
import { api, ApiError } from './api'
import type { Board, Card } from './types'

/**
 * The board, kept fresh by Server-Sent Events. It reloads (debounced) when the
 * server says something changed, when the stream (re)connects, when the tab or
 * phone comes back into view, and when the network comes back.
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
    let source: EventSource | null = null
    const soon = () => {
      window.clearTimeout(timer)
      timer = window.setTimeout(() => void reload(), 150)
    }
    const connect = () => {
      source?.close()
      source = new EventSource('/api/events')
      source.addEventListener('board-changed', soon)
      source.addEventListener('open', soon)
      // The browser retries on its own unless the stream was refused (e.g. signed out).
      source.addEventListener('error', () => {
        if (source?.readyState === EventSource.CLOSED) soon()
      })
    }
    const onVisible = () => {
      if (document.visibilityState !== 'visible') return
      if (!source || source.readyState === EventSource.CLOSED) connect()
      soon()
    }
    const onOnline = () => {
      connect()
      soon()
    }

    void reload()
    connect()
    document.addEventListener('visibilitychange', onVisible)
    window.addEventListener('online', onOnline)
    return () => {
      window.clearTimeout(timer)
      source?.close()
      document.removeEventListener('visibilitychange', onVisible)
      window.removeEventListener('online', onOnline)
    }
  }, [reload])

  return { board, error, reload, setCards, holdUpdates }
}
