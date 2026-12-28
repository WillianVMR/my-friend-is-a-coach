import { describe, expect, it } from 'vitest'
import { speaking } from '../../test/language'
import { wordsNow } from '../../words/catalog'
import { LANGUAGES } from '../../words/language'
import {
  matchClassShortWords,
  matchClassWords,
  unpairedWords,
} from '../calendar/matchingWords'
import { changedSessionMarkWords } from './previewWords'
import {
  brickWords,
  sessionMarkShortWords,
  sessionMarkWords,
  sessionSportWords,
} from './sessionWords'
import {
  BRICK_NAMES,
  doublePlace,
  doublePlaceNow,
  doubleSentence,
  doubleSentenceNow,
  DRIFT_FIELDS,
  outsideSentence,
  SESSION_MARKS,
  SESSION_MARKS_SHORT,
  SESSION_SPORTS,
  sessionMarks,
  sessionMarksNow,
} from './words'

/** Made up: a session that carries every mark there is. */
const marked: Parameters<typeof sessionMarks>[0] = {
  origin: 'manual',
  locked: true,
  skipped: true,
  warned: true,
  edited_outside: {
    kind: 'missing',
    fields: [],
    answer: null,
    takes_answer: true,
  },
  written: true,
}

const SECOND = { session: 2, sessions: 2 }

describe('a session in the language spoken', () => {
  it.each([
    ['en', 'Ride', 'Swim, bike, then run'],
    ['pt', 'Pedal', 'Natação, bike e depois corrida'],
    ['es', 'Bici', 'Natación, bici y luego carrera'],
  ] as const)(
    'names its sport and its brick in %s',
    (language, ride, brick) => {
      speaking(language)
      expect(wordsNow(sessionSportWords).bike).toBe(ride)
      expect(wordsNow(brickWords).swim_bike_run).toBe(brick)
    },
  )

  it.each([
    [
      'en',
      'Double threshold 2 of 2',
      'Session 2 of 2 of a double threshold day: two threshold sessions on one day, each in its own window.',
    ],
    [
      'pt',
      'Limiar duplo 2 de 2',
      'Treino 2 de 2 de um dia de limiar duplo: dois treinos de limiar no mesmo dia, cada um na sua própria janela.',
    ],
    [
      'es',
      'Doble umbral 2 de 2',
      'Sesión 2 de 2 de un día de doble umbral: dos sesiones de umbral en un mismo día, cada una en su propia franja.',
    ],
  ] as const)(
    'has its place in a double threshold day in %s',
    (language, place, sentence) => {
      speaking(language)
      expect(doublePlaceNow(SECOND)).toBe(place)
      expect(doubleSentenceNow(SECOND)).toBe(sentence)
    },
  )

  it.each([
    [
      'en',
      [
        'Changed by hand',
        'Locked',
        'Skipped',
        'Breaks a rule',
        'Edited outside',
        'Written by the coach',
      ],
      [
        'By hand',
        'Locked',
        'Skipped',
        'Breaks a rule',
        'Edited outside',
        'By the coach',
      ],
    ],
    [
      'pt',
      [
        'Alterado à mão',
        'Travado',
        'Pulado',
        'Quebra uma regra',
        'Editado fora',
        'Escrito pelo treinador',
      ],
      [
        'À mão',
        'Travado',
        'Pulado',
        'Quebra regra',
        'Editado fora',
        'Do treinador',
      ],
    ],
    [
      'es',
      [
        'Modificada a mano',
        'Bloqueada',
        'Omitida',
        'Incumple una regla',
        'Editada fuera',
        'Escrita por el entrenador',
      ],
      [
        'A mano',
        'Bloqueada',
        'Omitida',
        'Incumple regla',
        'Editada fuera',
        'Del entrenador',
      ],
    ],
  ] as const)('carries its marks in %s', (language, whole, short) => {
    speaking(language)
    expect(sessionMarksNow(marked)).toEqual(whole)
    expect(sessionMarksNow(marked, true)).toEqual(short)
  })
})

describe('the marks a card may carry', () => {
  it.each(LANGUAGES)('never read the same in %s', (language) => {
    speaking(language)
    for (const [marks, classes] of [
      [sessionMarkWords, matchClassWords],
      [sessionMarkShortWords, matchClassShortWords],
    ] as const) {
      const words = [marks, classes, unpairedWords].flatMap((one) =>
        Object.values<string>(one[language]),
      )
      expect(new Set(words).size).toBe(words.length)
    }
  })

  it.each(LANGUAGES)(
    'never read as the marks of a session a change adds or deletes, in %s',
    (language) => {
      const words = [sessionMarkWords, changedSessionMarkWords].flatMap((one) =>
        Object.values<string>(one[language]),
      )
      expect(new Set(words).size).toBe(words.length)
    },
  )

  it.each(['pt', 'es'] as const)(
    'are 14 letters at most in the month in %s',
    (language) => {
      const words = [
        sessionMarkShortWords,
        matchClassShortWords,
        unpairedWords,
      ].flatMap((one) => Object.values<string>(one[language]))
      expect(words.filter((word) => word.length > 14)).toEqual([])
    },
  )
})

describe('an event edited outside', () => {
  it.each([
    [
      'en',
      'Its event in Intervals.icu was changed there: its day or start, its sport, its title, its workout text, whether it is indoors and its category.',
      'Its event in Intervals.icu was changed there: its title.',
      'Its event is not on your Intervals.icu calendar in the days a publish sends. It was deleted there, or moved out of those days.',
    ],
    [
      'pt',
      'O evento deste treino no Intervals.icu foi alterado lá: o dia ou o início, o esporte, o título, o texto do treino, se é em ambiente fechado e a categoria.',
      'O evento deste treino no Intervals.icu foi alterado lá: o título.',
      'O evento deste treino não está no seu calendário do Intervals.icu nos dias que uma publicação envia. Ele foi excluído lá ou movido para fora desses dias.',
    ],
    [
      'es',
      'El evento de esta sesión en Intervals.icu se modificó allí: el día o el inicio, el deporte, el título, el texto del entrenamiento, si es en interior y la categoría.',
      'El evento de esta sesión en Intervals.icu se modificó allí: el título.',
      'El evento de esta sesión no está en tu calendario de Intervals.icu en los días que envía una publicación. Se eliminó allí o se movió fuera de esos días.',
    ],
  ] as const)('is said in %s', (language, everything, one, missing) => {
    speaking(language)
    const differs = (fields: Parameters<typeof outsideSentence>[0]['fields']) =>
      outsideSentence({ kind: 'differs', fields })
    expect(
      differs(['start', 'sport', 'title', 'text', 'indoor', 'category']),
    ).toBe(everything)
    expect(differs(['title'])).toBe(one)
    expect(outsideSentence({ kind: 'missing', fields: [] })).toBe(missing)
  })
})

it('keeps the names Planning and the coach read in English, whatever is spoken', () => {
  speaking('pt')
  expect(SESSION_SPORTS).toEqual({ bike: 'Ride', run: 'Run', swim: 'Swim' })
  expect(BRICK_NAMES).toEqual({
    bike_run: 'Bike, then run',
    swim_bike: 'Swim, then bike',
    swim_run: 'Swim, then run',
    swim_bike_run: 'Swim, bike, then run',
  })
  expect(DRIFT_FIELDS.indoor).toBe('whether it is indoors')
  expect(doublePlace(SECOND)).toBe('Double threshold 2 of 2')
  expect(doubleSentence(SECOND)).toMatch(/^Session 2 of 2 of a double/)
  expect(sessionMarks(marked)).toEqual(Object.values(SESSION_MARKS))
  expect(sessionMarks(marked, true)).toEqual(Object.values(SESSION_MARKS_SHORT))
  expect(SESSION_MARKS_SHORT.manual).toBe('By hand')
})
