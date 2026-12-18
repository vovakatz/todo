// Mirrors the server's JSON (server/app/api/schemas.py).

export interface Member {
  id: number
  email: string
  display_name: string
  avatar_url: string | null
  is_admin: boolean
  active: boolean
  last_login_at: string | null
}

export interface Priority {
  id: number
  name: string
  rank: number
  color: string | null
  is_default: boolean
}

export interface Column {
  id: number
  name: string
  position: number
  counts_as_done: boolean
  color: string
}

export interface Card {
  id: number
  title: string
  description: string | null
  deadline: string | null // YYYY-MM-DD
  priority_id: number
  assignee_id: number | null
  column_id: number
  position: number
  version: number
  created_by_id: number
  created_at: string // ISO-8601 with offset
}

export interface Board {
  columns: Column[]
  priorities: Priority[]
  members: Member[]
  cards: Card[]
}
