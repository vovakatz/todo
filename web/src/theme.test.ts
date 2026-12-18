import { describe, expect, it } from 'vitest'
import { tagStyle } from './theme'

describe('tagStyle', () => {
  it('picks readable text', () => {
    expect(tagStyle('#d93025')).toEqual({ background: '#d93025', color: '#ffffff' })
    expect(tagStyle('#f29900').color).toBe('#1f2a37')
    expect(tagStyle('#9aa0a6').color).toBe('#1f2a37')
    expect(tagStyle(null)).toEqual({ background: '#fffaf1', color: '#1f2a37' })
    expect(tagStyle('#ffffff').color).toBe('#1f2a37')
  })
})
