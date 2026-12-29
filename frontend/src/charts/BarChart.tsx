import { bisectCenter, max } from 'd3-array'
import { scaleBand, scaleLinear } from 'd3-scale'
import {
  useMemo,
  useRef,
  type JSX,
  type KeyboardEvent,
  type PointerEvent,
} from 'react'
import { dayToDate, formatDefaultTick } from '../format'
import { inEachLanguage } from '../words/intl'
import type { ChosenBy } from './useShown'
import { useWidth } from './useWidth'
import styles from './BarChart.module.css'

/**
 * One bar a week, each a stack of amounts, drawn as our own SVG (spec 5.2).
 *
 * The chart only draws, as the line chart does. Which bar is shown is the
 * caller's to keep, and the caller shows that bar's numbers as text beside the
 * chart, so nothing can be read from the picture alone. To the keyboard and to
 * a screen reader the chart is a slider over its bars: the arrow keys step one,
 * Page Up and Page Down four, Home and End go to either end.
 */

export interface BarSeries {
  name: string
  /** A CSS color. */
  color: string
  /** One amount per bar, 0 where there is none; never negative. */
  values: number[]
}

interface BarChartProps {
  /** What the slider is called, for example "Week shown in the chart". */
  label: string
  /** The first day of each bar's week as YYYY-MM-DD, oldest first. */
  weeks: string[]
  /** Stacked in this order from the baseline up. */
  series: BarSeries[]
  /** Index of the bar shown. */
  shown: number
  /** The bar a pointer or a key chose; null gives the choice up. */
  onChoose: (index: number | null, by: ChosenBy) => void
  /** That bar in words, read out by a screen reader. */
  describe: (index: number) => string
  /** A tick of the values' axis as text; without it, the number in the language spoken. */
  formatTick?: (value: number) => string
  /**
   * Tick values the caller wants on the values' axis, given where the axis
   * ends (never 0); without them, d3's. One outside the axis is not drawn.
   */
  tickValues?: (highest: number) => number[]
  /**
   * Where the values' axis ends, such as 1 for shares of a whole, which can add
   * up to a hair more; without it, a round number at or above the tallest bar.
   */
  highest?: number
  /**
   * For each bar, the values a short line is drawn at across it; without them,
   * none. The caller says them in words too.
   */
  marks?: number[][]
  /**
   * For each bar, whether it is drawn fainter than the others; without it, none
   * is. The caller says in words what that means.
   */
  faint?: boolean[]
}

const NARROW = 480

const MARGIN = { top: 12, right: 12, bottom: 28, left: 40 }

/** Roughly how wide a character of a tick is, to make room for ticks the caller writes. */
const TICK_CHARACTER = 7
/** The same for a week along the bottom, whose letters are mostly narrow. */
const WEEK_CHARACTER = 6

/** How far Page Up and Page Down step: four weeks. */
const PAGE = 4

/** Roughly how far apart the labels along the bottom are, at the least. */
const LABEL_GAP = 90

const BAR = {
  widest: 24,
  narrowest: 2,
  /** The share of its slot a bar leaves empty. */
  padding: 0.3,
  /** Between two segments of a bar. */
  gap: 2,
  /** Of the corners of its top; the stylesheet has it too. */
  radius: 4,
}

/** How far a mark goes past the bar on each side, where there is room. */
const MARK_BESIDE = 3

/** How far the column behind the bar shown goes past it, where there is room. */
const COLUMN_BESIDE = 8

const dayAndMonth = inEachLanguage(
  (locale) =>
    new Intl.DateTimeFormat(locale, {
      day: 'numeric',
      month: 'short',
      timeZone: 'UTC',
    }),
)

interface Segment {
  name: string
  color: string
  bar: number
  y: number
  height: number
  /** The top of its bar, with room for round corners. */
  rounded: boolean
}

/** The segments of one bar, from the baseline up. An amount of 0 has none. */
function stack(
  series: BarSeries[],
  bar: number,
  y: (value: number) => number,
  barWidth: number,
): Segment[] {
  const segments: Segment[] = []
  let below = 0
  for (const { name, color, values } of series) {
    const value = values[bar] ?? 0
    if (value <= 0) continue
    const top = y(below + value)
    const full = y(below) - top
    // The gap comes off the upper segment, but never so much that it is gone.
    const gap =
      segments.length === 0 ? 0 : Math.min(BAR.gap, Math.max(0, full - 1))
    segments.push({
      name,
      color,
      bar,
      y: top,
      height: full - gap,
      rounded: false,
    })
    below += value
  }
  const highest = segments.at(-1)
  if (highest !== undefined) {
    highest.rounded = barWidth >= 2 * BAR.radius && highest.height >= BAR.radius
  }
  return segments
}

/**
 * The weeks to name along the bottom, counted back from the last one, which
 * always has its name. A name that would leave the drawing is moved inside it.
 */
function nameWeeks(
  weeks: string[],
  centers: number[],
  slot: number,
  width: number,
): { week: string; at: number; name: string }[] {
  const every = Math.max(1, Math.ceil(LABEL_GAP / slot))
  return weeks.flatMap((week, index) => {
    if ((weeks.length - 1 - index) % every !== 0) return []
    const name = dayAndMonth().format(dayToDate(week))
    const half = (name.length * WEEK_CHARACTER) / 2
    return [{ week, at: Math.min(centers[index]!, width - half), name }]
  })
}

export function BarChart({
  label,
  weeks,
  series,
  shown,
  onChoose,
  describe,
  formatTick,
  tickValues,
  highest,
  marks,
  faint,
}: BarChartProps): JSX.Element {
  const frame = useRef<HTMLDivElement>(null)
  const width = useWidth(frame)
  const height = width < NARROW ? 220 : 280

  const { y, ticks, left, slot, barWidth, centers, segments, names } =
    useMemo(() => {
      const tallest =
        max(weeks, (_, bar) =>
          series.reduce((sum, one) => sum + (one.values[bar] ?? 0), 0),
        ) ?? 0
      const y = scaleLinear()
        // Room for an axis even when there is nothing to draw on it.
        .domain([0, highest ?? (tallest > 0 ? tallest : 1)])
        .range([height - MARGIN.bottom, MARGIN.top])
      if (highest === undefined) y.nice(5)
      const end = y.domain()[1]!
      const values = tickValues
        ? tickValues(end).filter((value) => value >= 0 && value <= end)
        : y.ticks(5)
      const inEnglish = y.tickFormat(5)
      const write =
        formatTick ??
        ((value: number) => formatDefaultTick(value, inEnglish(value)))
      const ticks = values.map((value) => ({
        value,
        at: y(value),
        name: write(value),
      }))
      // Ticks the caller writes, such as hours and their unit, get the room they need.
      const left =
        formatTick === undefined
          ? MARGIN.left
          : Math.max(
              MARGIN.left,
              Math.max(0, ...ticks.map((tick) => tick.name.length)) *
                TICK_CHARACTER +
                12,
            )
      const x = scaleBand<number>()
        .domain(weeks.map((_, bar) => bar))
        .range([left, width - MARGIN.right])
        .paddingInner(BAR.padding)
        .paddingOuter(BAR.padding / 2)
      const slot = x.step()
      const barWidth = Math.min(
        BAR.widest,
        Math.max(BAR.narrowest, x.bandwidth()),
      )
      const centers = weeks.map((_, bar) => x(bar)! + x.bandwidth() / 2)
      return {
        y,
        ticks,
        left,
        slot,
        barWidth,
        centers,
        segments: weeks.flatMap((_, bar) => stack(series, bar, y, barWidth)),
        names: nameWeeks(weeks, centers, slot, width),
      }
    }, [weeks, series, width, height, formatTick, tickValues, highest])

  const last = weeks.length - 1
  const columnWidth = Math.min(slot, barWidth + 2 * COLUMN_BESIDE)
  // Where bars are close, a gap stays between one mark and the next.
  const markWidth = Math.max(
    barWidth,
    Math.min(slot - MARK_BESIDE, barWidth + 2 * MARK_BESIDE),
  )
  const shownAt = centers[shown]

  function barAt(event: PointerEvent<SVGSVGElement>): number {
    const start = event.currentTarget.getBoundingClientRect().left
    return bisectCenter(centers, event.clientX - start)
  }

  function onKeyDown(event: KeyboardEvent<SVGSVGElement>) {
    const steps: Record<string, number> = {
      ArrowLeft: shown - 1,
      ArrowRight: shown + 1,
      PageDown: shown - PAGE,
      PageUp: shown + PAGE,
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
        onPointerDown={(event) => onChoose(barAt(event), pointer(event))}
        onPointerMove={(event) => onChoose(barAt(event), pointer(event))}
        onPointerLeave={(event) => {
          // A finger that lifts has made its choice. A mouse that leaves has not.
          if (pointer(event) === 'mouse') onChoose(null, 'mouse')
        }}
      >
        {shownAt !== undefined && (
          <rect
            className={styles.column}
            x={shownAt - columnWidth / 2}
            width={columnWidth}
            y={MARGIN.top}
            height={height - MARGIN.bottom - MARGIN.top}
          />
        )}
        {ticks.map((tick) => (
          <g key={tick.value}>
            <line
              className={tick.value === 0 ? styles.zero : styles.grid}
              x1={left}
              x2={width - MARGIN.right}
              y1={tick.at}
              y2={tick.at}
            />
            <text
              className={styles.tick}
              x={left - 8}
              y={tick.at}
              dy="0.32em"
              textAnchor="end"
            >
              {tick.name}
            </text>
          </g>
        ))}
        {names.map((one) => (
          <text
            key={one.week}
            data-axis="bottom"
            className={styles.tick}
            x={one.at}
            y={height - MARGIN.bottom + 18}
            textAnchor="middle"
          >
            {one.name}
          </text>
        ))}
        {segments.map((one) => (
          <rect
            key={`${one.name} ${one.bar}`}
            data-series={one.name}
            data-bar={one.bar}
            data-rounded={one.rounded || undefined}
            data-faint={faint?.[one.bar] || undefined}
            className={styles.segment}
            fill={one.color}
            x={centers[one.bar]! - barWidth / 2}
            width={barWidth}
            y={one.y}
            height={one.height}
          />
        ))}
        {marks?.flatMap((values, bar) =>
          // Two marks at one value are one line.
          [...new Set(values)].map((value) => {
            const place = {
              x1: centers[bar]! - markWidth / 2,
              x2: centers[bar]! + markWidth / 2,
              y1: y(value),
              y2: y(value),
            }
            return (
              <g key={`${bar} ${value}`}>
                <line className={styles.markEdge} {...place} />
                <line className={styles.mark} data-mark={bar} {...place} />
              </g>
            )
          }),
        )}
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
