import { describe, expect, it } from 'vitest'
import { speaking } from '../../test/language'
import { whatWaits } from './waits'

/** What still waits in Portuguese and Spanish, one of each and many. Every count is made up. */

const SAID = [
  {
    language: 'pt',
    one: [
      '1 atividade aguarda os dados detalhados.',
      '1 treino de natação na piscina aguarda as voltas.',
      '1 atividade aguarda o cálculo dos números.',
    ],
    many: [
      '12 atividades aguardam os dados detalhados.',
      '3 treinos de natação na piscina aguardam as voltas.',
      '2 atividades aguardam o cálculo dos números.',
    ],
  },
  {
    language: 'es',
    one: [
      '1 actividad espera sus datos detallados.',
      '1 sesión de natación en piscina espera sus vueltas.',
      '1 actividad espera el cálculo de sus números.',
    ],
    many: [
      '12 actividades esperan sus datos detallados.',
      '3 sesiones de natación en piscina esperan sus vueltas.',
      '2 actividades esperan el cálculo de sus números.',
    ],
  },
] as const

describe.each(SAID)('what still waits, in $language', (said) => {
  const sentences = (streams: number, laps: number, numbers: number) =>
    whatWaits({ streams, laps, numbers }).map((one) => one.sentence)

  it('says one and many of each', () => {
    speaking(said.language)

    expect(sentences(1, 1, 1)).toEqual(said.one)
    expect(sentences(12, 3, 2)).toEqual(said.many)
  })

  it('says only what waits', () => {
    speaking(said.language)

    expect(sentences(0, 3, 0)).toEqual([said.many[1]])
    expect(sentences(0, 0, 0)).toEqual([])
  })
})
