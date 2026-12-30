import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { SteadyWork } from '../../api/types'
import { besideAnActivity } from '../../test/activityPage'
import { loggedIn, stubBackend } from '../../test/backend'
import { coachOffRoutes } from '../../test/coach'
import {
  activityExample,
  activityRecordingExample,
  activitySteadyExample,
} from '../../test/examples'
import { comesBefore } from '../../test/read'
import { renderApp } from '../../test/render'
import { noSteadyWork, steadyRead, steadyRoute } from '../../test/steady'

/** The steady work of a ride, on the page of an activity (spec 4.1). Every number is made up. */

const ID = activityExample.id
const READ = steadyRead(ID)

function open(
  routes: Parameters<typeof stubBackend>[0],
  activity = activityExample,
) {
  const calls = stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    ...coachOffRoutes,
    [`GET /api/v1/activities/${ID}`]: () => Response.json(activity),
    ...besideAnActivity(ID),
    ...routes,
  })
  renderApp(`/calendar/activity/${ID}`)
  return calls
}

const MAY_DIFFER =
  'The app works this number out its own way, so it may differ from the decoupling Intervals.icu shows for the same ride.'
const noMayDiffer = () => expect(screen.queryByText(MAY_DIFFER)).toBeNull()

const openWith = (steady: SteadyWork) => open(steadyRoute(ID, steady))

const section = () => screen.findByRole('region', { name: 'Steady work' })
const noSection = () =>
  expect(screen.queryByRole('heading', { name: 'Steady work' })).toBeNull()

/** The page is there and has asked for the steady work. */
async function pageHasAsked(calls: ReturnType<typeof stubBackend>) {
  await screen.findByRole('region', { name: 'Recording' })
  await waitFor(() =>
    expect(calls.map(({ method, path }) => `${method} ${path}`)).toContain(
      READ,
    ),
  )
}

describe('steady work that is measured', () => {
  it('says how far the ratio fell, what that is and where it was measured', async () => {
    openWith(activitySteadyExample)

    const steady = await section()
    expect(
      [...steady.querySelectorAll('p')].map((one) => one.textContent),
    ).toEqual([
      'Power to heart rate fell by 3.3% from the first half to the second.',
      'Decoupling: how much the power you held for each heartbeat changed between the two halves of the steady part. A rise in heart rate at the same power shows as a fall.',
      'Measured from 0:10:00 to 1:10:00 of the recording.',
      MAY_DIFFER,
    ])
    expect(within(steady).queryByRole('note')).toBeNull()
  })

  it('says that it rose when the server says so, without a sign', async () => {
    openWith({
      ...activitySteadyExample,
      decoupling_percent: -1.4,
      direction: 'rose',
      change_percent: 1.4,
    })

    expect(
      within(await section()).getByText(
        'Power to heart rate rose by 1.4% from the first half to the second.',
      ),
    ).toBeInTheDocument()
  })

  it("takes the direction and the size from the server's fields, never from the sign", async () => {
    // A made-up answer whose number and direction disagree: only the direction is read.
    openWith({
      ...activitySteadyExample,
      decoupling_percent: -9.9,
      direction: 'fell',
      change_percent: 2,
    })

    expect(
      within(await section()).getByText(
        'Power to heart rate fell by 2.0% from the first half to the second.',
      ),
    ).toBeInTheDocument()
  })

  it("says that Intervals.icu's may differ when it rose too", async () => {
    openWith({
      ...activitySteadyExample,
      decoupling_percent: -1.4,
      direction: 'rose',
      change_percent: 1.4,
    })

    expect(within(await section()).getByText(MAY_DIFFER)).toBeVisible()
  })

  it('gives the average power and heart rate of the two halves, as sent', async () => {
    openWith(activitySteadyExample)

    const table = within(await section()).getByRole('table', {
      name: 'The two halves of the steady part',
    })
    expect(
      within(table)
        .getAllByRole('row')
        .map((row) => [...row.children].map((cell) => cell.textContent)),
    ).toEqual([
      ['Half', 'Average power', 'Average heart rate'],
      ['First', '185 W', '138 bpm'],
      ['Second', '184 W', '142 bpm'],
    ])
    expect(
      within(table).getByRole('rowheader', { name: 'First' }),
    ).toBeVisible()
  })

  it('stands after the recording and before what a check flagged', async () => {
    open(steadyRoute(ID, activitySteadyExample), {
      ...activityExample,
      flags: [
        {
          kind: 'power_spike',
          start_seconds: 2,
          end_seconds: 3,
          left_out_of: ['power_curve'],
        },
      ],
    })

    const steady = await section()
    const region = (name: string) => screen.getByRole('region', { name })
    expect(comesBefore(region('Recording'), steady)).toBe(true)
    expect(comesBefore(steady, region('Flagged in the recording'))).toBe(true)
  })
})

describe('steady work that is not measured', () => {
  it("says why in the server's own sentence, and nothing else", async () => {
    openWith({
      ...noSteadyWork,
      state: 'not_measured',
      sentence: 'A made-up reason of the server.',
    })

    const steady = await section()
    expect([...steady.children].map((one) => one.textContent)).toEqual([
      'Steady work',
      'A made-up reason of the server.',
    ])
    noMayDiffer()
  })

  it('is not spoken of on an activity that is no ride on the trainer', async () => {
    const calls = openWith(noSteadyWork)

    await pageHasAsked(calls)
    // The recording's sentence comes by the same way, after the same wait.
    await screen.findByText('This activity has no recording.')
    noSection()
    noMayDiffer()
  })
})

describe('the read of the steady work', () => {
  it('shows nothing while it is waited for', async () => {
    let answer = (_steady: Response) => {}
    const calls = open({
      ...besideAnActivity(ID, activityRecordingExample),
      [READ]: () => new Promise<Response>((resolve) => (answer = resolve)),
    })

    await pageHasAsked(calls)
    await screen.findByRole('slider')
    noSection()
    noMayDiffer()
    expect(screen.queryByText('Loading…')).toBeNull()

    answer(Response.json(activitySteadyExample))
    expect(await section()).toBeInTheDocument()
  })

  it('can be tried again when it fails, and leaves the rest of the page', async () => {
    const user = userEvent.setup()
    let failing = true
    open({
      'GET /health': () => Response.json({ status: 'ok' }),
      [READ]: () =>
        failing
          ? new Response(null, { status: 500 })
          : Response.json(activitySteadyExample),
    })

    const steady = await section()
    expect(await within(steady).findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
    noMayDiffer()
    expect(
      screen.getByRole('heading', { level: 1, name: activityExample.name! }),
    ).toBeInTheDocument()

    failing = false
    await user.click(within(steady).getByRole('button', { name: 'Try again' }))

    expect(await screen.findByText(/^Power to heart rate fell/)).toBeVisible()
    expect(screen.queryByRole('alert')).toBeNull()
  })
})
