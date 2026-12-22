import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type {
  RaceDay,
  RaceLeg,
  RaceRepeat,
  RaceStep,
  RaceTarget,
} from '../api/types'
import { coachOffRoutes } from '../test/coach'
import { loggedIn, stubBackend } from '../test/backend'
import { raceDay10kExample, raceDayHalfExample } from '../test/examples'
import { figures } from '../test/read'
import { renderApp } from '../test/render'
import { onAPhone } from '../test/viewport'

/**
 * The page of an event's race day (spec 10.6, step B2 of stage 5). Every
 * number and sentence is the server's, from the made-up examples: a half
 * triathlon on Sunday 13 June 2027, A, with every threshold, and a 10K run on
 * Saturday 5 December 2026, C.
 */

const ME = 'GET /api/v1/auth/me'
const HEALTH = 'GET /health'
const HALF = raceDayHalfExample
const TEN_K = raceDay10kExample
const raceDayOf = (id: string) => `GET /api/v1/goals/${id}/race-day`
const pageOf = (id: string) => `/calendar/event/${id}`

const json = (body: unknown) => () => Response.json(body)

/** The server's sentence of a race beyond the window, made up. */
const TOO_FAR =
  'Not sent: the race is not inside the two weeks a publish sends.'

/** A logged-in backend that answers what the page asks. */
function backend(routes: Record<string, () => Response | Promise<Response>>) {
  return stubBackend({ [ME]: loggedIn, ...coachOffRoutes, ...routes })
}

/** Open the page of `race` and wait for its name. */
async function open(race: RaceDay) {
  const calls = backend({ [raceDayOf(race.id)]: json(race) })
  renderApp(pageOf(race.id))
  await screen.findByRole('heading', { level: 1, name: race.name })
  return calls
}

/** The legs, each by its heading. */
function legs() {
  const list = screen.getByRole('region', { name: /^The (race|legs)$/ })
  return within(list)
    .getAllByRole('listitem')
    .filter((item) => item.parentElement?.parentElement === list)
}

/** One leg's figures, by name. */
const legFigures = (leg: HTMLElement) => figures(leg.querySelector('dl')!)

/** Each step of a list, as its line reads; a repeat by its count alone. */
function lines(list: HTMLElement) {
  return Array.from(list.children).map((item) => {
    const repeat = item.querySelector('ol')
    return repeat === null
      ? item.textContent
      : item.textContent?.replace(repeat.textContent ?? '', '')
  })
}

/**
 * The 10K with the run's threshold pace set, as the server answers it then:
 * the example's shares resolved, in whole seconds per kilometre, the faster
 * end first, and the times at both ends. Made up, as the example held them
 * before its threshold pace was taken out.
 */
const paced = (target: RaceTarget, pace: [number, number]): RaceTarget => ({
  ...target,
  target_s_per_km: pace,
})
const [TEN_K_WARMUP] = TEN_K.warmups
const [EASY, STRIDES] = TEN_K_WARMUP!.steps as [RaceStep, RaceRepeat]
const PACED: RaceDay = {
  ...TEN_K,
  legs: TEN_K.legs.map((leg): RaceLeg => ({
    ...leg,
    target: paced(leg.target!, [275, 289]),
    time_seconds: [2750, 2890],
    missing: [],
    sentences: [],
  })),
  warmups: [
    {
      ...TEN_K_WARMUP!,
      steps: [
        { ...EASY, target: paced(EASY.target, [318, 359]) },
        {
          ...STRIDES,
          steps: [
            {
              ...STRIDES.steps[0]!,
              target: paced(STRIDES.steps[0]!.target, [275, 289]),
            },
            {
              ...STRIDES.steps[1]!,
              target: paced(STRIDES.steps[1]!.target, [359, 431]),
            },
          ],
        },
      ],
    },
  ],
}

describe("the page of an event's race day, a triathlon", () => {
  it('is named after the event, and says its day, discipline, format and priority', async () => {
    await open(HALF)

    expect(screen.getByText('Race day').closest('p')).toHaveTextContent(
      'Race day · Sunday 13 June 2027 · Triathlon, Half distance · Priority A',
    )
  })

  it('shows the legs in the order raced, each with its length, its range, what it comes from and its times', async () => {
    await open(HALF)

    const [swim, bike, run] = legs()
    expect(legs()).toHaveLength(3)
    expect(within(swim!).getByRole('heading', { level: 3 })).toHaveTextContent(
      'Swim · 1,900 m',
    )
    expect(legFigures(swim!)).toEqual({
      Range: '1:52–1:56/100 m',
      From: 'CSS +2 to +6 s per 100 m',
      Time: '35 min 28 s to 36 min 44 s',
    })
    expect(within(bike!).getByRole('heading', { level: 3 })).toHaveTextContent(
      'Ride · 90.0 km',
    )
    // A ride: beats per minute, with the watts beside them as their equivalent.
    expect(legFigures(bike!)).toEqual({
      Range: '128–139 bpm',
      From: '81–88% of LTHR',
      'Power equivalent': '185–199 W (77–83% of FTP)',
    })
    expect(within(run!).getByRole('heading', { level: 3 })).toHaveTextContent(
      'Run · 21.1 km',
    )
    expect(legFigures(run!)).toEqual({
      Range: '5:08–5:26/km',
      From: '86–91% of threshold speed',
      'Heart rate ceiling': "153 bpm (92% of the run's LTHR)",
      Time: '1 h 48 min 19 s to 1 h 54 min 39 s',
    })
  })

  it('shows the warm-up with its steps and its repeat', async () => {
    await open(HALF)

    const warmups = screen.getByRole('region', { name: 'Warm-up' })
    const swim = within(warmups).getByRole('group', { name: 'Swim · 8 min' })
    const steps = within(swim).getByRole('list', { name: 'Steps' })
    expect(lines(steps)).toEqual([
      'Warm-up · 6 min · 1:58–2:04/100 m · CSS +8 to +14 s per 100 m',
      '2 ×',
    ])
    expect(lines(within(steps).getByRole('list', { name: '2 ×' }))).toEqual([
      'Work · 15 s · 1:52–1:56/100 m · CSS +2 to +6 s per 100 m',
      'Recovery · 45 s · 1:58–2:04/100 m · CSS +8 to +14 s per 100 m',
    ])
  })

  it('says what the numbers rest on, in the server’s sentence', async () => {
    await open(HALF)

    expect(screen.getByText(HALF.basis)).toBeInTheDocument()
  })

  it('leads back to the event’s day on the Calendar', async () => {
    await open(HALF)

    expect(
      screen.getByRole('link', { name: 'Back to the calendar' }),
    ).toHaveAttribute('href', '/calendar?day=2027-06-13')
  })

  it('says nothing is missing, and leads to no setting, when every threshold is set', async () => {
    await open(HALF)

    expect(screen.queryByRole('link', { name: /in Settings$/ })).toBeNull()
  })

  it('shows a ride’s power as a share of FTP alone when there is no FTP, with the server’s sentence', async () => {
    const bike = HALF.legs[1]!
    await open({
      ...HALF,
      legs: [
        HALF.legs[0]!,
        {
          ...bike,
          target: { ...bike.target!, power_watts: null },
          missing: ['ftp'],
          sentences: [
            "The FTP is not set, so the ride's range of power is not worked out.",
          ],
        },
        HALF.legs[2]!,
      ],
    })

    const ride = legs()[1]!
    expect(legFigures(ride)['Power equivalent']).toBe('77–83% of FTP')
    expect(legFigures(ride).Range).toBe('128–139 bpm')
    expect(
      within(ride).getByText(
        "The FTP is not set, so the ride's range of power is not worked out.",
      ),
    ).toBeInTheDocument()
    expect(
      within(ride).getByRole('link', { name: 'Set the FTP in Settings' }),
    ).toHaveAttribute('href', '/settings#thresholds')
  })
})

describe("the page of an event's race day, a single sport", () => {
  it('shows its one leg with its length, its range and its times, and its warm-up', async () => {
    await open(PACED)

    expect(screen.getByText('Race day').closest('p')).toHaveTextContent(
      'Race day · Saturday 5 December 2026 · Running · Priority C',
    )
    const [run] = legs()
    expect(legs()).toHaveLength(1)
    expect(screen.getByRole('region', { name: 'The race' })).toBeInTheDocument()
    expect(within(run!).getByRole('heading', { level: 3 })).toHaveTextContent(
      'Run · 10.0 km',
    )
    expect(legFigures(run!)).toEqual({
      Range: '4:35–4:49/km',
      From: '97–102% of threshold speed',
      Time: '45 min 50 s to 48 min 10 s',
    })
    const warmup = within(
      screen.getByRole('region', { name: 'Warm-up' }),
    ).getByRole('group', { name: 'Run · 14 min' })
    const steps = within(warmup).getByRole('list', { name: 'Steps' })
    expect(lines(steps)).toEqual([
      'Warm-up · 10 min · 5:18–5:59/km · 78–88% of threshold speed',
      '4 ×',
    ])
  })

  it('says when the run’s threshold pace is not set, in the server’s sentence, and leads to Settings', async () => {
    await open(TEN_K)

    const [run] = legs()
    expect(legFigures(run!)).toEqual({
      Range: 'Not worked out',
      From: '97–102% of threshold speed',
    })
    expect(
      within(run!).getByText(
        "The run's threshold pace is not set, so the run's paces are not worked out.",
      ),
    ).toBeInTheDocument()
    expect(
      within(run!).getByRole('link', {
        name: "Set the run's threshold pace in Settings",
      }),
    ).toHaveAttribute('href', '/settings#thresholds')
    // The warm-up's steps keep their shares and their lengths, and no pace.
    const steps = within(
      screen.getByRole('region', { name: 'Warm-up' }),
    ).getByRole('list', { name: 'Steps' })
    expect(lines(steps)).toEqual([
      'Warm-up · 10 min · 78–88% of threshold speed',
      '4 ×',
    ])
    expect(screen.queryByText(/\/km/)).toBeNull()
  })

  it('shows a leg with no range as the server says: its length and its sentence, and no warm-up', async () => {
    const sentence =
      "The ride's range needs the event's duration: no speed is assumed from its distance."
    await open({
      ...TEN_K,
      name: 'Made-up Club Time Trial',
      discipline: 'cycling',
      legs: [
        {
          sport: 'bike',
          row: null,
          distance_m: 40000,
          duration_seconds: null,
          target: null,
          hr_ceiling: null,
          time_seconds: null,
          missing: [],
          sentences: [sentence],
          published: 'too_far',
          published_at: null,
          published_sentence: TOO_FAR,
        },
      ],
      warmups: [],
    })

    const [ride] = legs()
    expect(within(ride!).getByRole('heading', { level: 3 })).toHaveTextContent(
      'Ride · 40.0 km',
    )
    expect(within(ride!).queryByRole('definition')).toBeNull()
    expect(within(ride!).getByText(sentence)).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: /^Warm-up/ })).toBeNull()
  })
})

describe("when an event's race day cannot be shown", () => {
  it('says there is none in the server’s sentence, and still leads back', async () => {
    backend({
      [raceDayOf(TEN_K.id)]: () =>
        Response.json(
          { detail: 'There is no race day for that goal' },
          { status: 404 },
        ),
    })

    renderApp(pageOf(TEN_K.id))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'There is no race day for that goal.',
    )
    expect(
      screen.getByRole('heading', { level: 1, name: 'Race day' }),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('link', { name: 'Back to the calendar' }),
    ).toHaveAttribute('href', '/calendar')
  })

  it('says so when the server fails, and asks again on request', async () => {
    const user = userEvent.setup()
    let failing = true
    backend({
      [HEALTH]: json({ status: 'ok' }),
      [raceDayOf(HALF.id)]: () =>
        failing
          ? Response.json({ detail: 'Internal Server Error' }, { status: 500 })
          : Response.json(HALF),
    })
    renderApp(pageOf(HALF.id))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )

    failing = false
    await user.click(screen.getByRole('button', { name: 'Try again' }))

    expect(
      await screen.findByRole('heading', { level: 1, name: HALF.name }),
    ).toBeInTheDocument()
  })
})

describe("whether a race day's legs are sent to Intervals.icu", () => {
  it('says for each leg the server’s sentence, and when it was last sent', async () => {
    await open(HALF)

    const [swim, bike, run] = legs()
    expect(
      within(swim!).getByText('Sent to Intervals.icu as this page shows it.'),
    ).toBeInTheDocument()
    // The tests run in UTC; a browser shows its own time zone.
    expect(
      within(swim!).getByText('Last sent on 1 Jun 2026, 07:30.'),
    ).toBeInTheDocument()
    expect(
      within(bike!).getByText(
        'Sent to Intervals.icu, and changed since: the next publish sends it again.',
      ),
    ).toBeInTheDocument()
    expect(
      within(bike!).getByText('Last sent on 1 Jun 2026, 07:30.'),
    ).toBeInTheDocument()
    expect(
      within(run!).getByText(
        'Not sent to Intervals.icu yet: the next publish sends it.',
      ),
    ).toBeInTheDocument()
    expect(within(run!).queryByText(/^Last sent on/)).toBeNull()
  })

  it('says a leg that cannot be sent in the server’s sentence, with no time', async () => {
    await open(TEN_K)

    const [run] = legs()
    expect(
      within(run!).getByText(
        'A threshold it needs is not set, so it cannot be sent to Intervals.icu.',
      ),
    ).toBeInTheDocument()
    expect(within(run!).queryByText(/^Last sent on/)).toBeNull()
  })

  it('says a race beyond the window is not sent', async () => {
    await open({
      ...HALF,
      legs: HALF.legs.map((leg) => ({
        ...leg,
        published: 'too_far' as const,
        published_at: null,
        published_sentence: TOO_FAR,
      })),
    })

    for (const leg of legs()) {
      expect(within(leg).getByText(TOO_FAR)).toBeInTheDocument()
    }
    expect(screen.queryByText(/^Last sent on/)).toBeNull()
  })

  it('leads to Planning, where publishing happens', async () => {
    await open(HALF)

    expect(
      within(screen.getByRole('region', { name: 'The legs' })).getByRole(
        'link',
        { name: 'Publish to Intervals.icu from Planning' },
      ),
    ).toHaveAttribute('href', '/planning#publish')
  })

  it('says the same on a phone', async () => {
    onAPhone()
    await open(HALF)

    const [swim] = legs()
    expect(
      within(swim!).getByText('Last sent on 1 Jun 2026, 07:30.'),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('link', {
        name: 'Publish to Intervals.icu from Planning',
      }),
    ).toBeInTheDocument()
  })
})
