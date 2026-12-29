import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type {
  ClimbRow,
  FlaggedStretch,
  Recording,
  RecordingWork,
  RepeatRow,
} from '../../api/types'
import { besideAnActivity } from '../../test/activityPage'
import { loggedIn, stubBackend } from '../../test/backend'
import { coachOffRoutes } from '../../test/coach'
import {
  activityExample,
  activityRecordingExample,
  activityRunExample,
} from '../../test/examples'
import { comesBefore, figures } from '../../test/read'
import { noRecording, recordingRead } from '../../test/recording'
import { renderApp } from '../../test/render'
import { steadyRoute } from '../../test/steady'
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
    ...steadyRoute(activity.id),
    ...routes,
  })
  renderApp(`/calendar/activity/${activity.id}`)
  return calls
}

const openWith = (recording: Recording, activity = activityExample) =>
  open(besideAnActivity(activity.id, recording), activity)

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
      Gradient: '0%',
      Distance: '0.0 km',
    })
    expect(captions(recording)).toEqual([
      'Power (W)',
      'Heart rate (bpm)',
      'Altitude (m)',
      'Altitude profile (m)',
    ])
    expect(screen.getAllByRole('slider')).toHaveLength(1)
    const [first, ...others] = pictures(recording)
    expect(first).toBe(await slider())
    expect(others).toHaveLength(3)
    for (const one of others) {
      expect(one).toHaveAttribute('aria-hidden', 'true')
    }
    expect(
      calls.filter((one) => one.path === `/api/v1/activities/${ID}/recording`),
    ).toHaveLength(1)
  })

  it('stands after what it was planned as and before what a check flagged', async () => {
    open(besideAnActivity(ID, { ...RIDE, flags: [SPIKE] }), {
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

/**
 * The planned work on the recording. The numbers do not add up, on purpose: a
 * rise that is not the difference of the heart rates shown and a verdict that
 * is not the held value's show that the screen works nothing out.
 */

const REPEAT: RepeatRow = {
  block: 1,
  number: 1,
  of: 2,
  seconds: 480,
  low: 250,
  high: 265,
  found: true,
  starts_at: 0,
  ends_at: 5,
  held: 258,
  verdict: 'in',
  hr_end: 158,
  hr_rise: null,
  flagged: false,
}

const NOT_FOUND: RepeatRow = {
  ...REPEAT,
  found: false,
  starts_at: null,
  ends_at: null,
  held: null,
  verdict: null,
  hr_end: null,
}

const WORK: RecordingWork = {
  session_id: '019ab2c0-0000-7000-8000-000000000101',
  channel: 'power',
  unmeasured: null,
  pace_read: null,
  repeats: [REPEAT],
  hr_end_seconds: 30,
  hr_rise_min_seconds: 240,
}

const worked = (repeats: RepeatRow[], more: Partial<RecordingWork> = {}) => ({
  ...WORK,
  repeats,
  ...more,
})

const BOXES =
  'The shaded boxes are the planned work: each as tall as its target range, placed where the work was done.'
const AT_END =
  'Heart rate at the end is the average of the last 30 seconds of each repeat.'
const RISE =
  'The rise in heart rate since the first repeat is given for repeats of 4 min or longer.'
const FLAGGED_REPEAT =
  'Flagged: a check does not trust part of that repeat. Its numbers are as recorded.'

/** How many boxes each chart has, from the top. */
const boxes = async () =>
  pictures(await section()).map(
    (chart) => chart.querySelectorAll('rect[data-box]').length,
  )

const repeatsTable = () => screen.findByRole('table', { name: 'Repeats' })
const HEADS = [
  'Repeat',
  'Held',
  'Heart rate since the first',
  'Heart rate at the end',
  'Target',
  'Start and end',
]
const cellsOf = (table: HTMLElement) =>
  within(table)
    .getAllByRole('row')
    .map((row) => [...row.children].map((cell) => cell.textContent))

describe('the planned work behind the charts', () => {
  it('stands on the power alone, one box a repeat with a place on the clock', async () => {
    openWith({
      ...RIDE,
      work: worked([
        REPEAT,
        { ...REPEAT, number: 2, starts_at: null, ends_at: null },
        NOT_FOUND,
        { ...REPEAT, starts_at: 10, ends_at: 15 },
      ]),
    })

    await slider()
    expect(await boxes()).toEqual([2, 0, 0])
    expect(screen.getByText(BOXES)).toBeInTheDocument()
  })

  it('is clipped at the slow end of a pace', async () => {
    openWith(
      {
        ...RUN,
        work: worked(
          [
            { ...REPEAT, low: 290, high: 300 },
            { ...REPEAT, low: 590, high: 700, starts_at: 5, ends_at: 10 },
          ],
          { channel: 'pace' },
        ),
      },
      activityRunExample,
    )

    await slider()
    expect(await boxes()).toEqual([2, 0])
    const [pace] = pictures(await section())
    const [fast, slow] = [...pace!.querySelectorAll('rect[data-box]')].map(
      (box) => {
        const top = Number(box.getAttribute('y'))
        return { top, bottom: top + Number(box.getAttribute('height')) }
      },
    )
    // Slower is lower, and nothing goes below the plot, 28 pixels from the foot.
    expect(fast!.bottom).toBeLessThan(slow!.top)
    expect(slow!.bottom).toBeCloseTo(Number(pace!.getAttribute('height')) - 28)
  })

  it('stands on the heart rate when that is what the work is read on', async () => {
    openWith({
      ...RIDE,
      work: worked([{ ...REPEAT, low: 120, high: 130 }], {
        channel: 'heart_rate',
      }),
    })

    await slider()
    expect(await boxes()).toEqual([0, 1, 0])
  })

  it('is not there, nor its note, when no repeat was found', async () => {
    openWith({ ...RIDE, work: worked([NOT_FOUND]) })

    await repeatsTable()
    expect(await boxes()).toEqual([0, 0, 0])
    expect(screen.queryByText(BOXES)).toBeNull()
  })

  it('changes nothing of the moment shown', async () => {
    openWith({ ...RIDE, work: WORK })

    expect(await slider()).toHaveAttribute(
      'aria-valuetext',
      'At 0:00:00: power 200 W, highest 230 W; heart rate 120 bpm, highest 122 bpm; altitude 742 m; distance 0.0 km',
    )
  })
})

describe('the repeats', () => {
  it('are a table, the finding before the detail, every number and verdict as sent', async () => {
    openWith({
      ...RIDE,
      work: worked([
        { ...REPEAT, of: 5, starts_at: 720, ends_at: 1200 },
        // Inside its range by the numbers, below it by the server.
        { ...REPEAT, number: 2, of: 5, verdict: 'below', hr_rise: 5 },
        {
          ...REPEAT,
          number: 3,
          of: 5,
          held: 1204,
          verdict: 'above',
          hr_rise: 0,
        },
        { ...REPEAT, number: 4, of: 5, hr_rise: -2, flagged: true },
        { ...NOT_FOUND, number: 5, of: 5 },
      ]),
    })

    const table = await repeatsTable()
    expect(
      within(table)
        .getAllByRole('columnheader')
        .map((one) => one.textContent),
    ).toEqual(HEADS)
    expect(
      within(table)
        .getAllByRole('rowheader')
        .map((one) => one.textContent),
    ).toEqual(['1 of 5', '2 of 5', '3 of 5', '4 of 5 Flagged', '5 of 5'])
    expect(cellsOf(table)).toEqual([
      HEADS,
      ['1 of 5', '258 W', '—', '158 bpm', '250–265 W', '0:12:00–0:20:00'],
      [
        '2 of 5',
        '258 W Below the range',
        '+5 bpm',
        '158 bpm',
        '250–265 W',
        '0:00:00–0:00:05',
      ],
      [
        '3 of 5',
        '1,204 W Above the range',
        '0 bpm',
        '158 bpm',
        '250–265 W',
        '0:00:00–0:00:05',
      ],
      [
        '4 of 5 Flagged',
        '258 W',
        '\u22122 bpm',
        '158 bpm',
        '250–265 W',
        '0:00:00–0:00:05',
      ],
      ['5 of 5', 'Not found on the recording.', '250–265 W', '—'],
    ])
    // The dash is a word to a screen reader.
    expect(within(table).getAllByRole('img', { name: 'none' })).toHaveLength(2)
    expect(
      screen.getByRole('heading', { level: 3, name: 'Repeats' }),
    ).toBeInTheDocument()
    expect(screen.getByText(FLAGGED_REPEAT)).toBeInTheDocument()
    expect(screen.getByText(AT_END)).toBeInTheDocument()
    expect(screen.queryByText(RISE)).toBeNull()
  })

  it('say their block when there are more than one, and Work outside one', async () => {
    openWith({
      ...RIDE,
      work: worked([
        { ...REPEAT, block: null, number: null, of: null },
        REPEAT,
        { ...REPEAT, block: 2, number: 1, of: 4 },
      ]),
    })

    expect(
      within(await repeatsTable())
        .getAllByRole('rowheader')
        .map((one) => one.textContent),
    ).toEqual(['Work', 'Block 1, repeat 1 of 2', 'Block 2, repeat 1 of 4'])
  })

  it('of a run are paces, with the sentence of the pace they were read by', async () => {
    const sentence = 'Read by the pace as recorded.'
    openWith(
      {
        ...RUN,
        work: worked([{ ...REPEAT, low: 234, high: 245, held: 240 }], {
          channel: 'pace',
          pace_read: { case: 'recorded', sentence },
        }),
      },
      activityRunExample,
    )

    expect(cellsOf(await repeatsTable())[1]).toEqual([
      '1 of 2',
      '4:00/km',
      '—',
      '158 bpm',
      '3:54–4:05/km',
      '0:00:00–0:00:05',
    ])
    expect(screen.getByText(sentence)).toBeInTheDocument()
  })

  it('against a heart rate are beats, and say what had no reading', async () => {
    openWith({
      ...RIDE,
      work: worked(
        [
          {
            ...REPEAT,
            low: 150,
            high: 160,
            held: null,
            verdict: null,
            hr_end: null,
          },
        ],
        { channel: 'heart_rate' },
      ),
    })

    expect(cellsOf(await repeatsTable())[1]).toEqual([
      '1 of 2',
      'no reading',
      '—',
      'no reading',
      '150–160 bpm',
      '0:00:00–0:00:05',
    ])
    expect(screen.queryByText(AT_END)).toBeNull()
    expect(screen.queryByText(FLAGGED_REPEAT)).toBeNull()
  })

  it("say how long a repeat needs a rise, and what its end is, in the server's seconds", async () => {
    openWith({
      ...RIDE,
      work: worked([{ ...REPEAT, seconds: 299 }], {
        hr_end_seconds: 20,
        hr_rise_min_seconds: 300,
      }),
    })

    expect(
      await screen.findByText(
        'The rise in heart rate since the first repeat is given for repeats of 5 min or longer.',
      ),
    ).toBeInTheDocument()
    expect(
      screen.getByText(
        'Heart rate at the end is the average of the last 20 seconds of each repeat.',
      ),
    ).toBeInTheDocument()
  })

  it('say nothing of a rise for a short work step outside a block', async () => {
    openWith({
      ...RIDE,
      work: worked([
        { ...REPEAT, block: null, number: null, of: null, seconds: 60 },
      ]),
    })

    await repeatsTable()
    expect(screen.queryByText(RISE)).toBeNull()
  })

  it('say why when the work was not measured, with no table and no box', async () => {
    openWith({
      ...RIDE,
      work: worked([], {
        channel: null,
        unmeasured: {
          case: 'two_anchors',
          sentence: 'Work with two kinds of target is not measured.',
        },
      }),
    })

    expect(
      await screen.findByText(
        'Not measured. Work with two kinds of target is not measured.',
      ),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('heading', { level: 3, name: 'Repeats' }),
    ).toBeInTheDocument()
    expect(screen.queryByRole('table')).toBeNull()
    expect(await boxes()).toEqual([0, 0, 0])
    expect(screen.queryByText(AT_END)).toBeNull()
  })

  it('are not spoken of on an activity that carried out no key session', async () => {
    openWith(RIDE)

    await slider()
    expect(screen.queryByRole('heading', { name: 'Repeats' })).toBeNull()
    expect(await boxes()).toEqual([0, 0, 0])
    expect(screen.queryByText(BOXES)).toBeNull()
  })
})

/**
 * The climbs of the road. Their numbers do not add up either, on purpose: a
 * time that is not the end less the start, and a gradient and a gain per hour
 * that are not of the other numbers, show that the screen works nothing out.
 */

const CLIMB: ClimbRow = {
  starts_at: 0,
  ends_at: 5,
  seconds: 1500,
  length_m: 2140,
  gain_m: 118,
  start_distance_m: 40,
  end_distance_m: 80,
  gradient_percent: 5.6,
  climb_rate_m_per_h: 934,
  from_altitude_m: 742,
  to_altitude_m: 860,
  heart_rate: 156,
  power: 248,
  pace: null,
  flagged: false,
}

const climbing = (climbs: ClimbRow[]) => ({
  climbs,
  min_length_m: 500,
  min_gradient_percent: 3,
})

const CLIMB_HEADS = [
  'Climb',
  'Start and end',
  'Length',
  'Height gained',
  'Gradient',
  'Time',
  'Height gained per hour',
  'Heart rate',
]
const CLIMB_BOXES =
  'On the altitude charts, the shaded boxes are the climbs: each from its start to its top, as tall as the height gained.'
const RULE = 'A climb here is 500 m or longer at an average of 3% or steeper.'
const ON_THE_CLOCK =
  "The time is on the recording's clock, so a pause on the way up counts."
const FLAGGED_CLIMB =
  'Flagged: a check does not trust part of that climb. Its numbers are as recorded.'

const climbsTable = () => screen.findByRole('table', { name: 'Climbs' })

describe('the climbs', () => {
  it('of a ride are a table, with their power, every number as sent', async () => {
    openWith({
      ...RIDE,
      climbs: climbing([
        { ...CLIMB, starts_at: 720, ends_at: 2220 },
        {
          ...CLIMB,
          starts_at: 3605,
          ends_at: 3850,
          seconds: 245,
          length_m: 850,
          gain_m: 1204,
          gradient_percent: 5,
          climb_rate_m_per_h: 1050,
          power: null,
        },
      ]),
    })

    expect(cellsOf(await climbsTable())).toEqual([
      [...CLIMB_HEADS, 'Power'],
      [
        '1',
        '0:12:00–0:37:00',
        '2.1 km',
        '118 m',
        '5.6%',
        '25 min',
        '934 m/h',
        '156 bpm',
        '248 W',
      ],
      [
        '2',
        '1:00:05–1:04:10',
        '850 m',
        '1,204 m',
        '5.0%',
        '4 min 5 s',
        '1,050 m/h',
        '156 bpm',
        'no reading',
      ],
    ])
    expect(
      screen.getByRole('heading', { level: 3, name: 'Climbs' }),
    ).toBeInTheDocument()
    expect(
      comesBefore(
        screen.getByText(
          'Averages over the climb: gradient, heart rate and power.',
        ),
        screen.getByText(RULE),
      ),
    ).toBe(true)
    expect(screen.getByText(ON_THE_CLOCK)).toBeInTheDocument()
    expect(screen.queryByText(FLAGGED_CLIMB)).toBeNull()
  })

  it('of a run have a pace, and no column of power', async () => {
    openWith(
      {
        ...RUN,
        climbs: climbing([{ ...CLIMB, power: null, pace: 352 }]),
      },
      activityRunExample,
    )

    const [heads, row] = cellsOf(await climbsTable())
    expect(heads).toEqual([...CLIMB_HEADS, 'Pace'])
    expect(row!.slice(-2)).toEqual(['156 bpm', '5:52/km'])
    expect(
      screen.getByText(
        'Averages over the climb: gradient, heart rate and pace.',
      ),
    ).toBeInTheDocument()
  })

  it('have neither column where no climb has a power or a pace', async () => {
    openWith({ ...RIDE, climbs: climbing([{ ...CLIMB, power: null }]) })

    expect(cellsOf(await climbsTable())[0]).toEqual(CLIMB_HEADS)
    expect(
      screen.getByText('Averages over the climb: gradient and heart rate.'),
    ).toBeInTheDocument()
  })

  it('have the same columns on a phone', async () => {
    onAPhone()
    openWith({ ...RIDE, climbs: climbing([CLIMB]) })

    expect(cellsOf(await climbsTable())[0]).toEqual([...CLIMB_HEADS, 'Power'])
  })

  it("say there is none in the server's two numbers, with no table and no box", async () => {
    openWith({
      ...RIDE,
      climbs: { climbs: [], min_length_m: 1200, min_gradient_percent: 4 },
    })

    expect(
      await screen.findByText(
        'No climb here of 1.2 km or longer at an average of 4% or steeper.',
      ),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('heading', { level: 3, name: 'Climbs' }),
    ).toBeInTheDocument()
    expect(screen.queryByRole('table')).toBeNull()
    expect(screen.queryByText(ON_THE_CLOCK)).toBeNull()
    expect(await boxes()).toEqual([0, 0, 0])
    expect(screen.queryByText(CLIMB_BOXES)).toBeNull()
  })

  it('are not spoken of where they were not looked for', async () => {
    openWith(RIDE)

    await slider()
    expect(within(await section()).queryByText(/climb/i)).toBeNull()
    expect(await boxes()).toEqual([0, 0, 0])
  })

  it('say which one a check does not trust', async () => {
    openWith({
      ...RIDE,
      climbs: climbing([CLIMB, { ...CLIMB, flagged: true }]),
    })

    expect(
      within(await climbsTable())
        .getAllByRole('rowheader')
        .map((one) => one.textContent),
    ).toEqual(['1', '2 Flagged'])
    expect(screen.getByText(FLAGGED_CLIMB)).toBeInTheDocument()
  })

  it('say when no heart rate was read', async () => {
    openWith({ ...RIDE, climbs: climbing([{ ...CLIMB, heart_rate: null }]) })

    expect(cellsOf(await climbsTable())[1]!.slice(-2)).toEqual([
      'no reading',
      '248 W',
    ])
  })

  it('stand after the repeats', async () => {
    openWith({ ...RIDE, work: WORK, climbs: climbing([CLIMB]) })

    expect(comesBefore(await repeatsTable(), await climbsTable())).toBe(true)
  })
})

describe('the climbs behind the altitude', () => {
  it('stand on that chart alone, a box each, with a note', async () => {
    openWith({
      ...RIDE,
      climbs: climbing([CLIMB, { ...CLIMB, starts_at: 10, ends_at: 15 }]),
    })

    await slider()
    expect(await boxes()).toEqual([0, 0, 2])
    expect(screen.getByText(CLIMB_BOXES)).toBeInTheDocument()
    expect(screen.queryByText(BOXES)).toBeNull()
  })

  it('reach from the start to the top, in time and in height', async () => {
    openWith({
      ...RIDE,
      climbs: climbing([
        { ...CLIMB, from_altitude_m: 742, to_altitude_m: 800 },
        {
          ...CLIMB,
          starts_at: 5,
          ends_at: 10,
          from_altitude_m: 800,
          to_altitude_m: 1050,
        },
      ]),
    })

    await slider()
    const [low, high] = [
      ...pictures(await section())[2]!.querySelectorAll('rect[data-box]'),
    ].map((box) => {
      const [x, y, width, height] = ['x', 'y', 'width', 'height'].map((name) =>
        Number(box.getAttribute(name)),
      )
      return { left: x!, right: x! + width!, top: y!, bottom: y! + height! }
    })
    // One ends where and at the height the next begins; higher is further up.
    expect(high!.left).toBeCloseTo(low!.right)
    expect(high!.bottom).toBeCloseTo(low!.top)
    expect(high!.bottom - high!.top).toBeGreaterThan(low!.bottom - low!.top)
  })

  it('leave the planned work on its own chart, each with its note', async () => {
    openWith({ ...RIDE, work: WORK, climbs: climbing([CLIMB, CLIMB]) })

    await slider()
    expect(await boxes()).toEqual([1, 0, 2])
    expect(screen.getByText(BOXES)).toBeInTheDocument()
    expect(screen.getByText(CLIMB_BOXES)).toBeInTheDocument()
  })

  it('say nothing of boxes where there is no altitude to draw them on', async () => {
    openWith({ ...RIDE, altitude: null, climbs: climbing([CLIMB]) })

    await climbsTable()
    expect(await boxes()).toEqual([0, 0])
    expect(screen.queryByText(CLIMB_BOXES)).toBeNull()
  })
})

describe('the altitude over the road', () => {
  /** The ride with the road's gradient, over a window that is not the one in use. */
  const HILLY: Recording = {
    ...RIDE,
    gradient_percent: [0, 4, null, -3],
    gradient_window_m: 120,
  }
  const PROFILE_NOTE =
    'The altitude profile runs over distance, so the line is steeper where the road is steeper. The altitude chart above it runs over time.'
  const GRADIENT_NOTE =
    'The gradient at a point is read over a stretch of 120 m of road with the point in its middle.'

  /** Where the point shown stands on a chart, by its dot; null without one. */
  const dotOn = (chart: Element) => chart.querySelector('circle:last-of-type')

  it('is one more chart after the altitude, by the metres of the road', async () => {
    openWith({ ...HILLY, flags: [SPIKE] })

    await slider()
    const recording = await section()
    expect(captions(recording)).toEqual([
      'Power (W)',
      'Heart rate (bpm)',
      'Altitude (m)',
      'Altitude profile (m)',
    ])
    const [, , clock, road] = pictures(recording)
    const bottom = (chart: Element) =>
      [...chart.querySelectorAll('[data-axis="bottom"]')].map(
        (one) => one.textContent,
      )
    expect(bottom(clock!)).toEqual(['0:00:00', '0:00:10'])
    expect(bottom(road!)).toEqual([
      '0.2 km',
      '0.4 km',
      '0.6 km',
      '0.8 km',
      '1 km',
    ])
    // The same line in the same color, and nothing hatched on it.
    const lineOf = (chart: Element) => chart.querySelector('path[data-series]')!
    expect(lineOf(road!).getAttribute('stroke')).toBe(
      lineOf(clock!).getAttribute('stroke'),
    )
    expect(clock!.querySelectorAll('rect[data-stretch]')).toHaveLength(1)
    expect(road!.querySelector('rect[data-stretch]')).toBeNull()
    expect(road).toHaveAttribute('aria-hidden', 'true')
    expect(screen.getByText(PROFILE_NOTE)).toBeInTheDocument()
    expect(screen.getByText(GRADIENT_NOTE)).toBeInTheDocument()
  })

  it('is not there without a gradient, nor is anything said of it', async () => {
    openWith(RIDE)

    await slider()
    expect(pictures(await section())).toHaveLength(3)
    expect(within(await section()).queryByText(/profile|gradient/i)).toBeNull()
  })

  it('gives the gradient of the moment, and says when it has none', async () => {
    const user = userEvent.setup()
    openWith(HILLY)
    const chart = await slider()

    chart.focus()
    await user.keyboard('{ArrowRight}')
    expect(figures(moment('0:00:05'))).toHaveProperty('Gradient', '4%')
    expect(chart).toHaveAttribute(
      'aria-valuetext',
      'At 0:00:05: power 210 W, highest 260 W; heart rate 124 bpm, highest 126 bpm; altitude 744 m; gradient 4%; distance 0.1 km',
    )

    await user.keyboard('{ArrowRight}')
    expect(figures(moment('0:00:10'))).toHaveProperty('Gradient', '–')
    expect(chart.getAttribute('aria-valuetext')).toContain(
      'gradient no reading',
    )

    await user.keyboard('{ArrowRight}')
    expect(figures(moment('0:00:15'))).toHaveProperty('Gradient', '−3%')
  })

  it('has the gradient in the table of every point', async () => {
    const user = userEvent.setup()
    openWith(HILLY)
    await user.click(
      await screen.findByRole('button', { name: 'Show as table' }),
    )

    const rows = cellsOf(
      screen.getByRole('table', { name: 'The recording, point by point' }),
    )
    expect(rows.map((row) => row.slice(-2))).toEqual([
      ['Gradient', 'Distance'],
      ['0%', '0.0 km'],
      ['4%', '0.1 km'],
      ['–', '–'],
      ['−3%', '1.1 km'],
    ])
  })

  it('moves the moment of every chart, and follows it', async () => {
    const user = userEvent.setup()
    openWith(HILLY)
    const first = await slider()
    const [, , clock, road] = pictures(await section())
    const before = dotOn(clock!)!.getAttribute('cx')

    // The far end of the road is the last point, though the pause lies before it.
    fireEvent.pointerDown(road!, { pointerType: 'touch', clientX: 600 })
    expect(moment('0:00:15')).toBeInTheDocument()
    expect(first).toHaveAttribute('aria-valuenow', '3')
    expect(dotOn(clock!)!.getAttribute('cx')).not.toBe(before)

    first.focus()
    await user.keyboard('{Home}')
    expect(dotOn(road!)!.getAttribute('cx')).toBe('48')
    // The pause has no place on the road.
    await user.keyboard('{ArrowRight}{ArrowRight}')
    expect(dotOn(road!)).toBeNull()
  })

  it('has the climbs behind it too, by where they lie on the road', async () => {
    openWith({
      ...HILLY,
      climbs: climbing([
        { ...CLIMB, start_distance_m: 580, end_distance_m: 1120 },
      ]),
    })

    await slider()
    expect(await boxes()).toEqual([0, 0, 1, 1])
    const box = pictures(await section())[3]!.querySelector('rect[data-box]')!
    // From half of the way to its end: 48 to 628 are 40 to 1120 metres.
    expect(Number(box.getAttribute('x'))).toBeCloseTo(338)
    expect(Number(box.getAttribute('width'))).toBeCloseTo(290)
    expect(screen.getAllByText(CLIMB_BOXES)).toHaveLength(1)
  })
})
