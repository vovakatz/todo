import { useEffect, useRef, useState } from 'react'
import { ApiError } from '../api'

interface Props {
  title: string
  label: string
  initial: string
  maxLength: number
  submitLabel: string
  onSubmit: (value: string) => Promise<void>
  onClose: () => void
}

export function TextPromptDialog({ title, label, initial, maxLength, submitLabel, onSubmit, onClose }: Props) {
  const dialogRef = useRef<HTMLDialogElement>(null)
  const [value, setValue] = useState(initial)
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    const dialog = dialogRef.current
    if (dialog && !dialog.open) dialog.showModal()
  }, [])

  const submit = async () => {
    const trimmed = value.trim()
    if (!trimmed) {
      setError('Enter a name.')
      return
    }
    setBusy(true)
    setError(null)
    try {
      await onSubmit(trimmed)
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
      aria-label={title}
      onCancel={(e) => {
        e.preventDefault()
        if (!busy) onClose()
      }}
    >
      <form
        className="dialog-form"
        onSubmit={(e) => {
          e.preventDefault()
          void submit()
        }}
      >
        <div className="dialog-body">
          <h2 className="dialog-title">{title}</h2>
          <label className="field">
            <span>{label}</span>
            <input
              id="prompt-value"
              value={value}
              maxLength={maxLength}
              autoFocus
              onChange={(e) => setValue(e.target.value)}
            />
          </label>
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
            <button type="submit" className="button primary" disabled={busy}>
              {submitLabel}
            </button>
          </span>
        </div>
      </form>
    </dialog>
  )
}
