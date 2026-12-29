import { bisectCenter, bisectLeft, max, min, minIndex } from 'd3-array'
import { scaleLinear, scaleLog, scaleUtc } from 'd3-scale'
import { area, curveStepAfter, line } from 'd3-shape'
import {
  useId,
  useMemo,
  useRef,
  type KeyboardEvent,
  type PointerEvent,
} from 'react'
import {
  dayToDate,
  formatClock,
  formatDistanceTick,
  formatDuration,
} from '../format'
import { formatDefaultTick } from '../format'
import { inEachLanguage } from '../words/intl'
import type { ChosenBy } from './useShown'
import { useWidth } from './useWidth'
import styles from './LineChart.module.css'

/**
 * Lines drawn as our own SVG (spec 5.2), over days, over lengths of
 * time, over the seconds of a recording or over the metres of its road.
 *
 * The chart only draws. Which point is shown is the caller's to keep, and the
 * caller shows that point's numbers as text beside the chart, so nothing can
 * be read from the picture alone. To the keyboard and to a screen reader the
 * chart is a slider over its points: the arrow keys step one, Page Up and
 * Page Down several, Home and End go to either end.
 */

/** What runs along the bottom of a chart. */
export type ChartAxis =
  /** Calendar days as YYYY-MM-DD, oldest first, spaced as on a calendar. */
  | { kind: 'days'; days: string[] }
  /**
   * Lengths of time in seconds, shortest first, on a logarithmic axis: the
   * step from 5 seconds to a minute takes as much room as from 5 minutes to
   * an hour, which is how a power curve bends.
   */
  | { kind: 'durations'; seconds: number[] }
  /**
   * Seconds from the start of a recording, smallest first, spaced as on a
   * clock: a gap between two of them takes its own room.
   */
  | { kind: 'clock'; seconds: number[] }
  /**
   * Metres from the start of a road, spaced as on the road, for the same
   * points as a clock axis beside it. A point with null has no place: it is
   * not drawn, it breaks the lines, and no pointer or key chooses it. Several
   * points may stand at one distance, as in a stop: a pointer chooses the
   * first of them, the moment the distance was reached.
   */
  | { kind: 'distance'; metres: (number | null)[] }

export interface ChartSeries {
  name: string
  /** A CSS color. */
  color: string
  /** One value per point of the axis; null where the series has none. */
  values: (number | null)[]
  /**
   * A second value per point, drawn thinner and fainter under the line, such
   * as the highest of the seconds a point stands for.
   */
  edge?: (number | null)[]
  /**
   * Its values as dots alone, with no line between them, such as each night's
   * under their average. They lie under every line.
   */
  dotsAlone?: boolean
}

interface LineChartProps {
  /** What the slider is called, for example "Day shown in the chart". */
  label: string
  axis: ChartAxis
  /** Drawn in this order, so the last one lies on top. */
  series: ChartSeries[]
  /** Index of the point shown. */
  shown: number
  /** The point a pointer or a key chose; null gives the choice up. */
  onChoose: (index: number | null, by: ChosenBy) => void
  /** That point in words, read out by a screen reader. */
  describe: (index: number) => string
  /** A range of values to mark behind the lines, such as a tolerance. */
  band?: { low: number; high: number }
  /**
   * A range that changes from point to point, shaded behind the lines: one
   * per point of the axis, null where there is none, which breaks the shade.
   */
  range?: ({ low: number; high: number } | null)[]
  /**
   * Hold each value until the next point and step there, instead of sloping
   * between points: for a value that holds from one day until another does.
   */
  steps?: boolean
  /**
   * A dot at every point of a series, not only at the point shown; given a
   * test, only at the points it passes. The point shown keeps its own dot.
   */
  dots?: boolean | ((index: number) => boolean)
  /**
   * Whether the values' axis takes in 0, as it does unless told otherwise.
   * Without it the axis spans the values alone, so a change from 250 to 262
   * can be seen.
   */
  fromZero?: boolean
  /** Lower values higher up, as for a pace, where less is faster. */
  upsideDown?: boolean
  /** A tick of the values' axis as text; without it, the number in the language spoken. */
  formatTick?: (value: number) => string
  /**
   * Steps the values' axis may count in, smallest first and in the values'
   * units, such as 15, 30 and 60 seconds for a pace; without it, round
   * decimal numbers.
   */
  tickSteps?: number[]
  /** How high the chart is, in pixels; without it, what its width calls for. */
  height?: number
  /**
   * The plot's left edge in pixels, for charts that stand one above another
   * and must line up; without it, the room the chart's own ticks need.
   */
  left?: number
  /**
   * The values' axis reaches no further than this where its numbers are
   * highest: at the top, or at the bottom when upside down. What lies beyond
   * is drawn on that edge.
   */
  highEnd?: number
  /**
   * Boxes behind the lines, such as planned steps: `from` and `to` in the
   * seconds of a clock axis or the metres of a distance axis, `low` and `high`
   * in the values' units, which the values' axis takes in. Read on those two
   * axes only; ignored on the others.
   */
  boxes?: { from: number; to: number; low: number; high: number }[]
  /**
   * Stretches of a clock axis to mark with a hatch over the plot's height, in
   * its seconds. Read on a clock axis only; ignored on the others.
   */
  stretches?: { from: number; to: number }[]
  /**
   * A picture for the pointer alone: no slider, and hidden from a screen
   * reader. For the further charts of a stack, whose first one is the slider
   * that the keyboard and a screen reader use.
   */
  drawnOnly?: boolean
}

const NARROW = 480

const MARGIN = { top: 12, right: 12, bottom: 28, left: 40 }

/** Roughly how wide a character of a tick is, to make room for ticks the caller writes. */
const TICK_CHARACTER = 7

/** How far Page Up and Page Down step: a week of days, a handful of durations, ten moments. */
const PAGE = { days: 7, durations: 5, clock: 10, distance: 10 }

/** Roughly how many ticks the values' axis has. */
const VALUE_TICKS = 5

/** Lengths of time worth a label along the bottom, where they fit. */
const LANDMARKS = [5, 15, 60, 300, 1200, 3600, 7200, 10800, 14400]
const LANDMARK_GAP = 48

/** Steps of a clock worth labels along the bottom, in seconds: 10 s to 4 h. */
const CLOCK_STEPS = [
  10, 30, 60, 120, 300, 600, 900, 1200, 1800, 3600, 7200, 14400,
]
/** Steps of a road worth labels along the bottom, in metres: 10 m to 100 km. */
const DISTANCE_STEPS = [
  10, 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000, 50000, 100000,
]
/** The room a day's, a moment's or a distance's label is given. */
const LABEL_ROOM = 90
/** A road with fewer labels than this takes a smaller step, where its labels fit. */
const LEAST_DISTANCES = 3
/** The least room between two labels of a road, in pixels. */
const DISTANCE_GAP = 16
/** A road whose first point is this near its start, as a share of its length, is drawn from 0. */
const NEAR_THE_START = 0.01

const dayAndMonth = inEachLanguage(
  (locale) =>
    new Intl.DateTimeFormat(locale, {
      day: 'numeric',
      month: 'short',
      timeZone: 'UTC',
    }),
)
const month = inEachLanguage(
  (locale) =>
    new Intl.DateTimeFormat(locale, { month: 'short', timeZone: 'UTC' }),
)

/** The least a box or a stretch measures, in pixels, so it is always seen. */
const LEAST_SEEN = 2

interface Rectangle {
  x: number
  y: number
  width: number
  height: number
}

interface Tick {
  at: number
  name: string
}

/** Where each point of the axis sits, in pixels from the left, and what to label. */
function layOut(
  axis: ChartAxis,
  left: number,
  right: number,
): {
  /** Null for a point that has no place on the axis. */
  positions: (number | null)[]
  ticks: Tick[]
  /** Where a second of a clock axis, or a metre of a distance axis, sits; one outside it, on its nearer end. */
  place?: (at: number) => number
} {
  if (axis.kind === 'days') {
    const dates = axis.days.map(dayToDate)
    const x = scaleUtc()
      .domain([dates[0] ?? new Date(0), dates.at(-1) ?? new Date(0)])
      .range([left, right])
    const span = dates.length - 1
    return {
      positions: dates.map((date) => x(date)),
      ticks: x
        .ticks(Math.max(2, Math.floor((right - left) / LABEL_ROOM)))
        .map((tick) => ({ at: x(tick), name: dayName(tick, span) })),
    }
  }
  if (axis.kind === 'clock' || axis.kind === 'distance') {
    const points = axis.kind === 'clock' ? axis.seconds : axis.metres
    const [start, end] = reachOf(axis)
    const x = scaleLinear()
      .domain([start, end])
      .range([left, right])
      .clamp(true)
    const labels =
      axis.kind === 'clock'
        ? multiplesOf(labelStep(CLOCK_STEPS, end - start, right - left), [
            start,
            end,
          ]).map((at) => ({ at, name: formatClock(at) }))
        : distanceLabels(start, end, right - left)
    const ticks: Tick[] = []
    for (const { at, name } of labels) {
      // A label at the very end is moved in, so the picture does not cut it.
      const half = (name.length * TICK_CHARACTER) / 2
      ticks.push({ at: Math.min(x(at), right + MARGIN.right - half), name })
    }
    return {
      positions: points.map((one) => (one === null ? null : x(one))),
      ticks,
      place: (at) => x(at),
    }
  }
  const { seconds } = axis
  const x = scaleLog()
    .domain([seconds[0] ?? 1, seconds.at(-1) ?? 1])
    .range([left, right])
  const first = seconds[0] ?? 1
  const longest = seconds.at(-1) ?? 1
  // From the long end, so the longest length of time always has its label,
  // and then only where there is room before the label already placed.
  const ticks: Tick[] = []
  for (const landmark of LANDMARKS.toReversed()) {
    if (landmark < first || landmark > longest) continue
    const at = x(landmark)
    if (ticks.length === 0 || ticks.at(-1)!.at - at >= LANDMARK_GAP) {
      ticks.push({ at, name: formatDuration(landmark) })
    }
  }
  ticks.reverse()
  return { positions: seconds.map((one) => x(one)), ticks }
}

/**
 * From one pixel to another, in either order, no shorter than `LEAST_SEEN`
 * and moved in where that would take it past `end`.
 */
function stretchOf(
  one: number,
  other: number,
  end: number,
): { start: number; length: number } {
  const length = Math.max(LEAST_SEEN, Math.abs(one - other))
  return { start: Math.min(one, other, end - length), length }
}

/** From where to where an axis with boxes goes, in its seconds or its metres; 0 to 0 on the others. */
function reachOf(axis: ChartAxis): [number, number] {
  if (axis.kind === 'clock') {
    return [axis.seconds[0] ?? 0, axis.seconds.at(-1) ?? 0]
  }
  if (axis.kind !== 'distance') return [0, 0]
  const metres = axis.metres.filter((one) => one !== null)
  const first = min(metres) ?? 0
  const last = max(metres) ?? 0
  // The first point drawn is often a few metres down the road.
  return [first > 0 && first <= last * NEAR_THE_START ? 0 : first, last]
}

/**
 * The distances to label from one metre to another, as many as a clock would
 * have in the same room and `LEAST_DISTANCES` where they fit, all in one unit.
 */
function distanceLabels(
  start: number,
  end: number,
  room: number,
): { at: number; name: string }[] {
  const labelled = (step: number) => {
    const distances = multiplesOf(step, [start, end])
    const inKilometres = (distances.at(-1) ?? 0) >= 1000
    return distances.map((at) => ({
      at,
      name: formatDistanceTick(at, inKilometres),
    }))
  }
  const first = labelStep(DISTANCE_STEPS, end - start, room)
  let labels = labelled(first)
  for (const step of DISTANCE_STEPS.toReversed()) {
    if (labels.length >= LEAST_DISTANCES) break
    if (step >= first) continue
    const closer = labelled(step)
    const widest = Math.max(0, ...closer.map(({ name }) => name.length))
    const apart = (step * room) / (end - start)
    if (apart < widest * TICK_CHARACTER + DISTANCE_GAP) break
    labels = closer
  }
  return labels
}

/** The smallest of the steps whose labels fit, for a span in the steps' units. */
function labelStep(steps: number[], span: number, room: number): number {
  return stepOf(steps, (span * LABEL_ROOM) / Math.max(1, room))
}

/** The smallest of the steps from `least` up; beyond the longest, whole multiples of it. */
function stepOf(steps: number[], least: number): number {
  const longest = steps.at(-1)!
  return (
    steps.find((step) => step >= least) ?? Math.ceil(least / longest) * longest
  )
}

/** The whole multiples of a step from one value to another, both included. */
function multiplesOf(step: number, [from = 0, to = 0]: number[]): number[] {
  const multiples: number[] = []
  for (let at = Math.ceil(from / step); at * step <= to; at += 1) {
    multiples.push(at * step)
  }
  return multiples
}

export function LineChart({
  label,
  axis,
  series,
  shown,
  onChoose,
  describe,
  band,
  range,
  steps = false,
  dots = false,
  fromZero = true,
  upsideDown = false,
  formatTick,
  tickSteps,
  height: givenHeight,
  left: givenLeft,
  highEnd,
  boxes,
  stretches,
  drawnOnly = false,
}: LineChartProps) {
  const hatch = useId()
  const frame = useRef<HTMLDivElement>(null)
  const width = useWidth(frame)
  const height = givenHeight ?? (width < NARROW ? 220 : 280)

  const {
    y,
    yTicks,
    tickNames,
    left,
    positions,
    ticks,
    paths,
    edges,
    shade,
    boxesDrawn,
    stretchesDrawn,
  } = useMemo(() => {
    const [start, finish] = reachOf(axis)
    // Those the axis reaches; what lies beyond it is neither drawn nor counted.
    const boxesHere =
      axis.kind === 'clock' || axis.kind === 'distance'
        ? (boxes ?? []).filter((box) => box.to > start && box.from < finish)
        : []
    const stretchesHere =
      axis.kind === 'clock'
        ? (stretches ?? []).filter(
            (one) => one.to >= start && one.from <= finish,
          )
        : []
    const values = series.flatMap((one) =>
      [...one.values, ...(one.edge ?? [])].filter((value) => value !== null),
    )
    const boxed = boxesHere.flatMap((box) => [box.low, box.high])
    const ranged = (range ?? []).flatMap((one) =>
      one === null ? [] : [one.low, one.high],
    )
    const zero = fromZero ? [0] : []
    const end = highEnd ?? Infinity
    const lowest = Math.min(
      end,
      min([
        ...values,
        ...boxed,
        ...ranged,
        ...(band ? [band.low] : zero),
        ...zero,
      ]) ?? 0,
    )
    const highest = Math.min(
      end,
      max([
        ...values,
        ...boxed,
        ...ranged,
        ...(band ? [band.high] : zero),
        ...zero,
      ]) ?? 0,
    )
    const top = MARGIN.top
    const bottom = height - MARGIN.bottom
    const y = scaleLinear()
      // One step of room when every value is the same, so the line is not on an edge.
      .domain(
        lowest === highest ? [lowest - 1, highest + 1] : [lowest, highest],
      )
      .range(upsideDown ? [top, bottom] : [bottom, top])
    const [from = 0, to = 0] = y.domain()
    const step =
      tickSteps === undefined
        ? null
        : stepOf(tickSteps, (to - from) / VALUE_TICKS)
    if (step === null) y.nice(VALUE_TICKS)
    else y.domain([Math.floor(from / step) * step, Math.ceil(to / step) * step])
    if (highEnd !== undefined) {
      const [low = 0, high = 0] = y.domain()
      // Rounding the axis to whole ticks may have taken it past its end.
      y.domain([low, Math.min(high, highEnd)]).clamp(true)
    }
    const yTicks =
      step === null ? y.ticks(VALUE_TICKS) : multiplesOf(step, y.domain())
    const inEnglish = y.tickFormat(VALUE_TICKS)
    const tickNames = yTicks.map(
      formatTick ?? ((value) => formatDefaultTick(value, inEnglish(value))),
    )
    // Ticks the caller writes, such as a pace and its unit, get the room they need.
    const left =
      givenLeft ??
      (formatTick === undefined
        ? MARGIN.left
        : Math.max(
            MARGIN.left,
            Math.max(0, ...tickNames.map((name) => name.length)) *
              TICK_CHARACTER +
              12,
          ))
    const right = width - MARGIN.right
    const { positions, ticks, place = () => left } = layOut(axis, left, right)
    const boxesDrawn = boxesHere.map((box): Rectangle => {
      const across = stretchOf(place(box.from), place(box.to), right)
      const down = stretchOf(y(box.low), y(box.high), bottom)
      return {
        x: across.start,
        y: down.start,
        width: across.length,
        height: down.length,
      }
    })
    const stretchesDrawn = stretchesHere.map((one): Rectangle => {
      const across = stretchOf(place(one.from), place(one.to), right)
      return {
        x: across.start,
        y: top,
        width: across.length,
        height: bottom - top,
      }
    })
    const draw = line<number | null>()
      // A series stops where it has no value, or its point no place, and is
      // not joined across a gap.
      .defined((value, index) => value !== null && positions[index] !== null)
      .x((_, index) => positions[index] ?? 0)
      .y((value) => y(value ?? 0))
    const fill = area<{ low: number; high: number } | null>()
      .defined((one, index) => one !== null && positions[index] !== null)
      .x((_, index) => positions[index] ?? 0)
      .y0((one) => y(one?.low ?? 0))
      .y1((one) => y(one?.high ?? 0))
    if (steps) {
      draw.curve(curveStepAfter)
      fill.curve(curveStepAfter)
    }
    const shade = range && (fill(range) ?? '')
    const paths = series.map((one) => draw(one.values) ?? '')
    const edges = series.map((one) => one.edge && (draw(one.edge) ?? ''))
    return {
      y,
      yTicks,
      tickNames,
      left,
      positions,
      ticks,
      paths,
      edges,
      shade,
      boxesDrawn,
      stretchesDrawn,
    }
  }, [
    axis,
    series,
    band,
    range,
    width,
    height,
    steps,
    fromZero,
    upsideDown,
    formatTick,
    tickSteps,
    givenLeft,
    highEnd,
    boxes,
    stretches,
  ])

  const last = positions.length - 1
  const plotWidth = width - left - MARGIN.right
  // Null where the point shown has no place on the axis.
  const shownX = positions[shown] === null ? null : (positions[shown] ?? left)

  function chooseAt(event: PointerEvent<SVGSVGElement>) {
    const at = event.clientX - event.currentTarget.getBoundingClientRect().left
    if (axis.kind !== 'distance') {
      // Every point of the other axes has its place, in order.
      onChoose(bisectCenter(positions as number[], at), pointer(event))
      return
    }
    // The first of the nearest, whatever order the distances came in.
    const nearest = minIndex(positions, (one) =>
      one === null ? null : Math.abs(one - at),
    )
    if (nearest !== -1) onChoose(nearest, pointer(event))
  }

  /** So many points on or back from the one shown, over those with no place. */
  function steppedBy(points: number): number {
    const places = positions.flatMap((one, index) =>
      one === null ? [] : [index],
    )
    const before = bisectLeft(places, shown)
    const between = places[before] !== shown
    const target = before + points - (between && points > 0 ? 1 : 0)
    return (
      places[Math.min(places.length - 1, Math.max(0, target))] ??
      Math.max(0, shown)
    )
  }

  function onKeyDown(event: KeyboardEvent<SVGSVGElement>) {
    const page = PAGE[axis.kind]
    const steps: Record<string, number> = {
      ArrowLeft: -1,
      ArrowRight: 1,
      PageDown: -page,
      PageUp: page,
      Home: -Infinity,
      End: Infinity,
    }
    const points = steps[event.key]
    if (points === undefined) return
    event.preventDefault()
    onChoose(steppedBy(points), 'keys')
  }

  return (
    <div ref={frame} className={styles.frame}>
      <svg
        className={styles.chart}
        width={width}
        height={height}
        viewBox={`0 0 ${width} ${height}`}
        {...(drawnOnly
          ? { 'aria-hidden': true }
          : {
              role: 'slider',
              tabIndex: 0,
              'aria-label': label,
              'aria-orientation': 'horizontal',
              'aria-valuemin': 0,
              'aria-valuemax': last,
              'aria-valuenow': shown,
              'aria-valuetext': describe(shown),
              onKeyDown,
            })}
        onPointerDown={chooseAt}
        onPointerMove={chooseAt}
        onPointerLeave={(event) => {
          // A finger that lifts has made its choice. A mouse that leaves has not.
          if (pointer(event) === 'mouse') onChoose(null, 'mouse')
        }}
      >
        {band && (
          <rect
            className={styles.band}
            x={left}
            width={plotWidth}
            y={Math.min(y(band.high), y(band.low))}
            height={Math.abs(y(band.low) - y(band.high))}
          />
        )}
        {shade !== undefined && (
          <path data-range="" className={styles.range} d={shade} />
        )}
        {boxesDrawn.map((box, index) => (
          <rect key={index} data-box="" className={styles.box} {...box} />
        ))}
        {stretchesDrawn.length > 0 && (
          <defs>
            <pattern
              id={hatch}
              width={5}
              height={5}
              patternUnits="userSpaceOnUse"
              patternTransform="rotate(45)"
            >
              <line className={styles.hatch} x1={2.5} x2={2.5} y1={0} y2={5} />
            </pattern>
          </defs>
        )}
        {stretchesDrawn.map((one, index) => (
          <rect key={index} data-stretch="" fill={`url(#${hatch})`} {...one} />
        ))}
        {yTicks.map((tick, index) => (
          <g key={tick}>
            <line
              className={tick === 0 ? styles.zero : styles.grid}
              x1={left}
              x2={width - MARGIN.right}
              y1={y(tick)}
              y2={y(tick)}
            />
            <text
              className={styles.tick}
              x={left - 8}
              y={y(tick)}
              dy="0.32em"
              textAnchor="end"
            >
              {tickNames[index]}
            </text>
          </g>
        ))}
        {ticks.map((tick) => (
          <text
            key={tick.at}
            data-axis="bottom"
            className={styles.tick}
            x={tick.at}
            y={height - MARGIN.bottom + 18}
            textAnchor="middle"
          >
            {tick.name}
          </text>
        ))}
        {series.map((one, index) =>
          edges[index] === undefined ? null : (
            <path
              key={one.name}
              data-edge={one.name}
              className={styles.edge}
              stroke={one.color}
              d={edges[index]}
            />
          ),
        )}
        {series.map((one) =>
          !one.dotsAlone
            ? null
            : one.values.map((value, index) =>
                value === null || positions[index] === null ? null : (
                  <circle
                    key={`${one.name} ${index}`}
                    data-alone={one.name}
                    className={styles.alone}
                    cx={positions[index] ?? left}
                    cy={y(value)}
                    r={2.5}
                    fill={one.color}
                  />
                ),
              ),
        )}
        {series.map((one, index) =>
          one.dotsAlone ? null : (
            <path
              key={one.name}
              data-series={one.name}
              className={styles.line}
              stroke={one.color}
              d={paths[index]}
            />
          ),
        )}
        {dots !== false &&
          series.map((one) =>
            one.values.map((value, index) =>
              value === null ||
              positions[index] === null ||
              one.dotsAlone ||
              (dots !== true && !dots(index)) ? null : (
                <circle
                  key={`${one.name} ${index}`}
                  data-mark={one.name}
                  className={styles.mark}
                  cx={positions[index] ?? left}
                  cy={y(value)}
                  r={3}
                  fill={one.color}
                />
              ),
            ),
          )}
        {shownX !== null && (
          <line
            className={styles.crosshair}
            x1={shownX}
            x2={shownX}
            y1={MARGIN.top}
            y2={height - MARGIN.bottom}
          />
        )}
        {series.map((one) => {
          const value = one.values[shown]
          return value === null ||
            value === undefined ||
            shownX === null ? null : (
            <circle
              key={one.name}
              className={styles.dot}
              cx={shownX}
              cy={y(value)}
              r={4}
              fill={one.color}
            />
          )
        })}
      </svg>
    </div>
  )
}

function pointer(event: PointerEvent<SVGSVGElement>): 'mouse' | 'touch' {
  // A pen is held like a finger: it leaves the screen once it has chosen.
  return event.pointerType === 'touch' || event.pointerType === 'pen'
    ? 'touch'
    : 'mouse'
}

/** A day along the bottom: "23 Nov" over weeks, "Dec" or "2027" over many months. */
function dayName(date: Date, spanDays: number): string {
  if (spanDays <= 120) return dayAndMonth().format(date)
  return date.getUTCMonth() === 0
    ? String(date.getUTCFullYear())
    : month().format(date)
}
