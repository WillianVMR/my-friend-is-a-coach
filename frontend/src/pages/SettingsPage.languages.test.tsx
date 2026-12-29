import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { FileStored, Plan, Profile } from '../api/types'
import { stubBackend, type RecordedCall } from '../test/backend'
import {
  fileStoredExample,
  planExample,
  profileExample,
} from '../test/examples'
import { speaking } from '../test/language'
import { figures } from '../test/read'
import { renderApp } from '../test/render'
import { settingsRoutes } from '../test/settings'
import { SECTIONS } from './settings/sections'

/**
 * Settings in Portuguese and Spanish: the page and the names of its sections,
 * what is missing before a week, the profile and the files. Values are the
 * examples' or made up, and the server's sentences are as the stubbed server
 * sends them.
 */

const SAVE = 'PUT /api/v1/athlete'
const FILES = 'POST /api/v1/activities/files'

const SAID = [
  {
    language: 'pt',
    settings: 'Configurações',
    onThisPage: 'Nesta página',
    names: [
      'Intervals.icu',
      'Arquivos',
      'Perfil',
      'Idioma',
      'Limiares',
      'Objetivo',
      'Disponibilidade',
      'Preferências',
      'Metodologia',
      'Treinador',
      'Destinos',
    ],
    before: 'Antes de poder gerar uma semana',
    ready:
      'Tudo de que uma semana precisa está aqui. Gerar a semana na tela Planejamento',
    generateOn: 'Gerar a semana na tela Planejamento',
    practiced: 'Os esportes que você pratica e seu fuso horário.',
    importFirst:
      'Importe primeiro o histórico, na seção Intervals.icu, acima: não há perfil sem atleta, e não há atleta antes de chegar algum dado.',
    sports: 'Esportes que você pratica',
    sportNames: ['Bike', 'Corrida', 'Natação'],
    generatePlans: '“Gerar” planeja os esportes marcados aqui.',
    chooseOne: 'Escolha pelo menos um esporte.',
    weighting: 'Ponderação da frequência cardíaca',
    weightings: ['1,67', '1,92', 'Nenhuma'],
    weightingHelp:
      'A constante da carga por frequência cardíaca (TRIMP de Banister). Nossas cargas por frequência cardíaca são calculadas depois que ela é definida.',
    save: 'Salvar',
    saved: 'Salvo.',
    yourTimeZone: 'Seu fuso horário',
    timeZone: { 'Fuso horário': 'Europe/Lisbon' },
    timeZoneFrom: 'Ele vem do Intervals.icu a cada sincronização. Altere-o lá.',
    filesLede:
      'Adicione um treino a partir de um arquivo FIT, como um exportado do Garmin Connect. O arquivo em si não é salvo, e os lugares onde você esteve também não.',
    choose: 'Escolher arquivos FIT',
    going: ['a.fit Lendo…', 'b.fit Aguardando.'],
    refused: 'a.fit Made-up refusal.',
    tryAgain: 'Tentar de novo: a.fit',
    became: [
      'Adicionado. Pedal, 28 de nov. de 2026',
      'Adicionado, mas não conta: outro registro deste treino conta. Corrida, 28 de nov. de 2026',
      'Já está aqui. Pedal virtual, 28 de nov. de 2026',
      'Alguns números chegam na próxima sincronização.',
    ],
  },
  {
    language: 'es',
    settings: 'Configuración',
    onThisPage: 'En esta página',
    names: [
      'Intervals.icu',
      'Archivos',
      'Perfil',
      'Idioma',
      'Umbrales',
      'Objetivo',
      'Disponibilidad',
      'Preferencias',
      'Metodología',
      'Entrenador',
      'Destinos',
    ],
    before: 'Antes de poder generar una semana',
    ready:
      'Todo lo que una semana necesita está aquí. Generar la semana en la pantalla Planificación',
    generateOn: 'Generar la semana en la pantalla Planificación',
    practiced: 'Los deportes que practicas y tu zona horaria.',
    importFirst:
      'Importa primero el historial, en la sección Intervals.icu, más arriba: no hay perfil sin atleta, y no hay atleta antes de que llegue algún dato.',
    sports: 'Deportes que practicas',
    sportNames: ['Bici', 'Carrera', 'Natación'],
    generatePlans: '«Generar» planifica los deportes marcados aquí.',
    chooseOne: 'Elige al menos un deporte.',
    weighting: 'Ponderación de la frecuencia cardíaca',
    weightings: ['1,67', '1,92', 'Ninguna'],
    weightingHelp:
      'La constante de la carga por frecuencia cardíaca (TRIMP de Banister). Nuestras cargas por frecuencia cardíaca se calculan una vez que está definida.',
    save: 'Guardar',
    saved: 'Guardado.',
    yourTimeZone: 'Tu zona horaria',
    timeZone: { 'Zona horaria': 'Europe/Lisbon' },
    timeZoneFrom:
      'Viene de Intervals.icu en cada sincronización. Modifícala allí.',
    filesLede:
      'Añade un entrenamiento a partir de un archivo FIT, como uno exportado de Garmin Connect. El archivo en sí no se guarda, y tampoco los lugares donde estuviste.',
    choose: 'Elegir archivos FIT',
    going: ['a.fit Leyendo…', 'b.fit En espera.'],
    refused: 'a.fit Made-up refusal.',
    tryAgain: 'Intentar de nuevo: a.fit',
    became: [
      'Añadido. Bici, 28 nov 2026',
      'Añadido, pero no cuenta: cuenta otro registro de este entrenamiento. Carrera, 28 nov 2026',
      'Ya está aquí. Bici virtual, 28 nov 2026',
      'Algunos números llegan en la próxima sincronización.',
    ],
  },
] as const

const json = (body: unknown) => () => Response.json(body)

/** Made up from the example: two sports of the three. */
const PROFILE: Profile = { ...profileExample, sports: ['bike', 'run'] }

describe.each(SAID)('Settings in $language', (said) => {
  async function open(
    routes: Record<string, () => Response | Promise<Response>> = {},
  ): Promise<RecordedCall[]> {
    speaking(said.language)
    const calls = stubBackend({
      ...settingsRoutes(),
      'GET /api/v1/athlete': json(PROFILE),
      ...routes,
    })
    renderApp('/settings')
    await screen.findByRole('heading', { level: 1, name: said.settings })
    return calls
  }

  const profile = () => screen.findByRole('region', { name: said.names[2] })
  const files = () => screen.findByRole('region', { name: said.names[1] })

  it('names the page and its sections, in the links and over each', async () => {
    await open()

    const links = within(
      screen.getByRole('navigation', { name: said.onThisPage }),
    ).getAllByRole('link')
    expect(links.map((link) => link.textContent)).toEqual(said.names)
    expect(links.map((link) => link.getAttribute('href'))).toEqual(
      SECTIONS.map((id) => `#${id}`),
    )
    SECTIONS.forEach((id, index) => {
      expect(
        within(document.getElementById(id)!).getByRole('heading', { level: 2 }),
      ).toHaveTextContent(new RegExp(`^${said.names[index]}$`))
    })
  })

  it('says that nothing is missing before a week, with the way to Planning', async () => {
    await open()

    const block = await screen.findByRole('region', { name: said.before })
    const link = await within(block).findByRole('link', {
      name: said.generateOn,
    })
    expect(link).toHaveAttribute('href', '/planning#generate')
    expect(link.parentElement).toHaveTextContent(said.ready)
  })

  it('lists what is missing in the server’s sentences', async () => {
    await open({
      'GET /api/v1/plan': json({
        ...planExample,
        missing: [{ case: 'no_ftp', sentence: 'Made-up: no FTP.' }],
      } satisfies Plan),
    })

    const list = await screen.findByRole('list', { name: said.before })
    expect(
      within(list).getByRole('link', { name: 'Made-up: no FTP.' }),
    ).toHaveAttribute('href', '#thresholds')
  })

  it('says the profile, and saves it', async () => {
    const user = userEvent.setup()
    const calls = await open({
      [SAVE]: json({ ...PROFILE, hr_weighting: 1.92 }),
      'GET /api/v1/athlete': json({ ...PROFILE, hr_weighting: null }),
    })
    const section = await profile()

    expect(within(section).getByText(said.practiced)).toBeInTheDocument()
    const sports = await within(section).findByRole('group', {
      name: said.sports,
    })
    const boxes = within(sports).getAllByRole('checkbox')
    expect(boxes.map((box) => box.closest('label')?.textContent)).toEqual(
      said.sportNames,
    )
    expect(within(section).getByText(said.generatePlans)).toBeInTheDocument()

    const weighting = within(section).getByRole('group', {
      name: said.weighting,
    })
    expect(weighting).toHaveAccessibleDescription(said.weightingHelp)
    expect(
      within(weighting)
        .getAllByRole('radio')
        .map((one) => one.closest('label')?.textContent),
    ).toEqual(said.weightings)
    expect(
      within(weighting).getByRole('radio', { name: said.weightings[2] }),
    ).toBeChecked()

    expect(
      figures(within(section).getByRole('group', { name: said.yourTimeZone })),
    ).toEqual(said.timeZone)
    expect(within(section).getByText(said.timeZoneFrom)).toBeInTheDocument()

    await user.click(within(weighting).getByRole('radio', { name: '1,92' }))
    await user.click(within(section).getByRole('button', { name: said.save }))
    expect(await within(section).findByText(said.saved)).toBeInTheDocument()
    expect(calls.find((call) => call.method === 'PUT')?.body).toEqual({
      sports: ['bike', 'run'],
      hr_weighting: 1.92,
      hot_from_c: null,
      altitude_from_m: null,
    })
  })

  it('asks for one sport at least', async () => {
    const user = userEvent.setup()
    await open()
    const section = await profile()

    for (const name of said.sportNames.slice(0, 2)) {
      await user.click(await within(section).findByRole('checkbox', { name }))
    }

    expect(within(section).getByText(said.chooseOne)).toBeInTheDocument()
    const save = within(section).getByRole('button', { name: said.save })
    expect(save).toBeDisabled()
    expect(save).toHaveAccessibleDescription(said.chooseOne)
  })

  it('asks for the history first while there is no athlete', async () => {
    await open({
      'GET /api/v1/athlete': json({
        timezone: null,
        sports: [],
        hr_weighting: null,
        hot_from_c: null,
        altitude_from_m: null,
      } satisfies Profile),
    })

    expect(
      await within(await profile()).findByText(said.importFirst),
    ).toBeInTheDocument()
  })

  it('says how each file goes, a refusal, and what became of the activities', async () => {
    const answers: ((response: Response) => void)[] = []
    await open({
      [FILES]: () =>
        new Promise<Response>((resolve) => {
          answers.push(resolve)
        }),
    })
    const section = await files()
    expect(within(section).getByText(said.filesLede)).toBeInTheDocument()

    await userEvent.upload(within(section).getByLabelText(said.choose), [
      new File(['a'], 'a.fit'),
      new File(['b'], 'b.fit'),
    ])
    const lines = () =>
      within(section)
        .getAllByRole('listitem')
        .map((item) => item.textContent)
    expect(lines()).toEqual(said.going)

    await waitFor(() => expect(answers).toHaveLength(1))
    answers[0]!(Response.json({ detail: 'Made-up refusal' }, { status: 422 }))
    expect(await within(section).findByRole('alert')).toHaveTextContent(
      said.refused,
    )
    expect(
      within(section).getByRole('button', { name: said.tryAgain }),
    ).toBeEnabled()

    const [ride, run] = fileStoredExample.activities
    await waitFor(() => expect(answers).toHaveLength(2))
    answers[1]!(
      Response.json({
        activities: [
          ride!,
          run!,
          {
            ...ride!,
            id: 'made-up',
            type: 'VirtualRide',
            created: false,
          },
        ],
        numbers_pending: 2,
      } satisfies FileStored),
    )
    await within(section).findByText(said.became[3])
    expect(
      Array.from(within(section).getByRole('status').querySelectorAll('p')).map(
        (one) => one.textContent,
      ),
    ).toEqual(said.became)
  })
})
