import type { Plugin } from 'vite'
import type {
  DataCheck,
  DayCheck,
  LoadDay,
  LoadSeries,
  RideCheck,
  SeriesName,
} from '../src/api/types.ts'

/**
 * A stand-in backend for looking at the screens: `pnpm dev:mock`.
 *
 * It answers the routes the frontend reads with a year of invented training,
 * so a screen can be looked at, on a phone too, without a database, a login
 * or anybody's real data. Every number below is made up, and none of it
 * follows the formulas of the athlete model: the shapes only have to look
 * like training.
 *
 * It lives outside `src`, is only loaded in Vite's `mock` mode, and never
 * reaches a build.
 */

const DAYS = 400
const WARM_UP_DAYS = 90
const TOLERANCE = 1

/** How much of the combined series each sport stands for, roughly. */
const SHARE: Record<SeriesName, number> = {
  all: 1,
  bike: 0.55,
  run: 0.2,
  swim: 0.2,
  other: 0.05,
}

const round = (value: number) => Math.round(value * 100) / 100

/** The calendar day `back` days before today, as YYYY-MM-DD. */
function dayBefore(back: number): string {
  return new Date(Date.now() - back * 86_400_000).toISOString().slice(0, 10)
}

/** Day `index` of the invented year for one series. */
function loadDay(index: number, sport: SeriesName): LoadDay {
  const share = SHARE[sport]
  // A slow rise with a wave of a few months on it, and a weekly rhythm on top.
  const fitness = share * (22 + index * 0.06 + 6 * Math.sin(index / 38))
  const week = index % 7
  const trained = week !== 0 && week !== 4
  const load = trained ? share * (45 + 30 * Math.abs(Math.sin(index * 1.7))) : 0
  const fatigue =
    fitness + share * (9 * Math.sin(index / 3.4) + (trained ? 4 : -6))
  return {
    day: dayBefore(DAYS - 1 - index),
    load: round(load),
    fitness: round(fitness),
    fatigue: round(fatigue),
    form: round(fitness - fatigue),
    ramp: round(share * (0.42 + 1.1 * Math.cos(index / 38))),
  }
}

function loadSeries(sport: SeriesName): LoadSeries {
  return {
    sport,
    sports: ['all', 'bike', 'other', 'run', 'swim'],
    first_day: dayBefore(DAYS - 1),
    last_day: dayBefore(0),
    days: Array.from({ length: DAYS }, (_, index) => loadDay(index, sport)),
  }
}

function dayCheck(index: number): DayCheck {
  const ours = loadDay(index, 'all')
  const inWarmUp = index < WARM_UP_DAYS
  // Far apart at first, then close. Three days in a row drift out on fatigue.
  const start = inWarmUp ? -18 * Math.exp(-index / 20) : 0
  const fitnessDifference = round(start + 0.12 * Math.sin(index / 11))
  const drift = index >= 300 && index < 303 ? 1.6 : 0
  const fatigueDifference = round(start + 0.25 * Math.sin(index / 5) + drift)
  return {
    day: ours.day,
    in_warm_up: inWarmUp,
    fitness: ours.fitness,
    intervals_fitness: round(ours.fitness - fitnessDifference),
    fitness_difference: fitnessDifference,
    fitness_agrees: Math.abs(fitnessDifference) <= TOLERANCE,
    fatigue: ours.fatigue,
    intervals_fatigue: round(ours.fatigue - fatigueDifference),
    fatigue_difference: fatigueDifference,
    fatigue_agrees: Math.abs(fatigueDifference) <= TOLERANCE,
  }
}

const RIDE_NAMES = [
  'Sweet spot on the trainer',
  'Easy spin',
  'Threshold intervals',
  'Long ride indoors',
  'Short and hard',
]

/** Invented ride number `index`: one every third day, newest first. */
function rideCheck(index: number): RideCheck {
  const watts = 150 + ((index * 37) % 90)
  const load = 35 + ((index * 23) % 70)
  // Close on nearly every ride. Two are off, on purpose.
  const off = index === 7 || index === 40
  const wattsDifference = round(off ? 2.6 : 0.4 * Math.sin(index))
  const loadDifference = round(off ? 3.4 : 0.6 * Math.cos(index))
  return {
    day: dayBefore(index * 3 + 1),
    name: RIDE_NAMES[index % RIDE_NAMES.length] ?? null,
    intervals_id: `i${9000000 + index}`,
    normalized_watts: round(watts + wattsDifference),
    intervals_normalized_watts: watts,
    normalized_watts_difference: wattsDifference,
    normalized_watts_agrees: !off,
    load: round(load + loadDifference),
    intervals_load: load,
    load_difference: loadDifference,
    load_agrees: !off,
  }
}

function dataCheck(): DataCheck {
  const days = Array.from({ length: DAYS }, (_, index) => dayCheck(index))
  const counted = days.filter((day) => !day.in_warm_up)
  const rides = Array.from({ length: 120 }, (_, index) => rideCheck(index))
  const agreement = (agreeing: number) => ({
    compared: counted.length,
    agreeing,
    met: counted.length > 0 && agreeing === counted.length,
  })
  return {
    model_version: 1,
    load_sources: { ours: 134, total: 269 },
    daily: {
      tolerance: TOLERANCE,
      warm_up_days: WARM_UP_DAYS,
      fitness: agreement(counted.filter((day) => day.fitness_agrees).length),
      fatigue: agreement(counted.filter((day) => day.fatigue_agrees).length),
      days,
    },
    rides: {
      normalized_power_tolerance_watts: 1,
      load_tolerance_share: 0.03,
      load_tolerance_points: 2,
      load_required_share: 0.95,
      normalized_power: {
        compared: rides.length,
        agreeing: rides.filter((ride) => ride.normalized_watts_agrees).length,
      },
      load: {
        compared: rides.length,
        agreeing: rides.filter((ride) => ride.load_agrees).length,
        met: true,
      },
      rides,
    },
  }
}

const SPORTS = Object.keys(SHARE) as SeriesName[]

/** What the stand-in answers to one request; undefined leaves it to Vite. */
function answer(
  method: string,
  url: URL,
): { status: number; body?: unknown } | undefined {
  const route = `${method} ${url.pathname}`
  if (route === 'GET /health') return { status: 200, body: { status: 'ok' } }
  if (!url.pathname.startsWith('/api/')) return undefined
  switch (route) {
    case 'GET /api/v1/auth/me':
      return { status: 200, body: { authenticated: true } }
    case 'POST /api/v1/auth/login':
    case 'POST /api/v1/auth/logout':
      return { status: 204 }
    case 'GET /api/v1/stats/load': {
      const sport = (url.searchParams.get('sport') ?? 'all') as SeriesName
      return SPORTS.includes(sport)
        ? { status: 200, body: loadSeries(sport) }
        : { status: 422, body: { detail: 'Unknown sport' } }
    }
    case 'GET /api/v1/stats/data-check':
      return { status: 200, body: dataCheck() }
    default:
      return { status: 404, body: { detail: 'Not Found' } }
  }
}

export function mockBackend(): Plugin {
  return {
    name: 'mock-backend',
    configureServer(server) {
      server.middlewares.use((request, response, next) => {
        const found = answer(
          request.method ?? 'GET',
          new URL(request.url ?? '/', 'http://localhost'),
        )
        if (found === undefined) {
          next()
          return
        }
        response.statusCode = found.status
        response.setHeader('Cache-Control', 'no-store')
        if (found.body === undefined) {
          response.end()
          return
        }
        response.setHeader('Content-Type', 'application/json')
        response.end(JSON.stringify(found.body))
      })
    },
  }
}
