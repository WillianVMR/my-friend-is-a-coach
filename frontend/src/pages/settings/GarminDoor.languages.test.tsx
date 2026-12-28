import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { GarminTryShown } from '../../api/types'
import { speaking } from '../../test/language'
import { GarminDoor } from './GarminDoor'

/** Garmin's door in Portuguese and Spanish. Every try is made up. */

const SAID = [
  {
    language: 'pt',
    noTry:
      'Há uma chave definida. A primeira tentativa vem com a próxima sincronização programada.',
    onlyATest: 'Isto só testa a conexão. Nenhum dado do Garmin é lido.',
    one: 'O Garmin deixou este servidor entrar em 1 de 1 tentativa. Última tentativa: 30 de nov. de 2026, 19:55, entrada permitida.',
    many: 'O Garmin deixou este servidor entrar em 9 de 11 tentativas. Última tentativa: 30 de nov. de 2026, 19:55, entrada permitida.',
    none: 'Nenhuma tentativa contou até agora. Última tentativa: 30 de nov. de 2026, 19:55, chave não aceita.',
    eachTry: 'Cada tentativa',
    tries: [
      '30 de nov. de 2026, 19:55: entrada permitida',
      '29 de nov. de 2026, 19:55: chave não aceita',
      '28 de nov. de 2026, 19:55: entrada recusada',
      '27 de nov. de 2026, 19:55: solicitações demais',
      '26 de nov. de 2026, 19:55: nenhuma resposta utilizável',
      '25 de nov. de 2026, 19:55: uma resposta inesperada (404)',
      '24 de nov. de 2026, 19:55: uma resposta inesperada',
      '23 de nov. de 2026, 19:55: o servidor parou antes da resposta',
    ],
  },
  {
    language: 'es',
    noTry:
      'Hay una clave definida. El primer intento llega con la próxima sincronización programada.',
    onlyATest: 'Esto solo prueba la conexión. No se lee ningún dato de Garmin.',
    one: 'Garmin dejó entrar a este servidor en 1 de 1 intento. Último intento: 30 nov 2026, 19:55, entrada permitida.',
    many: 'Garmin dejó entrar a este servidor en 9 de 11 intentos. Último intento: 30 nov 2026, 19:55, entrada permitida.',
    none: 'Ningún intento ha contado hasta ahora. Último intento: 30 nov 2026, 19:55, clave no aceptada.',
    eachTry: 'Cada intento',
    tries: [
      '30 nov 2026, 19:55: entrada permitida',
      '29 nov 2026, 19:55: clave no aceptada',
      '28 nov 2026, 19:55: entrada rechazada',
      '27 nov 2026, 19:55: demasiadas solicitudes',
      '26 nov 2026, 19:55: ninguna respuesta utilizable',
      '25 nov 2026, 19:55: una respuesta inesperada (404)',
      '24 nov 2026, 19:55: una respuesta inesperada',
      '23 nov 2026, 19:55: el servidor se detuvo antes de la respuesta',
    ],
  },
] as const

const tryOf = (
  day: number,
  outcome: GarminTryShown['outcome'],
  status_code: number | null,
): GarminTryShown => ({ at: `2026-11-${day}T19:55:09Z`, outcome, status_code })

const LET_IN = tryOf(30, 'granted', 200)
const TRIES = [
  LET_IN,
  tryOf(29, 'wrong_key', 401),
  tryOf(28, 'refused', 500),
  tryOf(27, 'rate_limited', 429),
  tryOf(26, 'unreachable', null),
  tryOf(25, 'other', 404),
  tryOf(24, 'other', null),
  tryOf(23, null, null),
]

describe.each(SAID)('Garmin’s door in $language', (said) => {
  it('waits for the first try', () => {
    speaking(said.language)
    render(<GarminDoor door={{ granted: 0, counted: 0, tries: [] }} />)

    expect(screen.getByRole('group', { name: 'Garmin' })).toBeInTheDocument()
    expect(screen.getByText(said.noTry)).toBeInTheDocument()
    expect(screen.getByText(said.onlyATest)).toBeInTheDocument()
    expect(screen.queryByText(said.eachTry)).toBeNull()
  })

  it.each([
    ['one', { granted: 1, counted: 1, tries: [LET_IN] }],
    ['many', { granted: 9, counted: 11, tries: [LET_IN] }],
    ['none', { granted: 0, counted: 0, tries: [tryOf(30, 'wrong_key', 401)] }],
  ] as const)('says how many tries were let in: %s', (of, door) => {
    speaking(said.language)
    render(<GarminDoor door={{ ...door, tries: [...door.tries] }} />)

    expect(screen.getByText(said[of])).toBeInTheDocument()
  })

  it('says what came of each try', async () => {
    speaking(said.language)
    render(<GarminDoor door={{ granted: 1, counted: 6, tries: TRIES }} />)

    await userEvent.click(screen.getByText(said.eachTry))
    expect(
      screen.getAllByRole('listitem').map((item) => item.textContent),
    ).toEqual(said.tries)
  })
})
