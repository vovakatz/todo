import {
  DndContext,
  DragOverlay,
  KeyboardSensor,
  MouseSensor,
  TouchSensor,
  useSensor,
  useSensors,
  type DragStartEvent,
  type KeyboardCoordinateGetter,
} from '@dnd-kit/core'
import { SortableContext, useSortable } from '@dnd-kit/sortable'
import { CSS, getEventCoordinates } from '@dnd-kit/utilities'
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from 'react'
import { api, ApiError } from '../api'
import {
  applyMove,
  columnAt,
  insertIndexAt,
  neighbourColumn,
  nextSlotY,
  resolveDrop,
  sortColumnCards,
  type RankOf,
} from '../ordering'
import { columnColor } from '../theme'
import type { Card, Column as ColumnT, Member } from '../types'
import { useBoard } from '../useBoard'
import { CardDialog } from './CardDialog'
import { CardTile, type CardTileProps } from './CardTile'
import { Column } from './Column'
import { ColumnMenu } from './ColumnMenu'
import { TextPromptDialog } from './TextPromptDialog'
import { Toast } from './Toast'

// Cards never shift by themselves while dragging: the board state is updated to
// the exact slot the server will use, so a drop outside the card's priority
// group visibly snaps back into the group. The slot comes from the pointer's
// position (see targetAt), not from which element is hovered.
const noShift = () => null

type Target = { columnId: number; beforeCardId: number | null }

function SortableCard(props: Omit<CardTileProps, 'dragRef' | 'dragProps' | 'dragStyle' | 'dragging'>) {
  const { setNodeRef, attributes, listeners, transform, transition, isDragging } = useSortable({
    id: props.card.id,
  })
  return (
    <CardTile
      {...props}
      dragRef={setNodeRef}
      dragProps={{ ...attributes, ...listeners }}
      dragStyle={{ transform: CSS.Transform.toString(transform), transition }}
      dragging={isDragging}
    />
  )
}

function SortableColumn(props: {
  column: ColumnT
  color: string
  cards: Card[]
  highlighted: boolean
  headerExtra?: ReactNode
  onAddCard: (columnId: number) => void
  renderCard: (card: Card) => ReactNode
}) {
  return (
    <SortableContext items={props.cards.map((c) => c.id)} strategy={noShift}>
      <Column
        column={props.column}
        color={props.color}
        cards={props.cards}
        renderCard={props.renderCard}
        onAddCard={props.onAddCard}
        headerExtra={props.headerExtra}
        dropActive={props.highlighted}
      />
    </SortableContext>
  )
}

export function Board({ me }: { me: Member }) {
  const { board, error, reload, setCards, holdUpdates } = useBoard()
  const [dialog, setDialog] = useState<
    { mode: 'edit'; card: Card } | { mode: 'create'; columnId: number } | null
  >(null)
  const [toast, setToast] = useState<string | null>(null)
  const [addingColumn, setAddingColumn] = useState(false)
  const [activeId, setActiveId] = useState<number | null>(null)
  const [target, setTarget] = useState<Target | null>(null)
  const dragStart = useRef<{ card: Card; target: Target } | null>(null)
  const targetRef = useRef<Target | null>(null)
  const pointer = useRef<{ x: number; y: number } | null>(null)
  const cardsRef = useRef<Card[]>([])
  const justDragged = useRef(false)
  const updateRef = useRef<() => void>(() => {})
  const keyboardRef = useRef<KeyboardCoordinateGetter>(() => undefined)
  cardsRef.current = board?.cards ?? []

  // While dragging, follow the real pointer (capture phase, so it's current before
  // dnd-kit's own move handler runs) and re-target when auto-scroll moves things.
  useEffect(() => {
    if (activeId === null) return
    const onMove = (e: Event) => {
      const c = getEventCoordinates(e)
      if (c) pointer.current = c
    }
    const onScroll = () => updateRef.current()
    const opts = { capture: true, passive: true }
    for (const type of ['pointermove', 'mousemove', 'touchmove']) window.addEventListener(type, onMove, opts)
    window.addEventListener('scroll', onScroll, opts)
    return () => {
      for (const type of ['pointermove', 'mousemove', 'touchmove']) window.removeEventListener(type, onMove, opts)
      window.removeEventListener('scroll', onScroll, opts)
    }
  }, [activeId])

  const sensors = useSensors(
    useSensor(MouseSensor, { activationConstraint: { distance: 5 } }),
    // Long-press to drag on touch screens; a quick swipe still scrolls.
    useSensor(TouchSensor, { activationConstraint: { delay: 250, tolerance: 8 } }),
    useSensor(KeyboardSensor, {
      coordinateGetter: (event, args) => keyboardRef.current(event, args),
      keyboardCodes: { start: ['Space'], cancel: ['Escape'], end: ['Space'] },
    }),
  )

  const lookups = useMemo(() => {
    if (!board) return null
    const priorities = new Map(board.priorities.map((p) => [p.id, p]))
    const members = new Map(board.members.map((m) => [m.id, m]))
    const columns = new Map(board.columns.map((c) => [c.id, c]))
    const rankOf: RankOf = (priorityId) => priorities.get(priorityId)?.rank ?? Number.MAX_SAFE_INTEGER
    return { priorities, members, columns, rankOf }
  }, [board])

  const closeToast = useCallback(() => setToast(null), [])

  if (!board || !lookups) {
    return <div className="loading">{error ?? 'Loading the board…'}</div>
  }
  const { rankOf } = lookups

  const finishDrag = () => {
    setActiveId(null)
    setTarget(null)
    dragStart.current = null
    targetRef.current = null
    pointer.current = null
    justDragged.current = true
    window.setTimeout(() => (justDragged.current = false), 0)
  }

  const measureColumns = () =>
    [...document.querySelectorAll<HTMLElement>('[data-column-id]')].map((el) => {
      const r = el.getBoundingClientRect()
      return { id: Number(el.dataset.columnId), left: r.left, right: r.right }
    })

  /** The column's cards other than the dragged one, in board order, with their vertical midpoints. */
  const othersIn = (columnId: number, draggedId: number) => {
    const cards = sortColumnCards(cardsRef.current, columnId, rankOf).filter((c) => c.id !== draggedId)
    const midpoints = cards.map((c) => {
      const r = document.querySelector(`.board [data-card-id="${c.id}"]`)?.getBoundingClientRect()
      return r ? r.top + r.height / 2 : Number.POSITIVE_INFINITY
    })
    return { cards, midpoints }
  }

  /** Column and slot under the pointer, resolved to where the server will put the card. */
  const targetAt = (dragged: Card): Target | null => {
    const p = pointer.current
    if (!p) return null
    const columnId = columnAt(p.x, measureColumns())
    if (columnId === null) return null
    const { cards, midpoints } = othersIn(columnId, dragged.id)
    const index = insertIndexAt(p.y, midpoints)
    return { columnId, beforeCardId: resolveDrop(cards, dragged, index, rankOf) }
  }

  // Keyboard dragging: arrows move the virtual pointer one slot up/down or one
  // column left/right; targetAt then resolves it like a mouse position.
  const keyboardCoordinates: KeyboardCoordinateGetter = (event, { active, currentCoordinates, context }) => {
    const rect = context.collisionRect
    if (!rect) return undefined
    const from = pointer.current ?? { x: rect.left + rect.width / 2, y: rect.top + rect.height / 2 }
    const columns = measureColumns()
    let to: { x: number; y: number } | null = null
    if (event.code === 'ArrowUp' || event.code === 'ArrowDown') {
      const columnId = columnAt(from.x, columns)
      if (columnId !== null) {
        const { midpoints } = othersIn(columnId, Number(active))
        const y = nextSlotY(event.code === 'ArrowUp' ? 'up' : 'down', from.y, midpoints)
        if (y !== null) to = { x: from.x, y }
      }
    } else if (event.code === 'ArrowLeft' || event.code === 'ArrowRight') {
      const column = neighbourColumn(event.code === 'ArrowLeft' ? 'left' : 'right', from.x, columns)
      if (column) to = { x: (column.left + column.right) / 2, y: from.y }
    } else {
      return undefined
    }
    event.preventDefault()
    if (!to) return currentCoordinates
    pointer.current = to
    return { x: currentCoordinates.x + to.x - from.x, y: currentCoordinates.y + to.y - from.y }
  }
  keyboardRef.current = keyboardCoordinates

  const updateTarget = () => {
    const dragged = dragStart.current?.card
    if (!dragged) return
    const next = targetAt(dragged)
    const current = targetRef.current
    if (!next || (current && current.columnId === next.columnId && current.beforeCardId === next.beforeCardId)) {
      return
    }
    targetRef.current = next
    setTarget(next)
    setCards((cards) => applyMove(cards, dragged.id, next.columnId, next.beforeCardId, rankOf))
  }

  updateRef.current = updateTarget

  const onDragStart = ({ active, activatorEvent }: DragStartEvent) => {
    const card = board.cards.find((c) => c.id === active.id)
    if (!card) return
    holdUpdates(true)
    const group = sortColumnCards(board.cards, card.column_id, rankOf).filter(
      (c) => c.priority_id === card.priority_id,
    )
    const next = group[group.findIndex((c) => c.id === card.id) + 1]
    const start = { columnId: card.column_id, beforeCardId: next?.id ?? null }
    dragStart.current = { card, target: start }
    targetRef.current = start
    pointer.current = getEventCoordinates(activatorEvent)
    setActiveId(card.id)
    setTarget(start)
  }

  const onDragEnd = async () => {
    const start = dragStart.current
    const end = targetRef.current
    finishDrag()
    if (!start || !end) {
      holdUpdates(false)
      return
    }
    const moved = end.columnId !== start.target.columnId || end.beforeCardId !== start.target.beforeCardId
    if (!moved) {
      holdUpdates(false)
      return
    }
    try {
      const saved = await api<Card>('POST', `/api/cards/${start.card.id}/move`, {
        version: start.card.version,
        column_id: end.columnId,
        before_card_id: end.beforeCardId,
      })
      setCards((cards) => cards.map((c) => (c.id === saved.id ? saved : c)))
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) return
      setToast(e instanceof ApiError ? e.detail : "Couldn't move the card. Try again.")
    } finally {
      holdUpdates(false)
      void reload()
    }
  }

  const onDragCancel = () => {
    finishDrag()
    holdUpdates(false)
    void reload()
  }

  const openCard = (card: Card) => {
    if (!justDragged.current) setDialog({ mode: 'edit', card })
  }
  const addCard = (columnId: number) => setDialog({ mode: 'create', columnId })
  const refresh = () => void reload()

  const activeCard = activeId === null ? undefined : board.cards.find((c) => c.id === activeId)

  const tileProps = (card: Card) => {
    const priority = lookups.priorities.get(card.priority_id)
    return {
      card,
      column: lookups.columns.get(card.column_id)!,
      priority,
      assignee: card.assignee_id ? lookups.members.get(card.assignee_id) : undefined,
      onOpen: openCard,
    }
  }

  return (
    <>
      {error && <div className="banner">{error}</div>}
      <DndContext
        sensors={sensors}
        onDragStart={onDragStart}
        onDragMove={updateTarget}
        onDragEnd={onDragEnd}
        onDragCancel={onDragCancel}
      >
        <div className={activeId === null ? 'board' : 'board is-dragging'}>
          {board.columns.map((column, index) => {
            const cards = sortColumnCards(board.cards, column.id, rankOf)
            return (
              <SortableColumn
                key={column.id}
                column={column}
                color={columnColor(index)}
                cards={cards}
                highlighted={activeId !== null && target?.columnId === column.id}
                headerExtra={
                  me.is_admin ? (
                    <ColumnMenu
                      column={column}
                      allColumns={board.columns}
                      cardCount={cards.length}
                      onChanged={refresh}
                      onError={setToast}
                    />
                  ) : undefined
                }
                onAddCard={addCard}
                renderCard={(card) => <SortableCard key={card.id} {...tileProps(card)} />}
              />
            )
          })}
          {me.is_admin && (
            <button className="add-column" onClick={() => setAddingColumn(true)}>
              + Add column
            </button>
          )}
        </div>
        <DragOverlay dropAnimation={null}>
          {activeCard ? (
            <div className="overlay">
              <CardTile {...tileProps(activeCard)} onOpen={() => {}} />
            </div>
          ) : null}
        </DragOverlay>
      </DndContext>
      <svg className="doodle" width="70" height="40" viewBox="0 0 70 40" aria-hidden="true">
        <g stroke="#1f2a37" strokeWidth="3" strokeLinecap="round">
          <path d="M4 30 14 22" />
          <path d="M20 30 30 22" />
          <path d="M36 30 46 22" />
          <path d="M12 16 22 8" />
          <path d="M28 16 38 8" />
          <path d="M44 16 54 8" />
        </g>
      </svg>
      {dialog && (
        <CardDialog
          key={dialog.mode === 'edit' ? `edit-${dialog.card.id}` : `new-${dialog.columnId}`}
          {...dialog}
          board={board}
          onClose={() => setDialog(null)}
          onSaved={() => void reload()}
        />
      )}
      {addingColumn && (
        <TextPromptDialog
          title="Add column"
          label="Column name"
          initial=""
          maxLength={50}
          submitLabel="Add column"
          onSubmit={async (name) => {
            await api('POST', '/api/columns', { name })
            refresh()
          }}
          onClose={() => setAddingColumn(false)}
        />
      )}
      {toast && <Toast message={toast} onDone={closeToast} />}
    </>
  )
}
