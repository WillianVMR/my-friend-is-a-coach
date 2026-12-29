import { keepPreviousData } from '@tanstack/react-query'
import { useId, useState } from 'react'
import { Link } from 'react-router'
import {
  useConditionsLog,
  type ConditionsLog,
  type LoggedMark,
  type MarkedSession,
} from '../../api/stats'
import { Choice } from '../../components/Choice'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import {
  formatActivityType,
  formatDay,
  formatDegrees,
  formatMetres,
  formatWhole,
} from '../../format'
import { frameWords } from '../../layout/frameWords'
import { wordsNow } from '../../words/catalog'
import { useWords } from '../../words/useLanguage'
import { sharedCalendarWords } from '../calendar/sharedCalendarWords'
import { heatAltitudeWords } from './heatAltitudeWords'
import styles from './statistics.module.css'
import { volumeWords } from './volumeWords'
import { weeksWords } from './weeksWords'

/** How many weeks are asked for. */
type Period = '12' | '26' | '52'

/** Shown for a temperature or an altitude that is not there. */
const NONE = '–'

const toProfile = (text: string) => <Link to="/settings#profile">{text}</Link>

/** The sessions marked hot or at altitude: a record, which advises nothing (spec 4.3). */
export function HeatAltitudeSection() {
  const words = useWords(heatAltitudeWords)
  const { nothingYet } = useWords(volumeWords)
  const headingId = useId()
  const [period, setPeriod] = useState<Period>('12')
  // While another period is on its way, the sessions on screen stay.
  const log = useConditionsLog(Number(period), {
    placeholderData: keepPreviousData,
  })

  return (
    <section
      aria-labelledby={headingId}
      aria-busy={log.isPlaceholderData}
      className={styles.section}
    >
      <h2 id={headingId} className={styles.heading}>
        {words.heading}
      </h2>
      {log.isPending ? (
        <Pending />
      ) : log.isError ? (
        <Problem
          error={log.error}
          retrying={log.isFetching}
          onRetry={() => void log.refetch()}
        />
      ) : log.data.today === null ? (
        <p className={styles.empty}>{nothingYet}</p>
      ) : (
        <Log
          log={log.data}
          period={period}
          onPeriod={setPeriod}
          waiting={log.isPlaceholderData}
        />
      )}
    </section>
  )
}

function Log({
  log,
  period,
  onPeriod,
  waiting,
}: {
  log: ConditionsLog
  period: Period
  onPeriod: (period: Period) => void
  waiting: boolean
}) {
  const words = useWords(heatAltitudeWords)
  const shared = useWords(weeksWords)
  const { hot, at_altitude: high, sessions } = log

  return (
    <div className={waiting ? styles.waiting : undefined}>
      <p className={styles.lede}>{log.note}</p>
      <p className={styles.note}>
        <Numbers log={log} />
      </p>
      <div className={styles.controls}>
        <Choice
          label={shared.period}
          value={period}
          onChange={onPeriod}
          options={[
            { value: '12', label: shared.weeks(12) },
            { value: '26', label: shared.weeks(26) },
            { value: '52', label: shared.years(1) },
          ]}
        />
      </div>
      {sessions.length === 0 ? (
        <p className={styles.empty}>{words.noneInPeriod}</p>
      ) : (
        <>
          {/* Of the last 28 days, whatever period is chosen. */}
          <div className={styles.reading}>
            <p>
              {words.hotCounts(
                formatWhole(hot.days_14),
                formatWhole(hot.days_28),
              )}
            </p>
            <p>
              {words.altitudeCounts(
                formatWhole(high.days_14),
                formatWhole(high.days_28),
              )}
            </p>
          </div>
          <div className={styles.tableFrame}>
            <Sessions sessions={sessions} />
          </div>
        </>
      )}
    </div>
  )
}

/** The athlete's two numbers in one line, or that there is none, with the way to them. */
function Numbers({
  log: { hot_from_c: celsius, altitude_from_m: metres },
}: {
  log: ConditionsLog
}) {
  const words = useWords(heatAltitudeWords)
  const { settings } = useWords(frameWords)
  if (celsius !== null && metres !== null) {
    return words.bothNumbers(
      formatDegrees(celsius),
      formatMetres(metres),
      settings,
      toProfile,
    )
  }
  if (celsius !== null) {
    return words.hotNumber(formatDegrees(celsius), settings, toProfile)
  }
  if (metres !== null) {
    return words.altitudeNumber(formatMetres(metres), settings, toProfile)
  }
  return words.noNumber(settings, toProfile)
}

/** The sessions as the server lists them, newest first. On a phone each is a block of its own. */
function Sessions({ sessions }: { sessions: MarkedSession[] }) {
  const words = useWords(heatAltitudeWords)
  const { untitled } = useWords(sharedCalendarWords)
  return (
    <table role="table" className={`${styles.table} ${styles.log}`}>
      <caption>{words.caption}</caption>
      <thead role="rowgroup">
        <tr role="row">
          <th role="columnheader" scope="col">
            {words.day}
          </th>
          {[words.session, words.sport, words.mark].map((name) => (
            <th
              key={name}
              role="columnheader"
              scope="col"
              className={styles.name}
            >
              {name}
            </th>
          ))}
          <th role="columnheader" scope="col" className={styles.name}>
            {words.temperature}
          </th>
          <th role="columnheader" scope="col">
            {words.meanAltitude}
          </th>
        </tr>
      </thead>
      <tbody role="rowgroup">
        {sessions.map((one) => (
          <tr key={one.activity_id} role="row">
            <th role="rowheader" scope="row">
              {formatDay(one.day)}
            </th>
            <td role="cell" className={styles.name}>
              <Link to={`/calendar/activity/${one.activity_id}`}>
                {one.name ?? untitled}
              </Link>
            </td>
            <td role="cell" className={styles.name}>
              {formatActivityType(one.type)}
            </td>
            <td role="cell" className={styles.name}>
              {marksOf(one).map((mark) => (
                <span key={mark}>{mark}</span>
              ))}
            </td>
            <td
              role="cell"
              className={styles.name}
              data-name={words.temperature}
            >
              {temperatureOf(one)}
            </td>
            <td role="cell" data-name={words.meanAltitude}>
              {one.altitude_m === null ? NONE : formatMetres(one.altitude_m)}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

/** What a session is marked and by what, hot first. */
function marksOf({ hot, at_altitude: high }: MarkedSession): string[] {
  const words = wordsNow(heatAltitudeWords)
  const hotBy: Record<NonNullable<LoggedMark['by']>, string> = {
    hand: words.hotByHand,
    check_in: words.hotByCheckIn,
    number: words.hotByNumber,
  }
  return [
    ...(hot.by === null ? [] : [hotBy[hot.by]]),
    // A check-in says nothing of altitude.
    ...(high.by === null
      ? []
      : [high.by === 'number' ? words.altitudeByNumber : words.altitudeByHand]),
  ]
}

/** The temperature with whose it is, by the server's source. */
function temperatureOf({
  temperature_c: celsius,
  temperature_source: source,
}: MarkedSession): string {
  if (celsius === null || source === null) return NONE
  const words = wordsNow(heatAltitudeWords)
  const say = {
    typed: words.asTyped,
    weather: words.byWeather,
    device: words.byDevice,
  }[source]
  return say(formatDegrees(celsius))
}
