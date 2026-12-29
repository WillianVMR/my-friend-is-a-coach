import { expect, it } from 'vitest'
import { speaking } from '../../test/language'
import { wordsNow } from '../../words/catalog'
import {
  DISCIPLINES,
  disciplineWords,
  triathlonFormatWords,
} from './eventWords'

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

it('lists the disciplines in the order the form offers them, whatever is spoken', () => {
  speaking('es')
  expect(DISCIPLINES).toEqual(['cycling', 'running', 'swimming', 'triathlon'])
  // Each has its words, and no words are of one that is not listed.
  expect(Object.keys(disciplineWords.en).sort()).toEqual(
    [...DISCIPLINES].sort(),
  )
})

it('keeps the English names of the disciplines and the formats', () => {
  expect(disciplineWords.en).toEqual({
    cycling: 'Cycling',
    running: 'Running',
    swimming: 'Swimming',
    triathlon: 'Triathlon',
  })
  expect(triathlonFormatWords.en).toEqual({
    sprint: 'Sprint',
    olympic: 'Olympic',
    half: 'Half distance',
    full: 'Full distance',
    custom: 'Custom',
  })
})
