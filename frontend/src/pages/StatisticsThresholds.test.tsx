import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { Thresholds, ThresholdValue } from '../api/thresholds'
import { loggedIn, stubBackend } from '../test/backend'
import {
  curveCheckExample,
  dataCheckExample,
  loadExample,
  powerCurveExample,
  thresholdsExample,
} from '../test/examples'
import { figures } from '../test/read'
import { renderApp } from '../test/render'
import { weekBarsRoutes } from '../test/statistics'
import { onAPhone } from '../test/viewport'

const THRESHOLDS = 'GET /api/v1/athlete/thresholds'
const HEALTH = 'GET /health'

const json = (body: unknown) => () => Response.json(body)

/** A logged-in backend that answers what the Statistics screen asks. */
function backend(routes: Record<string, () => Response | Promise<Response>>) {
  return stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    'GET /api/v1/stats/load?sport=all': json(loadExample),
    ...weekBarsRoutes,
    'GET /api/v1/stats/power-curve': json(powerCurveExample),
    'GET /api/v1/stats/data-check': json(dataCheckExample),
    'GET /api/v1/stats/data-check/power-curve': json(curveCheckExample),
    [THRESHOLDS]: json(thresholdsExample),
    ...routes,
  })
}

/**
 * The example's thresholds (today 1 Dec 2026), with the bike's FTP changed:
 * its value in force and what held before, the latest first.
 */
function withFtp(
  inForce: ThresholdValue | null,
  earlier: ThresholdValue[] = [],
): Thresholds {
  return {
    ...thresholdsExample,
    thresholds: thresholdsExample.thresholds.map((one) =>
      one.sport === 'bike' && one.kind === 'ftp'
        ? { ...one, in_force: inForce, earlier }
        : one,
    ),
  }
}

const value = (
  watts: number,
  validFrom: string,
  source: ThresholdValue['source'] = 'manual',
): ThresholdValue => ({
  value: watts,
  valid_from: validFrom,
  source,
  confirmed_at: `${validFrom}T18:00:00Z`,
})

async function open(routes = {}) {
  backend(routes)
  renderApp('/statistics')
  const section = await screen.findByRole('region', {
    name: 'Thresholds over time',
  })
  const chart = await within(section).findByRole('slider', {
    name: 'Value shown in the chart',
  })
  // Another threshold draws a new chart: these read the one on screen.
  const now = () =>
    within(section).getByRole('slider', { name: 'Value shown in the chart' })
  return {
    section,
    chart,
    shown: () =>
      figures(within(section).getByRole('group', { name: 'Value shown' })),
    /** The dots at the values, left to right. */
    marks: () => [...now().querySelectorAll('circle[data-mark]')],
    /** The ticks of the values' axis, from the top of the chart down. */
    ticks: () =>
      [...now().querySelectorAll('text:not([data-axis])')]
        .map((text) => ({
          y: Number(text.getAttribute('y')),
          name: text.textContent,
        }))
        .sort((a, b) => a.y - b.y)
        .map((tick) => tick.name),
    choose: async (name: string) =>
      userEvent
        .setup()
        .click(
          within(
            within(section).getByRole('group', { name: 'Threshold' }),
          ).getByRole('radio', { name }),
        ),
  }
}

afterEach(() => {
  vi.restoreAllMocks()
})

describe('thresholds over time', () => {
  it('is the first section of the screen', async () => {
    await open()

    expect(screen.getAllByRole('region')[0]).toHaveAccessibleName(
      'Thresholds over time',
    )
  })

  it('offers the thresholds with a value, in the order of the server, and opens on the bike’s FTP', async () => {
    const { section } = await open()

    const choice = within(section).getByRole('group', { name: 'Threshold' })
    expect(
      within(choice)
        .getAllByRole('radio')
        .map((radio) => radio.closest('label')?.textContent),
    ).toEqual([
      'Bike FTP',
      'Bike LTHR',
      'Run threshold pace',
      'Run LTHR',
      'Swim CSS',
      'Swim LTHR',
    ])
    expect(
      within(choice).getByRole('radio', { name: 'Bike FTP' }),
    ).toBeChecked()
  })

  it('opens on the first offered when the bike’s FTP has no value', async () => {
    const { section, shown } = await open({ [THRESHOLDS]: json(withFtp(null)) })

    expect(
      within(section).queryByRole('radio', { name: 'Bike FTP' }),
    ).not.toBeInTheDocument()
    expect(
      within(section).getByRole('radio', { name: 'Bike LTHR' }),
    ).toBeChecked()
    expect(shown()['Bike LTHR']).toBe('165 bpm')
  })

  it('marks each value of the FTP on its first day and holds the one in force until today', async () => {
    const { chart, shown, marks, ticks } = await open()

    // 240 W from 1 Sept and 250 W from 10 Nov, marked; 250 W again on today,
    // in the line and not marked.
    expect(marks()).toHaveLength(2)
    expect(shown()).toEqual({
      Day: '1 Dec 2026, today',
      'Bike FTP': '250 W',
      'Holds from': '10 Nov 2026',
      Source: 'From Intervals.icu',
    })
    expect(chart).toHaveAttribute(
      'aria-valuetext',
      '1 Dec 2026, today: 250 W, from Intervals.icu, holding since 10 Nov 2026',
    )
    // A step at each change, not a slope.
    const line = chart.querySelector('path[data-series="Bike FTP"]')!
    expect(line.getAttribute('d')?.match(/[A-Z]/g)).toEqual([
      'M',
      'L',
      'L',
      'L',
      'L',
    ])
    // The axis spans the values, not from 0.
    expect(ticks()).not.toContain('0')
    expect(ticks()[0]).toBe('250')
    expect(ticks().at(-1)).toBe('240')
  })

  it('steps from mark to mark from the keyboard, with a way back to today', async () => {
    const user = userEvent.setup()
    const { section, chart, shown } = await open()
    chart.focus()

    await user.keyboard('{ArrowLeft}')
    expect(shown()).toEqual({
      Day: '10 Nov 2026',
      'Bike FTP': '250 W',
      'Holds from': '10 Nov 2026',
      Source: 'From Intervals.icu',
    })
    await user.keyboard('{ArrowLeft}')
    expect(shown()).toEqual({
      Day: '1 Sept 2026',
      'Bike FTP': '240 W',
      'Holds from': '1 Sept 2026',
      Source: 'Typed by hand',
    })
    expect(chart).toHaveAttribute(
      'aria-valuetext',
      '1 Sept 2026: 240 W, typed by hand',
    )

    await user.click(
      within(section).getByRole('button', { name: 'Back to today' }),
    )
    expect(shown().Day).toBe('1 Dec 2026, today')
  })

  it('draws a heart rate on its own axis, in beats per minute', async () => {
    const { section, choose, shown } = await open()
    await choose('Bike LTHR')

    const chart = within(section).getByRole('slider', {
      name: 'Value shown in the chart',
    })
    expect(chart.querySelector('path[data-series="Bike LTHR"]')).not.toBeNull()
    expect(chart.querySelectorAll('circle[data-mark]')).toHaveLength(1)
    expect(shown()).toEqual({
      Day: '1 Dec 2026, today',
      'Bike LTHR': '165 bpm',
      'Holds from': '10 Nov 2026',
      Source: 'Typed by hand',
    })
  })

  it('draws a pace with the faster value higher up, and its ticks as paces', async () => {
    const { section, choose, shown, ticks } = await open()
    await choose('Run threshold pace')

    expect(shown()).toEqual({
      Day: '1 Dec 2026, today',
      'Run threshold pace': '4:05/km',
      'Holds from': '17 Nov 2026',
      Source: 'Typed by hand',
    })
    // From the top down: the fastest first.
    expect(ticks()).toEqual([
      '4:05/km',
      '4:06/km',
      '4:07/km',
      '4:08/km',
      '4:09/km',
      '4:10/km',
      '4:11/km',
      '4:12/km',
    ])
    const [slower, faster] = [
      ...within(section)
        .getByRole('slider', { name: 'Value shown in the chart' })
        .querySelectorAll('circle[data-mark]'),
    ].map((dot) => Number(dot.getAttribute('cy')))
    expect(faster).toBeLessThan(slower!)
    expect(
      within(section).getByText(
        'A faster pace stands higher up, as a higher FTP does.',
      ),
    ).toBeInTheDocument()
  })

  it('writes the swim’s CSS per 100 m, on its ticks too', async () => {
    const { choose, shown, ticks } = await open()
    await choose('Swim CSS')

    expect(shown()['Swim CSS']).toBe('1:38.5/100 m')
    expect(ticks().every((tick) => tick?.endsWith('/100 m'))).toBe(true)
  })

  it('adds no point on today when the value in force starts today', async () => {
    const { shown, marks } = await open({
      [THRESHOLDS]: json(
        withFtp(value(262, '2026-12-01', 'estimated'), [
          value(250, '2026-11-10', 'imported'),
        ]),
      ),
    })

    expect(marks()).toHaveLength(2)
    expect(shown()).toEqual({
      Day: '1 Dec 2026',
      'Bike FTP': '262 W',
      'Holds from': '1 Dec 2026',
      Source: 'From our estimate',
    })
  })

  it('marks a value that repeats the number before it', async () => {
    const { chart, marks } = await open({
      [THRESHOLDS]: json(
        withFtp(value(250, '2026-11-10', 'imported'), [
          value(240, '2026-10-01', 'estimated'),
          value(240, '2026-09-01'),
        ]),
      ),
    })

    expect(marks()).toHaveLength(3)
    const [first, repeated] = marks().map((dot) => dot.getAttribute('cy'))
    expect(repeated).toBe(first)
    chart.focus()
    await userEvent.setup().keyboard('{ArrowLeft}{ArrowLeft}')
    expect(chart).toHaveAttribute(
      'aria-valuetext',
      '1 Oct 2026: 240 W, from our estimate',
    )
  })

  it('marks the confirmed values alone, not the point on today that carries the value in force there', async () => {
    const user = userEvent.setup()
    const { chart, marks } = await open({
      [THRESHOLDS]: json(
        withFtp(value(250, '2026-11-10', 'imported'), [
          value(240, '2026-10-01', 'estimated'),
          value(240, '2026-09-01'),
        ]),
      ),
    })
    const cx = (dot: Element) => Number(dot.getAttribute('cx'))
    const ownDot = () => chart.querySelector('circle:not([data-mark])')!

    // Three values confirmed, three marks; the line goes on to today.
    expect(marks()).toHaveLength(3)
    const line = chart.querySelector('path[data-series="Bike FTP"]')!
    const ends = [
      ...(line.getAttribute('d') ?? '').matchAll(/(-?[\d.]+),(-?[\d.]+)/g),
    ].map(([, x]) => Number(x))
    // Today is shown: its dot is its own, right of every mark, where the line ends.
    expect(cx(ownDot())).toBe(Math.max(...ends))
    for (const mark of marks()) {
      expect(cx(mark)).toBeLessThan(cx(ownDot()))
    }

    // A confirmed value shown: its own dot sits on its mark.
    chart.focus()
    await user.keyboard('{ArrowLeft}')
    expect(marks()).toHaveLength(3)
    expect(cx(ownDot())).toBe(cx(marks().at(-1)!))
  })

  it('gives every value as a table, newest first, with the day each was confirmed', async () => {
    const user = userEvent.setup()
    const { section } = await open()
    expect(within(section).queryByRole('table')).not.toBeInTheDocument()

    await user.click(
      within(section).getByRole('button', { name: 'Show as table' }),
    )

    const table = within(section).getByRole('table', {
      name: 'Bike FTP, each value confirmed',
    })
    const [head, ...rows] = within(table).getAllByRole('row')
    expect(
      within(head!)
        .getAllByRole('columnheader')
        .map((cell) => cell.textContent),
    ).toEqual(['Holds from', 'Value', 'Source', 'Confirmed on'])
    expect(
      rows.map((row) => [...row.children].map((cell) => cell.textContent)),
    ).toEqual([
      ['10 Nov 2026', '250 W', 'From Intervals.icu', '10 Nov 2026'],
      ['1 Sept 2026', '240 W', 'Typed by hand', '2 Sept 2026'],
    ])
  })

  it('says so, and where thresholds are set, when none is confirmed', async () => {
    backend({
      [THRESHOLDS]: json({
        ...thresholdsExample,
        thresholds: thresholdsExample.thresholds.map((one) => ({
          ...one,
          in_force: null,
          earlier: [],
        })),
      }),
    })

    renderApp('/statistics')

    const section = await screen.findByRole('region', {
      name: 'Thresholds over time',
    })
    expect(
      await within(section).findByText(/No threshold confirmed yet\./),
    ).toHaveTextContent(
      'No threshold confirmed yet. Thresholds are set on the Settings screen.',
    )
    expect(
      within(section).getByRole('link', { name: 'Settings screen' }),
    ).toHaveAttribute('href', '/settings#thresholds')
    expect(within(section).queryByRole('slider')).not.toBeInTheDocument()
  })

  it('says so before the first sync', async () => {
    backend({
      [THRESHOLDS]: json({
        today: null,
        thresholds: thresholdsExample.thresholds.map((one) => ({
          ...one,
          in_force: null,
          earlier: [],
        })),
      }),
    })

    renderApp('/statistics')

    const section = await screen.findByRole('region', {
      name: 'Thresholds over time',
    })
    expect(
      await within(section).findByText(/Nothing to show yet\./),
    ).toHaveTextContent(
      'Nothing to show yet. Import your history from Intervals.icu first, then set your thresholds on the Settings screen.',
    )
  })

  it('fails on its own, without taking the sections below with it', async () => {
    backend({
      [THRESHOLDS]: () =>
        Response.json({ detail: 'Internal Server Error' }, { status: 500 }),
      [HEALTH]: json({ status: 'ok' }),
    })

    renderApp('/statistics')

    const section = await screen.findByRole('region', {
      name: 'Thresholds over time',
    })
    expect(await within(section).findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
    expect(
      await within(
        await screen.findByRole('region', {
          name: 'Fitness, fatigue and form',
        }),
      ).findByRole('group', { name: 'Day shown' }),
    ).toBeInTheDocument()
  })

  it('fits a phone', async () => {
    onAPhone()
    vi.spyOn(HTMLDivElement.prototype, 'getBoundingClientRect').mockReturnValue(
      new DOMRect(0, 0, 300, 0),
    )

    const { chart, choose, shown } = await open()
    expect(chart).toHaveAttribute('width', '300')

    await choose('Swim CSS')
    expect(shown()['Swim CSS']).toBe('1:38.5/100 m')
  })
})
