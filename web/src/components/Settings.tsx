import { useCallback, useEffect, useState } from 'react'
import { api, ApiError } from '../api'
import { formatCreatedAt } from '../dates'
import type { Member } from '../types'
import { Avatar } from './Avatar'

interface Props {
  me: Member
  onBack: () => void
  /** The signed-in member's own record changed (e.g. they gave up admin). */
  onMeChanged: () => void
}

export function Settings({ me, onBack, onMeChanged }: Props) {
  const [members, setMembers] = useState<Member[] | null>(null)
  const [email, setEmail] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)
  const [confirming, setConfirming] = useState<number | null>(null)

  const load = useCallback(async () => {
    try {
      setMembers(await api<Member[]>('GET', '/api/members'))
    } catch (e) {
      if (!(e instanceof ApiError && e.status === 401)) setError("Can't load the family list.")
    }
  }, [])

  useEffect(() => {
    void load()
  }, [load])

  const run = async (fn: () => Promise<unknown>, after?: () => void) => {
    setBusy(true)
    setError(null)
    try {
      await fn()
      after?.()
      await load()
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) return
      setError(e instanceof ApiError ? e.detail : 'Something went wrong. Try again.')
    } finally {
      setBusy(false)
    }
  }

  const add = () => {
    const value = email.trim()
    if (!value) return
    void run(() => api('POST', '/api/members', { email: value }), () => setEmail(''))
  }

  return (
    <div className="settings">
      <div className="settings-inner">
        <button className="link-button" onClick={onBack}>
          ← Back to the board
        </button>
        <h1>Family members</h1>
        <p className="created">
          Only these Google accounts can sign in. Removing someone signs them out; their cards stay.
        </p>

        <form
          className="add-member"
          onSubmit={(e) => {
            e.preventDefault()
            add()
          }}
        >
          <label className="field">
            <span>Add a family member's Google email</span>
            <input
              id="member-email"
              type="email"
              inputMode="email"
              autoComplete="off"
              placeholder="name@gmail.com"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </label>
          <button type="submit" className="button primary" disabled={busy || !email.trim()}>
            Add
          </button>
        </form>

        {error && (
          <p className="form-error" role="alert">
            {error}
          </p>
        )}

        {members === null ? (
          <p className="created">Loading…</p>
        ) : (
          <ul className="member-list">
            {members.map((m) => (
              <li key={m.id} className="member">
                <Avatar member={m} size={40} />
                <div className="member-info">
                  <strong>
                    {m.display_name}
                    {m.id === me.id ? ' (you)' : ''}
                  </strong>
                  <span>{m.email}</span>
                  <span className="created">
                    Last sign-in: {m.last_login_at ? formatCreatedAt(m.last_login_at) : 'Never'}
                  </span>
                </div>
                {confirming === m.id ? (
                  <div className="member-actions">
                    <span className="confirm-text">Remove {m.display_name}?</span>
                    <button className="button" onClick={() => setConfirming(null)} disabled={busy}>
                      Cancel
                    </button>
                    <button
                      className="button danger"
                      disabled={busy}
                      onClick={() =>
                        void run(
                          () => api('DELETE', `/api/members/${m.id}`),
                          () => setConfirming(null),
                        )
                      }
                    >
                      Remove
                    </button>
                  </div>
                ) : (
                  <div className="member-actions">
                    <label className="toggle">
                      <input
                        type="checkbox"
                        id={`admin-${m.id}`}
                        checked={m.is_admin}
                        disabled={busy}
                        onChange={() =>
                          void run(
                            () => api('PATCH', `/api/members/${m.id}`, { is_admin: !m.is_admin }),
                            m.id === me.id ? onMeChanged : undefined,
                          )
                        }
                      />
                      Admin
                    </label>
                    <button className="button danger" onClick={() => setConfirming(m.id)} disabled={busy}>
                      Remove
                    </button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  )
}
