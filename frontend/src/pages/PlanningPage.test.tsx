import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { Plan } from '../api/types'
import { loggedIn, stubBackend, type RecordedCall } from '../test/backend'
import { planExample, planWeeksExample } from '../test/examples'
import { renderApp } from '../test/render'

/** The Planning screen (spec 4.2 and 17, stage 2). Every plan is made up. */

const ME = 'GET /api/v1/auth/me'
const PLAN = 'GET /api/v1/plan'
const WEEKS_PATH = '/api/v1/plan/weeks?from=2026-12-07&to=2026-12-07'
const WEEKS = `GET ${WEEKS_PATH}`
const HEALTH = 'GET /health'

type Handler = () => Response | Promise<Response>

const json = (body: unknown) => () => Response.json(body)

/** The example with some of its fields changed. */
const plan = (changes: Partial<Plan>): Plan => ({ ...planExample, ...changes })

/** What the server answers before anything has come in. */
const NO_ATHLETE: Plan = {
  athlete: false,
  today: null,
  next: null,
  missing: [],
  plan: null,
}

/** Nothing missing and nothing generated yet. */
const READY = plan({
  next: { week_start: '2026-12-07', week_end: '2026-12-13', planned: false },
  plan: null,
})

/** A logged-in backend that answers what the Planning screen asks. */
function backend(routes: Record<string, Handler> = {}) {
  return stubBackend({
    [ME]: loggedIn,
    [PLAN]: json(planExample),
    [WEEKS]: json(planWeeksExample),
    ...routes,
  })
}

/** Open Planning and wait for the plan to be read. */
async function open(routes: Record<string, Handler> = {}) {
  const calls = backend(routes)
  renderApp('/planning')
  await screen.findByRole('heading', { level: 1, name: 'Planning' })
  await waitFor(() => expect(screen.queryByText('Loading…')).toBeNull())
  return calls
}

const asked = (calls: RecordedCall[], path: string) =>
  calls.filter((call) => call.method === 'GET' && call.path === path)

const generateBlock = () => screen.getByRole('region', { name: 'Generate' })

describe('before anything has come in', () => {
  it('says to import the history first, and offers nothing else', async () => {
    const calls = await open({ [PLAN]: json(NO_ATHLETE) })

    expect(
      screen.getByText(
        'Import the history first: a plan belongs to an athlete, and there is none before anything has come in.',
      ),
    ).toBeInTheDocument()
    expect(
      screen.getByRole('link', { name: 'Import it on the Settings screen' }),
    ).toHaveAttribute('href', '/settings#intervals')
    expect(screen.queryByRole('button', { name: /^Generate/ })).toBeNull()
    expect(screen.queryByRole('heading', { name: 'The week' })).toBeNull()
    expect(screen.queryByRole('heading', { name: 'The outline' })).toBeNull()
    expect(asked(calls, WEEKS_PATH)).toEqual([])
  })
})

describe('the Generate block', () => {
  it('says which week Generate makes, and that it is planned already, with a button to generate it again', async () => {
    await open()

    const block = generateBlock()
    expect(
      within(block).getByText(
        'Generate makes the week of 7 Dec 2026 to 13 Dec 2026.',
      ),
    ).toBeInTheDocument()
    expect(
      within(block).getByText('That week is already planned.'),
    ).toBeInTheDocument()
    expect(
      within(block).getByRole('button', { name: 'Generate again' }),
    ).toBeEnabled()
    expect(within(block).queryByRole('button', { name: 'Generate' })).toBeNull()
  })

  it('offers Generate for a week not planned yet', async () => {
    await open({ [PLAN]: json(READY) })

    const block = generateBlock()
    expect(
      within(block).getByText(
        'Generate makes the week of 7 Dec 2026 to 13 Dec 2026.',
      ),
    ).toBeInTheDocument()
    expect(
      within(block).queryByText('That week is already planned.'),
    ).toBeNull()
    expect(
      within(block).getByRole('button', { name: 'Generate' }),
    ).toBeEnabled()
  })

  it('lists what is missing in the server’s sentences, each a link to its section of Settings, and offers no button', async () => {
    await open({
      [PLAN]: json(
        plan({
          missing: [
            { case: 'stale_sync', sentence: 'Made-up: sync first.' },
            { case: 'no_ftp', sentence: 'Made-up: no FTP.' },
            { case: 'no_lthr', sentence: 'Made-up: no LTHR.' },
            { case: 'no_window', sentence: 'Made-up: no window.' },
            { case: 'no_methodology', sentence: 'Made-up: no methodology.' },
          ],
        }),
      ),
    })

    const block = generateBlock()
    expect(
      within(block).getByText('Before a week can be generated:'),
    ).toBeInTheDocument()
    const links = within(within(block).getByRole('list')).getAllByRole('link')
    expect(
      links.map((link) => [link.textContent, link.getAttribute('href')]),
    ).toEqual([
      ['Made-up: sync first.', '/settings#intervals'],
      ['Made-up: no FTP.', '/settings#thresholds'],
      ['Made-up: no LTHR.', '/settings#thresholds'],
      ['Made-up: no window.', '/settings#availability'],
      ['Made-up: no methodology.', '/settings#methodology'],
    ])
    expect(within(block).queryByRole('button')).toBeNull()
  })

  it('says so when the plan cannot be read, and asks again on Try again', async () => {
    const user = userEvent.setup()
    let failing = true
    const calls = backend({
      [PLAN]: () =>
        failing
          ? Response.json({ detail: 'Internal Server Error' }, { status: 500 })
          : Response.json(planExample),
      [HEALTH]: json({ status: 'ok' }),
    })
    renderApp('/planning')

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
    expect(asked(calls, WEEKS_PATH)).toEqual([])

    failing = false
    await user.click(screen.getByRole('button', { name: 'Try again' }))

    expect(
      await within(
        await screen.findByRole('region', { name: 'Generate' }),
      ).findByRole('button', { name: 'Generate again' }),
    ).toBeInTheDocument()
    expect(screen.queryByRole('alert')).toBeNull()
  })
})
