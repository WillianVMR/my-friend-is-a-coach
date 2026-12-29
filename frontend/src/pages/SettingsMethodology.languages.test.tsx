import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import serverWords from '../../mock/words.json'
import type {
  Methodologies,
  MethodologyDetail,
  MethodologyPhase,
  MethodologyTemplate,
} from '../api/types'
import { stubBackend } from '../test/backend'
import { methodologiesExample, methodologyExample } from '../test/examples'
import { speaking } from '../test/language'
import { renderApp } from '../test/render'
import { settingsRoutes } from '../test/settings'

/**
 * The Methodology section in Portuguese and Spanish: its own words, and what
 * the server says of a methodology shown as it comes. The stubbed answer is in
 * English, so what is the server's is English here, but for what a source backs
 * in the test that names it. The English is held by
 * `SettingsMethodology.test.tsx` and `settings/methodologyLines.test.tsx`.
 */

const NAME = 'Made-up polarized'
const SUMMARY =
  'An invented methodology: mostly easy training and a little hard training.'
const DOUBLES = 'Two made-up sessions on one day.'
const MEANT_FOR = 'Meant for a made-up race.'
const WARNING = 'Your goal is made up.'

const SAID = [
  {
    language: 'pt',
    section: 'Metodologia',
    lede: [
      'Uma só metodologia para o plano, escolhida entre as instaladas.',
      'O plano gerado em Planejamento lê a metodologia.',
    ],
    importFirst:
      'Importe primeiro o histórico, na seção Intervals.icu, acima: a metodologia é escolhida para um atleta, e não há atleta antes de chegar algum dado.',
    gone: 'A metodologia escolhida antes, made_up_retired, não está mais instalada. Escolha outra.',
    noneChosen: 'Nenhuma escolhida ainda.',
    warning: `${WARNING} O objetivo é definido na seção Objetivo.`,
    goal: 'Objetivo',
    change: 'Mudar de metodologia',
    choose: 'Escolher uma metodologia',
    form: 'Escolher a metodologia',
    installed: 'Metodologias instaladas',
    save: 'Salvar',
    cancel: 'Cancelar',
    saved: 'Salvo.',
    holds: `${NAME}: o que contém`,
    headings: [
      'A semana',
      'Treinos',
      'Progressão',
      'Regras',
      'Fases',
      'Fontes',
    ],
    shares: 'Proporções da semana',
    table: [
      ['Zona', 'Alvo', 'Mínimo', 'Máximo'],
      ['Baixa', '85%', '75%', '95%'],
      ['Moderada', '5%', '0%', '10%'],
      ['Alta', '10%', '5%', '20%'],
    ],
    week: [
      'Em uma semana com tempo planejado de menos de 3 h, cada proporção pode ficar até 20 min fora dos seus limites.',
      'Treinos-chave: de 1 a 2 por semana.',
      DOUBLES,
      'O pedal longo: no máximo 35% da semana.',
      'A corrida longa: no máximo 25% da semana.',
      'O treino longo de natação: no máximo 40% da semana.',
    ],
    kinds: ['Treinos-chave', 'Treinos leves'],
    phases: [
      {
        name: 'Base',
        shares: 'Proporções da semana na fase de base',
        lines: ['Treinos-chave: 1 por semana.'],
        keySessions: 'Treinos-chave na fase de base',
      },
      {
        name: 'Construção',
        shares: 'Proporções da semana na fase de construção',
        lines: ['Duração: 6 semanas.', 'Treinos-chave: de 1 a 2 por semana.'],
        keySessions: 'Treinos-chave na fase de construção',
      },
      {
        name: 'Pico',
        shares: 'Proporções da semana na fase de pico',
        lines: ['Duração: 1 semana.', 'Treinos-chave: de 1 a 2 por semana.'],
        keySessions: 'Treinos-chave na fase de pico',
      },
      {
        name: 'Polimento',
        shares: 'Proporções da semana na fase de polimento',
        lines: ['Treinos-chave: de 1 a 2 por semana.'],
        keySessions: 'Treinos-chave na fase de polimento',
      },
    ],
    sports: ['Bike', 'Corrida', 'Natação'],
    distances: [
      'Para a distância sprint',
      'Para a distância olímpica',
      'Para a meia distância',
      'Para a distância completa',
    ],
    long: 'O treino longo deste esporte',
    backs: 'Sustenta: intensity_distribution.zones',
  },
  {
    language: 'es',
    section: 'Metodología',
    lede: [
      'Una sola metodología para el plan, elegida entre las instaladas.',
      'El plan generado en Planificación lee la metodología.',
    ],
    importFirst:
      'Importa primero el historial, en la sección Intervals.icu, más arriba: la metodología se elige para un atleta, y no hay atleta antes de que llegue algún dato.',
    gone: 'La metodología elegida antes, made_up_retired, ya no está instalada. Elige otra.',
    noneChosen: 'Ninguna elegida todavía.',
    warning: `${WARNING} El objetivo se define en la sección Objetivo.`,
    goal: 'Objetivo',
    change: 'Cambiar de metodología',
    choose: 'Elegir una metodología',
    form: 'Elegir la metodología',
    installed: 'Metodologías instaladas',
    save: 'Guardar',
    cancel: 'Cancelar',
    saved: 'Guardado.',
    holds: `${NAME}: qué contiene`,
    headings: [
      'La semana',
      'Sesiones',
      'Progresión',
      'Reglas',
      'Fases',
      'Fuentes',
    ],
    shares: 'Proporciones de la semana',
    table: [
      ['Zona', 'Objetivo', 'Mínimo', 'Máximo'],
      ['Baja', '85\u00a0%', '75\u00a0%', '95\u00a0%'],
      ['Moderada', '5\u00a0%', '0\u00a0%', '10\u00a0%'],
      ['Alta', '10\u00a0%', '5\u00a0%', '20\u00a0%'],
    ],
    week: [
      'En una semana con un tiempo planificado de menos de 3 h, cada proporción puede quedar hasta 20 min fuera de sus límites.',
      'Sesiones clave: de 1 a 2 por semana.',
      DOUBLES,
      'La salida larga en bici: como máximo el 35\u00a0% de la semana.',
      'El rodaje largo: como máximo el 25\u00a0% de la semana.',
      'La sesión larga de natación: como máximo el 40\u00a0% de la semana.',
    ],
    kinds: ['Sesiones clave', 'Sesiones suaves'],
    phases: [
      {
        name: 'Base',
        shares: 'Proporciones de la semana en la fase de base',
        lines: ['Sesiones clave: 1 por semana.'],
        keySessions: 'Sesiones clave en la fase de base',
      },
      {
        name: 'Construcción',
        shares: 'Proporciones de la semana en la fase de construcción',
        lines: ['Duración: 6 semanas.', 'Sesiones clave: de 1 a 2 por semana.'],
        keySessions: 'Sesiones clave en la fase de construcción',
      },
      {
        name: 'Pico',
        shares: 'Proporciones de la semana en la fase de pico',
        lines: ['Duración: 1 semana.', 'Sesiones clave: de 1 a 2 por semana.'],
        keySessions: 'Sesiones clave en la fase de pico',
      },
      {
        name: 'Afinamiento',
        shares: 'Proporciones de la semana en la fase de afinamiento',
        lines: ['Sesiones clave: de 1 a 2 por semana.'],
        keySessions: 'Sesiones clave en la fase de afinamiento',
      },
    ],
    sports: ['Bici', 'Carrera', 'Natación'],
    distances: [
      'Para la distancia sprint',
      'Para la distancia olímpica',
      'Para la media distancia',
      'Para la distancia completa',
    ],
    long: 'La sesión larga de este deporte',
    backs: 'Respalda: intensity_distribution.zones',
  },
] as const

/** Four phases, the peak of one week, each with a key template of its own. */
function fourPhases(): MethodologyPhase[] {
  const [base, build, taper] = methodologyExample.phases as [
    MethodologyPhase,
    MethodologyPhase,
    MethodologyPhase,
  ]
  const own = [methodologyExample.templates[0]!]
  return [base, build, { ...build, name: 'peak', weeks: 1 }, taper].map(
    (one) => ({ ...one, key_templates: own }) as MethodologyPhase,
  )
}

const texts = (inside: Element, selector: string) =>
  Array.from(inside.querySelectorAll(selector), (one) => one.textContent)

describe.each(SAID)('the methodology in $language', (said) => {
  /** The section with these methodologies, and the detail of the one chosen. */
  async function open(
    methodologies: Partial<Methodologies> = {},
    detail: Partial<MethodologyDetail> = {},
  ) {
    speaking(said.language)
    stubBackend({
      ...settingsRoutes(),
      'GET /api/v1/methodologies': () =>
        Response.json({ ...methodologiesExample, ...methodologies }),
      'PUT /api/v1/methodologies/chosen': () =>
        Response.json(methodologiesExample),
      'GET /api/v1/methodologies/made_up_polarized': () =>
        Response.json({ ...methodologyExample, ...detail }),
    })
    renderApp('/settings')
    const section = await screen.findByRole('region', { name: said.section })
    return { section, inside: within(section), user: userEvent.setup() }
  }

  /** The same, with what the one chosen holds opened. */
  async function openDetail(detail: Partial<MethodologyDetail>) {
    const opened = await open({}, detail)
    await opened.user.click(await opened.inside.findByText(said.holds))
    await opened.inside.findByRole('group', { name: said.headings[0] })
    return opened
  }

  it('says what it is, and the one chosen in the server’s words', async () => {
    const { section, inside } = await open()

    expect(await inside.findByText(NAME)).toBeInTheDocument()
    expect(inside.getByText(SUMMARY)).toBeInTheDocument()
    expect(texts(section, 'p').slice(0, 2)).toEqual(said.lede)
    expect(inside.getByRole('button', { name: said.change })).toBeEnabled()
    expect(texts(section, 'summary')).toEqual([said.holds])
  })

  it.each([
    ['nothing chosen', { chosen: null }, said.noneChosen],
    ['one gone', { chosen: null, gone: 'made_up_retired' }, said.gone],
  ])('says %s, and offers to choose', async (_what, answer, sentence) => {
    const { inside } = await open(answer)

    expect(await inside.findByText(sentence)).toBeInTheDocument()
    expect(inside.getByRole('button', { name: said.choose })).toBeEnabled()
  })

  it('says to import the history first', async () => {
    const { inside } = await open({ athlete: false, chosen: null })
    expect(await inside.findByText(said.importFirst)).toBeInTheDocument()
  })

  it('leads to the goal after the server’s warning', async () => {
    const { inside } = await open({ not_meant_for_goal: WARNING })

    const warning = await inside.findByText(new RegExp(`^${WARNING}`))
    expect(warning.textContent).toBe(said.warning)
    expect(
      within(warning).getByRole('link', { name: said.goal }),
    ).toHaveAttribute('href', '#goal')
  })

  it('words the form, and announces that it was saved', async () => {
    const [first, second] = methodologiesExample.installed
    const { inside, user } = await open({
      installed: [
        {
          ...first!,
          meant_for: {
            discipline: 'triathlon',
            formats: ['half'],
            sentence: MEANT_FOR,
          },
        },
        second!,
      ],
    })
    expect(await inside.findByText(MEANT_FOR)).toBeInTheDocument()
    await user.click(inside.getByRole('button', { name: said.change }))

    const form = within(inside.getByRole('form', { name: said.form }))
    expect(form.getByRole('group', { name: said.installed })).toBeVisible()
    expect(form.getByRole('radio', { name: NAME })).toHaveAccessibleDescription(
      `${SUMMARY} ${MEANT_FOR}`,
    )
    expect(form.getByRole('button', { name: said.cancel })).toBeEnabled()

    await user.click(form.getByRole('button', { name: said.save }))
    await waitFor(() =>
      expect(inside.getByRole('status')).toHaveTextContent(said.saved),
    )
  })

  it('words the week it holds, under its headings', async () => {
    const { section, inside } = await openDetail({
      key_sessions: {
        ...methodologyExample.key_sessions,
        double_days: {
          per_week_max: 2,
          hours_between_min: 6,
          sentence: DOUBLES,
        },
      },
      long_session: [
        ...methodologyExample.long_session,
        { sport: 'swim', max_share_of_week: 0.4 },
      ],
    })

    expect(texts(section, 'h3')).toEqual(said.headings)
    const table = inside.getByRole('table', { name: said.shares })
    expect(
      Array.from(table.querySelectorAll('tr'), (row) => texts(row, 'th, td')),
    ).toEqual(said.table)
    expect(
      texts(
        inside.getByRole('group', { name: said.headings[0] }),
        ':scope > p',
      ),
    ).toEqual(said.week)
    expect(
      texts(inside.getByRole('group', { name: said.headings[1] }), 'h4'),
    ).toEqual(said.kinds)
  })

  it('words each phase it has', async () => {
    const phases = fourPhases()
    const { inside } = await openDetail({ phases })

    said.phases.forEach((phase, at) => {
      const group = inside.getByRole('group', { name: phase.name })
      expect(texts(group, 'caption')).toEqual([phase.shares])
      expect(texts(group, ':scope > p')).toEqual([
        ...phase.lines,
        phases[at]!.progression,
      ])
      expect(texts(group, 'h5')).toEqual([phase.keySessions])
    })
  })

  it('says a template’s sport and distance around the server’s words', async () => {
    const [bike, run, swim] = methodologyExample.templates as [
      MethodologyTemplate,
      MethodologyTemplate,
      MethodologyTemplate,
    ]
    const { inside } = await openDetail({
      templates: [
        { ...bike, distance: 'sprint' },
        { ...run, distance: 'olympic' },
        { ...swim, distance: 'half', long: true },
        { ...run, id: 'made_up_full', distance: 'full' },
      ],
    })

    const list = inside.getByRole('list', { name: said.kinds[0] })
    const [onBike, onRun, inWater] = said.sports
    const [sprint, olympic, half, full] = said.distances
    expect(
      Array.from(list.children, (item) => texts(item, ':scope > span')),
    ).toEqual([
      [bike.name, onBike, bike.description, bike.hr_ceiling, sprint],
      [run.name, onRun, run.description, olympic],
      [swim.name, inWater, swim.description, half, said.long],
      [run.name, onRun, run.description, full],
    ])
  })

  it('shows the progression, the rules and the sources as they come', async () => {
    const { inside } = await openDetail({})
    const [, , progression, rules, , sources] = said.headings

    expect(
      texts(inside.getByRole('group', { name: progression }), 'p'),
    ).toEqual([methodologyExample.progression])
    expect(texts(inside.getByRole('list', { name: rules }), 'li')).toEqual(
      methodologyExample.rules.map((one) => one.sentence),
    )
    expect(
      texts(inside.getByRole('list', { name: sources }), 'li > span').slice(
        0,
        3,
      ),
    ).toEqual([
      'An invented book on easy riding',
      'A. Nobody, 2001',
      said.backs,
    ])
  })

  it('says what a source backs in the server’s words, under its title and author as published', async () => {
    const paths = 'intensity_distribution.zones'
    const worded = serverWords.find(
      (one) => one.en === 'swim_css_100s (its 10 repeats)',
    )
    expect(
      worded,
      'mock/words.json does not hold the note: export the words again',
    ).toBeDefined()
    expect(serverWords.some((one) => one.en === paths)).toBe(false)
    const [first] = methodologyExample.sources
    const { inside } = await openDetail({
      sources: [
        { ...first!, supports: worded![said.language] },
        { ...first!, supports: paths },
      ],
    })

    const published = ['An invented book on easy riding', 'A. Nobody, 2001']
    expect(said.backs).toContain(paths)
    expect(
      texts(inside.getByRole('list', { name: said.headings[5] }), 'li > span'),
    ).toEqual([
      ...published,
      said.backs.replace(paths, () => worded![said.language]),
      ...published,
      said.backs,
    ])
  })
})
