import { describe, expect, it } from 'vitest'
import { formatShareChange } from './format'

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
