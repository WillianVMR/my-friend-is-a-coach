import { describe, expect, it } from 'vitest'
import { speaking } from '../../test/language'
import { wordsNow } from '../../words/catalog'
import { cardWords } from './cardWords'
import { matchedWords } from './matchedWords'

/** The other day of a pair, said on a card and on a page, for each day of a week. */

const SAID = [
  [
    '2026-11-23',
    ['Feito na segunda', 'Planejado para segunda'],
    ['Hecha el lunes', 'Planificada para el lunes'],
    'Feito na segunda-feira, 23 de nov.',
  ],
  [
    '2026-11-24',
    ['Feito na terça', 'Planejado para terça'],
    ['Hecha el martes', 'Planificada para el martes'],
    'Feito na terça-feira, 24 de nov.',
  ],
  [
    '2026-11-25',
    ['Feito na quarta', 'Planejado para quarta'],
    ['Hecha el miércoles', 'Planificada para el miércoles'],
    'Feito na quarta-feira, 25 de nov.',
  ],
  [
    '2026-11-26',
    ['Feito na quinta', 'Planejado para quinta'],
    ['Hecha el jueves', 'Planificada para el jueves'],
    'Feito na quinta-feira, 26 de nov.',
  ],
  [
    '2026-11-27',
    ['Feito na sexta', 'Planejado para sexta'],
    ['Hecha el viernes', 'Planificada para el viernes'],
    'Feito na sexta-feira, 27 de nov.',
  ],
  [
    '2026-11-28',
    ['Feito no sábado', 'Planejado para sábado'],
    ['Hecha el sábado', 'Planificada para el sábado'],
    'Feito no sábado, 28 de nov.',
  ],
  [
    '2026-11-29',
    ['Feito no domingo', 'Planejado para domingo'],
    ['Hecha el domingo', 'Planificada para el domingo'],
    'Feito no domingo, 29 de nov.',
  ],
] as const

describe.each(SAID)('the weekday of %s', (day, portuguese, spanish, page) => {
  const card = () => {
    const words = wordsNow(cardWords)
    return [words.doneOn(day), words.plannedFor(day)]
  }

  it('is said on a card as people say it', () => {
    speaking('pt')
    expect(card()).toEqual(portuguese)
    speaking('es')
    expect(card()).toEqual(spanish)
  })

  it('takes "na" or "no" on the page in Portuguese', () => {
    speaking('pt')
    expect(wordsNow(matchedWords).doneOn(day)).toBe(
      `${page}, não no dia para o qual foi planejado.`,
    )
  })
})

it('is short on a card in English', () => {
  speaking('en')
  const words = wordsNow(cardWords)
  expect(words.doneOn('2026-11-24')).toBe('Done on Tue')
  expect(words.plannedFor('2026-11-24')).toBe('Planned for Tue')
})
