import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import serverWords from '../../../mock/words.json'
import type { Availability } from '../../api/availability'
import { stubBackend } from '../../test/backend'
import { availabilityExample } from '../../test/examples'
import { speaking } from '../../test/language'
import { renderApp } from '../../test/render'
import { settingsRoutes } from '../../test/settings'
import type { Language } from '../../words/language'

/**
 * The usual week in Portuguese and Spanish: as it stands, its limits, and the
 * form it is changed in with the rows of its windows. The week is the
 * example's. The English is held by the tests of the screen, the weekly hours
 * as typed by `typedDecimals.languages.test.tsx`.
 */

const REFUSED = 'On Monday, two windows overlap'

/** A sentence of the server's as it sends it in `language`. */
const inWords = (english: string, language: Language) =>
  serverWords.find((one) => one.en === english)![language]

const SAID = [
  {
    language: 'pt',
    section: 'Disponibilidade',
    lede: [
      'Quando você pode treinar: janelas de treino em cada dia da semana e limites para a semana.',
      'O plano gerado em Planejamento lê as janelas, os dias diferentes da semana habitual e os limites.',
    ],
    importFirst:
      'Importe primeiro o histórico, na seção Intervals.icu, acima: não há semana sem atleta, e não há atleta antes de chegar algum dado.',
    clock:
      'Os horários estão no seu horário local, no fuso horário Europe/Lisbon.',
    week: 'A semana',
    days: [
      'Segunda-feira',
      'Terça-feira',
      'Quarta-feira',
      'Quinta-feira',
      'Sexta-feira',
      'Sábado',
      'Domingo',
    ],
    monday: ['06:00 a 07:15, qualquer esporte', '18:30 a 19:30, só bike'],
    wednesday: 'Quarta-feiraNenhuma janela',
    limits: 'Limites',
    limitsSaid: [
      'No máximo 2 treinos por dia.',
      'No máximo 8,5 horas por semana.',
      'As janelas somam 8 h 45 min por semana.',
    ],
    otherLimits: [
      'No máximo 1 treino por dia.',
      'Sem limite de horas por semana: as janelas são o limite.',
      'As janelas somam 45 min por semana.',
    ],
    oneHour: 'No máximo 1 hora por semana.',
    change: 'Alterar a semana',
    noSport: 'Nenhum esporte marcado: a janela vale para qualquer esporte.',
    sessions: 'Treinos por dia, no máximo',
    hours: 'Horas semanais, no máximo',
    save: 'Salvar',
    cancel: 'Cancelar',
    saved: 'Salvo.',
    mondayFields: [
      'Início da janela 1, segunda-feira',
      'Fim da janela 1, segunda-feira',
      'Bike, janela 1, segunda-feira',
      'Corrida, janela 1, segunda-feira',
      'Natação, janela 1, segunda-feira',
      'Início da janela 2, segunda-feira',
      'Fim da janela 2, segunda-feira',
      'Bike, janela 2, segunda-feira',
      'Corrida, janela 2, segunda-feira',
      'Natação, janela 2, segunda-feira',
    ],
    mondayButtons: [
      'Remover a janela 1, segunda-feira',
      'Remover a janela 2, segunda-feira',
      'Adicionar uma janela: segunda-feira',
    ],
    addOnSunday: 'Adicionar uma janela: domingo',
    startOnSunday: 'Início da janela 1, domingo',
  },
  {
    language: 'es',
    section: 'Disponibilidad',
    lede: [
      'Cuándo puedes entrenar: franjas horarias en cada día de la semana y límites para la semana.',
      'El plan generado en Planificación lee las franjas, los días distintos de la semana habitual y los límites.',
    ],
    importFirst:
      'Importa primero el historial, en la sección Intervals.icu, más arriba: no hay semana sin atleta, y no hay atleta antes de que llegue algún dato.',
    clock:
      'Los horarios están en tu hora local, en la zona horaria Europe/Lisbon.',
    week: 'La semana',
    days: [
      'Lunes',
      'Martes',
      'Miércoles',
      'Jueves',
      'Viernes',
      'Sábado',
      'Domingo',
    ],
    monday: ['06:00 a 07:15, cualquier deporte', '18:30 a 19:30, solo bici'],
    wednesday: 'MiércolesNinguna franja',
    limits: 'Límites',
    limitsSaid: [
      'Como máximo 2 sesiones por día.',
      'Como máximo 8,5 horas por semana.',
      'Las franjas suman 8 h 45 min por semana.',
    ],
    otherLimits: [
      'Como máximo 1 sesión por día.',
      'Sin límite de horas por semana: las franjas son el límite.',
      'Las franjas suman 45 min por semana.',
    ],
    oneHour: 'Como máximo 1 hora por semana.',
    change: 'Modificar la semana',
    noSport: 'Ningún deporte marcado: la franja vale para cualquier deporte.',
    sessions: 'Sesiones por día, como máximo',
    hours: 'Horas semanales, como máximo',
    save: 'Guardar',
    cancel: 'Cancelar',
    saved: 'Guardado.',
    mondayFields: [
      'Inicio de la franja 1, lunes',
      'Fin de la franja 1, lunes',
      'Bici, franja 1, lunes',
      'Carrera, franja 1, lunes',
      'Natación, franja 1, lunes',
      'Inicio de la franja 2, lunes',
      'Fin de la franja 2, lunes',
      'Bici, franja 2, lunes',
      'Carrera, franja 2, lunes',
      'Natación, franja 2, lunes',
    ],
    mondayButtons: [
      'Quitar la franja 1, lunes',
      'Quitar la franja 2, lunes',
      'Añadir una franja: lunes',
    ],
    addOnSunday: 'Añadir una franja: domingo',
    startOnSunday: 'Inicio de la franja 1, domingo',
  },
] as const

describe.each(SAID)('the usual week in $language', (said) => {
  /** The section with this week, and `after` as the answer to a save. */
  async function open(
    changes: Partial<Availability> = {},
    after: () => Response = () => Response.json(availabilityExample),
  ) {
    speaking(said.language)
    stubBackend({
      ...settingsRoutes(),
      'GET /api/v1/availability': () =>
        Response.json({ ...availabilityExample, ...changes }),
      'PUT /api/v1/availability': after,
    })
    renderApp('/settings')
    const section = await screen.findByRole('region', { name: said.section })
    return { section, user: userEvent.setup() }
  }

  /** The same, with the form of the week open. */
  async function openForm(after?: () => Response) {
    const { section, user } = await open({}, after)
    await user.click(
      await within(section).findByRole('button', { name: said.change }),
    )
    const element = within(section).getByRole('form', { name: said.change })
    return { section, user, element, form: within(element) }
  }

  const texts = (inside: Element, selector: string) =>
    Array.from(inside.querySelectorAll(selector), (one) => one.textContent)

  it('says the week, its days by name and its limits', async () => {
    const { section } = await open()
    const week = await within(section).findByRole('list', { name: said.week })

    expect(texts(section, 'p').slice(0, 3)).toEqual([...said.lede, said.clock])
    expect(texts(week, ':scope > li > span:first-child')).toEqual(said.days)
    expect(
      texts(within(week).getByRole('list', { name: said.days[0] }), 'li'),
    ).toEqual(said.monday)
    expect(week.children[2]).toHaveTextContent(said.wednesday)
    expect(
      texts(within(section).getByRole('list', { name: said.limits }), 'li'),
    ).toEqual(said.limitsSaid)
  })

  it('says one session a day and no weekly hours', async () => {
    const { section } = await open({
      max_sessions_per_day: 1,
      weekly_hours_max: null,
      windows_seconds: 2700,
    })
    const limits = await within(section).findByRole('list', {
      name: said.limits,
    })
    expect(texts(limits, 'li')).toEqual(said.otherLimits)
  })

  it('says one hour a week', async () => {
    const { section } = await open({ weekly_hours_max: 1 })
    expect(await within(section).findByText(said.oneHour)).toBeInTheDocument()
  })

  it('says to import the history first', async () => {
    const { section } = await open({ timezone: null })
    expect(
      await within(section).findByText(said.importFirst),
    ).toBeInTheDocument()
  })

  it('words the form, and announces that it was saved', async () => {
    const { section, user, element, form } = await openForm()

    expect(texts(element, 'legend')).toEqual([...said.days, said.sessions])
    expect(form.getByText(said.noSport)).toBeInTheDocument()
    expect(form.getByLabelText(said.hours)).toHaveValue('8,5')
    expect(form.getByRole('button', { name: said.cancel })).toBeEnabled()

    await user.click(form.getByRole('button', { name: said.save }))
    await waitFor(() =>
      expect(within(section).getAllByRole('status')[0]).toHaveTextContent(
        said.saved,
      ),
    )
  })

  it('names each field of a window by its window and its day', async () => {
    const { user, form } = await openForm()
    const monday = form.getByRole('group', { name: said.days[0] })

    expect(texts(monday, 'label')).toEqual(said.mondayFields)
    for (const name of said.mondayFields) {
      expect(within(monday).getByLabelText(name)).toBeInTheDocument()
    }
    expect(
      within(monday)
        .getAllByRole('button')
        .map((one) => one.textContent),
    ).toEqual(said.mondayButtons)

    await user.click(form.getByRole('button', { name: said.addOnSunday }))
    expect(form.getByLabelText(said.startOnSunday)).toHaveFocus()
  })

  it('says a refusal in the server’s sentence, with a stop', async () => {
    const detail = inWords(REFUSED, said.language)
    const { user, form } = await openForm(() =>
      Response.json({ detail }, { status: 422 }),
    )
    await user.click(form.getByRole('button', { name: said.save }))
    expect(await form.findByRole('alert')).toHaveTextContent(`${detail}.`)
  })
})
