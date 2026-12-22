import { describe, expect, it } from 'vitest'
import { readWords, wordedJson } from './words.ts'

const words = [{ en: 'A rest day.', pt: 'Um dia livre.', es: 'Un día libre.' }]
const body = {
  'A rest day.': 1,
  day: { note: 'A rest day.', more: ['A rest day.', 'A rest day. Or not.'] },
  none: null,
}

describe('what the mock answers', () => {
  it.each([
    ['pt', 'Um dia livre.'],
    ['es', 'Un día libre.'],
  ])('has whole sentences worded for %s, and nothing else', (one, said) => {
    expect(JSON.parse(wordedJson(words)(body, one))).toEqual({
      'A rest day.': 1,
      day: { note: said, more: [said, 'A rest day. Or not.'] },
      none: null,
    })
  })

  it.each(['en', undefined, 'en-GB,en;q=0.9'])(
    'is as it was for %s',
    (language) => {
      expect(wordedJson(words)(body, language)).toBe(JSON.stringify(body))
    },
  )

  it('is as it was where no sentence is worded', () => {
    expect(wordedJson([])(body, 'pt')).toBe(JSON.stringify(body))
  })

  it('takes its words from words.json', () => {
    expect(Array.isArray(readWords())).toBe(true)
  })
})
