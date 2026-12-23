import { expect, it } from 'vitest'
import { formatNumber } from '../../format'
import { speaking } from '../../test/language'
import { wordsNow } from '../../words/catalog'
import {
  plannedSportWords,
  sharedCalendarWords,
  stepKindWords,
} from './sharedCalendarWords'

it('keeps the English of the pages as it is', () => {
  const { load, priority, ...words } = wordsNow(sharedCalendarWords)
  expect(words).toEqual({
    backToCalendar: 'Back to the calendar',
    untitled: 'Untitled',
    fromIntervals: ', from Intervals.icu',
    keySession: 'Key session',
    numbers: 'Numbers',
    steps: 'Steps',
    heartRateCeiling: 'Heart rate ceiling',
    thresholdSpeed: 'threshold speed',
    today: 'Today',
    noActivity: 'No activity',
  })
  expect(load(formatNumber(43.2))).toBe('Load 43.2')
  expect(priority('A')).toBe('Priority A')
  expect(wordsNow(stepKindWords)).toEqual({
    warmup: 'Warm-up',
    work: 'Work',
    recovery: 'Recovery',
    cooldown: 'Cool-down',
  })
})

it.each([
  [
    'pt',
    'Carga 43,2, do Intervals.icu',
    'Prioridade A',
    'Treino-chave',
    'Teto de frequência cardíaca',
    ['Aquecimento', 'Esforço', 'Recuperação', 'Desaquecimento'],
  ],
  [
    'es',
    'Carga 43,2, de Intervals.icu',
    'Prioridad A',
    'Sesión clave',
    'Techo de frecuencia cardíaca',
    ['Calentamiento', 'Trabajo', 'Recuperación', 'Enfriamiento'],
  ],
] as const)(
  'the words of more than one page are had in %s',
  (language, load, priority, keySession, ceiling, kinds) => {
    speaking(language)
    const words = wordsNow(sharedCalendarWords)
    expect(words.load(formatNumber(43.2)) + words.fromIntervals).toBe(load)
    expect(words.priority('A')).toBe(priority)
    expect(words.keySession).toBe(keySession)
    expect(words.heartRateCeiling).toBe(ceiling)
    expect(Object.values(wordsNow(stepKindWords))).toEqual(kinds)
  },
)

it.each([
  ['en', ['Planned ride', 'Planned run', 'Planned swim']],
  ['pt', ['Pedal planejado', 'Corrida planejada', 'Natação planejada']],
  ['es', ['Bici planificada', 'Carrera planificada', 'Natación planificada']],
] as const)(
  'a planned session agrees with its sport in %s',
  (language, phrases) => {
    speaking(language)
    expect(Object.values(wordsNow(plannedSportWords))).toEqual(phrases)
  },
)
