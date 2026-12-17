import type { CSSProperties, HTMLAttributes, Ref } from 'react'
import { formatDeadline, isOverdue, todayLocal } from '../dates'
import type { Card, Column, Member, Priority } from '../types'
import { Avatar } from './Avatar'

export interface CardTileProps {
  card: Card
  column: Column
  priority?: Priority
  assignee?: Member
  /** The card's priority is the board's most urgent one: show its name. */
  showPriorityName: boolean
  onOpen: (card: Card) => void
  /** Drag-and-drop wiring (Task 12). */
  dragRef?: Ref<HTMLDivElement>
  dragProps?: HTMLAttributes<HTMLDivElement>
  dragStyle?: CSSProperties
  dragging?: boolean
}

export function CardTile({
  card, column, priority, assignee, showPriorityName, onOpen,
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
      className={dragging ? 'card dragging' : 'card'}
      style={{ ...dragStyle, ['--stripe' as string]: priority?.color ?? 'transparent' }}
      onClick={() => onOpen(card)}
      onKeyDown={(e) => {
        if (e.key === 'Enter') onOpen(card)
        dragProps?.onKeyDown?.(e)
      }}
    >
      {showPriorityName && priority && (
        <span className="card-flag" style={{ color: priority.color ?? undefined }}>
          {priority.name}
        </span>
      )}
      <span className="card-title">{card.title}</span>
      <span className="card-meta">
        {card.deadline ? (
          <span className={overdue ? 'deadline overdue' : 'deadline'}>
            {overdue ? 'Overdue · ' : ''}
            {formatDeadline(card.deadline)}
          </span>
        ) : (
          <span />
        )}
        <Avatar member={assignee} size={24} />
      </span>
    </div>
  )
}
