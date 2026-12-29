import { waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import serverWords from '../../../mock/words.json'
import type { Goal } from '../../api/types'
import { stubBackend } from '../../test/backend'
import { availabilityExample, goalsExample } from '../../test/examples'
import { speaking } from '../../test/language'
import { renderApp } from '../../test/render'
import { settingsRoutes } from '../../test/settings'
import type { Language } from '../../words/language'
import { givenBack } from './eventDraft'

/**
 * The three text fields of Settings that hold a decimal, in Portuguese and
 * Spanish: an event's distance, a triathlon's legs and the weekly hours. Each
 * is filled and typed with a comma and sent as a number. A pace has tests of
 * its own (`typedPace.languages.test.tsx`), and the English is held by those
 * of the screen. The fields are found by what they are, not by their labels.
 */

const ID = goalsExample.in_force[0]!.id!
const CHANGE_GOAL = `PUT /api/v1/goals/${ID}`
const SAVE_WEEK = 'PUT /api/v1/availability'

/** Made up: a ride of 120.5 km. */
const RIDE: Goal = {
  ...goalsExample.in_force[0]!,
  discipline: 'cycling',
  sports: ['bike'],
  format: null,
  legs: null,
  distance_km: 120.5,
  not_practiced: [],
}

/** Made up: a triathlon of legs of its own. */
const CUSTOM: Goal = {
  ...goalsExample.in_force[0]!,
  format: 'custom',
  legs: { swim_km: 1.2, bike_km: 45.5, run_km: 10 },
  distance_km: 56.7,
}

const DISTANCE_REFUSED = 'The distance has to be between 1 and 1,000 km'
const HOURS_REFUSED =
  'The weekly hours have to be between 1 and 40, in half hours'

/** A sentence of the server's as it sends it in `language`. */
const inWords = (english: string, language: Language) =>
  serverWords.find((one) => one.en === english)![language]

const refusing = (english: string, language: Language) => () =>
  Response.json({ detail: inWords(english, language) }, { status: 422 })

/** The first button of a part of a section opens the form; its decimal fields. */
async function openForm(
  part: string,
  routes: Parameters<typeof stubBackend>[0],
) {
  const calls = stubBackend({ ...settingsRoutes(), ...routes })
  renderApp('/settings')
  await waitFor(() =>
    expect(document.querySelector(`${part} button`)).not.toBeNull(),
  )
  const user = userEvent.setup()
  await user.click(document.querySelector<HTMLElement>(`${part} button`)!)
  const form = document.querySelector<HTMLFormElement>(`${part} form`)!
  const fields = [
    ...form.querySelectorAll<HTMLInputElement>('input[inputmode="decimal"]'),
  ]
  const sent = () => calls.find((call) => call.method === 'PUT')?.body
  return { form, fields, user, sent }
}

const openGoal = (goal: Goal, answer: () => Response) =>
  openForm('#goal [role="group"]', {
    'GET /api/v1/goals': () =>
      Response.json({ ...goalsExample, in_force: [goal] }),
    [CHANGE_GOAL]: answer,
  })

const openWeek = (hours: number | null, answer: () => Response) =>
  openForm('#availability', {
    'GET /api/v1/availability': () =>
      Response.json({ ...availabilityExample, weekly_hours_max: hours }),
    [SAVE_WEEK]: answer,
  })

const goalsAsTheyStand = () => Response.json(goalsExample)
const weekAsItStands = () => Response.json(availabilityExample)

describe.each([
  {
    language: 'pt',
    distance:
      'Uma distância, uma duração ou as duas. Decimais com vírgula, como 120,5.',
    leg: 'Decimais com vírgula, como 1,5.',
    hours: 'De meia em meia hora, como 7,5. Vazio: as janelas são o limite.',
  },
  {
    language: 'es',
    distance:
      'Una distancia, una duración o ambas. Decimales con coma, como 120,5.',
    leg: 'Decimales con coma, como 1,5.',
    hours:
      'De media en media hora, como 7,5. Vacío: las franjas son el límite.',
  },
] as const)('a decimal typed in $language', (said) => {
  it('is an event’s distance with a comma, sent as a number', async () => {
    speaking(said.language)
    const { fields, user, sent } = await openGoal(RIDE, goalsAsTheyStand)
    const [field] = fields
    expect(fields).toHaveLength(1)
    expect(field).toHaveValue('120,5')
    expect(field).toHaveAccessibleDescription(said.distance)

    await user.clear(field!)
    await user.type(field!, '98,5{Enter}')
    await waitFor(() => expect(sent()).toMatchObject({ distance_km: 98.5 }))
  })

  it('goes back as the number stored when nothing is changed', async () => {
    speaking(said.language)
    const { fields, user, sent } = await openGoal(RIDE, goalsAsTheyStand)
    await user.type(fields[0]!, '{Enter}')
    await waitFor(() => expect(sent()).toMatchObject({ distance_km: 120.5 }))
    expect(givenBack(RIDE).distance_km).toBe(120.5)
  })

  it('does not take a point for the mark: the server refuses the distance, and it stays as typed', async () => {
    speaking(said.language)
    const { form, fields, user, sent } = await openGoal(
      RIDE,
      refusing(DISTANCE_REFUSED, said.language),
    )
    await user.clear(fields[0]!)
    await user.type(fields[0]!, '1.000{Enter}')

    expect(await within(form).findByRole('alert')).toHaveTextContent(
      `${inWords(DISTANCE_REFUSED, said.language)}.`,
    )
    expect(sent()).toMatchObject({ distance_km: 0 })
    expect(fields[0]).toHaveValue('1.000')
  })

  it('is each leg of a triathlon with a comma, sent as numbers', async () => {
    speaking(said.language)
    const { fields, user, sent } = await openGoal(CUSTOM, goalsAsTheyStand)
    expect(fields.map((field) => field.value)).toEqual(['1,2', '45,5', '10'])
    for (const field of fields) {
      expect(field).toHaveAccessibleDescription(said.leg)
    }

    await user.clear(fields[0]!)
    await user.type(fields[0]!, '1,9')
    await user.clear(fields[2]!)
    // A point is not the mark: no number, for the server to refuse.
    await user.type(fields[2]!, '21.1{Enter}')
    await waitFor(() =>
      expect(sent()).toMatchObject({
        distance_km: null,
        legs: { swim_km: 1.9, bike_km: 45.5, run_km: 0 },
      }),
    )
  })

  it('is the weekly hours with a comma, sent as a number', async () => {
    speaking(said.language)
    const { fields, user, sent } = await openWeek(7.5, weekAsItStands)
    const [field] = fields
    expect(fields).toHaveLength(1)
    expect(field).toHaveValue('7,5')
    expect(field).toHaveAccessibleDescription(said.hours)

    await user.type(field!, '{Enter}')
    await waitFor(() => expect(sent()).toMatchObject({ weekly_hours_max: 7.5 }))
  })

  it('does not take a point for the mark in the weekly hours either', async () => {
    speaking(said.language)
    const { form, fields, user, sent } = await openWeek(
      null,
      refusing(HOURS_REFUSED, said.language),
    )
    expect(fields[0]).toHaveValue('')
    await user.type(fields[0]!, '7.5{Enter}')

    expect(await within(form).findByRole('alert')).toHaveTextContent(
      `${inWords(HOURS_REFUSED, said.language)}.`,
    )
    expect(sent()).toMatchObject({ weekly_hours_max: 0 })
    expect(fields[0]).toHaveValue('7.5')
  })
})
