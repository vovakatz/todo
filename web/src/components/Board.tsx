import {
  DndContext,
  DragOverlay,
  KeyboardSensor,
  MouseSensor,
  TouchSensor,
  pointerWithin,
  rectIntersection,
  useDroppable,
  useSensor,
  useSensors,
  type CollisionDetection,
  type DragEndEvent,
  type DragOverEvent,
  type DragStartEvent,
} from '@dnd-kit/core'
import { SortableContext, sortableKeyboardCoordinates, useSortable } from '@dnd-kit/sortable'
import { CSS } from '@dnd-kit/utilities'
import { useCallback, useMemo, useRef, useState, type ReactNode } from 'react'
import { api, ApiError } from '../api'
import { applyMove, resolveDrop, sortColumnCards, type RankOf } from '../ordering'
import type { Card, Column as ColumnT, Member } from '../types'
import { useBoard } from '../useBoard'
import { CardDialog } from './CardDialog'
import { CardTile, type CardTileProps } from './CardTile'
import { Column } from './Column'
import { ColumnMenu } from './ColumnMenu'
import { TextPromptDialog } from './TextPromptDialog'
import { Toast } from './Toast'

const COLUMN_PREFIX = 'column-'
const columnDropId = (id: number) => `${COLUMN_PREFIX}${id}`

// Cards never shift by themselves while dragging: the board state is updated to
// the exact slot the server will use, so a drop outside the card's priority
// group visibly snaps back into the group.
const noShift = () => null

// Prefer the card under the pointer; fall back to the column under it.
const collision: CollisionDetection = (args) => {
  const hits = pointerWithin(args)
  const pool = hits.length > 0 ? hits : rectIntersection(args)
  const cards = pool.filter((h) => typeof h.id === 'number' && h.id !== args.active.id)
  if (cards.length > 0) return [cards[0]]
  return pool.filter((h) => String(h.id).startsWith(COLUMN_PREFIX)).slice(0, 1)
}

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

function DroppableColumn(props: {
  column: ColumnT
  cards: Card[]
  highlighted: boolean
  headerExtra?: ReactNode
  onAddCard: (columnId: number) => void
  renderCard: (card: Card) => ReactNode
}) {
  const { setNodeRef } = useDroppable({ id: columnDropId(props.column.id) })
  return (
    <SortableContext items={props.cards.map((c) => c.id)} strategy={noShift}>
      <Column
        column={props.column}
        cards={props.cards}
        renderCard={props.renderCard}
        onAddCard={props.onAddCard}
        headerExtra={props.headerExtra}
        bodyRef={setNodeRef}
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
  const justDragged = useRef(false)

  const sensors = useSensors(
    useSensor(MouseSensor, { activationConstraint: { distance: 5 } }),
    // Long-press to drag on touch screens; a quick swipe still scrolls.
    useSensor(TouchSensor, { activationConstraint: { delay: 250, tolerance: 8 } }),
    useSensor(KeyboardSensor, {
      coordinateGetter: sortableKeyboardCoordinates,
      keyboardCodes: { start: ['Space'], cancel: ['Escape'], end: ['Space'] },
    }),
  )

  const lookups = useMemo(() => {
    if (!board) return null
    const priorities = new Map(board.priorities.map((p) => [p.id, p]))
    const members = new Map(board.members.map((m) => [m.id, m]))
    const columns = new Map(board.columns.map((c) => [c.id, c]))
    const topRank = Math.min(...board.priorities.map((p) => p.rank))
    const rankOf: RankOf = (priorityId) => priorities.get(priorityId)?.rank ?? Number.MAX_SAFE_INTEGER
    return { priorities, members, columns, topRank, rankOf }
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
    justDragged.current = true
    window.setTimeout(() => (justDragged.current = false), 0)
  }

  const onDragStart = ({ active }: DragStartEvent) => {
    const card = board.cards.find((c) => c.id === active.id)
    if (!card) return
    holdUpdates(true)
    const group = sortColumnCards(board.cards, card.column_id, rankOf).filter(
      (c) => c.priority_id === card.priority_id,
    )
    const next = group[group.findIndex((c) => c.id === card.id) + 1]
    const start = { columnId: card.column_id, beforeCardId: next?.id ?? null }
    dragStart.current = { card, target: start }
    setActiveId(card.id)
    setTarget(start)
  }

  const onDragOver = ({ active, over }: DragOverEvent) => {
    const dragged = board.cards.find((c) => c.id === active.id)
    if (!dragged || !over || over.id === active.id) return
    let columnId: number
    let insertIndex: number
    let targetCards: Card[]
    if (typeof over.id === 'string') {
      columnId = Number(over.id.slice(COLUMN_PREFIX.length))
      targetCards = sortColumnCards(board.cards, columnId, rankOf).filter((c) => c.id !== dragged.id)
      insertIndex = targetCards.length
    } else {
      const overCard = board.cards.find((c) => c.id === over.id)
      if (!overCard) return
      columnId = overCard.column_id
      targetCards = sortColumnCards(board.cards, columnId, rankOf).filter((c) => c.id !== dragged.id)
      const overIndex = targetCards.findIndex((c) => c.id === overCard.id)
      const draggedRect = active.rect.current.translated
      const below =
        draggedRect !== null &&
        draggedRect.top + draggedRect.height / 2 > over.rect.top + over.rect.height / 2
      insertIndex = overIndex + (below ? 1 : 0)
    }
    const beforeCardId = resolveDrop(targetCards, dragged, insertIndex, rankOf)
    if (target && target.columnId === columnId && target.beforeCardId === beforeCardId) return
    setTarget({ columnId, beforeCardId })
    setCards((cards) => applyMove(cards, dragged.id, columnId, beforeCardId, rankOf))
  }

  const onDragEnd = async (_event: DragEndEvent) => {
    const start = dragStart.current
    const end = target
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
      showPriorityName: priority?.rank === lookups.topRank,
      onOpen: openCard,
    }
  }

  return (
    <>
      {error && <div className="banner">{error}</div>}
      <DndContext
        sensors={sensors}
        collisionDetection={collision}
        onDragStart={onDragStart}
        onDragOver={onDragOver}
        onDragEnd={onDragEnd}
        onDragCancel={onDragCancel}
      >
        <div className={activeId === null ? 'board' : 'board is-dragging'}>
          {board.columns.map((column) => {
            const cards = sortColumnCards(board.cards, column.id, rankOf)
            return (
              <DroppableColumn
                key={column.id}
                column={column}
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
