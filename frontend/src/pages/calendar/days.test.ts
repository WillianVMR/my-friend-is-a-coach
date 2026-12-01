import { describe, expect, it } from 'vitest'
import { itIs } from '../../test/clock'
import { monthOf, readDay, shiftDays, shiftMonths, today } from './days'

describe('the days the Calendar asks for', () => {
  it('knows the first and the last day of a month', () => {
    expect(monthOf('2026-11-24')).toEqual({
      first: '2026-11-01',
      last: '2026-11-30',
    })
    expect(monthOf('2026-12-31')).toEqual({
      first: '2026-12-01',
      last: '2026-12-31',
    })
  })

  it('knows February, in a leap year too', () => {
    expect(monthOf('2026-02-10').last).toBe('2026-02-28')
    expect(monthOf('2028-02-10').last).toBe('2028-02-29')
  })

  it('moves to the first day of a month before or after, across a year too', () => {
    expect(shiftMonths('2026-11-24', -1)).toBe('2026-10-01')
    expect(shiftMonths('2026-12-31', 1)).toBe('2027-01-01')
    expect(shiftMonths('2026-01-31', -1)).toBe('2025-12-01')
  })

  it('moves by days, across a month too', () => {
    expect(shiftDays('2026-11-24', 7)).toBe('2026-12-01')
    expect(shiftDays('2026-03-03', -7)).toBe('2026-02-24')
  })

  it('reads a day from an address, and refuses what is no day', () => {
    expect(readDay('2026-11-24')).toBe('2026-11-24')
    expect(readDay('2026-13-45')).toBeNull()
    expect(readDay('2026-02-30')).toBeNull()
    expect(readDay('24/11/2026')).toBeNull()
    expect(readDay(null)).toBeNull()
  })

  it('knows which day it is where the screen is', () => {
    itIs('2026-11-26')

    expect(today()).toBe('2026-11-26')
  })
})
