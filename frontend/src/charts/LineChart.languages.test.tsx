import { render } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import { speaking } from '../test/language'
import { LineChart } from './LineChart'

/** The labels along the bottom, for the days from `first`, one every `step`. */
function labels(first: string, count: number, step = 1): string[] {
  const start = Date.parse(`${first}T00:00:00Z`)
  const days = Array.from({ length: count }, (_, index) =>
    new Date(start + index * step * 86_400_000).toISOString().slice(0, 10),
  )
  const { container } = render(
    <LineChart
      label="Day shown"
      axis={{ kind: 'days', days }}
      series={[{ name: 'Value', color: 'red', values: days.map(() => 1) }]}
      shown={0}
      onChoose={() => {}}
      describe={() => ''}
    />,
  )
  return [...container.querySelectorAll('[data-axis="bottom"]')].map(
    (tick) => tick.textContent,
  )
}

describe('the dates of a chart', () => {
  it.each([
    ['en', '23 Nov', 'Dec'],
    ['pt', '23 de nov.', 'dez.'],
    ['es', '23 nov', 'dic'],
  ] as const)('are written as in %s', (language, day, month) => {
    speaking(language)
    expect(labels('2026-11-22', 5)).toContain(day)
    const months = labels('2026-10-01', 200)
    expect(months).toContain(month)
    // A January is its year, in every language.
    expect(months).toContain('2027')
  })
})

describe('the values of a chart whose caller writes no tick', () => {
  /** The ticks of the values' axis, from the top of the chart down, and where they end. */
  function ticks(values: number[], fromZero = true) {
    const { container } = render(
      <LineChart
        label="Day shown"
        axis={{ kind: 'days', days: ['2026-11-22', '2026-11-23'] }}
        series={[{ name: 'Value', color: 'red', values }]}
        shown={0}
        onChoose={() => {}}
        describe={() => ''}
        fromZero={fromZero}
      />,
    )
    const drawn = [...container.querySelectorAll('text:not([data-axis])')].sort(
      (a, b) => Number(a.getAttribute('y')) - Number(b.getAttribute('y')),
    )
    return {
      names: drawn.map((tick) => tick.textContent),
      ends: drawn.map((tick) => tick.getAttribute('x')),
    }
  }

  it.each([
    [
      'en',
      ['1,000', '800', '600', '400', '200', '0'],
      ['251.0', '250.5', '250.0', '249.5', '249.0'],
    ],
    [
      'pt',
      ['1.000', '800', '600', '400', '200', '0'],
      ['251,0', '250,5', '250,0', '249,5', '249,0'],
    ],
    [
      'es',
      ['1000', '800', '600', '400', '200', '0'],
      ['251,0', '250,5', '250,0', '249,5', '249,0'],
    ],
  ] as const)(
    'have the thousands and the decimals of %s',
    (language, thousands, decimals) => {
      speaking(language)
      expect(ticks([0, 1000]).names).toEqual(thousands)
      expect(ticks([250, 250], false).names).toEqual(decimals)
    },
  )

  it.each([
    ['en', '−0.5'],
    ['pt', '−0,5'],
    ['es', '−0,5'],
  ] as const)('have a real minus sign in %s', (language, half) => {
    speaking(language)
    expect(ticks([-1, 1]).names).toContain(half)
  })

  it('take no more room in another language than in English', () => {
    const english = ticks([0, 1000]).ends
    speaking('pt')
    expect(ticks([0, 1000]).ends).toEqual(english)
  })
})
