export const COLUMN_COLORS: readonly string[] = [
  '#93d2ca',
  '#c9b8ef',
  '#bcdba3',
  '#a8c8f0',
  '#f2b8d4',
]

const INK = '#1f2a37'
const WHITE = '#ffffff'
const NO_COLOR_BACKGROUND = '#fffaf1'

export function columnColor(index: number): string {
  return COLUMN_COLORS[index % COLUMN_COLORS.length]
}

function luminance(hex: string): number {
  const channel = (start: number) => {
    const c = parseInt(hex.slice(start, start + 2), 16) / 255
    return c <= 0.03928 ? c / 12.92 : ((c + 0.055) / 1.055) ** 2.4
  }
  return 0.2126 * channel(1) + 0.7152 * channel(3) + 0.0722 * channel(5)
}

function contrast(a: string, b: string): number {
  const la = luminance(a)
  const lb = luminance(b)
  return (Math.max(la, lb) + 0.05) / (Math.min(la, lb) + 0.05)
}

export function tagStyle(color: string | null): { background: string; color: string } {
  if (color === null) return { background: NO_COLOR_BACKGROUND, color: INK }
  return {
    background: color,
    color: contrast(color, WHITE) > contrast(color, INK) ? WHITE : INK,
  }
}
