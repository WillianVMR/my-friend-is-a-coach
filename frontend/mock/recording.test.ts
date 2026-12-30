import {
  afterAll,
  beforeAll,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from 'vitest'
import type {
  ActivityDetail,
  ActivityRoute,
  ClimbRow,
  PlannedSessionDetail,
  Recording,
  RepeatRow,
} from '../src/api/types.ts'
import { mockBackend } from './backend.ts'

/**
 * The planned work and the climbs on the mock's recordings: each scene answers what its
 * comment promises, and its rows agree with what its charts show. The day is
 * set, and the last test asks for a year of weeks, since the mock invents by
 * the day.
 */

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
function read<Answer>(path: string, page: string): Answer {
  let body = ''
  handler(
    {
      method: 'GET',
      url: path,
      headers: { referer: `http://localhost:5174${page}` },
    },
    { setHeader: () => {}, end: (text: string) => (body = text) },
    () => {},
  )
  return JSON.parse(body) as Answer
}

function open(named: string, scene = '') {
  const page = `/calendar/activity/${named}${scene}`
  const activity = read<ActivityDetail>(`/api/v1/activities/${named}`, page)
  const recording = read<Recording>(
    `/api/v1/activities/${activity.id}/recording`,
    page,
  )
  return { activity, recording, page }
}

const verdicts = (rows: RepeatRow[]) => rows.map((row) => row.verdict)
const rises = (rows: RepeatRow[]) => rows.map((row) => row.hr_rise)

/** The mean of a chart's points inside a row, from the points wholly in it. */
function drawnIn(
  { seconds, point_seconds: each }: Recording,
  values: (number | null)[],
  { starts_at: from, ends_at: to }: Pick<RepeatRow, 'starts_at' | 'ends_at'>,
): number {
  const inside = values.filter(
    (value, index) =>
      value !== null &&
      seconds[index]! >= from! &&
      seconds[index]! + each <= to!,
  ) as number[]
  return inside.reduce((sum, value) => sum + value, 0) / inside.length
}

describe('the planned work on a recording of the mock', () => {
  it('has four repeats by power, each heart rate higher than the first', () => {
    const { activity, recording, page } = open('key-ride')
    const { work, power } = recording
    const session = read<PlannedSessionDetail>(
      `/api/v1/plan/sessions/${work!.session_id}`,
      page,
    )

    expect(activity.planned!.session_id).toBe(work!.session_id)
    expect(session.key).toBe(true)
    expect(work!.channel).toBe('power')
    expect(work!.repeats.map(({ number, of }) => [number, of])).toEqual([
      [1, 4],
      [2, 4],
      [3, 4],
      [4, 4],
    ])
    expect(verdicts(work!.repeats)).toEqual(['in', 'in', 'in', 'above'])
    const [first, ...others] = rises(work!.repeats)
    expect(first).toBeNull()
    for (const rise of others) expect(rise).toBeGreaterThan(0)
    for (const row of work!.repeats) {
      const drawn = drawnIn(recording, power!.mean, row)
      expect(Math.abs(drawn - row.held!)).toBeLessThan(2)
    }
  })

  it('has a run read by grade-adjusted pace, faster than the chart shows', () => {
    const { work, pace, ...recording } = open('key-run').recording

    expect(work!.channel).toBe('pace')
    expect(work!.pace_read!.case).toBe('grade_adjusted')
    expect(verdicts(work!.repeats)).toEqual(['above', 'above', 'above', 'in'])
    for (const row of work!.repeats) {
      const drawn = drawnIn({ work, pace, ...recording }, pace!.mean, row)
      expect(Math.abs(drawn / 1.04 - row.held!)).toBeLessThan(2)
    }
  })

  it('gives short repeats a heart rate at the end and no rise', () => {
    const { work } = open('key-ride', '?recording=short').recording

    expect(work!.repeats).toHaveLength(6)
    for (const row of work!.repeats) {
      expect(row.seconds).toBeLessThan(work!.hr_rise_min_seconds)
      expect(row.hr_end).not.toBeNull()
      expect(row.hr_rise).toBeNull()
    }
  })

  it('does not find the fourth repeat of the ride cut short', () => {
    const { work } = open('cut-short').recording

    expect(work!.repeats.map((row) => row.found)).toEqual([
      true,
      true,
      true,
      false,
    ])
    expect(work!.repeats[3]).toMatchObject({
      low: 220,
      high: 235,
      starts_at: null,
      held: null,
      hr_end: null,
    })
  })

  it('flags the second repeat, and lists why on the page', () => {
    const { activity, recording } = open('key-ride', '?recording=flagged')

    expect(recording.work!.repeats[1]!.flagged).toBe(true)
    expect(recording.flags).toEqual(activity.flags)
    expect(activity.flags.map((flag) => flag.kind)).toContain('hr_dropout')
  })

  it("says why a swim's work is not measured", () => {
    const { work } = open('key-swim').recording

    expect(work).toMatchObject({
      channel: null,
      unmeasured: { case: 'swim' },
      repeats: [],
    })
  })

  it.each(['not-fetched', 'refused', 'none'])(
    'has no work where nothing is drawn: %s',
    (scene) => {
      const { recording } = open('key-ride', `?recording=${scene}`)
      expect(recording.seconds).toEqual([])
      expect(recording.work).toBeNull()
    },
  )

  it('has no work on an activity that carried out no key session', () => {
    const day = 20_812 // 25 December 2026, a Friday: its Saturday ride is the next day.
    const ride = `019ab2c0-0000-7000-8000-${String((day + 1) * 10).padStart(12, '0')}`
    const { activity, recording } = open(ride)
    expect(activity.name).toBe('Long ride with the Saturday group')
    expect(recording.state).toBe('drawn')
    expect(recording.work).toBeNull()
  })

  it('keeps its promises in every week of a year', () => {
    // Back in time: the plan the mock keeps is of the first week it was asked for.
    for (let week = 1; week <= 52; week += 1) {
      vi.setSystemTime(Date.UTC(2026, 11, 30 - 7 * week, 12))
      const rows = (named: string, scene?: string) =>
        open(named, scene).recording.work!.repeats
      expect(verdicts(rows('key-ride'))).toEqual(['in', 'in', 'in', 'above'])
      expect(verdicts(rows('key-run'))).toEqual([
        'above',
        'above',
        'above',
        'in',
      ])
      expect(rows('cut-short').map((row) => row.found)).toEqual([
        true,
        true,
        true,
        false,
      ])
      expect(rows('key-ride', '?recording=short')).toHaveLength(6)
      expect(rows('key-ride', '?recording=flagged')[1]!.flagged).toBe(true)
      expect(open('key-swim').recording.work!.unmeasured!.case).toBe('swim')
    }
  })
})

/** A chart's readings at the points that lie wholly inside a climb. */
const inside = (
  { seconds, point_seconds: each }: Recording,
  values: (number | null)[],
  { starts_at: from, ends_at: to }: ClimbRow,
) =>
  values.filter(
    (value, index) =>
      value !== null && seconds[index]! >= from && seconds[index]! + each <= to,
  ) as number[]

/** Each climb's numbers, against each other and against what the charts show. */
function agrees(recording: Recording) {
  const { climbs, min_length_m, min_gradient_percent } = recording.climbs!
  const { power, pace, heart_rate, altitude, distance_m } = recording
  for (const row of climbs) {
    expect(row.length_m).toBeGreaterThanOrEqual(min_length_m)
    expect(row.gradient_percent).toBeGreaterThanOrEqual(min_gradient_percent)
    expect(row.seconds).toBe(row.ends_at - row.starts_at)
    expect((100 * row.gain_m) / row.length_m).toBeCloseTo(
      row.gradient_percent,
      0,
    )
    const anHour = (3_600 * row.gain_m) / row.seconds
    expect(Math.abs(anHour - row.climb_rate_m_per_h)).toBeLessThan(12)

    // The box sits on the hill: from its foot to its top,
    // give or take the point its first or last second is in.
    const heights = inside(recording, altitude!, row)
    expect(Math.abs(heights[0]! - row.from_altitude_m)).toBeLessThan(7)
    expect(Math.abs(heights.at(-1)! - row.to_altitude_m)).toBeLessThan(7)
    expect(Math.max(...heights)).toBeLessThan(row.to_altitude_m + 7)
    const way = inside(recording, distance_m!, row)
    const each = recording.point_seconds * 4
    const gone = way.at(-1)! - way[0]!
    expect(row.length_m - gone).toBeGreaterThanOrEqual(-10)
    expect(row.length_m - gone).toBeLessThan(3 * each)

    const beats = drawnIn(recording, heart_rate!.mean, row)
    expect(Math.abs(beats - row.heart_rate!)).toBeLessThan(2)
    if (power === null) expect(row.power).toBeNull()
    else {
      const watts = drawnIn(recording, power.mean, row)
      expect(Math.abs(watts - row.power!)).toBeLessThan(3)
    }
    if (pace === null) expect(row.pace).toBeNull()
    else {
      const held = drawnIn(recording, pace.mean, row)
      expect(Math.abs(held - row.pace!)).toBeLessThan(12)
    }
  }
}

/** The gradients, against the heights and the distances the charts show. */
function slopes(recording: Recording) {
  const { gradient_percent, gradient_window_m, altitude, distance_m } =
    recording
  expect(gradient_window_m).toBe(100)
  expect(gradient_percent).toHaveLength(recording.seconds.length)
  gradient_percent!.forEach((one, index) => {
    expect(one === null).toBe(distance_m![index] === null)
    expect(Number.isInteger(one ?? 0)).toBe(true)
  })
  for (const row of recording.climbs!.climbs) {
    expect(
      Math.abs(row.end_distance_m - row.start_distance_m - row.length_m),
    ).toBeLessThanOrEqual(1)
    // Its points on the road climb as steeply, on average, as the row says.
    const on = gradient_percent!.filter((one, index) => {
      const at = distance_m![index] ?? null
      return (
        one !== null &&
        at !== null &&
        at >= row.start_distance_m &&
        at <= row.end_distance_m
      )
    }) as number[]
    const mean = on.reduce((sum, one) => sum + one, 0) / on.length
    expect(Math.abs(mean - row.gradient_percent)).toBeLessThan(1)
    // And the box on the profile starts at the height of the road there.
    const start = distance_m!.findIndex(
      (at) => at !== null && at >= row.start_distance_m,
    )
    expect(Math.abs(altitude![start]! - row.from_altitude_m)).toBeLessThan(7)
  }
}

describe('the gradients of a recording of the mock', () => {
  it.each(['long-ride', 'key-run', 'long-ride?recording=flat'])(
    'are given at each point of %s',
    (address) => {
      const [named, scene] = address.split('?')
      const { recording } = open(named!, scene && `?${scene}`)
      slopes(recording)
    },
  )

  it('go down as well as up on the long ride, and stay low on the flat one', () => {
    const of = (scene = '') =>
      open('long-ride', scene).recording.gradient_percent!.filter(
        (one) => one !== null,
      )
    expect(Math.min(...of())).toBeLessThan(-1)
    expect(Math.max(...of())).toBeGreaterThan(3)
    expect(Math.max(...of('?recording=flat').map(Math.abs))).toBeLessThan(3)
  })

  it.each([
    'steady-ride',
    'key-ride',
    'key-swim',
    'long-ride?recording=none',
    'long-ride?recording=refused',
    'long-ride?recording=not-fetched',
  ])('are not there on %s', (address) => {
    const [named, scene] = address.split('?')
    const { recording } = open(named!, scene && `?${scene}`)
    expect(recording.gradient_percent).toBeNull()
    expect(recording.gradient_window_m).toBeNull()
  })
})

describe('the climbs of a recording of the mock', () => {
  it("has a ride's one long climb, with power", () => {
    const { recording } = open('long-ride')

    expect(recording.climbs!.climbs).toHaveLength(1)
    const [row] = recording.climbs!.climbs
    expect(row).toMatchObject({ pace: null, flagged: false })
    expect(row!.power).not.toBeNull()
    expect(row!.gain_m).toBeGreaterThan(350)
    agrees(recording)
  })

  it('leaves a stop at the summit out of the climb', () => {
    const { recording } = open('long-ride')
    const [row] = recording.climbs!.climbs

    // Nothing was recorded for minutes at the top: the box ends as that begins.
    const { seconds, altitude, point_seconds: each } = recording
    const silent = seconds.filter((_, index) => altitude![index] === null)
    expect(silent.length * each).toBeGreaterThan(300)
    expect(Math.abs(silent[0]! - row!.ends_at)).toBeLessThanOrEqual(each)
    expect(row!.climb_rate_m_per_h).toBeGreaterThan(600)
  })

  it('has no power where the ride has none', () => {
    const { recording } = open('long-ride', '?sports=confirmed')

    expect(recording.climbs!.climbs.map((row) => row.power)).toEqual([null])
    agrees(recording)
  })

  it('has none on a flat ride, which is not the same as not looked for', () => {
    const { recording } = open('long-ride', '?recording=flat')

    expect(recording.altitude).not.toBeNull()
    expect(recording.climbs).toEqual({
      climbs: [],
      min_length_m: 500,
      min_gradient_percent: 3,
    })
  })

  it('flags the climb, and lists why on the page', () => {
    const { activity, recording } = open('long-ride', '?recording=flagged')

    expect(recording.climbs!.climbs.map((row) => row.flagged)).toEqual([true])
    expect(recording.flags).toEqual(activity.flags)
    expect(activity.flags.map((flag) => flag.kind)).toContain('hr_dropout')
  })

  it("has a run's low hills, with a pace and no power", () => {
    const { recording } = open('key-run')

    expect(recording.climbs!.climbs.length).toBeGreaterThan(0)
    for (const row of recording.climbs!.climbs) {
      expect(row.power).toBeNull()
      expect(row.pace).not.toBeNull()
    }
    agrees(recording)
  })

  it.each([
    'key-ride',
    'key-swim',
    'key-ride?recording=refused',
    'long-ride?recording=none',
    'long-ride?recording=not-fetched',
  ])('were not looked for on %s', (address) => {
    const [named, scene] = address.split('?')
    const { recording } = open(named!, scene && `?${scene}`)
    expect(recording.climbs).toBeNull()
  })

  it('keep their promises from week to week', () => {
    // An activity's invented length comes round again every five weeks.
    for (let week = 1; week <= 10; week += 1) {
      vi.setSystemTime(Date.UTC(2026, 11, 30 - 7 * week, 12))
      const ride = open('long-ride').recording
      const run = open('key-run').recording
      expect(ride.climbs!.climbs).toHaveLength(1)
      expect(run.climbs!.climbs.length).toBeGreaterThan(0)
      agrees(ride)
      agrees(run)
    }
  })
})

describe('the route', () => {
  function routeAt(named: string, scene = '') {
    const { activity, recording, page } = open(named, scene)
    const path = `/api/v1/activities/${activity.id}/route`
    return { activity, recording, route: read<ActivityRoute>(path, page) }
  }

  it.each(['key-ride', 'steady-ride'])(
    'of %s is of a virtual road, with nothing of climbs',
    (named) => {
      const { activity, recording, route } = routeAt(named)

      expect([activity.type, activity.indoor]).toEqual(['VirtualRide', true])
      expect([recording.route_offered, recording.altitude]).toEqual([
        true,
        null,
      ])
      expect([route.state, route.virtual]).toEqual(['drawn', true])
      expect([route.shares_the_points, route.climbs]).toEqual([true, null])
      expect(route.east_m).toHaveLength(recording.seconds.length)
      // Its world has no map.
      expect([route.latitude_deg, route.longitude_deg]).toEqual([null, null])
    },
  )

  it.each(['long-ride', 'key-run'])('of %s is of a real road', (named) => {
    const { recording, route } = routeAt(named)

    expect(recording.route_offered).toBe(true)
    expect([route.state, route.virtual]).toEqual(['drawn', false])
    const holes = (values: (number | null)[]) =>
      values.map((one) => one === null)
    for (const [degrees, metres, corner] of [
      [route.latitude_deg!, route.north_m, 30],
      [route.longitude_deg!, route.east_m, -40],
    ] as const) {
      expect(holes(degrees)).toEqual(holes(metres))
      // At sea, whoever looks at it.
      expect(Math.min(...degrees.filter((one) => one !== null))).toBe(corner)
    }
  })

  it('is not offered in a pool', () => {
    const { recording, route } = routeAt('key-swim')

    expect(recording.route_offered).toBe(false)
    expect([route.state, route.virtual]).toEqual(['indoors', false])
  })
})
