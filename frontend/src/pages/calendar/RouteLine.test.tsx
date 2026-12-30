import { fireEvent, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { ActivityRoute, Recording } from '../../api/types'
import { besideAnActivity } from '../../test/activityPage'
import { loggedIn, stubBackend } from '../../test/backend'
import { coachOffRoutes } from '../../test/coach'
import {
  activityExample,
  activityRecordingExample,
  activityRouteExample,
} from '../../test/examples'
import { noRoute, routeRead } from '../../test/recording'
import { renderApp } from '../../test/render'

/** The route, on the page of an activity (spec 4.1). Every shape is made up. */

const ID = activityExample.id
const PATH = `/api/v1/activities/${ID}/route`

type Routes = Parameters<typeof stubBackend>[0]

function open(
  routes: Routes = {},
  recording: Recording = activityRecordingExample,
) {
  const calls = stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    ...coachOffRoutes,
    [`GET /api/v1/activities/${ID}`]: () => Response.json(activityExample),
    ...besideAnActivity(ID, recording),
    ...routes,
  })
  renderApp(`/calendar/activity/${ID}`)
  return () => calls.filter((one) => one.path === PATH).length
}

const answering = (route: ActivityRoute): Routes => ({
  [routeRead(ID)]: () => Response.json(route),
})

const show = () => screen.findByRole('button', { name: 'Show the route' })
const picture = () =>
  screen.findByRole('img', { name: /^The shape of the route/ })
const slider = () =>
  screen.getByRole('slider', { name: 'Moment shown in the charts' })
const heading = () => screen.getByRole('heading', { name: 'Route' })

/** A route with no place, as of a virtual road: the line alone draws it. */
const ofNoPlace: ActivityRoute = {
  ...activityRouteExample,
  latitude_deg: null,
  longitude_deg: null,
  virtual: true,
}

/** The picture of the route, asked for as the athlete does. */
async function drawn(route: ActivityRoute) {
  open(answering(route))
  await userEvent.click(await show())
  return picture()
}

const numberOf = (element: Element | null, name: string) =>
  Number(element!.getAttribute(name))

describe('asking for the route', () => {
  it('asks nothing before the press, then once, and moves the focus to what came', async () => {
    const user = userEvent.setup()
    let answer: (response: Response) => void = () => {}
    const asked = open({
      [routeRead(ID)]: () =>
        new Promise<Response>((resolve) => (answer = resolve)),
    })
    const button = await show()
    expect(asked()).toBe(0)
    expect(screen.queryByRole('heading', { name: 'Route' })).toBeNull()

    await user.click(button)

    const waiting = screen.getByRole('button', {
      name: 'Asking Intervals.icu for the route…',
    })
    expect(waiting).toBeDisabled()
    await user.click(waiting)

    answer(Response.json(ofNoPlace))
    expect(await picture()).toBeInTheDocument()
    expect(heading()).toHaveFocus()
    expect(asked()).toBe(1)
    expect(screen.queryByRole('button', { name: /route/ })).toBeNull()
  })

  it('offers none where the server does not', async () => {
    open({}, { ...activityRecordingExample, route_offered: false })

    await screen.findByRole('slider')
    expect(screen.queryByRole('button', { name: 'Show the route' })).toBeNull()
  })

  it.each([
    noRoute,
    {
      ...noRoute,
      state: 'not_from_intervals' as const,
      sentence:
        'This recording did not come from Intervals.icu, so it has no route.',
    },
    {
      ...noRoute,
      state: 'indoors' as const,
      sentence: 'This workout was indoors, so it has no route.',
    },
  ])("says the server's sentence when it is $state", async (route) => {
    open(answering(route))
    await userEvent.click(await show())

    expect(await screen.findByText(route.sentence!)).toBeInTheDocument()
    expect(heading()).toHaveFocus()
    expect(screen.queryByRole('img', { name: /route/ })).toBeNull()
  })

  it('says why it did not come, and asks again only when told to', async () => {
    const user = userEvent.setup()
    let away = true
    const asked = open({
      'GET /health': () => Response.json({ status: 'ok' }),
      [routeRead(ID)]: () =>
        away
          ? Response.json(
              { detail: 'Intervals.icu could not be reached' },
              { status: 502 },
            )
          : Response.json(ofNoPlace),
    })
    await user.click(await show())

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Intervals.icu could not be reached.',
    )
    expect(heading()).toHaveFocus()
    // Coming back to the page asks nothing by itself.
    fireEvent(window, new Event('visibilitychange'))
    fireEvent(window, new Event('focus'))
    expect(asked()).toBe(1)

    away = false
    await user.click(screen.getByRole('button', { name: 'Try again' }))

    expect(await picture()).toBeInTheDocument()
    expect(screen.queryByRole('alert')).toBeNull()
    expect(heading()).toHaveFocus()
    expect(asked()).toBe(2)
  })
})

describe('the picture', () => {
  it('names the start and the finish, marks the climb, and says what it is', async () => {
    const route = await drawn(ofNoPlace)

    expect(route).toHaveAccessibleName(
      'The shape of the route, with north at the top and the start, the finish and 1 climb marked.',
    )
    expect(within(route).getByText('Start')).toBeInTheDocument()
    expect(within(route).getByText('Finish')).toBeInTheDocument()
    expect(route.querySelectorAll('[data-climb]')).toHaveLength(1)
    for (const note of [
      'The line is the shape of the route, with north at the top. There is no map under it, and nothing here says where it is.',
      'The dot is the moment shown in the charts.',
      'The thicker, darker stretches of the line are the climbs.',
    ]) {
      expect(screen.getByText(note)).toBeInTheDocument()
    }
  })

  it('has north up, and a metre as long either way', async () => {
    const route = await drawn(ofNoPlace)

    const start = route.querySelector('[data-start]')
    const finish = route.querySelector('[data-finish]')
    // The square is 16 pixels wide, around its place.
    const east = numberOf(finish, 'x') + 8 - numberOf(start, 'cx')
    const north = numberOf(start, 'cy') - (numberOf(finish, 'y') + 8)
    // The example ends 274 m east and 376 m north of where it starts.
    expect(north).toBeGreaterThan(0)
    expect(east / north).toBeCloseTo(274 / 376, 5)
  })

  it('breaks the line where the route has a hole', async () => {
    const route = await drawn(ofNoPlace)

    // One hole, so two pieces, each beginning with a move.
    const line = route.querySelector('[data-route]')!.getAttribute('d')!
    expect(line.match(/M/g)).toHaveLength(2)
  })

  it('gives a road straight out and back a box, not a hairline', async () => {
    const route = await drawn({
      ...ofNoPlace,
      east_m: [0, 500, 1000, 500, 0],
      north_m: [0, 0, 0, 0, 0],
      width_m: 1000,
      height_m: 0,
      last_point: 4,
      shares_the_points: false,
      climbs: null,
    })

    // 608 pixels for 1,000 m, a quarter of that high, and 30 above and below.
    expect(route).toHaveAttribute('height', '212')
    expect(numberOf(route.querySelector('[data-start]'), 'cy')).toBe(106)
  })

  it('has a dot that follows the moment of the charts, and none in a hole', async () => {
    const user = userEvent.setup()
    const route = await drawn(ofNoPlace)
    const dot = () => route.querySelector('[data-moment]')
    const start = route.querySelector('[data-start]')
    expect(numberOf(dot(), 'cx')).toBe(numberOf(start, 'cx'))

    slider().focus()
    await user.keyboard('{ArrowRight}')
    expect(numberOf(dot(), 'cx')).toBeGreaterThan(numberOf(start, 'cx'))

    // The sixth point has no place.
    await user.keyboard('{Home}{ArrowRight>5/}')
    expect(slider()).toHaveAttribute('aria-valuenow', '5')
    expect(dot()).toBeNull()
  })

  it('chooses the moment of the charts from the line', async () => {
    const route = await drawn(ofNoPlace)
    const finish = route.querySelector('[data-finish]')

    fireEvent.pointerMove(route, {
      pointerType: 'mouse',
      clientX: numberOf(finish, 'x') + 8,
      clientY: numberOf(finish, 'y') + 8,
    })
    expect(slider()).toHaveAttribute('aria-valuenow', '11')

    fireEvent.pointerLeave(route, { pointerType: 'mouse' })
    await waitFor(() => expect(slider()).toHaveAttribute('aria-valuenow', '0'))
  })

  it('stays on the way it is on, where the road is passed twice', async () => {
    const user = userEvent.setup()
    const route = await drawn({
      ...ofNoPlace,
      east_m: [0, 20, 40, 60, 80, 100, 100, 80, 60, 40, 20, 0],
      north_m: Array.from({ length: 12 }, () => 0),
      width_m: 100,
      height_m: 0,
      climbs: [],
    })
    slider().focus()
    await user.keyboard('{End}{ArrowLeft}')
    const at = numberOf(route.querySelector('[data-moment]'), 'cx')

    // The same place is the second point too, on the way out.
    fireEvent.pointerMove(route, {
      pointerType: 'mouse',
      clientX: at,
      clientY: numberOf(route.querySelector('[data-moment]'), 'cy'),
    })

    expect(slider()).toHaveAttribute('aria-valuenow', '10')
  })

  it('says that the road is a virtual one', async () => {
    await drawn(ofNoPlace)

    expect(
      screen.getByText(
        "The road is a virtual one, such as Zwift's, so it is not where you were.",
      ),
    ).toBeInTheDocument()
    expect(screen.queryByText(/OpenStreetMap/)).toBeNull()
  })

  it('is a line alone when its points are not those of the charts', async () => {
    const route = await drawn({
      ...ofNoPlace,
      shares_the_points: false,
      climbs: null,
    })

    expect(route).toHaveAccessibleName(
      'The shape of the route, with north at the top and the start and the finish marked.',
    )
    expect(route.querySelector('[data-moment]')).toBeNull()
    expect(route.querySelector('[data-climb]')).toBeNull()
    expect(screen.queryByText(/^The dot is/)).toBeNull()
    expect(screen.queryByText(/^The thicker/)).toBeNull()

    fireEvent.pointerMove(route, {
      pointerType: 'mouse',
      clientX: 600,
      clientY: 10,
    })
    expect(slider()).toHaveAttribute('aria-valuenow', '0')
  })
})

describe('a map that does not come', () => {
  // As a page older than the last deploy, which asks for a file that is gone.
  beforeEach(() => {
    vi.doMock('./RouteMap', () => {
      throw new Error('gone')
    })
  })
  afterEach(() => {
    vi.doUnmock('./RouteMap')
  })

  it('leaves the line alone, and says so', async () => {
    const route = await drawn(activityRouteExample)

    expect(
      screen.getByText(
        'The map could not be loaded, so this is the line alone; reloading the page may bring it.',
      ),
    ).toBeInTheDocument()
    expect(
      screen.getByText(
        'The line is the shape of the route, with north at the top. There is no map under it, and nothing here says where it is.',
      ),
    ).toBeInTheDocument()
    expect(route.querySelectorAll('[data-climb]')).toHaveLength(1)
    expect(route.querySelector('[data-moment]')).not.toBeNull()
    expect(screen.queryByText(/OpenStreetMap/)).toBeNull()
    expect(screen.queryByText(/virtual/)).toBeNull()
  })
})
