import { bisectCenter, max, min } from 'd3-array'
import { scaleLinear, scaleUtc } from 'd3-scale'
import { line } from 'd3-shape'
import {
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
  type KeyboardEvent,
  type PointerEvent,
} from 'react'
import { dayToDate } from '../format'
import type { ChosenBy } from './useShownDay'
import styles from './LineChart.module.css'

/**
 * Lines over days, drawn as our own SVG (spec 5.2).
 *
 * The chart only draws. Which day is shown is the caller's to keep, and the
 * caller shows that day's numbers as text beside the chart, so nothing can
 * be read from the picture alone. To the keyboard and to a screen reader the
 * chart is a slider over the days: the arrow keys step a day, Page Up and
 * Page Down a week, Home and End go to either end.
 */

export interface ChartSeries {
  name: string
  /** A CSS color. A series keeps its color on every chart. */
  color: string
  /** One value per day, in step with `days`. */
  values: number[]
}

interface LineChartProps {
  /** What the slider is called, for example "Day shown in the chart". */
  label: string
  /** Calendar days as YYYY-MM-DD, oldest first. */
  days: string[]
  series: ChartSeries[]
  /** Index of the day shown. */
  shown: number
  /** The day a pointer or a key chose; null gives the choice up. */
  onChoose: (index: number | null, by: ChosenBy) => void
  /** That day in words, read out by a screen reader. */
  describe: (index: number) => string
  /** A range of values to mark behind the lines, such as a tolerance. */
  band?: { low: number; high: number }
}

// Until the page has told us how wide the chart is. Also its width in tests.
const DEFAULT_WIDTH = 640
const MIN_WIDTH = 240
const NARROW = 480

const MARGIN = { top: 12, right: 12, bottom: 28, left: 40 }
const WEEK = 7

const dayAndMonth = new Intl.DateTimeFormat('en-GB', {
  day: 'numeric',
  month: 'short',
  timeZone: 'UTC',
})
const month = new Intl.DateTimeFormat('en-GB', {
  month: 'short',
  timeZone: 'UTC',
})

export function LineChart({
  label,
  days,
  series,
  shown,
  onChoose,
  describe,
  band,
}: LineChartProps) {
  const frame = useRef<HTMLDivElement>(null)
  const width = useWidth(frame)
  const height = width < NARROW ? 220 : 280
  const last = days.length - 1

  const { x, y, times, paths } = useMemo(() => {
    const dates = days.map(dayToDate)
    const times = dates.map((date) => date.getTime())
    const values = series.flatMap((one) => one.values)
    const lowest = min([...values, band?.low ?? 0, 0]) ?? 0
    const highest = max([...values, band?.high ?? 0, 0]) ?? 0
    const x = scaleUtc()
      .domain([dates[0] ?? new Date(0), dates[last] ?? new Date(0)])
      .range([MARGIN.left, width - MARGIN.right])
    const y = scaleLinear()
      // One step of room when every value is the same, so the line is not on an edge.
      .domain(
        lowest === highest ? [lowest - 1, highest + 1] : [lowest, highest],
      )
      .nice(5)
      .range([height - MARGIN.bottom, MARGIN.top])
    const draw = line<number>()
      .x((_, index) => x(dates[index]!))
      .y((value) => y(value))
    const paths = series.map((one) => draw(one.values) ?? '')
    return { x, y, times, paths }
  }, [days, series, band, width, height, last])

  const plotWidth = width - MARGIN.left - MARGIN.right
  const spanDays = last
  const xTicks = x.ticks(Math.max(2, Math.floor(plotWidth / 90)))
  const yTicks = y.ticks(5)
  const formatValue = y.tickFormat(5)
  const shownX = x(dayToDate(days[shown] ?? days[0] ?? '1970-01-01'))

  function dayAt(event: PointerEvent<SVGSVGElement>): number {
    const left = event.currentTarget.getBoundingClientRect().left
    return bisectCenter(times, x.invert(event.clientX - left).getTime())
  }

  function onKeyDown(event: KeyboardEvent<SVGSVGElement>) {
    const steps: Record<string, number> = {
      ArrowLeft: shown - 1,
      ArrowRight: shown + 1,
      PageDown: shown - WEEK,
      PageUp: shown + WEEK,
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
        onPointerDown={(event) => onChoose(dayAt(event), pointer(event))}
        onPointerMove={(event) => onChoose(dayAt(event), pointer(event))}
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
        {xTicks.map((tick) => (
          <text
            key={tick.getTime()}
            className={styles.tick}
            x={x(tick)}
            y={height - MARGIN.bottom + 18}
            textAnchor="middle"
          >
            {tickName(tick, spanDays)}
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
        {series.map((one) => (
          <circle
            key={one.name}
            className={styles.dot}
            cx={shownX}
            cy={y(one.values[shown] ?? 0)}
            r={4}
            fill={one.color}
          />
        ))}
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
function tickName(date: Date, spanDays: number): string {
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
