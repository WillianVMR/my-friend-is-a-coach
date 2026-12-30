import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type {
  GarminDoor as Door,
  GarminFetchShown,
  GarminTryShown,
} from '../../api/types'
import { speaking } from '../../test/language'
import { GarminDoor } from './GarminDoor'

/** Garmin's door in Portuguese and Spanish. Every try is made up. */

const SAID = [
  {
    language: 'pt',
    noTry:
      'Há uma chave definida. A primeira tentativa vem com a próxima busca programada.',
    noFetch: 'Nada foi buscado no Garmin até agora.',
    fetched:
      'Última consulta em 30 de nov. de 2026, 20:15. O Garmin lista 23 treinos: 11 já salvos aqui, 5 trazidos do Garmin, 1 que não pôde ser lido e 3 à espera.',
    fetchedOne:
      'Última consulta em 30 de nov. de 2026, 20:15. O Garmin lista 1 treino: 1 já salvo aqui, 0 trazido do Garmin, 0 que não pôde ser lido e 1 à espera.',
    ended: {
      busy: 'A busca parou porque havia uma sincronização em andamento. A próxima continua.',
      out_of_time: 'O tempo da busca acabou. A próxima continua.',
      rate_limited: 'A busca parou: solicitações demais ao Garmin.',
      unauthorized:
        'A busca parou: o Garmin não aceitou o acesso que tinha dado.',
      unreachable: 'A busca parou: nenhuma resposta utilizável do Garmin.',
      other: 'A busca parou: resposta inesperada do Garmin.',
    },
    unfinished:
      'A busca não foi concluída: ainda está em andamento, ou o servidor parou.',
    looked: 'Última consulta em 30 de nov. de 2026, 20:15.',
    soon: 'A chave do Garmin vence em 10 de dez. de 2026. Defina uma nova no servidor para continuar buscando.',
    gone: 'A chave do Garmin venceu em 10 de dez. de 2026. Defina uma nova no servidor para continuar buscando.',
    one: 'O Garmin deixou este servidor entrar em 1 de 1 tentativa. Última tentativa: 30 de nov. de 2026, 19:55, entrada permitida.',
    many: 'O Garmin deixou este servidor entrar em 9 de 11 tentativas. Última tentativa: 30 de nov. de 2026, 19:55, entrada permitida.',
    none: 'Nenhuma tentativa contou até agora. Última tentativa: 30 de nov. de 2026, 19:55, chave não aceita.',
    eachTry: 'Todas as tentativas',
    tries: [
      '30 de nov. de 2026, 19:55: entrada permitida',
      '29 de nov. de 2026, 19:55: chave não aceita',
      '28 de nov. de 2026, 19:55: entrada recusada',
      '27 de nov. de 2026, 19:55: solicitações demais',
      '26 de nov. de 2026, 19:55: nenhuma resposta utilizável',
      '25 de nov. de 2026, 19:55: resposta inesperada (404)',
      '24 de nov. de 2026, 19:55: resposta inesperada',
      '23 de nov. de 2026, 19:55: o servidor parou antes da resposta',
    ],
  },
  {
    language: 'es',
    noTry:
      'Hay una clave definida. El primer intento llega con la próxima descarga programada.',
    noFetch: 'Aún no se ha descargado nada de Garmin.',
    fetched:
      'Última consulta el 30 nov 2026, 20:15. Garmin lista 23 entrenamientos: 11 ya guardados aquí, 5 traídos de Garmin, 1 que no se pudo leer y 3 pendientes.',
    fetchedOne:
      'Última consulta el 30 nov 2026, 20:15. Garmin lista 1 entrenamiento: 1 ya guardado aquí, 0 traídos de Garmin, 0 que no se pudieron leer y 1 pendiente.',
    ended: {
      busy: 'La descarga se detuvo porque había una sincronización en curso. La próxima continúa.',
      out_of_time: 'Se acabó el tiempo de la descarga. La próxima continúa.',
      rate_limited: 'La descarga se detuvo: demasiadas solicitudes a Garmin.',
      unauthorized:
        'La descarga se detuvo: Garmin no aceptó el acceso que había dado.',
      unreachable:
        'La descarga se detuvo: ninguna respuesta utilizable de Garmin.',
      other: 'La descarga se detuvo: respuesta inesperada de Garmin.',
    },
    unfinished:
      'La descarga no ha terminado: sigue en curso, o el servidor se detuvo.',
    looked: 'Última consulta el 30 nov 2026, 20:15.',
    soon: 'La clave de Garmin vence el 10 dic 2026. Define una nueva en el servidor para seguir descargando.',
    gone: 'La clave de Garmin venció el 10 dic 2026. Define una nueva en el servidor para seguir descargando.',
    one: 'Garmin dejó entrar a este servidor en 1 de 1 intento. Último intento: 30 nov 2026, 19:55, entrada permitida.',
    many: 'Garmin dejó entrar a este servidor en 9 de 11 intentos. Último intento: 30 nov 2026, 19:55, entrada permitida.',
    none: 'Ningún intento ha contado hasta ahora. Último intento: 30 nov 2026, 19:55, clave no aceptada.',
    eachTry: 'Todos los intentos',
    tries: [
      '30 nov 2026, 19:55: entrada permitida',
      '29 nov 2026, 19:55: clave no aceptada',
      '28 nov 2026, 19:55: entrada rechazada',
      '27 nov 2026, 19:55: demasiadas solicitudes',
      '26 nov 2026, 19:55: ninguna respuesta utilizable',
      '25 nov 2026, 19:55: respuesta inesperada (404)',
      '24 nov 2026, 19:55: respuesta inesperada',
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

const doorOf = (some: Partial<Door> = {}): Door => ({
  granted: 1,
  counted: 1,
  tries: [LET_IN],
  fetch: null,
  key_ends: null,
  key_warning: null,
  ...some,
})

const FETCH: GarminFetchShown = {
  at: '2026-11-30T20:15:02Z',
  ended: 'done',
  counts_known: true,
  // Seven values, the first not the sum of the four parts a screen might add up.
  listed: 23,
  here_already: 11,
  from_garmin: 5,
  unread: 1,
  waiting: 3,
  added: 4,
  days_filled: 7,
}

describe.each(SAID)('Garmin’s door in $language', (said) => {
  it('waits for the first try', () => {
    speaking(said.language)
    render(<GarminDoor door={doorOf({ granted: 0, counted: 0, tries: [] })} />)

    expect(screen.getByRole('group', { name: 'Garmin' })).toBeInTheDocument()
    expect(screen.getByText(said.noTry)).toBeInTheDocument()
    expect(screen.getByText(said.noFetch)).toBeInTheDocument()
    expect(screen.queryByText(said.eachTry)).toBeNull()
  })

  it.each([
    ['one', { granted: 1, counted: 1, tries: [LET_IN] }],
    ['many', { granted: 9, counted: 11, tries: [LET_IN] }],
    ['none', { granted: 0, counted: 0, tries: [tryOf(30, 'wrong_key', 401)] }],
  ] as const)('says how many tries were let in: %s', (of, door) => {
    speaking(said.language)
    render(<GarminDoor door={doorOf({ ...door, tries: [...door.tries] })} />)

    expect(screen.getByText(said[of])).toBeInTheDocument()
  })

  it('says what came of each try', async () => {
    speaking(said.language)
    render(<GarminDoor door={doorOf({ counted: 6, tries: TRIES })} />)

    await userEvent.click(screen.getByText(said.eachTry))
    expect(
      screen.getAllByRole('listitem').map((item) => item.textContent),
    ).toEqual(said.tries)
  })

  it('says what Garmin lists and what became of it', () => {
    speaking(said.language)
    const { rerender } = render(<GarminDoor door={doorOf({ fetch: FETCH })} />)
    expect(screen.getByText(said.fetched)).toBeInTheDocument()

    const one = {
      ...FETCH,
      listed: 1,
      here_already: 1,
      from_garmin: 0,
      unread: 0,
      waiting: 1,
    }
    rerender(<GarminDoor door={doorOf({ fetch: one })} />)
    expect(screen.getByText(said.fetchedOne)).toBeInTheDocument()
  })

  it.each([
    'busy',
    'out_of_time',
    'rate_limited',
    'unauthorized',
    'unreachable',
    'other',
  ] as const)('says how a fetch ended: %s', (ended) => {
    speaking(said.language)
    const fetch = { ...FETCH, ended, counts_known: false }
    render(<GarminDoor door={doorOf({ fetch })} />)

    expect(
      screen.getByText(`${said.looked} ${said.ended[ended]}`),
    ).toBeInTheDocument()
  })

  it('says that a fetch did not end', () => {
    speaking(said.language)
    const fetch = { ...FETCH, ended: null, counts_known: false }
    render(<GarminDoor door={doorOf({ fetch })} />)

    expect(
      screen.getByText(`${said.looked} ${said.unfinished}`),
    ).toBeInTheDocument()
  })

  it.each([
    ['soon', 'soon'],
    ['ended', 'gone'],
  ] as const)("warns of the key's end: %s", (key_warning, of) => {
    speaking(said.language)
    render(
      <GarminDoor door={doorOf({ key_ends: '2026-12-10', key_warning })} />,
    )

    expect(screen.getByText(said[of])).toBeInTheDocument()
  })
})
