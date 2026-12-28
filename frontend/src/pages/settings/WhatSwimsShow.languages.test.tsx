import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { SwimThresholdProposal } from '../../api/types'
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
 * What the pool swims show about the CSS in Portuguese and Spanish: each
 * verdict, no CSS, what still waits and the table. Every value is the
 * example's or made up. The server's sentences are as the stubbed server
 * sends them, in English.
 */

/** The space Spanish puts before a percent sign, which does not break. */
const NBSP = '\u00a0'

const SWIM = thresholdProposalsExample.proposals.find(
  (one): one is SwimThresholdProposal => one.kind === 'css',
)!

const WHY =
  'No pool swim of the last 90 days has a lap of exactly 400 m, so there is no CSS to propose'

const SAID = [
  {
    language: 'pt',
    section: 'Limiares',
    heading: 'O que os treinos de natação mostram',
    use: 'Usar este valor como o CSS da natação',
    form: 'CSS, novo valor',
    confirm: 'Confirmar',
    many: 'As voltas mais rápidas de 400 m e 200 m dos seus 12 treinos de natação na piscina entre 3 de set. de 2026 e 1 de dez. de 2026 indicam um CSS de 1:34,5/100 m.',
    one: 'As voltas mais rápidas de 400 m e 200 m do seu único treino de natação na piscina entre 3 de set. de 2026 e 1 de dez. de 2026 indicam um CSS de 1:34,5/100 m.',
    change: [
      '1 treino de natação na piscina destes dias ainda aguarda as voltas e pode alterar o CSS.',
      '2 treinos de natação na piscina destes dias ainda aguardam as voltas e podem alterar o CSS.',
    ],
    bring: [
      '1 treino de natação na piscina destes dias ainda aguarda as voltas e pode trazer um CSS.',
      '2 treinos de natação na piscina destes dias ainda aguardam as voltas e podem trazer um CSS.',
    ],
    read: 'Entre 3 de set. de 2026 e 1 de dez. de 2026, treinos de natação na piscina analisados: ',
    candidate:
      'Ainda não há nenhum CSS definido. Este pode ser seu primeiro CSS.',
    inLine:
      'Este CSS condiz com seu CSS de 1:40/100 m: a diferença não passa de 2%. Não há nada para adotar.',
    faster:
      'Este CSS é mais rápido que seu CSS de 1:40/100 m: −5,5% no tempo por 100 m. Um novo CSS é proposto.',
    slower:
      'Este CSS é mais lento que seu CSS de 1:40/100 m: +5% no tempo por 100 m. Ele não é proposto: uma volta em um treino mostra o que você nadou, não o que poderia ter nadado.',
    summary: 'As voltas em que isso se baseia',
    caption: 'Suas voltas mais rápidas de 400 m e 200 m na piscina',
    heads: ['Distância', 'Tempo', 'Dia'],
    row: ['400 m', '6 min', '12 de nov. de 2026'],
  },
  {
    language: 'es',
    section: 'Umbrales',
    heading: 'Lo que muestran las sesiones de natación',
    use: 'Usar este valor como el CSS de la natación',
    form: 'CSS, nuevo valor',
    confirm: 'Confirmar',
    many: 'Las vueltas más rápidas de 400 m y 200 m de tus 12 sesiones de natación en piscina entre el 3 sept 2026 y el 1 dic 2026 indican un CSS de 1:34,5/100 m.',
    one: 'Las vueltas más rápidas de 400 m y 200 m de tu única sesión de natación en piscina entre el 3 sept 2026 y el 1 dic 2026 indican un CSS de 1:34,5/100 m.',
    change: [
      '1 sesión de natación en piscina de estos días aún espera sus vueltas y puede modificar el CSS.',
      '2 sesiones de natación en piscina de estos días aún esperan sus vueltas y pueden modificar el CSS.',
    ],
    bring: [
      '1 sesión de natación en piscina de estos días aún espera sus vueltas y puede traer un CSS.',
      '2 sesiones de natación en piscina de estos días aún esperan sus vueltas y pueden traer un CSS.',
    ],
    read: 'Entre el 3 sept 2026 y el 1 dic 2026, sesiones de natación en piscina analizadas: ',
    candidate: 'Aún no hay ningún CSS definido. Este puede ser tu primer CSS.',
    inLine: `Este CSS concuerda con tu CSS de 1:40/100 m: la diferencia no pasa del 2${NBSP}%. No hay nada que adoptar.`,
    faster: `Este CSS es más rápido que tu CSS de 1:40/100 m: −5,5${NBSP}% en el tiempo por 100 m. Se propone un nuevo CSS.`,
    slower: `Este CSS es más lento que tu CSS de 1:40/100 m: +5${NBSP}% en el tiempo por 100 m. No se propone: una vuelta en un entrenamiento muestra lo que nadaste, no lo que podrías haber nadado.`,
    summary: 'Las vueltas en las que se basa esto',
    caption: 'Tus vueltas más rápidas de 400 m y 200 m en piscina',
    heads: ['Distancia', 'Tiempo', 'Día'],
    row: ['400 m', '6 min', '12 nov 2026'],
  },
] as const

describe.each(SAID)('what the swims show in $language', (said) => {
  /** Settings of an athlete who swims, with the swim's proposal changed. */
  async function open(changed: Partial<SwimThresholdProposal> = {}) {
    speaking(said.language)
    const calls = stubBackend({
      ...settingsRoutes(),
      'GET /api/v1/athlete': () =>
        Response.json({ ...profileExample, sports: ['swim'] }),
      'GET /api/v1/athlete/threshold-proposals': () =>
        Response.json({
          ...thresholdProposalsExample,
          proposals: [{ ...SWIM, ...changed }],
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

  it('says a faster CSS, what waits and what it assumes', async () => {
    const { block } = await open()

    expect(paragraphs(block)).toEqual([
      said.many,
      said.change[0],
      said.faster,
      SWIM.assumes,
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

  it('says one swim alone, and two that wait', async () => {
    const { block } = await open({ swims: 1, waiting: 2 })

    expect(paragraphs(block).slice(0, 2)).toEqual([said.one, said.change[1]])
  })

  it.each([
    {
      verdict: 'candidate',
      in_force_s_per_100m: null,
      difference: null,
      text: said.candidate,
    },
    {
      verdict: 'in_line',
      in_force_s_per_100m: 100,
      difference: -0.012,
      text: said.inLine,
    },
    {
      verdict: 'slower',
      in_force_s_per_100m: 100,
      difference: 0.05,
      text: said.slower,
    },
  ] as const)(
    'says the verdict $verdict',
    async ({ verdict, in_force_s_per_100m, difference, text }) => {
      const { block } = await open({ verdict, in_force_s_per_100m, difference })

      expect(paragraphs(block)).toContain(text)
    },
  )

  it.each([
    { swims: 0, waiting: 1 },
    { swims: 1, waiting: 2 },
    { swims: 4, waiting: 2 },
  ])(
    'says why there is no CSS, with $swims read and $waiting waiting',
    async ({ swims, waiting }) => {
      const { block } = await open({
        verdict: 'no_fit',
        css_s_per_100m: null,
        difference: null,
        swims,
        waiting,
        no_fit: 'no_400',
        why: WHY,
      })

      expect(paragraphs(block)).toEqual([
        `${WHY}.`,
        `${said.read}${swims}.`,
        said.bring[waiting - 1],
      ])
    },
  )

  it('takes a CSS with a half second into the field with a comma, and sends it with a point', async () => {
    const { section, block, calls, user } = await open({
      css_s_per_100m: 100.5,
    })

    expect(within(block).getByText('1:40,5/100 m')).toBeInTheDocument()
    await user.click(within(block).getByRole('button', { name: said.use }))
    const form = within(within(section).getByRole('form', { name: said.form }))
    expect(form.getByRole('textbox', { name: /^CSS, / })).toHaveValue('1:40,5')
    await user.click(form.getByRole('button', { name: said.confirm }))
    await waitFor(() =>
      expect(calls.find((call) => call.method === 'POST')?.body).toMatchObject({
        kind: 'css',
        pace: '1:40.5',
        source: 'estimated',
      }),
    )
  })
})
