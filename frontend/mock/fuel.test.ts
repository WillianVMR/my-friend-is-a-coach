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
  FuelSaid,
  PlannedSessionDetail,
  PlanWeeks,
} from '../src/api/types.ts'
import { mockBackend } from './backend.ts'

/**
 * The states of "Fuel" the mock can show, each in the scene that shows it.
 * The day is set, since the mock invents by the day.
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
// Before each test: the set-up of the tests puts the real clock back after each.
beforeEach(() => vi.setSystemTime('2026-12-30T12:00:00Z'))
afterAll(() => vi.useRealTimers())

function read<Answer>(path: string, scene: string): Answer {
  let body = ''
  handler(
    {
      method: 'GET',
      url: path,
      headers: { referer: `http://localhost:5174/planning?plan=${scene}` },
    },
    { setHeader: () => {}, end: (text: string) => (body = text) },
    () => {},
  )
  return JSON.parse(body) as Answer
}

/** The fuel of the scene's session with this title, on this weekday of its next week. */
function fuelOf(scene: string, day: string, title: string): FuelSaid {
  const { weeks } = read<PlanWeeks>(
    '/api/v1/plan/weeks?from=2027-01-04&to=2027-01-10',
    scene,
  )
  const one = weeks
    .flatMap((week) => week.sessions)
    .find((each) => each.day === day && each.title === title)
  return read<PlannedSessionDetail>(`/api/v1/plan/sessions/${one!.id}`, scene)
    .fuel
}

const NO_NUMBERS = {
  low_g_per_hour: null,
  high_g_per_hour: null,
  low_g: null,
  high_g: null,
  lower_end_enough: false,
  mix_above_g_per_hour: null,
  practised_up_to_g_per_hour: null,
  by_brick: false,
}

describe('the fuel of a planned session of the mock', () => {
  it('is none for an easy ride of 1 h', () => {
    expect(fuelOf('planned', '2027-01-07', 'Endurance ride outdoors')).toEqual({
      ...NO_NUMBERS,
      kind: 'none',
    })
  })

  it('is optional for a key run of 53 min', () => {
    expect(fuelOf('triathlon', '2027-01-06', 'Short run intervals')).toEqual({
      ...NO_NUMBERS,
      kind: 'optional',
    })
  })

  it('is a range whose lower end is enough for an easy ride of 1 h 30 min', () => {
    expect(fuelOf('planned', '2027-01-10', 'Endurance ride indoors')).toEqual({
      kind: 'range',
      low_g_per_hour: 30,
      high_g_per_hour: 60,
      low_g: 45,
      high_g: 90,
      lower_end_enough: true,
      mix_above_g_per_hour: null,
      practised_up_to_g_per_hour: null,
      by_brick: false,
    })
  })

  it('is a range that needs a mix, and what some take with practice, for a key ride of 3 h', () => {
    expect(
      fuelOf('long-distance', '2027-01-09', 'Long ride with a late race block'),
    ).toEqual({
      kind: 'range',
      low_g_per_hour: 60,
      high_g_per_hour: 90,
      low_g: 180,
      high_g: 270,
      lower_end_enough: false,
      mix_above_g_per_hour: 60,
      practised_up_to_g_per_hour: 120,
      by_brick: false,
    })
  })

  it('goes by the whole brick for its run of 30 min, the grams its own', () => {
    expect(fuelOf('brick', '2027-01-09', 'Endurance run outdoors')).toEqual({
      kind: 'range',
      low_g_per_hour: 60,
      high_g_per_hour: 90,
      low_g: 30,
      high_g: 45,
      lower_end_enough: true,
      mix_above_g_per_hour: 60,
      practised_up_to_g_per_hour: null,
      by_brick: true,
    })
  })

  it('has no target for a swim', () => {
    expect(
      fuelOf('triathlon', '2027-01-04', 'Endurance swim in the pool'),
    ).toEqual({ ...NO_NUMBERS, kind: 'not_in_water' })
  })
})
