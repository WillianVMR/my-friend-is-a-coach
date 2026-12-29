import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent, { type UserEvent } from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'
import type { Calendar, Profile } from '../api/types'
import {
  loggedInAs,
  loggedOut,
  noContent,
  stubBackend,
  type RecordedCall,
} from '../test/backend'
import { noSeriesRoutes } from '../test/benchmarks'
import { itIs } from '../test/clock'
import {
  intervalsConnectionExample,
  availabilityExample,
  availabilityOverridesExample,
  calendarExample,
  coachExample,
  goalsExample,
  methodologiesExample,
  planExample,
  preferencesExample,
  profileExample,
  syncStatusExample,
  thresholdProposalsExample,
  thresholdsExample,
} from '../test/examples'
import { renderApp } from '../test/render'

/** More than one account on one browser (spec 5.6). Every name and value is made up. */

const MONTH = 'GET /api/v1/calendar?from=2026-11-01&to=2026-11-30'
const PROFILE = 'GET /api/v1/athlete'
const SAVE_PROFILE = 'PUT /api/v1/athlete'

const json = (body: unknown) => () => Response.json(body)

/** The month of the example, its named activity called `name` instead. */
const monthWith = (name: string): Calendar =>
  JSON.parse(
    JSON.stringify(calendarExample).replaceAll(
      'Sweet spot on the trainer',
      name,
    ),
  ) as Calendar

type Routes = Parameters<typeof stubBackend>[0]

/** A server of several accounts: `routesOf` answers for whoever is logged in. */
function server(first: string | null, routesOf: (name: string) => Routes) {
  const session = { name: first }
  const calls: RecordedCall[] = stubBackend({
    'GET /api/v1/auth/me': (asked) =>
      session.name === null
        ? loggedOut(asked)
        : loggedInAs(session.name)(asked),
    'POST /api/v1/auth/login': (asked) => {
      const sent = calls.at(-1)?.body as { name?: string }
      session.name = sent.name ?? 'owner'
      return noContent(asked)
    },
    'POST /api/v1/auth/logout': (asked) => {
      session.name = null
      return noContent(asked)
    },
    // One route for each read; whose answer it is, is settled when it is asked.
    ...Object.fromEntries(
      Object.keys(routesOf('owner')).map((route) => [
        route,
        (asked) =>
          session.name === null
            ? loggedOut(asked)
            : routesOf(session.name)[route]!(asked),
      ]),
    ),
  } satisfies Routes)
  return { calls, session }
}

const times = (calls: RecordedCall[], route: string) =>
  calls.filter((call) => `${call.method} ${call.path}` === route).length

async function logIn(user: UserEvent, name: string) {
  const field = await screen.findByLabelText('Name')
  if (name !== '') await user.type(field, name)
  await user.type(screen.getByLabelText('Password'), 'open sesame')
  await user.click(screen.getByRole('button', { name: 'Log in' }))
}

const logOut = async (user: UserEvent) =>
  user.click(await screen.findByRole('button', { name: 'Log out' }))

/** A promise the test settles when it wants to. */
function later<T>() {
  let settle!: (value: T) => void
  const promise = new Promise<T>((resolve) => {
    settle = resolve
  })
  return { promise, settle }
}

beforeEach(() => {
  itIs('2026-11-26')
})

describe('logging in to an account', () => {
  it.each([
    { typed: 'alex', sent: { name: 'alex', password: 'open sesame' } },
    // A phone's keyboard adds a space after a word it completed.
    { typed: 'alex ', sent: { name: 'alex', password: 'open sesame' } },
    { typed: '', sent: { password: 'open sesame' } },
    { typed: ' ', sent: { password: 'open sesame' } },
  ])('sends $sent for the name "$typed"', async ({ typed, sent }) => {
    const user = userEvent.setup()
    const { calls } = server(null, () => ({ [MONTH]: json(calendarExample) }))
    renderApp('/calendar')

    await logIn(user, typed)

    await screen.findByRole('heading', { level: 1, name: 'Calendar' })
    expect(calls.find((call) => call.method === 'POST')).toEqual({
      method: 'POST',
      path: '/api/v1/auth/login',
      body: sent,
    })
  })

  it.each([
    { typed: 'alex', shown: 'alex' },
    { typed: '', shown: 'owner' },
  ])('shows $shown beside Log out', async ({ typed, shown }) => {
    const user = userEvent.setup()
    server(null, () => ({ [MONTH]: json(calendarExample) }))
    renderApp('/calendar')

    await logIn(user, typed)

    expect(
      await within(await screen.findByRole('banner')).findByText(shown),
    ).toBeInTheDocument()
  })
})

describe('one account after another', () => {
  it('shows nothing of the first to the second, and asks for each read again', async () => {
    const user = userEvent.setup()
    const second = later<Response>()
    const { calls } = server('owner', (name) => ({
      [MONTH]: () =>
        name === 'owner'
          ? Response.json(monthWith('Ride of the owner'))
          : second.promise,
    }))
    renderApp('/calendar')
    await screen.findAllByText(/Ride of the owner/)

    await logOut(user)
    await screen.findByLabelText('Password')
    expect(document.body).not.toHaveTextContent('Ride of the owner')
    expect(document.body).not.toHaveTextContent(/^owner$/)

    await logIn(user, 'alex')
    const header = await screen.findByRole('banner')
    // The second account's month is asked for and not answered yet.
    await waitFor(() => expect(times(calls, MONTH)).toBe(2))
    expect(document.body).not.toHaveTextContent('Ride of the owner')
    expect(within(header).getByText('alex')).toBeInTheDocument()
    expect(within(header).queryByText('owner')).toBeNull()

    await act(async () =>
      second.settle(Response.json(monthWith('Ride of alex'))),
    )
    expect(await screen.findAllByText(/Ride of alex/)).not.toHaveLength(0)
    expect(document.body).not.toHaveTextContent('Ride of the owner')
  })

  it('drops what was read when the server ended the session by itself', async () => {
    const user = userEvent.setup()
    const second = later<Response>()
    const { calls, session } = server('owner', (name) => ({
      [MONTH]: () =>
        name === 'owner'
          ? Response.json(monthWith('Ride of the owner'))
          : second.promise,
      'GET /api/v1/calendar?from=2026-10-01&to=2026-10-31':
        json(calendarExample),
    }))
    renderApp('/calendar')
    await screen.findAllByText(/Ride of the owner/)

    session.name = null
    await user.click(screen.getByRole('link', { name: 'Previous month' }))
    await logIn(user, 'alex')
    await screen.findByRole('banner')

    await waitFor(() => expect(times(calls, MONTH)).toBe(2))
    expect(document.body).not.toHaveTextContent('Ride of the owner')
    await act(async () =>
      second.settle(Response.json(monthWith('Ride of alex'))),
    )
    await screen.findAllByText(/Ride of alex/)
  })

  it('does not show the second what a write of the first answers late', async () => {
    const user = userEvent.setup()
    const write = later<Response>()
    const profileOf = (sports: Profile['sports']): Profile => ({
      ...profileExample,
      sports,
    })
    server('owner', (name) => ({
      'GET /api/v1/sync/status': json(syncStatusExample),
      'GET /api/v1/intervals/connection': json(intervalsConnectionExample),
      [PROFILE]: json(profileOf(name === 'owner' ? ['bike'] : ['swim'])),
      [SAVE_PROFILE]: () => write.promise,
      'GET /api/v1/athlete/thresholds': json(thresholdsExample),
      ...noSeriesRoutes,
      'GET /api/v1/athlete/threshold-proposals': json(
        thresholdProposalsExample,
      ),
      'GET /api/v1/goals': json(goalsExample),
      'GET /api/v1/availability': json(availabilityExample),
      'GET /api/v1/availability/overrides': json(availabilityOverridesExample),
      'GET /api/v1/preferences': json(preferencesExample),
      'GET /api/v1/methodologies': json(methodologiesExample),
      'GET /api/v1/coach': json(coachExample),
      'GET /api/v1/plan': json(planExample),
    }))
    const sports = async () =>
      within(await screen.findByRole('group', { name: 'Sports you practice' }))
    renderApp('/settings')
    await user.click((await sports()).getByRole('checkbox', { name: 'Run' }))
    await user.click(
      within(screen.getByRole('region', { name: 'Profile' })).getByRole(
        'button',
        { name: 'Save' },
      ),
    )

    await logOut(user)
    await logIn(user, 'alex')
    expect(
      (await sports()).getByRole('checkbox', { name: 'Swim' }),
    ).toBeChecked()
    await act(async () =>
      write.settle(Response.json(profileOf(['bike', 'run']))),
    )

    expect(
      (await sports()).getByRole('checkbox', { name: 'Swim' }),
    ).toBeChecked()
    expect(
      (await sports()).getByRole('checkbox', { name: 'Bike' }),
    ).not.toBeChecked()
    expect(
      (await sports()).getByRole('checkbox', { name: 'Run' }),
    ).not.toBeChecked()
  })
})
