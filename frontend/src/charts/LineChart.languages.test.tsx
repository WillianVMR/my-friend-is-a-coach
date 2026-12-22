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
