import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { FuelSaid } from '../../api/types'
import { loggedIn, stubBackend } from '../../test/backend'
import { checkInRoute } from '../../test/checkIn'
import { coachOffRoutes } from '../../test/coach'
import {
  planSessionExample,
  planSessionRunExample,
  planSessionWrittenExample,
} from '../../test/examples'
import { comesBefore } from '../../test/read'
import { renderApp } from '../../test/render'

/**
 * "Fuel" on the page of a planned session (step F1): the server's target in
 * whole sentences. The numbers are made up so that nothing on the page gives
 * them: the example lasts 63 min, and 37 to 71 g an hour over it is about 39
 * to 75 g, never 11 to 333.
 */

const NOTE =
  'A starting point from published guidance, not advice made for you.'
const BRICK =
  "This session is a leg of a brick, so what to take goes by the whole brick's length."

const NOTHING: FuelSaid = {
  kind: 'none',
  low_g_per_hour: null,
  high_g_per_hour: null,
  low_g: null,
  high_g: null,
  lower_end_enough: false,
  mix_above_g_per_hour: null,
  practised_up_to_g_per_hour: null,
  by_brick: false,
}

const RANGE: FuelSaid = {
  ...NOTHING,
  kind: 'range',
  low_g_per_hour: 37,
  high_g_per_hour: 71,
  low_g: 11,
  high_g: 333,
}
const TAKE =
  'Take 37 to 71 g of carbohydrate an hour: 11 to 333 g over this session.'

/** Said together when the server gives what some take with practice, here 97 g an hour. */
const PRACTISED = [
  'With practice in training, some athletes take up to 97 g an hour of such a mix.',
  'Studies so far have not shown that it makes you faster than 71 g an hour.',
]

/** The part "Fuel" of the example's page, with this fuel in place of its own. */
async function part(fuel: FuelSaid) {
  stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    ...coachOffRoutes,
    [`GET /api/v1/plan/sessions/${planSessionExample.id}`]: () =>
      Response.json({ ...planSessionExample, fuel }),
    ...checkInRoute(planSessionExample.done!.activity_id),
  })
  renderApp(`/calendar/planned/${planSessionExample.id}`)
  return screen.findByRole('region', { name: 'Fuel' })
}

/** What the part says under its heading, a paragraph each. */
const said = (region: HTMLElement) =>
  within(region)
    .getAllByRole('paragraph')
    .map((one) => one.textContent)

describe('the fuel of a planned session', () => {
  it('stands after the steps and before what is sent', async () => {
    const fuel = await part(NOTHING)

    expect(within(fuel).getByRole('heading', { level: 2 })).toHaveTextContent(
      'Fuel',
    )
    const steps = screen.getByRole('region', { name: 'Steps' })
    const sent = screen.getByRole('region', { name: 'To be sent' })
    expect(comesBefore(steps, fuel)).toBe(true)
    expect(comesBefore(fuel, sent)).toBe(true)
  })

  it('says that nothing is needed', async () => {
    expect(said(await part(NOTHING))).toEqual([
      'No carbohydrate is needed during this session.',
      NOTE,
    ])
  })

  it('says that a small amount is optional', async () => {
    expect(said(await part({ ...NOTHING, kind: 'optional' }))).toEqual([
      'Carbohydrate is optional for this session: a small amount, or a mouth rinse, can help.',
      NOTE,
    ])
  })

  it('gives a range an hour and over the session, both the server’s', async () => {
    expect(said(await part(RANGE))).toEqual([TAKE, NOTE])
  })

  it('says that the lower end is enough when the server says so', async () => {
    expect(said(await part({ ...RANGE, lower_end_enough: true }))).toEqual([
      TAKE,
      'At a low intensity the lower end is enough.',
      NOTE,
    ])
  })

  it('says above what a mix is needed, with the server’s number', async () => {
    expect(said(await part({ ...RANGE, mix_above_g_per_hour: 53 }))).toEqual([
      TAKE,
      'More than 53 g an hour needs a mix of glucose and fructose.',
      NOTE,
    ])
  })

  it('says what some take with practice, with the server’s two numbers', async () => {
    const practised = {
      ...RANGE,
      mix_above_g_per_hour: 53,
      practised_up_to_g_per_hour: 97,
    }
    expect(said(await part(practised))).toEqual([
      TAKE,
      'More than 53 g an hour needs a mix of glucose and fructose.',
      ...PRACTISED,
      NOTE,
    ])
  })

  it('says all of a range at once, the brick last', async () => {
    const all = {
      ...RANGE,
      lower_end_enough: true,
      mix_above_g_per_hour: 53,
      practised_up_to_g_per_hour: 97,
      by_brick: true,
    }
    expect(said(await part(all))).toEqual([
      TAKE,
      'At a low intensity the lower end is enough.',
      'More than 53 g an hour needs a mix of glucose and fructose.',
      ...PRACTISED,
      BRICK,
      NOTE,
    ])
  })

  it.each(['none', 'optional'] as const)(
    'says a leg of a brick is one when its kind is %s too',
    async (kind) => {
      const paragraphs = said(await part({ ...NOTHING, kind, by_brick: true }))
      expect(paragraphs).toHaveLength(3)
      expect(paragraphs.slice(1)).toEqual([BRICK, NOTE])
    },
  )

  it('says that a swim has no target', async () => {
    expect(said(await part({ ...NOTHING, kind: 'not_in_water' }))).toEqual([
      'Nothing is taken in the water, so a swim has no target.',
      NOTE,
    ])
  })

  it.each([
    ['a ride', planSessionExample],
    ['a run', planSessionRunExample],
    ['a session the coach wrote', planSessionWrittenExample],
  ])('is on the page of %s, from its example', async (_name, example) => {
    expect(said(await part(example.fuel))).toEqual([
      'Carbohydrate is optional for this session: a small amount, or a mouth rinse, can help.',
      NOTE,
    ])
  })
})
