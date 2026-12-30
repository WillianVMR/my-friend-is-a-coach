import { line } from 'd3-shape'
import {
  useEffect,
  useId,
  useMemo,
  useRef,
  type ComponentProps,
  type PointerEvent,
} from 'react'
import { useActivityRoute, type ActivityRoute } from '../../api/recording'
import type { LineChart } from '../../charts/LineChart'
import { useWidth } from '../../charts/useWidth'
import { Problem } from '../../components/Problem'
import { useWords } from '../../words/useLanguage'
import styles from './activity.module.css'
import own from './recording.module.css'
import { routeWords } from './recordingWords'

/** The point of the charts, and how one is chosen: the two are the charts' own. */
type Moment = Pick<ComponentProps<typeof LineChart>, 'shown' | 'onChoose'>

/**
 * The route of an activity, under the charts of its recording (spec 4.1): a
 * button that asks for it, then its line, or the server's sentence of why there
 * is none. Nothing is asked before the press, nor again by itself.
 */
export function RouteLine({ id, ...moment }: { id: string } & Moment) {
  const words = useWords(routeWords)
  const asked = useActivityRoute(id)
  const { isFetching, status } = asked
  const headingId = useId()
  const heading = useRef<HTMLHeadingElement>(null)
  const pressed = useRef(false)

  // The button pressed is gone once there is an answer, whatever it is: the
  // focus goes to the heading over what came.
  useEffect(() => {
    if (!pressed.current || isFetching || status === 'pending') return
    pressed.current = false
    heading.current?.focus()
  }, [isFetching, status])

  function ask() {
    pressed.current = true
    void asked.refetch()
  }

  if (asked.isPending) {
    return (
      <div>
        <button
          type="button"
          className={styles.quiet}
          disabled={isFetching}
          onClick={ask}
        >
          {isFetching ? words.asking : words.show}
        </button>
      </div>
    )
  }
  return (
    <div className={own.repeats}>
      <h3 ref={heading} id={headingId} tabIndex={-1} className={own.subheading}>
        {words.route}
      </h3>
      {asked.isError ? (
        <Problem error={asked.error} retrying={isFetching} onRetry={ask} />
      ) : asked.data.state === 'drawn' ? (
        <Picture route={asked.data} {...moment} />
      ) : (
        <p className={styles.said}>{asked.data.sentence}</p>
      )}
    </div>
  )
}

const NARROW = 480
/** How high the line may be, in pixels, on a phone and beyond. */
const HIGHEST = { narrow: 280, wide: 360 }
/** Room around the line for its marks, and above and below it for their names. */
const ROOM = { across: 16, down: 30 }
/** The least one side is of the other, so a road straight out and back is not a hairline. */
const LEAST_SIDE = 0.25
/** How near an edge of the picture a name starts or ends at its mark, in pixels. */
const NEAR_AN_EDGE = 40
/** Points this much further from the pointer than the nearest are as near as it, in pixels. */
const AS_NEAR = 6

/**
 * A square's side and two circles' radii, in pixels: each fits inside the one
 * before it, since on a loop all three stand on one place.
 */
const MARK = { finish: 16, start: 6.5, moment: 4 }

interface Place {
  x: number
  y: number
}

/** Where each point sits in a picture so wide: north up, a metre as long either way. */
function layOut(route: ActivityRoute, width: number) {
  const across = route.width_m ?? 0
  const up = route.height_m ?? 0
  const longer = Math.max(across, up, 1)
  const box = {
    across: Math.max(across, longer * LEAST_SIDE),
    up: Math.max(up, longer * LEAST_SIDE),
  }
  const pixels = Math.min(
    (width - 2 * ROOM.across) / box.across,
    (width < NARROW ? HIGHEST.narrow : HIGHEST.wide) / box.up,
  )
  const height = Math.round(box.up * pixels + 2 * ROOM.down)
  const places = route.east_m.map((east, index): Place | null => {
    const north = route.north_m[index] ?? null
    if (east === null || north === null) return null
    return {
      x: width / 2 + (east - across / 2) * pixels,
      y: height / 2 - (north - up / 2) * pixels,
    }
  })
  // The line stops at a point with no place, and is not joined across it.
  const draw = line<Place | null>()
    .defined((place) => place !== null)
    .x((place) => place?.x ?? 0)
    .y((place) => place?.y ?? 0)
  return {
    height,
    places,
    path: draw(places) ?? '',
    climbs: (route.climbs ?? []).map(
      (climb) =>
        draw(places.slice(climb.first_point, climb.last_point + 1)) ?? '',
    ),
  }
}

function Picture({
  route,
  shown,
  onChoose,
}: { route: ActivityRoute } & Moment) {
  const words = useWords(routeWords)
  const frame = useRef<HTMLDivElement>(null)
  const width = useWidth(frame)
  const { height, places, path, climbs } = useMemo(
    () => layOut(route, width),
    [route, width],
  )
  const { shares_the_points: shared } = route
  const placeOf = (point: number | null) =>
    point === null ? null : (places[point] ?? null)
  const start = placeOf(route.first_point)
  const finish = placeOf(route.last_point)
  const moment = shared ? placeOf(shown) : null
  // One name goes above its mark and the other below, so they never meet.
  const startAbove = start === null || finish === null || start.y <= finish.y

  function chooseAt(event: PointerEvent<SVGSVGElement>) {
    const corner = event.currentTarget.getBoundingClientRect()
    const x = event.clientX - corner.left
    const y = event.clientY - corner.top
    const away = places.map((place) =>
      place === null ? Infinity : Math.hypot(place.x - x, place.y - y),
    )
    const near = Math.min(...away) + AS_NEAR
    if (near === Infinity) return
    // Where the road is passed twice, the pass nearest the moment shown: the
    // pointer follows the way it is on.
    let nearest = -1
    away.forEach((distance, index) => {
      if (distance > near) return
      if (nearest === -1 || Math.abs(index - shown) < Math.abs(nearest - shown))
        nearest = index
    })
    onChoose(nearest, event.pointerType === 'mouse' ? 'mouse' : 'touch')
  }

  return (
    <>
      <div ref={frame} className={own.routeFrame}>
        <svg
          role="img"
          aria-label={
            climbs.length === 0
              ? words.picture
              : words.pictureWithClimbs(climbs.length)
          }
          className={shared ? `${own.route} ${own.chooses}` : own.route}
          width="100%"
          height={height}
          viewBox={`0 0 ${width} ${height}`}
          {...(shared && {
            onPointerDown: chooseAt,
            onPointerMove: chooseAt,
            onPointerLeave: (event: PointerEvent) => {
              // As on the charts: a mouse that leaves has chosen nothing.
              if (event.pointerType === 'mouse') onChoose(null, 'mouse')
            },
          })}
        >
          <path data-route="" className={own.routeLine} d={path} />
          {climbs.map((climb, index) => (
            <path
              key={index}
              data-climb=""
              className={own.routeClimb}
              d={climb}
            />
          ))}
          {finish !== null && (
            <rect
              data-finish=""
              className={own.routeFinish}
              x={finish.x - MARK.finish / 2}
              y={finish.y - MARK.finish / 2}
              width={MARK.finish}
              height={MARK.finish}
            />
          )}
          {start !== null && (
            <circle
              data-start=""
              className={own.routeStart}
              cx={start.x}
              cy={start.y}
              r={MARK.start}
            />
          )}
          {start !== null && (
            <Name at={start} above={startAbove} width={width}>
              {words.start}
            </Name>
          )}
          {finish !== null && (
            <Name at={finish} above={!startAbove} width={width}>
              {words.finish}
            </Name>
          )}
          {moment !== null && (
            <circle
              data-moment=""
              className={own.routeMoment}
              cx={moment.x}
              cy={moment.y}
              r={MARK.moment}
            />
          )}
        </svg>
      </div>
      <div className={own.notes}>
        <p>{words.note}</p>
        {route.virtual && <p>{words.virtual}</p>}
        {shared && <p>{words.dot}</p>}
        {climbs.length > 0 && <p>{words.climbs}</p>}
      </div>
    </>
  )
}

/** The name of a mark on the line, above it or below, inside the picture. */
function Name({
  at,
  above,
  width,
  children,
}: {
  at: Place
  above: boolean
  width: number
  children: string
}) {
  return (
    <text
      className={own.routeName}
      x={at.x}
      y={above ? at.y - 13 : at.y + 22}
      textAnchor={
        at.x < NEAR_AN_EDGE
          ? 'start'
          : at.x > width - NEAR_AN_EDGE
            ? 'end'
            : 'middle'
      }
    >
      {children}
    </text>
  )
}
