import { Link, useSearchParams } from 'react-router'
import { useCalendar, type Asked, type Calendar } from '../api/calendar'
import { Pending } from '../components/Pending'
import { Problem } from '../components/Problem'
import { formatDay, formatDays, formatMonth } from '../format'
import styles from './calendar/calendar.module.css'
import {
  monthOf,
  readDay,
  shiftDays,
  shiftMonths,
  today,
} from './calendar/days'
import { MonthGrid } from './calendar/MonthGrid'
import { ReadinessLine } from './calendar/Readiness'
import { useWide } from './calendar/useWide'
import { WeekList } from './calendar/WeekList'
import titles from './Screen.module.css'

/**
 * Training, day by day (spec 4.1): what was planned in the weeks that were
 * generated, what was done, and what each week adds up to on either side.
 * Since stage 4 a planned session and the activity that carried it out say so
 * on their cards, from the server's pairs (spec 13.1). When the period holds
 * today, one line above it gives the server's readiness for today.
 *
 * A wide screen shows a month, a phone one week (decision D18). The address
 * names a day, `/calendar?day=2026-11-24`, and means the month or the week
 * that day is in; without one it is today. So the same address is right on
 * both, a month can be linked to, and going back in the browser goes back a
 * month.
 *
 * A phone asks for the day alone and is answered with its week: where a week
 * starts is the backend's to say.
 */
export function CalendarPage() {
  const [params] = useSearchParams()
  const wide = useWide()
  const day = readDay(params.get('day')) ?? today()
  const period = wide ? monthOf(day) : { first: day, last: day }
  const asked = useCalendar(period.first, period.last)
  const step = wide
    ? {
        name: 'month',
        before: shiftMonths(day, -1),
        after: shiftMonths(day, 1),
      }
    : { name: 'week', before: shiftDays(day, -7), after: shiftDays(day, 7) }
  // What is on screen names itself: it stays while another period is on its way.
  const title = asked.data ? titleOf(asked.data, wide) : null

  return (
    <>
      <h1 className={titles.title}>Calendar</h1>
      <section
        aria-label="Planned and done"
        aria-busy={asked.isPlaceholderData}
        className={styles.calendar}
      >
        <div className={styles.bar}>
          {title !== null && <h2 className={styles.period}>{title}</h2>}
          <nav aria-label={`Other ${step.name}s`} className={styles.moves}>
            <Link
              className={styles.move}
              aria-label={`Previous ${step.name}`}
              to={address(step.before)}
            >
              <span aria-hidden="true">{'‹'}</span>
            </Link>
            <Link className={styles.move} to="/calendar">
              Today
            </Link>
            <Link
              className={styles.move}
              aria-label={`Next ${step.name}`}
              to={address(step.after)}
            >
              <span aria-hidden="true">{'›'}</span>
            </Link>
          </nav>
        </div>

        {asked.isPending ? (
          <Pending />
        ) : asked.isError ? (
          <Problem
            error={asked.error}
            retrying={asked.isFetching}
            onRetry={() => void asked.refetch()}
          />
        ) : asked.data.calendar.weeks.length === 0 ? (
          <p className={styles.empty}>
            Nothing to show yet. Import your history from Intervals.icu first.
          </p>
        ) : (
          <div className={asked.isPlaceholderData ? styles.waiting : undefined}>
            {asked.data.calendar.readiness !== null && (
              <ReadinessLine readiness={asked.data.calendar.readiness} />
            )}
            {wide ? (
              <MonthGrid
                calendar={asked.data.calendar}
                title={formatMonth(asked.data.from)}
                month={asked.data.from.slice(0, 7)}
              />
            ) : (
              asked.data.calendar.weeks.map((week) => (
                <WeekList
                  key={week.first_day}
                  week={week}
                  calendar={asked.data.calendar}
                />
              ))
            )}
            <Notes calendar={asked.data.calendar} marked={wide} />
          </div>
        )}
      </section>
    </>
  )
}

function address(day: string) {
  return { pathname: '/calendar', search: `?day=${day}` }
}

/** The month that was asked for, or the days of the week it was answered with. */
function titleOf({ from, calendar }: Asked, wide: boolean): string | null {
  if (wide) return formatMonth(from)
  const first = calendar.weeks.at(0)
  const last = calendar.weeks.at(-1)
  return first && last ? formatDays(first.first_day, last.last_day) : null
}

/**
 * What the calendar above needs said once: what the mark on a load means,
 * what the mark on a recording means, what a copy is, and up to which day
 * fitness, fatigue and form go. Each only when it is on the screen.
 */
function Notes({
  calendar,
  marked,
}: {
  calendar: Calendar
  /** Whether a load of Intervals.icu's carries a mark, or says so in words. */
  marked: boolean
}) {
  const activities = calendar.weeks.flatMap((week) =>
    week.days.flatMap((one) => one.activities),
  )
  return (
    <div className={styles.notes}>
      {marked &&
        activities.some((activity) => activity.load_source === 'intervals') && (
          <p>* Load from Intervals.icu, until the sport has a model of ours.</p>
        )}
      {marked && activities.some((activity) => activity.flags.length > 0) && (
        <p>
          <span aria-hidden="true" className={styles.flagMark}>
            !
          </span>{' '}
          A check flagged part of the recording. The page of the activity says
          which part.
        </p>
      )}
      {activities.some((activity) => !activity.counts) && (
        <p>
          A copy is a second recording of the same workout. Only one of them
          counts.
        </p>
      )}
      {calendar.series_last_day !== null && (
        <p>
          Fitness, fatigue and form go up to{' '}
          {formatDay(calendar.series_last_day)}, the day of the last sync.{' '}
          <Link to="/settings#intervals">Sync on the Settings screen</Link>
        </p>
      )}
    </div>
  )
}
