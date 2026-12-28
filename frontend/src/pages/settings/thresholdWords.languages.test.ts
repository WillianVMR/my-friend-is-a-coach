import { describe, expect, it } from 'vitest'
import { thresholdsExample } from '../../test/examples'
import { speaking } from '../../test/language'
import { wordsNow } from '../../words/catalog'
import {
  NAMES,
  SOURCES,
  SPOKEN,
  SPORT_NAMES,
  thresholdInLineWords,
  thresholdKey,
  thresholdNameWords,
  thresholdOnButtonWords,
  typingHint,
  typingHintNow,
  UNITS,
} from './thresholdWords'

/** The words of a threshold that Settings, Planning and Statistics share, in the order of the server's nine. */

const NINE = thresholdsExample.thresholds

const SAID = [
  {
    language: 'en',
    names: [
      'Bike FTP',
      'Bike LTHR',
      'Bike maximum heart rate',
      'Run threshold pace',
      'Run LTHR',
      'Run maximum heart rate',
      'Swim CSS',
      'Swim LTHR',
      'Swim maximum heart rate',
    ],
    inLine: [
      'the bike’s FTP',
      'the bike’s LTHR',
      'the bike’s maximum heart rate',
      'the run’s threshold pace',
      'the run’s LTHR',
      'the run’s maximum heart rate',
      'the swim’s CSS',
      'the swim’s LTHR',
      'the swim’s maximum heart rate',
    ],
    onTheBikesButtons: ['FTP', 'LTHR', 'Maximum heart rate'],
    hints: {
      ftp: 'A whole number from 50 to 600.',
      threshold_pace:
        'Minutes and two digits of seconds, like 4:05, from 2:30 to 10:00.',
      css: 'Minutes and two digits of seconds, like 1:40, or with a half second, like 1:40.5, from 0:50 to 5:00.',
    },
  },
  {
    language: 'pt',
    names: [
      'FTP da bike',
      'LTHR da bike',
      'Frequência cardíaca máxima da bike',
      'Ritmo de limiar da corrida',
      'LTHR da corrida',
      'Frequência cardíaca máxima da corrida',
      'CSS da natação',
      'LTHR da natação',
      'Frequência cardíaca máxima da natação',
    ],
    inLine: [
      'o FTP da bike',
      'o LTHR da bike',
      'a frequência cardíaca máxima da bike',
      'o ritmo de limiar da corrida',
      'o LTHR da corrida',
      'a frequência cardíaca máxima da corrida',
      'o CSS da natação',
      'o LTHR da natação',
      'a frequência cardíaca máxima da natação',
    ],
    onTheBikesButtons: [
      'o FTP da bike',
      'o LTHR da bike',
      'a frequência cardíaca máxima da bike',
    ],
    hints: {
      ftp: 'Um número inteiro de 50 a 600.',
      threshold_pace:
        'Minutos e dois dígitos de segundos, como 4:05, de 2:30 a 10:00.',
      css: 'Minutos e dois dígitos de segundos, como 1:40, ou com meio segundo, como 1:40,5, de 0:50 a 5:00.',
    },
  },
  {
    language: 'es',
    names: [
      'FTP de la bici',
      'LTHR de la bici',
      'Frecuencia cardíaca máxima de la bici',
      'Ritmo umbral de la carrera a pie',
      'LTHR de la carrera a pie',
      'Frecuencia cardíaca máxima de la carrera a pie',
      'CSS de la natación',
      'LTHR de la natación',
      'Frecuencia cardíaca máxima de la natación',
    ],
    inLine: [
      'el FTP de la bici',
      'el LTHR de la bici',
      'la frecuencia cardíaca máxima de la bici',
      'el ritmo umbral de la carrera a pie',
      'el LTHR de la carrera a pie',
      'la frecuencia cardíaca máxima de la carrera a pie',
      'el CSS de la natación',
      'el LTHR de la natación',
      'la frecuencia cardíaca máxima de la natación',
    ],
    onTheBikesButtons: [
      'el FTP de la bici',
      'el LTHR de la bici',
      'la frecuencia cardíaca máxima de la bici',
    ],
    hints: {
      ftp: 'Un número entero de 50 a 600.',
      threshold_pace:
        'Minutos y dos dígitos de segundos, como 4:05, de 2:30 a 10:00.',
      css: 'Minutos y dos dígitos de segundos, como 1:40, o con medio segundo, como 1:40,5, de 0:50 a 5:00.',
    },
  },
] as const

describe.each(SAID)('the nine thresholds in $language', (said) => {
  it('have a name, and a form inside a sentence', () => {
    speaking(said.language)
    const names = wordsNow(thresholdNameWords)
    const inLine = wordsNow(thresholdInLineWords)

    expect(NINE.map((one) => names[thresholdKey(one)])).toEqual(said.names)
    expect(NINE.map((one) => inLine[thresholdKey(one)])).toEqual(said.inLine)
  })

  it('say on a button whose they are, but for the bike’s in English', () => {
    speaking(said.language)
    const onButton = wordsNow(thresholdOnButtonWords)

    expect(NINE.map((one) => onButton[thresholdKey(one)])).toEqual([
      ...said.onTheBikesButtons,
      ...said.inLine.slice(3),
    ])
  })

  it('say how a value is typed, with the mark the field takes', () => {
    speaking(said.language)

    expect(typingHintNow('ftp', 50, 600)).toBe(said.hints.ftp)
    expect(typingHintNow('threshold_pace', 150, 600)).toBe(
      said.hints.threshold_pace,
    )
    expect(typingHintNow('css', 50, 300)).toBe(said.hints.css)
  })
})

it('stay English under the names that Statistics and a marker goal read', () => {
  speaking('pt')

  expect(SPORT_NAMES).toEqual({ bike: 'Bike', run: 'Run', swim: 'Swim' })
  expect(NAMES.max_hr).toBe('Maximum heart rate')
  expect(SPOKEN.max_hr).toBe('maximum heart rate')
  expect(UNITS.css).toBe('per 100 m')
  expect(SOURCES.manual).toBe('typed by hand')
  expect(typingHint('lthr', 80, 220)).toBe('A whole number from 80 to 220.')
})
