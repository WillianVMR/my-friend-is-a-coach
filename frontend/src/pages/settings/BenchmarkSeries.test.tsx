import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type { BenchmarkSeriesState } from '../../api/benchmarks'
import { timing } from '../../api/wake'
import { stubBackend, type RecordedCall } from '../../test/backend'
import { noSeries } from '../../test/benchmarks'
import {
  benchmarkSeriesExample,
  thresholdsConfirmedExample,
} from '../../test/examples'
import { renderApp } from '../../test/render'
import { settingsRoutes } from '../../test/settings'

/**
 * The benchmark ride's series at the end of Settings' Thresholds. Every
 * number is the made-up example's: a series open on 250 W, one ended on 230 W.
 */

const PATH = '/api/v1/benchmarks/series'
const SERIES = `GET ${PATH}`
const START = `POST ${PATH}`
const END = `POST ${PATH}/end`

const NONE = 'No benchmark series is running.'
const RUNNING = 'Running since 12 Oct 2026, at 175 W, from an FTP of 250 W.'

const json = (body: unknown) => () => Response.json(body)
const refused = (status: number, detail: string) => () =>
  Response.json({ detail }, { status })

/** The open series of the example with some of it changed. */
const running = (
  changes: Partial<NonNullable<BenchmarkSeriesState['open']>> = {},
): BenchmarkSeriesState => ({
  ...benchmarkSeriesExample,
  open: { ...benchmarkSeriesExample.open!, ...changes },
})

type Routes = Record<string, () => Response | Promise<Response>>

/** Open Settings and wait for the series to be read. */
async function open(series: BenchmarkSeriesState, routes: Routes = {}) {
  const calls = stubBackend({
    ...settingsRoutes(),
    [SERIES]: json(series),
    ...routes,
  })
  renderApp('/settings')
  const block = await screen.findByRole('group', { name: 'Benchmark series' })
  await waitFor(() => expect(within(block).queryByText('Loading…')).toBeNull())
  return { block, calls, user: userEvent.setup() }
}

const button = (block: HTMLElement, name: string) =>
  within(block).getByRole('button', { name })

const writes = (calls: RecordedCall[]) =>
  calls
    .filter((call) => call.method !== 'GET')
    .map(({ method, path, body }) => ({ method, path, body }))

const reads = (calls: RecordedCall[], path: string) =>
  calls.filter((call) => call.method === 'GET' && call.path === path).length

const defaultTiming = { ...timing }
afterEach(() => {
  Object.assign(timing, defaultTiming)
})

describe('the benchmark series', () => {
  it('stands last in Thresholds, says what a series is and that none is running', async () => {
    const { block } = await open(noSeries)

    expect(
      within(block).getByRole('heading', {
        level: 3,
        name: 'Benchmark series',
      }),
    ).toHaveAttribute('tabindex', '-1')
    const section = screen.getByRole('region', { name: 'Thresholds' })
    expect(section).toContainElement(block)
    expect(within(section).getAllByRole('group').at(-1)).toBe(block)
    expect(
      within(block).getByText(
        'A series is the same benchmark ride every few weeks, always at the same watts, so your heart rate at that power can be compared over months.',
      ),
    ).toBeInTheDocument()
    expect(within(block).getByText(NONE)).toBeInTheDocument()
    expect(button(block, 'Start a series')).toBeEnabled()
    expect(
      within(block).queryByRole('button', { name: 'End the series' }),
    ).toBeNull()
    expect(within(block).queryByText('Earlier series')).toBeNull()
  })

  it('is brought into view from its address, its heading taking focus, and is no link of the page', async () => {
    const scrolled = vi.fn()
    Element.prototype.scrollIntoView = scrolled
    try {
      stubBackend({ ...settingsRoutes(), [SERIES]: json(noSeries) })
      renderApp('/settings#benchmark-series')

      const block = await screen.findByRole('group', {
        name: 'Benchmark series',
      })
      await waitFor(() => expect(scrolled).toHaveBeenCalled())
      expect(scrolled.mock.contexts).toEqual([block])
      expect(
        within(block).getByRole('heading', { name: 'Benchmark series' }),
      ).toHaveFocus()
      expect(
        within(
          screen.getByRole('navigation', { name: 'On this page' }),
        ).queryByRole('link', { name: 'Benchmark series' }),
      ).toBeNull()
    } finally {
      // jsdom has none of its own.
      delete (Element.prototype as Partial<Element>).scrollIntoView
    }
  })

  it('holds Start with the server’s sentence when none can start', async () => {
    const { block } = await open({
      ...noSeries,
      can_start: false,
      no_ftp: 'Made-up reason.',
    })

    expect(within(block).getByText('Made-up reason.')).toBeInTheDocument()
    const start = button(block, 'Start a series')
    expect(start).toBeDisabled()
    expect(start).toHaveAccessibleDescription('Made-up reason.')
  })

  it('says the open one, the server’s note as sent, where its ride is added, and the earlier ones', async () => {
    const { block } = await open(running({ note: 'Made-up note.' }))

    expect(within(block).getByText(RUNNING)).toBeInTheDocument()
    expect(within(block).getByText('Made-up note.')).toBeInTheDocument()
    expect(
      within(block).getByText(
        'Add its ride to a week on Planning, with “Add a session”.',
      ),
    ).toBeInTheDocument()
    expect(button(block, 'Start a new series')).toBeEnabled()
    expect(button(block, 'End the series')).toBeEnabled()
    expect(within(block).queryByText(NONE)).toBeNull()

    expect(within(block).getByText('Earlier series')).toBeInTheDocument()
    expect(
      within(block)
        .getAllByRole('listitem', { hidden: true })
        .map((one) => one.textContent),
    ).toEqual(['1 Jun 2026 to 12 Oct 2026, at 161 W, from an FTP of 230 W'])
  })

  it('goes by the server alone: no note, and no ride where it takes none', async () => {
    // The flags say the FTP moved and the ride changed; only the note is said.
    const { block } = await open(
      running({
        ftp_moved: true,
        ride_changed: true,
        takes_a_ride: false,
        note: null,
      }),
    )

    expect(
      within(block)
        .getByText(RUNNING)
        .closest('[role="group"]')!
        .querySelectorAll('p:not([role])'),
    ).toHaveLength(2)
  })

  it('starts one, shows the answer, asks the plan again and keeps the focus on the button', async () => {
    const { block, calls, user } = await open(noSeries, {
      [START]: json(running({ note: null })),
    })
    const plan = reads(calls, '/api/v1/plan')

    await user.click(button(block, 'Start a series'))

    expect(await within(block).findByText(RUNNING)).toBeInTheDocument()
    expect(writes(calls)).toEqual([
      { method: 'POST', path: PATH, body: undefined },
    ])
    expect(within(block).getByRole('status')).toHaveTextContent(
      'The series is running.',
    )
    await waitFor(() =>
      expect(button(block, 'Start a new series')).toHaveFocus(),
    )
    // The answer is shown; the series is not asked for again.
    expect(reads(calls, PATH)).toBe(1)
    await waitFor(() =>
      expect(reads(calls, '/api/v1/plan')).toBeGreaterThan(plan),
    )
  })

  it('ends one, and gives the focus to Start', async () => {
    const { block, calls, user } = await open(running(), {
      [END]: json(noSeries),
    })

    await user.click(button(block, 'End the series'))

    expect(await within(block).findByText(NONE)).toBeInTheDocument()
    expect(writes(calls)).toEqual([
      { method: 'POST', path: `${PATH}/end`, body: undefined },
    ])
    expect(within(block).getByRole('status')).toHaveTextContent(
      'The series has ended.',
    )
    await waitFor(() => expect(button(block, 'Start a series')).toHaveFocus())
  })

  it('gives the focus to its heading when no button is left to take it', async () => {
    const { block, user } = await open(running({}), {
      [END]: json({ ...noSeries, can_start: false, no_ftp: 'Made-up reason.' }),
    })

    await user.click(button(block, 'End the series'))

    await waitFor(() =>
      expect(within(block).getByRole('heading', { level: 3 })).toHaveFocus(),
    )
  })

  it('sends one request at a time', async () => {
    let answer = (_response: Response) => {}
    const { block, calls, user } = await open(running(), {
      [START]: () =>
        new Promise<Response>((resolve) => {
          answer = resolve
        }),
    })

    await user.click(button(block, 'Start a new series'))
    expect(button(block, 'Start a new series')).toBeDisabled()
    expect(button(block, 'End the series')).toBeDisabled()
    expect(writes(calls)).toHaveLength(1)

    answer(Response.json(running()))
    await waitFor(() => expect(button(block, 'End the series')).toBeEnabled())
  })

  it('shows a refusal in the server’s sentence, and asks what stands now', async () => {
    let stands: BenchmarkSeriesState = running()
    const { block, calls, user } = await open(stands, {
      [SERIES]: () => Response.json(stands),
      [END]: () => {
        stands = noSeries
        return refused(409, 'No series is running')()
      },
    })

    await user.click(button(block, 'End the series'))

    expect(await within(block).findByRole('alert')).toHaveTextContent(
      'No series is running.',
    )
    expect(await within(block).findByText(NONE)).toBeInTheDocument()
    expect(within(block).queryByRole('status')).toBeNull()
    expect(reads(calls, PATH)).toBe(2)
    await waitFor(() => expect(button(block, 'Start a series')).toHaveFocus())
  })

  it('fails by itself, and the thresholds stand', async () => {
    stubBackend({
      ...settingsRoutes(),
      [SERIES]: refused(500, 'Made-up'),
      'GET /health': json({ status: 'ok' }),
    })
    renderApp('/settings')

    const block = await screen.findByRole('group', { name: 'Benchmark series' })
    expect(await within(block).findByRole('alert')).toBeInTheDocument()
    expect(screen.getByRole('group', { name: 'Bike' })).toBeInTheDocument()
  })

  it('is asked again once an FTP is confirmed', async () => {
    const { block, calls, user } = await open(running({ note: null }), {
      'POST /api/v1/athlete/thresholds': json(thresholdsConfirmedExample),
    })
    expect(reads(calls, PATH)).toBe(1)
    const section = screen.getByRole('region', { name: 'Thresholds' })
    await user.click(
      within(section).getByRole('button', { name: 'Change FTP' }),
    )
    await user.click(within(section).getByRole('button', { name: 'Confirm' }))

    await waitFor(() => expect(reads(calls, PATH)).toBe(2))
    expect(block).toBeInTheDocument()
  })
})
