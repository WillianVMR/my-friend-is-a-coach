import { render, screen } from '@testing-library/react'
import type { ComponentProps } from 'react'
import { describe, expect, it } from 'vitest'
import { LineChart } from './LineChart'

/*
 * The chart alone, with made-up points: what it draws for each of its
 * options. It asks nothing of a backend, so it needs none. How the screens
 * use it is tested with the whole application.
 */

const DAYS = ['2026-09-01', '2026-11-10', '2026-12-01']

function draw(
  values: (number | null)[],
  options: Partial<ComponentProps<typeof LineChart>> = {},
) {
  render(
    <LineChart
      label="Point shown in the chart"
      axis={{ kind: 'days', days: DAYS }}
      series={[{ name: 'Value', color: 'var(--series-1)', values }]}
      shown={DAYS.length - 1}
      onChoose={() => {}}
      describe={(index) => DAYS[index]!}
      {...options}
    />,
  )
  const chart = screen.getByRole('slider', { name: 'Point shown in the chart' })
  const path = chart.querySelector('path[data-series="Value"]')!
  return {
    chart,
    /** The commands of the drawn line, as letters: M, L and so on. */
    commands: () => path.getAttribute('d')?.match(/[A-Za-z]/g) ?? [],
    /** The points the line goes through, in order. */
    corners: () =>
      [
        ...(path.getAttribute('d') ?? '').matchAll(/(-?[\d.]+),(-?[\d.]+)/g),
      ].map(([, x, y]) => ({ x: Number(x), y: Number(y) })),
    /** The ticks of the values' axis, from the top of the chart down. */
    ticks: () =>
      [...chart.querySelectorAll('text:not([data-axis])')]
        .map((text) => ({
          y: Number(text.getAttribute('y')),
          name: text.textContent,
        }))
        .sort((a, b) => a.y - b.y)
        .map((tick) => tick.name),
    marks: () => chart.querySelectorAll('circle[data-mark="Value"]'),
    dots: () => chart.querySelectorAll('circle'),
  }
}

describe('a line chart without options', () => {
  it('slopes from point to point, marks only the point shown, and takes in 0', () => {
    const { commands, marks, dots, ticks } = draw([240, 250, 250])

    expect(commands()).toEqual(['M', 'L', 'L'])
    expect(marks()).toHaveLength(0)
    expect(dots()).toHaveLength(1)
    expect(ticks()).toEqual(['250', '200', '150', '100', '50', '0'])
  })
})

describe('the options of a line chart', () => {
  it('holds each value until the next point, and steps there', () => {
    const { commands, corners } = draw([240, 250, 260], { steps: true })

    expect(commands()).toEqual(['M', 'L', 'L', 'L', 'L'])
    const [first, along, up, next, last] = corners()
    // Along at the first value to the next point's day, then up to its value.
    expect(along!.y).toBe(first!.y)
    expect(up!.x).toBe(along!.x)
    expect(up!.y).toBeLessThan(along!.y)
    expect(next!.y).toBe(up!.y)
    expect(last!.x).toBe(next!.x)
  })

  it('puts a dot at every point, and keeps the dot of the point shown', () => {
    const { marks, dots } = draw([240, 250, 250], { dots: true })

    expect(marks()).toHaveLength(3)
    expect(dots()).toHaveLength(4)
  })

  it('puts a dot only at the points a test passes, and keeps the dot of the point shown', () => {
    const { chart, marks, dots } = draw([240, 250, 250], {
      dots: (index) => index < DAYS.length - 1,
    })

    // The last point, the one shown, has no mark but still its own dot.
    expect(marks()).toHaveLength(2)
    expect(dots()).toHaveLength(3)
    const shown = Number(
      chart.querySelector('circle:not([data-mark])')!.getAttribute('cx'),
    )
    for (const mark of marks()) {
      expect(Number(mark.getAttribute('cx'))).toBeLessThan(shown)
    }
  })

  it('leaves a point with no value without a dot', () => {
    // The point shown has no value: no dot of its own either.
    const { marks, dots } = draw([240, 250, null], {
      dots: true,
    })

    expect(marks()).toHaveLength(2)
    expect(dots()).toHaveLength(2)
  })

  it('spans the values alone when told not to take in 0', () => {
    const { ticks } = draw([240, 250, 262], { fromZero: false })

    expect(ticks()).toEqual(['265', '260', '255', '250', '245', '240'])
  })

  it('gives itself one step of room when every value is the same', () => {
    const { ticks } = draw([250, 250, 250], { fromZero: false })

    expect(ticks()).toEqual(['251.0', '250.5', '250.0', '249.5', '249.0'])
  })

  it('puts lower values higher up when turned upside down, with the ticks the caller writes', () => {
    const { ticks, corners } = draw([270, 262, 262], {
      fromZero: false,
      upsideDown: true,
      formatTick: (value) => `${value} s`,
    })

    expect(ticks()).toEqual(['262 s', '264 s', '266 s', '268 s', '270 s'])
    const [slower, faster] = corners()
    expect(faster!.y).toBeLessThan(slower!.y)
  })

  it('makes room on the left for the ticks the caller writes', () => {
    const { chart } = draw([100, 105, 110], {
      fromZero: false,
      formatTick: (value) => `${value} a long unit`,
    })

    const tick = chart.querySelector('text:not([data-axis])')!
    expect(Number(tick.getAttribute('x'))).toBeGreaterThan(40)
  })
})
