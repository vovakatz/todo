import { expect, test } from 'vitest'
import { applyMove, resolveDrop, sortColumnCards } from './ordering'
import type { Card } from './types'

// Priority ids equal their ranks: 1 Urgent, 2 High, 3 Normal, 4 Low.
const rankOf = (priorityId: number) => priorityId
const card = (id: number, priority_id: number, position: number, column_id = 1): Card => ({
  id, title: `c${id}`, description: null, deadline: null, priority_id, assignee_id: null,
  column_id, position, version: 1, created_by_id: 1, created_at: '2026-12-17T00:00:00+00:00',
})
const U1 = card(1, 1, 0)
const H1 = card(2, 2, 0)
const N1 = card(3, 3, 0)
const N2 = card(4, 3, 1)
const N3 = card(5, 3, 2)
const L1 = card(6, 4, 0)

test('same-group neighbour is kept', () =>
  expect(resolveDrop([H1, N1, N2], N3, 1, rankOf)).toBe(N1.id))

test('dropped above higher priority snaps to top of own group', () =>
  expect(resolveDrop([U1, H1, N1, N2], N3, 0, rankOf)).toBe(N1.id))

test('dropped below lower priority goes to bottom of own group', () =>
  expect(resolveDrop([N1, L1], N2, 2, rankOf)).toBeNull())

test('empty column', () => expect(resolveDrop([], N1, 0, rankOf)).toBeNull()) // Review Focus 3

test('own group absent, dropped among higher', () =>
  expect(resolveDrop([U1, L1], N1, 0, rankOf)).toBeNull())

test('sortColumnCards orders by rank, position, id', () =>
  expect(sortColumnCards([N2, L1, U1, N1], 1, rankOf).map((c) => c.id)).toEqual([U1.id, N1.id, N2.id, L1.id]))

test('applyMove places the card where the server will', () => {
  const moved = applyMove([U1, N1, N2, N3], N3.id, 1, N1.id, rankOf)
  expect(sortColumnCards(moved, 1, rankOf).map((c) => c.id)).toEqual([U1.id, N3.id, N1.id, N2.id])
})

test('applyMove to another column', () => {
  const moved = applyMove([N1, N2], N1.id, 2, null, rankOf)
  expect(sortColumnCards(moved, 2, rankOf).map((c) => c.id)).toEqual([N1.id])
  expect(sortColumnCards(moved, 1, rankOf).map((c) => c.id)).toEqual([N2.id])
})

// Drag targeting from the pointer position (final-review Critical 1)
import { columnAt, insertIndexAt } from './ordering'

test('insertIndexAt counts the card midpoints above the pointer', () => {
  expect(insertIndexAt(50, [])).toBe(0) // empty column
  expect(insertIndexAt(10, [40, 100, 160])).toBe(0) // above every card
  expect(insertIndexAt(70, [40, 100, 160])).toBe(1)
  expect(insertIndexAt(130, [40, 100, 160])).toBe(2)
  expect(insertIndexAt(500, [40, 100, 160])).toBe(3) // below every card
})

test('columnAt finds the column under the pointer, or null in a gap', () => {
  const cols = [
    { id: 7, left: 0, right: 300 },
    { id: 8, left: 312, right: 612 },
  ]
  expect(columnAt(150, cols)).toBe(7)
  expect(columnAt(400, cols)).toBe(8)
  expect(columnAt(306, cols)).toBeNull() // gap between columns
  expect(columnAt(900, cols)).toBeNull()
})
