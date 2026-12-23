import type { Calendar } from '../../api/calendar'
import { formatDayInFull, formatDayNumber, formatWeekday } from '../../format'
import { useWords } from '../../words/useLanguage'
import { ActivityCard } from './ActivityCard'
import styles from './calendar.module.css'
import { calendarPageWords } from './calendarPageWords'
import { EventCard } from './EventCard'
import { matchingOf } from './match'
import { PlannedCard } from './PlannedCard'
import { sharedCalendarWords } from './sharedCalendarWords'
import { Summary } from './Summary'

/**
 * A month as a table: a row for each week, a column for each day, and what
 * the week adds up to at the end of its row (spec 4.1, decision D18). A day
 * holds what was planned on it, then what was done.
 *
 * The weeks come whole from the backend, so the first and the last row reach
 * into the neighbouring months. Those days are shown, more quietly: a week's
 * sums are of all its seven days.
 */
export function MonthGrid({
  calendar,
  title,
  month,
}: {
  calendar: Calendar
  /** The month in words, which names the table. */
  title: string
  /** The month as its days start: YYYY-MM. */
  month: string
}) {
  const words = useWords(calendarPageWords)
  const shared = useWords(sharedCalendarWords)
  const [first] = calendar.weeks
  if (!first) return null
  // The answer's pairs, missed and unplanned, where each card finds its own.
  const matching = matchingOf(calendar)

  return (
    <div className={styles.frame}>
      <table className={styles.month}>
        <caption className={styles.unseen}>{title}</caption>
        <thead>
          <tr>
            {first.days.map(({ day }) => (
              <th key={day} scope="col">
                {formatWeekday(day)}
              </th>
            ))}
            <th scope="col">{words.week}</th>
          </tr>
        </thead>
        <tbody>
          {calendar.weeks.map((week) => (
            <tr key={week.first_day}>
              {week.days.map(({ day, events, planned, activities }) => {
                const isToday = day === calendar.today
                return (
                  <td
                    key={day}
                    data-day={day}
                    aria-current={isToday ? 'date' : undefined}
                    className={
                      day.startsWith(month) ? styles.day : styles.dayOutside
                    }
                  >
                    <p className={styles.date}>
                      <span className={styles.unseen}>
                        {formatDayInFull(day)}
                      </span>
                      <span aria-hidden="true" className={styles.number}>
                        {formatDayNumber(day)}
                      </span>
                      {isToday && (
                        <span className={styles.today}>{shared.today}</span>
                      )}
                    </p>
                    {/*
                     * The day's events first (step B2 of stage 5), then two
                     * groups, the planned one first (spec 4.1). A day with
                     * no event and nothing planned shows nothing more than
                     * before.
                     */}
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
                            compact
                          />
                        ))}
                      </ul>
                    )}
                    {activities.length > 0 && (
                      <ul className={styles.cards}>
                        {activities.map((activity) => (
                          <ActivityCard
                            key={activity.id}
                            activity={activity}
                            match={matching.byActivity.get(activity.id)}
                            unplanned={matching.unplanned.has(activity.id)}
                            timeZone={calendar.timezone}
                            compact
                          />
                        ))}
                      </ul>
                    )}
                  </td>
                )
              })}
              <td className={styles.week}>
                <Summary week={week} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
