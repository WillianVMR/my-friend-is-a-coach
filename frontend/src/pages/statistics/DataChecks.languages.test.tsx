import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { stubBackend } from '../../test/backend'
import { speaking } from '../../test/language'
import { renderApp } from '../../test/render'
import { statisticsRoutes } from '../../test/statistics'
import { wordsNow } from '../../words/catalog'
import { checksWords } from './checksWords'

/** The group of the data checks in Portuguese and Spanish, and what the five share. */

describe.each([
  {
    language: 'pt',
    heading: 'Conferências dos dados',
    lede: 'Nossos números ao lado dos do Intervals.icu. Abrir esta parte pede ao Intervals.icu a curva de potência dele.',
    fold: 'As cinco conferências',
    loads: [
      '1 de 2 com diferença de até 3% ou 2 pontos',
      '1 de 2 com diferença de até 3% ou 1 ponto',
      '1 de 2 com diferença de até 3% ou 2,5 pontos',
    ],
  },
  {
    language: 'es',
    heading: 'Comprobaciones de datos',
    lede: 'Nuestros números junto a los de Intervals.icu. Al abrir esta parte, se pide a Intervals.icu su curva de potencia.',
    fold: 'Las cinco comprobaciones',
    loads: [
      '1 de 2 con una diferencia de hasta un 3% o 2 puntos',
      '1 de 2 con una diferencia de hasta un 3% o 1 punto',
      '1 de 2 con una diferencia de hasta un 3% o 2,5 puntos',
    ],
  },
] as const)('the data checks in $language', (said) => {
  it('are named and folded, with what opening them asks for', async () => {
    speaking(said.language)
    stubBackend(statisticsRoutes(said.language))
    renderApp('/statistics')

    const section = within(
      await screen.findByRole('region', { name: said.heading }),
    )
    expect(section.getByText(said.lede)).toBeInTheDocument()
    await userEvent.setup().click(section.getByText(said.fold))
    expect(section.getAllByRole('heading', { level: 3 })).toHaveLength(5)
  })

  it('write a tolerance of the server in points, one and many, and with a decimal', () => {
    speaking(said.language)
    const { loadsAgreeing } = wordsNow(checksWords)

    expect(
      [2, 1, 2.5].map((points) => loadsAgreeing(1, 2, '3%', points)),
    ).toEqual(said.loads)
  })
})
