import type { Calendar, CalendarWeek } from '../../api/calendar'
import { formatDayOfWeek } from '../../format'
import { ActivityCard } from './ActivityCard'
import styles from './calendar.module.css'
import { Summary } from './Summary'

/**
 * A week as a list: what it adds up to first, then its seven days, one under
 * the other (spec 4.1, decision D18).
 *
 * There is room here that a cell of the month has not: an activity also says
 * when it started and how far it went, and whose its load is in words.
 */
export function WeekList({
  week,
  calendar,
}: {
  week: CalendarWeek
  calendar: Calendar
}) {
  return (
    <div className={styles.list}>
      <Summary week={week} />
      <ol className={styles.days}>
        {week.days.map(({ day, activities }) => {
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
              {activities.length === 0 ? (
                <p className={styles.none}>No activity</p>
              ) : (
                <ul className={styles.cards}>
                  {activities.map((activity) => (
                    <ActivityCard
                      key={activity.id}
                      activity={activity}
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
