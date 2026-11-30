import { bisectCenter, max, min } from 'd3-array'
import { scaleLinear, scaleLog, scaleUtc } from 'd3-scale'
import { line } from 'd3-shape'
import {
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
  type PointerEvent,
} from 'react'
import { dayToDate, formatDuration } from '../format'
import type { ChosenBy } from './useShown'
import styles from './LineChart.module.css'

/**
 * Lines drawn as our own SVG (spec 5.2), over days or over lengths of time.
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

export interface ChartSeries {
  name: string
  /** A CSS color. */
  color: string
  /** One value per point of the axis; null where the series has none. */
  values: (number | null)[]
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
}

// Until the page has told us how wide the chart is. Also its width in tests.
const DEFAULT_WIDTH = 640
const MIN_WIDTH = 240
const NARROW = 480

const MARGIN = { top: 12, right: 12, bottom: 28, left: 40 }

/** How far Page Up and Page Down step: a week of days, a handful of durations. */
const PAGE = { days: 7, durations: 5 }

/** Lengths of time worth a label along the bottom, where they fit. */
const LANDMARKS = [5, 15, 60, 300, 1200, 3600, 7200, 10800, 14400]
const LANDMARK_GAP = 48

const dayAndMonth = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
  timeZone: 'UTC',
})
const month = new Intl.DateTimeFormat('en-GB', {
  month: 'short',
  timeZone: 'UTC',
})

interface Tick {
  at: number
  name: string
}

/** Where each point of the axis sits, in pixels from the left, and what to label. */
function layOut(
  axis: ChartAxis,
  left: number,
  right: number,
): { positions: number[]; ticks: Tick[] } {
  if (axis.kind === 'days') {
    const dates = axis.days.map(dayToDate)
    const x = scaleUtc()
      .domain([dates[0] ?? new Date(0), dates.at(-1) ?? new Date(0)])
      .range([left, right])
    const span = dates.length - 1
    return {
      positions: dates.map((date) => x(date)),
      ticks: x
        .ticks(Math.max(2, Math.floor((right - left) / 90)))
        .map((tick) => ({ at: x(tick), name: dayName(tick, span) })),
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

export function LineChart({
  label,
  axis,
  series,
  shown,
  onChoose,
  describe,
  band,
}: LineChartProps) {
  const frame = useRef<HTMLDivElement>(null)
  const width = useWidth(frame)
  const height = width < NARROW ? 220 : 280

  const { y, positions, ticks, paths } = useMemo(() => {
    const { positions, ticks } = layOut(axis, MARGIN.left, width - MARGIN.right)
    const values = series.flatMap((one) =>
      one.values.filter((value) => value !== null),
    )
    const lowest = min([...values, band?.low ?? 0, 0]) ?? 0
    const highest = max([...values, band?.high ?? 0, 0]) ?? 0
    const y = scaleLinear()
      // One step of room when every value is the same, so the line is not on an edge.
      .domain(
        lowest === highest ? [lowest - 1, highest + 1] : [lowest, highest],
      )
      .nice(5)
      .range([height - MARGIN.bottom, MARGIN.top])
    const draw = line<number | null>()
      // A series stops where it has no value, and is not joined across a gap.
      .defined((value) => value !== null)
      .x((_, index) => positions[index] ?? 0)
      .y((value) => y(value ?? 0))
    const paths = series.map((one) => draw(one.values) ?? '')
    return { y, positions, ticks, paths }
  }, [axis, series, band, width, height])

  const last = positions.length - 1
  const plotWidth = width - MARGIN.left - MARGIN.right
  const yTicks = y.ticks(5)
  const formatValue = y.tickFormat(5)
  const shownX = positions[shown] ?? MARGIN.left

  function pointAt(event: PointerEvent<SVGSVGElement>): number {
    const left = event.currentTarget.getBoundingClientRect().left
    return bisectCenter(positions, event.clientX - left)
  }

  function onKeyDown(event: KeyboardEvent<SVGSVGElement>) {
    const page = PAGE[axis.kind]
    const steps: Record<string, number> = {
      ArrowLeft: shown - 1,
      ArrowRight: shown + 1,
      PageDown: shown - page,
      PageUp: shown + page,
      Home: 0,
      End: last,
    }
    const target = steps[event.key]
    if (target === undefined) return
    event.preventDefault()
    onChoose(Math.min(last, Math.max(0, target)), 'keys')
  }

  return (
    <div ref={frame} className={styles.frame}>
      <svg
        className={styles.chart}
        width={width}
        height={height}
        viewBox={`0 0 ${width} ${height}`}
        role="slider"
        tabIndex={0}
        aria-label={label}
        aria-orientation="horizontal"
        aria-valuemin={0}
        aria-valuemax={last}
        aria-valuenow={shown}
        aria-valuetext={describe(shown)}
        onKeyDown={onKeyDown}
        onPointerDown={(event) => onChoose(pointAt(event), pointer(event))}
        onPointerMove={(event) => onChoose(pointAt(event), pointer(event))}
        onPointerLeave={(event) => {
          // A finger that lifts has made its choice. A mouse that leaves has not.
          if (pointer(event) === 'mouse') onChoose(null, 'mouse')
        }}
      >
        {band && (
          <rect
            className={styles.band}
            x={MARGIN.left}
            width={plotWidth}
            y={y(band.high)}
            height={y(band.low) - y(band.high)}
          />
        )}
        {yTicks.map((tick) => (
          <g key={tick}>
            <line
              className={tick === 0 ? styles.zero : styles.grid}
              x1={MARGIN.left}
              x2={width - MARGIN.right}
              y1={y(tick)}
              y2={y(tick)}
            />
            <text
              className={styles.tick}
              x={MARGIN.left - 8}
              y={y(tick)}
              dy="0.32em"
              textAnchor="end"
            >
              {formatValue(tick)}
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
        {series.map((one, index) => (
          <path
            key={one.name}
            data-series={one.name}
            className={styles.line}
            stroke={one.color}
            d={paths[index]}
          />
        ))}
        <line
          className={styles.crosshair}
          x1={shownX}
          x2={shownX}
          y1={MARGIN.top}
          y2={height - MARGIN.bottom}
        />
        {series.map((one) => {
          const value = one.values[shown]
          return value === null || value === undefined ? null : (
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
  if (spanDays <= 120) return dayAndMonth.format(date)
  return date.getUTCMonth() === 0
    ? String(date.getUTCFullYear())
    : month.format(date)
}

/**
 * The width the chart has on the page.
 *
 * Measured before the first paint, so the chart is never seen at a width
 * that is not its own, and again whenever its place changes size. Where
 * nothing can be measured, as in the tests, the default stands.
 */
function useWidth(frame: React.RefObject<HTMLDivElement | null>): number {
  const [width, setWidth] = useState(DEFAULT_WIDTH)
  useLayoutEffect(() => {
    const element = frame.current
    if (element === null) return
    const take = (measured: number) => {
      if (measured > 0) setWidth(Math.max(MIN_WIDTH, Math.round(measured)))
    }
    take(element.getBoundingClientRect().width)
    if (typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(([entry]) => {
      if (entry) take(entry.contentRect.width)
    })
    observer.observe(element)
    return () => observer.disconnect()
  }, [frame])
  return width
}
