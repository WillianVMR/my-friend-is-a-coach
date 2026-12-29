import { Readable } from 'node:stream'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type {
  BenchmarkSeriesState,
  EditOptions,
  PlannedSessionDetail,
  PlanWeeks,
} from '../src/api/types.ts'
import { mockBackend } from './backend.ts'

/**
 * The benchmark ride of the mock: its series' scenes and their routes, the
 * editor that offers it, and its page. The day is set, since the mock invents
 * by the day.
 */

type Handler = (request: object, response: object, next: () => void) => void
let handler: Handler

beforeEach(() => {
  // Before each: the tests' setup gives the real day back after every one.
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime('2026-12-30T12:00:00Z')
  const { configureServer } = mockBackend()
  const server = {
    middlewares: { use: (given: Handler) => (handler = given) },
  }
  ;(configureServer as unknown as (server: object) => void)(server)
})
afterEach(() => vi.useRealTimers())

const API = '/api/v1'
const SERIES = `${API}/benchmarks/series`
/** The Monday of the week Generate makes. */
const WEEK = '2027-01-04'

/** What the stand-in answers a request from this address. */
async function ask<Answer>(
  method: string,
  path: string,
  address: string,
  sent?: unknown,
): Promise<{ status: number; body: Answer }> {
  const request = Object.assign(
    Readable.from(sent === undefined ? [] : [JSON.stringify(sent)]),
    {
      method,
      url: path,
      headers: { referer: `http://localhost:5174${address}` },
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
