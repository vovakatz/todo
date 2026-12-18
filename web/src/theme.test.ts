import { describe, expect, it } from 'vitest'
import { COLUMN_COLORS, columnColor, tagStyle } from './theme'

function hsl(hex: string): { h: number; s: number; l: number } {
  const r = parseInt(hex.slice(1, 3), 16) / 255
  const g = parseInt(hex.slice(3, 5), 16) / 255
  const b = parseInt(hex.slice(5, 7), 16) / 255
  const max = Math.max(r, g, b)
  const min = Math.min(r, g, b)
  const l = (max + min) / 2
  const d = max - min
  if (d === 0) return { h: 0, s: 0, l }
  const s = d / (1 - Math.abs(2 * l - 1))
  let h: number
  if (max === r) h = ((g - b) / d) % 6
  else if (max === g) h = (b - r) / d + 2
  else h = (r - g) / d + 4
  h *= 60
  if (h < 0) h += 360
  return { h, s, l }
}

describe('columnColor', () => {
  it('cycles through the five pastels', () => {
    expect(columnColor(0)).toBe('#93d2ca')
    expect(columnColor(1)).toBe('#c9b8ef')
    expect(columnColor(3)).toBe('#a9cff0')
    expect(columnColor(4)).toBe('#f2b8d4')
    expect(columnColor(5)).toBe('#93d2ca')
    expect(columnColor(7)).toBe('#bcdba3')
    for (let i = 0; i <= 20; i++) {
      expect(columnColor(i)).not.toBe(columnColor(i + 1))
    }
  })

  it('column colours stay clear of priority-like hues', () => {
    expect(COLUMN_COLORS).toHaveLength(5)
    for (const hex of COLUMN_COLORS) {
      const { h, s } = hsl(hex)
      expect(s).toBeGreaterThanOrEqual(0.4)
      expect(h < 0 || h > 60).toBe(true)
      expect(h >= 340 && h <= 360).toBe(false)
      expect(['#fbc54b', '#f7bba5', '#fffaf1']).not.toContain(hex)
    }
  })
})

describe('tagStyle', () => {
  it('picks readable text', () => {
    expect(tagStyle('#d93025')).toEqual({ background: '#d93025', color: '#ffffff' })
    expect(tagStyle('#f29900').color).toBe('#1f2a37')
    expect(tagStyle('#9aa0a6').color).toBe('#1f2a37')
    expect(tagStyle(null)).toEqual({ background: '#fffaf1', color: '#1f2a37' })
    expect(tagStyle('#ffffff').color).toBe('#1f2a37')
  })
})
