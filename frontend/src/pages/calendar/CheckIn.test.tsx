import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { CheckIn } from '../../api/types'
import { besideAnActivity } from '../../test/activityPage'
import { loggedIn, stubBackend } from '../../test/backend'
import {
  asked,
  checkInPath,
  given,
  givenBadly,
  givenWith,
  none,
  setAside,
} from '../../test/checkIn'
import { itIs } from '../../test/clock'
import { coachOffRoutes } from '../../test/coach'
import {
  activityExample,
  calendarExample,
  planSessionExample,
} from '../../test/examples'
import { comesBefore, figures } from '../../test/read'
import { renderApp } from '../../test/render'

/** How a workout went, on the page of an activity (spec 4.1). Every answer is made up. */

const ID = activityExample.id
const PATH = checkInPath(ID)
const READ = `GET ${PATH}`
const SAVE = `PUT ${PATH}`
const REMOVE = `DELETE ${PATH}`

type Routes = Parameters<typeof stubBackend>[0]

function open(checkIn: CheckIn, routes: Routes = {}) {
  const calls = stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    ...coachOffRoutes,
    [`GET /api/v1/activities/${ID}`]: () => Response.json(activityExample),
    ...besideAnActivity(ID, undefined, { checkIn }),
    ...routes,
  })
  renderApp(`/calendar/activity/${ID}`)
  return calls
}

const answers = (checkIn: CheckIn) => () => Response.json(checkIn)
const refuses = (status: number, detail: unknown) => () =>
  Response.json({ detail }, { status })

const section = () => screen.findByRole('region', { name: 'How it went' })
const button = (name: string) => screen.findByRole('button', { name })
const choice = (question: string, name: string) =>
  within(screen.getByRole('group', { name: question })).getByRole('radio', {
    name,
  })
const why = () => screen.queryByRole('group', { name: 'Why?' })
const reason = (name: string) => screen.getByRole('checkbox', { name })

describe('what the section says', () => {
  it('offers the form at once when the workout is asked about', async () => {
    open(asked)

    expect(await button('Save')).toBeDisabled()
    expect(screen.queryByRole('button', { name: 'Cancel' })).toBeNull()
    const effort = screen.getByRole('group', { name: 'Effort' })
    expect(
      within(effort)
        .getAllByRole('radio')
        .map((one) => one.getAttribute('aria-label')),
    ).toEqual([
      '1, Very easy',
      '2',
      '3, Moderate',
      '4',
      '5, Hard',
      '6',
      '7, Very hard',
      '8',
      '9',
      '10, Maximal',
    ])
    expect(
      within(screen.getByRole('group', { name: 'How it felt' }))
        .getAllByRole('radio')
        .map((one) => one.parentElement?.textContent),
    ).toEqual(['Strong', 'Good', 'Normal', 'Poor', 'Weak'])
    // Standing open is no reason to take the keyboard.
    expect(document.body).toHaveFocus()
  })

  it('has a quiet line and a button where there is no answer and none is asked', async () => {
    const user = userEvent.setup()
    open(none)

    const answer = await button('Answer')
    expect(screen.getByText('No answer yet.')).toBeInTheDocument()
    expect(screen.queryByRole('radio')).toBeNull()

    await user.click(answer)
    expect(screen.getByRole('form', { name: 'How it went' })).toHaveFocus()

    await user.click(await button('Cancel'))
    expect(screen.queryByRole('radio')).toBeNull()
    expect(await button('Answer')).toHaveFocus()
  })

  it('says the answer and what it changes', async () => {
    open(given)

    await button('Change')
    expect((await section()).textContent).toBe(
      'How it went' +
        'Effort 7 of 10 · Felt good' +
        'Kept with this workout. It changes nothing in your plan.' +
        'ChangeRemove',
    )
  })

  it("shows the server's sentence as sent when the effort holds a level", async () => {
    const changes =
      'Rated 9 or 10 for effort, so this session does not count towards the next level.'
    open({ ...givenBadly, changes })

    expect(await screen.findByText(changes)).toBeInTheDocument()
    expect(screen.queryByText(/It changes nothing in your plan/)).toBeNull()
  })

  it('says why when there are reasons', async () => {
    open(givenBadly)

    expect(
      await screen.findByText('Effort 9 of 10 · Felt weak'),
    ).toBeInTheDocument()
    expect(screen.getByText('Why: tired and slept badly')).toBeInTheDocument()
  })

  it.each([
    [{ effort: 4, feel: null, reasons: [] }, 'Effort 4 of 10'],
    [{ effort: null, feel: 'normal', reasons: [] }, 'Felt normal'],
  ] as const)('says the half that was answered', async (answer, line) => {
    open(givenWith({ ...answer, reasons: [] }))

    expect(await screen.findByText(line)).toBeInTheDocument()
  })

  it("says the server's sentence on a copy set aside, and offers nothing", async () => {
    open(setAside)

    expect(
      await screen.findByText(
        'This recording is set aside. Answer on the one that counts.',
      ),
    ).toBeInTheDocument()
    expect(within(await section()).queryByRole('button')).toBeNull()
    expect(within(await section()).queryByRole('radio')).toBeNull()
  })

  it('stands before the numbers, under the name an address can give', async () => {
    open(given)

    const place = await section()
    const numbers = await screen.findByRole('group', { name: 'Numbers' })
    expect(place).toHaveAttribute('id', 'how-it-went')
    expect(comesBefore(place, numbers)).toBe(true)
  })

  it('does not keep the page waiting, and can be asked for again', async () => {
    const user = userEvent.setup()
    let failing = true
    open(none, {
      'GET /health': () => Response.json({ status: 'ok' }),
      [READ]: () =>
        failing
          ? new Response(null, { status: 500 })
          : Response.json(givenBadly),
    })

    const place = await section()
    expect(await within(place).findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
    expect(
      figures(screen.getByRole('group', { name: 'Numbers' })),
    ).toHaveProperty('Moving time', '1 h')

    failing = false
    await user.click(within(place).getByRole('button', { name: 'Try again' }))
    expect(
      await screen.findByText('Effort 9 of 10 · Felt weak'),
    ).toBeInTheDocument()
  })
})

describe('the form', () => {
  it('asks why after Poor and Weak, and not after Good', async () => {
    const user = userEvent.setup()
    open(asked)
    await button('Save')
    expect(why()).toBeNull()

    await user.click(choice('How it felt', 'Poor'))
    expect(
      within(why()!)
        .getAllByRole('checkbox')
        .map((one) => one.parentElement?.textContent),
    ).toEqual([
      'Too hard',
      'Tired',
      'Slept badly',
      'Ill',
      'Short of food',
      'Heat',
      'No time',
      'Pain or injury',
      'Equipment',
    ])
    await user.click(choice('How it felt', 'Good'))
    expect(why()).toBeNull()
    await user.click(choice('How it felt', 'Weak'))
    expect(why()).toBeInTheDocument()
  })

  it('asks why at once when the session was done in part', async () => {
    open({ ...asked, rating: { ...asked.rating, reason_at_once: true } })

    await button('Save')
    expect(why()).toBeInTheDocument()
  })

  it('sends what was chosen, shows the answer and asks the Calendar again', async () => {
    const user = userEvent.setup()
    itIs('2026-11-26')
    const november = 'GET /api/v1/calendar?from=2026-11-01&to=2026-11-30'
    const calls = stubBackend({
      'GET /api/v1/auth/me': loggedIn,
      ...coachOffRoutes,
      [`GET /api/v1/activities/${ID}`]: () => Response.json(activityExample),
      ...besideAnActivity(ID, undefined, { checkIn: asked }),
      [november]: () => Response.json(calendarExample),
      [SAVE]: answers(givenBadly),
    })
    renderApp('/calendar?day=2026-11-24')
    await user.click(
      await screen.findByRole('link', { name: activityExample.name! }),
    )

    await button('Save')
    await user.click(choice('Effort', '9'))
    expect(await button('Save')).toBeEnabled()
    await user.click(choice('How it felt', 'Weak'))
    // In the other order than the server's.
    await user.click(reason('Slept badly'))
    await user.click(reason('Tired'))
    await user.click(await button('Save'))

    expect(
      await screen.findByText('Effort 9 of 10 · Felt weak'),
    ).toBeInTheDocument()
    expect(screen.queryByRole('radio')).toBeNull()
    await waitFor(async () => expect(await button('Change')).toHaveFocus())
    expect(calls.filter((call) => call.method === 'PUT')).toEqual([
      {
        method: 'PUT',
        path: PATH,
        body: {
          rating: {
            effort: 9,
            feel: 'weak',
            reasons: ['tired', 'slept_badly'],
          },
          fuel: null,
        },
      },
    ])

    await user.click(screen.getByRole('link', { name: /Back to/ }))
    await screen.findByRole('table')
    await waitFor(() =>
      expect(
        calls.filter((call) => `GET ${call.path}` === november),
      ).toHaveLength(2),
    )
  })

  it.each([
    ['saved', SAVE, 'Save', answers(givenBadly)],
    ['removed', REMOVE, 'Remove', answers(asked)],
    ['refused', REMOVE, 'Remove', refuses(409, 'A made-up refusal')],
  ])(
    'asks the plan again after an answer is %s',
    async (_, request, name, answer) => {
      const user = userEvent.setup()
      const planned = `/api/v1/plan/sessions/${planSessionExample.id}`
      const calls = stubBackend({
        'GET /api/v1/auth/me': loggedIn,
        ...coachOffRoutes,
        [`GET ${planned}`]: () => Response.json(planSessionExample),
        [`GET /api/v1/activities/${ID}`]: () => Response.json(activityExample),
        ...besideAnActivity(ID, undefined, { checkIn: given }),
        [request]: answer,
      })
      const reads = () => calls.filter((call) => call.path === planned)
      // The page of its session is read under the plan's key, as a brief is.
      renderApp(`/calendar/planned/${planSessionExample.id}`)
      await user.click(
        await screen.findByRole('link', { name: activityExample.name! }),
      )
      if (name === 'Save') await user.click(await button('Change'))
      await user.click(await button(name))
      await waitFor(() =>
        expect(
          calls.filter((call) => `${call.method} ${call.path}` === request),
        ).toHaveLength(1),
      )
      expect(reads()).toHaveLength(1)

      await user.click(
        await screen.findByRole('link', {
          name: activityExample.planned!.session_title,
        }),
      )
      await waitFor(() => expect(reads()).toHaveLength(2))
    },
  )

  it('sends no reason once the question is gone, and null for what is not answered', async () => {
    const user = userEvent.setup()
    const calls = open(asked, { [SAVE]: answers(given) })
    await button('Save')

    await user.click(choice('How it felt', 'Poor'))
    await user.click(reason('Heat'))
    await user.click(choice('How it felt', 'Good'))
    await user.click(await button('Save'))

    await button('Change')
    expect(calls.find((call) => call.method === 'PUT')?.body).toEqual({
      rating: { effort: null, feel: 'good', reasons: [] },
      fuel: null,
    })
  })

  it('starts from the answer when it is changed', async () => {
    const user = userEvent.setup()
    const calls = open(givenBadly)

    await user.click(await button('Change'))

    expect(choice('Effort', '9')).toBeChecked()
    expect(choice('How it felt', 'Weak')).toBeChecked()
    expect(reason('Tired')).toBeChecked()
    expect(reason('Slept badly')).toBeChecked()
    expect(reason('Heat')).not.toBeChecked()

    await user.click(choice('Effort', '2'))
    await user.click(await button('Cancel'))
    expect(screen.getByText('Effort 9 of 10 · Felt weak')).toBeInTheDocument()
    expect(await button('Change')).toHaveFocus()
    expect(calls.every((call) => call.method === 'GET')).toBe(true)

    // What was typed and given up is not there the next time.
    await user.click(await button('Change'))
    expect(choice('Effort', '9')).toBeChecked()
  })

  it.each([
    [422, 'The effort is a whole number from 1 to 10'],
    [409, 'This recording is set aside. Answer on the one that counts'],
  ])(
    "says the server's sentence for a %i and keeps what was typed",
    async (status, sentence) => {
      const user = userEvent.setup()
      open(asked, { [SAVE]: refuses(status, sentence) })
      await button('Save')

      await user.click(choice('Effort', '3, Moderate'))
      await user.click(await button('Save'))

      expect(await screen.findByRole('alert')).toHaveTextContent(`${sentence}.`)
      expect(choice('Effort', '3, Moderate')).toBeChecked()
      expect(await button('Save')).toBeEnabled()
    },
  )

  it('sends one request at a time', async () => {
    const user = userEvent.setup()
    let answer: (response: Response) => void = () => {}
    const held = () =>
      new Promise<Response>((resolve) => {
        answer = resolve
      })
    const calls = open(given, { [SAVE]: held, [REMOVE]: held })

    await user.click(await button('Change'))
    await user.click(await button('Save'))
    expect(await button('Save')).toBeDisabled()
    expect(await button('Cancel')).toBeDisabled()
    await user.click(await button('Save'))
    answer(Response.json(givenBadly))

    await user.click(await button('Remove'))
    expect(await button('Remove')).toBeDisabled()
    expect(await button('Change')).toBeDisabled()
    answer(Response.json(none))
    await button('Answer')
    expect(
      calls.filter((call) => call.method !== 'GET').map((call) => call.method),
    ).toEqual(['PUT', 'DELETE'])
  })
})

describe('removing the answer', () => {
  it.each([
    { back: none, there: 'Answer' },
    { back: asked, there: 'Save' },
  ])(
    'shows the check-in it got back ($back.state), from its heading',
    async ({ back, there }) => {
      const user = userEvent.setup()
      const calls = open(givenBadly, { [REMOVE]: answers(back) })

      await user.click(await button('Remove'))

      expect(await button(there)).toBeInTheDocument()
      expect(screen.queryByText('Effort 9 of 10 · Felt weak')).toBeNull()
      await waitFor(() =>
        expect(
          screen.getByRole('heading', { name: 'How it went' }),
        ).toHaveFocus(),
      )
      expect(calls.filter((call) => call.method === 'DELETE')).toHaveLength(1)
      // Nothing of the answer that is gone is left in the form.
      for (const one of screen.queryAllByRole('radio')) {
        expect(one).not.toBeChecked()
      }
    },
  )

  it('says a refusal and keeps the answer', async () => {
    const user = userEvent.setup()
    const sentence =
      'This recording is set aside. Answer on the one that counts'
    open(given, { [REMOVE]: refuses(409, sentence) })

    await user.click(await button('Remove'))

    expect(await screen.findByRole('alert')).toHaveTextContent(`${sentence}.`)
    expect(screen.getByText('Effort 7 of 10 · Felt good')).toBeInTheDocument()
    expect(await button('Remove')).toHaveFocus()
  })
})

it('is asked again when another recording of the workout is chosen to count', async () => {
  const user = userEvent.setup()
  const copy = { ...activityExample, counts: false, choice: null }
  let chosen = false
  open(setAside, {
    [`GET /api/v1/activities/${ID}`]: () => Response.json(copy),
    [`POST /api/v1/activities/${ID}/dedup`]: () => {
      chosen = true
      return Response.json({ ...copy, counts: true, choice: 'counts' })
    },
    [READ]: () => Response.json(chosen ? asked : setAside),
  })
  await screen.findByText(setAside.not_asked!)

  await user.click(await button('Count this one instead'))

  expect(await button('Save')).toBeInTheDocument()
  expect(screen.queryByText(setAside.not_asked!)).toBeNull()
})
