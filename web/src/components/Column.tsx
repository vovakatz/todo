import type { CSSProperties, ReactNode, Ref } from 'react'
import type { Card, Column as ColumnT } from '../types'

interface Props {
  column: ColumnT
  /** Column background; becomes --col-bg. */
  color: string
  cards: Card[]
  renderCard: (card: Card) => ReactNode
  onAddCard: (columnId: number) => void
  /** Admin menu on the header (Task 13). */
  headerExtra?: ReactNode
  /** Drop target for the list body, so empty columns accept cards (Task 12). */
  bodyRef?: Ref<HTMLDivElement>
  dropActive?: boolean
}

export function Column({ column, color, cards, renderCard, onAddCard, headerExtra, bodyRef, dropActive }: Props) {
  return (
    <section
      className="column"
      aria-label={column.name}
      data-column-id={column.id}
      style={{ ['--col-bg' as string]: color } as CSSProperties}
    >
      <header className="column-header">
        <h2>{column.name}</h2>
        <span className="count" aria-label={`${cards.length} cards`}>
          {cards.length}
        </span>
        {headerExtra}
      </header>
      <div ref={bodyRef} className={dropActive ? 'column-body drop-active' : 'column-body'}>
        {cards.map(renderCard)}
        {cards.length === 0 && <p className="empty">No cards yet</p>}
      </div>
      <button className="add-card" onClick={() => onAddCard(column.id)}>
        + Add card
      </button>
    </section>
  )
}
