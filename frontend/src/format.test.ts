import { describe, expect, it } from 'vitest'
import { formatKilometres, formatRange, formatShareChange } from './format'

describe('a share with its direction', () => {
  it('writes a plus sign above zero', () => {
    expect(formatShareChange(0.048)).toBe('+4.8%')
  })

  it('writes a real minus sign below zero', () => {
    expect(formatShareChange(-0.016018306636155565)).toBe('−1.6%')
  })

  it('writes no sign at zero, nor on a value that rounds to it', () => {
    expect(formatShareChange(0)).toBe('0%')
    expect(formatShareChange(-0.00001)).toBe('0%')
  })

  it('writes no decimal where there is none', () => {
    expect(formatShareChange(0.1)).toBe('+10%')
  })
})

describe('a distance in kilometres, as the server gives it', () => {
  it('writes every decimal it has, up to the metre', () => {
    expect(formatKilometres(120.5)).toBe('120.5 km')
    expect(formatKilometres(42.195)).toBe('42.195 km')
  })

  it('writes no decimal where there is none', () => {
    expect(formatKilometres(100)).toBe('100 km')
  })

  it('groups the thousands', () => {
    expect(formatKilometres(1000)).toBe('1,000 km')
  })
})

describe('a range of whole numbers, as the server gives it', () => {
  it('writes the low end first, an en dash between, and the unit once', () => {
    expect(formatRange(240, 265, ' W')).toBe('240–265 W')
    expect(formatRange(112, 133, ' bpm')).toBe('112–133 bpm')
    expect(formatRange(96, 106, '%')).toBe('96–106%')
  })

  it('writes one number when both ends are the same', () => {
    expect(formatRange(250, 250, ' W')).toBe('250 W')
    expect(formatRange(75, 75, '%')).toBe('75%')
  })

  it('groups the thousands', () => {
    expect(formatRange(1000, 1200, ' W')).toBe('1,000–1,200 W')
  })
})
