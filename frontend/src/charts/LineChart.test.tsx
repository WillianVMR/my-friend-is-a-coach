import { cleanup, fireEvent, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import type { ComponentProps } from 'react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { formatClock } from '../format'
import { comesBefore } from '../test/read'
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

/** Where the plot lies in the tests: 640 wide and 280 high, less its margins. */
const PLOT = { left: 40, right: 628, top: 12, bottom: 252 }

/** One recording, drawn over its seconds. */
function record(
  seconds: number[],
  values: (number | null)[],
  options: Partial<ComponentProps<typeof LineChart>> = {},
) {
  const { container } = render(
    <LineChart
      label="Moment shown in the chart"
      axis={{ kind: 'clock', seconds }}
      series={[{ name: 'Value', color: 'var(--series-1)', values }]}
      shown={0}
      onChoose={() => {}}
      describe={(index) => formatClock(seconds[index]!)}
      {...options}
    />,
  )
  const chart = container.querySelector('svg')!
  const number = (element: Element, name: string) =>
    Number(element.getAttribute(name))
  return {
    chart,
    /** The points the line of the values goes through, in order. */
    corners: () =>
      [
        ...(
          chart.querySelector('path[data-series]')!.getAttribute('d') ?? ''
        ).matchAll(/(-?[\d.]+),(-?[\d.]+)/g),
      ].map(([, x, y]) => ({ x: Number(x), y: Number(y) })),
    bottom: () =>
      [...chart.querySelectorAll('[data-axis="bottom"]')].map((tick) => ({
        name: tick.textContent,
        x: number(tick, 'x'),
      })),
    /** The numbers of the values' axis, the highest first. */
    ticks: () =>
      [...chart.querySelectorAll('text:not([data-axis])')]
        .map((tick) => Number(tick.textContent))
        .sort((a, b) => b - a),
    /** The drawn rectangles that carry a mark, by their edges. */
    rects: (mark: 'data-box' | 'data-stretch') =>
      [...chart.querySelectorAll(`rect[${mark}]`)].map((rect) => ({
        left: number(rect, 'x'),
        right: number(rect, 'x') + number(rect, 'width'),
        top: number(rect, 'y'),
        bottom: number(rect, 'y') + number(rect, 'height'),
        fill: rect.getAttribute('fill'),
      })),
  }
}

describe('a chart over the seconds of a recording', () => {
  it('gives every second the same room, so a gap takes its own', () => {
    const { corners } = record([0, 10, 110, 210], [1, 2, 3, 4])

    const [start, ten, next, end] = corners()
    expect(start!.x).toBeCloseTo(PLOT.left)
    expect(end!.x).toBeCloseTo(PLOT.right)
    expect(next!.x - ten!.x).toBeCloseTo(end!.x - next!.x, 1)
    expect(next!.x - ten!.x).toBeCloseTo((ten!.x - start!.x) * 10, 1)
  })

  it.each([
    [3600, 600],
    [18000, 3600],
    // Longer than the longest step fits: whole multiples of it.
    [30 * 3600, 8 * 3600],
  ])('labels %i seconds every %i, as on a clock', (length, step) => {
    const { bottom } = record([0, length], [1, 2])

    const expected = []
    for (let at = 0; at <= length; at += step) expected.push(formatClock(at))
    expect(bottom().map((tick) => tick.name)).toEqual(expected)
    expect(expected.length).toBeLessThan(640 / 90 + 1)
  })

  it('labels only what lies between a start and an end that are no round moment', () => {
    const { bottom } = record([65, 200, 361], [1, 2, 3])

    expect(bottom().map((tick) => tick.name)).toEqual([
      '0:02:00',
      '0:03:00',
      '0:04:00',
      '0:05:00',
      '0:06:00',
    ])
  })

  it('keeps the last label inside the picture', () => {
    const { bottom } = record([0, 3600], [1, 2])

    // Seven characters, centered on x.
    expect(bottom().at(-1)!.x + 20).toBeLessThanOrEqual(640)
  })

  it('draws a recording of one moment, or of none', () => {
    const one = record([30], [200])
    expect(one.corners()).toHaveLength(1)
    expect(one.bottom().map((tick) => tick.name)).toEqual(['0:00:30'])

    const none = record([], [], { describe: () => '' })
    expect(none.chart.outerHTML).not.toContain('NaN')
  })

  it('steps one moment with the arrows, ten with Page Up and Page Down, and goes to the ends', async () => {
    const user = userEvent.setup()
    const onChoose = vi.fn()
    const seconds = Array.from({ length: 50 }, (_, index) => index * 5)
    const { chart } = record(
      seconds,
      seconds.map(() => 200),
      { shown: 20, onChoose },
    )

    chart.focus()
    await user.keyboard('{ArrowLeft}{ArrowRight}{PageUp}{PageDown}{Home}{End}')
    expect(onChoose.mock.calls).toEqual(
      [19, 21, 30, 10, 0, 49].map((index) => [index, 'keys']),
    )
  })
})

describe('a chart over the metres of a road', () => {
  const road = (
    metres: (number | null)[],
    values: (number | null)[],
    options: Partial<ComponentProps<typeof LineChart>> = {},
  ) =>
    record([], values, {
      axis: { kind: 'distance', metres },
      describe: () => '',
      ...options,
    })
  const at = (share: number) => PLOT.left + share * (PLOT.right - PLOT.left)

  it('gives every metre the same room, from the first to the last', () => {
    const { corners } = road([200, 300, 1300, 2200], [1, 2, 3, 4])

    const places = corners().map(({ x }) => x)
    const wanted = [0, 0.05, 0.55, 1].map(at)
    expect(places).toHaveLength(4)
    places.forEach((x, index) => expect(x).toBeCloseTo(wanted[index]!, 1))
  })

  it.each([
    [600, ['0 m', '100 m', '200 m', '300 m', '400 m', '500 m', '600 m']],
    [2600, ['0 km', '0.5 km', '1 km', '1.5 km', '2 km', '2.5 km']],
    [84_000, ['0 km', '20 km', '40 km', '60 km', '80 km']],
    [900_000, ['0 km', '200 km', '400 km', '600 km', '800 km']],
  ])('labels %i metres at round distances', (length, names) => {
    const { bottom } = road([0, length], [1, 2])

    expect(bottom().map((tick) => tick.name)).toEqual(names)
  })

  it('labels only what lies between a start and an end that are not round', () => {
    const { bottom } = road([140, 1030], [1, 2])

    expect(bottom().map((tick) => tick.name)).toEqual([
      '0.2 km',
      '0.4 km',
      '0.6 km',
      '0.8 km',
      '1 km',
    ])
  })

  describe('at the width of a phone', () => {
    const PHONE = 327
    beforeEach(() => {
      vi.spyOn(Element.prototype, 'getBoundingClientRect').mockReturnValue(
        new DOMRect(0, 0, PHONE, 150),
      )
    })
    afterEach(() => vi.restoreAllMocks())

    it.each([
      [8100, ['0 km', '2 km', '4 km', '6 km', '8 km']],
      [7900, ['0 km', '2 km', '4 km', '6 km']],
      [900, ['0 m', '200 m', '400 m', '600 m', '800 m']],
      [84_000, ['0 km', '20 km', '40 km', '60 km', '80 km']],
      [120_000, ['0 km', '50 km', '100 km']],
    ])('labels %i metres', (length, names) => {
      const { bottom } = road([0, length], [1, 2], { left: 48 })

      expect(bottom().map((tick) => tick.name)).toEqual(names)
    })

    it('keeps every label clear of the next and of the edges', () => {
      for (let length = 50; length < 400_000; length = length * 1.03 + 1) {
        const { bottom } = road([0, length], [1, 2], { left: 48 })
        const labels = bottom().map(({ x, name }) => {
          const half = (name.length * 7) / 2
          return { from: x - half, to: x + half }
        })
        cleanup()

        expect(labels.length).toBeGreaterThanOrEqual(3)
        expect(labels[0]!.from).toBeGreaterThanOrEqual(0)
        expect(labels.at(-1)!.to).toBeLessThanOrEqual(PHONE)
        labels.slice(1).forEach((label, index) => {
          expect(label.from).toBeGreaterThan(labels[index]!.to)
        })
      }
    })
  })

  it('draws a road from 0 when its first point is a few metres down it', () => {
    const near = road([60, 40_000, 80_000], [1, 2, 3])
    expect(near.bottom()[0]).toMatchObject({ name: '0 km', x: PLOT.left })
    expect(near.corners()[1]!.x).toBeCloseTo(at(0.5), 1)
    cleanup()

    const far = road([2000, 40_000, 80_000], [1, 2, 3])
    expect(far.bottom()[0]!.name).toBe('20 km')
  })

  it('draws no point without a distance, and breaks the lines there', () => {
    const { chart, corners } = road([0, null, 100, 200], [1, 2, 3, 4], {
      dots: true,
      range: [1, 2, 3, 4].map((low) => ({ low, high: low + 1 })),
    })

    const line = chart.querySelector('path[data-series]')!.getAttribute('d')!
    expect(line.match(/M/g)).toHaveLength(2)
    expect(corners()).toHaveLength(3)
    expect(chart.querySelectorAll('circle[data-mark]')).toHaveLength(3)
    const shade = chart.querySelector('path[data-range]')!.getAttribute('d')!
    expect(shade.match(/M/g)).toHaveLength(2)
  })

  it('marks the point shown, and nothing when it has no distance', () => {
    const shown = road([0, 50, 100], [1, 2, 3], { shown: 1 })
    expect(shown.chart.querySelector('circle')!.getAttribute('cx')).toBe(
      String(at(0.5)),
    )
    const lines = shown.chart.querySelectorAll('line').length

    const none = road([0, null, 100], [1, 2, 3], { shown: 1 })
    expect(none.chart.querySelector('circle')).toBeNull()
    expect(none.chart.querySelectorAll('line')).toHaveLength(lines - 1)
  })

  it('chooses the nearest point with a distance, the first of those at one place', () => {
    const onChoose = vi.fn()
    // A stop: the points 2 to 4 stand at 100 metres, the first of them silent.
    const { chart } = road([0, null, 100, 100, 100, 200], [1, 2, 3, 4, 5, 6], {
      drawnOnly: true,
      onChoose,
    })
    const chosenAt = (share: number) => {
      fireEvent.pointerMove(chart, { pointerType: 'mouse', clientX: at(share) })
      return onChoose.mock.lastCall
    }

    expect(chosenAt(0.02)).toEqual([0, 'mouse'])
    expect(chosenAt(0.45)).toEqual([2, 'mouse'])
    expect(chosenAt(0.55)).toEqual([2, 'mouse'])
    expect(chosenAt(0.95)).toEqual([5, 'mouse'])
  })

  it('steps with the keys over the points without a distance', async () => {
    const user = userEvent.setup()
    const onChoose = vi.fn()
    const metres = [null, 0, null, null, 100, 200, null]
    const { chart } = road(metres, [1, 2, 3, 4, 5, 6, 7], {
      shown: 1,
      onChoose,
    })

    chart.focus()
    await user.keyboard('{ArrowRight}{ArrowLeft}{PageUp}{Home}{End}')
    expect(onChoose.mock.calls.map(([index]) => index)).toEqual([4, 1, 5, 1, 5])
  })

  it('steps from a point that has no distance to the ones beside it', async () => {
    const user = userEvent.setup()
    const onChoose = vi.fn()
    const { chart } = road([0, 50, null, 100, 200], [1, 2, 3, 4, 5], {
      shown: 2,
      onChoose,
    })

    chart.focus()
    await user.keyboard('{ArrowLeft}{ArrowRight}')
    expect(onChoose.mock.calls.map(([index]) => index)).toEqual([1, 3])
  })

  it('draws boxes between their metres, cut to the road, and no stretches', () => {
    const { rects } = road([0, 500, 1000], [10, 20, 30], {
      boxes: [
        { from: 250, to: 500, low: 10, high: 20 },
        { from: 800, to: 1500, low: 20, high: 30 },
        { from: 1200, to: 1500, low: 20, high: 30 },
      ],
      stretches: [{ from: 100, to: 200 }],
    })

    const [first, second, ...others] = rects('data-box')
    expect(others).toEqual([])
    expect(first!.left).toBeCloseTo(at(0.25))
    expect(first!.right).toBeCloseTo(at(0.5))
    expect(second!.left).toBeCloseTo(at(0.8))
    expect(second!.right).toBeCloseTo(PLOT.right)
    expect(rects('data-stretch')).toEqual([])
  })

  it('takes the height and the left edge it is given', () => {
    const { chart, corners } = road([0, 100], [1, 2], { height: 150, left: 48 })

    expect(chart.getAttribute('height')).toBe('150')
    expect(corners()[0]!.x).toBeCloseTo(48)
  })

  it('draws a road of one point, or of none, and chooses nothing on that one', () => {
    const one = road([30], [200])
    expect(one.corners()).toHaveLength(1)

    const onChoose = vi.fn()
    const none = road([null, null], [1, 2], { onChoose })
    fireEvent.pointerMove(none.chart, { pointerType: 'mouse', clientX: 300 })
    expect(onChoose).not.toHaveBeenCalled()
    for (const { chart } of [one, none]) {
      expect(chart.outerHTML).not.toContain('NaN')
    }
  })
})

describe('the room a caller gives a chart', () => {
  it('is as high as told, its line on the lower edge of the new plot', () => {
    const { chart, corners } = record([0, 60], [0, 100], { height: 120 })

    expect(chart.getAttribute('height')).toBe('120')
    expect(chart.getAttribute('viewBox')).toBe('0 0 640 120')
    expect(corners()[0]!.y).toBeCloseTo(120 - 28)
  })

  it('starts its plot where told, whatever its ticks need', () => {
    const { corners } = record([0, 60], [0, 100], {
      left: 72,
      formatTick: (value) => `${value} a much longer unit`,
    })

    expect(corners()[0]!.x).toBeCloseTo(72)
    expect(corners()[1]!.x).toBeCloseTo(PLOT.right)
  })
})

describe("an end for the values' axis", () => {
  it('draws what lies beyond it on the edge, and reaches no further', () => {
    const { corners, ticks } = record([0, 60, 120], [100, 1900, 420], {
      highEnd: 430,
    })

    const [low, beyond, near] = corners()
    expect(beyond!.y).toBeCloseTo(PLOT.top)
    expect(near!.y).toBeGreaterThan(PLOT.top)
    expect(low!.y).toBeGreaterThan(near!.y)
    expect(Math.max(...ticks())).toBeLessThanOrEqual(430)
  })

  it('is at the bottom when the axis is upside down', () => {
    const { corners } = record([0, 60, 120], [240, 1500, 300], {
      fromZero: false,
      upsideDown: true,
      highEnd: 420,
    })

    const [fast, stopped, slow] = corners()
    expect(stopped!.y).toBeCloseTo(PLOT.bottom)
    expect(slow!.y).toBeLessThan(PLOT.bottom)
    expect(fast!.y).toBeLessThan(slow!.y)
  })

  it('changes nothing when every value is below it', () => {
    const { ticks } = record([0, 60], [100, 200], { highEnd: 900 })

    expect(Math.max(...ticks())).toBe(200)
  })

  it('still draws an axis when every value is beyond it', () => {
    const { corners, chart } = record([0, 60], [700, 800], {
      fromZero: false,
      highEnd: 430,
    })

    for (const corner of corners()) expect(corner.y).toBeCloseTo(PLOT.top)
    expect(chart.outerHTML).not.toContain('NaN')
  })
})

describe("steps for the values' axis", () => {
  // As for a pace: 15 s, 30 s, 1, 2, 5 and 10 minutes.
  const tickSteps = [15, 30, 60, 120, 300, 600]

  it('rounds the ends outward and counts in the smallest step that gives few ticks', () => {
    const { ticks, corners } = record([0, 60], [318, 352], {
      fromZero: false,
      tickSteps,
    })

    // 34 / 15 = 2.3 steps. Down from 318 to 315 = 21 x 15, up from 352 to 360 = 24 x 15.
    expect(ticks()).toEqual([360, 345, 330, 315])
    // 3 and 37 of the axis' 45 seconds above its foot, 240 pixels high.
    expect(corners()[0]!.y).toBeCloseTo(252 - (240 * 3) / 45, 1)
    expect(corners()[1]!.y).toBeCloseTo(252 - (240 * 37) / 45, 1)
  })

  it('is cut at the end given, upside down too', () => {
    const { ticks, corners } = record([0, 60, 120], [290, 1500, 360], {
      fromZero: false,
      upsideDown: true,
      highEnd: 495,
      tickSteps,
    })

    // 290 to 495 is 205: 205 / 30 = 6.8 steps are too many, 205 / 60 = 3.4 are not.
    // Down to 240 = 4 x 60; up to 540, which is cut at 495.
    expect(ticks()).toEqual([480, 420, 360, 300, 240])
    expect(corners()[1]!.y).toBeCloseTo(PLOT.bottom)
    // 50 of the 255 seconds from 240 to 495, down from the top.
    expect(corners()[0]!.y).toBeCloseTo(12 + (240 * 50) / 255, 1)
  })

  it('counts in whole multiples of the largest step beyond it', () => {
    const { ticks } = record([0, 60], [0, 6100], {
      tickSteps,
      formatTick: String,
    })

    // 6,100 / 5 = 1,220 is more than two times 600 and less than three: 1,800.
    expect(ticks()).toEqual([7200, 5400, 3600, 1800, 0])
  })

  it('still draws an axis when every value is the same, or beyond the end', () => {
    const same = record([0, 60], [300, 300], { fromZero: false, tickSteps })
    expect(same.ticks()).toEqual([315, 300, 285])

    // All on the end, 430: from 420 = 28 x 15 to 430.
    const beyond = record([0, 60], [700, 800], {
      fromZero: false,
      highEnd: 430,
      tickSteps,
    })
    expect(beyond.ticks()).toEqual([420])
    expect(beyond.corners()[0]!.y).toBeCloseTo(PLOT.top)
  })

  it('are round decimal numbers without them', () => {
    const { ticks } = record([0, 60], [318, 352], { fromZero: false })

    expect(ticks()).toEqual([360, 350, 340, 330, 320, 310])
  })
})

describe('boxes behind the lines', () => {
  const seconds = [0, 100, 200, 300, 400]
  const values = [100, 200, 200, 200, 100]

  it('are drawn between their seconds, inside the plot, and the axis takes them in', () => {
    const { rects, corners, ticks, chart } = record(seconds, values, {
      boxes: [
        { from: 100, to: 200, low: 180, high: 220 },
        { from: 200, to: 300, low: 480, high: 500 },
      ],
    })

    const [first, second] = rects('data-box')
    const points = corners()
    expect(rects('data-box')).toHaveLength(2)
    expect(first!.left).toBeCloseTo(points[1]!.x)
    expect(first!.right).toBeCloseTo(points[2]!.x)
    expect(second!.right).toBeCloseTo(points[3]!.x)
    // Around the line where the values are inside the box.
    expect(first!.top).toBeLessThan(points[1]!.y)
    expect(first!.bottom).toBeGreaterThan(points[1]!.y)
    expect(second!.top).toBeCloseTo(PLOT.top)
    expect(second!.bottom).toBeLessThan(first!.top)
    expect(ticks()[0]).toBe(500)
    // Behind the line: before it in the picture.
    const drawn = [...chart.querySelectorAll('rect, path')]
    expect(drawn.at(-1)!.hasAttribute('data-series')).toBe(true)
  })

  it('are cut where the recording starts and ends, and left out beyond it', () => {
    const { rects, ticks } = record(seconds, values, {
      boxes: [
        { from: -50, to: 100, low: 100, high: 150 },
        { from: 300, to: 900, low: 100, high: 150 },
        { from: 900, to: 1000, low: 100, high: 5000 },
      ],
    })

    const [first, second] = rects('data-box')
    expect(rects('data-box')).toHaveLength(2)
    expect(first!.left).toBeCloseTo(PLOT.left)
    expect(second!.right).toBeCloseTo(PLOT.right)
    expect(ticks()[0]).toBe(200)
  })

  it("stay on the edge when they reach past the axis' end", () => {
    const { rects } = record(seconds, values, {
      highEnd: 250,
      boxes: [
        { from: 0, to: 100, low: 200, high: 400 },
        { from: 100, to: 200, low: 300, high: 400 },
      ],
    })

    expect(rects('data-box')).toHaveLength(2)
    for (const box of rects('data-box')) {
      expect(box.top).toBeCloseTo(PLOT.top)
      expect(box.bottom).toBeGreaterThan(box.top)
      expect(box.bottom).toBeLessThanOrEqual(PLOT.bottom)
    }
  })

  it('can be seen when their two values are the same, also at the foot', () => {
    const { rects } = record(seconds, values, {
      boxes: [
        { from: 0, to: 100, low: 200, high: 200 },
        { from: 100, to: 200, low: 0, high: 0 },
      ],
    })

    expect(rects('data-box')).toHaveLength(2)
    for (const box of rects('data-box')) {
      expect(box.bottom - box.top).toBeCloseTo(2)
      expect(box.top).toBeGreaterThanOrEqual(PLOT.top)
      expect(box.bottom).toBeLessThanOrEqual(PLOT.bottom)
    }
  })

  it('are drawn the right way up on an axis upside down', () => {
    const { rects, corners } = record(seconds, values, {
      upsideDown: true,
      boxes: [{ from: 100, to: 200, low: 180, high: 220 }],
    })

    const [box] = rects('data-box')
    expect(box!.top).toBeLessThan(corners()[1]!.y)
    expect(box!.bottom).toBeGreaterThan(corners()[1]!.y)
  })
})

it('draws a box in a style of its own, not that of a band', () => {
  const { chart } = record([0, 100, 200], [100, 200, 100], {
    band: { low: 100, high: 150 },
    boxes: [{ from: 0, to: 100, low: 150, high: 200 }],
  })

  const [band, box] = chart.querySelectorAll('rect')
  expect(box!.hasAttribute('data-box')).toBe(true)
  expect(box!.getAttribute('class')).toBeTruthy()
  expect(box!.getAttribute('class')).not.toBe(band!.getAttribute('class'))
})

describe('marked stretches', () => {
  it('fill the height of the plot with a hatch of the same picture', () => {
    const { chart, rects, corners } = record([0, 100, 200], [1, 2, 3], {
      stretches: [
        { from: 0, to: 100 },
        { from: 150, to: 900 },
      ],
    })

    const [first, second] = rects('data-stretch')
    expect(rects('data-stretch')).toHaveLength(2)
    expect(first!.left).toBeCloseTo(PLOT.left)
    expect(first!.right).toBeCloseTo(corners()[1]!.x)
    expect(first!.top).toBeCloseTo(PLOT.top)
    expect(first!.bottom).toBeCloseTo(PLOT.bottom)
    expect(second!.right).toBeCloseTo(PLOT.right)
    const pattern = chart.querySelector('pattern')!
    expect(pattern.id).not.toBe('')
    expect(first!.fill).toBe(`url(#${pattern.id})`)
  })

  it('are at least two pixels wide and inside the plot, wherever they are', () => {
    const { rects } = record([0, 18000], [1, 2], {
      stretches: [
        { from: 0, to: 1 },
        { from: 9000, to: 9001 },
        { from: 17999, to: 18000 },
        { from: 20000, to: 20001 },
      ],
    })

    expect(rects('data-stretch')).toHaveLength(3)
    for (const stretch of rects('data-stretch')) {
      expect(stretch.right - stretch.left).toBeCloseTo(2)
      expect(stretch.left).toBeGreaterThanOrEqual(PLOT.left)
      expect(stretch.right).toBeLessThanOrEqual(PLOT.right)
    }
  })

  it('have a pattern of their own on each chart of a page', () => {
    const stretches = [{ from: 0, to: 10 }]
    const one = record([0, 100], [1, 2], { stretches })
    const other = record([0, 100], [1, 2], { stretches })

    expect(one.chart.querySelector('pattern')!.id).not.toBe(
      other.chart.querySelector('pattern')!.id,
    )
  })
})

it('reads boxes and stretches only over the seconds of a recording', () => {
  const { chart, ticks } = draw([240, 250, 250], {
    boxes: [{ from: 0, to: 9e12, low: 0, high: 900 }],
    stretches: [{ from: 0, to: 9e12 }],
  })

  expect(chart.querySelectorAll('rect, pattern')).toHaveLength(0)
  expect(ticks()[0]).toBe('250')
})

describe('the edge of a series', () => {
  it('is drawn under the line in its color, broken where it has no value, and widens the axis', () => {
    const { chart, ticks } = record([0, 10, 20, 30], [], {
      series: [
        {
          name: 'Effort',
          color: 'var(--series-1)',
          values: [100, 110, 120, 110],
          edge: [150, null, 480, 130],
        },
        { name: 'Other', color: 'var(--series-2)', values: [90, 90, 90, 90] },
      ],
    })

    const edges = chart.querySelectorAll('path[data-edge]')
    expect(edges).toHaveLength(1)
    const [edge] = edges
    expect(edge!.getAttribute('data-edge')).toBe('Effort')
    expect(edge!.getAttribute('stroke')).toBe('var(--series-1)')
    expect(edge!.getAttribute('d')!.match(/M/g)).toHaveLength(2)
    expect(ticks()[0]).toBe(500)
    // Before every series in the picture, so under them.
    const paths = [...chart.querySelectorAll('path')]
    expect(paths.map((path) => path.hasAttribute('data-edge'))).toEqual([
      true,
      false,
      false,
    ])
    // The point shown has the dots of the two series, and none for the edge.
    expect(chart.querySelectorAll('circle')).toHaveLength(2)
  })

  it("stays on the edge of the plot past the axis' end", () => {
    const { chart } = record([0, 10], [], {
      highEnd: 300,
      series: [
        { name: 'Effort', color: 'red', values: [200, 210], edge: [900, 900] },
      ],
    })

    const d = chart.querySelector('path[data-edge]')!.getAttribute('d')!
    expect(d).toBe(`M${PLOT.left},${PLOT.top}L${PLOT.right},${PLOT.top}`)
  })
})

describe('a chart that is drawn only', () => {
  it('is no slider and is hidden from a screen reader, but a pointer still chooses', () => {
    const onChoose = vi.fn()
    const { chart } = record([0, 100, 200], [1, 2, 3], {
      drawnOnly: true,
      onChoose,
    })

    expect(screen.queryByRole('slider', { hidden: true })).toBeNull()
    expect(
      chart
        .getAttributeNames()
        .filter((name) => /^(aria-|role$|tabindex$)/.test(name)),
    ).toEqual(['aria-hidden'])
    expect(chart.getAttribute('aria-hidden')).toBe('true')

    fireEvent.pointerMove(chart, { pointerType: 'mouse', clientX: 330 })
    expect(onChoose).toHaveBeenLastCalledWith(1, 'mouse')
    fireEvent.pointerLeave(chart, { pointerType: 'mouse' })
    expect(onChoose).toHaveBeenLastCalledWith(null, 'mouse')
    fireEvent.pointerDown(chart, { pointerType: 'touch', clientX: 628 })
    expect(onChoose).toHaveBeenLastCalledWith(2, 'touch')

    onChoose.mockClear()
    fireEvent.keyDown(chart, { key: 'ArrowRight' })
    expect(onChoose).not.toHaveBeenCalled()
  })
})

it('draws nothing new, at the same height, when no new option is given', () => {
  const { chart } = draw([240, 250, 250])

  expect(chart.getAttribute('height')).toBe('280')
  expect(chart.getAttribute('tabindex')).toBe('0')
  expect(chart.hasAttribute('aria-hidden')).toBe(false)
  expect(
    chart.querySelectorAll(
      'rect, defs, pattern, [data-box], [data-stretch], [data-edge]',
    ),
  ).toHaveLength(0)
})

describe('a range that changes from point to point', () => {
  const rangeOf = (chart: HTMLElement) =>
    chart.querySelector('path[data-range]')

  it('is shaded behind the line between its two values, and widens the axis', () => {
    const { chart, ticks, corners } = draw([250, 255, 260], {
      fromZero: false,
      range: [
        { low: 240, high: 260 },
        { low: 245, high: 270 },
        { low: 250, high: 280 },
      ],
    })

    const shade = rangeOf(chart)!
    const line = chart.querySelector('path[data-series]')!
    expect(comesBefore(shade, line)).toBe(true)
    expect(ticks()).toEqual(['280', '270', '260', '250', '240'])
    // Along the high values and back along the low ones, on the points' days.
    const drawn = [
      ...shade.getAttribute('d')!.matchAll(/(-?[\d.]+),(-?[\d.]+)/g),
    ].map(([, x, y]) => ({ x: Number(x), y: Number(y) }))
    const days = corners().map((one) => one.x)
    expect(drawn.map((one) => one.x)).toEqual([...days, ...days.toReversed()])
    const [first] = corners()
    expect(drawn[0]!.y).toBeLessThan(first!.y)
    expect(drawn.at(-1)!.y).toBeGreaterThan(first!.y)
  })

  it('is broken where a point has none', () => {
    const { chart } = draw([250, 250, 250], {
      range: [{ low: 240, high: 260 }, null, { low: 240, high: 260 }],
    })

    expect(rangeOf(chart)!.getAttribute('d')!.match(/M/g)).toHaveLength(2)
  })

  it('draws nothing when no point has one, and stands beside no line', () => {
    const { chart, commands } = draw([null, null, null], {
      range: [null, null, null],
    })

    expect(rangeOf(chart)).toHaveAttribute('d', '')
    expect(commands()).toEqual([])
  })

  it('holds until the next point where the lines do', () => {
    const { chart, corners } = draw([240, 250, 260], {
      steps: true,
      range: [
        { low: 230, high: 240 },
        { low: 240, high: 250 },
        { low: 250, high: 260 },
      ],
    })

    // Its upper side is the line itself.
    const upper = [
      ...rangeOf(chart)!
        .getAttribute('d')!
        .matchAll(/(-?[\d.]+),(-?[\d.]+)/g),
    ]
      .map(([, x, y]) => ({ x: Number(x), y: Number(y) }))
      .slice(0, 5)
    expect(upper).toEqual(corners())
  })
})

describe('a series of dots alone', () => {
  const nights = (values: (number | null)[]) => [
    {
      name: 'Night',
      color: 'var(--series-reference)',
      values,
      dotsAlone: true,
    },
    { name: 'Value', color: 'var(--series-1)', values: [250, 250, 250] },
  ]
  const alone = (chart: HTMLElement) =>
    chart.querySelectorAll('circle[data-alone="Night"]')

  it('is a dot at each point with a value, under the lines, with no line of its own', () => {
    const { chart } = draw([], { series: nights([240, null, 260]) })

    expect(alone(chart)).toHaveLength(2)
    expect(chart.querySelector('path[data-series="Night"]')).toBeNull()
    expect(
      comesBefore(
        alone(chart)[1]!,
        chart.querySelector('path[data-series="Value"]')!,
      ),
    ).toBe(true)
    // The point shown keeps its own dot on both.
    expect(chart.querySelectorAll('circle:not([data-alone])')).toHaveLength(2)
  })

  it('draws nothing at the point shown when it has no value there', () => {
    const { chart } = draw([], { series: nights([240, 250, null]) })

    expect(alone(chart)).toHaveLength(2)
    expect(chart.querySelectorAll('circle:not([data-alone])')).toHaveLength(1)
  })

  it('is not marked twice when every point is asked for', () => {
    const { chart, marks } = draw([], {
      series: nights([240, 250, 260]),
      dots: true,
    })

    expect(alone(chart)).toHaveLength(3)
    expect(chart.querySelectorAll('circle[data-mark="Night"]')).toHaveLength(0)
    expect(marks()).toHaveLength(3)
  })
})

it('draws no range and no dots alone unless asked', () => {
  const { chart } = draw([240, 250, 260])

  expect(chart.querySelector('[data-range], [data-alone]')).toBeNull()
})
