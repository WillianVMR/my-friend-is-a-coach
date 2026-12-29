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
  SaidConditions,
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
