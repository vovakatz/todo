import { useEffect, useMemo, useRef, useState } from 'react'
import { api, ApiError } from '../api'
import { formatCreatedAt } from '../dates'
import type { Board, Card } from '../types'

const TITLE_MAX = 200
const DESCRIPTION_MAX = 5000

interface Form {
  title: string
  description: string
  deadline: string
  priority_id: number
  assignee_id: number | null
  column_id: number
}

type Props = {
  board: Board
  onClose: () => void
  onSaved: () => void
} & ({ mode: 'create'; columnId: number } | { mode: 'edit'; card: Card })

type Status = 'editing' | 'conflict' | 'deleted' | 'confirm-delete'

const fromCard = (c: Card): Form => ({
  title: c.title,
  description: c.description ?? '',
  deadline: c.deadline ?? '',
  priority_id: c.priority_id,
  assignee_id: c.assignee_id,
  column_id: c.column_id,
})

export function CardDialog(props: Props) {
  const { board, onClose, onSaved } = props
  const dialogRef = useRef<HTMLDialogElement>(null)
  const defaultPriority = board.priorities.find((p) => p.is_default) ?? board.priorities[0]
  const [base, setBase] = useState<Card | null>(props.mode === 'edit' ? props.card : null)
  const [form, setForm] = useState<Form>(() =>
    props.mode === 'edit'
      ? fromCard(props.card)
      : {
          title: '',
          description: '',
          deadline: '',
          priority_id: defaultPriority.id,
          assignee_id: null,
          column_id: props.columnId,
        },
  )
  const [status, setStatus] = useState<Status>('editing')
  const [error, setError] = useState<string | null>(null)
  const [conflictText, setConflictText] = useState('')
  const [busy, setBusy] = useState(false)

  useEffect(() => {
    const dialog = dialogRef.current
    if (dialog && !dialog.open) dialog.showModal()
  }, [])

  const membersById = useMemo(() => new Map(board.members.map((m) => [m.id, m])), [board.members])
  const activeMembers = board.members.filter((m) => m.active)
  const currentAssignee = form.assignee_id ? membersById.get(form.assignee_id) : undefined
  const creator = base ? membersById.get(base.created_by_id) : undefined

  const set = <K extends keyof Form>(key: K, value: Form[K]) => setForm((f) => ({ ...f, [key]: value }))

  const fail = (e: unknown) => {
    if (e instanceof ApiError && e.status === 409) {
      setConflictText(e.detail)
      setStatus('conflict')
    } else if (e instanceof ApiError && e.status === 404) {
      setStatus('deleted')
    } else {
      setError(e instanceof ApiError ? e.detail : 'Something went wrong. Try again.')
    }
  }

  const run = async (action: () => Promise<void>) => {
    setBusy(true)
    setError(null)
    try {
      await action()
    } catch (e) {
      fail(e)
    } finally {
      setBusy(false)
    }
  }

  const save = () =>
    run(async () => {
      const title = form.title.trim()
      if (!title) {
        setError('Give the card a title.')
        return
      }
      const description = form.description.trim() ? form.description : null
      const deadline = form.deadline || null
      if (props.mode === 'create') {
        await api('POST', '/api/cards', {
          title,
          description,
          deadline,
          priority_id: form.priority_id,
          assignee_id: form.assignee_id,
          column_id: form.column_id,
        })
      } else if (base) {
        const original = fromCard(base)
        const changes: Record<string, unknown> = {}
        if (title !== original.title) changes.title = title
        if (description !== (original.description || null)) changes.description = description
        if (deadline !== (original.deadline || null)) changes.deadline = deadline
        if (form.priority_id !== original.priority_id) changes.priority_id = form.priority_id
        if (form.assignee_id !== original.assignee_id) changes.assignee_id = form.assignee_id
        if (form.column_id !== original.column_id) changes.column_id = form.column_id
        if (Object.keys(changes).length > 0) {
          await api('PATCH', `/api/cards/${base.id}`, { version: base.version, ...changes })
        }
      }
      onSaved()
      onClose()
    })

  const getLatest = () =>
    run(async () => {
      if (!base) return
      const latest = await api<Card>('GET', `/api/cards/${base.id}`)
      setBase(latest)
      setForm(fromCard(latest))
      setStatus('editing')
    })

  const remove = () =>
    run(async () => {
      if (!base) return
      await api('DELETE', `/api/cards/${base.id}?version=${base.version}`)
      onSaved()
      onClose()
    })

  const isEdit = props.mode === 'edit'
  return (
    <dialog
      ref={dialogRef}
      className="dialog"
      aria-label={isEdit ? 'Edit card' : 'New card'}
      onCancel={(e) => {
        e.preventDefault()
        if (!busy) onClose()
      }}
    >
      {status === 'deleted' ? (
        <>
          <div className="dialog-body">
            <p className="notice">This card was deleted</p>
          </div>
          <div className="dialog-actions">
            <span />
            <button className="button primary" onClick={onClose}>
              Close
            </button>
          </div>
        </>
      ) : (
      <form
        className="dialog-form"
        onSubmit={(e) => {
          e.preventDefault()
          void save()
        }}
      >
        <div className="dialog-body">
          <h2 className="dialog-title">{isEdit ? 'Card' : 'New card'}</h2>

          {status === 'conflict' && (
            <div className="notice warn" role="alert">
              <p>{conflictText}</p>
              <button type="button" className="button" onClick={getLatest} disabled={busy}>
                Get latest version
              </button>
            </div>
          )}

          <label className="field">
            <span>Title</span>
            <input
              id="card-title"
              value={form.title}
              maxLength={TITLE_MAX}
              required
              autoFocus={!isEdit}
              onChange={(e) => set('title', e.target.value.replace(/[\r\n]+/g, ' '))}
            />
          </label>

          <label className="field">
            <span>Description</span>
            <textarea
              id="card-description"
              rows={4}
              maxLength={DESCRIPTION_MAX}
              value={form.description}
              onChange={(e) => set('description', e.target.value)}
            />
          </label>

          <div className="field-row">
            <label className="field">
              <span>Deadline</span>
              <input
                id="card-deadline"
                type="date"
                value={form.deadline}
                onChange={(e) => set('deadline', e.target.value)}
              />
            </label>
            <label className="field">
              <span>Priority</span>
              <select
                id="card-priority"
                value={form.priority_id}
                onChange={(e) => set('priority_id', Number(e.target.value))}
              >
                {board.priorities.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>
          </div>

          <div className="field-row">
            <label className="field">
              <span>Assignee</span>
              <select
                id="card-assignee"
                value={form.assignee_id ?? ''}
                onChange={(e) => set('assignee_id', e.target.value ? Number(e.target.value) : null)}
              >
                <option value="">Unassigned</option>
                {currentAssignee && !currentAssignee.active && (
                  <option value={currentAssignee.id} disabled>
                    {currentAssignee.display_name} (no longer on the list)
                  </option>
                )}
                {activeMembers.map((m) => (
                  <option key={m.id} value={m.id}>
                    {m.display_name}
                  </option>
                ))}
              </select>
            </label>
            <label className="field">
              <span>Column</span>
              <select
                id="card-column"
                value={form.column_id}
                onChange={(e) => set('column_id', Number(e.target.value))}
              >
                {board.columns.map((c) => (
                  <option key={c.id} value={c.id}>
                    {c.name}
                  </option>
                ))}
              </select>
            </label>
          </div>

          {base && (
            <p className="created">
              Created by {creator?.display_name ?? 'someone'} · {formatCreatedAt(base.created_at)}
            </p>
          )}

          {error && (
            <p className="form-error" role="alert">
              {error}
            </p>
          )}
        </div>

        {status === 'confirm-delete' ? (
          <div className="dialog-actions">
            <span className="confirm-text">Delete this card?</span>
            <span className="actions-group">
              <button type="button" className="button" onClick={() => setStatus('editing')} disabled={busy}>
                Cancel
              </button>
              <button type="button" className="button danger" onClick={remove} disabled={busy}>
                Delete
              </button>
            </span>
          </div>
        ) : (
          <div className="dialog-actions">
            {isEdit ? (
              <button
                type="button"
                className="button danger"
                onClick={() => setStatus('confirm-delete')}
                disabled={busy || status === 'conflict'}
              >
                Delete
              </button>
            ) : (
              <span />
            )}
            <span className="actions-group">
              <button type="button" className="button" onClick={onClose} disabled={busy}>
                Cancel
              </button>
              <button type="submit" className="button primary" disabled={busy || status === 'conflict'}>
                {isEdit ? 'Save' : 'Add card'}
              </button>
            </span>
          </div>
        )}
      </form>
      )}
    </dialog>
  )
}
