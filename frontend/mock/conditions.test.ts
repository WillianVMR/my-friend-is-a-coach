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
  ActivityConditions,
  ActivityDetail,
  Calendar,
  Compliance,
  ConditionsLog,
  Distribution,
  Profile,
  SaidConditions,
  Volume,
  WellnessTrend,
} from '../src/api/types.ts'
import { mockBackend } from './backend.ts'

/** The mock's conditions: what each scene promises, and that what is said is kept. */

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
function ask<Answer>(
  method: string,
  path: string,
  page: string,
  sent?: unknown,
  language = 'en',
): { status: number; body: Answer } {
  let body = ''
  const response = {
    statusCode: 0,
    setHeader: () => {},
    end: (text: string) => (body = text),
  }
  handler(
    {
      method,
      url: path,
      headers: {
        referer: `http://localhost:5174${page}`,
        'accept-language': language,
      },
      setEncoding: () => {},
      on: (event: string, tell: (chunk?: string) => void) => {
        if (event === 'data') tell(JSON.stringify(sent))
        else tell()
      },
    },
    response,
    () => {},
  )
  return { status: response.statusCode, body: JSON.parse(body) as Answer }
}

const pageOf = (id: string, scene = '') => `/calendar/activity/${id}${scene}`
const read = (id: string, scene = '') =>
  ask<ActivityDetail>('GET', `/api/v1/activities/${id}`, pageOf(id, scene)).body
const say = <Answer = ActivityConditions>(
  id: string,
  scene: string,
  sent: SaidConditions,
  language?: string,
) =>
  ask<Answer>(
    'PUT',
    `/api/v1/activities/${id}/conditions`,
    pageOf(id, scene),
    sent,
    language,
  )

const NOTHING: SaidConditions = {
  hot: null,
  at_altitude: null,
  temperature_c: null,
}

describe('the scenes of the conditions', () => {
  it.each([
    ['?conditions=weather', 'weather', 812, null, null],
    ['?conditions=typed', 'typed', 812, 'hand', null],
    ['?conditions=marked', 'device', 2350, 'check_in', 'hand'],
    ['?conditions=number', 'weather', 2140, 'number', 'number'],
    ['?conditions=indoors', 'device', null, null, null],
    ['?conditions=none', null, null, null, null],
  ])(
    'answers "%s" as its comment says',
    (scene, source, altitude, hot, atAltitude) => {
      const { conditions } = read('long-ride', scene)
      expect(conditions.temperature_source).toBe(source)
      expect(conditions.temperature_c === null).toBe(source === null)
      expect(conditions.altitude_m).toBe(altitude)
      expect(conditions.hot.by).toBe(hot)
      expect(conditions.at_altitude.by).toBe(atAltitude)
    },
  )

  it('gives a ride and a run outdoors a temperature and an altitude, and the trainer none', () => {
    for (const id of ['long-ride', 'key-run']) {
      const { conditions } = read(id)
      expect(conditions.temperature_source).toBe('device')
      expect(conditions.altitude_m).not.toBeNull()
      expect(conditions.said).toEqual(NOTHING)
    }
    expect(read('cut-short').conditions).toMatchObject({
      temperature_c: null,
      altitude_m: null,
    })
  })
})

describe('what is said of the conditions', () => {
  it('lets the hand win both ways, and keeps it by scene', () => {
    const scene = '?conditions=marked'
    const removed = say('long-ride', scene, { ...NOTHING, hot: false })
    expect(removed.status).toBe(200)
    expect(removed.body.hot).toEqual({
      marked: false,
      by: null,
      removed: true,
    })
    expect(read('long-ride', scene).conditions).toEqual(removed.body)
    // Nothing else marks it hot here, so nothing was removed.
    expect(say('long-ride', '', { ...NOTHING, hot: false }).body.hot).toEqual({
      marked: false,
      by: null,
      removed: false,
    })
    expect(say('long-ride', scene, NOTHING).body.hot.by).toBe('check_in')
  })

  it("gives the device's temperature again once the typed one is taken back", () => {
    const scene = '?conditions=typed'
    const { body } = say('long-ride', scene, { ...NOTHING, hot: true })
    expect(body.temperature_source).toBe('device')
    const typed = say('long-ride', scene, { ...NOTHING, temperature_c: -4 })
    expect(typed.body).toMatchObject({
      temperature_c: -4,
      temperature_source: 'typed',
    })
  })

  it('marks a workout hot once heat is a reason in its check-in', () => {
    const page = pageOf('key-run')
    ask('PUT', '/api/v1/activities/key-run/check-in', page, {
      rating: { effort: 8, feel: 'poor', reasons: ['heat'] },
    })
    expect(read('key-run').conditions.hot.by).toBe('check_in')
  })

  it.each([
    [24.5, 'en', 'A temperature is a whole number from -40 to 60'],
    [61, 'pt', 'Uma temperatura é um número inteiro de -40 a 60'],
    [-41, 'es', 'Una temperatura es un número entero de -40 a 60'],
  ])('refuses %d in %s', (celsius, language, detail) => {
    const { status, body } = say<{ detail: string }>(
      'long-ride',
      '',
      { ...NOTHING, temperature_c: celsius },
      language,
    )
    expect(status).toBe(422)
    expect(body.detail).toBe(detail)
  })

  it('refuses on a copy set aside, which has no mark', () => {
    const copy = ask<Calendar>(
      'GET',
      '/api/v1/calendar?from=2026-12-01&to=2026-12-31',
      '/calendar',
    )
      .body.weeks.flatMap((week) => week.days.flatMap((day) => day.activities))
      .find((one) => !one.counts)!
    const { conditions } = read(copy.id, '?conditions=marked')
    expect(conditions.altitude_m).toBe(2350)
    expect(conditions.hot.marked || conditions.at_altitude.marked).toBe(false)
    const { status, body } = say<{ detail: string }>(copy.id, '', {
      ...NOTHING,
      hot: true,
    })
    expect(status).toBe(409)
    expect(body.detail).toBe(
      'This recording is set aside. Mark the one that counts',
    )
  })
})

describe('the log of heat and altitude', () => {
  const stats = <Answer>(read: string, scene = '') =>
    ask<Answer>('GET', `/api/v1/stats/${read}`, `/statistics${scene}`).body
  const log = (weeks: number, scene = '') =>
    stats<ConditionsLog>(`conditions?weeks=${weeks}`, scene)

  it('shows every way a session is marked and every source, newest first', () => {
    const { sessions, ...rest } = log(12)
    expect(rest).toMatchObject({
      hot_from_c: 30,
      altitude_from_m: 1800,
      at_altitude: { days_14: 1, days_28: 2 },
    })
    expect(new Set(sessions.map((one) => one.hot.by))).toEqual(
      new Set(['hand', 'check_in', 'number', null]),
    )
    expect(new Set(sessions.map((one) => one.at_altitude.by))).toEqual(
      new Set(['hand', 'number', null]),
    )
    expect(new Set(sessions.map((one) => one.temperature_source))).toEqual(
      new Set(['typed', 'weather', 'device']),
    )
    const starts = sessions.map((one) => one.start)
    expect(starts).toEqual(starts.toSorted().reverse())
    expect(log(26).sessions.length).toBeGreaterThan(sessions.length)
    expect(log(52).sessions.length).toBeGreaterThan(log(26).sessions.length)
  })

  it("agrees with each session's own page", () => {
    for (const one of log(52).sessions) {
      const { conditions, name } = read(one.activity_id)
      expect(name).toBe(one.name)
      expect(conditions.hot.by).toBe(one.hot.by)
      expect(conditions.at_altitude.by).toBe(one.at_altitude.by)
      expect(conditions.temperature_c).toBe(one.temperature_c)
      expect(conditions.altitude_m).toBe(one.altitude_m)
    }
  })

  it('is counted by the weeks and said of the nights after', () => {
    const { sessions } = log(12)
    const high = sessions.filter((one) => one.at_altitude.marked)
    const { weeks } = stats<Volume>('volume?weeks=12')
    const sum = (kind: 'hot' | 'at_altitude') =>
      weeks.reduce((all, week) => all + week.marked[kind], 0)
    expect(sum('hot')).toBe(sessions.filter((one) => one.hot.marked).length)
    expect(sum('at_altitude')).toBe(high.length)

    const marks = weeks.map((week) => week.marked)
    const { weeks: planned } = stats<Compliance>('compliance?weeks=12')
    expect(planned.map((week) => week.marked)).toEqual(marks)
    const { weeks: zones } = stats<Distribution>('distribution?weeks=12')
    expect(zones.map((week) => week.marked)).toEqual(marks)
    expect(zones.map((week) => week.heart_rate_note !== null)).toEqual(
      marks.map((one) => one.hot + one.at_altitude > 0),
    )

    const { days } = stats<WellnessTrend>('wellness?days=90')
    const after = days.flatMap((day, index) =>
      day.after_altitude ? [days[index - 1]!.day] : [],
    )
    expect(after.toReversed()).toEqual(high.map((one) => one.day))
  })

  it('is empty by its scene, with no number and no mark anywhere', () => {
    const none = '?conditions-log=none'
    expect(log(52, none)).toMatchObject({
      hot_from_c: null,
      altitude_from_m: null,
      hot: { days_14: 0, days_28: 0 },
      sessions: [],
    })
    const { weeks } = stats<Volume>('volume?weeks=12', none)
    expect(
      weeks.every((week) => week.marked.hot + week.marked.at_altitude === 0),
    ).toBe(true)
  })

  it('follows the numbers saved in Settings, which refuse in the server’s sentences', () => {
    const save = (numbers: object, language = 'en') =>
      ask<Profile & { detail: string }>(
        'PUT',
        '/api/v1/athlete',
        '/settings',
        { sports: ['bike'], hr_weighting: null, ...numbers },
        language,
      )
    const both = { hot_from_c: 61, altitude_from_m: 0 }
    expect(save(both)).toMatchObject({
      status: 422,
      body: {
        detail:
          'The temperature a session counts as hot from is a whole number from -40 to 60',
      },
    })
    expect(save({ ...both, hot_from_c: 28.5 }).status).toBe(422)
    expect(save({ ...both, hot_from_c: null }, 'pt').body.detail).toBe(
      'A altitude a partir da qual um treino conta como treino em altitude é um número inteiro de 1 a 9000',
    )

    const none = { hot_from_c: null, altitude_from_m: null }
    expect(save(none).body).toMatchObject(none)
    const { sessions, hot_from_c } = log(52)
    expect(hot_from_c).toBeNull()
    expect(sessions.some((one) => one.hot.by === 'number')).toBe(false)
    expect(sessions.some((one) => one.hot.by === 'hand')).toBe(true)
    save({ hot_from_c: 30, altitude_from_m: 1800 })
  })
})
