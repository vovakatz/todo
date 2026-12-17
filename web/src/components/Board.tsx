import { useMemo } from 'react'
import { sortColumnCards } from '../ordering'
import type { Card, Member } from '../types'
import { useBoard } from '../useBoard'
import { CardTile } from './CardTile'
import { Column } from './Column'

export function Board({ me }: { me: Member }) {
  const { board, error } = useBoard()

  const lookups = useMemo(() => {
    if (!board) return null
    const priorities = new Map(board.priorities.map((p) => [p.id, p]))
    const members = new Map(board.members.map((m) => [m.id, m]))
    const topRank = Math.min(...board.priorities.map((p) => p.rank))
    const rankOf = (priorityId: number) => priorities.get(priorityId)?.rank ?? Number.MAX_SAFE_INTEGER
    return { priorities, members, topRank, rankOf }
  }, [board])

  if (!board || !lookups) {
    return <div className="loading">{error ?? 'Loading the board…'}</div>
  }

  const openCard = (_card: Card) => {}
  const addCard = (_columnId: number) => {}
  void me

  return (
    <>
      {error && <div className="banner">{error}</div>}
      <div className="board">
        {board.columns.map((column) => {
          const cards = sortColumnCards(board.cards, column.id, lookups.rankOf)
          return (
            <Column
              key={column.id}
              column={column}
              cards={cards}
              onAddCard={addCard}
              renderCard={(card) => {
                const priority = lookups.priorities.get(card.priority_id)
                return (
                  <CardTile
                    key={card.id}
                    card={card}
                    column={column}
                    priority={priority}
                    assignee={card.assignee_id ? lookups.members.get(card.assignee_id) : undefined}
                    showPriorityName={priority?.rank === lookups.topRank}
                    onOpen={openCard}
                  />
                )
              }}
            />
          )
        })}
      </div>
    </>
  )
}
