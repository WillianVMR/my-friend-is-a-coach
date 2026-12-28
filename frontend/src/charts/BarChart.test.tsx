import { fireEvent, render, screen } from '@testing-library/react'
import type { ComponentProps } from 'react'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { BarChart, type BarSeries } from './BarChart'

/*
 * The chart alone, with made-up weeks: what it draws, and how a bar is chosen.
 * It asks nothing of a backend, so it needs none. How the screens use it is
 * tested with the whole application.
 */

/** So many Mondays in a row, oldest first. */
function mondays(count: number): string[] {
  const start = Date.parse('2026-01-05T00:00:00Z')
  return Array.from({ length: count }, (_, index) =>
    new Date(start + index * 7 * 86_400_000).toISOString().slice(0, 10),
  )
}

const SWIM = { name: 'Swim', color: 'var(--series-3)' }
const BIKE = { name: 'Bike', color: 'var(--series-1)' }

function draw(
  series: BarSeries[],
  options: Partial<ComponentProps<typeof BarChart>> = {},
) {
  const count = series[0]!.values.length
  const onChoose = vi.fn<ComponentProps<typeof BarChart>['onChoose']>()
  render(
    <BarChart
      label="Week shown in the chart"
      weeks={mondays(count)}
      series={series}
      shown={count - 1}
      onChoose={onChoose}
      describe={(index) => `Week ${index + 1}`}
      {...options}
    />,
  )
  const chart = screen.getByRole('slider', { name: 'Week shown in the chart' })
  const texts = [...chart.querySelectorAll('text')].map((text) => ({
    x: Number(text.getAttribute('x')),
    y: Number(text.getAttribute('y')),
    name: text.textContent,
    bottom: text.getAttribute('data-axis') === 'bottom',
  }))
  return {
    chart,
    onChoose,
    segments: [...chart.querySelectorAll('rect[data-series]')].map((rect) => ({
      series: rect.getAttribute('data-series'),
      bar: Number(rect.getAttribute('data-bar')),
      color: rect.getAttribute('fill'),
      rounded: rect.hasAttribute('data-rounded'),
      ...box(rect),
    })),
    column: box(chart.querySelector('rect:not([data-series])')!),
    /** The ticks of the values' axis, from the baseline up. */
    ticks: texts.filter((text) => !text.bottom).sort((a, b) => b.y - a.y),
    weekLabels: texts.filter((text) => text.bottom),
  }
}

/** Where a rect is, by its edges. */
function box(rect: Element) {
  const number = (name: string) => Number(rect.getAttribute(name))
  return {
    left: number('x'),
    right: number('x') + number('width'),
    width: number('width'),
    top: number('y'),
    bottom: number('y') + number('height'),
    height: number('height'),
  }
}

/** Make every frame this wide, as a page would. */
function framesAre(width: number) {
  vi.spyOn(HTMLDivElement.prototype, 'getBoundingClientRect').mockReturnValue(
    new DOMRect(0, 0, width, 0),
  )
}

afterEach(() => {
  vi.restoreAllMocks()
})

describe('the slider of a bar chart', () => {
  it('goes from the first bar to the last, and says the bar shown', () => {
    const { chart } = draw([{ ...SWIM, values: [1, 2, 3] }], { shown: 1 })

    expect(chart).toHaveAttribute('aria-valuemin', '0')
    expect(chart).toHaveAttribute('aria-valuemax', '2')
    expect(chart).toHaveAttribute('aria-valuenow', '1')
    expect(chart).toHaveAttribute('aria-valuetext', 'Week 2')
    expect(chart).toHaveAttribute('tabindex', '0')
  })

  it.each([
    ['ArrowLeft', 5, 4],
    ['ArrowRight', 5, 6],
    ['PageDown', 5, 1],
    ['PageUp', 5, 9],
    ['Home', 5, 0],
    ['End', 5, 9],
    ['ArrowLeft', 0, 0],
    ['PageDown', 2, 0],
    ['ArrowRight', 9, 9],
    ['PageUp', 7, 9],
  ])('%s on bar %i of ten chooses bar %i', (key, shown, target) => {
    const { chart, onChoose } = draw(
      [{ ...SWIM, values: Array<number>(10).fill(1) }],
      { shown },
    )

    fireEvent.keyDown(chart, { key })

    expect(onChoose.mock.calls).toEqual([[target, 'keys']])
  })

  it('leaves any other key alone', () => {
    const { chart, onChoose } = draw([{ ...SWIM, values: [1, 2] }])

    // Not prevented, so the page still gets it.
    expect(fireEvent.keyDown(chart, { key: 'Tab' })).toBe(true)
    expect(onChoose).not.toHaveBeenCalled()
  })

  it('chooses the bar nearest to a mouse, and gives it up when the mouse leaves', () => {
    const { chart, onChoose, segments } = draw([{ ...SWIM, values: [1, 2, 3] }])
    const nearTheSecond = segments[1]!.right + 20

    fireEvent.pointerMove(chart, {
      clientX: nearTheSecond,
      pointerType: 'mouse',
    })
    fireEvent.pointerLeave(chart, { pointerType: 'mouse' })

    expect(onChoose.mock.calls).toEqual([
      [1, 'mouse'],
      [null, 'mouse'],
    ])
  })

  it('keeps the bar a finger or a pen chose', () => {
    const { chart, onChoose, segments } = draw([{ ...SWIM, values: [1, 2, 3] }])

    fireEvent.pointerDown(chart, {
      clientX: segments[0]!.left,
      pointerType: 'touch',
    })
    fireEvent.pointerLeave(chart, { pointerType: 'touch' })
    fireEvent.pointerDown(chart, {
      clientX: segments[2]!.left,
      pointerType: 'pen',
    })
    fireEvent.pointerLeave(chart, { pointerType: 'pen' })

    expect(onChoose.mock.calls).toEqual([
      [0, 'touch'],
      [2, 'touch'],
    ])
  })
})

describe('the bars', () => {
  it('have one segment for each amount above 0, in the color of its series', () => {
    const { segments } = draw([
      { ...SWIM, values: [2, 0, 1] },
      { ...BIKE, values: [3, 4, 0] },
    ])

    expect(
      segments.map(({ series, bar, color }) => [series, bar, color]),
    ).toEqual([
      ['Swim', 0, 'var(--series-3)'],
      ['Bike', 0, 'var(--series-1)'],
      ['Bike', 1, 'var(--series-1)'],
      ['Swim', 2, 'var(--series-3)'],
    ])
  })

  it('are stacked from the baseline, a gap of 2 px between two segments', () => {
    const { segments, ticks } = draw([
      { ...SWIM, values: [2] },
      { ...BIKE, values: [3] },
    ])
    const [swim, bike] = segments
    const at = (name: string) => ticks.find((tick) => tick.name === name)!.y

    expect(swim!.bottom).toBeCloseTo(at('0'))
    expect(swim!.top).toBeCloseTo(at('2'))
    expect(bike!.bottom).toBeCloseTo(swim!.top - 2)
    expect(bike!.top).toBeCloseTo(at('5'))
  })

  it('leave no gap under a segment that lies on the baseline', () => {
    const { segments, ticks } = draw([
      { ...SWIM, values: [0] },
      { ...BIKE, values: [3] },
    ])

    expect(segments).toHaveLength(1)
    expect(segments[0]!.bottom).toBeCloseTo(ticks[0]!.y)
  })

  it('still show an amount smaller than the gap', () => {
    const { segments } = draw([
      { ...SWIM, values: [1000] },
      { ...BIKE, values: [1] },
    ])

    expect(segments[1]!.height).toBeGreaterThan(0)
    expect(segments[1]!.bottom).toBeLessThanOrEqual(segments[0]!.top)
  })

  it('are rounded at the top of the highest segment alone, where it is tall enough', () => {
    const { segments } = draw([
      { ...SWIM, values: [500, 500, 500] },
      { ...BIKE, values: [500, 0, 1] },
    ])

    expect(
      segments.map(({ series, bar, rounded }) => [series, bar, rounded]),
    ).toEqual([
      ['Swim', 0, false],
      ['Bike', 0, true],
      ['Swim', 1, true],
      ['Swim', 2, false],
      // Too thin to round.
      ['Bike', 2, false],
    ])
  })

  it('are not drawn when every week holds nothing', () => {
    const { chart, segments, ticks } = draw([
      { ...SWIM, values: [0, 0] },
      { ...BIKE, values: [0, 0] },
    ])

    expect(segments).toHaveLength(0)
    expect(ticks.at(0)!.name).toBe('0.0')
    expect(ticks.at(-1)!.name).toBe('1.0')
    expect(chart).toHaveAttribute('aria-valuetext', 'Week 2')
  })

  it.each([
    [1, 340],
    [1, 640],
    [12, 340],
    [52, 340],
    [52, 640],
  ])('stand apart inside the plot, %i of them %i px wide', (count, width) => {
    framesAre(width)
    const { chart, segments } = draw([
      { ...SWIM, values: Array<number>(count).fill(3) },
    ])
    const grid = chart.querySelector('line')!

    expect(chart).toHaveAttribute('width', String(width))
    expect(segments).toHaveLength(count)
    for (const [index, bar] of segments.entries()) {
      expect(bar.width).toBeGreaterThanOrEqual(2)
      expect(bar.width).toBeLessThanOrEqual(24)
      expect(bar.left).toBeGreaterThanOrEqual(Number(grid.getAttribute('x1')))
      expect(bar.right).toBeLessThanOrEqual(Number(grid.getAttribute('x2')))
      if (index > 0) {
        expect(bar.left).toBeGreaterThan(segments[index - 1]!.right)
      }
      // Too narrow to round.
      if (count === 52 && width === 340) expect(bar.rounded).toBe(false)
    }
  })

  it('have a column behind the one shown, over the full height', () => {
    const { column, segments, ticks } = draw([{ ...SWIM, values: [1, 2, 5] }], {
      shown: 0,
    })

    expect(column.left).toBeLessThan(segments[0]!.left)
    expect(column.right).toBeGreaterThan(segments[0]!.right)
    expect(column.right).toBeLessThan(segments[1]!.left)
    expect(column.bottom).toBeCloseTo(ticks[0]!.y)
    expect(column.top).toBeCloseTo(ticks.at(-1)!.y)
  })
})

describe('the axes of a bar chart', () => {
  it('starts at 0 and ends on a round number', () => {
    const { ticks } = draw([
      { ...SWIM, values: [40] },
      { ...BIKE, values: [57] },
    ])

    expect(ticks.map((tick) => tick.name)).toEqual([
      '0',
      '20',
      '40',
      '60',
      '80',
      '100',
    ])
  })

  it('has the ticks the caller wants, as the caller writes them', () => {
    const tickValues = vi.fn(() => [0, 3600, 7200, 999_999])
    const { ticks } = draw([{ ...SWIM, values: [7500] }], {
      tickValues,
      formatTick: (value) => `${value / 3600} h`,
    })

    // Asked for ticks up to the end of the axis; one past it is not drawn.
    expect(tickValues).toHaveBeenCalledWith(8000)
    expect(ticks.map((tick) => tick.name)).toEqual(['0 h', '1 h', '2 h'])
  })

  it('makes room on the left for the ticks the caller writes', () => {
    const { ticks } = draw([{ ...SWIM, values: [5] }], {
      formatTick: (value) => `${value} a long unit`,
    })

    expect(ticks[0]!.x).toBeGreaterThan(40)
  })

  it('names the weeks that fit, the last one always, inside the drawing', () => {
    framesAre(340)
    const { weekLabels } = draw([
      { ...SWIM, values: Array<number>(52).fill(3) },
    ])

    expect(weekLabels.at(-1)!.name).toBe('28 Dec')
    expect(weekLabels.length).toBeGreaterThan(1)
    for (const [index, label] of weekLabels.entries()) {
      expect(label.x).toBeLessThanOrEqual(340 - 18)
      if (index > 0) {
        expect(label.x - weekLabels[index - 1]!.x).toBeGreaterThan(70)
      }
    }
  })
})

describe('the options of a bar chart, off unless asked', () => {
  const marksIn = (chart: HTMLElement) =>
    [...chart.querySelectorAll('line[data-mark]')].map((line) => ({
      bar: Number(line.getAttribute('data-mark')),
      left: Number(line.getAttribute('x1')),
      right: Number(line.getAttribute('x2')),
      at: Number(line.getAttribute('y1')),
      level: line.getAttribute('y1') === line.getAttribute('y2'),
    }))
  const faintIn = (chart: HTMLElement) =>
    [...chart.querySelectorAll('rect[data-faint]')].map((rect) => [
      rect.getAttribute('data-series'),
      Number(rect.getAttribute('data-bar')),
    ])

  it('draws no mark and no faint bar unasked', () => {
    const { chart } = draw([{ ...SWIM, values: [1, 2] }])

    expect(marksIn(chart)).toEqual([])
    expect(faintIn(chart)).toEqual([])
  })

  it('marks values across the bars that have some, a little past their sides', () => {
    const { chart, segments, ticks } = draw(
      [
        { ...SWIM, values: [80, 100, 60] },
        { ...BIKE, values: [20, 0, 40] },
      ],
      { marks: [[60, 80], [], [100]] },
    )
    const at = (name: string) => ticks.find((tick) => tick.name === name)!.y
    const marks = marksIn(chart)

    expect(marks.map((mark) => mark.bar)).toEqual([0, 0, 2])
    expect(marks[0]!.at).toBeCloseTo(at('60'))
    expect(marks[1]!.at).toBeCloseTo(at('80'))
    expect(marks[2]!.at).toBeCloseTo(at('100'))
    for (const mark of marks) {
      const bar = segments.find((segment) => segment.bar === mark.bar)!
      expect(mark.level).toBe(true)
      expect(mark.left).toBeLessThan(bar.left)
      expect(mark.right).toBeGreaterThan(bar.right)
    }
    // Not into the next bar.
    expect(marks[1]!.right).toBeLessThan(segments.at(-1)!.left)
  })

  it('draws two marks at one value as one', () => {
    const { chart } = draw([{ ...SWIM, values: [100] }], { marks: [[93, 93]] })

    expect(marksIn(chart)).toHaveLength(1)
  })

  it('keeps the marks of narrow bars apart', () => {
    framesAre(340)
    const { chart } = draw([{ ...SWIM, values: Array<number>(52).fill(3) }], {
      marks: Array<number[]>(52).fill([2]),
    })
    const marks = marksIn(chart)

    expect(marks).toHaveLength(52)
    for (const [index, mark] of marks.entries()) {
      if (index > 0) {
        expect(mark.left).toBeGreaterThan(marks[index - 1]!.right)
      }
    }
  })

  it('draws every segment of a faint bar fainter, and no other', () => {
    const { chart } = draw(
      [
        { ...SWIM, values: [1, 2] },
        { ...BIKE, values: [3, 4] },
      ],
      { faint: [false, true] },
    )

    expect(faintIn(chart)).toEqual([
      ['Swim', 1],
      ['Bike', 1],
    ])
  })

  it('ends the axis where the caller says, though the amounts add up to a hair more', () => {
    const series = [
      { ...SWIM, values: [0.9396] },
      { ...BIKE, values: [0.0604001] },
    ]
    const { ticks, segments } = draw(series, { highest: 1 })

    expect(ticks.at(-1)!.name).toBe('1.0')
    expect(segments[1]!.top).toBeCloseTo(ticks.at(-1)!.y, 2)
  })
})
