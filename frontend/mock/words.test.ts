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

  it('finds a sentence sent without its last full stop, and words it without one', () => {
    const answer = wordedJson(words)
    expect(answer({ detail: 'A rest day' }, 'pt')).toBe(
      '{"detail":"Um dia livre"}',
    )
    expect(answer({ detail: 'A rest day' }, 'es')).toBe(
      '{"detail":"Un día libre"}',
    )
    expect(answer({ detail: 'A rest day' }, 'en')).toBe(
      '{"detail":"A rest day"}',
    )
    // No entry with a stop, more than the entry, or a stop too many.
    for (const other of ['A rest', 'A rest day, twice', 'A rest day..', '']) {
      expect(answer([other], 'pt')).toBe(JSON.stringify([other]))
    }
  })

  it('takes an exact entry before one with a full stop', () => {
    const both = [
      ...words,
      { en: 'A rest day', pt: 'Dia livre', es: 'Día libre' },
    ]
    expect(wordedJson(both)(['A rest day', 'A rest day.'], 'pt')).toBe(
      '["Dia livre","Um dia livre."]',
    )
  })

  it('takes its words from words.json', () => {
    expect(Array.isArray(readWords())).toBe(true)
  })
})
