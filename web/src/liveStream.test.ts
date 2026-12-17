import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { backoffDelay, startLiveStream, type StreamLike } from './liveStream'

class FakeStream implements StreamLike {
  readyState = 0 // CONNECTING
  closed = false
  private listeners: Record<string, (() => void)[]> = {}
  addEventListener(type: string, fn: () => void) {
    ;(this.listeners[type] ??= []).push(fn)
  }
  emit(type: string) {
    for (const fn of this.listeners[type] ?? []) fn()
  }
  refuse() {
    // what EventSource does after a 401/502: give up for good
    this.readyState = 2
    this.emit('error')
  }
  close() {
    this.closed = true
    this.readyState = 2
  }
}

let made: FakeStream[]
let changes: number
const start = () =>
  startLiveStream({
    open: () => {
      const s = new FakeStream()
      made.push(s)
      return s
    },
    onChange: () => changes++,
  })

beforeEach(() => {
  vi.useFakeTimers()
  made = []
  changes = 0
})
afterEach(() => vi.useRealTimers())

test('a refused stream is reopened with growing back-off', () => {
  const live = start()
  made[0].refuse()
  vi.advanceTimersByTime(1999)
  expect(made).toHaveLength(1)
  vi.advanceTimersByTime(1)
  expect(made).toHaveLength(2)
  made[1].refuse()
  vi.advanceTimersByTime(3999)
  expect(made).toHaveLength(2)
  vi.advanceTimersByTime(1)
  expect(made).toHaveLength(3)
  live.stop()
})

test('a successful open resets the back-off', () => {
  const live = start()
  made[0].refuse()
  vi.advanceTimersByTime(2000)
  made[1].refuse()
  vi.advanceTimersByTime(4000)
  made[2].emit('open')
  made[2].refuse()
  vi.advanceTimersByTime(2000)
  expect(made).toHaveLength(4)
  live.stop()
})

test('a passing network error is left to the browser to retry', () => {
  const live = start()
  made[0].emit('error') // still CONNECTING: the browser retries by itself
  vi.advanceTimersByTime(60_000)
  expect(made).toHaveLength(1)
  live.stop()
})

test('changes and (re)connects ask for a fresh board', () => {
  const live = start()
  made[0].emit('open')
  made[0].emit('board-changed')
  made[0].refuse()
  expect(changes).toBe(3)
  live.stop()
})

test('reconnect() replaces a stream that only looks open (after a phone sleeps)', () => {
  const live = start()
  made[0].readyState = 1 // OPEN, but possibly half-open
  live.reconnect()
  expect(made[0].closed).toBe(true)
  expect(made).toHaveLength(2)
  live.stop()
})

test('stop() closes the stream and cancels a pending reopen', () => {
  const live = start()
  made[0].refuse()
  live.stop()
  vi.advanceTimersByTime(60_000)
  expect(made).toHaveLength(1)
})

test('back-off doubles from 2 s and caps at 30 s', () => {
  expect([0, 1, 2, 3, 4, 10].map(backoffDelay)).toEqual([2000, 4000, 8000, 16000, 30000, 30000])
})
