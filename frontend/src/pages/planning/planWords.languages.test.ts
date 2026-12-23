import { describe, expect, it } from 'vitest'
import type { PlanMarkerGoal, WeekEvent } from '../../api/types'
import { speaking } from '../../test/language'
import { wordsNow } from '../../words/catalog'
import { LANGUAGES } from '../../words/language'
import { sessionName, sessionNameNow } from './editDraft'
import {
  briefByWords,
  brickInLineWords,
  longWords,
  madeForDistanceWords,
  phaseWords,
  planSportInLineWords,
  planSportWords,
  planWords,
  setBySentenceWords,
  setByWords,
  weekKindWords,
} from './planWords'
import { levelsInWords, levelsInWordsNow } from './reportWords'
import { brickWords } from './sessionWords'
import {
  BRIEF_BY,
  DOUBLE_DAY_NAME,
  doublesLeftOutSentence,
  doublesLeftOutSentenceNow,
  keyTemplateName,
  keyTemplateNameNow,
  KIND_NAMES,
  laterEventInWords,
  laterEventInWordsNow,
  leftOutSentence,
  leftOutSentenceNow,
  levelInLineNow,
  levelName,
  levelNameNow,
  LONG_NAMES,
  MADE_FOR_DISTANCE,
  PHASE_NAMES,
  phaseInWords,
  phaseInWordsNow,
  planEventInWords,
  planEventInWordsNow,
  planMarkerBesideEventSentence,
  planMarkerBesideEventSentenceNow,
  planMarkerSentence,
  planMarkerSentenceNow,
  SET_BY_LABEL,
  SET_BY_NAMES,
  SPORT_NAMES,
  standingAlone,
  TEST_NAMES,
  testWeekLine,
  testWeekLineNow,
  weekdayNow,
  weekEventSentence,
  weekEventSentenceNow,
  weekFocusSentence,
  weekFocusSentenceNow,
} from './words'

/** Every plan, event and sentence of the server's here is made up. */

/** 20 March 2027 is a Saturday. */
const SATURDAY = '2027-03-20'
const event = (changes: Partial<WeekEvent>): WeekEvent => ({
  day: SATURDAY,
  priority: 'B',
  in_week: true,
  light_days: [],
  ...changes,
})
const EVENTS = [
  event({ priority: 'A', day: '2027-03-28' }),
  event({ priority: 'C', day: '2027-03-17' }),
  event({ light_days: ['2027-03-17', '2027-03-18', '2027-03-19'] }),
  event({ light_days: ['2027-03-19'] }),
  event({
    day: '2027-03-23',
    in_week: false,
    light_days: ['2027-03-20', '2027-03-21'],
  }),
  event({ in_week: false }),
]

const GOAL: PlanMarkerGoal = {
  marker: 'threshold_pace',
  sport: 'run',
  block_first_day: '2027-01-04',
  test_week_first_day: '2027-02-22',
  test_week_last_day: '2027-02-28',
}
const LEFT_OUT = {
  day: SATURDAY,
  kind: 'bike_run',
  sentence: 'Made up.',
} as const
const MOVES = { template_id: 'short', name: 'Made up', level: 1, after: 2 }
const SESSION = { day: SATURDAY, title: 'Endurance ride', start: '18:00' }

describe('the codes of a plan', () => {
  it.each([
    ['en', 'Build', 'Taper', 'Recovery', 'Bike', 'Long run'],
    ['pt', 'Construção', 'Polimento', 'Recuperação', 'Bike', 'Corrida longa'],
    [
      'es',
      'Construcción',
      'Afinamiento',
      'Recuperación',
      'Bici',
      'Rodaje largo',
    ],
  ] as const)(
    'have their names in %s',
    (language, build, taper, recovery, bike, longRun) => {
      speaking(language)
      expect(wordsNow(phaseWords).build).toBe(build)
      expect(wordsNow(phaseWords).taper).toBe(taper)
      expect(wordsNow(weekKindWords).build).toBe(build)
      expect(wordsNow(weekKindWords).recovery).toBe(recovery)
      expect(wordsNow(planSportWords).bike).toBe(bike)
      expect(wordsNow(longWords).run).toBe(longRun)
    },
  )

  it.each([
    [
      'en',
      "Set by the coach in this week's brief",
      'Key sessions for the Olympic distance.',
    ],
    [
      'pt',
      'Definido pelo treinador nas orientações desta semana',
      'Treinos-chave para a distância olímpica.',
    ],
    [
      'es',
      'Definido por el entrenador en las indicaciones de esta semana',
      'Sesiones clave para la distancia olímpica.',
    ],
  ] as const)(
    'say whose brief it is, and the distance, in %s',
    (language, coach, olympic) => {
      speaking(language)
      expect(wordsNow(briefByWords).coach).toBe(coach)
      expect(wordsNow(madeForDistanceWords).olympic).toBe(olympic)
    },
  )

  it.each([
    [
      'en',
      'Target load set by',
      "The plan's progression",
      "43.2, set by the plan's progression.",
      '43.2, set by the limit on fitness gain.',
    ],
    [
      'pt',
      'Carga-alvo definida por',
      'Progressão do plano',
      '43.2, definida pela progressão do plano.',
      '43.2, definida pelo limite de ganho de condicionamento.',
    ],
    [
      'es',
      'Carga objetivo definida por',
      'Progresión del plan',
      '43.2, definida por la progresión del plan.',
      '43.2, definida por el límite de aumento de la condición física.',
    ],
  ] as const)(
    'say what set a target load, alone and in a sentence, in %s',
    (language, label, alone, progression, ramp) => {
      speaking(language)
      expect(wordsNow(planWords).setBy).toBe(label)
      expect(standingAlone(wordsNow(setByWords).progression)).toBe(alone)
      expect(wordsNow(setBySentenceWords).progression('43.2')).toBe(progression)
      expect(wordsNow(setBySentenceWords).ramp('43.2')).toBe(ramp)
    },
  )

  it.each(LANGUAGES)(
    'are the same words inside a line and alone, but for the capital, in %s',
    (language) => {
      for (const [alone, inLine] of [
        [brickWords, brickInLineWords],
        [planSportWords, planSportInLineWords],
      ] as const) {
        expect(
          Object.values<string>(inLine[language]).map(standingAlone),
        ).toEqual(Object.values<string>(alone[language]))
      }
    },
  )
})

describe('a weekday known by its code', () => {
  it.each([
    ['en', 'Monday', 'Sunday'],
    ['pt', 'segunda-feira', 'domingo'],
    ['es', 'lunes', 'domingo'],
  ] as const)('is named in %s', (language, monday, sunday) => {
    speaking(language)
    expect(weekdayNow('mon')).toBe(monday)
    expect(weekdayNow('sun')).toBe(sunday)
  })
})

describe('what a week does not hold', () => {
  it.each([
    [
      'en',
      'Saturday’s brick (bike, then run) is not in this week. Made up.',
      'Monday’s double threshold day is not in this week. Made up.',
    ],
    [
      'pt',
      'O brick de sábado (bike e depois corrida) não está nesta semana. Made up.',
      'O dia de limiar duplo de segunda-feira não está nesta semana. Made up.',
    ],
    [
      'es',
      'El brick del sábado (bici y luego carrera) no está en esta semana. Made up.',
      'El día de doble umbral del lunes no está en esta semana. Made up.',
    ],
  ] as const)('is said in %s', (language, brick, double) => {
    speaking(language)
    expect(leftOutSentenceNow(LEFT_OUT)).toBe(brick)
    expect(
      doublesLeftOutSentenceNow({ day: 'mon', sentence: 'Made up.' }),
    ).toBe(double)
  })
})

describe('an event of a week', () => {
  it.each([
    [
      'en',
      [
        'A event on Sunday 28 Mar.',
        'C event on Wednesday 17 Mar: its day is kept free.',
        'B event on Saturday 20 Mar: its day is kept free, and Wednesday to Friday are lighter days.',
        'B event on Saturday 20 Mar: its day is kept free, and Friday is a lighter day.',
        'B event on Tuesday 23 Mar: Saturday and Sunday are lighter days.',
        'B event on Saturday 20 Mar.',
      ],
    ],
    [
      'pt',
      [
        'Prova A no domingo, 28 de mar.',
        'Prova C na quarta-feira, 17 de mar. O dia da prova fica livre.',
        'Prova B no sábado, 20 de mar. O dia da prova fica livre. Dias mais leves: de quarta-feira a sexta-feira.',
        'Prova B no sábado, 20 de mar. O dia da prova fica livre. Dia mais leve: sexta-feira.',
        'Prova B na terça-feira, 23 de mar. Dias mais leves: sábado e domingo.',
        'Prova B no sábado, 20 de mar.',
      ],
    ],
    [
      'es',
      [
        'Prueba A el domingo, 28 mar.',
        'Prueba C el miércoles, 17 mar. El día de la prueba queda libre.',
        'Prueba B el sábado, 20 mar. El día de la prueba queda libre. Días más suaves: del miércoles al viernes.',
        'Prueba B el sábado, 20 mar. El día de la prueba queda libre. Día más suave: viernes.',
        'Prueba B el martes, 23 mar. Días más suaves: sábado y domingo.',
        'Prueba B el sábado, 20 mar.',
      ],
    ],
  ] as const)('is a whole sentence for each case in %s', (language, said) => {
    speaking(language)
    expect(EVENTS.map(weekEventSentenceNow)).toEqual(said)
  })
})

describe('what the outline says', () => {
  it.each([
    [
      'en',
      'B event on 20 Mar 2027 (3 lighter days)',
      'B event on 20 Mar 2027 (1 lighter day)',
      'C event on 20 Mar 2027',
      'Later: Made-up Classic, 20 Mar 2027, not planned yet.',
    ],
    [
      'pt',
      'Prova B em 20 de mar. de 2027 (3 dias mais leves)',
      'Prova B em 20 de mar. de 2027 (1 dia mais leve)',
      'Prova C em 20 de mar. de 2027',
      'Mais adiante: Made-up Classic, 20 de mar. de 2027, ainda sem plano.',
    ],
    [
      'es',
      'Prueba B el 20 mar 2027 (3 días más suaves)',
      'Prueba B el 20 mar 2027 (1 día más suave)',
      'Prueba C el 20 mar 2027',
      'Más adelante: Made-up Classic, 20 mar 2027, aún sin plan.',
    ],
  ] as const)(
    'of other events, in %s',
    (language, several, one, none, later) => {
      speaking(language)
      const other = { priority: 'B', day: SATURDAY } as const
      expect(planEventInWordsNow({ ...other, light_days: 3 })).toBe(several)
      expect(planEventInWordsNow({ ...other, light_days: 1 })).toBe(one)
      expect(
        planEventInWordsNow({ ...other, priority: 'C', light_days: 0 }),
      ).toBe(none)
      expect(
        laterEventInWordsNow({ name: 'Made-up Classic', day: SATURDAY }),
      ).toBe(later)
    },
  )

  it.each([
    [
      'en',
      'Goal: raise your threshold pace. Focus block from 4 Jan 2027 to 28 Feb 2027, test in the week of 22 Feb 2027.',
      /^Marker goal: raise your FTP\. Focus block from/,
      'Test week: CSS test.',
    ],
    [
      'pt',
      'Objetivo: melhorar seu ritmo de limiar. Bloco de foco de 4 de jan. de 2027 a 28 de fev. de 2027, teste na semana de 22 de fev. de 2027.',
      /^Objetivo de limiar: aumentar seu FTP\. Bloco de foco de/,
      'Semana de teste: teste de CSS.',
    ],
    [
      'es',
      'Objetivo: mejorar tu ritmo umbral. Bloque de enfoque del 4 ene 2027 al 28 feb 2027, test en la semana del 22 feb 2027.',
      /^Objetivo de umbral: subir tu FTP\. Bloque de enfoque del/,
      'Semana de test: test de CSS.',
    ],
  ] as const)(
    'of a marker goal and its test, in %s',
    (language, alone, beside, test) => {
      speaking(language)
      expect(planMarkerSentenceNow(GOAL)).toBe(alone)
      expect(
        planMarkerBesideEventSentenceNow({ ...GOAL, marker: 'ftp' }),
      ).toMatch(beside)
      expect(testWeekLineNow('css')).toBe(test)
    },
  )

  it.each([
    ['en', 'Base', 'Build, focus on the run', 'Focus: the bike.'],
    ['pt', 'Base', 'Construção, com foco na corrida', 'Foco: bike.'],
    [
      'es',
      'Base',
      'Construcción, con enfoque en la carrera a pie',
      'Enfoque: bici.',
    ],
  ] as const)(
    'of a phase and its focus, in %s',
    (language, base, build, focus) => {
      speaking(language)
      expect(phaseInWordsNow({ name: 'base', focus: null })).toBe(base)
      expect(phaseInWordsNow({ name: 'build', focus: 'run' })).toBe(build)
      expect(weekFocusSentenceNow('bike')).toBe(focus)
    },
  )
})

describe('a template and a session', () => {
  it.each([
    ['en', 'Level 2', 'level 2', 'Made up: level 2 to level 3.'],
    ['pt', 'Nível 2', 'nível 2', 'Made up: do nível 2 para o nível 3.'],
    ['es', 'Nivel 2', 'nivel 2', 'Made up: del nivel 2 al nivel 3.'],
  ] as const)('have a level in %s', (language, alone, inLine, moves) => {
    speaking(language)
    expect(levelNameNow(1)).toBe(alone)
    expect(levelInLineNow(1)).toBe(inLine)
    expect(levelsInWordsNow(MOVES)).toBe(moves)
    expect(levelsInWordsNow({ ...MOVES, name: null, after: 1 })).toBe(
      `short: ${inLine}.`,
    )
  })

  it.each([
    [
      'en',
      'Made up (long session)',
      "Saturday's Endurance ride at 18:00",
      "Monday's Endurance ride at 01:30",
    ],
    [
      'pt',
      'Made up (treino longo)',
      'Endurance ride, no sábado às 18:00',
      'Endurance ride, na segunda-feira à 01:30',
    ],
    [
      'es',
      'Made up (sesión larga)',
      'Endurance ride, el sábado a las 18:00',
      'Endurance ride, el lunes a la 01:30',
    ],
  ] as const)('are named in %s', (language, long, evening, night) => {
    speaking(language)
    expect(keyTemplateNameNow({ name: 'Made up', long: true })).toBe(long)
    expect(keyTemplateNameNow({ name: 'Made up', long: false })).toBe('Made up')
    expect(sessionNameNow(SESSION)).toBe(evening)
    expect(
      sessionNameNow({ ...SESSION, day: '2027-03-15', start: '01:30' }),
    ).toBe(night)
  })
})

/**
 * What Settings, the coach's cards, and Planning's editor and report still
 * read. A day inside such a sentence is `format.ts`'s, in the language spoken.
 */
describe.each(LANGUAGES)(
  'with %s spoken, a name not worded yet',
  (language) => {
    it('is English still, from a map', () => {
      speaking(language)
      expect(PHASE_NAMES).toEqual({
        base: 'Base',
        build: 'Build',
        peak: 'Peak',
        taper: 'Taper',
      })
      expect(KIND_NAMES).toEqual({
        build: 'Build',
        recovery: 'Recovery',
        taper: 'Taper',
      })
      expect(SET_BY_LABEL).toBe('Target load set by')
      expect(SET_BY_NAMES).toEqual({
        progression: "the plan's progression",
        ramp: 'the limit on fitness gain',
        ceiling: 'the most your availability holds',
        brief: "this week's brief",
      })
      expect(SPORT_NAMES).toEqual({ bike: 'Bike', run: 'Run', swim: 'Swim' })
      expect(DOUBLE_DAY_NAME).toBe('Double threshold day')
      expect(BRIEF_BY).toEqual({
        athlete: "Set by you in this week's brief",
        coach: "Set by the coach in this week's brief",
      })
      expect(LONG_NAMES).toEqual({
        bike: 'Long ride',
        run: 'Long run',
        swim: 'Long swim',
      })
      expect(MADE_FOR_DISTANCE).toEqual({
        sprint: 'Key sessions for the sprint distance.',
        olympic: 'Key sessions for the Olympic distance.',
        half: 'Key sessions for the half distance.',
        full: 'Key sessions for the full distance.',
      })
      expect(TEST_NAMES).toEqual({
        ftp: 'FTP test',
        threshold_pace: 'threshold pace test',
        css: 'CSS test',
      })
    })

    it('is English still, from a function', () => {
      speaking(language)
      expect(leftOutSentence(LEFT_OUT)).toMatch(
        /’s brick \(bike, then run\) is not in this week\. Made up\.$/,
      )
      expect(doublesLeftOutSentence({ day: 'mon', sentence: 'Made up.' })).toBe(
        'Monday’s double threshold day is not in this week. Made up.',
      )
      expect(keyTemplateName({ name: 'Made up', long: true })).toBe(
        'Made up (long session)',
      )
      expect(levelName(1)).toBe('Level 2')
      expect(levelsInWords(MOVES)).toBe('Made up: level 2 to level 3.')
      expect(sessionName(SESSION)).toMatch(/'s Endurance ride at 18:00$/)
      expect(phaseInWords({ name: 'build', focus: 'run' })).toBe(
        'Build, focus on the run',
      )
      expect(weekFocusSentence('bike')).toBe('Focus: the bike.')
      expect(testWeekLine('css')).toBe('Test week: CSS test.')
      expect(planMarkerSentence(GOAL)).toMatch(
        /^Goal: raise your threshold pace\. Focus block from .* to .*, test in the week of /,
      )
      expect(planMarkerBesideEventSentence(GOAL)).toMatch(
        /^Marker goal: raise your threshold pace\. Focus block from /,
      )
      expect(
        planEventInWords({ priority: 'B', day: SATURDAY, light_days: 0 }),
      ).toMatch(/^B event on .* \(0 lighter days\)$/)
      expect(laterEventInWords({ name: 'X', day: SATURDAY })).toMatch(
        /^Later: X, .*, not planned yet\.$/,
      )
      // A list is joined as English joins it, not as the language spoken does.
      expect(weekEventSentence(EVENTS[4]!)).toMatch(
        /^B event on .*: \S+ and \S+ are lighter days\.$/,
      )
      expect(weekEventSentence(EVENTS[2]!)).toMatch(
        /: its day is kept free, and \S+ to \S+ are lighter days\.$/,
      )
    })
  },
)
