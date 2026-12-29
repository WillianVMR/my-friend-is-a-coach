import {
  afterAll,
  beforeAll,
  beforeEach,
  describe,
  expect,
  it,
  vi,
} from 'vitest'
import type { Calendar, CheckIn } from '../src/api/types.ts'
import { mockBackend } from './backend.ts'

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
  })
})
