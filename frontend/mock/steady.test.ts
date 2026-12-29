import {
  afterAll,
  beforeAll,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from 'vitest'
import type { ActivityDetail, Recording, SteadyWork } from '../src/api/types.ts'
import { mockBackend } from './backend.ts'
import { readWords } from './words.ts'

/** The steady work of the mock: each scene answers what its comment promises. */

type Handler = (request: object, response: object, next: () => void) => void
let handler: Handler

beforeAll(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  const { configureServer } = mockBackend()
  const server = {
    middlewares: { use: (given: Handler) => (handler = given) },
  }
  ;(configureServer as unknown as (server: object) => void)(server)
})
beforeEach(() => vi.setSystemTime('2026-12-30T12:00:00Z'))
afterAll(() => vi.useRealTimers())

/** What the mock answers a page that is open at `page`. */
function read<Answer>(path: string, page: string, language = 'en'): Answer {
  let body = ''
  handler(
    {
      method: 'GET',
      url: path,
      headers: {
        referer: `http://localhost:5174${page}`,
        'accept-language': language,
      },
    },
    { setHeader: () => {}, end: (text: string) => (body = text) },
    () => {},
  )
  return JSON.parse(body) as Answer
}

const steadyOf = (named: string, scene = '', language?: string) =>
  read<SteadyWork>(
    `/api/v1/activities/${named}/steady`,
    `/calendar/activity/${named}${scene}`,
    language,
  )

describe('the steady work of the mock', () => {
  it.each(['', '?steady=measured', '?steady=a-scene-there-is-not'])(
    'is measured on a ride on the trainer at %j',
    (scene) => {
      const activity = read<ActivityDetail>(
        '/api/v1/activities/steady-ride',
        '/calendar/activity/steady-ride',
      )
      const steady = steadyOf('steady-ride', scene)

      expect(activity).toMatchObject({ sport: 'bike', indoor: true })
      expect(steady).toMatchObject({
        state: 'measured',
        sentence: null,
        direction: 'fell',
      })
      expect(steady.decoupling_percent).toBeGreaterThan(0)
      expect(steady.change_percent).toBe(steady.decoupling_percent)
      expect(steady.first!.heart_rate_bpm).toBeLessThan(
        steady.second!.heart_rate_bpm,
      )
      expect(steady.starts_seconds).toBeLessThan(steady.ends_seconds!)
      expect(steady.ends_seconds).toBeLessThan(activity.moving_seconds!)
    },
  )

  it('is drawn as a steady ride, near the averages of its halves', () => {
    const steady = steadyOf('steady-ride')
    const { seconds, point_seconds, flags, power, heart_rate } =
      read<Recording>(
        '/api/v1/activities/steady-ride/recording',
        '/calendar/activity/steady-ride',
      )
    const [from, to] = [steady.starts_seconds!, steady.ends_seconds!]
    const middle = (from + to) / 2
    // In some weeks the mock flags a stretch of it, as a real check would.
    const isFlagged = (second: number) =>
      flags.some(
        (flag) =>
          flag.start_seconds < second + point_seconds &&
          flag.end_seconds >= second,
      )
    const between = (
      values: (number | null)[],
      start: number,
      end: number,
    ): number[] =>
      values.filter(
        (value, index): value is number =>
          value !== null &&
          !isFlagged(seconds[index]!) &&
          seconds[index]! >= start &&
          seconds[index]! < end,
      )
    const mean = (values: number[]) =>
      values.reduce((sum, value) => sum + value, 0) / values.length

    for (const watts of between(power!.mean, from, to)) {
      expect(Math.abs(watts / steady.first!.power_watts - 1)).toBeLessThan(0.1)
    }
    for (const [half, start, end] of [
      [steady.first!, from, middle],
      [steady.second!, middle, to],
    ] as const) {
      const beats = mean(between(heart_rate!.mean, start, end))
      expect(Math.abs(beats - half.heart_rate_bpm)).toBeLessThan(1)
    }
  })

  it('rose in the scene of a number below zero', () => {
    const steady = steadyOf('steady-ride', '?steady=rose')

    expect(steady.direction).toBe('rose')
    expect(steady.decoupling_percent).toBeLessThan(0)
    expect(steady.change_percent).toBe(-steady.decoupling_percent!)
  })

  it.each([
    ['too-short', 'The steady part of this ride is too short to measure.'],
    ['not-steady', 'The power of this ride was not steady enough to measure.'],
    [
      'holes',
      "Too much of this ride's recording is missing or flagged to measure its steady work.",
    ],
    [
      'no-heart-rate',
      'This ride has no heart rate, so its steady work is not measured.',
    ],
    [
      'no-power',
      'This ride has no measured power, so its steady work is not measured.',
    ],
    ['not-fetched', "The activity's recording is not fetched yet."],
  ])("says why at %s, in the server's words", (scene, sentence) => {
    const worded = readWords().find(({ en }) => en === sentence)

    expect(steadyOf('steady-ride', `?steady=${scene}`)).toEqual({
      state: 'not_measured',
      sentence,
      decoupling_percent: null,
      direction: null,
      change_percent: null,
      starts_seconds: null,
      ends_seconds: null,
      first: null,
      second: null,
    })
    expect(worded).toBeDefined()
    expect(steadyOf('steady-ride', `?steady=${scene}`, 'pt').sentence).toBe(
      worded!.pt,
    )
  })

  it.each([
    ['not-fetched', "The activity's recording is not fetched yet."],
    ['refused', "Intervals.icu did not give this activity's recording."],
    ['none', 'This activity has no recording.'],
  ])('follows a recording that is %s, unless told otherwise', (scene, why) => {
    const { state, sentence } = steadyOf('steady-ride', `?recording=${scene}`)
    expect([state, sentence]).toEqual(['not_measured', why])

    expect(
      steadyOf('steady-ride', `?recording=${scene}&steady=measured`).state,
    ).toBe('measured')
  })

  it('has none on anything but a ride on the trainer, whatever the scene', () => {
    for (const scene of ['', '?steady=measured', '?steady=too-short']) {
      expect(steadyOf('key-run', scene).state).toBe('none')
      expect(steadyOf('key-swim', scene).state).toBe('none')
    }
  })
})
