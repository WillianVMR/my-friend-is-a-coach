import { describe, expect, it } from 'vitest'
import * as format from './format'
import { speaking } from './test/language'

/**
 * How Portuguese and Spanish write what `format.test.ts` holds for English.
 *
 * Expected values are written out by hand. Two marks cannot be seen, so they
 * are named: the space that does not break, which Spanish puts before a
 * percent sign, and the thin spaces around the dash of a range of days. The
 * minus sign is the real one (U+2212) in every language.
 */
const NBSP = '\u00a0'
const THIN = '\u2009'

type Formatter = Exclude<keyof typeof format, 'dayToDate'>
type Case = {
  [Name in Formatter]: [
    name: Name,
    given: Parameters<(typeof format)[Name]>,
    pt: string,
    es: string,
  ]
}[Formatter]

const CASES: Case[] = [
  ['formatDay', ['2026-11-30'], '30 de nov. de 2026', '30 nov 2026'],
  ['formatDay', ['2026-09-01'], '1 de set. de 2026', '1 sept 2026'],

  ['formatNumber', [43.2], '43,2', '43,2'],
  ['formatNumber', [-7.8], '−7,8', '−7,8'],
  ['formatNumber', [-0.01], '0,0', '0,0'],
  // Spanish groups the thousands from five digits on.
  ['formatNumber', [1234.5], '1.234,5', '1234,5'],
  ['formatNumber', [12345.6], '12.345,6', '12.345,6'],
  ['formatUpToOneDecimal', [57.34], '57,3', '57,3'],
  ['formatUpToOneDecimal', [63], '63', '63'],
  ['formatChange', [2.1], '+2,1', '+2,1'],
  ['formatChange', [-0.4], '−0,4', '−0,4'],
  ['formatChange', [0], '0,0', '0,0'],

  ['formatWhole', [600], '600', '600'],
  ['formatWhole', [1200], '1.200', '1200'],
  ['formatWhole', [-20], '−20', '−20'],

  ['formatDegrees', [-5], '−5 °C', '−5 °C'],
  ['formatWatts', [262], '262 W', '262 W'],
  ['formatWatts', [1050], '1.050 W', '1050 W'],
  ['formatHeartRate', [165], '165 bpm', '165 bpm'],
  ['formatKilojoules', [17_460], '17,5 kJ', '17,5 kJ'],
  ['formatWattsChange', [3], '+3 W', '+3 W'],
  ['formatWattsChange', [-2], '−2 W', '−2 W'],
  ['formatWattsChange', [0], '0 W', '0 W'],
  ['formatHeartRateChange', [5], '+5 bpm', '+5 bpm'],
  ['formatHeartRateChange', [-2], '−2 bpm', '−2 bpm'],
  ['formatHeartRateChange', [0], '0 bpm', '0 bpm'],

  ['formatDuration', [45], '45 s', '45 s'],
  ['formatDuration', [7.5], '7,5 s', '7,5 s'],
  ['formatDuration', [75], '1 min 15 s', '1 min 15 s'],
  ['formatDuration', [4500], '1 h 15 min', '1 h 15 min'],
  ['formatDurationToTheSecond', [3725], '1 h 2 min 5 s', '1 h 2 min 5 s'],
  ['formatDurationToTheSecond', [0], '0 s', '0 s'],
  ['formatClock', [615], '0:10:15', '0:10:15'],
  ['formatHours', [11100], '3 h 5 min', '3 h 5 min'],
  ['formatHours', [0], '0 min', '0 min'],

  ['formatRange', [240, 265, ' W'], '240–265 W', '240–265 W'],
  ['formatRange', [1000, 1200, ' W'], '1.000–1.200 W', '1000–1200 W'],
  ['formatRange', [96, 106, '%'], '96–106%', `96–106${NBSP}%`],
  ['formatRange', [75, 75, '%'], '75%', `75${NBSP}%`],

  ['formatShare', [0.95], '95%', `95${NBSP}%`],
  ['formatShare', [0.725], '72,5%', `72,5${NBSP}%`],
  ['formatPercent', [35], '35%', `35${NBSP}%`],
  ['formatPercent', [100], '100%', `100${NBSP}%`],
  ['formatPercent', [-3], '−3%', `−3${NBSP}%`],
  ['formatPercentToTenth', [3.3], '3,3%', `3,3${NBSP}%`],
  ['formatPercentToTenth', [2], '2,0%', `2,0${NBSP}%`],
  ['formatRoadLength', [850], '850 m', '850 m'],
  ['formatRoadLength', [2140], '2,1 km', '2,1 km'],
  ['formatDistanceTick', [500], '500 m', '500 m'],
  ['formatDistanceTick', [1500], '1,5 km', '1,5 km'],
  ['formatDistanceTick', [20000], '20 km', '20 km'],
  ['formatClimbRate', [934], '934 m/h', '934 m/h'],
  ['formatClimbRate', [1050], '1.050 m/h', '1050 m/h'],
  ['formatShareRange', [0.97, 1.02], '97–102%', `97–102${NBSP}%`],
  ['formatShareRange', [0.725, 0.8], '72,5–80%', `72,5–80${NBSP}%`],
  ['formatShareRange', [0.92, 0.92], '92%', `92${NBSP}%`],
  ['formatShareChange', [0.048], '+4,8%', `+4,8${NBSP}%`],
  ['formatShareChange', [-0.016], '−1,6%', `−1,6${NBSP}%`],
  ['formatShareChange', [0], '0%', `0${NBSP}%`],

  ['formatSecondsChangeRange', [2, 6], '+2 a +6 s', '+2 a +6 s'],
  ['formatSecondsChangeRange', [-3, 1.5], '−3 a +1,5 s', '−3 a +1,5 s'],
  ['formatSecondsChangeRange', [4, 4], '+4 s', '+4 s'],

  // The tests are in UTC (vite.config.ts).
  [
    'formatDateTime',
    ['2026-11-30T19:55:00Z'],
    '30 de nov. de 2026, 19:55',
    '30 nov 2026, 19:55',
  ],
  [
    'formatDayOfInstant',
    ['2026-11-10T21:14:00Z'],
    '10 de nov. de 2026',
    '10 nov 2026',
  ],
  ['formatTimeOfDay', ['2026-11-30T07:30:00Z', 'UTC'], '07:30', '07:30'],
  [
    'formatTimeOfDay',
    ['2026-11-30T07:30:00Z', 'America/Sao_Paulo'],
    '04:30',
    '04:30',
  ],

  ['formatWeekday', ['2026-11-23'], 'seg.', 'lun'],
  ['formatWeekday', ['2026-11-28'], 'sáb.', 'sáb'],
  ['formatWeekdayInFull', ['2026-11-23'], 'segunda-feira', 'lunes'],
  ['formatWeekdayAsSaid', ['2026-11-23'], 'segunda', 'lunes'],
  ['formatWeekdayAsSaid', ['2026-11-28'], 'sábado', 'sábado'],
  [
    'formatDayInFull',
    ['2026-11-23'],
    'segunda-feira, 23 de novembro de 2026',
    'lunes, 23 de noviembre de 2026',
  ],
  [
    'formatWeekdayAndDay',
    ['2026-11-23'],
    'segunda-feira, 23 de nov.',
    'lunes, 23 nov',
  ],
  ['formatDayOfWeek', ['2026-11-23'], 'seg., 23 de nov.', 'lun, 23 nov'],
  [
    'formatWeekdayAndDate',
    ['2026-11-24'],
    'ter., 24 de nov. de 2026',
    'mar, 24 nov 2026',
  ],
  ['formatDayNumber', ['2026-11-03'], '3', '3'],
  ['formatMonth', ['2026-11-23'], 'novembro de 2026', 'noviembre de 2026'],
  [
    'formatDays',
    ['2026-11-23', '2026-11-29'],
    `23${THIN}–${THIN}29 de nov. de 2026`,
    '23–29 nov 2026',
  ],
  [
    'formatDays',
    ['2026-11-30', '2026-12-06'],
    `30 de nov.${THIN}–${THIN}6 de dez. de 2026`,
    `30 nov${THIN}–${THIN}6 dic 2026`,
  ],
  [
    'formatDays',
    ['2026-12-28', '2027-01-03'],
    `28 de dez. de 2026${THIN}–${THIN}3 de jan. de 2027`,
    `28 dic 2026${THIN}–${THIN}3 ene 2027`,
  ],

  ['formatDistance', [42195, 'run'], '42,2 km', '42,2 km'],
  ['formatDistance', [1500, 'swim'], '1.500 m', '1500 m'],
  ['formatMetres', [920], '920 m', '920 m'],
  ['formatMetres', [7400.4], '7.400 m', '7400 m'],
  ['formatKilometres', [42.195], '42,195 km', '42,195 km'],
  ['formatKilometres', [1000], '1.000 km', '1000 km'],
  ['formatFactor', [1.04], '1,04', '1,04'],
  ['formatFactor', [0.9851], '0,985', '0,985'],
  ['formatFactor', [1], '1,00', '1,00'],

  ['formatAsItIs', [2], '2', '2'],
  ['formatAsItIs', [2.5], '2,5', '2,5'],
  ['formatAsItIs', [1200], '1200', '1200'],

  // The second is the tick as d3 writes it, whose decimals are kept.
  ['formatDefaultTick', [250, '250'], '250', '250'],
  ['formatDefaultTick', [250, '250.0'], '250,0', '250,0'],
  ['formatDefaultTick', [-0.5, '−0.5'], '−0,5', '−0,5'],
  ['formatDefaultTick', [1000, '1,000'], '1.000', '1000'],
  ['formatDefaultTick', [12000, '12,000'], '12.000', '12.000'],

  ['formatHoursAsSent', [1], '1 hora', '1 hora'],
  ['formatHoursAsSent', [7.5], '7,5 horas', '7,5 horas'],
  ['formatHoursAsSent', [40], '40 horas', '40 horas'],
  // Below 2 Portuguese keeps the singular; Spanish has it for 1 alone.
  ['formatHoursAsSent', [1.5], '1,5 hora', '1,5 horas'],
  ['formatHoursAsSent', [0], '0 hora', '0 horas'],

  ['formatPace', [245], '4:05', '4:05'],
  ['formatPace', [100.5], '1:40,5', '1:40,5'],
  ['formatPace', [9.5], '0:09,5', '0:09,5'],
  // A request holds one form in every language, with the point.
  ['formatPaceForRequest', [245], '4:05', '4:05'],
  ['formatPaceForRequest', [100.5], '1:40.5', '1:40.5'],

  // Each kind is in `activityTypeWords.languages.test.ts`.
  ['formatActivityType', ['VirtualRide'], 'Pedal virtual', 'Bici virtual'],
  ['countOf', [2, 'dia', 'dias'], '2 dias', '2 dias'],
]

const write = (name: Formatter, given: unknown[]) =>
  (format[name] as (...values: unknown[]) => string)(...given)

describe.each(['pt', 'es'] as const)('in %s', (language) => {
  it.each(CASES)('%s of %j', (name, given, pt, es) => {
    speaking(language)
    expect(write(name, given)).toBe(language === 'pt' ? pt : es)
  })
})

it('leaves no formatter out', () => {
  const written = new Set<string>(CASES.map(([name]) => name))
  expect(
    Object.keys(format).filter(
      (name) => name !== 'dayToDate' && !written.has(name),
    ),
  ).toEqual([])
})

it('writes a weekday with its day and year in English with no comma', () => {
  speaking('en')
  expect(format.formatWeekdayAndDate('2026-11-24')).toBe('Tue 24 Nov 2026')
})

it('writes a whole number of percent as it was typed in English, and as a share elsewhere', () => {
  for (const percent of [0, 5, 35, 100]) {
    speaking('en')
    expect(format.formatPercent(percent)).toBe(`${percent}%`)
    for (const language of ['pt', 'es'] as const) {
      speaking(language)
      expect(format.formatPercent(percent)).toBe(
        format.formatShare(percent / 100),
      )
    }
  }
})

it('writes the language spoken when it is asked, not the one before', () => {
  speaking('pt')
  expect(format.formatNumber(43.2)).toBe('43,2')
  speaking('en')
  expect(format.formatNumber(43.2)).toBe('43.2')
})
