import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { FlaggedStretch, Recording } from '../../api/types'
import { loggedIn, stubBackend } from '../../test/backend'
import { coachOffRoutes } from '../../test/coach'
import {
  activityExample,
  activityRecordingExample,
  activityRunExample,
} from '../../test/examples'
import { comesBefore, figures } from '../../test/read'
import {
  noRecording,
  recordingRead,
  recordingRoute,
} from '../../test/recording'
import { renderApp } from '../../test/render'
import { onAPhone } from '../../test/viewport'

/** What was recorded, on the page of an activity (spec 4.1). Every number is made up. */

const ID = activityExample.id
const READ = recordingRead(ID)

type Routes = Parameters<typeof stubBackend>[0]

function open(routes: Routes, activity = activityExample) {
  const calls = stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    ...coachOffRoutes,
    [`GET /api/v1/activities/${activity.id}`]: () => Response.json(activity),
    ...routes,
  })
  renderApp(`/calendar/activity/${activity.id}`)
  return calls
}

const openWith = (recording: Recording, activity = activityExample) =>
  open(recordingRoute(activity.id, recording), activity)

const section = () => screen.findByRole('region', { name: 'Recording' })
const slider = () =>
  screen.findByRole('slider', { name: 'Moment shown in the charts' })
/** The numbers of the moment shown, by the clock over them. */
const moment = (time: string) =>
  screen.getByRole('group', { name: `At ${time}` })

/** The captions of the charts, from the top. */
const captions = (within_: HTMLElement) =>
  [...within_.querySelectorAll('figcaption')].map((one) => one.textContent)
const pictures = (within_: HTMLElement) => [
  ...within_.querySelectorAll('figure svg'),
]

const POINTS_NOTE = /^Each point of the charts stands for/
const HATCHED = 'Hatched stretches are flagged in the recording, listed below.'

const SPIKE: FlaggedStretch = {
  kind: 'power_spike',
  start_seconds: 6,
  end_seconds: 7,
  left_out_of: ['power_curve'],
}

/** A ride whose points stand for five seconds each, the third in a pause. */
const RIDE: Recording = {
  ...noRecording,
  state: 'drawn',
  sentence: null,
  point_seconds: 5,
  seconds: [0, 5, 10, 15],
  distance_m: [40, 80, null, 1120],
  power: {
    mean: [200, 210, null, 1250],
    highest: [230, 260, null, 1310],
    axis_highest: 1310,
  },
  heart_rate: {
    mean: [120, 124, null, 131],
    highest: [122, 126, null, 133],
  },
  altitude: [742, 744, null, 1050],
}

const RUN: Recording = {
  ...noRecording,
  state: 'drawn',
  sentence: null,
  point_seconds: 5,
  seconds: [0, 5, 10],
  distance_m: [15, 31, 31],
  heart_rate: { mean: [130, 132, 133], highest: [131, 133, 134] },
  pace: {
    mean: [305, 298, null],
    fastest: [290, 281, null],
    axis_slowest: 604,
  },
}

describe('a recording that is drawn', () => {
  it('shows the first moment as text, over charts with one slider', async () => {
    const calls = openWith(activityRecordingExample)

    expect(await slider()).toBeInTheDocument()
    const recording = await section()
    expect(figures(moment('0:00:00'))).toEqual({
      Power: '182 W',
      'Heart rate': '118 bpm',
      Altitude: '742 m',
      Distance: '0.0 km',
    })
    expect(captions(recording)).toEqual([
      'Power (W)',
      'Heart rate (bpm)',
      'Altitude (m)',
    ])
    expect(screen.getAllByRole('slider')).toHaveLength(1)
    const [first, ...others] = pictures(recording)
    expect(first).toBe(await slider())
    expect(others).toHaveLength(2)
    for (const one of others) {
      expect(one).toHaveAttribute('aria-hidden', 'true')
    }
    expect(
      calls.filter((one) => one.path === `/api/v1/activities/${ID}/recording`),
    ).toHaveLength(1)
  })

  it('stands after what it was planned as and before what a check flagged', async () => {
    open(recordingRoute(ID, { ...RIDE, flags: [SPIKE] }), {
      ...activityExample,
      flags: [SPIKE],
    })

    const recording = await section()
    const region = (name: string) => screen.getByRole('region', { name })
    expect(comesBefore(region('Planned as'), recording)).toBe(true)
    expect(comesBefore(recording, region('Flagged in the recording'))).toBe(
      true,
    )
  })

  it('follows the arrow keys, in the numbers and in what is read out', async () => {
    const user = userEvent.setup()
    openWith(RIDE)
    const chart = await slider()
    expect(chart).toHaveAttribute(
      'aria-valuetext',
      'At 0:00:00: power 200 W, highest 230 W; heart rate 120 bpm, highest 122 bpm; altitude 742 m; distance 0.0 km',
    )

    chart.focus()
    await user.keyboard('{ArrowRight}')

    expect(figures(moment('0:00:05'))).toEqual({
      Power: '210 W highest 260 W',
      'Heart rate': '124 bpm highest 126 bpm',
      Altitude: '744 m',
      Distance: '0.1 km',
    })
    expect(chart).toHaveAttribute(
      'aria-valuetext',
      'At 0:00:05: power 210 W, highest 260 W; heart rate 124 bpm, highest 126 bpm; altitude 744 m; distance 0.1 km',
    )

    await user.keyboard('{ArrowRight}')

    // In a pause: marked on the screen, in words for a screen reader.
    const pause = figures(moment('0:00:10'))
    expect(Object.values(pause).map((one) => one.trim())).toEqual([
      '–',
      '–',
      '–',
      '–',
    ])
    expect(chart).toHaveAttribute(
      'aria-valuetext',
      'At 0:00:10: power no reading; heart rate no reading; altitude no reading; distance no reading',
    )
  })

  it("draws a run's pace in the place of power", async () => {
    openWith(RUN, activityRunExample)

    await slider()
    const recording = await section()
    expect(captions(recording)).toEqual(['Pace (min/km)', 'Heart rate (bpm)'])
    expect(figures(moment('0:00:00'))).toEqual({
      Pace: '5:05/km fastest 4:50/km',
      'Heart rate': '130 bpm highest 131 bpm',
      Distance: '0.0 km',
    })
    expect(
      within(recording).getByText(
        'Each point of the charts stands for 5 seconds: its average, and as the fainter line the fastest pace and the highest heart rate.',
      ),
    ).toBeInTheDocument()
  })

  it('says only the fastest of a run with no heart rate', async () => {
    openWith({ ...RUN, heart_rate: null }, activityRunExample)

    expect(await screen.findByText(POINTS_NOTE)).toHaveTextContent(
      'Each point of the charts stands for 5 seconds: its average, and the fastest as the fainter line.',
    )
  })

  it('writes a pace axis in steps of a clock, not flattened by a stop', async () => {
    openWith(
      {
        ...RUN,
        pace: {
          mean: [300, 1500, 360],
          fastest: [290, 600, 340],
          axis_slowest: 495,
        },
      },
      activityRunExample,
    )

    await slider()
    const [pace] = pictures(await section())
    // From 290 to the end, 495: 205 seconds, so whole minutes, from 240 up.
    expect(
      [...pace!.querySelectorAll('text:not([data-axis])')].map(
        (one) => one.textContent,
      ),
    ).toEqual(['4:00', '5:00', '6:00', '7:00', '8:00'])
  })

  it('writes the pace axis of an even run every 15 seconds', async () => {
    openWith(RUN, activityRunExample)

    await slider()
    const [pace] = pictures(await section())
    // From 281 to 305 is 24 seconds: from 270 = 18 x 15 to 315 = 21 x 15.
    expect(
      [...pace!.querySelectorAll('text:not([data-axis])')].map(
        (one) => one.textContent,
      ),
    ).toEqual(['4:30', '4:45', '5:00', '5:15'])
  })

  it('draws the heart rate alone of a swim', async () => {
    openWith(
      { ...RUN, pace: null, distance_m: null },
      { ...activityExample, sport: 'swim', type: 'Swim' },
    )

    await slider()
    const recording = await section()
    expect(captions(recording)).toEqual(['Heart rate (bpm)'])
    expect(figures(moment('0:00:00'))).toEqual({
      'Heart rate': '130 bpm highest 131 bpm',
    })
  })

  it('writes the values along each chart without their unit, all charts on one left edge', async () => {
    openWith(RIDE)

    await slider()
    const [power, , altitude] = pictures(await section())
    const ticks = (chart: Element) =>
      [...chart.querySelectorAll('text:not([data-axis])')].map(
        (one) => one.textContent,
      )
    expect(ticks(power!)).toContain('1,000')
    expect(ticks(altitude!)).toContain('1,000')
    const edges = pictures(await section()).map((chart) =>
      chart.querySelector('text')!.getAttribute('x'),
    )
    expect(new Set(edges).size).toBe(1)
  })

  it('says nothing of a highest where a point stands for one second', async () => {
    openWith(activityRecordingExample)

    await slider()
    const recording = await section()
    expect(within(recording).queryByText(/highest/)).toBeNull()
    expect(within(recording).queryByText(POINTS_NOTE)).toBeNull()
    expect(
      within(recording).getByText(
        'A break in a line is a pause or a stretch with no reading.',
      ),
    ).toBeInTheDocument()
  })

  it('says how many seconds a point stands for, as the server says', async () => {
    openWith({ ...RIDE, point_seconds: 11 })

    expect(
      await screen.findByText(
        'Each point of the charts stands for 11 seconds: its average, and the highest as the fainter line.',
      ),
    ).toBeInTheDocument()
  })

  it('marks a flagged stretch on every chart, and says what the mark is', async () => {
    openWith({ ...RIDE, flags: [SPIKE] })

    expect(await screen.findByText(HATCHED)).toBeInTheDocument()
    const charts = pictures(await section())
    expect(charts).toHaveLength(3)
    for (const chart of charts) {
      expect(chart.querySelectorAll('rect[data-stretch]')).toHaveLength(1)
    }
  })

  it('marks nothing where nothing was flagged', async () => {
    openWith(RIDE)

    await slider()
    const recording = await section()
    expect(recording.querySelector('rect[data-stretch]')).toBeNull()
    expect(within(recording).queryByText(HATCHED)).toBeNull()
  })

  it('gives every point as a table, when asked', async () => {
    const user = userEvent.setup()
    openWith(RIDE)
    const show = await screen.findByRole('button', { name: 'Show as table' })
    expect(show).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByRole('table')).toBeNull()

    await user.click(show)

    const table = screen.getByRole('table', {
      name: 'The recording, point by point',
    })
    const rows = within(table)
      .getAllByRole('row')
      .map((row) => [...row.children].map((cell) => cell.textContent))
    expect(rows).toEqual([
      [
        'Time',
        'Power',
        'Highest power',
        'Heart rate',
        'Highest heart rate',
        'Altitude',
        'Distance',
      ],
      ['0:00:00', '200 W', '230 W', '120 bpm', '122 bpm', '742 m', '0.0 km'],
      ['0:00:05', '210 W', '260 W', '124 bpm', '126 bpm', '744 m', '0.1 km'],
      ['0:00:10', '–', '–', '–', '–', '–', '–'],
      [
        '0:00:15',
        '1,250 W',
        '1,310 W',
        '131 bpm',
        '133 bpm',
        '1,050 m',
        '1.1 km',
      ],
    ])

    const hide = screen.getByRole('button', { name: 'Hide the table' })
    expect(hide).toHaveAttribute('aria-expanded', 'true')
    expect(document.getElementById(hide.getAttribute('aria-controls')!)).toBe(
      table.parentElement,
    )
    await user.click(hide)

    expect(screen.queryByRole('table')).toBeNull()
  })

  it('heads the fastest paces of a run in the table', async () => {
    const user = userEvent.setup()
    openWith({ ...RUN, distance_m: null }, activityRunExample)

    await user.click(
      await screen.findByRole('button', { name: 'Show as table' }),
    )

    expect(
      screen.getAllByRole('columnheader').map((one) => one.textContent),
    ).toEqual([
      'Time',
      'Pace',
      'Fastest pace',
      'Heart rate',
      'Highest heart rate',
    ])
  })

  it('draws the same charts on a phone, lower', async () => {
    onAPhone()
    openWith(RIDE)

    await slider()
    const charts = pictures(await section())
    expect(charts.map((one) => one.getAttribute('height'))).toEqual([
      '130',
      '130',
      '130',
    ])
  })
})

describe('a recording that is not drawn', () => {
  it.each<[Recording['state'], string]>([
    ['not_fetched', "The activity's recording is not fetched yet."],
    ['refused', "Intervals.icu did not give this activity's recording."],
    ['none', 'This activity has no recording.'],
  ])('says why when it is %s, and draws nothing', async (state, sentence) => {
    openWith({ ...noRecording, state, sentence })

    expect(await screen.findByText(sentence)).toBeInTheDocument()
    const recording = await section()
    expect(recording.children).toHaveLength(2)
    expect(recording.querySelector('svg')).toBeNull()
    expect(within(recording).queryByRole('button')).toBeNull()
  })
})

describe('the numbers of the page', () => {
  const pageNumbers = () => screen.findByRole('group', { name: 'Numbers' })

  it('do not wait for the recording', async () => {
    open({ [READ]: () => new Promise<Response>(() => {}) })

    expect(figures(await pageNumbers())).toHaveProperty('Moving time', '1 h')
    expect(within(await section()).getByRole('status')).toHaveTextContent(
      'Loading…',
    )
    expect(screen.queryByRole('slider')).toBeNull()
  })

  it('stay when the recording cannot be read, which can be tried again', async () => {
    const user = userEvent.setup()
    let failing = true
    open({
      'GET /health': () => Response.json({ status: 'ok' }),
      [READ]: () =>
        failing
          ? new Response(null, { status: 500 })
          : Response.json(activityRecordingExample),
    })

    const recording = await section()
    expect(await within(recording).findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
    expect(figures(await pageNumbers())).toHaveProperty('Moving time', '1 h')
    expect(
      screen.getByRole('heading', { level: 1, name: activityExample.name! }),
    ).toBeInTheDocument()

    failing = false
    await user.click(
      within(recording).getByRole('button', { name: 'Try again' }),
    )

    expect(await slider()).toBeInTheDocument()
    await waitFor(() => expect(screen.queryByRole('alert')).toBeNull())
  })
})
