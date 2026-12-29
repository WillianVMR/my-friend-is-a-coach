import { screen, waitFor, within } from '@testing-library/react'
import { expect, it } from 'vitest'
import type { Goal, GoalState } from '../../api/types'
import { stubBackend } from '../../test/backend'
import { goalsExample } from '../../test/examples'
import { renderApp } from '../../test/render'
import { settingsRoutes } from '../../test/settings'

/**
 * The line of an earlier goal, in every form its parts can give it: what the
 * goal was, its day, its lighter days and its state, each part there or not.
 * In English; the other languages are in `GoalSection.languages.test.tsx`.
 * Every goal is made up, and some are of a shape the server never sends.
 */

const EVENT: Goal = {
  ...goalsExample.earlier[0]!,
  discipline: null,
  sports: [],
  format: null,
  legs: null,
  can_take_back: false,
}
const MARKER: Goal = { ...EVENT, type: 'marker', name: null, marker: 'css' }
const LEGS = { swim_km: 1.5, bike_km: 40, run_km: 10 }

const WHAT: { goal: Goal; said: string; day: string }[] = [
  {
    goal: { ...MARKER, sports: ['swim'] },
    said: 'Swim, ',
    day: 'test day 7 Mar 2027, ',
  },
  { goal: MARKER, said: '', day: 'test day 7 Mar 2027, ' },
  { goal: EVENT, said: '', day: '7 Mar 2027, ' },
  {
    goal: { ...EVENT, discipline: 'cycling' },
    said: 'Cycling, ',
    day: '7 Mar 2027, ',
  },
  {
    goal: { ...EVENT, discipline: 'triathlon', format: 'half' },
    said: 'Triathlon, Half distance, ',
    day: '7 Mar 2027, ',
  },
  {
    goal: { ...EVENT, discipline: 'triathlon', format: 'olympic', legs: LEGS },
    said: 'Triathlon, Olympic (swim 1.5 km, ride 40 km, run 10 km), ',
    day: '7 Mar 2027, ',
  },
]

const LIGHTER: { light_days: number | null; said: string }[] = [
  { light_days: null, said: '' },
  { light_days: 1, said: '1 lighter day before, ' },
  { light_days: 4, said: '4 lighter days before, ' },
]

const STATE: { state: GoalState; said: string }[] = [
  { state: 'in_force', said: 'in force' },
  { state: 'past', said: 'past' },
  { state: 'set_aside', said: 'set aside' },
]

const FORMS = WHAT.flatMap((what) =>
  ['2027-03-07', null].flatMap((date) =>
    LIGHTER.flatMap((lighter) =>
      STATE.map((state) => ({
        goal: {
          ...what.goal,
          date,
          light_days: lighter.light_days,
          state: state.state,
        },
        said: `${what.said}${date === null ? '' : what.day}${lighter.said}${state.said}`,
      })),
    ),
  ),
)

it('says what an earlier goal was in each of its 108 forms', async () => {
  expect(FORMS).toHaveLength(108)
  stubBackend({
    ...settingsRoutes(),
    'GET /api/v1/goals': () =>
      Response.json({
        ...goalsExample,
        earlier: FORMS.map(({ goal }, index) => ({
          ...goal,
          id: `made-up-${index}`,
        })),
      }),
  })
  renderApp('/settings')
  const section = await screen.findByRole('region', { name: 'Goal' })
  await waitFor(() =>
    expect(within(section).queryByText('Loading…')).toBeNull(),
  )

  const lines = Array.from(
    section.querySelectorAll('details li'),
    // The name, then the line.
    (item) => item.children[1]!.textContent,
  )
  expect(lines).toEqual(FORMS.map((form) => form.said))
})
