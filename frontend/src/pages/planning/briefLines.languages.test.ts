import { describe, expect, it } from 'vitest'
import type { PlannedSport } from '../../api/types'
import { speaking } from '../../test/language'
import { LANGUAGES } from '../../words/language'
import {
  type BriefLine,
  type BriefParts,
  briefLines,
  briefLinesNow,
  partsLeft,
  partsLeftNow,
  splitInWordsNow,
} from './briefLines'

/** Made up: a brief that set every part there is. */
const BRIEF: BriefParts = {
  load: 412.5,
  split: [
    { sport: 'bike', percent: 50 },
    { sport: 'run', percent: 30 },
    { sport: 'swim', percent: 20 },
  ],
  bricks: [{ day: 'sat', kind: 'bike_run' }],
  days: [
    { day: 'mon', sports: ['bike', 'run', 'swim'] },
    { day: 'sun', sports: ['run'] },
  ],
  keys: [
    { template: 'short', name: 'Short intervals', level: 1 },
    { template: 'long', name: 'Long intervals', level: null },
  ],
  long: [{ sport: 'bike', seconds: 9000 }],
}
const NOTHING: BriefParts = {
  load: null,
  split: null,
  bricks: null,
  days: null,
  keys: null,
  long: null,
}
const SPORTS: PlannedSport[] = ['bike', 'run', 'swim']

/** The space Spanish puts before a percent sign, which does not break. */
const NBSP = '\u00a0'

const read = (lines: BriefLine[]) =>
  lines.map(({ name, value }) => `${name}: ${value}`)

describe("a week's brief in lines", () => {
  it.each([
    [
      'en',
      [
        'Load: 412.5',
        'Split: Bike 50%, Run 30%, Swim 20%',
        'Bricks: Saturday, bike, then run',
        'Sports by day: Monday, bike and run and swim; Sunday, run',
        'Key sessions: Short intervals, level 2; Long intervals',
        'Long ride: 2 h 30 min',
      ],
    ],
    [
      'pt',
      [
        'Carga: 412,5',
        'Divisão por esporte: bike 50%, corrida 30% e natação 20%',
        'Bricks: sábado, bike e depois corrida',
        'Esportes por dia: segunda-feira, bike, corrida e natação; domingo, corrida',
        'Treinos-chave: Short intervals, nível 2; Long intervals',
        'Pedal longo: 2 h 30 min',
      ],
    ],
    [
      'es',
      [
        'Carga: 412,5',
        `Reparto por deporte: bici 50${NBSP}%, carrera 30${NBSP}% y natación 20${NBSP}%`,
        'Bricks: sábado, bici y luego carrera',
        'Deportes por día: lunes, bici, carrera y natación; domingo, carrera',
        'Sesiones clave: Short intervals, nivel 2; Long intervals',
        'Salida larga: 2 h 30 min',
      ],
    ],
  ] as const)('is said in %s', (language, lines) => {
    speaking(language)
    expect(read(briefLinesNow(BRIEF))).toEqual(lines)
  })

  it.each([
    ['en', ['Bricks: no brick', 'Key sessions: none']],
    ['pt', ['Bricks: nenhum brick', 'Treinos-chave: nenhum']],
    ['es', ['Bricks: ningún brick', 'Sesiones clave: ninguna']],
  ] as const)('says that it asked for none in %s', (language, lines) => {
    speaking(language)
    expect(read(briefLinesNow({ ...NOTHING, bricks: [], keys: [] }))).toEqual(
      lines,
    )
  })

  it.each([
    [
      'pt',
      [
        'Carga',
        'Divisão por esporte',
        'Bricks',
        'Esportes por dia',
        'Treinos-chave',
        'Pedal longo',
        'Corrida longa',
      ],
    ],
    [
      'es',
      [
        'Carga',
        'Reparto por deporte',
        'Bricks',
        'Deportes por día',
        'Sesiones clave',
        'Salida larga',
        'Rodaje largo',
      ],
    ],
  ] as const)('names what it left in %s, no two alike', (language, left) => {
    speaking(language)
    expect(partsLeftNow(NOTHING, SPORTS)).toEqual(left)
    expect(new Set(left).size).toBe(left.length)
  })

  it('says a split with the percentages its caller wrote', () => {
    const split = [
      { sport: 'bike', percent: '60,5%' },
      { sport: 'run', percent: '39,5%' },
    ] as const
    speaking('pt')
    expect(splitInWordsNow([...split])).toBe('bike 60,5% e corrida 39,5%')
    speaking('en')
    expect(splitInWordsNow([...split])).toBe('Bike 60,5%, Run 39,5%')
  })

  it.each(LANGUAGES)(
    "is English still for the coach's card with %s spoken",
    (language) => {
      speaking(language)
      // The load is `format.ts`'s, in the language spoken.
      expect(read(briefLines(BRIEF)).slice(1)).toEqual([
        'Split: Bike 50%, Run 30%, Swim 20%',
        'Bricks: Saturday, bike, then run',
        'Sports by day: Monday, bike and run and swim; Sunday, run',
        'Key sessions: Short intervals, level 2; Long intervals',
        'Long ride: 2 h 30 min',
      ])
      expect(partsLeft(NOTHING, SPORTS)).toEqual([
        'Load',
        'Split',
        'Bricks',
        'Sports by day',
        'Key sessions',
        'Long ride',
        'Long run',
      ])
    },
  )
})
