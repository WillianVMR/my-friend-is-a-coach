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
  Calendar,
  CheckIn,
  PlannedSessionDetail,
} from '../src/api/types.ts'
import { mockBackend } from './backend.ts'
import words from './words.json' with { type: 'json' }

/** The mock's check-in: what each scene promises, and that what is said is kept. */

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
      headers: { referer: `http://localhost:5174${page}` },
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

const PAGE = '/calendar/activity/cut-short'
const PATH = '/api/v1/activities/cut-short/check-in'

describe('the scenes of the check-in', () => {
  it.each([
    ['', 'none', null],
    ['?check-in=asked', 'asked', null],
    ['?check-in=given', 'given', 7],
    ['?check-in=badly', 'given', 9],
    ['?check-in=hard', 'given', 9],
    ['?check-in=aside', 'set_aside', null],
    ['?check-in=none', 'none', null],
  ])('answers "%s" as its comment says', (scene, state, effort) => {
    const { body } = ask<CheckIn>('GET', PATH, PAGE + scene)
    expect(body.state).toBe(state)
    expect(body.rating.answer?.effort ?? null).toBe(effort)
    expect(body.rating.reason_at_once).toBe(true)
  })

  it('says under "hard" that the session does not count, until the effort is lower', () => {
    const page = `${PAGE}?check-in=hard`
    const kept = 'Kept with this workout. It changes nothing in your plan.'
    expect(ask<CheckIn>('GET', PATH, page).body.changes).toBe(
      'Rated 9 or 10 for effort, so this session does not count towards the next level.',
    )
    const rating = { effort: 8, feel: 'good', reasons: [] }
    expect(ask<CheckIn>('PUT', PATH, page, { rating }).body.changes).toBe(kept)
    expect(
      ask<CheckIn>('GET', PATH, `${PAGE}?check-in=badly`).body.changes,
    ).toBe(kept)
  })

  it('refuses on a copy set aside, and an answer that is none', () => {
    const aside = ask<{ detail: string }>(
      'DELETE',
      PATH,
      `${PAGE}?check-in=aside`,
    )
    expect(aside.status).toBe(409)
    expect(aside.body.detail).toBe(
      'This recording is set aside. Answer on the one that counts',
    )
    const nothing = { effort: null, feel: null, reasons: [] }
    expect(ask('PUT', PATH, PAGE, { rating: nothing }).status).toBe(422)
  })

  it('says what was taken beside the range of the session it carried out', () => {
    const { body } = ask<CheckIn>('GET', PATH, `${PAGE}?check-in=fuel`)
    const activity = ask<ActivityDetail>(
      'GET',
      '/api/v1/activities/cut-short',
      PAGE,
    ).body
    expect(body.state).toBe('given')
    expect(body.groups).toEqual(['rating', 'fuel'])
    expect(body.fuel.answer).toEqual({ carbs_g: 90, gut: 3 })
    expect(body.fuel.taken_g_per_hour).toBe(
      Math.round((90 * 3600) / activity.moving_seconds!),
    )
    expect(body.fuel.target).toMatchObject({
      kind: 'range',
      low_g_per_hour: 30,
      high_g_per_hour: 60,
    })
    // What the page of that session says of itself.
    expect(
      ask<PlannedSessionDetail>(
        'GET',
        `/api/v1/plan/sessions/${activity.planned!.session_id}`,
        '/calendar',
      ).body.fuel,
    ).toEqual(body.fuel.target)
  })

  it.each([
    ['key-swim', 'not_in_water'],
    ['key-run', 'optional'],
    ['long-ride&plan=triathlon', undefined],
  ])('gives %s its own target, or none', (named, kind) => {
    const [id, ...plan] = named.split('&')
    const { fuel } = ask<CheckIn>(
      'GET',
      `/api/v1/activities/${id}/check-in`,
      `/calendar/activity/${id}?${['check-in=fuel', ...plan].join('&')}`,
    ).body
    expect(fuel.answer).toEqual({ carbs_g: 90, gut: 3 })
    expect(fuel.target?.kind).toBe(kind)
  })

  it('does not take what was logged alone for an answer', () => {
    const page = `${PAGE}?check-in=fuel-alone`
    const { body } = ask<CheckIn>('GET', PATH, page)
    expect(body).toMatchObject({
      state: 'none',
      rating: { answer: null },
      fuel: { answer: { carbs_g: 90, gut: 3 } },
      answered_at: null,
      changes: null,
    })
    expect(ask<CheckIn>('DELETE', PATH, page).body.fuel).toMatchObject({
      answer: null,
      taken_g_per_hour: null,
    })
  })

  it('marks a workout hot for heat among its reasons, and not for fuel alone', () => {
    const page = `${PAGE}?check-in=asked`
    const hot = () =>
      ask<ActivityDetail>('GET', '/api/v1/activities/cut-short', page).body
        .conditions.hot
    const before = hot()
    expect(before).toMatchObject({ marked: false })
    const fuel = { carbs_g: 90, gut: null }
    const rating = { effort: 5, feel: 'poor', reasons: ['heat'] }

    ask('PUT', PATH, page, { rating: null, fuel })
    expect(hot()).toEqual(before)
    ask('PUT', PATH, page, { rating, fuel })
    expect(hot()).toMatchObject({ marked: true, by: 'check_in' })
    ask('DELETE', PATH, page)
    expect(hot()).toEqual(before)
  })

  it("refuses what was taken in the server's words", () => {
    const refused = (sent: object) => {
      const { status, body } = ask<{ detail: string }>('PUT', PATH, PAGE, sent)
      expect(status).toBe(422)
      expect(words.map((one) => one.en)).toContain(body.detail)
      return body.detail
    }
    expect(refused({ fuel: { carbs_g: 2001, gut: 11 } })).toMatch(/grams/)
    for (const carbs_g of [50.5, -5]) {
      expect(refused({ fuel: { carbs_g, gut: null } })).toBe(
        'The carbohydrate taken is a whole number of grams from 0 to 2000',
      )
    }
    expect(refused({ fuel: { carbs_g: 0, gut: 11 } })).toMatch(/gut/)
    expect(refused({ rating: null, fuel: null })).toMatch(/log what you took/)
  })

  it("keeps what is said, so a card's link goes and comes back", () => {
    const calendar = () =>
      ask<Calendar>(
        'GET',
        '/api/v1/calendar?from=2026-12-01&to=2026-12-31',
        '/calendar',
      ).body.weeks.flatMap((week) => week.days.flatMap((day) => day.activities))
    const asked = calendar().find((one) => one.check_in === 'asked')!
    const path = `/api/v1/activities/${asked.id}/check-in`
    const page = `/calendar/activity/${asked.id}`
    const said = () => calendar().find((one) => one.id === asked.id)?.check_in

    const rating = { effort: 4, feel: 'good', reasons: [] }
    expect(
      ask<CheckIn>('PUT', path, page, { rating }).body.rating.answer,
    ).toEqual(rating)
    expect(said()).toBe('given')
    expect(ask<CheckIn>('DELETE', path, page).body.state).toBe('asked')
    expect(said()).toBe('asked')

    const fuel = { carbs_g: 60, gut: null }
    expect(
      ask<CheckIn>('PUT', path, page, { rating: null, fuel }).body,
    ).toMatchObject({ state: 'asked', fuel: { answer: fuel } })
    expect(said()).toBe('asked')
  })
})
