import { Link, useSearchParams } from 'react-router'
import { useCalendar, type Calendar } from '../api/calendar'
import { Pending } from '../components/Pending'
import { Problem } from '../components/Problem'
import { formatDay, formatMonth } from '../format'
import styles from './calendar/calendar.module.css'
import { monthOf, readDay, shiftMonths, today } from './calendar/days'
import { MonthGrid } from './calendar/MonthGrid'
import titles from './Screen.module.css'

/**
 * Completed training, day by day (spec 4.1). Nothing is planned yet, so in
 * stage 1 this is what was done and what each week added up to.
 *
 * The address names a day: `/calendar?day=2026-11-24`. Without one it is
 * today. So a month can be linked to, and going back in the browser goes back
 * a month.
 */
export function CalendarPage() {
  const [params] = useSearchParams()
  const day = readDay(params.get('day')) ?? today()
  const period = monthOf(day)
  const asked = useCalendar(period.first, period.last)

  // What is on screen names itself: it stays while another month is on its way.
  const shown = asked.data
  const title = shown ? formatMonth(shown.from) : null

  return (
    <>
      <h1 className={titles.title}>Calendar</h1>
      <section
        aria-label="Completed activities"
        aria-busy={asked.isPlaceholderData}
        className={styles.calendar}
      >
        <div className={styles.bar}>
          {title !== null && <h2 className={styles.period}>{title}</h2>}
          <nav aria-label="Other months" className={styles.moves}>
            <Link
              className={styles.move}
              aria-label="Previous month"
              to={address(shiftMonths(day, -1))}
            >
              <span aria-hidden="true">{'‹'}</span>
            </Link>
            <Link className={styles.move} to="/calendar">
              Today
            </Link>
            <Link
              className={styles.move}
              aria-label="Next month"
              to={address(shiftMonths(day, 1))}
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
            <MonthGrid
              calendar={asked.data.calendar}
              title={formatMonth(asked.data.from)}
              month={asked.data.from.slice(0, 7)}
            />
            <Notes calendar={asked.data.calendar} marked />
          </div>
        )}
      </section>
    </>
  )
}

function address(day: string) {
  return { pathname: '/calendar', search: `?day=${day}` }
}

/**
 * What the calendar above needs said once: what the mark on a load means,
 * what a copy is, and up to which day fitness, fatigue and form go. Each only
 * when it is on the screen.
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
          <Link to="/settings">Sync on the Settings screen</Link>
        </p>
      )}
    </div>
  )
}
