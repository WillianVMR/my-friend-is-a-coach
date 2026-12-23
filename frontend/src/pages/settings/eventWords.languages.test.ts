import { expect, it } from 'vitest'
import { speaking } from '../../test/language'
import { wordsNow } from '../../words/catalog'
import { disciplineWords, triathlonFormatWords } from './eventWords'
import { DISCIPLINE_NAMES, FORMAT_NAMES } from './goalWords'

it.each([
  ['en', 'Cycling', 'Triathlon', 'Olympic', 'Half distance'],
  ['pt', 'Ciclismo', 'Triathlon', 'Olímpico', 'Meia distância'],
  ['es', 'Ciclismo', 'Triatlón', 'Olímpico', 'Media distancia'],
] as const)(
  'an event is named in %s',
  (language, cycling, triathlon, olympic, half) => {
    speaking(language)
    const disciplines = wordsNow(disciplineWords)
    expect(disciplines.cycling).toBe(cycling)
    expect(disciplines.triathlon).toBe(triathlon)
    const formats = wordsNow(triathlonFormatWords)
    expect(formats.olympic).toBe(olympic)
    expect(formats.half).toBe(half)
  },
)

it('keeps the names Settings reads in English and in their order, whatever is spoken', () => {
  speaking('es')
  // The form offers the disciplines in the order of these keys.
  expect(Object.entries(DISCIPLINE_NAMES)).toEqual([
    ['cycling', 'Cycling'],
    ['running', 'Running'],
    ['swimming', 'Swimming'],
    ['triathlon', 'Triathlon'],
  ])
  expect(Object.entries(FORMAT_NAMES)).toEqual([
    ['sprint', 'Sprint'],
    ['olympic', 'Olympic'],
    ['half', 'Half distance'],
    ['full', 'Full distance'],
    ['custom', 'Custom'],
  ])
})
