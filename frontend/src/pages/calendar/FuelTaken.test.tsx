import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { CheckIn, FuelGroup, FuelSaid } from '../../api/types'
import { besideAnActivity } from '../../test/activityPage'
import { loggedIn, stubBackend } from '../../test/backend'
import {
  asked,
  checkInPath,
  fuelAlone,
  given,
  givenWithFuel,
  none,
  nothingTaken,
  taken,
} from '../../test/checkIn'
import { coachOffRoutes } from '../../test/coach'
import { activityExample, planSessionExample } from '../../test/examples'
import { comesBefore } from '../../test/read'
import { renderApp } from '../../test/render'
import wordsOfTheServer from '../../../mock/words.json'

/**
 * What was taken during a workout (step F2): in the form of its page, under
 * its answer, and on the page of the planned session it carried out. Every
 * number is made up, and those an hour are not what the grams would give over
 * the example's hour, so they can only be the server's.
 */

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
const withFuel = (
  checkIn: CheckIn,
  changes: Partial<FuelGroup> = {},
): CheckIn => ({
  ...checkIn,
  fuel: { ...taken, ...changes },
})

const button = (name: string) => screen.findByRole('button', { name })
const effort = (name: string) =>
  within(screen.getByRole('group', { name: 'Effort' })).getByRole('radio', {
    name,
  })
const grams = () =>
  screen.getByRole<HTMLInputElement>('spinbutton', {
    name: 'Carbohydrate, in grams',
  })
const gut = () =>
  screen.getByRole<HTMLSelectElement>('combobox', { name: 'How your gut felt' })
const sent = (calls: { method: string; body?: unknown }[]) =>
  calls.filter((call) => call.method === 'PUT').map((call) => call.body)
const text = async () =>
  (await screen.findByRole('region', { name: 'How it went' })).textContent

const TAKEN = 'Taken: 105 g, which is 70 g an hour.'
const PLANNED = 'Planned: 30 to 60 g an hour.'

describe('the two fields of the form', () => {
  it('are a group of their own after the reasons and before the buttons, both empty', async () => {
    open({ ...asked, rating: { ...asked.rating, reason_at_once: true } })
    const save = await button('Save')

    const group = screen.getByRole('group', { name: 'What you took' })
    expect(
      comesBefore(screen.getByRole('group', { name: 'Why?' }), group),
    ).toBe(true)
    expect(comesBefore(group, save)).toBe(true)
    expect(grams()).toHaveValue(null)
    expect(grams()).toHaveAccessibleDescription(
      'In all, over the whole workout.',
    )
    expect(gut()).toHaveValue('')
    expect(within(group).queryByText(/Taken|Planned/)).toBeNull()
    expect(screen.queryByRole('button', { name: /Remove/ })).toBeNull()
  })

  it('offers the gut nothing first, then each number with its word', async () => {
    open(asked)
    await button('Save')

    expect(
      within(gut())
        .getAllByRole('option')
        .map((one) => one.textContent),
    ).toEqual([
      '',
      '0, none',
      '1, mild',
      '2, mild',
      '3, mild',
      '4, mild',
      '5, severe',
      '6, severe',
      '7, severe',
      '8, severe',
      '9, severe',
      '10, had to stop',
    ])
  })

  it("takes the gut's numbers from the server's bounds", async () => {
    open({ ...asked, fuel: { ...nothingTaken, gut_min: 3, gut_max: 5 } })
    await button('Save')

    expect(
      within(gut())
        .getAllByRole('option')
        .map((one) => one.textContent),
    ).toEqual(['', '3, mild', '4, mild', '5, severe'])
  })

  it.each([
    [
      'an effort alone, the fields left empty',
      async (user: ReturnType<typeof userEvent.setup>) => {
        await user.click(effort('4'))
      },
      { rating: { effort: 4, feel: null, reasons: [] }, fuel: null },
    ],
    [
      'grams alone',
      async (user: ReturnType<typeof userEvent.setup>) => {
        await user.type(grams(), '105')
      },
      { rating: null, fuel: { carbs_g: 105, gut: null } },
    ],
    [
      '0 g typed, which is an answer',
      async (user: ReturnType<typeof userEvent.setup>) => {
        await user.type(grams(), '0')
      },
      { rating: null, fuel: { carbs_g: 0, gut: null } },
    ],
    [
      'a gut of 0, which is an answer',
      async (user: ReturnType<typeof userEvent.setup>) => {
        await user.selectOptions(gut(), '0, none')
      },
      { rating: null, fuel: { carbs_g: null, gut: 0 } },
    ],
    [
      'grams typed and cleared again, with a gut',
      async (user: ReturnType<typeof userEvent.setup>) => {
        await user.type(grams(), '80')
        await user.clear(grams())
        await user.selectOptions(gut(), '6, severe')
      },
      { rating: null, fuel: { carbs_g: null, gut: 6 } },
    ],
  ])('sends both groups for %s', async (_, fill, body) => {
    const user = userEvent.setup()
    const calls = open(asked, { [SAVE]: answers(given) })
    expect(await button('Save')).toBeDisabled()

    await fill(user)
    expect(await button('Save')).toBeEnabled()
    await user.click(await button('Save'))

    await button('Change')
    expect(sent(calls)).toEqual([body])
  })

  it('holds Save again once all is cleared', async () => {
    const user = userEvent.setup()
    open(asked)
    await button('Save')

    await user.type(grams(), '80')
    await user.selectOptions(gut(), '2, mild')
    await user.clear(grams())
    await user.selectOptions(gut(), '')

    expect(await button('Save')).toBeDisabled()
  })

  it.each([
    ['a fraction', '50.5', 50.5],
    ['a number below 0', '-5', -5],
    ['a number too high', '2001', 2001],
  ])(
    'sends %s as typed, and says the sentence the server refuses it with',
    async (_, typed, carbs_g) => {
      const user = userEvent.setup()
      const detail =
        'The carbohydrate taken is a whole number of grams from 0 to 2000'
      const calls = open(asked, {
        [SAVE]: () => Response.json({ detail }, { status: 422 }),
      })
      await button('Save')

      await user.type(grams(), typed)
      await user.click(await button('Save'))

      expect(await screen.findByRole('alert')).toHaveTextContent(`${detail}.`)
      expect(sent(calls)).toEqual([
        { rating: null, fuel: { carbs_g, gut: null } },
      ])
      expect(grams()).toHaveValue(carbs_g)
      expect(wordsOfTheServer.map((one) => one.en)).toContain(detail)
    },
  )
})

describe('with only what was taken stored', () => {
  it.each([
    ['asked about', fuelAlone],
    ['no longer asked about', withFuel(none)],
  ])('keeps the form open and filled, a workout %s', async (_, checkIn) => {
    open(checkIn)
    expect(await button('Save')).toBeEnabled()

    expect(grams()).toHaveValue(105)
    expect(gut()).toHaveValue('2')
    expect(screen.getByText(TAKEN)).toBeInTheDocument()
    expect(screen.getByText(PLANNED)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Cancel' })).toBeNull()
    expect(screen.queryByText('No answer yet.')).toBeNull()
    for (const one of screen.getAllByRole('radio')) {
      expect(one).not.toBeChecked()
    }
  })

  it('stays open after it is saved, says what was taken and keeps the keyboard', async () => {
    const user = userEvent.setup()
    open(none, { [SAVE]: answers(withFuel(none)) })
    await user.click(await button('Answer'))
    await user.type(grams(), '105')
    await user.selectOptions(gut(), '2, mild')

    await user.click(await button('Save'))

    expect(await screen.findByText(TAKEN)).toBeInTheDocument()
    expect(grams()).toHaveValue(105)
    await waitFor(async () => expect(await button('Save')).toHaveFocus())
  })

  it('removes what was logged, and leaves nothing of it in the form', async () => {
    const user = userEvent.setup()
    const calls = open(fuelAlone, { [REMOVE]: answers(asked) })
    await button('Save')
    await user.click(effort('4'))

    await user.click(await button('Remove what you logged'))

    await waitFor(() => expect(grams()).toHaveValue(null))
    expect(gut()).toHaveValue('')
    // An effort not saved yet was not logged.
    expect(effort('4')).toBeChecked()
    expect(screen.queryByText(TAKEN)).toBeNull()
    expect(
      screen.queryByRole('button', { name: 'Remove what you logged' }),
    ).toBeNull()
    await waitFor(() =>
      expect(
        screen.getByRole('heading', { name: 'How it went' }),
      ).toHaveFocus(),
    )
    expect(
      calls.filter((call) => call.method !== 'GET').map((call) => call.method),
    ).toEqual(['DELETE'])
  })

  it('keeps the fields when the removal is refused', async () => {
    const user = userEvent.setup()
    open(fuelAlone, {
      [REMOVE]: () =>
        Response.json({ detail: 'A made-up refusal' }, { status: 409 }),
    })

    await user.click(await button('Remove what you logged'))

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'A made-up refusal.',
    )
    expect(grams()).toHaveValue(105)
    expect(await button('Remove what you logged')).toHaveFocus()
  })
})

describe('the answered view', () => {
  it('says what was taken, what was planned and the gut, and that Remove takes it too', async () => {
    open(givenWithFuel)

    const remove = await button('Remove')
    expect(await text()).toBe(
      'How it went' +
        'Effort 7 of 10 · Felt good' +
        TAKEN +
        PLANNED +
        'Gut: 2 of 10, mild.' +
        'Kept with this workout. It changes nothing in your plan.' +
        'ChangeRemove' +
        'Removing your answer also removes what you logged.',
    )
    expect(remove).toHaveAccessibleDescription(
      'Removing your answer also removes what you logged.',
    )
  })

  it('says none of it when nothing was logged, a target or not', async () => {
    open(given)

    await button('Remove')
    expect(await text()).not.toMatch(/Taken|Planned|Gut|logged/)
  })

  it.each([
    ['no moving time', { taken_g_per_hour: null }, ['Taken: 105 g.', PLANNED]],
    ['no planned session', { target: null }, [TAKEN]],
    [
      'grams alone',
      { answer: { carbs_g: 1050, gut: null }, taken_g_per_hour: 700 },
      ['Taken: 1,050 g, which is 700 g an hour.', PLANNED],
    ],
    ['a gut alone', { answer: { carbs_g: null, gut: 10 } }, [PLANNED]],
  ])('says only what there is with %s', async (_, changes, lines) => {
    open(withFuel(given, changes))

    await button('Change')
    const said = within(screen.getByRole('region', { name: 'How it went' }))
    expect(
      said.getAllByText(/^(Taken|Planned)/).map((one) => one.textContent),
    ).toEqual(lines)
  })

  it.each([
    ['none', 'Planned: no carbohydrate needed.'],
    ['optional', 'Planned: carbohydrate optional.'],
    [
      'not_in_water',
      'Planned: no target, since nothing is taken in the water.',
    ],
  ] as const)('says a target that is %s', async (kind, sentence) => {
    const target: FuelSaid = {
      ...taken.target!,
      kind,
      low_g_per_hour: null,
      high_g_per_hour: null,
      low_g: null,
      high_g: null,
    }
    open(withFuel(given, { target }))

    expect(await screen.findByText(sentence)).toBeInTheDocument()
  })

  it('opens the form with everything filled, and sends back both groups', async () => {
    const user = userEvent.setup()
    const calls = open(givenWithFuel, { [SAVE]: answers(givenWithFuel) })

    await user.click(await button('Change'))
    expect(effort('7, Very hard')).toBeChecked()
    expect(grams()).toHaveValue(105)
    expect(gut()).toHaveValue('2')
    // All of it is removed with Remove, which is not in the form.
    expect(
      screen.queryByRole('button', { name: 'Remove what you logged' }),
    ).toBeNull()

    await user.click(await button('Save'))
    await button('Change')
    expect(sent(calls)).toEqual([
      {
        rating: { effort: 7, feel: 'good', reasons: [] },
        fuel: { carbs_g: 105, gut: 2 },
      },
    ])
  })
})

describe('the page of the planned session it carried out', () => {
  const SESSION = `GET /api/v1/plan/sessions/${planSessionExample.id}`
  const page = `/calendar/planned/${planSessionExample.id}`

  function openSession(
    read: () => Response,
    session: typeof planSessionExample = planSessionExample,
  ) {
    const calls = stubBackend({
      'GET /api/v1/auth/me': loggedIn,
      ...coachOffRoutes,
      // A failed read asks whether the server is awake.
      'GET /health': () => Response.json({ status: 'ok' }),
      [SESSION]: () => Response.json(session),
      ...(session.done !== null && {
        [`GET ${checkInPath(session.done.activity_id)}`]: read,
      }),
    })
    renderApp(page)
    return calls
  }
  const fuel = () => screen.findByRole('region', { name: 'Fuel' })
  const reads = (calls: { path: string }[]) =>
    calls.filter((call) => call.path.endsWith('/check-in'))

  it('says what was taken, last in the part Fuel', async () => {
    openSession(answers(givenWithFuel))

    const said = await within(await fuel()).findByText(TAKEN)
    expect(
      within(await fuel())
        .getAllByRole('paragraph')
        .at(-1),
    ).toBe(said)
    // The target is the page's own to say, and the gut stays with the workout.
    expect(within(await fuel()).queryByText(/Planned|Gut/)).toBeNull()
  })

  it.each([
    ['nothing was taken', answers(given)],
    [
      'only the gut was said',
      answers(withFuel(given, { answer: { carbs_g: null, gut: 4 } })),
    ],
    ['it cannot be read', () => new Response(null, { status: 500 })],
  ])('says nothing when %s', async (_, read) => {
    const calls = openSession(read)

    const part = await fuel()
    await waitFor(() => expect(reads(calls)).toHaveLength(1))
    expect(within(part).queryByText(/Taken/)).toBeNull()
    expect(within(part).queryByRole('alert')).toBeNull()
  })

  it('asks nothing when no activity carried it out', async () => {
    const calls = openSession(answers(givenWithFuel), {
      ...planSessionExample,
      done: null,
    })

    await fuel()
    expect(reads(calls)).toEqual([])
  })

  it('shows what was saved on the page of the activity', async () => {
    const user = userEvent.setup()
    let stored: CheckIn = asked
    stubBackend({
      'GET /api/v1/auth/me': loggedIn,
      ...coachOffRoutes,
      [SESSION]: () => Response.json(planSessionExample),
      [`GET /api/v1/activities/${ID}`]: () => Response.json(activityExample),
      ...besideAnActivity(ID),
      [READ]: () => Response.json(stored),
      [SAVE]: () => {
        stored = givenWithFuel
        return Response.json(stored)
      },
    })
    renderApp(page)
    await user.click(
      await screen.findByRole('link', { name: activityExample.name! }),
    )
    await button('Save')
    await user.type(grams(), '105')
    await user.click(await button('Save'))
    await button('Change')

    await user.click(
      screen.getByRole('link', {
        name: activityExample.planned!.session_title,
      }),
    )

    expect(await within(await fuel()).findByText(TAKEN)).toBeInTheDocument()
  })
})
