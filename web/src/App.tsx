import { useCallback, useEffect, useState } from 'react'
import { api, setUnauthorizedHandler } from './api'
import { Board } from './components/Board'
import { Header } from './components/Header'
import { Settings } from './components/Settings'
import { SignIn } from './components/SignIn'
import type { Member } from './types'

type View = 'board' | 'settings'
type Status = 'loading' | 'signed-out' | 'ready' | 'error'

const viewFromPath = (): View => (location.pathname === '/settings' ? 'settings' : 'board')

export default function App() {
  const [appName, setAppName] = useState('Family ToDo')
  const [me, setMe] = useState<Member | null>(null)
  const [status, setStatus] = useState<Status>('loading')
  const [view, setView] = useState<View>(viewFromPath)

  useEffect(() => {
    setUnauthorizedHandler(() => {
      setMe(null)
      setStatus('signed-out')
    })
    api<{ app_name: string }>('GET', '/api/config')
      .then((c) => {
        setAppName(c.app_name)
        document.title = c.app_name
      })
      .catch(() => {})
    api<Member>('GET', '/api/me')
      .then((m) => {
        setMe(m)
        setStatus('ready')
      })
      .catch((e) => setStatus(e.status === 401 ? 'signed-out' : 'error'))
    const onPop = () => setView(viewFromPath())
    window.addEventListener('popstate', onPop)
    return () => window.removeEventListener('popstate', onPop)
  }, [])

  const navigate = useCallback((next: View) => {
    history.pushState(null, '', next === 'settings' ? '/settings' : '/')
    setView(next)
  }, [])

  const refreshMe = useCallback(() => {
    api<Member>('GET', '/api/me')
      .then(setMe)
      .catch(() => {})
  }, [])

  const signOut = useCallback(async () => {
    try {
      await api('POST', '/auth/logout', {})
    } finally {
      location.assign('/')
    }
  }, [])

  if (status === 'loading') return <div className="loading">Loading…</div>
  if (status === 'error')
    return (
      <div className="loading">
        Can't reach the board right now.{' '}
        <button className="button" onClick={() => location.reload()}>
          Try again
        </button>
      </div>
    )
  if (status === 'signed-out' || !me) return <SignIn appName={appName} />

  return (
    <div className="app">
      <Header appName={appName} me={me} onNavigate={navigate} onSignOut={signOut} />
      <main className="main">
        {view === 'settings' && me.is_admin ? (
          <Settings me={me} onBack={() => navigate('board')} onMeChanged={refreshMe} />
        ) : (
          <Board me={me} />
        )}
      </main>
    </div>
  )
}
