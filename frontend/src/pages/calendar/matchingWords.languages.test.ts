import { expect, it } from 'vitest'
import { speaking } from '../../test/language'
import { wordsNow } from '../../words/catalog'
import { MATCH_WORDS, matchWords, MISSED, UNPLANNED } from './match'
import { unpairedWords } from './matchingWords'

const CLASSES = ['done_as_planned', 'partial', 'exceeded', null] as const

it.each([
  [
    'en',
    ['Done as planned', 'Partial', 'Exceeded', 'Done'],
    ['Done as planned', 'Partial', 'Exceeded', 'Done'],
    { missed: 'Missed', unplanned: 'Unplanned' },
  ],
  [
    'pt',
    ['Feito como planejado', 'Parcial', 'Acima do planejado', 'Feito'],
    ['Como planejado', 'Parcial', 'Acima do plano', 'Feito'],
    { missed: 'Não feito', unplanned: 'Fora do plano' },
  ],
  [
    'es',
    [
      'Hecha según lo planificado',
      'Parcial',
      'Por encima de lo planificado',
      'Hecha',
    ],
    ['Según el plan', 'Parcial', 'Supera el plan', 'Hecha'],
    { missed: 'No hecha', unplanned: 'Fuera del plan' },
  ],
] as const)(
  'a pair and what has none are named in %s',
  (language, whole, short, unpaired) => {
    speaking(language)
    expect(CLASSES.map((kind) => matchWords(kind))).toEqual(whole)
    expect(CLASSES.map((kind) => matchWords(kind, true))).toEqual(short)
    expect(wordsNow(unpairedWords)).toEqual(unpaired)
  },
)

it('keeps the names the weekly report reads in English, whatever is spoken', () => {
  speaking('pt')
  expect(MATCH_WORDS).toEqual({
    done_as_planned: 'Done as planned',
    partial: 'Partial',
    exceeded: 'Exceeded',
    none: 'Done',
  })
  expect([MISSED, UNPLANNED]).toEqual(['Missed', 'Unplanned'])
})
