import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import serverWords from '../../../mock/words.json'
import type { AvailabilityOverrides } from '../../api/overrides'
import { stubBackend } from '../../test/backend'
import { availabilityOverridesExample } from '../../test/examples'
import { speaking } from '../../test/language'
import { renderApp } from '../../test/render'
import { settingsRoutes } from '../../test/settings'
import type { Language } from '../../words/language'

/**
 * The days that differ from the usual week in Portuguese and Spanish: the
 * list, the form a day is added or changed in, and what is announced. The days
 * are the example's: a Saturday with no window, one with two and one with one.
 * The English is held by the tests of the screen.
 */

const CLOSED = '2026-12-05'
const REFUSED = 'A day that has passed cannot be changed'

/** A sentence of the server's as it sends it in `language`. */
const inWords = (english: string, language: Language) =>
  serverWords.find((one) => one.en === english)![language]

const SAID = [
  {
    language: 'pt',
    heading: 'Dias diferentes da semana habitual',
    explained:
      'Um dia específico pode ter janelas diferentes das habituais daquele dia da semana, ou nenhuma. Elas ocupam o lugar da semana só nesse dia.',
    none: 'Nenhum dia difere da semana habitual.',
    days: [
      'Sábado, 5 de dezembro de 2026',
      'Sábado, 12 de dezembro de 2026',
      'Sábado, 2 de janeiro de 2027',
    ],
    notAvailable: 'Sem disponibilidade',
    windows: ['07:00 a 08:30, só corrida', '15:00 a 17:30, qualquer esporte'],
    buttons: [
      'Alterar: sábado, 5 de dezembro de 2026',
      'Voltar à semana habitual: sábado, 5 de dezembro de 2026',
    ],
    givenBack:
      'Sábado, 5 de dezembro de 2026, volta a seguir a semana habitual.',
    add: 'Adicionar um dia',
    day: 'Dia',
    differsAlready:
      'Este dia já difere da semana habitual. Ao salvar, o que ele tem é substituído.',
    hints: [
      'Um dia salvo sem nenhuma janela é um dia em que você não tem disponibilidade.',
      'Nenhum esporte marcado: a janela vale para qualquer esporte.',
    ],
    addWindow: [
      'Adicionar uma janela: este dia',
      'Adicionar uma janela: sábado, 5 de dezembro de 2026',
    ],
    start: [
      'Início da janela 1, este dia',
      'Início da janela 1, sábado, 5 de dezembro de 2026',
    ],
    save: 'Salvar',
    cancel: 'Cancelar',
    saved: 'Salvo.',
  },
  {
    language: 'es',
    heading: 'Días distintos de la semana habitual',
    explained:
      'Un día concreto puede tener franjas distintas de las de su día de la semana, o ninguna. Ocupan el lugar de la semana solo ese día.',
    none: 'Ningún día difiere de la semana habitual.',
    days: [
      'Sábado, 5 de diciembre de 2026',
      'Sábado, 12 de diciembre de 2026',
      'Sábado, 2 de enero de 2027',
    ],
    notAvailable: 'Sin disponibilidad',
    windows: [
      '07:00 a 08:30, solo carrera',
      '15:00 a 17:30, cualquier deporte',
    ],
    buttons: [
      'Modificar: sábado, 5 de diciembre de 2026',
      'Volver a la semana habitual: sábado, 5 de diciembre de 2026',
    ],
    givenBack:
      'El sábado, 5 de diciembre de 2026, vuelve a seguir la semana habitual.',
    add: 'Añadir un día',
    day: 'Día',
    differsAlready:
      'Este día ya difiere de la semana habitual. Al guardar, se reemplaza lo que tiene.',
    hints: [
      'Un día guardado sin ninguna franja es un día en el que no tienes disponibilidad.',
      'Ningún deporte marcado: la franja vale para cualquier deporte.',
    ],
    addWindow: [
      'Añadir una franja: este día',
      'Añadir una franja: sábado, 5 de diciembre de 2026',
    ],
    start: [
      'Inicio de la franja 1, este día',
      'Inicio de la franja 1, sábado, 5 de diciembre de 2026',
    ],
    save: 'Guardar',
    cancel: 'Cancelar',
    saved: 'Guardado.',
  },
] as const

describe.each(SAID)('the days that differ in $language', (said) => {
  /** The part with these days, and `after` as the answer to any write. */
  async function open(
    changes: Partial<AvailabilityOverrides> = {},
    after: () => Response = () => Response.json(availabilityOverridesExample),
  ) {
    speaking(said.language)
    stubBackend({
      ...settingsRoutes(),
      'GET /api/v1/availability/overrides': () =>
        Response.json({ ...availabilityOverridesExample, ...changes }),
      [`PUT /api/v1/availability/overrides/${CLOSED}`]: after,
      [`DELETE /api/v1/availability/overrides/${CLOSED}`]: after,
    })
    renderApp('/settings')
    const element = await screen.findByRole('group', { name: said.heading })
    await within(element).findByRole('button', { name: said.add })
    return { element, part: within(element), user: userEvent.setup() }
  }

  const texts = (inside: Element, selector: string) =>
    Array.from(inside.querySelectorAll(selector), (one) => one.textContent)

  it('lists each day with its windows and its two buttons', async () => {
    const { part } = await open()
    expect(part.getByText(said.explained)).toBeInTheDocument()
    const list = part.getByRole('list', { name: said.heading })

    expect(texts(list, ':scope > li > span:first-child')).toEqual(said.days)
    const closed = list.children[0]!
    expect(closed.children[1]).toHaveTextContent(said.notAvailable)
    expect(texts(closed, 'button')).toEqual(said.buttons)
    expect(
      texts(within(list).getByRole('list', { name: said.days[1] }), 'li'),
    ).toEqual(said.windows)
  })

  it('says that no day differs', async () => {
    const { part } = await open({ overrides: [] })
    expect(part.getByText(said.none)).toBeInTheDocument()
  })

  it('words the form of a new day, and says that a day differs already', async () => {
    const { part, user } = await open()
    await user.click(part.getByRole('button', { name: said.add }))
    const element = part.getByRole('form', { name: said.add })
    const form = within(element)

    expect(texts(element, 'p')).toEqual(said.hints)
    expect(texts(element, 'button')).toEqual([
      said.addWindow[0],
      said.save,
      said.cancel,
    ])
    await user.click(form.getByRole('button', { name: said.addWindow[0] }))
    expect(form.getByLabelText(said.start[0])).toHaveFocus()

    const day = form.getByLabelText(said.day)
    fireEvent.change(day, { target: { value: CLOSED } })
    expect(day).toHaveAccessibleDescription(said.differsAlready)
  })

  it('names the form of a day being changed, and announces that it was saved', async () => {
    const { element, part, user } = await open()
    await user.click(part.getByRole('button', { name: said.buttons[0] }))
    const form = within(part.getByRole('form', { name: said.buttons[0] }))

    expect(form.getByText(said.days[0])).toBeInTheDocument()
    const add = form.getByRole('button', { name: said.addWindow[1] })
    await user.click(add)
    expect(form.getByLabelText(said.start[1])).toHaveFocus()
    // A time left empty cannot be sent: the row goes again.
    await user.click(form.getAllByRole('button')[0]!)

    await user.click(form.getByRole('button', { name: said.save }))
    await waitFor(() =>
      expect(within(element).getByRole('status')).toHaveTextContent(said.saved),
    )
  })

  it('announces a day given back to the usual week', async () => {
    const { part, user } = await open()
    await user.click(part.getByRole('button', { name: said.buttons[1] }))
    await waitFor(() =>
      expect(part.getByRole('status')).toHaveTextContent(said.givenBack),
    )
  })

  it('says a refusal in the server’s sentence, with a stop', async () => {
    const detail = inWords(REFUSED, said.language)
    const { part, user } = await open({}, () =>
      Response.json({ detail }, { status: 422 }),
    )
    await user.click(part.getByRole('button', { name: said.buttons[1] }))
    expect(await part.findByRole('alert')).toHaveTextContent(`${detail}.`)
  })
})
