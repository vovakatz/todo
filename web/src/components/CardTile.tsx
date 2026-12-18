import type { CSSProperties, HTMLAttributes, Ref } from 'react'
import { tagStyle } from '../theme'
import { formatDeadline, isOverdue, todayLocal } from '../dates'
import type { Card, Column, Member, Priority } from '../types'
import { Avatar } from './Avatar'

export interface CardTileProps {
  card: Card
  column: Column
  priority?: Priority
  assignee?: Member
  onOpen: (card: Card) => void
  /** Drag-and-drop wiring (Task 12). */
  dragRef?: Ref<HTMLDivElement>
  dragProps?: HTMLAttributes<HTMLDivElement>
  dragStyle?: CSSProperties
  dragging?: boolean
}

export function CardTile({
  card, column, priority, assignee, onOpen,
  dragRef, dragProps, dragStyle, dragging,
}: CardTileProps) {
  const overdue = isOverdue(card.deadline, column.counts_as_done, todayLocal())
  return (
    <div
      ref={dragRef}
      role="button"
      tabIndex={0}
      data-card-id={card.id}
      {...dragProps}
      className={['card', column.counts_as_done && 'done', dragging && 'dragging'].filter(Boolean).join(' ')}
      style={dragStyle}
      onClick={() => onOpen(card)}
      onKeyDown={(e) => {
        if (e.key === 'Enter') onOpen(card)
        dragProps?.onKeyDown?.(e)
      }}
    >
      <span className="card-title-row">
        <span className="card-title">{card.title}</span>
        {column.counts_as_done && (
          <span className="tick" aria-hidden="true">
            ✓
          </span>
        )}
      </span>
      <span className="card-meta">
        {priority && (
          <span className="tag priority" style={tagStyle(priority.color)}>
            {priority.name}
          </span>
        )}
        {card.deadline && (
          <span className={overdue ? 'tag deadline overdue' : 'tag deadline'}>
            {overdue ? 'Overdue · ' : ''}
            {formatDeadline(card.deadline)}
          </span>
        )}
        <Avatar member={assignee} size={24} />
      </span>
    </div>
  )
}
