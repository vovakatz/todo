// Deadlines are plain calendar dates ("YYYY-MM-DD"). Never run them through
// `new Date("YYYY-MM-DD")` (that's UTC midnight, the day before west of UTC).

const pad = (n: number) => String(n).padStart(2, '0')

export function todayLocal(now: Date = new Date()): string {
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
}

export function isOverdue(deadline: string | null, countsAsDone: boolean, today: string): boolean {
  return deadline !== null && !countsAsDone && deadline < today
}

export function formatDeadline(deadline: string, locale?: string): string {
  const [y, m, d] = deadline.split('-').map(Number)
  return new Date(y, m - 1, d).toLocaleDateString(locale, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
  })
}

export function formatCreatedAt(iso: string, locale?: string): string {
  return new Date(iso).toLocaleString(locale, {
    month: 'short',
    day: 'numeric',
    year: 'numeric',
    hour: 'numeric',
    minute: '2-digit',
  })
}
