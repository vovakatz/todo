import { useEffect, useRef, useState } from 'react'
import { api, ApiError } from '../api'
import type { Column } from '../types'

interface Props {
  column: Column
  cardCount: number
  otherColumns: Column[]
  onClose: () => void
  onDone: () => void
}

export function RemoveColumnDialog({ column, cardCount, otherColumns, onClose, onDone }: Props) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const [destination, setDestination] = useState(otherColumns[0]?.id ?? 0)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    const dialog = dialogRef.current
    if (dialog && !dialog.open) dialog.showModal()
  }, [])

  const remove = async () => {
    setBusy(true)
    setError(null)
    try {
      const query = cardCount > 0 ? `?move_cards_to=${destination}` : ''
      await api('DELETE', `/api/columns/${column.id}${query}`)
      onDone()
      onClose()
    } catch (e) {
      setError(e instanceof ApiError ? e.detail : 'Something went wrong. Try again.')
    } finally {
      setBusy(false)
    }
  }

  return (
    <dialog
      ref={dialogRef}
      className="dialog small"
      aria-label={`Remove ${column.name}`}
      onCancel={(e) => {
        e.preventDefault()
        if (!busy) onClose()
      }}
    >
      <div className="dialog-body">
        <h2 className="dialog-title">Remove “{column.name}”?</h2>
        {cardCount > 0 ? (
          <label className="field">
            <span>
              Move its {cardCount} {cardCount === 1 ? 'card' : 'cards'} to:
            </span>
            <select
              id="remove-destination"
              value={destination}
              onChange={(e) => setDestination(Number(e.target.value))}
            >
              {otherColumns.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name}
                </option>
              ))}
            </select>
          </label>
        ) : (
          <p className="created">The column is empty.</p>
        )}
        {error && (
          <p className="form-error" role="alert">
            {error}
          </p>
        )}
      </div>
      <div className="dialog-actions">
        <span className="actions-group">
          <button type="button" className="button" onClick={onClose} disabled={busy}>
            Cancel
          </button>
          <button type="button" className="button danger" onClick={remove} disabled={busy}>
            Remove column
          </button>
        </span>
      </div>
    </dialog>
  )
}
