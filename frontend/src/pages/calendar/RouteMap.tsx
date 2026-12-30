import {
  control,
  divIcon,
  latLng,
  latLngBounds,
  map as leafletMap,
  marker,
  point,
  polyline,
  svg,
  tileLayer,
  type LatLng,
  type Map as LeafletMap,
} from 'leaflet'
// Before our own styles, which change some of it.
import 'leaflet/dist/leaflet.css'
import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type ComponentProps,
} from 'react'
import type { ActivityRoute } from '../../api/recording'
import type { LineChart } from '../../charts/LineChart'
import type { WordsOf } from '../../words/catalog'
import { useWords } from '../../words/useLanguage'
import { nearestPlace } from './nearestPlace'
import { routeWords } from './recordingWords'
import styles from './routeMap.module.css'
import { tilesIn } from './tiles'

/**
 * The route of a workout outdoors on a map that moves (spec 4.1, D26). The one
 * file that takes Leaflet, so that both are loaded only once there is a route
 * to put on it: never import this file but with `import()`.
 */

const CREDIT =
  '<a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noopener">© OpenStreetMap contributors</a>'

/** The closest OpenStreetMap has tiles for, and the closest a short route starts at. */
const CLOSEST = { ever: 19, atFirst: 17 }
/** Room around the line for its marks and their names, in pixels: across, and up. */
const ROOM: [number, number] = [20, 36]
/** How far from the line a pointer still chooses a moment of it, in pixels. */
const REACH = 40

type Words = WordsOf<(typeof routeWords)['en']>

export function RouteMap({
  route,
  shown,
  onChoose,
}: { route: ActivityRoute } & Pick<
  ComponentProps<typeof LineChart>,
  'shown' | 'onChoose'
>) {
  const words = useWords(routeWords)
  const frame = useRef<HTMLDivElement>(null)
  const [map, setMap] = useState<LeafletMap | null>(null)
  const places = useMemo(() => placesOf(route), [route])
  const { shares_the_points: shared } = route
  const moment = shared ? (places[shown] ?? null) : null
  const climbs = route.climbs?.length ?? 0

  useEffect(() => {
    const element = frame.current
    if (element === null) return
    const made = drawOn(element, route, places, words)
    setMap(made)
    return () => removeForGood(made)
  }, [places, route, words])

  useEffect(() => {
    if (map === null || moment === null) return
    const dot = mark(moment, 'moment').addTo(map)
    return () => {
      dot.remove()
    }
  }, [map, moment])

  // The pointer both moves the map and chooses a moment: a mouse chooses as it
  // passes over the line with no button down, and a finger with a tap.
  const chosen = useRef(false)
  const byMouse = useRef(true)
  useEffect(() => {
    const element = frame.current
    if (map === null || element === null || !shared) return
    const nearest = (event: MouseEvent) =>
      nearestPlace(
        places.map((place) =>
          place === null ? null : map.latLngToContainerPoint(place),
        ),
        map.mouseEventToContainerPoint(event),
        shown,
        REACH,
      )
    const letGo = () => {
      if (!chosen.current) return
      chosen.current = false
      onChoose(null, 'mouse')
    }
    const down = (event: PointerEvent) => {
      byMouse.current = event.pointerType === 'mouse'
    }
    const move = (event: PointerEvent) => {
      if (event.pointerType !== 'mouse' || event.buttons !== 0) return
      const index = nearest(event)
      if (index === null) return letGo()
      chosen.current = true
      onChoose(index, 'mouse')
    }
    const leave = (event: PointerEvent) => {
      if (event.pointerType === 'mouse') letGo()
    }
    // The map's own click, which a drag and the buttons on it do not make.
    const tap = ({ originalEvent }: { originalEvent: MouseEvent }) => {
      const index = byMouse.current ? null : nearest(originalEvent)
      if (index !== null) onChoose(index, 'touch')
    }
    element.addEventListener('pointerdown', down)
    element.addEventListener('pointermove', move)
    element.addEventListener('pointerleave', leave)
    map.on('click', tap)
    return () => {
      element.removeEventListener('pointerdown', down)
      element.removeEventListener('pointermove', move)
      element.removeEventListener('pointerleave', leave)
      map.off('click', tap)
    }
  }, [map, places, shared, shown, onChoose])

  return (
    <div className={styles.frame}>
      <div
        ref={frame}
        role="group"
        aria-label={climbs === 0 ? words.map : words.mapWithClimbs(climbs)}
        className={styles.map}
      />
    </div>
  )
}

/** Where each point is, or null where the route has a hole. */
function placesOf(route: ActivityRoute): (LatLng | null)[] {
  return (route.latitude_deg ?? []).map((latitude, index) => {
    const longitude = route.longitude_deg?.[index] ?? null
    return latitude === null || longitude === null
      ? null
      : latLng(latitude, longitude)
  })
}

/** The places in stretches: the line stops at a hole and is not joined across it. */
function stretches(places: (LatLng | null)[]): LatLng[][] {
  const found: LatLng[][] = [[]]
  for (const place of places) {
    if (place === null) found.push([])
    else found.at(-1)?.push(place)
  }
  return found.filter((one) => one.length > 0)
}

/** The map in its frame, with the tiles, the line and the marks that stay. */
function drawOn(
  element: HTMLDivElement,
  route: ActivityRoute,
  places: (LatLng | null)[],
  words: Words,
): LeafletMap {
  const moves = !window.matchMedia('(prefers-reduced-motion: reduce)').matches
  const map = leafletMap(element, {
    zoomControl: false,
    // The wheel scrolls the page, until a click says the map is meant.
    scrollWheelZoom: false,
    maxZoom: CLOSEST.ever,
    // So that the line is there while the map is dragged, beyond the frame too.
    renderer: svg({ padding: 1 }),
    zoomAnimation: moves,
    fadeAnimation: moves,
    inertia: moves,
  })
  map.on('click', () => map.scrollWheelZoom.enable())
  map.on('mouseout', () => map.scrollWheelZoom.disable())
  map.attributionControl.setPrefix(false)
  control
    .zoom({ zoomInTitle: words.zoomIn, zoomOutTitle: words.zoomOut })
    .addTo(map)

  tileLayer(tilesIn(import.meta.env.MODE), {
    attribution: CREDIT,
    maxZoom: CLOSEST.ever,
    // None asked for at the steps a zoom passes through.
    updateWhenZooming: false,
    // OpenStreetMap refuses a request with no `Referer`. This is the browsers'
    // own default: another host is told our origin, never the activity's address.
    referrerPolicy: 'strict-origin-when-cross-origin',
  }).addTo(map)

  map.fitBounds(latLngBounds(places.filter((place) => place !== null)), {
    padding: ROOM,
    maxZoom: CLOSEST.atFirst,
    animate: false,
  })

  const draw = (part: (LatLng | null)[], className: string, name?: string) => {
    const line = polyline(stretches(part), {
      className,
      interactive: false,
      // Leaves out fewer points than Leaflet would, which shows as corners.
      smoothFactor: 0.3,
    })
    line.addTo(map)
    if (name !== undefined) line.getElement()?.setAttribute(`data-${name}`, '')
  }
  // Under every line, a light edge that tells it from the roads of the map.
  const climbs = (route.climbs ?? []).map((climb) =>
    places.slice(climb.first_point, climb.last_point + 1),
  )
  draw(places, styles.edge!)
  for (const climb of climbs) draw(climb, styles.climbEdge!)
  draw(places, styles.line!, 'route')
  for (const climb of climbs) draw(climb, styles.climb!, 'climb')

  const placeOf = (index: number | null) =>
    index === null ? null : (places[index] ?? null)
  const start = placeOf(route.first_point)
  const finish = placeOf(route.last_point)
  // One name goes above its mark and the other below, so they never meet.
  const startAbove =
    start === null || finish === null || start.lat >= finish.lat
  if (finish !== null)
    mark(finish, 'finish', words.finish, !startAbove).addTo(map)
  if (start !== null) mark(start, 'start', words.start, startAbove).addTo(map)

  if (typeof ResizeObserver !== 'undefined') {
    const observer = new ResizeObserver(() => map.invalidateSize())
    observer.observe(element)
    map.on('unload', () => observer.disconnect())
  }
  return map
}

/**
 * Removes a map so that nothing it had still to do throws.
 *
 * Leaflet 1.9.4 leaves some of its timers and frames running: the turn of the
 * wheel it takes 40 ms later, the end of a zoom, the start of a glide after a
 * drag, and the last frame of a pinch. Each then moves a map whose pane is gone.
 * So a removed map takes a move and does nothing. `_resetView` and `_getMapPanePos` are private
 * to Leaflet: the tests of a page left while the map moves hold them.
 */
function removeForGood(map: LeafletMap) {
  map.remove()
  const still = () => map
  Object.assign(map, {
    panBy: still,
    _resetView: still,
    _getMapPanePos: () => point(0, 0),
  })
}

/** On a loop all three stand on one place: each fits inside the one under it. */
const ON_TOP = { finish: 0, start: 10_000, moment: 20_000 }

/** A mark of the line, with its name above it or below. The styles draw it. */
function mark(
  at: LatLng,
  kind: keyof typeof ON_TOP,
  name?: string,
  above = false,
) {
  const holder = document.createElement('span')
  const shape = document.createElement('span')
  shape.className = styles[kind]!
  shape.setAttribute(`data-${kind}`, '')
  holder.append(shape)
  if (name !== undefined) {
    const said = document.createElement('span')
    said.className = above ? styles.nameAbove! : styles.nameBelow!
    said.textContent = name
    holder.append(said)
  }
  return marker(at, {
    icon: divIcon({ className: styles.mark, html: holder, iconSize: [0, 0] }),
    interactive: false,
    keyboard: false,
    zIndexOffset: ON_TOP[kind],
  })
}
