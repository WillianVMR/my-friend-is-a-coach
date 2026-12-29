import { render } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { speaking } from '../test/language'
import { BarChart } from './BarChart'

const WEEKS = ['2026-11-23', '2026-11-30', '2026-12-07']

describe('the weeks of a bar chart', () => {
  it.each([
    ['en', ['23 Nov', '30 Nov', '7 Dec']],
    ['pt', ['23 de nov.', '30 de nov.', '7 de dez.']],
    ['es', ['23 nov', '30 nov', '7 dic']],
  ] as const)('are written as in %s', (language, labels) => {
    speaking(language)
    const { container } = render(
      <BarChart
        label="Week shown"
        weeks={WEEKS}
        series={[{ name: 'Value', color: 'red', values: [1, 2, 3] }]}
        shown={2}
        onChoose={() => {}}
        describe={() => ''}
      />,
    )

    expect(
      [...container.querySelectorAll('[data-axis="bottom"]')].map(
        (tick) => tick.textContent,
      ),
    ).toEqual(labels)
  })
})

describe('the amounts of a bar chart whose caller writes no tick', () => {
  it.each([
    ['en', '1,000', '0.5'],
    ['pt', '1.000', '0,5'],
    ['es', '1000', '0,5'],
  ] as const)('are written as in %s', (language, thousand, half) => {
    speaking(language)
    const ticks = (highest: number) => {
      const { container } = render(
        <BarChart
          label="Week shown"
          weeks={WEEKS}
          series={[{ name: 'Value', color: 'red', values: [0, 0, highest] }]}
          shown={2}
          onChoose={() => {}}
          describe={() => ''}
          tickValues={(end) => [0, end / 2, end]}
        />,
      )
      return [...container.querySelectorAll('text:not([data-axis])')].map(
        (tick) => tick.textContent,
      )
    }

    expect(ticks(1000)).toContain(thousand)
    expect(ticks(1)).toContain(half)
  })
})
