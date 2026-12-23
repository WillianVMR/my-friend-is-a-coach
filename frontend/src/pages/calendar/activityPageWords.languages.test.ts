import { expect, it } from 'vitest'
import { speaking } from '../../test/language'
import { wordsNow } from '../../words/catalog'
import { activityPageWords, flaggedStretchWords } from './activityPageWords'

/** What `ActivityPage.languages.test.tsx` does not come to: each moment, and the other two thresholds. */

const atAMoment = () => {
  const words = wordsNow(flaggedStretchWords)
  return [words.powerAt, words.heartRateAt, words.gapAt].map((said) =>
    said('0:10:15'),
  )
}

it('says a moment of a recording in Portuguese, never as a length of time', () => {
  speaking('pt')
  expect(atAMoment()).toEqual([
    'Potência alta demais para ser real aos 0:10:15.',
    'Nenhuma frequência cardíaca foi lida aos 0:10:15.',
    'Nada foi registrado aos 0:10:15, enquanto a distância continuava aumentando.',
  ])
})

it('says a moment of a recording in Spanish, never as a length of time', () => {
  speaking('es')
  expect(atAMoment()).toEqual([
    'Potencia demasiado alta para ser real a los 0:10:15.',
    'No se leyó ninguna frecuencia cardíaca a los 0:10:15.',
    'No se registró nada a los 0:10:15, mientras la distancia seguía aumentando.',
  ])
})

it('says in Portuguese that Intervals.icu used a threshold of its own', () => {
  speaking('pt')
  const words = wordsNow(activityPageWords)
  expect([words.twoCss, words.twoThresholdPaces]).toEqual([
    'Intervals.icu calculou a carga por ritmo com o próprio CSS, por isso as duas cargas diferem onde os dois valores de CSS diferem.',
    'Intervals.icu calculou a carga por ritmo com o próprio ritmo de limiar, por isso as duas cargas diferem onde os ritmos de limiar diferem.',
  ])
})
