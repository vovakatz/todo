// Card order in a column: priority rank (most urgent first), then position, then id.
// These rules mirror server/app/ordering.py so a drag looks right before the server answers.
import type { Card } from './types'

export type RankOf = (priorityId: number) => number

export function sortColumnCards(cards: Card[], columnId: number, rankOf: RankOf): Card[] {
  return cards
    .filter((c) => c.column_id === columnId)
    .sort(
      (a, b) =>
        rankOf(a.priority_id) - rankOf(b.priority_id) || a.position - b.position || a.id - b.id,
    )
}

/**
 * Where a dragged card lands, as the `before_card_id` to send to the server.
 * `targetCards` is the sorted target column without the dragged card, and
 * `insertIndex` the slot the pointer is over. A card never leaves its own
 * priority group: dropped among higher-priority cards it goes to the top of its
 * group; among lower-priority cards (or at the end) to the bottom (null).
 */
export function resolveDrop(
  targetCards: Card[],
  dragged: Card,
  insertIndex: number,
  rankOf: RankOf,
): number | null {
  const after = targetCards[insertIndex]
  if (!after) return null
  if (after.priority_id === dragged.priority_id) return after.id
  if (rankOf(after.priority_id) < rankOf(dragged.priority_id)) {
    return targetCards.find((c) => c.priority_id === dragged.priority_id)?.id ?? null
  }
  return null
}

/** Optimistically move a card; the result sorts the way the server will store it. */
export function applyMove(
  cards: Card[],
  draggedId: number,
  columnId: number,
  beforeCardId: number | null,
  rankOf: RankOf,
): Card[] {
  const dragged = cards.find((c) => c.id === draggedId)
  if (!dragged) return cards
  const group = sortColumnCards(cards, columnId, rankOf).filter(
    (c) => c.priority_id === dragged.priority_id && c.id !== draggedId,
  )
  const index = beforeCardId === null ? -1 : group.findIndex((c) => c.id === beforeCardId)
  group.splice(index === -1 ? group.length : index, 0, { ...dragged, column_id: columnId })
  const positions = new Map(group.map((c, i) => [c.id, i]))
  return cards.map((c) =>
    positions.has(c.id) ? { ...c, column_id: columnId, position: positions.get(c.id)! } : c,
  )
}

/**
 * Slot under the pointer in a column: the number of other cards whose vertical
 * midpoint is above the pointer. Moving the dragged card's placeholder never
 * changes the answer, so the target doesn't flicker.
 */
export function insertIndexAt(pointerY: number, midpoints: number[]): number {
  return midpoints.filter((m) => m < pointerY).length
}

/** The column whose horizontal span holds the pointer, or null (e.g. in a gap). */
export function columnAt(
  pointerX: number,
  columns: { id: number; left: number; right: number }[],
): number | null {
  return columns.find((c) => pointerX >= c.left && pointerX <= c.right)?.id ?? null
}

/**
 * Keyboard dragging: the pointer y one slot up or down, just past the
 * neighbouring card's midpoint (so insertIndexAt moves by exactly one), or
 * null when there is no card that way.
 */
export function nextSlotY(direction: 'up' | 'down', y: number, midpoints: number[]): number | null {
  if (direction === 'down') {
    const next = midpoints.filter((m) => m > y).sort((a, b) => a - b)[0]
    return next === undefined ? null : next + 1
  }
  const previous = midpoints.filter((m) => m < y).sort((a, b) => b - a)[0]
  return previous === undefined ? null : previous - 1
}

/** Keyboard dragging: the column beside the pointer, or null at the board's edge. */
export function neighbourColumn<C extends { left: number; right: number }>(
  direction: 'left' | 'right',
  x: number,
  columns: C[],
): C | null {
  if (direction === 'right') {
    return [...columns].sort((a, b) => a.left - b.left).find((c) => c.left > x) ?? null
  }
  return [...columns].sort((a, b) => b.right - a.right).find((c) => c.right < x) ?? null
}
