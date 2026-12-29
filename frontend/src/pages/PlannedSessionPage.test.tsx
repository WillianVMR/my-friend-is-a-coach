import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { PlannedSessionDetail } from '../api/types'
import { checkInRoute } from '../test/checkIn'
import { coachOffRoutes } from '../test/coach'
import { loggedIn, stubBackend } from '../test/backend'
import {
  calendarExample,
  planSessionBenchmarkExample,
  planSessionExample,
  planSessionWrittenExample,
} from '../test/examples'
import { figures } from '../test/read'
import { renderApp } from '../test/render'
import { onAPhone } from '../test/viewport'

/**
 * The page of a planned session (spec 4.1, step 12). Every number is the
 * server's, from the made-up example: a key session on the trainer, Tuesday
 * 24 November 2026 at 17:00, 3,780 s (63 min, 1 h 3 min), load 72.5, made
 * with an FTP of 250 W and an LTHR of 160 bpm.
 */

const ME = 'GET /api/v1/auth/me'
const HEALTH = 'GET /health'
const ID = planSessionExample.id
const SESSION = `GET /api/v1/plan/sessions/${ID}`
const PAGE = `/calendar/planned/${ID}`

const json = (body: unknown) => () => Response.json(body)

/** A logged-in backend that answers what the page of a planned session asks. */
function backend(routes: Record<string, () => Response | Promise<Response>>) {
  return stubBackend({
    [ME]: loggedIn,
    ...coachOffRoutes,
    // The page reads what was taken during the activity that carried it out.
    ...checkInRoute(planSessionExample.done!.activity_id),
    ...routes,
  })
}

/** The example with some of it changed. */
const session = (changes: Partial<PlannedSessionDetail>) =>
  json({ ...planSessionExample, ...changes })

/** An easy ride outdoors by heart rate, made up: one step of 1 h 30 min. */
const OUTDOORS: Partial<PlannedSessionDetail> = {
  title: 'Endurance ride outdoors',
  start: '07:00',
  seconds: 5400,
  environment: 'outdoor',
  key: false,
  level: null,
  load: 64.5,
  reason: {
    case: 'fill',
    sentence: 'Easy riding that brings the week to its load.',
  },
  steps: [
    {
      kind: 'work',
      seconds: 5400,
      anchor: 'lthr',
      // 160 × 0.70 = 112 and 160 × 0.83 = 132.8, which is 133.
      target: [112, 133],
      percent: [70, 83],
      metres: null,
      hr_ceiling: null,
    },
  ],
  text: '- 1h30m 70-83% LTHR',
}

/** Made up: a plan that holds every threshold, 270 s per km and 100 s per 100 m. */
const EVERY = {
  ftp: 250,
  lthr: 160,
  threshold_pace: 270,
  css: 100,
  run_lthr: null,
}

/**
 * A run on the treadmill, made up: targets of 270 s per km over the fraction,
 * the faster end first; 270 / 0.88 = 306.8, 307 (5:07); 270 / 0.78 = 346.2,
 * 346 (5:46). 15 + 4 × (4 + 3) + 10 = 53 min.
 */
const RUN: Partial<PlannedSessionDetail> = {
  title: 'Short run intervals',
  start: '07:00',
  seconds: 3180,
  sport: 'run',
  environment: 'treadmill',
  key: false,
  level: null,
  load: 70,
  reason: { case: 'long', sentence: "The week's long run." },
  snapshot: EVERY,
  steps: [
    {
      kind: 'warmup',
      seconds: 900,
      anchor: 'threshold_pace',
      target: [307, 346],
      percent: [78, 88],
      metres: null,
      hr_ceiling: null,
    },
    {
      count: 4,
      steps: [
        {
          kind: 'work',
          seconds: 240,
          anchor: 'threshold_pace',
          target: [245, 260],
          percent: [104, 110],
          metres: null,
          hr_ceiling: null,
        },
        {
          kind: 'recovery',
          seconds: 180,
          anchor: 'threshold_pace',
          target: [346, 415],
          percent: [65, 78],
          metres: null,
          hr_ceiling: null,
        },
      ],
    },
    {
      kind: 'cooldown',
      seconds: 600,
      anchor: 'threshold_pace',
      target: [307, 346],
      percent: [78, 88],
      metres: null,
      hr_ceiling: null,
    },
  ],
  text: 'Warm-up\n- 15m 5:07/km-5:46/km Pace\n\n4x\n- 4m 4:05/km-4:20/km Pace\n- 3m 5:46/km-6:55/km Pace\n\nCool-down\n- 10m 5:07/km-5:46/km Pace',
}

/** A swim in the pool, made up: CSS 100 s plus 8 to 14 s, and 100 s less 4 to 1 s. */
const SWIM: Partial<PlannedSessionDetail> = {
  // Not done yet: the percentages of a pair are not the steps'.
  done: null,
  title: 'Short swim intervals',
  start: '06:30',
  seconds: 744,
  sport: 'swim',
  environment: 'pool',
  key: true,
  level: 0,
  load: 20,
  snapshot: EVERY,
  steps: [
    {
      kind: 'warmup',
      seconds: 444,
      anchor: 'css',
      target: [108, 114],
      percent: null,
      metres: 400,
      hr_ceiling: null,
    },
    {
      kind: 'work',
      seconds: 300,
      anchor: 'css',
      target: [96, 99],
      percent: null,
      metres: null,
      hr_ceiling: null,
    },
  ],
  text: 'Warm-up\n- 400mtr 1:48/100m-1:54/100m Pace\n\n- 5m 1:36/100m-1:39/100m Pace',
}

async function heading(name = 'Short intervals') {
  return screen.findByRole('heading', { level: 1, name })
}

/** Each item of a list of steps, as its line reads; a repeat by its count alone. */
function lines(list: HTMLElement) {
  return Array.from(list.children).map((item) => {
    const repeat = item.querySelector('ol')
    return repeat === null
      ? item.textContent
      : item.textContent?.replace(repeat.textContent ?? '', '')
  })
}

describe('the page of a planned session', () => {
  it('is named after the session, and says when, where, how long, its load, that it is key and why it is there', async () => {
    backend({ [SESSION]: json(planSessionExample) })

    renderApp(PAGE)

    await heading()
    expect(
      screen.getByText(
        'Planned ride · Tue 24 Nov 2026, 17:00 · On the trainer',
      ),
    ).toBeInTheDocument()
    expect(figures(screen.getByRole('group', { name: 'Numbers' }))).toEqual({
      Length: '1 h 3 min',
      'Planned load': '72.5',
    })
    expect(screen.getByText('Key session')).toBeInTheDocument()
    expect(
      screen.getByText("One of the week's key sessions."),
    ).toBeInTheDocument()
  })

  it('says a leg of a brick is one: its place, the brick’s kind, and that each leg starts when the one before it ends', async () => {
    backend({
      [SESSION]: session({
        ...OUTDOORS,
        brick: { kind: 'bike_run', leg: 1, legs: 2 },
      }),
    })

    renderApp(PAGE)

    await heading('Endurance ride outdoors')
    expect(
      screen.getByText(
        'Leg 1 of 2 of a brick: bike, then run. Each leg starts when the one before it ends.',
      ),
    ).toBeInTheDocument()
  })

  it('says a session of a double threshold day is one: its place, and that each of the two has its own window', async () => {
    backend({
      [SESSION]: session({
        ...OUTDOORS,
        double: { session: 2, sessions: 2 },
      }),
    })

    renderApp(PAGE)

    await heading('Endurance ride outdoors')
    expect(
      screen.getByText(
        'Session 2 of 2 of a double threshold day: two threshold sessions on one day, each in its own window.',
      ),
    ).toBeInTheDocument()
  })

  it('says nothing of a double threshold day for a session that is in none', async () => {
    backend({ [SESSION]: json(planSessionExample) })

    renderApp(PAGE)

    await heading()
    expect(screen.queryByText(/double/i)).toBeNull()
  })

  it('says nothing of a brick for a session that is no leg', async () => {
    backend({ [SESSION]: json(planSessionExample) })

    renderApp(PAGE)

    await heading()
    expect(screen.queryByText(/brick/i)).toBeNull()
  })

  it('names the thresholds its targets came from', async () => {
    backend({ [SESSION]: json(planSessionExample) })

    renderApp(PAGE)

    expect(
      figures(
        await screen.findByRole('group', {
          name: 'The thresholds the targets came from',
        }),
      ),
    ).toEqual({ FTP: '250 W', LTHR: '160 bpm' })
  })

  it('says None for a threshold it was made without', async () => {
    backend({
      [SESSION]: session({
        snapshot: {
          ftp: 250,
          lthr: null,
          threshold_pace: null,
          css: null,
          run_lthr: null,
        },
      }),
    })

    renderApp(PAGE)

    expect(
      figures(
        await screen.findByRole('group', {
          name: 'The thresholds the targets came from',
        }),
      ),
    ).toEqual({ FTP: '250 W', LTHR: 'None' })
  })

  it('lists the steps in order, each with its kind in words, its length, its watts and its share of FTP, a repeat under its count', async () => {
    backend({ [SESSION]: json(planSessionExample) })

    renderApp(PAGE)

    const steps = await screen.findByRole('list', { name: 'Steps' })
    expect(lines(steps)).toEqual([
      // 1,200 s is 20 min.
      'Warm-up · 20 min · 140–188 W · 56–75% of FTP',
      '4 ×',
      // 900 s is 15 min.
      'Cool-down · 15 min · 113–163 W · 45–65% of FTP',
    ])
    const repeated = within(steps).getByRole('list', { name: '4 ×' })
    expect(lines(repeated)).toEqual([
      // 240 s is 4 min, 180 s is 3 min.
      'Work · 4 min · 265–288 W · 106–115% of FTP',
      'Recovery · 3 min · 113–138 W · 45–55% of FTP',
    ])
  })

  it('gives a step by heart rate in beats per minute and its share of LTHR, and says Outdoors and nothing of a key session on an easy ride', async () => {
    backend({ [SESSION]: session(OUTDOORS) })

    renderApp(PAGE)

    await heading('Endurance ride outdoors')
    expect(
      screen.getByText('Planned ride · Tue 24 Nov 2026, 07:00 · Outdoors'),
    ).toBeInTheDocument()
    expect(lines(screen.getByRole('list', { name: 'Steps' }))).toEqual([
      'Work · 1 h 30 min · 112–133 bpm · 70–83% of LTHR',
    ])
    expect(screen.queryByText('Key session')).toBeNull()
    expect(
      screen.getByText('Easy riding that brings the week to its load.'),
    ).toBeInTheDocument()
  })

  it('writes one number for a target whose two ends are the same', async () => {
    backend({
      [SESSION]: session({
        steps: [
          {
            kind: 'work',
            seconds: 600,
            anchor: 'ftp',
            target: [250, 250],
            percent: [100, 100],
            metres: null,
            hr_ceiling: null,
          },
        ],
      }),
    })

    renderApp(PAGE)

    expect(lines(await screen.findByRole('list', { name: 'Steps' }))).toEqual([
      'Work · 10 min · 250 W · 100% of FTP',
    ])
  })

  it('gives a run step its paces and share of threshold speed, and a swim step by distance its paces alone', async () => {
    backend({
      [SESSION]: session({
        steps: [
          {
            kind: 'work',
            seconds: 600,
            anchor: 'threshold_pace',
            // Made up: seconds per kilometre, the faster end first.
            target: [307, 338],
            percent: [80, 88],
            metres: null,
            hr_ceiling: null,
          },
          {
            kind: 'work',
            seconds: 464,
            anchor: 'css',
            // Made up: seconds per 100 m; against CSS there is no percentage.
            target: [113, 119],
            percent: null,
            metres: 400,
            hr_ceiling: null,
          },
        ],
      }),
    })

    renderApp(PAGE)

    expect(lines(await screen.findByRole('list', { name: 'Steps' }))).toEqual([
      'Work · 10 min · 5:07–5:38/km · 80–88% of threshold speed',
      'Work · 400 m · 1:53–1:59/100 m',
    ])
  })

  it('says a run is a run and where it is done, its paces with their share of threshold speed, and the threshold pace it was planned with', async () => {
    backend({ [SESSION]: session(RUN) })

    renderApp(PAGE)

    await heading('Short run intervals')
    expect(
      screen.getByText(
        'Planned run · Tue 24 Nov 2026, 07:00 · On the treadmill',
      ),
    ).toBeInTheDocument()
    expect(
      figures(
        screen.getByRole('group', {
          name: 'The thresholds the targets came from',
        }),
      ),
    ).toEqual({ 'Threshold pace': '4:30/km' })
    const steps = screen.getByRole('list', { name: 'Steps' })
    expect(lines(steps)).toEqual([
      'Warm-up · 15 min · 5:07–5:46/km · 78–88% of threshold speed',
      '4 ×',
      'Cool-down · 10 min · 5:07–5:46/km · 78–88% of threshold speed',
    ])
    expect(lines(within(steps).getByRole('list', { name: '4 ×' }))).toEqual([
      'Work · 4 min · 4:05–4:20/km · 104–110% of threshold speed',
      'Recovery · 3 min · 5:46–6:55/km · 65–78% of threshold speed',
    ])
    expect(screen.getByText("The week's long run.")).toBeInTheDocument()
    expect(
      screen.getByRole('region', { name: 'To be sent' }).querySelector('pre')
        ?.textContent,
    ).toBe(RUN.text)
  })

  it('says a swim is in the pool, gives a step by distance its metres and paces with no percentage, and the CSS it was planned with', async () => {
    backend({ [SESSION]: session(SWIM) })

    renderApp(PAGE)

    await heading('Short swim intervals')
    expect(
      screen.getByText('Planned swim · Tue 24 Nov 2026, 06:30 · In the pool'),
    ).toBeInTheDocument()
    expect(
      figures(
        screen.getByRole('group', {
          name: 'The thresholds the targets came from',
        }),
      ),
    ).toEqual({ CSS: '1:40/100 m' })
    expect(lines(screen.getByRole('list', { name: 'Steps' }))).toEqual([
      'Warm-up · 400 m · 1:48–1:54/100 m',
      // A step by time, against CSS too.
      'Work · 5 min · 1:36–1:39/100 m',
    ])
    expect(screen.queryByText(/%/)).toBeNull()
    expect(screen.queryByText(/FTP|LTHR|Threshold pace/)).toBeNull()
  })

  it('names only the bike’s thresholds for a ride of a plan that holds every threshold', async () => {
    backend({ [SESSION]: session({ snapshot: EVERY }) })

    renderApp(PAGE)

    expect(
      figures(
        await screen.findByRole('group', {
          name: 'The thresholds the targets came from',
        }),
      ),
    ).toEqual({ FTP: '250 W', LTHR: '160 bpm' })
  })

  it('says None for a run planned without a threshold pace', async () => {
    backend({
      [SESSION]: session({
        ...RUN,
        snapshot: { ...EVERY, threshold_pace: null },
      }),
    })

    renderApp(PAGE)

    expect(
      figures(
        await screen.findByRole('group', {
          name: 'The thresholds the targets came from',
        }),
      ),
    ).toEqual({ 'Threshold pace': 'None' })
  })

  it('shows the workout text to be sent exactly as the server wrote it, and that it is not published', async () => {
    backend({ [SESSION]: json(planSessionExample) })

    renderApp(PAGE)

    const sent = await screen.findByRole('region', { name: 'To be sent' })
    expect(sent.querySelector('pre')?.textContent).toBe(
      'Warm-up\n- 20m 56-75%\n\n4x\n- 4m 106-115%\n- 3m 45-55%\n\nCool-down\n- 15m 45-65%',
    )
    expect(within(sent).getByText('Not published')).toBeInTheDocument()
  })

  it('says why there is no workout text for a session with targets of two kinds', async () => {
    backend({ [SESSION]: session({ text: null }) })

    renderApp(PAGE)

    const sent = await screen.findByRole('region', { name: 'To be sent' })
    expect(
      within(sent).getByText(
        'This session has targets of two kinds, so no workout text can be written for it.',
      ),
    ).toBeInTheDocument()
    expect(sent.querySelector('pre')).toBeNull()
    expect(within(sent).getByText('Not published')).toBeInTheDocument()
  })
})

/** Published at a made-up time, Intervals.icu answering its own length. */
const PUBLISHED: Partial<PlannedSessionDetail> = {
  published: true,
  published_at: '2026-11-24T21:15:00Z',
  remote_seconds: 3780,
  length_agrees: true,
}

describe('what the page of a planned session says of publishing', () => {
  it('says when a published session was last sent, in place of Not published', async () => {
    backend({ [SESSION]: session(PUBLISHED) })

    renderApp(PAGE)

    const sent = await screen.findByRole('region', { name: 'To be sent' })
    // The tests run in UTC; a browser shows its own time zone.
    expect(
      within(sent).getByText('Published on 24 Nov 2026, 21:15'),
    ).toBeInTheDocument()
    expect(within(sent).queryByText('Not published')).toBeNull()
    expect(sent.querySelector('pre')).not.toBeNull()
  })

  it('says nothing more when Intervals.icu read the length as ours', async () => {
    backend({ [SESSION]: session(PUBLISHED) })

    renderApp(PAGE)

    const sent = await screen.findByRole('region', { name: 'To be sent' })
    expect(within(sent).queryByText(/another length/)).toBeNull()
    expect(screen.queryByText(/^Intervals\.icu read/)).toBeNull()
  })

  it('says so, with both lengths, when Intervals.icu read the workout as another length', async () => {
    backend({
      [SESSION]: session({
        ...PUBLISHED,
        // Made up: 3,600 s is 1 h; the session's own 3,780 s is 1 h 3 min.
        remote_seconds: 3600,
        length_agrees: false,
      }),
    })

    renderApp(PAGE)

    const sent = await screen.findByRole('region', { name: 'To be sent' })
    expect(
      within(sent).getByText(
        'Intervals.icu read this workout as another length: 1 h there, 1 h 3 min here.',
      ),
    ).toBeInTheDocument()
  })

  it('says nothing of a length Intervals.icu did not give', async () => {
    backend({
      [SESSION]: session({
        ...PUBLISHED,
        remote_seconds: null,
        length_agrees: null,
      }),
    })

    renderApp(PAGE)

    const sent = await screen.findByRole('region', { name: 'To be sent' })
    expect(
      within(sent).getByText('Published on 24 Nov 2026, 21:15'),
    ).toBeInTheDocument()
    expect(within(sent).queryByText(/another length/)).toBeNull()
  })
})

describe('the ways out of the page of a planned session', () => {
  it('leads back to the calendar at the day of the session', async () => {
    backend({ [SESSION]: json(planSessionExample) })

    renderApp(PAGE)

    await heading()
    expect(
      screen.getByRole('link', { name: 'Back to the calendar' }),
    ).toHaveAttribute('href', '/calendar?day=2026-11-24')
  })

  it('leads to Planning', async () => {
    backend({ [SESSION]: json(planSessionExample) })

    renderApp(PAGE)

    await heading()
    expect(screen.getByRole('link', { name: 'Open Planning' })).toHaveAttribute(
      'href',
      '/planning',
    )
  })

  it('keeps the Calendar marked in the navigation', async () => {
    backend({ [SESSION]: json(planSessionExample) })

    renderApp(PAGE)

    const navigation = await screen.findByRole('navigation', {
      name: 'Screens',
    })
    expect(
      within(navigation).getByRole('link', { name: 'Calendar' }),
    ).toHaveAttribute('aria-current', 'page')
  })

  it('on a phone, shows the same page and leads back to the week of its day', async () => {
    const user = userEvent.setup()
    onAPhone()
    const calls = backend({
      [SESSION]: json(planSessionExample),
      'GET /api/v1/calendar?from=2026-11-24&to=2026-11-24': json({
        ...calendarExample,
        weeks: [calendarExample.weeks[0]],
      }),
    })
    renderApp(PAGE)

    await heading()
    expect(screen.getByRole('list', { name: 'Steps' })).toBeInTheDocument()
    expect(
      screen.getByRole('region', { name: 'To be sent' }),
    ).toBeInTheDocument()

    await user.click(screen.getByRole('link', { name: 'Back to the calendar' }))

    // The week the day is in, not its month.
    expect(
      await screen.findByRole('heading', {
        level: 2,
        name: '23 – 29 Nov 2026',
      }),
    ).toBeInTheDocument()
    expect(calls.map((call) => call.path)).toContain(
      '/api/v1/calendar?from=2026-11-24&to=2026-11-24',
    )
  })
})

describe('when the page of a planned session cannot be shown', () => {
  it('says that there is no such planned session, and still leads back and to Planning', async () => {
    backend({
      [SESSION]: () =>
        Response.json(
          { detail: 'There is no such planned session' },
          { status: 404 },
        ),
    })

    renderApp(PAGE)

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'There is no such planned session.',
    )
    expect(
      screen.getByRole('heading', { level: 1, name: 'Planned session' }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('link', { name: 'Back to the calendar' }),
    ).toHaveAttribute('href', '/calendar')
    expect(screen.getByRole('link', { name: 'Open Planning' })).toHaveAttribute(
      'href',
      '/planning',
    )
  })

  it('says so when the server fails, and asks again on request', async () => {
    const user = userEvent.setup()
    let failing = true
    backend({
      [HEALTH]: json({ status: 'ok' }),
      [SESSION]: () =>
        failing
          ? Response.json({ detail: 'Internal Server Error' }, { status: 500 })
          : Response.json(planSessionExample),
    })
    renderApp(PAGE)

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )

    failing = false
    await user.click(screen.getByRole('button', { name: 'Try again' }))

    expect(await heading()).toBeInTheDocument()
  })
})

describe('the marks of a planned session and the way to change it (step 12 of stage 3)', () => {
  it('says in words that it was changed by hand, is locked and breaks a rule', async () => {
    backend({
      [SESSION]: session({ origin: 'manual', locked: true, warned: true }),
    })

    renderApp(PAGE)

    await heading()
    expect(screen.getByText('Changed by hand')).toBeInTheDocument()
    expect(screen.getByText('Locked')).toBeInTheDocument()
    expect(screen.getByText('Breaks a rule')).toBeInTheDocument()
    expect(screen.queryByText('Skipped')).toBeNull()
  })

  it('says in words that it was skipped', async () => {
    backend({ [SESSION]: session({ skipped: true }) })

    renderApp(PAGE)

    await heading()
    expect(screen.getByText('Skipped')).toBeInTheDocument()
    expect(screen.queryByText('Changed by hand')).toBeNull()
    expect(screen.queryByText('Locked')).toBeNull()
  })

  it('carries no mark as the engine made it', async () => {
    backend({ [SESSION]: json(planSessionExample) })

    renderApp(PAGE)

    await heading()
    for (const mark of [
      'Changed by hand',
      'Locked',
      'Skipped',
      'Breaks a rule',
    ]) {
      expect(screen.queryByText(mark)).toBeNull()
    }
  })

  it('leads to Planning to change it, whatever the session', async () => {
    backend({ [SESSION]: json(planSessionExample) })

    renderApp(PAGE)

    await heading()
    expect(
      screen.getByRole('link', { name: 'Change it on Planning' }),
    ).toHaveAttribute('href', '/planning')
  })
})

/** A paragraph whose whole text is `text`, a link inside it or not. */
const paragraph = (text: string) => (_: string, element: Element | null) =>
  element?.tagName === 'P' && element.textContent === text

/** A step of a ride by power, made up, with a heart rate ceiling or none. */
const rideStep = (
  kind: 'warmup' | 'work' | 'recovery',
  seconds: number,
  target: [number, number],
  percent: [number, number],
  hr_ceiling: { below_lthr: number; beats: number | null } | null = null,
) => ({
  kind,
  seconds,
  anchor: 'ftp' as const,
  target,
  percent,
  metres: null,
  hr_ceiling,
})

/**
 * Threshold 8-minute repeats, made up: a 20 min warm-up, then four times 8
 * min at 220–235 W with 2 min easy, each work step at or below 155 bpm, 5
 * beats below the bike's LTHR of 160. 20 + 4 × (8 + 2) = 60 min.
 */
const THRESHOLD_RIDE: Partial<PlannedSessionDetail> = {
  title: 'Threshold 8-minute repeats',
  seconds: 3600,
  steps: [
    rideStep('warmup', 1200, [140, 188], [56, 75]),
    {
      count: 4,
      steps: [
        rideStep('work', 480, [220, 235], [88, 94], {
          below_lthr: 5,
          beats: 155,
        }),
        rideStep('recovery', 120, [113, 138], [45, 55]),
      ],
    },
  ],
  text: 'Warm-up\n- 20m 56-75%\n\n4x\n- 8m 88-94%\n- 2m 45-55%',
}

/**
 * Threshold 6-minute run repeats, made up: four times 6 min at 4:38–4:53/km
 * with 1 min easy, each work step at least 5 beats below the run's LTHR,
 * which the plan did not have: no beats.
 */
const THRESHOLD_RUN: Partial<PlannedSessionDetail> = {
  title: 'Threshold 6-minute run repeats',
  seconds: 1680,
  sport: 'run',
  environment: 'outdoor',
  snapshot: EVERY,
  steps: [
    {
      count: 4,
      steps: [
        {
          kind: 'work',
          seconds: 360,
          anchor: 'threshold_pace',
          target: [278, 293],
          percent: [92, 97],
          metres: null,
          hr_ceiling: { below_lthr: 5, beats: null },
        },
        {
          kind: 'recovery',
          seconds: 60,
          anchor: 'threshold_pace',
          target: [346, 415],
          percent: [65, 78],
          metres: null,
          hr_ceiling: null,
        },
      ],
    },
  ],
  text: '4x\n- 6m 4:38/km-4:53/km Pace\n- 1m 5:46/km-6:55/km Pace',
}

describe('the heart rate ceiling of a planned session (the Norwegian step of stage 3)', () => {
  it('says under a repeat’s one work step the ceiling in beats and how far below LTHR it is', async () => {
    backend({ [SESSION]: session(THRESHOLD_RIDE) })

    renderApp(PAGE)

    await heading('Threshold 8-minute repeats')
    expect(
      screen.getAllByText(
        paragraph('Heart rate at or below 155 bpm (5 beats below LTHR).'),
      ),
    ).toHaveLength(1)
    const repeated = screen.getByRole('list', { name: '4 ×' })
    expect(lines(repeated)).toEqual([
      'Work · 8 min · 220–235 W · 88–94% of FTPHeart rate at or below 155 bpm (5 beats below LTHR).',
      'Recovery · 2 min · 113–138 W · 45–55% of FTP',
    ])
  })

  it('says once, under a repeat, the ceiling its work steps share', async () => {
    const work = rideStep('work', 240, [220, 235], [88, 94], {
      below_lthr: 5,
      beats: 155,
    })
    backend({
      [SESSION]: session({
        ...THRESHOLD_RIDE,
        steps: [{ count: 3, steps: [work, work] }],
      }),
    })

    renderApp(PAGE)

    await heading('Threshold 8-minute repeats')
    expect(
      screen.getAllByText(
        paragraph('Heart rate at or below 155 bpm (5 beats below LTHR).'),
      ),
    ).toHaveLength(1)
    // Not under a step: the repeat's steps read as they would without it.
    expect(lines(screen.getByRole('list', { name: '3 ×' }))).toEqual([
      'Work · 4 min · 220–235 W · 88–94% of FTP',
      'Work · 4 min · 220–235 W · 88–94% of FTP',
    ])
  })

  it('says a ceiling without beats as beats below the LTHR, and leads to the thresholds in Settings to confirm the run’s LTHR', async () => {
    backend({ [SESSION]: session(THRESHOLD_RUN) })

    renderApp(PAGE)

    await heading('Threshold 6-minute run repeats')
    expect(
      screen.getByText(
        paragraph(
          "Heart rate at least 5 beats below your LTHR. Confirm the run's LTHR in Settings to see it in beats.",
        ),
      ),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('link', { name: "Confirm the run's LTHR in Settings" }),
    ).toHaveAttribute('href', '/settings#thresholds')
  })

  it('says a ride’s ceiling under its own step when it is not in a repeat, and names the bike’s LTHR', async () => {
    backend({
      [SESSION]: session({
        title: 'Made-up threshold block',
        seconds: 1200,
        steps: [
          rideStep('work', 1200, [220, 235], [88, 94], {
            below_lthr: 1,
            beats: null,
          }),
        ],
        text: '- 20m 88-94%',
      }),
    })

    renderApp(PAGE)

    await heading('Made-up threshold block')
    const [step] = Array.from(
      screen.getByRole('list', { name: 'Steps' }).children,
    )
    // One beat, said in the singular.
    expect(step).toHaveTextContent(
      "Work · 20 min · 220–235 W · 88–94% of FTPHeart rate at least 1 beat below your LTHR. Confirm the bike's LTHR in Settings to see it in beats.",
    )
    expect(
      screen.getByRole('link', { name: "Confirm the bike's LTHR in Settings" }),
    ).toHaveAttribute('href', '/settings#thresholds')
  })

  it('says each work step’s own ceiling when a repeat’s steps do not share one', async () => {
    backend({
      [SESSION]: session({
        ...THRESHOLD_RIDE,
        steps: [
          {
            count: 2,
            steps: [
              rideStep('work', 480, [220, 235], [88, 94], {
                below_lthr: 5,
                beats: 155,
              }),
              rideStep('work', 480, [220, 235], [88, 94], {
                below_lthr: 3,
                beats: 157,
              }),
            ],
          },
        ],
      }),
    })

    renderApp(PAGE)

    await heading('Threshold 8-minute repeats')
    const repeated = screen.getByRole('list', { name: '2 ×' })
    expect(lines(repeated)).toEqual([
      'Work · 8 min · 220–235 W · 88–94% of FTPHeart rate at or below 155 bpm (5 beats below LTHR).',
      'Work · 8 min · 220–235 W · 88–94% of FTPHeart rate at or below 157 bpm (3 beats below LTHR).',
    ])
  })

  it('says no ceiling for a session without one', async () => {
    backend({ [SESSION]: json(planSessionExample) })

    renderApp(PAGE)

    await heading()
    expect(screen.queryByText(/Heart rate at/)).toBeNull()
    expect(screen.queryByRole('link', { name: /LTHR in Settings/ })).toBeNull()
  })

  it('names the run’s LTHR among the thresholds of a run when the plan read one', async () => {
    backend({
      [SESSION]: session({
        ...THRESHOLD_RUN,
        snapshot: { ...EVERY, run_lthr: 170 },
      }),
    })

    renderApp(PAGE)

    expect(
      figures(
        await screen.findByRole('group', {
          name: 'The thresholds the targets came from',
        }),
      ),
    ).toEqual({ 'Threshold pace': '4:30/km', LTHR: '170 bpm' })
  })

  it('names no LTHR for a run when the plan read none', async () => {
    backend({ [SESSION]: session(THRESHOLD_RUN) })

    renderApp(PAGE)

    expect(
      figures(
        await screen.findByRole('group', {
          name: 'The thresholds the targets came from',
        }),
      ),
    ).toEqual({ 'Threshold pace': '4:30/km' })
  })
})

describe('a marker goal’s threshold test', () => {
  /** The server's sentence, made up here as the server would give it. */
  const AFTER =
    'After the test, sync and look at What the rides show in Settings: a threshold is only ever confirmed by you.'

  it('says under the reason what to do once it is done, in the server’s sentence, and leads to the thresholds in Settings', async () => {
    backend({
      [SESSION]: session({
        title: 'FTP test, 20 minutes',
        test: { marker: 'ftp', after: AFTER },
      }),
    })

    renderApp(PAGE)

    await heading('FTP test, 20 minutes')
    const after = screen.getByText(paragraph(`${AFTER} Thresholds in Settings`))
    expect(
      within(after).getByRole('link', { name: 'Thresholds in Settings' }),
    ).toHaveAttribute('href', '/settings#thresholds')
    // Under the reason, in the same group of numbers.
    expect(
      screen.getByText(planSessionExample.reason.sentence).nextElementSibling,
    ).toBe(after)
  })

  it('says it on a phone too', async () => {
    onAPhone()
    backend({ [SESSION]: session({ test: { marker: 'ftp', after: AFTER } }) })

    renderApp(PAGE)

    await heading()
    expect(
      screen.getByRole('link', { name: 'Thresholds in Settings' }),
    ).toBeInTheDocument()
  })

  it('says nothing of a test for a session that is none', async () => {
    backend({ [SESSION]: session({}) })

    renderApp(PAGE)

    await heading()
    expect(screen.queryByText(/After the test/)).toBeNull()
    expect(
      screen.queryByRole('link', { name: 'Thresholds in Settings' }),
    ).toBeNull()
  })
})

describe('the page of a benchmark ride', () => {
  const RIDE = planSessionBenchmarkExample

  it('says what it is in place of its reason, then its watts and the FTP they come from, then why that FTP', async () => {
    backend({ [`GET /api/v1/plan/sessions/${RIDE.id}`]: json(RIDE) })

    renderApp(`/calendar/planned/${RIDE.id}`)

    await heading('Benchmark ride')
    const about = screen.getByText(RIDE.benchmark!.about)
    const numbers = screen.getByText('Steady at 161 W, from an FTP of 230 W.')
    expect(about.nextElementSibling).toBe(numbers)
    expect(numbers.nextElementSibling).toBe(
      screen.getByText(RIDE.benchmark!.why_its_ftp),
    )
    expect(screen.queryByText(RIDE.reason.sentence)).toBeNull()
  })

  it('says nothing of a benchmark for any other session', async () => {
    backend({ [SESSION]: session({}) })

    renderApp(PAGE)

    await heading()
    expect(
      screen.getByText(planSessionExample.reason.sentence),
    ).toBeInTheDocument()
    expect(screen.queryByText(/^Steady at/)).toBeNull()
  })
})

describe('the page of a session the coach wrote (step C4 of the coach)', () => {
  const WRITTEN = planSessionWrittenExample
  const WRITTEN_PAGE = `/calendar/planned/${WRITTEN.id}`
  const PURPOSE =
    'Time just under and at threshold, to raise what you can hold for an hour.'

  it('says under its title that the coach wrote it, and its purpose, then its steps as any session', async () => {
    backend({
      [`GET /api/v1/plan/sessions/${WRITTEN.id}`]: json(WRITTEN),
    })

    renderApp(WRITTEN_PAGE)

    await heading('Over-unders')
    expect(screen.getByText('Written by the coach')).toBeInTheDocument()
    const purpose = screen.getByText(PURPOSE)
    expect(purpose.tagName).toBe('P')
    // Under the title and its marks, before the way to change it.
    expect(
      purpose.compareDocumentPosition(
        screen.getByRole('link', { name: 'Change it on Planning' }),
      ) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
    expect(lines(screen.getByRole('list', { name: 'Steps' }))).toEqual([
      'Warm-up · 15 min · 138–188 W · 55–75% of FTP',
      '3 ×',
      'Cool-down · 10 min · 125–163 W · 50–65% of FTP',
    ])
  })

  it('says neither for a session the engine made', async () => {
    backend({ [SESSION]: json(planSessionExample) })

    renderApp(PAGE)

    await heading()
    expect(screen.queryByText('Written by the coach')).toBeNull()
    expect(screen.queryByText(PURPOSE)).toBeNull()
  })
})
