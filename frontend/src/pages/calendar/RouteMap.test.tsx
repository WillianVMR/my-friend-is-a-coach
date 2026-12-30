import { cleanup, fireEvent, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { Browser } from 'leaflet'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { ActivityRoute } from '../../api/types'
import { besideAnActivity } from '../../test/activityPage'
import { loggedIn, stubBackend } from '../../test/backend'
import { coachOffRoutes } from '../../test/coach'
import {
  activityExample,
  activityRecordingExample,
  activityRouteExample,
} from '../../test/examples'
import { routeRead } from '../../test/recording'
import { renderApp } from '../../test/render'
import { OPENSTREETMAP_TILES, OUR_TILES, tilesIn } from './tiles'

/**
 * The route on a map (spec 4.1). The place is made up, in the open sea, and no
 * test asks OpenStreetMap for anything: the tiles are our own, and the test
 * environment loads no picture.
 */

const ID = activityExample.id

beforeEach(() => {
  // The test environment has no layout, and a map of no size shows nothing.
  vi.spyOn(HTMLElement.prototype, 'clientWidth', 'get').mockReturnValue(640)
  vi.spyOn(HTMLElement.prototype, 'clientHeight', 'get').mockReturnValue(400)
})

afterEach(() => {
  // The map goes before its size does.
  cleanup()
  vi.restoreAllMocks()
})

async function mapOf(route: ActivityRoute = activityRouteExample) {
  stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    ...coachOffRoutes,
    [`GET /api/v1/activities/${ID}`]: () => Response.json(activityExample),
    ...besideAnActivity(ID, activityRecordingExample),
    [routeRead(ID)]: () => Response.json(route),
  })
  renderApp(`/calendar/activity/${ID}`)
  await userEvent.click(
    await screen.findByRole('button', { name: 'Show the route' }),
  )
  const map = await screen.findByRole('group', { name: /^The route on a map/ })
  // The dot is the last to come, and the pointer is listened to with it.
  const last = route.shares_the_points ? '[data-moment]' : '[data-start]'
  await waitFor(() => expect(map.querySelector(last)).not.toBeNull())
  return map
}

const slider = () =>
  screen.getByRole('slider', { name: 'Moment shown in the charts' })

/** Where a mark stands on the map, in pixels: what holds it is moved there. */
function placeOf(mark: Element | null) {
  const holder = mark!.closest<HTMLElement>('.leaflet-marker-icon')!
  return {
    x: Number.parseFloat(holder.style.left),
    y: Number.parseFloat(holder.style.top),
  }
}

const tiles = (map: Element) => [
  ...map.querySelectorAll<HTMLImageElement>('img.leaflet-tile'),
]

/** How far in the map is, by the tiles it asks for. */
const zoomOf = (map: Element) =>
  Math.max(
    ...tiles(map).map((tile) =>
      Number(new URL(tile.src).pathname.split('/').at(-3)),
    ),
  )

describe('the tiles', () => {
  it("are OpenStreetMap's, at the address its policy gives, but in the tests and the mock", () => {
    expect(OPENSTREETMAP_TILES).toBe(
      'https://tile.openstreetmap.org/{z}/{x}/{y}.png',
    )
    expect(tilesIn('production')).toBe(OPENSTREETMAP_TILES)
    expect(tilesIn('development')).toBe(OPENSTREETMAP_TILES)
    expect(tilesIn('mock')).toBe(OUR_TILES)
    expect(tilesIn('test')).toBe(OUR_TILES)
    expect(OUR_TILES).toMatch(/^\/[^/]/)
  })

  it('are asked of ourselves here, with the origin alone sent to another host', async () => {
    const map = await mapOf()

    expect(tiles(map).length).toBeGreaterThan(0)
    for (const tile of tiles(map)) {
      expect(new URL(tile.src).origin).toBe(window.location.origin)
      expect(tile.referrerPolicy).toBe('strict-origin-when-cross-origin')
    }
  })

  it('are credited on the map, with the link its licence asks for', async () => {
    const map = await mapOf()

    const credit = screen.getByRole('link', {
      name: '© OpenStreetMap contributors',
    })
    expect(map).toContainElement(credit)
    expect(credit).toHaveAttribute(
      'href',
      'https://www.openstreetmap.org/copyright',
    )
  })
})

describe('the line on the map', () => {
  it('is named, marked and explained', async () => {
    const map = await mapOf()

    expect(map).toHaveAccessibleName(
      'The route on a map, with the start, the finish and 1 climb marked.',
    )
    expect(map).toHaveTextContent('Start')
    expect(map).toHaveTextContent('Finish')
    expect(map.querySelectorAll('[data-climb]')).toHaveLength(1)
    for (const note of [
      "The map's pictures come from OpenStreetMap, which sees the area shown. Your positions are not kept.",
      'The dot is the moment shown in the charts.',
      'The thicker, darker stretches of the line are the climbs.',
    ]) {
      expect(screen.getByText(note)).toBeInTheDocument()
    }
    expect(screen.queryByText(/There is no map under it/)).toBeNull()
  })

  it('is fitted to the frame, north up and east to the right', async () => {
    const map = await mapOf()

    // The example ends north and east of where it starts.
    const start = placeOf(map.querySelector('[data-start]'))
    const finish = placeOf(map.querySelector('[data-finish]'))
    expect(finish.x).toBeGreaterThan(start.x)
    expect(finish.y).toBeLessThan(start.y)
    for (const { x, y } of [start, finish]) {
      expect(x).toBeGreaterThan(0)
      expect(x).toBeLessThan(640)
      expect(y).toBeGreaterThan(0)
      expect(y).toBeLessThan(400)
    }
  })

  it('breaks where the route has a hole', async () => {
    const map = await mapOf()

    const line = map.querySelector('[data-route]')!.getAttribute('d')!
    expect(line.match(/M/g)).toHaveLength(2)
  })

  it('has a dot that follows the charts, and none in a hole', async () => {
    const user = userEvent.setup()
    const map = await mapOf()
    const dot = () => map.querySelector('[data-moment]')
    const start = placeOf(map.querySelector('[data-start]'))
    expect(placeOf(dot())).toEqual(start)

    slider().focus()
    await user.keyboard('{ArrowRight}')
    expect(placeOf(dot()).x).toBeGreaterThan(start.x)

    // The sixth point has no place.
    await user.keyboard('{Home}{ArrowRight>5/}')
    expect(slider()).toHaveAttribute('aria-valuenow', '5')
    expect(dot()).toBeNull()
  })

  it('is a line alone when its points are not those of the charts', async () => {
    const map = await mapOf({
      ...activityRouteExample,
      shares_the_points: false,
      climbs: null,
    })

    expect(map).toHaveAccessibleName(
      'The route on a map, with the start and the finish marked.',
    )
    expect(map.querySelector('[data-moment]')).toBeNull()
    expect(map.querySelector('[data-climb]')).toBeNull()
    expect(screen.queryByText(/^The dot is/)).toBeNull()

    const { x, y } = placeOf(map.querySelector('[data-finish]'))
    fireEvent.pointerMove(map, { pointerType: 'mouse', clientX: x, clientY: y })
    expect(slider()).toHaveAttribute('aria-valuenow', '0')
  })
})

describe('choosing a moment on the map', () => {
  it('follows a mouse along the line, and lets go away from it', async () => {
    const map = await mapOf()
    const { x, y } = placeOf(map.querySelector('[data-finish]'))

    fireEvent.pointerMove(map, { pointerType: 'mouse', clientX: x, clientY: y })
    expect(slider()).toHaveAttribute('aria-valuenow', '11')

    fireEvent.pointerMove(map, {
      pointerType: 'mouse',
      clientX: x + 200,
      clientY: y,
    })
    await waitFor(() => expect(slider()).toHaveAttribute('aria-valuenow', '0'))

    fireEvent.pointerMove(map, { pointerType: 'mouse', clientX: x, clientY: y })
    expect(slider()).toHaveAttribute('aria-valuenow', '11')
    fireEvent.pointerLeave(map, { pointerType: 'mouse' })
    await waitFor(() => expect(slider()).toHaveAttribute('aria-valuenow', '0'))
  })

  it('leaves a moment chosen from the keyboard while the mouse is not on the line', async () => {
    const user = userEvent.setup()
    const map = await mapOf()
    slider().focus()
    await user.keyboard('{ArrowRight>3/}')

    fireEvent.pointerMove(map, { pointerType: 'mouse', clientX: 1, clientY: 1 })
    fireEvent.pointerLeave(map, { pointerType: 'mouse' })

    expect(slider()).toHaveAttribute('aria-valuenow', '3')
  })

  it('chooses nothing while a button is down, which moves the map', async () => {
    const map = await mapOf()
    const { x, y } = placeOf(map.querySelector('[data-finish]'))

    fireEvent.pointerMove(map, {
      pointerType: 'mouse',
      buttons: 1,
      clientX: x,
      clientY: y,
    })

    expect(slider()).toHaveAttribute('aria-valuenow', '0')
  })

  it('takes a tap by touch, and not a finger that moves', async () => {
    const map = await mapOf()
    const { x, y } = placeOf(map.querySelector('[data-finish]'))
    const at = { pointerType: 'touch', clientX: x, clientY: y }

    fireEvent.pointerDown(map, at)
    fireEvent.pointerMove(map, at)
    expect(slider()).toHaveAttribute('aria-valuenow', '0')

    fireEvent.click(map, { clientX: x, clientY: y })
    expect(slider()).toHaveAttribute('aria-valuenow', '11')

    // A tap away from the line changes nothing.
    fireEvent.pointerDown(map, { ...at, clientX: 1, clientY: 1 })
    fireEvent.click(map, { clientX: 1, clientY: 1 })
    expect(slider()).toHaveAttribute('aria-valuenow', '11')
  })
})

describe('moving the map', () => {
  it('zooms by its buttons', async () => {
    const user = userEvent.setup()
    // Far enough across that the map does not start at its closest.
    const map = await mapOf({
      ...activityRouteExample,
      longitude_deg: activityRouteExample.longitude_deg!.map((one, index) =>
        one === null ? null : -40 + index * 0.05,
      ),
    })
    const before = zoomOf(map)

    await user.click(screen.getByRole('button', { name: 'Zoom in' }))
    expect(zoomOf(map)).toBe(before + 1)
    await user.click(screen.getByRole('button', { name: 'Zoom out' }))
    await user.click(screen.getByRole('button', { name: 'Zoom out' }))
    expect(zoomOf(map)).toBe(before - 1)
  })

  it('leaves the wheel to the page until the map is clicked, and after the mouse leaves', async () => {
    const map = await mapOf()
    /** Whether the page would scroll: the map takes a wheel by refusing the default. */
    const scrolls = () => fireEvent.wheel(map, { deltaY: 100 })
    expect(scrolls()).toBe(true)

    fireEvent.click(map, { clientX: 1, clientY: 1 })
    expect(scrolls()).toBe(false)

    fireEvent.mouseLeave(map)
    expect(scrolls()).toBe(true)
  })
})

describe('leaving the page while the map moves', () => {
  // What Leaflet had still to do when the map went must not throw. Its timers
  // are held here, and run once the map is gone: an error in one is thrown by
  // the line that runs it, whatever the speed of the machine.
  const holdTimers = () =>
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
  const frame = () =>
    new Promise((done) => {
      requestAnimationFrame(done)
    })

  /** A map that zooms and glides, which the test environment has none of. */
  async function movingMap() {
    vi.spyOn(window, 'matchMedia').mockReturnValue({
      matches: false,
      addEventListener: () => {},
      removeEventListener: () => {},
    } as unknown as MediaQueryList)
    vi.spyOn(Browser, 'any3d', 'get').mockReturnValue(true)
    return mapOf()
  }

  it('does not zoom from a turn of the wheel still to be taken', async () => {
    const map = await mapOf()
    fireEvent.click(map, { clientX: 1, clientY: 1 })
    holdTimers()
    fireEvent.wheel(map, { deltaY: 100 })
    expect(vi.getTimerCount()).toBeGreaterThan(0)

    cleanup()

    expect(() => vi.runAllTimers()).not.toThrow()
  })

  it('does not finish a zoom that was under way', async () => {
    const map = await movingMap()
    holdTimers()
    fireEvent.click(screen.getByRole('button', { name: 'Zoom out' }))
    await frame()
    await frame()
    expect(map.querySelector('.leaflet-zoom-anim')).not.toBeNull()

    cleanup()

    expect(() => vi.runAllTimers()).not.toThrow()
  })

  it('does not glide on after a drag', async () => {
    const map = await movingMap()
    // The clock too: how fast the map was dragged is worked out from it.
    vi.useFakeTimers({ toFake: ['Date'] })
    const errors: unknown[] = []
    const heard = (event: ErrorEvent) => errors.push(event.error)
    window.addEventListener('error', heard)
    fireEvent.mouseDown(map, { which: 1, clientX: 300, clientY: 200 })
    for (const clientX of [310, 330, 350]) {
      vi.setSystemTime(Date.now() + 10)
      fireEvent.mouseMove(map, { clientX, clientY: 200 })
    }
    expect(document.body).toHaveClass('leaflet-dragging')
    fireEvent.mouseUp(map, { clientX: 350, clientY: 200 })

    cleanup()
    // After the frame in which the map would have begun to glide.
    await frame()

    window.removeEventListener('error', heard)
    expect(errors).toEqual([])
  })
})
