import { useState } from 'react'
import type { Member } from '../types'

const initialsOf = (name: string) =>
  name
    .split(/[\s._-]+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]!.toUpperCase())
    .join('') || '?'

export function Avatar({ member, size = 28 }: { member?: Member; size?: number }) {
  const [failed, setFailed] = useState(false)
  const style = { width: size, height: size, fontSize: Math.round(size * 0.42) }
  if (!member) {
    return (
      <span className="avatar empty" style={style} title="Unassigned" aria-label="Unassigned">
        –
      </span>
    )
  }
  if (member.avatar_url && !failed) {
    return (
      <img
        className="avatar"
        src={member.avatar_url}
        alt={member.display_name}
        title={member.display_name}
        width={size}
        height={size}
        referrerPolicy="no-referrer"
        onError={() => setFailed(true)}
      />
    )
  }
  return (
    <span
      className="avatar"
      style={{ ...style, background: `hsl(${(member.id * 67) % 360} 55% 45%)` }}
      title={member.display_name}
      aria-label={member.display_name}
    >
      {initialsOf(member.display_name)}
    </span>
  )
}
