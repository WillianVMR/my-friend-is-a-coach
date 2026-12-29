import { waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { Goal, GoalBounds, ThresholdsConfirmed } from '../../api/types'
import { stubBackend } from '../../test/backend'
import {
  goalsExample,
  profileExample,
  thresholdsExample,
} from '../../test/examples'
import { speaking } from '../../test/language'
import { renderApp } from '../../test/render'
import { settingsRoutes } from '../../test/settings'
import type { Language } from '../../words/language'
import { markerGivenBack, markerSent, storedMarker } from './markerDraft'

/**
 * A pace with a half second, as it is shown, typed and sent in each language:
 * a comma on the screen in Portuguese and Spanish, a point in every request.
 * Buttons and fields are found by "CSS", which is so called in all three.
 */

const CONFIRM = 'POST /api/v1/athlete/thresholds'

/** Settings of an athlete who swims, with a CSS of 100.5 seconds in force. */
async function openCss(language: Language) {
  speaking(language)
  const calls = stubBackend({
    ...settingsRoutes(),
    'GET /api/v1/athlete': () =>
      Response.json({ ...profileExample, sports: ['swim'] }),
    'GET /api/v1/athlete/thresholds': () =>
      Response.json({
        ...thresholdsExample,
        thresholds: thresholdsExample.thresholds.map((one) =>
          one.kind === 'css'
            ? { ...one, in_force: { ...one.in_force!, value: 100.5 } }
            : one,
        ),
      }),
    [CONFIRM]: () =>
      Response.json({
        ...thresholdsExample,
        loads_changed: 0,
      } satisfies ThresholdsConfirmed),
  })
  renderApp('/settings')
  await waitFor(() =>
    expect(document.querySelector('#thresholds [role="group"]')).not.toBeNull(),
  )
  const section = document.querySelector<HTMLElement>('#thresholds')!
  return { section, calls, user: userEvent.setup() }
}

describe.each([
  { language: 'en', written: '1:40.5', changed: '1:39.5' },
  { language: 'pt', written: '1:40,5', changed: '1:39,5' },
  { language: 'es', written: '1:40,5', changed: '1:39,5' },
] as const)('a CSS in $language', ({ language, written, changed }) => {
  it(`is shown as ${written}, stands so in its field, and is sent with a point`, async () => {
    const { section, calls, user } = await openCss(language)
    expect(
      await within(section).findByText(`${written}/100 m`),
    ).toBeInTheDocument()

    await user.click(
      within(section).getAllByRole('button', { name: /CSS/ })[0]!,
    )
    const field = within(section).getByRole('textbox', { name: /^CSS, / })
    expect(field).toHaveValue(written)
    expect(field).toHaveAttribute('type', 'text')
    await user.clear(field)
    await user.type(field, changed)
    expect(field).toHaveValue(changed)
    await user.type(field, '{Enter}')

    await waitFor(() =>
      expect(
        calls
          .filter((call) => `${call.method} ${call.path}` === CONFIRM)
          .map((call) => call.body),
      ).toEqual([
        expect.objectContaining({ kind: 'css', pace: '1:39.5' }) as unknown,
      ]),
    )
  })
})

it('sends a point typed in Portuguese as what the server refuses, and keeps it as typed', async () => {
  const { section, calls, user } = await openCss('pt')
  await within(section).findByText('1:40,5/100 m')
  await user.click(within(section).getAllByRole('button', { name: /CSS/ })[0]!)
  const field = within(section).getByRole('textbox', { name: /^CSS, / })
  await user.clear(field)
  await user.type(field, '1:39.5')
  expect(field).toHaveValue('1:39.5')
  await user.type(field, '{Enter}')

  await waitFor(() =>
    expect(calls.find((call) => call.method === 'POST')?.body).toMatchObject({
      pace: '1:39,5',
    }),
  )
})

describe.each([
  { language: 'en', typed: '1:40.5' },
  { language: 'pt', typed: '1:40,5' },
  { language: 'es', typed: '1:40,5' },
] as const)('a marker goal of a CSS in $language', ({ language, typed }) => {
  const BOUNDS: GoalBounds = goalsExample.bounds
  /** Made up: raise the CSS to 100.5 seconds per 100 m. */
  const GOAL: Goal = {
    ...goalsExample.earlier[0]!,
    type: 'marker',
    marker: 'css',
    target: 100.5,
    focus_weeks: 6,
    date: '2027-03-07',
  }

  it('fills its field as the language writes it, and sends it with a point', () => {
    speaking(language)
    const draft = storedMarker(GOAL, 1, BOUNDS)
    expect(draft.target).toBe(typed)
    expect(markerSent(draft).target_pace).toBe('1:40.5')
  })

  it('is set aside and taken back with a point', () => {
    speaking(language)
    expect(markerGivenBack(GOAL).target_pace).toBe('1:40.5')
  })
})

it.each([
  {
    language: 'pt',
    unit: /, por 100 m$/,
    hint: 'Minutos e dois dígitos de segundos, como 1:40, ou com meio segundo, como 1:40,5, de 0:50 a 5:00.',
  },
  {
    language: 'es',
    unit: /, por 100 m$/,
    hint: 'Minutos y dos dígitos de segundos, como 1:40, o con medio segundo, como 1:40,5, de 0:50 a 5:00.',
  },
] as const)(
  'the form of a marker goal says in $language how its target is typed',
  async ({ language, unit, hint }) => {
    speaking(language)
    const goal: Goal = {
      ...goalsExample.in_force[0]!,
      type: 'marker',
      name: null,
      discipline: null,
      format: null,
      legs: null,
      sports: ['swim'],
      marker: 'css',
      target: 100.5,
      focus_weeks: 6,
      not_practiced: [],
    }
    stubBackend({
      ...settingsRoutes(),
      'GET /api/v1/goals': () =>
        Response.json({ ...goalsExample, in_force: [goal] }),
    })
    renderApp('/settings')
    await waitFor(() =>
      expect(document.querySelector('#goal [role="group"]')).not.toBeNull(),
    )
    const group = document.querySelector<HTMLElement>('#goal [role="group"]')!
    await userEvent.setup().click(within(group).getAllByRole('button')[0]!)

    const field = within(group).getByRole('textbox', { name: unit })
    expect(field).toHaveValue('1:40,5')
    expect(field).toHaveAccessibleDescription(hint)
  },
)
