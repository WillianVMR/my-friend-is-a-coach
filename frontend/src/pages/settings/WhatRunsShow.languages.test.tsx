import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { RunThresholdProposal } from '../../api/types'
import { stubBackend } from '../../test/backend'
import {
  profileExample,
  thresholdProposalsExample,
  thresholdsConfirmedExample,
} from '../../test/examples'
import { speaking } from '../../test/language'
import { renderApp } from '../../test/render'
import { settingsRoutes } from '../../test/settings'

/**
 * What the runs show about the threshold pace in Portuguese and Spanish: each
 * verdict, no pace, what still waits and the table. Every value is the
 * example's or made up. The server's sentences are as the stubbed server
 * sends them, in English.
 */

/** The space Spanish puts before a percent sign, which does not break. */
const NBSP = '\u00a0'

const RUN = thresholdProposalsExample.proposals.find(
  (one): one is RunThresholdProposal => one.kind === 'threshold_pace',
)!

const WHY =
  'No outdoor run of the last 90 days with an altitude profile lasts 3 minutes, so there is no pace to propose'

const SAID = [
  {
    language: 'pt',
    section: 'Limiares',
    heading: 'O que as corridas mostram',
    use: 'Usar este valor como o ritmo de limiar da corrida',
    form: 'Ritmo de limiar, novo valor',
    confirm: 'Confirmar',
    many: 'Seus melhores esforços em 5 corridas ao ar livre entre 3 de set. de 2026 e 1 de dez. de 2026, com as subidas e descidas corrigidas, indicam um ritmo de limiar de 4:10/km.',
    one: 'Seus melhores esforços em 1 corrida ao ar livre entre 3 de set. de 2026 e 1 de dez. de 2026, com as subidas e descidas corrigidas, indicam um ritmo de limiar de 4:10/km.',
    change: [
      '1 corrida destes dias ainda aguarda o cálculo dos números e pode alterar o ritmo.',
      '2 corridas destes dias ainda aguardam o cálculo dos números e podem alterar o ritmo.',
    ],
    bring: [
      '1 corrida destes dias ainda aguarda o cálculo dos números e pode trazer um ritmo.',
      '2 corridas destes dias ainda aguardam o cálculo dos números e podem trazer um ritmo.',
    ],
    read: 'Entre 3 de set. de 2026 e 1 de dez. de 2026, corridas ao ar livre analisadas: ',
    candidate:
      'Ainda não há nenhum ritmo de limiar definido. Este pode ser seu primeiro ritmo de limiar.',
    inLine:
      'Este ritmo condiz com seu ritmo de limiar de 4:20/km: a diferença não passa de 2%. Não há nada para adotar.',
    faster:
      'Este ritmo é mais rápido que seu ritmo de limiar de 4:20/km: −3,8% no tempo por quilômetro. Um novo ritmo de limiar é proposto.',
    slower:
      'Este ritmo é mais lento que seu ritmo de limiar de 4:20/km: +5% no tempo por quilômetro. Ele não é proposto: o melhor esforço mostra o que você correu, não o que poderia ter corrido.',
    summary: 'Os melhores esforços em que isso se baseia',
    caption:
      'Sua maior distância em cada duração, de 3 a 30 minutos, com as subidas e descidas corrigidas',
    heads: ['Duração', 'Distância', 'Dia'],
    row: ['3 min', '920 m', '6 de out. de 2026'],
  },
  {
    language: 'es',
    section: 'Umbrales',
    heading: 'Lo que muestran las sesiones de carrera',
    use: 'Usar este valor como el ritmo umbral de la carrera a pie',
    form: 'Ritmo umbral, nuevo valor',
    confirm: 'Confirmar',
    many: 'Tus mejores esfuerzos en 5 sesiones de carrera al aire libre entre el 3 sept 2026 y el 1 dic 2026, con las subidas y bajadas corregidas, indican un ritmo umbral de 4:10/km.',
    one: 'Tus mejores esfuerzos en 1 sesión de carrera al aire libre entre el 3 sept 2026 y el 1 dic 2026, con las subidas y bajadas corregidas, indican un ritmo umbral de 4:10/km.',
    change: [
      '1 sesión de carrera de estos días aún espera el cálculo de sus números y puede modificar el ritmo.',
      '2 sesiones de carrera de estos días aún esperan el cálculo de sus números y pueden modificar el ritmo.',
    ],
    bring: [
      '1 sesión de carrera de estos días aún espera el cálculo de sus números y puede traer un ritmo.',
      '2 sesiones de carrera de estos días aún esperan el cálculo de sus números y pueden traer un ritmo.',
    ],
    read: 'Entre el 3 sept 2026 y el 1 dic 2026, sesiones de carrera al aire libre analizadas: ',
    candidate:
      'Aún no hay ningún ritmo umbral definido. Este puede ser tu primer ritmo umbral.',
    inLine: `Este ritmo concuerda con tu ritmo umbral de 4:20/km: la diferencia no pasa del 2${NBSP}%. No hay nada que adoptar.`,
    faster: `Este ritmo es más rápido que tu ritmo umbral de 4:20/km: −3,8${NBSP}% en el tiempo por kilómetro. Se propone un nuevo ritmo umbral.`,
    slower: `Este ritmo es más lento que tu ritmo umbral de 4:20/km: +5${NBSP}% en el tiempo por kilómetro. No se propone: el mejor esfuerzo muestra lo que corriste, no lo que podrías haber corrido.`,
    summary: 'Los mejores esfuerzos en los que se basa esto',
    caption:
      'Tu mayor distancia en cada duración, de 3 a 30 minutos, con las subidas y bajadas corregidas',
    heads: ['Duración', 'Distancia', 'Día'],
    row: ['3 min', '920 m', '6 oct 2026'],
  },
] as const

describe.each(SAID)('what the runs show in $language', (said) => {
  /** Settings of an athlete who runs, with the run's proposal changed. */
  async function open(changed: Partial<RunThresholdProposal> = {}) {
    speaking(said.language)
    const calls = stubBackend({
      ...settingsRoutes(),
      'GET /api/v1/athlete': () =>
        Response.json({ ...profileExample, sports: ['run'] }),
      'GET /api/v1/athlete/threshold-proposals': () =>
        Response.json({
          ...thresholdProposalsExample,
          proposals: [{ ...RUN, ...changed }],
        }),
      'POST /api/v1/athlete/thresholds': () =>
        Response.json(thresholdsConfirmedExample),
    })
    renderApp('/settings')
    const section = await screen.findByRole('region', { name: said.section })
    const block = await within(section).findByRole('group', {
      name: said.heading,
    })
    await waitFor(() => expect(block.querySelector('details')).not.toBeNull())
    return { section, block, calls, user: userEvent.setup() }
  }

  const paragraphs = (block: HTMLElement) =>
    Array.from(block.querySelectorAll('p'), (one) => one.textContent)

  it('says a faster pace, what waits and what it assumes', async () => {
    const { block } = await open()

    expect(paragraphs(block)).toEqual([
      said.many,
      said.change[0],
      said.faster,
      RUN.assumes,
    ])
    const table = block.querySelector('table')!
    expect(within(block).getByText(said.summary)).toBeInTheDocument()
    expect(table.querySelector('caption')).toHaveTextContent(said.caption)
    expect(
      Array.from(table.querySelectorAll('thead th'), (one) => one.textContent),
    ).toEqual(said.heads)
    expect(
      Array.from(
        table.querySelectorAll('tbody tr:first-child > *'),
        (one) => one.textContent,
      ),
    ).toEqual(said.row)
  })

  it('says one run alone, and two that wait', async () => {
    const { block } = await open({ runs: 1, waiting: 2 })

    expect(paragraphs(block).slice(0, 2)).toEqual([said.one, said.change[1]])
  })

  it.each([
    {
      verdict: 'candidate',
      in_force_s_per_km: null,
      difference: null,
      text: said.candidate,
    },
    {
      verdict: 'in_line',
      in_force_s_per_km: 260,
      difference: -0.012,
      text: said.inLine,
    },
    {
      verdict: 'slower',
      in_force_s_per_km: 260,
      difference: 0.05,
      text: said.slower,
    },
  ] as const)(
    'says the verdict $verdict',
    async ({ verdict, in_force_s_per_km, difference, text }) => {
      const { block } = await open({ verdict, in_force_s_per_km, difference })

      expect(paragraphs(block)).toContain(text)
    },
  )

  it.each([
    { runs: 0, waiting: 1 },
    { runs: 1, waiting: 2 },
    { runs: 4, waiting: 2 },
  ])(
    'says why there is no pace, with $runs read and $waiting waiting',
    async ({ runs, waiting }) => {
      const { block } = await open({
        verdict: 'no_fit',
        pace_s_per_km: null,
        difference: null,
        runs,
        waiting,
        no_fit: 'no_efforts',
        why: WHY,
      })

      expect(paragraphs(block)).toEqual([
        `${WHY}.`,
        `${said.read}${runs}.`,
        said.bring[waiting - 1],
      ])
    },
  )

  it('takes the pace into the field, and sends it as ours', async () => {
    const { section, block, calls, user } = await open()

    await user.click(within(block).getByRole('button', { name: said.use }))
    const form = within(within(section).getByRole('form', { name: said.form }))
    expect(form.getByRole('textbox')).toHaveValue('4:10')
    await user.click(form.getByRole('button', { name: said.confirm }))
    await waitFor(() =>
      expect(calls.find((call) => call.method === 'POST')?.body).toMatchObject({
        kind: 'threshold_pace',
        pace: '4:10',
        source: 'estimated',
      }),
    )
  })
})
