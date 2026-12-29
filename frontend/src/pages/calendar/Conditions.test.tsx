import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type {
  ActivityConditions,
  ActivityDetail,
  ConditionMark,
} from '../../api/types'
import { besideAnActivity } from '../../test/activityPage'
import { loggedIn, stubBackend } from '../../test/backend'
import { checkInPath, givenWith } from '../../test/checkIn'
import { coachOffRoutes } from '../../test/coach'
import {
  activityConditionsExample,
  activityExample,
  activityFileExample,
  activityGarminExample,
} from '../../test/examples'
import { comesBefore } from '../../test/read'
import { renderApp } from '../../test/render'

/** The conditions of a workout, on its page (spec 4.1). Every value is made up. */

const ID = activityExample.id
const READ = `GET /api/v1/activities/${ID}`
const SAVE = `PUT /api/v1/activities/${ID}/conditions`

const NO_MARK: ConditionMark = { marked: false, by: null, removed: false }
const BY_HAND: ConditionMark = { marked: true, by: 'hand', removed: false }
const NOTHING: ActivityConditions = {
  temperature_c: null,
  temperature_source: null,
  altitude_m: null,
  hot: NO_MARK,
  at_altitude: NO_MARK,
  said: { hot: null, at_altitude: null, temperature_c: null },
}
const TYPED: ActivityConditions = {
  ...activityFileExample.conditions,
  said: { hot: true, at_altitude: false, temperature_c: 31 },
}

const CHANGES_NOTHING = 'A mark changes no number of your training.'
const DEVICE = "A device reads its own warmth, not the air's."

type Routes = Parameters<typeof stubBackend>[0]

function open(
  conditions: ActivityConditions,
  routes: Routes = {},
  rest: Partial<ActivityDetail> = {},
) {
  const calls = stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    ...coachOffRoutes,
    [READ]: () => Response.json({ ...activityExample, ...rest, conditions }),
    ...besideAnActivity(ID),
    ...routes,
  })
  renderApp(`/calendar/activity/${ID}`)
  return calls
}

const answers = (conditions: ActivityConditions) => () =>
  Response.json(conditions)

/** What each request of this route sent. */
const sentTo = (calls: ReturnType<typeof open>, route: string) =>
  calls
    .filter(({ method, path }) => `${method} ${path}` === route)
    .map(({ body }) => body)

const part = () => screen.findByRole('region', { name: 'Conditions' })
const button = (name: string) => screen.findByRole('button', { name })
const field = () =>
  screen.findByRole('spinbutton', { name: 'Temperature you measured, °C' })
/** What the part says, a paragraph each. */
const said = async () =>
  within(await part())
    .getAllByRole('paragraph')
    .map((one) => one.textContent.trim())
const buttons = async () =>
  within(await part())
    .getAllByRole('button')
    .map((one) => one.textContent)

describe('what the part says', () => {
  it('stands right after the numbers', async () => {
    open(NOTHING)

    const conditions = await part()
    const numbers = screen.getByRole('group', { name: 'Numbers' })
    const recording = screen.getByRole('region', { name: 'Recording' })
    expect(comesBefore(numbers, conditions)).toBe(true)
    expect(comesBefore(conditions, recording)).toBe(true)
  })

  it('says nothing recorded and nothing said with the buttons and the form alone', async () => {
    open(NOTHING)

    expect(await said()).toEqual([CHANGES_NOTHING])
    expect(await buttons()).toEqual([
      'Mark as hot',
      'Mark as at altitude',
      'Save the temperature',
    ])
    expect(await field()).toHaveValue(null)
  })

  it("says a device's temperature is its own warmth, and a mark the hand removed", async () => {
    open(activityGarminExample.conditions)

    expect(await said()).toEqual([
      'Temperature: 26 °C, by the device. Mean altitude: 748 m.',
      DEVICE,
      'You removed the hot mark.',
      CHANGES_NOTHING,
    ])
    expect(await buttons()).toEqual([
      'Mark as hot',
      'Mark as at altitude',
      'Save the temperature',
    ])
  })

  it('says the weather record, heat in the check-in and a mark by hand', async () => {
    open(activityConditionsExample)

    expect(await said()).toEqual([
      'Temperature: 24 °C, by the weather record. Mean altitude: 2,350 m.',
      'Marked hot: heat is a reason you gave under “How it went”.',
      'Marked at altitude by you.',
      CHANGES_NOTHING,
    ])
    expect(await buttons()).toEqual([
      'Remove the hot mark',
      'Remove the altitude mark',
      'Save the temperature',
    ])
  })

  it('says a typed temperature, which fills the field and can be removed', async () => {
    open(activityFileExample.conditions)

    expect(await said()).toEqual([
      'Temperature: 31 °C, as you typed. Mean altitude: 748 m.',
      'Marked hot by you.',
      CHANGES_NOTHING,
    ])
    expect(await field()).toHaveValue(31)
    expect(await buttons()).toContain('Remove this temperature')
  })

  it('says an altitude mark removed, and each number alone', async () => {
    open({
      ...NOTHING,
      altitude_m: 812,
      at_altitude: { ...NO_MARK, removed: true },
    })

    expect(await said()).toEqual([
      'Mean altitude: 812 m.',
      'You removed the altitude mark.',
      CHANGES_NOTHING,
    ])
  })

  it('writes a temperature below zero with its sign', async () => {
    open({ ...NOTHING, temperature_c: -5, temperature_source: 'weather' })

    expect((await said())[0]).toBe('Temperature: −5 °C, by the weather record.')
  })
})

describe('a copy set aside', () => {
  it('shows what was recorded and takes nothing', async () => {
    open(
      {
        ...NOTHING,
        temperature_c: 26,
        temperature_source: 'device',
        altitude_m: 748,
      },
      {},
      { counts: false },
    )

    expect(await said()).toEqual([
      'Temperature: 26 °C, by the device. Mean altitude: 748 m.',
      DEVICE,
    ])
    expect(within(await part()).queryByRole('button')).toBeNull()
    expect(screen.queryByRole('spinbutton')).toBeNull()
  })

  it('has no such part when nothing was recorded', async () => {
    open(NOTHING, {}, { counts: false })

    await screen.findByRole('group', { name: 'Numbers' })
    expect(screen.queryByRole('region', { name: 'Conditions' })).toBeNull()
  })
})

describe('what is sent', () => {
  it.each([
    ['Mark as hot', NOTHING, { ...NOTHING.said, hot: true }],
    ['Mark as at altitude', NOTHING, { ...NOTHING.said, at_altitude: true }],
    [
      'Remove the hot mark',
      activityConditionsExample,
      { hot: false, at_altitude: true, temperature_c: null },
    ],
    [
      'Remove the altitude mark',
      activityConditionsExample,
      { hot: null, at_altitude: false, temperature_c: null },
    ],
    // The other two go back exactly as the server holds them, a false one too.
    ['Remove the hot mark', TYPED, { ...TYPED.said, hot: false }],
    ['Mark as at altitude', TYPED, { ...TYPED.said, at_altitude: true }],
    ['Remove this temperature', TYPED, { ...TYPED.said, temperature_c: null }],
  ])('sends "%s" as the whole of what is said', async (name, from, sent) => {
    const user = userEvent.setup()
    const calls = open(from, { [SAVE]: answers(NOTHING) })

    await user.click(await button(name))

    await waitFor(() => expect(sentTo(calls, SAVE)).toHaveLength(1))
    expect(sentTo(calls, SAVE)).toEqual([sent])
  })

  it.each([
    ['18', 18],
    // Not judged here: the server refuses it.
    ['24.5', 24.5],
    ['-3', -3],
    ['900', 900],
  ])('sends the number typed, %s', async (text, celsius) => {
    const user = userEvent.setup()
    const calls = open(TYPED, { [SAVE]: answers(TYPED) })

    await user.clear(await field())
    await user.type(await field(), text)
    await user.click(await button('Save the temperature'))

    await waitFor(() => expect(sentTo(calls, SAVE)).toHaveLength(1))
    expect(sentTo(calls, SAVE)).toEqual([
      { ...TYPED.said, temperature_c: celsius },
    ])
  })

  it('sends an empty field as no temperature', async () => {
    const user = userEvent.setup()
    const calls = open(TYPED, { [SAVE]: answers(NOTHING) })

    await user.clear(await field())
    await user.click(await button('Save the temperature'))

    await waitFor(() => expect(sentTo(calls, SAVE)).toHaveLength(1))
    expect(sentTo(calls, SAVE)).toEqual([
      { ...TYPED.said, temperature_c: null },
    ])
  })
})

describe('what follows an answer', () => {
  it('shows the answer with no second read, the focus on the same button', async () => {
    const user = userEvent.setup()
    const calls = open(NOTHING, {
      [SAVE]: answers({
        ...NOTHING,
        hot: BY_HAND,
        said: { ...NOTHING.said, hot: true },
      }),
    })

    await user.click(await button('Mark as hot'))

    expect(await screen.findByText('Marked hot by you.')).toBeInTheDocument()
    await waitFor(async () =>
      expect(await button('Remove the hot mark')).toHaveFocus(),
    )
    expect(sentTo(calls, READ)).toHaveLength(1)
  })

  it('leaves the focus on the field when the temperature is removed', async () => {
    const user = userEvent.setup()
    open(TYPED, {
      [SAVE]: answers({
        ...TYPED,
        temperature_c: 26,
        temperature_source: 'device',
        said: { ...TYPED.said, temperature_c: null },
      }),
    })

    await user.click(await button('Remove this temperature'))

    expect(await screen.findByText(DEVICE)).toBeInTheDocument()
    expect(await field()).toHaveValue(null)
    await waitFor(async () => expect(await field()).toHaveFocus())
    expect(
      screen.queryByRole('button', { name: 'Remove this temperature' }),
    ).toBeNull()
  })

  it('keeps what is typed while a mark is saved', async () => {
    const user = userEvent.setup()
    open(NOTHING, {
      [SAVE]: answers({
        ...NOTHING,
        hot: BY_HAND,
        said: { ...NOTHING.said, hot: true },
      }),
    })

    await user.type(await field(), '28')
    await user.click(await button('Mark as hot'))

    await button('Remove the hot mark')
    expect(await field()).toHaveValue(28)
  })

  it.each([
    [
      422,
      'A temperature is a whole number from -40 to 60',
      'A temperature is a whole number from -40 to 60.',
    ],
    [
      409,
      'This recording is set aside. Mark the one that counts',
      'This recording is set aside. Mark the one that counts.',
    ],
  ])(
    "shows the server's sentence for a %i and keeps what was typed",
    async (status, detail, shown) => {
      const user = userEvent.setup()
      open(NOTHING, { [SAVE]: () => Response.json({ detail }, { status }) })

      await user.type(await field(), '24.5')
      await user.click(await button('Save the temperature'))

      expect(await screen.findByRole('alert')).toHaveTextContent(shown)
      expect(await field()).toHaveValue(24.5)
      await waitFor(async () =>
        expect(await button('Save the temperature')).toHaveFocus(),
      )
    },
  )

  it('sends one request at a time', async () => {
    const user = userEvent.setup()
    let give: (response: Response) => void = () => {}
    const calls = open(TYPED, {
      [SAVE]: () => new Promise<Response>((resolve) => (give = resolve)),
    })

    await user.click(await button('Remove the hot mark'))
    for (const one of within(await part()).getAllByRole('button')) {
      expect(one).toBeDisabled()
    }
    give(Response.json(TYPED))
    await waitFor(async () =>
      expect(await button('Save the temperature')).toBeEnabled(),
    )
    expect(sentTo(calls, SAVE)).toHaveLength(1)
  })
})

it('shows the hot mark once heat is saved as a reason in the check-in', async () => {
  const user = userEvent.setup()
  const PUT_CHECK_IN = `PUT ${checkInPath(ID)}`
  let conditions = NOTHING
  const withHeat = givenWith({ effort: 8, feel: 'poor', reasons: ['heat'] })
  const calls = open(NOTHING, {
    [READ]: () => Response.json({ ...activityExample, conditions }),
    ...besideAnActivity(ID, undefined, {
      checkIn: givenWith({ effort: 8, feel: 'poor', reasons: [] }),
    }),
    [PUT_CHECK_IN]: () => {
      conditions = {
        ...NOTHING,
        hot: { marked: true, by: 'check_in', removed: false },
      }
      return Response.json(withHeat)
    },
  })

  await user.click(await button('Change'))
  await user.click(screen.getByRole('checkbox', { name: 'Heat' }))
  await user.click(await button('Save'))

  expect(
    await screen.findByText(
      'Marked hot: heat is a reason you gave under “How it went”.',
    ),
  ).toBeInTheDocument()
  expect(sentTo(calls, READ)).toHaveLength(2)
  // Only the detail is asked again, not what is kept beside it.
  expect(sentTo(calls, `GET ${checkInPath(ID)}`)).toHaveLength(1)
})

describe("the marks of the athlete's two numbers", () => {
  const BY_NUMBER: ConditionMark = {
    marked: true,
    by: 'number',
    removed: false,
  }

  it('say the number set in Settings, with the buttons of any mark', async () => {
    open({ ...NOTHING, hot: BY_NUMBER, at_altitude: BY_NUMBER })

    expect(await said()).toEqual([
      'Marked hot: its temperature reaches the number you set in Settings.',
      'Marked at altitude: its mean altitude reaches the number you set in Settings.',
      CHANGES_NOTHING,
    ])
    expect((await buttons()).slice(0, 2)).toEqual([
      'Remove the hot mark',
      'Remove the altitude mark',
    ])
  })
})
