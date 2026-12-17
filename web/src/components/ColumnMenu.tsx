import { useCallback, useRef, useState } from 'react'
import { api, ApiError } from '../api'
import type { Column } from '../types'
import { useDismiss } from '../useDismiss'
import { RemoveColumnDialog } from './RemoveColumnDialog'
import { TextPromptDialog } from './TextPromptDialog'

interface Props {
  column: Column
  allColumns: Column[]
  cardCount: number
  onChanged: () => void
  onError: (message: string) => void
}

export function ColumnMenu({ column, allColumns, cardCount, onChanged, onError }: Props) {
  const [open, setOpen] = useState(false)
  const [dialog, setDialog] = useState<'rename' | 'remove' | null>(null)
  const ref = useRef<HTMLDivElement>(null)
  useDismiss(ref, open, useCallback(() => setOpen(false), []))

  const index = allColumns.findIndex((c) => c.id === column.id)
  const isFirst = index === 0
  const isLast = index === allColumns.length - 1

  const act = async (fn: () => Promise<unknown>) => {
    setOpen(false)
    try {
      await fn()
      onChanged()
    } catch (e) {
      onError(e instanceof ApiError ? e.detail : 'Something went wrong. Try again.')
    }
  }

  return (
    <div className="menu" ref={ref}>
      <button
        className="icon-button"
        aria-label={`Column options for ${column.name}`}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen(!open)}
      >
        <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true">
          <circle cx="4" cy="10" r="1.8" fill="currentColor" />
          <circle cx="10" cy="10" r="1.8" fill="currentColor" />
          <circle cx="16" cy="10" r="1.8" fill="currentColor" />
        </svg>
      </button>
      {open && (
        <div className="menu-list" role="menu">
          <button role="menuitem" onClick={() => (setOpen(false), setDialog('rename'))}>
            Rename
          </button>
          <button
            role="menuitem"
            disabled={isFirst}
            onClick={() => act(() => api('POST', `/api/columns/${column.id}/move`, { direction: 'left' }))}
          >
            Move left
          </button>
          <button
            role="menuitem"
            disabled={isLast}
            onClick={() => act(() => api('POST', `/api/columns/${column.id}/move`, { direction: 'right' }))}
          >
            Move right
          </button>
          <button
            role="menuitemcheckbox"
            aria-checked={column.counts_as_done}
            onClick={() =>
              act(() => api('PATCH', `/api/columns/${column.id}`, { counts_as_done: !column.counts_as_done }))
            }
          >
            <span className="check">{column.counts_as_done ? '✓' : ''}</span>
            Counts as done
          </button>
          {allColumns.length > 1 && (
            <button role="menuitem" className="danger" onClick={() => (setOpen(false), setDialog('remove'))}>
              Remove
            </button>
          )}
        </div>
      )}
      {dialog === 'rename' && (
        <TextPromptDialog
          title="Rename column"
          label="Column name"
          initial={column.name}
          maxLength={50}
          submitLabel="Rename"
          onSubmit={async (name) => {
            await api('PATCH', `/api/columns/${column.id}`, { name })
            onChanged()
          }}
          onClose={() => setDialog(null)}
        />
      )}
      {dialog === 'remove' && (
        <RemoveColumnDialog
          column={column}
          cardCount={cardCount}
          otherColumns={allColumns.filter((c) => c.id !== column.id)}
          onClose={() => setDialog(null)}
          onDone={onChanged}
        />
      )}
    </div>
  )
}
