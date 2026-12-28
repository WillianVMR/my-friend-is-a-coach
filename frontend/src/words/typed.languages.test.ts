import { describe, expect, it } from 'vitest'
import { speaking } from '../test/language'
import { asSent, asTyped } from './typed'

describe('a decimal typed in English', () => {
  it.each(['1:40.5', '1:40,5', '4:05', '1,000', ' 7.5 ', ''])(
    'is sent as it is, and fills a field as it is: "%s"',
    (text) => {
      speaking('en')
      expect(asSent(text)).toBe(text)
      expect(asTyped(text)).toBe(text)
    },
  )
})

describe.each(['pt', 'es'] as const)('a decimal typed in %s', (language) => {
  it.each([
    ['1:40,5', '1:40.5'],
    ['7,5', '7.5'],
    // No decimal: nothing changes, spaces and what is no number included.
    ['4:05', '4:05'],
    ['250', '250'],
    [' 4:05 ', ' 4:05 '],
    ['soon', 'soon'],
    ['', ''],
  ])('sends "%s" as "%s", and is filled back', (typed, sent) => {
    speaking(language)
    expect(asSent(typed)).toBe(sent)
    expect(asTyped(sent)).toBe(typed)
  })

  it.each([
    ['1:40.5', '1:40,5'],
    ['1.000', '1,000'],
    ['1.234,5', '1,234.5'],
  ])(
    'does not take a point as the decimal mark: "%s" goes as "%s", which the server refuses',
    (typed, sent) => {
      speaking(language)
      expect(asSent(typed)).toBe(sent)
    },
  )
})
