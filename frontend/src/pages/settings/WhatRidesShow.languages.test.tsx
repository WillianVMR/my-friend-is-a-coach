import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import serverWords from '../../../mock/words.json'
import type {
  ProposalEstimate,
  ProposalShorterEstimate,
  ThresholdProposal,
} from '../../api/types'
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
 * What the rides show about the FTP in Portuguese and Spanish: each verdict,
 * the estimate that stands beside it, what still waits and the tables. Every
 * value is the example's or made up. The server's sentences are as the stubbed
 * server sends them, in English.
 */

/** The space Spanish puts before a percent sign, which does not break. */
const NBSP = '\u00a0'

const FTP = thresholdProposalsExample.proposals.find(
  (one): one is ThresholdProposal => one.kind === 'ftp',
)!
const ESTIMATE = FTP.estimate!
const SHORTER = FTP.shorter!
const CHECK = ESTIMATE.cross_check!

const estimate = (changed: Partial<ProposalEstimate>): ProposalEstimate => ({
  ...ESTIMATE,
  ...changed,
})
const shorter = (
  changed: Partial<ProposalShorterEstimate>,
): ProposalShorterEstimate => ({ ...SHORTER, ...changed })

const SAID = [
  {
    language: 'pt',
    section: 'Limiares',
    heading: 'O que os pedais mostram',
    use: 'Usar este valor como o FTP da bike',
    useShorter:
      'Usar a estimativa a partir de esforços mais curtos como o FTP da bike',
    form: 'FTP, novo valor',
    confirm: 'Confirmar',
    proposed: [
      'Melhores 20 minutos: 276 W em 14 de nov. de 2026, no pedal Twenty minutes on the trainer.',
      '95% dessa potência: 262 W.',
      'A partir de 11 pedais entre 3 de set. de 2026 e 1 de dez. de 2026.',
      'Os esforços de 3 a 15 minutos dão uma potência crítica de 258 W, com diferença de −1,6% em relação à estimativa. Isso sustenta a estimativa: essa potência pode ser maior, ou até 3% menor.',
      '1 pedal destes dias ainda aguarda o cálculo dos números e pode aumentar a estimativa.',
      'A diferença desta estimativa em relação ao seu FTP de 250 W é de +4,8%: um novo FTP é proposto.',
      'A partir de esforços mais curtos: 245 W, 95% da potência crítica deles, de 258 W.',
      SHORTER.assumes,
      'A diferença desta estimativa em relação ao seu FTP de 250 W é de −2%. Uma estimativa condiz com o FTP quando a diferença é de até 2%, para mais ou para menos.',
    ],
    unnamed: 'Melhores 20 minutos: 276 W em 14 de nov. de 2026, nesse pedal.',
    thatRide: 'nesse pedal',
    oneRide: 'A partir de 1 pedal entre 3 de set. de 2026 e 1 de dez. de 2026.',
    tooFew:
      'Não há esforços de 3 a 15 minutos suficientes para verificar a estimativa.',
    raiseMany:
      '3 pedais destes dias ainda aguardam o cálculo dos números e podem aumentar a estimativa.',
    unsupported: [
      'Os esforços de 3 a 15 minutos dão uma potência crítica de 250 W, com diferença de −4,6% em relação à estimativa. Essa potência é mais de 3% menor, por isso os esforços não sustentam a estimativa.',
      'A diferença desta estimativa em relação ao seu FTP de 250 W é de +4,8%, mas a estimativa não é proposta: os esforços mais curtos não a sustentam.',
    ],
    candidate:
      'Ainda não há nenhum FTP definido. Os pedais mostram pelo menos este valor, por isso ele pode ser seu primeiro FTP.',
    inLine:
      'Esta estimativa condiz com seu FTP de 250 W: a diferença não passa de 2%.',
    below:
      'A diferença desta estimativa em relação ao seu FTP de 250 W é de −6%. A estimativa não é proposta: o melhor esforço mostra o que você pedalou, não o que poderia ter pedalado.',
    none: 'Nenhum pedal com potência medida no rolo entre 3 de set. de 2026 e 1 de dez. de 2026 chega a 20 minutos, por isso não há estimativa.',
    noneOfTwenty:
      'Nenhum pedal com potência medida no rolo entre 3 de set. de 2026 e 1 de dez. de 2026 chega a 20 minutos, por isso não há estimativa a partir dos melhores 20 minutos.',
    mayBring: [
      '1 pedal destes dias ainda aguarda o cálculo dos números e pode trazer uma estimativa.',
      '2 pedais destes dias ainda aguardam o cálculo dos números e podem trazer uma estimativa.',
    ],
    summaries: [
      'Os esforços em que a verificação se baseia',
      'Os esforços em que se baseia a estimativa a partir de esforços mais curtos',
    ],
    caption: 'Melhor potência de 3 a 15 minutos',
    heads: ['Duração', 'Potência', 'Dia'],
    row: ['3 min', '358 W', '6 de out. de 2026'],
  },
  {
    language: 'es',
    section: 'Umbrales',
    heading: 'Lo que muestran las sesiones en bici',
    use: 'Usar este valor como el FTP de la bici',
    useShorter:
      'Usar la estimación a partir de esfuerzos más cortos como el FTP de la bici',
    form: 'FTP, nuevo valor',
    confirm: 'Confirmar',
    proposed: [
      'Mejores 20 minutos: 276 W el 14 nov 2026, en la sesión en bici Twenty minutes on the trainer.',
      `El 95${NBSP}% de esa potencia: 262 W.`,
      'A partir de 11 sesiones en bici entre el 3 sept 2026 y el 1 dic 2026.',
      `Los esfuerzos de 3 a 15 minutos dan una potencia crítica de 258 W, con una diferencia de −1,6${NBSP}% respecto a la estimación. Eso respalda la estimación: esa potencia puede ser mayor, o hasta un 3${NBSP}% menor.`,
      '1 sesión en bici de estos días aún espera el cálculo de sus números y puede aumentar la estimación.',
      `La diferencia de esta estimación respecto a tu FTP de 250 W es de +4,8${NBSP}%: se propone un nuevo FTP.`,
      `A partir de esfuerzos más cortos: 245 W, el 95${NBSP}% de su potencia crítica, de 258 W.`,
      SHORTER.assumes,
      `La diferencia de esta estimación respecto a tu FTP de 250 W es de −2${NBSP}%. Una estimación concuerda con el FTP cuando la diferencia es de hasta un 2${NBSP}%, por encima o por debajo.`,
    ],
    unnamed: 'Mejores 20 minutos: 276 W el 14 nov 2026, en esa sesión en bici.',
    thatRide: 'esa sesión en bici',
    oneRide:
      'A partir de 1 sesión en bici entre el 3 sept 2026 y el 1 dic 2026.',
    tooFew:
      'No hay suficientes esfuerzos de 3 a 15 minutos para comprobar la estimación.',
    raiseMany:
      '3 sesiones en bici de estos días aún esperan el cálculo de sus números y pueden aumentar la estimación.',
    unsupported: [
      `Los esfuerzos de 3 a 15 minutos dan una potencia crítica de 250 W, con una diferencia de −4,6${NBSP}% respecto a la estimación. Esa potencia es más de un 3${NBSP}% menor, por eso los esfuerzos no respaldan la estimación.`,
      `La diferencia de esta estimación respecto a tu FTP de 250 W es de +4,8${NBSP}%, pero la estimación no se propone: los esfuerzos más cortos no la respaldan.`,
    ],
    candidate:
      'Aún no hay ningún FTP definido. Las sesiones en bici muestran al menos este valor, por eso puede ser tu primer FTP.',
    inLine: `Esta estimación concuerda con tu FTP de 250 W: la diferencia no pasa del 2${NBSP}%.`,
    below: `La diferencia de esta estimación respecto a tu FTP de 250 W es de −6${NBSP}%. La estimación no se propone: el mejor esfuerzo muestra lo que pedaleaste, no lo que podrías haber pedaleado.`,
    none: 'Ninguna sesión en bici con potencia medida en el rodillo entre el 3 sept 2026 y el 1 dic 2026 llega a 20 minutos, por eso no hay ninguna estimación.',
    noneOfTwenty:
      'Ninguna sesión en bici con potencia medida en el rodillo entre el 3 sept 2026 y el 1 dic 2026 llega a 20 minutos, por eso no hay ninguna estimación a partir de los mejores 20 minutos.',
    mayBring: [
      '1 sesión en bici de estos días aún espera el cálculo de sus números y puede traer una estimación.',
      '2 sesiones en bici de estos días aún esperan el cálculo de sus números y pueden traer una estimación.',
    ],
    summaries: [
      'Los esfuerzos en los que se basa la comprobación',
      'Los esfuerzos en los que se basa la estimación a partir de esfuerzos más cortos',
    ],
    caption: 'Mejor potencia de 3 a 15 minutos',
    heads: ['Duración', 'Potencia', 'Día'],
    row: ['3 min', '358 W', '6 oct 2026'],
  },
] as const

describe.each(SAID)('what the rides show in $language', (said) => {
  /** Settings of an athlete who rides, with the FTP's proposal changed. */
  async function open(changed: Partial<ThresholdProposal> = {}) {
    speaking(said.language)
    const calls = stubBackend({
      ...settingsRoutes(),
      'GET /api/v1/athlete': () =>
        Response.json({ ...profileExample, sports: ['bike'] }),
      'GET /api/v1/athlete/threshold-proposals': () =>
        Response.json({
          ...thresholdProposalsExample,
          proposals: [{ ...FTP, ...changed }],
        }),
      'POST /api/v1/athlete/thresholds': () =>
        Response.json(thresholdsConfirmedExample),
    })
    renderApp('/settings')
    const section = await screen.findByRole('region', { name: said.section })
    const block = await within(section).findByRole('group', {
      name: said.heading,
    })
    await waitFor(() => expect(paragraphs(block)).not.toHaveLength(0))
    return { section, block, calls, user: userEvent.setup() }
  }

  const paragraphs = (block: HTMLElement) =>
    Array.from(
      block.querySelectorAll('p:not([role])'),
      (one) => one.textContent,
    ).filter((text) => /\d|FTP/.test(text))

  it('says a proposal, the other estimate and what still waits', async () => {
    const { block } = await open()

    expect(paragraphs(block)).toEqual(said.proposed)
    expect(
      within(block).getByRole('button', { name: said.use }),
    ).toBeInTheDocument()
  })

  it('is led to by the same words at the FTP, and named so by the server', async () => {
    const { section } = await open()

    const link = await within(section).findByRole('link', {
      name: said.heading.replace(/^./, (first) => first.toLowerCase()),
    })
    expect(link).toHaveAttribute('href', '#what-your-rides-show')
    const sentence = serverWords.find((one) =>
      one.en.includes('What the rides show'),
    )
    expect(sentence?.[said.language]).toContain(said.heading)
  })

  it('says a ride without a name, one ride alone, and many that wait', async () => {
    const { block } = await open({
      rides: 1,
      waiting: 3,
      estimate: estimate({
        best: { ...ESTIMATE.best, name: null },
        cross_check: null,
      }),
      shorter: null,
    })

    const texts = paragraphs(block)
    expect(texts).toContain(said.unnamed)
    expect(texts).toContain(said.oneRide)
    expect(texts).toContain(said.tooFew)
    expect(texts).toContain(said.raiseMany)
    expect(
      within(block).getByRole('link', { name: said.thatRide }),
    ).toBeInTheDocument()
  })

  it('says that the shorter efforts do not support the estimate', async () => {
    const { block } = await open({
      verdict: 'unsupported',
      estimate: estimate({
        cross_check: {
          ...CHECK,
          critical_power: 250,
          difference: -0.046,
          supports: false,
        },
      }),
    })

    expect(paragraphs(block)).toEqual(
      expect.arrayContaining([...said.unsupported]),
    )
  })

  it.each([
    {
      verdict: 'candidate',
      in_force: null,
      difference: null,
      text: said.candidate,
    },
    {
      verdict: 'in_line',
      in_force: 250,
      difference: 0.012,
      text: said.inLine,
    },
    { verdict: 'below', in_force: 250, difference: -0.06, text: said.below },
  ] as const)(
    'says the verdict $verdict',
    async ({ verdict, in_force, difference, text }) => {
      const { block } = await open({
        verdict,
        in_force,
        estimate: estimate({ difference }),
        shorter: null,
      })

      expect(paragraphs(block)).toContain(text)
    },
  )

  it.each([1, 2])('says that there is none, with %i waiting', async (count) => {
    const { block } = await open({
      verdict: 'no_estimate',
      basis: null,
      waiting: count,
      estimate: null,
      shorter: null,
    })

    expect(paragraphs(block)).toEqual([said.none, said.mayBring[count - 1]])
  })

  it('takes the estimate from shorter efforts into the field, and sends it as ours', async () => {
    const { section, block, calls, user } = await open({
      basis: 'shorter_efforts',
      waiting: 0,
      estimate: null,
      shorter: shorter({ value: 266, critical_power: 280, difference: 0.064 }),
    })

    expect(paragraphs(block)[0]).toBe(said.noneOfTwenty)
    await user.click(
      within(block).getByRole('button', { name: said.useShorter }),
    )
    const form = within(within(section).getByRole('form', { name: said.form }))
    expect(form.getByRole('spinbutton')).toHaveValue(266)
    await user.click(form.getByRole('button', { name: said.confirm }))
    await waitFor(() =>
      expect(calls.find((call) => call.method === 'POST')?.body).toMatchObject({
        kind: 'ftp',
        value: 266,
        source: 'estimated',
      }),
    )
  })

  it('heads the two tables of efforts', async () => {
    const { block } = await open()

    for (const summary of said.summaries) {
      const details = within(block).getByText(summary).closest('details')!
      const table = details.querySelector('table')!
      expect(table.querySelector('caption')).toHaveTextContent(said.caption)
      expect(
        Array.from(
          table.querySelectorAll('thead th'),
          (one) => one.textContent,
        ),
      ).toEqual(said.heads)
      expect(
        Array.from(
          table.querySelectorAll('tbody tr:first-child > *'),
          (one) => one.textContent,
        ),
      ).toEqual(said.row)
    }
  })
})
