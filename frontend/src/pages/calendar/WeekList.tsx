import type { Calendar, CalendarWeek } from '../../api/calendar'
import { formatDayOfWeek } from '../../format'
import { ActivityCard } from './ActivityCard'
import styles from './calendar.module.css'
import { EventCard } from './EventCard'
import { matchingOf } from './match'
import { PlannedCard } from './PlannedCard'
import { Summary } from './Summary'

/**
 * A week as a list: what it adds up to first, then its seven days, one under
 * the other (spec 4.1, decision D18).
 *
 * There is room here that a cell of the month has not: an activity also says
 * when it started and how far it went, and whose its load is in words, and a
 * planned session says when it starts.
 */
export function WeekList({
  week,
  calendar,
}: {
  week: CalendarWeek
  calendar: Calendar
}) {
  // The answer's pairs, missed and unplanned, where each card finds its own.
  const matching = matchingOf(calendar)
  return (
    <div className={styles.list}>
      <Summary week={week} />
      <ol className={styles.days}>
        {week.days.map(({ day, events, planned, activities }) => {
          const isToday = day === calendar.today
          return (
            <li
              key={day}
              data-day={day}
              aria-current={isToday ? 'date' : undefined}
              className={styles.listed}
            >
              <div className={styles.date}>
                <h3 className={styles.weekday}>{formatDayOfWeek(day)}</h3>
                {isToday && <span className={styles.today}>Today</span>}
              </div>
              {/*
               * What was planned first, then what was done (spec 4.1). A day
               * with nothing planned shows nothing more than before, and a
               * day with no activity still says so, planned or not: what was
               * done is said as before (a ruling of step 12).
               */}
              {/* The day's events before anything else (step B2 of stage 5). */}
              {events.length > 0 && (
                <ul className={styles.cards}>
                  {events.map((event) => (
                    <EventCard key={event.id} event={event} />
                  ))}
                </ul>
              )}
              {planned.length > 0 && (
                <ul className={styles.cards}>
                  {planned.map((session) => (
                    <PlannedCard
                      key={session.id}
                      session={session}
                      match={matching.bySession.get(session.id)}
                      missed={matching.missed.has(session.id)}
                      compact={false}
                    />
                  ))}
                </ul>
              )}
              {activities.length === 0 ? (
                <p className={styles.none}>No activity</p>
              ) : (
                <ul className={styles.cards}>
                  {activities.map((activity) => (
                    <ActivityCard
                      key={activity.id}
                      activity={activity}
                      match={matching.byActivity.get(activity.id)}
                      unplanned={matching.unplanned.has(activity.id)}
                      timeZone={calendar.timezone}
                      compact={false}
                    />
                  ))}
                </ul>
              )}
            </li>
          )
        })}
      </ol>
    </div>
  )
}
