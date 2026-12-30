import { memo, useId, useMemo, useState, type ComponentProps } from 'react'
import { useRecording, type Recording as Recorded } from '../../api/recording'
import type { WorkChannel } from '../../api/types'
import { LineChart } from '../../charts/LineChart'
import { useShown } from '../../charts/useShown'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import {
  formatClock,
  formatDistance,
  formatHeartRate,
  formatMetres,
  formatPace,
  formatPercent,
  formatRoadLength,
  formatWatts,
  formatWhole,
} from '../../format'
import type { WordsOf } from '../../words/catalog'
import { useWords } from '../../words/useLanguage'
import styles from './activity.module.css'
import { ClimbsTable } from './ClimbsTable'
import own from './recording.module.css'
import { climbsWords, recordingWords, repeatsWords } from './recordingWords'
import { RepeatsTable } from './RepeatsTable'
import { RouteLine } from './RouteLine'
import { useWide } from './useWide'

/**
 * What was recorded of an activity (spec 4.1): its power or its pace, its
 * heart rate and its altitude over the recording's clock, and the altitude
 * once more over the road's distance, one chart above another, with the numbers of one moment as text and all of them as a table.
 *
 * It is read by itself, after the activity's numbers and never in their way.
 * Every number is the server's, which thinned the recording for these charts;
 * a moment is a point of it. Give it the activity's id as its key: the moment
 * chosen is one recording's.
 *
 * Of an activity that carried out a key session, the planned work stands
 * behind the chart it is read on, and its repeats are a table under them all.
 * The climbs of the road stand behind both charts of the altitude, with a table after that one.
 * Where the server offers the route, a button asks for it and its line is drawn.
 */
export function Recording({ id, sport }: { id: string; sport: string }) {
  const words = useWords(recordingWords)
  const headingId = useId()
  const asked = useRecording(id)

  return (
    <section aria-labelledby={headingId} className={styles.section}>
      <h2 id={headingId} className={styles.heading}>
        {words.recording}
      </h2>
      {asked.isPending ? (
        <Pending />
      ) : asked.isError ? (
        <Problem
          error={asked.error}
          retrying={asked.isFetching}
          onRetry={() => void asked.refetch()}
        />
      ) : asked.data.state === 'drawn' ? (
        <Drawn id={id} recording={asked.data} sport={sport} />
      ) : (
        <p className={styles.said}>{asked.data.sentence}</p>
      )}
    </section>
  )
}

/** Shown where a point has no reading. */
const NONE = '–'

type Values = (number | null)[]

/** One thing that was recorded: its number at every point, and how it is written. */
interface Part {
  name: string
  /** What heads its column of the table. */
  column: string
  values: Values
  write: (value: number) => string
  /** The highest or the fastest of what each point stands for, where that is more than one second. */
  most: {
    column: string
    values: Values
    say: (value: string) => string
  } | null
}

/** One chart of the stack: its caption, and what is its own among the chart's properties. */
interface Drawing extends Pick<
  ComponentProps<typeof LineChart>,
  'series' | 'fromZero' | 'upsideDown' | 'highEnd' | 'formatTick' | 'tickSteps'
> {
  caption: string
  /**
   * What it draws: the planned work stands behind its channel, the climbs
   * behind the altitude and the profile. The profile is the altitude over the
   * road's distance; every other chart is over the recording's clock.
   */
  channel: WorkChannel | 'altitude' | 'profile'
}

const writePace = (seconds: number) => `${formatPace(seconds)}/km`

// The caption names the unit once. A tick between two whole numbers, on an
// axis only a few units high, keeps its line and goes without a number.
const wholeTick = (value: number) =>
  Number.isInteger(value) ? formatWhole(value) : ''

/** What a pace axis counts in: 15 s to 10 min, so every tick is a pace a person would say. */
const PACE_STEPS = [15, 30, 60, 120, 300, 600]

/** Room for the longest tick of any of the charts, so that they line up. */
const LEFT = 48
const HEIGHT = { wide: 150, phone: 130 }

type Words = WordsOf<(typeof recordingWords)['en']>

/** The parts there are, in the order they are read. */
function partsOf(recording: Recorded, sport: string, words: Words): Part[] {
  const { power, pace, heart_rate: heartRate, altitude } = recording
  const thinned = recording.point_seconds > 1
  const parts: Part[] = []
  if (power !== null) {
    parts.push({
      name: words.power,
      column: words.power,
      values: power.mean,
      write: formatWatts,
      most: thinned
        ? {
            column: words.highestPower,
            values: power.highest,
            say: words.highest,
          }
        : null,
    })
  }
  if (pace !== null) {
    parts.push({
      name: words.pace,
      column: words.pace,
      values: pace.mean,
      write: writePace,
      most: thinned
        ? {
            column: words.fastestPace,
            values: pace.fastest,
            say: words.fastest,
          }
        : null,
    })
  }
  if (heartRate !== null) {
    parts.push({
      name: words.heartRate,
      column: words.heartRateColumn,
      values: heartRate.mean,
      write: formatHeartRate,
      most: thinned
        ? {
            column: words.highestHeartRate,
            values: heartRate.highest,
            say: words.highest,
          }
        : null,
    })
  }
  if (altitude !== null) {
    parts.push({
      name: words.altitude,
      column: words.altitude,
      values: altitude,
      write: formatMetres,
      most: null,
    })
  }
  if (recording.gradient_percent !== null) {
    parts.push({
      name: words.gradient,
      column: words.gradient,
      values: recording.gradient_percent,
      write: formatPercent,
      most: null,
    })
  }
  if (recording.distance_m !== null) {
    parts.push({
      name: words.distance,
      column: words.distance,
      values: recording.distance_m,
      write: (metres) => formatDistance(metres, sport),
      most: null,
    })
  }
  return parts
}

/** The charts there are, from the top: the effort, then the heart rate, then the altitude over time and over the road. */
function drawingsOf(recording: Recorded, words: Words): Drawing[] {
  const { power, pace, heart_rate: heartRate, altitude } = recording
  const drawings: Drawing[] = []
  if (power !== null) {
    drawings.push({
      caption: `${words.power} (W)`,
      channel: 'power',
      series: [
        {
          name: words.power,
          color: 'var(--series-1)',
          values: power.mean,
          edge: power.highest,
        },
      ],
      highEnd: power.axis_highest ?? undefined,
      formatTick: wholeTick,
    })
  }
  if (pace !== null) {
    drawings.push({
      caption: `${words.pace} (min/km)`,
      channel: 'pace',
      series: [
        {
          name: words.pace,
          color: 'var(--series-1)',
          values: pace.mean,
          edge: pace.fastest,
        },
      ],
      upsideDown: true,
      fromZero: false,
      highEnd: pace.axis_slowest,
      formatTick: formatPace,
      tickSteps: PACE_STEPS,
    })
  }
  if (heartRate !== null) {
    drawings.push({
      caption: `${words.heartRate} (bpm)`,
      channel: 'heart_rate',
      series: [
        {
          name: words.heartRate,
          color: 'var(--series-2)',
          values: heartRate.mean,
          edge: heartRate.highest,
        },
      ],
      fromZero: false,
      formatTick: wholeTick,
    })
  }
  if (altitude !== null) {
    const drawn = {
      series: [
        {
          name: words.altitude,
          color: 'var(--series-3)',
          values: altitude,
        },
      ],
      fromZero: false,
      formatTick: wholeTick,
    }
    drawings.push({
      caption: `${words.altitude} (m)`,
      channel: 'altitude',
      ...drawn,
    })
    if (recording.gradient_percent !== null) {
      drawings.push({
        caption: `${words.profile} (m)`,
        channel: 'profile',
        ...drawn,
      })
    }
  }
  return drawings
}

/** Where each repeat with a place on the clock was done, over its target: a box behind the lines. */
const boxesOf = ({ work }: Recorded) =>
  (work?.repeats ?? []).flatMap(
    ({ found, starts_at: from, ends_at: to, low, high }) =>
      found && from !== null && to !== null ? [{ from, to, low, high }] : [],
  )

/** Each climb, from its start to its top: a box behind the altitude, on the clock and on the road. */
const climbBoxesOf = ({ climbs }: Recorded) =>
  (climbs?.climbs ?? []).map((row) => {
    const heights = { low: row.from_altitude_m, high: row.to_altitude_m }
    return {
      altitude: { from: row.starts_at, to: row.ends_at, ...heights },
      profile: {
        from: row.start_distance_m,
        to: row.end_distance_m,
        ...heights,
      },
    }
  })

function Drawn({
  id,
  recording,
  sport,
}: {
  id: string
  recording: Recorded
  sport: string
}) {
  const words = useWords(recordingWords)
  const { boxes: whatTheBoxesAre } = useWords(repeatsWords)
  const { boxes: whatTheClimbsAre } = useWords(climbsWords)
  const wide = useWide()
  const momentId = useId()
  const tableId = useId()
  const [tableOpen, setTableOpen] = useState(false)
  const { seconds, flags, point_seconds: pointSeconds } = recording
  const { work, climbs, distance_m: metres } = recording
  const { gradient_window_m: gradientWindow } = recording
  // From the start: a mouse that leaves a chart goes back there.
  const { shown, choose } = useShown(seconds.length, 0)

  // Kept from one moment to the next, or every chart would be laid out again.
  const axis = useMemo(() => ({ kind: 'clock' as const, seconds }), [seconds])
  const road = useMemo(
    () => ({ kind: 'distance' as const, metres: metres ?? [] }),
    [metres],
  )
  const parts = useMemo(
    () => partsOf(recording, sport, words),
    [recording, sport, words],
  )
  const drawings = useMemo(
    () => drawingsOf(recording, words),
    [recording, words],
  )
  const stretches = useMemo(
    () =>
      flags.map((flag) => ({ from: flag.start_seconds, to: flag.end_seconds })),
    [flags],
  )
  const boxes = useMemo(() => boxesOf(recording), [recording])
  const climbBoxes = useMemo(() => {
    const rows = climbBoxesOf(recording)
    return {
      altitude: rows.map((row) => row.altitude),
      profile: rows.map((row) => row.profile),
    }
  }, [recording])
  const boxed = (channel: Drawing['channel']) =>
    boxes.length > 0 && channel === work?.channel
  const climbed = (channel: Drawing['channel']) =>
    (channel === 'altitude' || channel === 'profile') &&
    climbBoxes[channel].length > 0
      ? climbBoxes[channel]
      : undefined

  /** The whole moment in words, for a screen reader. */
  const describe = (index: number) =>
    `${words.at(formatClock(seconds[index] ?? 0))}: ${parts
      .map((part) => {
        const most = mostAt(part, index)
        const value = written(part, index) ?? words.noReading
        return `${part.name.toLowerCase()} ${value}${most === null ? '' : `, ${most}`}`
      })
      .join('; ')}`

  return (
    <>
      <div role="group" aria-labelledby={momentId} className={own.readout}>
        <p id={momentId} className={own.moment}>
          {words.at(formatClock(seconds[shown] ?? 0))}
        </p>
        <dl className={styles.numbers}>
          {parts.map((part) => (
            <div key={part.name} className={styles.number}>
              <dt>{part.name}</dt>
              <dd>
                {written(part, shown) ?? NONE}
                {part.most !== null && (
                  <>
                    {' '}
                    <span className={own.most}>{mostAt(part, shown)}</span>
                  </>
                )}
              </dd>
            </div>
          ))}
        </dl>
      </div>

      {drawings.map(({ caption, channel, ...drawing }, index) => (
        <figure key={caption} className={own.chart}>
          <figcaption>{caption}</figcaption>
          <LineChart
            {...drawing}
            label={words.momentShown}
            axis={channel === 'profile' ? road : axis}
            shown={shown}
            onChoose={choose}
            describe={describe}
            stretches={channel === 'profile' ? undefined : stretches}
            boxes={boxed(channel) ? boxes : climbed(channel)}
            height={wide ? HEIGHT.wide : HEIGHT.phone}
            left={LEFT}
            // The first is the slider of them all.
            drawnOnly={index > 0}
          />
        </figure>
      ))}

      <div className={own.notes}>
        {parts.some((part) => part.most !== null) && (
          <p>
            {recording.pace === null
              ? words.pointsWithHighest(pointSeconds)
              : recording.heart_rate === null
                ? words.pointsWithFastest(pointSeconds)
                : words.pointsWithBoth(pointSeconds)}
          </p>
        )}
        <p>{words.breaks}</p>
        {flags.length > 0 && <p>{words.hatched}</p>}
        {drawings.some(({ channel }) => boxed(channel)) && (
          <p>{whatTheBoxesAre}</p>
        )}
        {gradientWindow !== null && (
          <>
            <p>{words.profileNote}</p>
            <p>{words.gradientNote(formatRoadLength(gradientWindow))}</p>
          </>
        )}
        {drawings.some(({ channel }) => climbed(channel) !== undefined) && (
          <p>{whatTheClimbsAre}</p>
        )}
      </div>

      <button
        type="button"
        className={styles.quiet}
        aria-expanded={tableOpen}
        aria-controls={tableId}
        onClick={() => setTableOpen(!tableOpen)}
      >
        {tableOpen ? words.hideTable : words.showTable}
      </button>
      <div id={tableId} className={own.tableFrame}>
        {tableOpen && <PointByPoint seconds={seconds} parts={parts} />}
      </div>

      {recording.route_offered && (
        <RouteLine id={id} shown={shown} onChoose={choose} />
      )}
      {work !== null && <RepeatsTable work={work} />}
      {climbs !== null && <ClimbsTable found={climbs} />}
    </>
  )
}

/** A part's number at a point, or null where it has no reading. */
function written({ values, write }: Part, index: number): string | null {
  const value = values[index] ?? null
  return value === null ? null : write(value)
}

/** "highest 312 W", or null where there is none to say. */
function mostAt({ most, write }: Part, index: number): string | null {
  const value = most?.values[index] ?? null
  return most === null || value === null ? null : most.say(write(value))
}

/** Every point as text. Hundreds of rows, so it does not follow the moment shown. */
const PointByPoint = memo(function PointByPoint({
  seconds,
  parts,
}: {
  seconds: number[]
  parts: Part[]
}) {
  const words = useWords(recordingWords)
  const columns = parts.flatMap(({ column, values, write, most }) => [
    { column, values, write },
    ...(most === null
      ? []
      : [{ column: most.column, values: most.values, write }]),
  ])
  return (
    <table className={own.table}>
      <caption>{words.pointByPoint}</caption>
      <thead>
        <tr>
          <th scope="col">{words.time}</th>
          {columns.map(({ column }) => (
            <th key={column} scope="col">
              {column}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {seconds.map((second, index) => (
          <tr key={second}>
            <th scope="row">{formatClock(second)}</th>
            {columns.map(({ column, values, write }) => {
              const value = values[index] ?? null
              return (
                <td key={column}>{value === null ? NONE : write(value)}</td>
              )
            })}
          </tr>
        ))}
      </tbody>
    </table>
  )
})
