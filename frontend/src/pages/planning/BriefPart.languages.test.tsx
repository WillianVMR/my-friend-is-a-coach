import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { DRAFT_IT } from '../../../mock/draftIt'
import type { Plan, WeekBriefOptions } from '../../api/types'
import { loggedIn, stubBackend } from '../../test/backend'
import { nothingToOfferRoutes } from '../../test/editOptions'
import {
  coachConversationExample,
  coachExample,
  planBriefExample,
  planExample,
  publishStatusExample,
} from '../../test/examples'
import { accountLanguageRoutes, speaking } from '../../test/language'
import { renderApp } from '../../test/render'
import { noReportRoutes } from '../../test/report'
import { wordsNow } from '../../words/catalog'
import { LANGUAGES } from '../../words/language'
import { briefWords, noLongWords, setLongWords } from './briefWords'

/**
 * The week's brief as a form in Portuguese and Spanish, from the made-up
 * example with some of it changed. The names of templates and the server's
 * sentences are as the stubbed server sends them, in English.
 */

const SAID = [
  {
    language: 'pt',
    generate: 'Gerar',
    heading: 'As orientações desta semana',
    closed:
      '“Gerar” preenche a semana como a metodologia faz, a menos que as orientações digam outra coisa.',
    fillIn: 'Preencher as orientações desta semana',
    ask: 'Pedir um rascunho ao treinador',
    box: 'Mensagem ao treinador',
    draftIt:
      'Faça um rascunho das orientações para a semana que “Gerar” cria agora.',
    partLeftOff:
      'Uma parte que fica desmarcada é preenchida pela metodologia, como quando não há orientações.',
    load: [
      'Carga',
      'Definir a carga',
      '477,0, definida pela progressão do plano.',
    ],
    split: [
      'Divisão por esporte',
      'Definir a divisão por esporte',
      'Bike 62,5% e corrida 37,5%.',
    ],
    bricks: ['Bricks', 'Definir os bricks', 'Sábado: bike e depois corrida'],
    days: ['Esportes por dia', 'Definir os esportes por dia', ''],
    keys: [
      'Treinos-chave',
      'Definir os treinos-chave',
      'Short intervals, nível 3Long run intervals, nível 2',
    ],
    ride: ['Pedal longo', 'Definir o pedal longo', '1 h 30 min.'],
    run: [
      'Corrida longa',
      'Definir a corrida longa',
      'Esta semana não tem corrida longa.',
    ],
    mostWarned:
      'A metodologia pediria no máximo 520,5. Uma carga maior é planejada tal como foi digitada, e a semana fica marcada com um aviso.',
    why: 'Motivo (opcional)',
    settings: 'Configurações',
    ownSplit:
      'Sua própria divisão por esporte, definida em Configurações: bike 70% e corrida 30%.',
    startsFromOwnSplit:
      'Os percentuais partem da sua própria divisão por esporte, definida em Configurações.',
    splitRule:
      'Os percentuais variam de 5% em 5%, são de no mínimo 10% e somam 100%.',
    runShare: 'Corrida, em %',
    saturday: 'Sábado',
    kinds: ['Nenhum brick', 'Bike e depois corrida'],
    tuesday: 'Terça-feira',
    sports: ['Bike', 'Corrida'],
    takes: 'Esta semana aceita de 1 a 2 treinos-chave.',
    takesOne: 'Esta semana aceita 1 treino-chave.',
    second: 'Treino-chave 2',
    level: 'Nível',
    levels: ['Nível 1', 'Nível 2', 'Nível 3'],
    remove: ['Remover', 'Remover o treino-chave 2'],
    add: 'Adicionar um treino-chave',
    refused: 'Sem orientações, esta semana é recusada. Made-up refusal.',
    noBrick: 'Sábado: nenhum brick nesta semana',
    noKey: 'As orientações não podem definir treinos-chave nesta semana.',
  },
  {
    language: 'es',
    generate: 'Generar',
    heading: 'Las indicaciones de esta semana',
    closed:
      '«Generar» completa la semana como lo hace la metodología, salvo que las indicaciones digan otra cosa.',
    fillIn: 'Completar las indicaciones de esta semana',
    ask: 'Pedir un borrador al entrenador',
    box: 'Mensaje al entrenador',
    draftIt:
      'Haz un borrador de las indicaciones para la semana que «Generar» crea ahora.',
    partLeftOff:
      'La metodología completa las partes que quedan sin marcar, como cuando no hay indicaciones.',
    load: [
      'Carga',
      'Definir la carga',
      '477,0, definida por la progresión del plan.',
    ],
    split: [
      'Reparto por deporte',
      'Definir el reparto por deporte',
      'Bici 62,5 % y carrera 37,5 %.',
    ],
    bricks: ['Bricks', 'Definir los bricks', 'Sábado: bici y luego carrera'],
    days: ['Deportes por día', 'Definir los deportes por día', ''],
    keys: [
      'Sesiones clave',
      'Definir las sesiones clave',
      'Short intervals, nivel 3Long run intervals, nivel 2',
    ],
    ride: ['Salida larga', 'Definir la salida larga', '1 h 30 min.'],
    run: [
      'Rodaje largo',
      'Definir el rodaje largo',
      'Esta semana no tiene rodaje largo.',
    ],
    mostWarned:
      'La metodología pediría como máximo 520,5. Una carga mayor se planifica tal como se escribió, y la semana queda marcada con un aviso.',
    why: 'Motivo (opcional)',
    settings: 'Configuración',
    ownSplit:
      'Tu propio reparto por deporte, definido en Configuración: bici 70 % y carrera 30 %.',
    startsFromOwnSplit:
      'Los porcentajes parten de tu propio reparto por deporte, definido en Configuración.',
    splitRule:
      'Cada porcentaje va de 5 % en 5 %, es del 10 % como mínimo, y todos suman el 100 %.',
    runShare: 'Carrera, en %',
    saturday: 'Sábado',
    kinds: ['Ningún brick', 'Bici y luego carrera'],
    tuesday: 'Martes',
    sports: ['Bici', 'Carrera'],
    takes: 'Esta semana admite de 1 a 2 sesiones clave.',
    takesOne: 'Esta semana admite 1 sesión clave.',
    second: 'Sesión clave 2',
    level: 'Nivel',
    levels: ['Nivel 1', 'Nivel 2', 'Nivel 3'],
    remove: ['Quitar', 'Quitar la sesión clave 2'],
    add: 'Añadir una sesión clave',
    refused: 'Sin indicaciones, esta semana se rechaza. Made-up refusal.',
    noBrick: 'Sábado: ningún brick esta semana',
    noKey: 'Las indicaciones no pueden definir sesiones clave en esta semana.',
  },
] as const

const json = (body: unknown) => () => Response.json(body)

/** What an element says, its spaces told as one: Spanish puts a hard one before a percent sign. */
const text = (element: Element | null) =>
  (element?.textContent ?? '').replace(/\s+/g, ' ')

/** Nothing generated yet: Generate makes the week of the brief's example. */
const READY: Plan = {
  ...planExample,
  next: {
    week_start: planBriefExample.week_start,
    week_end: planBriefExample.week_end,
    planned: false,
    edited: false,
  },
  plan: null,
}

const CONVERSATION = `GET /api/v1/coach/conversations/${coachConversationExample.id}`

describe.each(SAID)('the brief of the week in $language', (said) => {
  async function open(changed: Partial<WeekBriefOptions> = {}) {
    speaking(said.language)
    stubBackend({
      'GET /api/v1/auth/me': loggedIn,
      ...accountLanguageRoutes(said.language),
      'GET /api/v1/coach': json(coachExample),
      'GET /api/v1/coach/conversations': json({
        conversations: [
          {
            id: coachConversationExample.id,
            title: coachConversationExample.title,
            started_at: coachConversationExample.started_at,
            athlete_messages: 3,
          },
        ],
      }),
      [CONVERSATION]: json(coachConversationExample),
      'GET /api/v1/plan': json(READY),
      [`GET /api/v1/plan/brief?week_start=${planBriefExample.week_start}`]:
        json({ ...planBriefExample, ...changed }),
      'GET /api/v1/publish/status': json(publishStatusExample),
      ...nothingToOfferRoutes,
      ...noReportRoutes,
    })
    renderApp('/planning')
    return within(await screen.findByRole('region', { name: said.generate }))
  }

  async function openBrief(changed: Partial<WeekBriefOptions> = {}) {
    const user = userEvent.setup()
    const block = await open(changed)
    await user.click(block.getByRole('button', { name: said.fillIn }))
    await block.findByText(said.partLeftOff)
    const group = (name: string) => block.getByRole('group', { name })
    const turn = async ([legend, box]: readonly [string, string, string]) => {
      await user.click(
        within(group(legend)).getByRole('checkbox', { name: box }),
      )
      return within(group(legend))
    }
    return { block, group, turn }
  }

  it('says what it is for while it is closed', async () => {
    const block = await open()

    expect(
      block.getByRole('heading', { level: 3, name: said.heading }),
    ).toBeInTheDocument()
    expect(block.getByText(said.closed)).toBeInTheDocument()
  })

  it('names every part, its box and what the methodology fills', async () => {
    const { group } = await openBrief()

    for (const [legend, box, filled] of [
      said.load,
      said.split,
      said.bricks,
      said.days,
      said.keys,
      said.ride,
      said.run,
    ]) {
      expect(text(group(legend))).toBe(legend + box + filled)
    }
  })

  it('asks for the load and the reason', async () => {
    const { block, turn } = await openBrief()

    const load = await turn(said.load)

    expect(
      load.getByRole('spinbutton', { name: said.load[0] }),
    ).toHaveAccessibleDescription(said.mostWarned)
    expect(block.getByRole('textbox', { name: said.why })).toBeInTheDocument()
  })

  it('says the athlete’s own split with the link to Settings inside the sentence', async () => {
    const { group, turn } = await openBrief({
      split: {
        ...planBriefExample.split,
        methodology: [
          { sport: 'bike', share: 0.7 },
          { sport: 'run', share: 0.3 },
        ],
        source: 'athlete',
      },
    })
    const link = within(group(said.split[0])).getByRole('link', {
      name: said.settings,
    })
    expect(link).toHaveAttribute('href', '/settings#preferences')
    expect(text(link.parentElement)).toBe(said.ownSplit)

    const split = await turn(said.split)

    expect(
      text(split.getByRole('link', { name: said.settings }).parentElement),
    ).toBe(said.startsFromOwnSplit)
    const run = split.getByRole('spinbutton', { name: said.runShare })
    const rule = document.getElementById(run.getAttribute('aria-describedby')!)
    expect(text(rule)).toBe(said.splitRule)
  })

  it('names the days, the kinds of brick and the sports', async () => {
    const { group, turn } = await openBrief()

    const bricks = await turn(said.bricks)
    const saturday = bricks.getByRole('combobox', { name: said.saturday })
    expect(
      within(saturday)
        .getAllByRole('option')
        .map((one) => one.textContent),
    ).toEqual(said.kinds)

    await turn(said.days)
    for (const sport of said.sports) {
      expect(
        within(group(said.tuesday)).getByRole('checkbox', { name: sport }),
      ).toBeChecked()
    }
  })

  it('names the key sessions, their levels and their buttons', async () => {
    const { turn } = await openBrief()

    const keys = await turn(said.keys)

    expect(keys.getByText(said.takes)).toBeInTheDocument()
    const second = within(keys.getByRole('group', { name: said.second }))
    expect(
      within(second.getByRole('combobox', { name: said.level }))
        .getAllByRole('option')
        .map((one) => one.textContent),
    ).toEqual(said.levels)
    const [reads, named] = said.remove
    expect(second.getByRole('button', { name: named })).toHaveTextContent(reads)
    expect(keys.getByRole('button', { name: said.add })).toBeInTheDocument()
  })

  it('counts one key session in the singular', async () => {
    const { turn } = await openBrief({
      keys: { ...planBriefExample.keys, least: 1, most: 1 },
    })

    expect((await turn(said.keys)).getByText(said.takesOne)).toBeInTheDocument()
  })

  it('says a week refused in the server’s sentence, and what it has none of', async () => {
    const { block, group } = await openBrief({
      refused: 'Made-up refusal',
      bricks: [{ ...planBriefExample.bricks[0]!, methodology: null }],
      keys: { ...planBriefExample.keys, least: 0, most: 0 },
    })

    expect(block.getByText(said.refused)).toBeInTheDocument()
    expect(group(said.bricks[0])).toHaveTextContent(said.noBrick)
    expect(group(said.keys[0])).toHaveTextContent(said.noKey)
  })

  it('gives the coach’s box its message, in the language spoken', async () => {
    const user = userEvent.setup()
    const block = await open()

    await user.click(await block.findByRole('button', { name: said.ask }))

    expect(await screen.findByRole('textbox', { name: said.box })).toHaveValue(
      said.draftIt,
    )
  })
})

it.each(LANGUAGES)(
  'gives the coach in %s the message the stand-in drafts a brief for',
  (language) => {
    speaking(language)
    expect(wordsNow(briefWords).draftIt).toBe(DRAFT_IT[language])
  },
)

describe('the words of the brief that count or go by a sport', () => {
  it('agree in Portuguese and Spanish', () => {
    speaking('pt')
    expect(wordsNow(briefWords).takesKeysBetween(0, 1)).toBe(
      'Esta semana aceita de 0 a 1 treino-chave.',
    )
    expect(wordsNow(setLongWords).swim).toBe('Definir a natação longa')
    speaking('es')
    expect(wordsNow(briefWords).takesKeysBetween(0, 1)).toBe(
      'Esta semana admite de 0 a 1 sesión clave.',
    )
    expect(wordsNow(noLongWords).bike).toBe(
      'Esta semana no tiene salida larga en bici.',
    )
    expect(wordsNow(noLongWords).swim).toBe(
      'Esta semana no tiene natación larga.',
    )
  })
})
