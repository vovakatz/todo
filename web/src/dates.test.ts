// Runs with TZ=America/Los_Angeles (see package.json): Review Focus 2.
import { expect, test } from 'vitest'
import { formatDeadline, isOverdue, todayLocal } from './dates'

test('runs west of UTC', () => expect(new Date(2026, 11, 20).getTimezoneOffset()).toBeGreaterThan(0))

test('deadline keeps its calendar date', () =>
  expect(formatDeadline('2026-12-20', 'en-US')).toBe('Dec 20, 2026'))

test('today is the local date late in the evening', () =>
  expect(todayLocal(new Date(2026, 11, 17, 23, 30))).toBe('2026-12-17'))

test('overdue', () => {
  expect(isOverdue('2026-12-16', false, '2026-12-17')).toBe(true)
  expect(isOverdue('2026-12-17', false, '2026-12-17')).toBe(false)
  expect(isOverdue('2026-12-16', true, '2026-12-17')).toBe(false)
  expect(isOverdue(null, false, '2026-12-17')).toBe(false)
})
