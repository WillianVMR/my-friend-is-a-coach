import { Readable } from 'node:stream'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type {
  ActivityDetail,
  BenchmarkPoints,
  BenchmarkSeriesState,
  EditOptions,
  PlannedSessionDetail,
  PlanWeeks,
  SteadyWork,
} from '../src/api/types.ts'
import { mockBackend } from './backend.ts'
import words from './words.json' with { type: 'json' }

/**
 * The benchmark ride of the mock: its series' scenes and their routes, the
 * editor that offers it, and its page. The day is set, since the mock invents
 * by the day.
 */

type Handler = (request: object, response: object, next: () => void) => void
let handler: Handler

function serve(backend: typeof mockBackend) {
  const { configureServer } = backend()
  const server = {
    middlewares: { use: (given: Handler) => (handler = given) },
  }
  ;(configureServer as unknown as (server: object) => void)(server)
}

beforeEach(() => {
  // Before each: the tests' setup gives the real day back after every one.
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime('2026-12-30T12:00:00Z')
  serve(mockBackend)
})
afterEach(() => vi.useRealTimers())

const API = '/api/v1'
const SERIES = `${API}/benchmarks/series`
/** The Monday of the week Generate makes. */
const WEEK = '2027-01-04'

/** What the stand-in answers a request from this address, in the language it asks for. */
async function ask<Answer>(
  method: string,
  path: string,
  address: string,
  sent?: unknown,
  language?: string,
): Promise<{ status: number; body: Answer }> {
  const request = Object.assign(
    Readable.from(sent === undefined ? [] : [JSON.stringify(sent)]),
    {
      method,
      url: path,
      headers: {
        referer: `http://localhost:5174${address}`,
        ...(language === undefined ? {} : { 'accept-language': language }),
      },
    },
  )
  return new Promise((resolve) => {
    const response = {
      statusCode: 200,
      setHeader: () => {},
      writeHead: (status: number) => (response.statusCode = status),
      end: (text = '') =>
        resolve({
          status: response.statusCode,
          body: (text === '' ? undefined : JSON.parse(text)) as Answer,
        }),
    }
    handler(request, response, () => {})
  })
}

const seriesAt = async (address: string) =>
  (await ask<BenchmarkSeriesState>('GET', SERIES, address)).body

/** Whether "Add a session" and Replace offer the benchmark ride, and last. */
async function offeredAt(address: string) {
  const { body } = await ask<EditOptions>(
    'GET',
    `${API}/commands/options?week_start=${WEEK}`,
    address,
  )
  const ids = body.templates.map((one) => one.id)
  if (ids.includes('benchmark_ride')) {
    expect(ids.at(-1)).toBe('benchmark_ride')
    return true
  }
  return false
}

const planning = (scene: string) =>
  `/planning?plan=triathlon&benchmark=${scene}`

describe('the scenes of the benchmark series', () => {
  it('has none by default, and one can start', async () => {
    for (const address of ['/settings', '/settings?benchmark=none']) {
      expect(await seriesAt(address)).toMatchObject({
        open: null,
        earlier: [],
        can_start: true,
        no_ftp: null,
      })
    }
    expect(await offeredAt(planning('none'))).toBe(false)
  })

  it('has one running on today’s FTP, which takes a ride', async () => {
    const { open } = await seriesAt('/settings?benchmark=running')

    expect(open).toMatchObject({ ftp_w: 250, steady_w: 175, note: null })
    expect(open).toMatchObject({ ftp_moved: false, takes_a_ride: true })
    expect(await offeredAt(planning('running'))).toBe(true)
  })

  it('has one whose FTP moved, which still takes a ride', async () => {
    const { open, earlier } = await seriesAt('/settings?benchmark=moved')

    expect(open).toMatchObject({ ftp_w: 230, steady_w: 161, ftp_moved: true })
    expect(open?.note).toMatch(/^Your FTP has changed/)
    expect(earlier).toHaveLength(1)
    expect(await offeredAt(planning('moved'))).toBe(true)
  })

  it('has one whose ride changed, which takes none', async () => {
    const { open } = await seriesAt('/settings?benchmark=changed')

    expect(open).toMatchObject({ ride_changed: true, takes_a_ride: false })
    expect(open?.note).toMatch(/^The benchmark ride's numbers changed/)
    expect(await offeredAt(planning('changed'))).toBe(false)
  })

  it('has no FTP to start one with, and refuses to', async () => {
    const address = '/settings?benchmark=no-ftp'

    expect(await seriesAt(address)).toMatchObject({
      can_start: false,
      no_ftp: 'Confirm your FTP before you start a series.',
    })
    expect(await ask('POST', SERIES, address)).toEqual({
      status: 409,
      body: { detail: 'Confirm your FTP before you start a series' },
    })
  })
})

const doneAt = async (scene: string) =>
  (
    await ask<BenchmarkPoints>(
      'GET',
      `${API}/stats/benchmarks`,
      `/statistics?benchmark=${scene}`,
    )
  ).body

describe('the benchmark rides done, on Statistics', () => {
  it('has no series where Settings has none', async () => {
    for (const scene of ['none', 'no-ftp']) {
      expect(await doneAt(scene)).toMatchObject({ series: [], no_series: [] })
    }
  })

  it('has one series with one ride off the line', async () => {
    const { series, no_series } = await doneAt('running')

    expect(series).toHaveLength(1)
    expect(series[0]).toMatchObject({ steady_w: 175, ended_on: null })
    expect(series[0]!.points.map((one) => one.on_the_line)).toEqual([
      true,
      true,
      false,
      true,
      true,
    ])
    expect(no_series).toEqual([])
  })

  it('has two series and a ride of none', async () => {
    const { series, no_series } = await doneAt('moved')

    expect(series.map((one) => one.steady_w)).toEqual([161, 154])
    expect(series.map((one) => one.points.length)).toEqual([3, 4])
    expect(no_series).toHaveLength(1)
  })

  it('has a series with every ride off the line', async () => {
    const { series } = await doneAt('changed')

    expect(series).toHaveLength(1)
    expect(series[0]!.points.map((one) => one.on_the_line)).toEqual([
      false,
      false,
    ])
  })

  it('has the series of Settings, and rides on their days, in order, whose pages open', async () => {
    for (const scene of ['running', 'moved', 'changed']) {
      const { open, earlier } = await seriesAt(`/settings?benchmark=${scene}`)
      const { series, no_series } = await doneAt(scene)

      expect(series.map((one) => one.id)).toEqual(
        [open!, ...earlier].map((one) => one.id),
      )
      for (const { started_on, ended_on, points } of series) {
        const days = points.map((one) => one.ridden_on)
        expect(days).toEqual([...new Set(days)].toSorted())
        expect(days[0]! >= started_on).toBe(true)
        expect(days.at(-1)! < (ended_on ?? '2026-12-31')).toBe(true)
      }
      for (const point of [
        ...series.flatMap((one) => one.points),
        ...no_series,
      ]) {
        expect(point.on_the_line).toBe(point.left_off === null)
        const { status, body } = await ask<ActivityDetail>(
          'GET',
          `${API}/activities/${point.activity_id}`,
          '/statistics',
        )
        expect(status).toBe(200)
        expect(body).toMatchObject({ day: point.ridden_on, indoor: true })
      }
    }
  })

  // Every weekday, and weeks of other lengths of ride.
  it.each([0, 1, 2, 3, 4, 5, 6, 10, 17, 24])(
    'says of each ride what its own page says, but for an hour cut short, %i days on',
    async (days) => {
      vi.setSystemTime(Date.UTC(2026, 11, 30 + days, 12))
      // A server of that day: a running one keeps its series' days.
      vi.resetModules()
      serve((await import('./backend.ts')).mockBackend)
      const linked: string[] = []
      for (const scene of ['running', 'moved', 'changed']) {
        const { series, no_series } = await doneAt(scene)
        for (const { started_on, ended_on, points } of series) {
          for (const { ridden_on } of points) {
            expect(ridden_on >= started_on).toBe(true)
            expect(ended_on === null || ridden_on < ended_on).toBe(true)
          }
        }
        for (const point of [
          ...series.flatMap((one) => one.points),
          ...no_series,
        ]) {
          linked.push(point.activity_id)
          const page = `/calendar/activity/${point.activity_id}`
          const path = `${API}/activities/${point.activity_id}`
          const { body: activity } = await ask<ActivityDetail>(
            'GET',
            path,
            page,
          )
          const { body: steady } = await ask<SteadyWork>(
            'GET',
            `${path}/steady`,
            page,
          )

          expect(activity.day).toBe(point.ridden_on)
          if (point.left_off?.includes('was cut short')) {
            // Nothing the steady work of the server says: as any other ride.
            expect(steady).toMatchObject({
              state: 'measured',
              sentence: null,
              first: { power_watts: activity.average_watts },
            })
            continue
          }
          expect(steady.decoupling_percent).toBe(
            point.steady_decoupling_percent,
          )
          if (point.held_w === null) {
            expect(steady).toMatchObject({
              state: 'not_measured',
              sentence: point.left_off,
            })
            continue
          }
          const { first, second } = steady
          const halves = [first!, second!]
          const mean = (values: number[]) =>
            values.reduce((sum, value) => sum + value, 0) / values.length
          expect(mean(halves.map((half) => half.power_watts))).toBe(
            point.held_w,
          )
          // Whole beats: half a beat of rounding, and what it makes of the change.
          expect(
            Math.abs(
              mean(halves.map((half) => half.heart_rate_bpm)) -
                point.steady_heart_rate_bpm!,
            ),
          ).toBeLessThanOrEqual(0.5)
          const change = 1 - first!.heart_rate_bpm / second!.heart_rate_bpm
          expect(
            Math.abs(change * 100 - point.steady_decoupling_percent!),
          ).toBeLessThan(0.8)
          expect(steady.ends_seconds! - steady.starts_seconds!).toBe(3_600)
          expect(steady.ends_seconds).toBeLessThanOrEqual(
            activity.moving_seconds!,
          )
        }
      }
      // One activity is one ride of one scene, so its page says one thing.
      expect(new Set(linked).size).toBe(linked.length)
    },
  )

  it('says why a ride is off the line in sentences the server has words for', async () => {
    for (const scene of ['running', 'moved', 'changed']) {
      const { series, no_series } = await doneAt(scene)
      const said = [...series.flatMap((one) => one.points), ...no_series]
        .map((one) => one.left_off)
        .filter((one) => one !== null)
      expect(said.length).toBeGreaterThan(0)
      expect(words.map((one) => one.en)).toEqual(expect.arrayContaining(said))
    }
  })
})

describe('the writes of the benchmark series', () => {
  it('starts one once, ends it, and refuses to end none', async () => {
    const address = '/settings?benchmark=none'
    const start = () => ask<BenchmarkSeriesState>('POST', SERIES, address)
    const end = () =>
      ask<BenchmarkSeriesState>('POST', `${SERIES}/end`, address)

    const first = (await start()).body.open
    expect(first).toMatchObject({ started_on: '2026-12-30', steady_w: 175 })
    // Started again on the same FTP, it is the same one.
    expect((await start()).body.open).toEqual(first)

    const ended = (await end()).body
    expect(ended.open).toBeNull()
    expect(ended.earlier).toMatchObject([
      { id: first!.id, ended_on: '2026-12-30', takes_a_ride: false },
    ])
    expect(await end()).toEqual({
      status: 409,
      body: { detail: 'No series is running' },
    })
  })
})

/**
 * Why a benchmark ride is in its week (follow-up to step B4): its own
 * sentence, as the server's catalogs have it in each language, in place of
 * the easy rides'.
 */
const REASON = {
  en: 'The benchmark ride of your series: the same watts each time.',
  pt: 'O pedal de referência da sua série: sempre os mesmos watts.',
  es: 'La sesión de referencia en bici de tu serie: siempre los mismos vatios.',
} as const
const EASY_RIDING = 'Easy riding that brings the week to its load.'
/** The ride's title as the mock words it, by the language asked for. */
const RIDE_TITLE = {
  en: 'Benchmark ride',
  pt: 'Pedal de referência',
  es: 'Sesión de referencia en bici',
} as const
const LANGUAGES = ['en', 'pt', 'es'] as const

describe('why a benchmark ride is in its week', () => {
  // A server of its own: a running one keeps what the tests before applied.
  beforeEach(async () => {
    vi.resetModules()
    serve((await import('./backend.ts')).mockBackend)
  })

  const weekIn = async (address: string, language?: string) =>
    (
      await ask<PlanWeeks>(
        'GET',
        `${API}/plan/weeks?from=${WEEK}&to=2027-01-10`,
        address,
        undefined,
        language,
      )
    ).body.weeks[0]!

  it('is a sentence the server has words for, in the three languages', () => {
    expect(words).toContainEqual(REASON)
  })

  it.each([
    ['the athlete added', '/planning?plan=benchmark'],
    ['Generate planned', '/planning?plan=benchmark-planned'],
  ])(
    'is the ride’s own for one %s, in the week and on its page, in each language',
    async (_, address) => {
      for (const language of LANGUAGES) {
        const week = await weekIn(address, language)
        const rides = week.sessions.filter(
          (one) => one.title === RIDE_TITLE[language],
        )

        expect(rides, language).toHaveLength(1)
        // Its case is the easy rides' still: only the sentence is its own.
        expect(rides[0]!.reason).toEqual({
          case: 'fill',
          sentence: REASON[language],
        })
        // No other session of the week says it.
        expect(
          week.sessions.filter(
            (one) => one.reason.sentence === REASON[language],
          ),
        ).toEqual(rides)
        const { body: page } = await ask<PlannedSessionDetail>(
          'GET',
          `${API}/plan/sessions/${rides[0]!.id}`,
          address,
          undefined,
          language,
        )
        expect(page.reason).toEqual(rides[0]!.reason)
      }
    },
  )

  it('is the ride’s own in the preview of one added by hand, and once it is applied', async () => {
    const address = planning('running')
    const said = {
      week_start: WEEK,
      commands: [
        {
          type: 'add_session',
          day: '2027-01-09',
          start: '10:00',
          template: 'benchmark_ride',
        },
      ],
    }
    const isTheRide = (one: { title: string }) => one.title === RIDE_TITLE.en

    const preview = await ask<{
      token: string
      before: { sessions: PlanWeeks['weeks'][number]['sessions'] }
      after: { sessions: PlanWeeks['weeks'][number]['sessions'] }
    }>('POST', `${API}/commands/preview`, address, said)

    expect(preview.body.before.sessions.filter(isTheRide)).toEqual([])
    expect(
      preview.body.after.sessions.filter(isTheRide).map((one) => one.reason),
    ).toEqual([{ case: 'fill', sentence: REASON.en }])
    await ask('POST', `${API}/commands/apply`, address, {
      ...said,
      token: preview.body.token,
    })
    for (const language of LANGUAGES) {
      const week = await weekIn(address, language)
      expect(
        week.sessions
          .filter((one) => one.title === RIDE_TITLE[language])
          .map((one) => one.reason),
        language,
      ).toEqual([{ case: 'fill', sentence: REASON[language] }])
    }
  })

  it('is the ride’s own, and `fill`, for the long ride replaced by the ride, and the easy rides’ for an easy ride added beside it', async () => {
    const address = planning('running')
    const week = await weekIn(address)
    const long = week.sessions.find(
      (one) => one.sport === 'bike' && one.reason.case === 'long',
    )!
    expect(long.reason.sentence).toBe("The week's long ride.")
    const said = {
      week_start: WEEK,
      commands: [
        {
          type: 'replace_session',
          session: long.id,
          template: 'benchmark_ride',
        },
        {
          type: 'add_session',
          day: '2027-01-09',
          start: '10:00',
          template: 'bike_endurance_trainer',
          seconds: 3600,
        },
      ],
    }

    const preview = await ask<{
      after: { sessions: PlanWeeks['weeks'][number]['sessions'] }
    }>('POST', `${API}/commands/preview`, address, said)

    expect(preview.status).toBe(200)
    const after = preview.body.after.sessions
    expect(after.find((one) => one.id === long.id)).toMatchObject({
      title: RIDE_TITLE.en,
      reason: { case: 'fill', sentence: REASON.en },
    })
    // The easy ride added beside it is an easy ride still.
    const added = after.filter(
      (one) => !week.sessions.some((before) => before.id === one.id),
    )
    expect(added.map((one) => one.reason)).toEqual([
      { case: 'fill', sentence: EASY_RIDING },
    ])
    // Every other session of the week says what it said.
    for (const one of week.sessions.filter((other) => other.id !== long.id)) {
      expect(after.find((other) => other.id === one.id)!.reason).toEqual(
        one.reason,
      )
      expect(one.reason.sentence).not.toBe(REASON.en)
    }
  })

  it('is said of no session in a week with no ride', async () => {
    for (const scene of ['triathlon', 'benchmark-left-out']) {
      const week = await weekIn(`/planning?plan=${scene}`)

      expect(week.sessions.length, scene).toBeGreaterThan(0)
      expect(
        week.sessions.filter((one) => one.reason.sentence === REASON.en),
        scene,
      ).toEqual([])
    }
  })
})

describe('a benchmark ride in a week', () => {
  const weeksAt = async (address: string) =>
    (
      await ask<PlanWeeks>(
        'GET',
        `${API}/plan/weeks?from=${WEEK}&to=2027-01-10`,
        address,
      )
    ).body.weeks[0]!

  it('is one the athlete added, on its series’ FTP and not the plan’s', async () => {
    const address = '/planning?plan=benchmark'
    const week = await weeksAt(address)
    const ride = week.sessions.find((one) => one.title === 'Benchmark ride')!

    expect(week.edited).toBe(true)
    expect(ride).toMatchObject({ key: false, locked: true, seconds: 4500 })
    const { body: page } = await ask<PlannedSessionDetail>(
      'GET',
      `${API}/plan/sessions/${ride.id}`,
      address,
    )
    expect(page.benchmark).toMatchObject({ steady_w: 161, ftp_w: 230 })
    expect(page.steps).toMatchObject([
      { seconds: 600, target: [115, 138] },
      { seconds: 3600, target: [161, 161] },
      { seconds: 300, target: [104, 127] },
    ])
    const { body: options } = await ask<EditOptions>(
      'GET',
      `${API}/commands/options?week_start=${WEEK}`,
      address,
    )
    const takes = options.sessions.find((one) => one.id === ride.id)!.takes
    expect(takes).not.toContain('resize_session')
    expect(takes).not.toContain('change_level')
  })

  it('is added with neither a level nor a length, on the FTP of the series', async () => {
    const address = planning('running')
    const said = {
      week_start: WEEK,
      commands: [
        {
          type: 'add_session',
          day: '2027-01-09',
          start: '10:00',
          template: 'benchmark_ride',
        },
      ],
    }
    const preview = await ask<{ token: string }>(
      'POST',
      `${API}/commands/preview`,
      address,
      said,
    )
    expect(preview.status).toBe(200)
    const applied = await ask('POST', `${API}/commands/apply`, address, {
      ...said,
      token: preview.body.token,
    })
    expect(applied.status).toBe(200)

    const ride = (await weeksAt(address)).sessions.find(
      (one) => one.title === 'Benchmark ride',
    )!
    expect(ride).toMatchObject({ day: '2027-01-09', seconds: 4500 })
    const { body: page } = await ask<PlannedSessionDetail>(
      'GET',
      `${API}/plan/sessions/${ride.id}`,
      address,
    )
    expect(page.benchmark).toMatchObject({ steady_w: 175, ftp_w: 250 })
  })
})

describe('a benchmark ride Generate was asked for in a recovery week', () => {
  const LEFT_OUT =
    'This recovery week has no room for the benchmark ride, so it is planned without it.'

  const weekAt = async (address: string) =>
    (
      await ask<PlanWeeks>(
        'GET',
        `${API}/plan/weeks?from=${WEEK}&to=2027-01-10`,
        address,
      )
    ).body.weeks[0]!

  const isTheRide = (one: { title: string }) => one.title === 'Benchmark ride'

  it('is the engine’s on the Sunday, alone on its day, on the FTP of the running series', async () => {
    const address = '/planning?plan=benchmark-planned'
    const week = await weekAt(address)
    const ride = week.sessions.find(isTheRide)!

    expect(week).toMatchObject({
      kind: 'recovery',
      edited: false,
      benchmark_left_out: null,
    })
    expect(ride).toMatchObject({
      day: '2027-01-10',
      start: '07:00',
      seconds: 4500,
      sport: 'bike',
      environment: 'trainer',
      key: false,
      origin: 'engine',
      locked: false,
    })
    expect(week.sessions.filter((one) => one.day === ride.day)).toEqual([ride])
    expect(week.sessions.filter(isTheRide)).toHaveLength(1)
    expect((await seriesAt(address)).open).not.toBeNull()
    const { body: page } = await ask<PlannedSessionDetail>(
      'GET',
      `${API}/plan/sessions/${ride.id}`,
      address,
    )
    expect(page.benchmark).toMatchObject({ steady_w: 175, ftp_w: 250 })
  })

  it('is left out of a week with no room, which says so in a sentence the server has words for', async () => {
    const week = await weekAt('/planning?plan=benchmark-left-out')

    expect(week).toMatchObject({
      kind: 'recovery',
      edited: false,
      benchmark_left_out: LEFT_OUT,
    })
    expect(week.sessions.filter(isTheRide)).toEqual([])
    expect(words.map((one) => one.en)).toContain(LEFT_OUT)
  })

  it('is said left out by no other scene: not the one the athlete added, nor a week asked for none', async () => {
    for (const scene of ['benchmark', 'triathlon']) {
      const week = await weekAt(`/planning?plan=${scene}`)

      expect(week.benchmark_left_out, scene).toBeNull()
    }
  })
})
