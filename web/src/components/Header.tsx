import { useEffect, useRef, useState } from 'react'
import type { Member } from '../types'

interface Props {
  appName: string
  me: Member
  onNavigate: (view: 'board' | 'settings') => void
  onSignOut: () => void
}

export function Header({ appName, me, onNavigate, onSignOut }: Props) {
  const [open, setOpen] = useState(false)
  const menuRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    const close = (e: PointerEvent) => {
      if (!menuRef.current?.contains(e.target as Node)) setOpen(false)
    }
    const escape = (e: KeyboardEvent) => e.key === 'Escape' && setOpen(false)
    document.addEventListener('pointerdown', close)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('pointerdown', close)
      document.removeEventListener('keydown', escape)
    }
  }, [open])

  const go = (view: 'board' | 'settings') => {
    setOpen(false)
    onNavigate(view)
  }

  return (
    <header className="header">
      <button className="app-name" onClick={() => go('board')}>
        {appName}
      </button>
      <div className="menu" ref={menuRef}>
        <button
          className="menu-button"
          aria-haspopup="menu"
          aria-expanded={open}
          onClick={() => setOpen(!open)}
        >
          <span className="menu-name">{me.display_name}</span>
          <svg width="20" height="20" viewBox="0 0 20 20" aria-hidden="true">
            <path d="M3 5h14M3 10h14M3 15h14" stroke="currentColor" strokeWidth="2" strokeLinecap="round" />
          </svg>
        </button>
        {open && (
          <div className="menu-list" role="menu">
            <button role="menuitem" onClick={() => go('board')}>
              Board
            </button>
            {me.is_admin && (
              <button role="menuitem" onClick={() => go('settings')}>
                Family members
              </button>
            )}
            <button role="menuitem" onClick={onSignOut}>
              Sign out
            </button>
          </div>
        )}
      </div>
    </header>
  )
}
