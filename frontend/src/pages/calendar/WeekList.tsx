import type { Calendar, CalendarDay, CalendarWeek } from '../../api/calendar'
import { formatDayOfWeek } from '../../format'
import { useWords } from '../../words/useLanguage'
import { ActivityCard } from './ActivityCard'
import styles from './calendar.module.css'
import { calendarPageWords } from './calendarPageWords'
import { EventCard } from './EventCard'
import { matchingOf } from './match'
import { PlannedCard } from './PlannedCard'
import { sharedCalendarWords } from './sharedCalendarWords'
import { BreaksARule, Summary } from './Summary'

/** Where the Today block is on the page, for the list's link to it. */
const TODAY = 'today'

/**
 * A week as a list, on a phone (spec 4.1, decision D18): the rule it breaks if
 * it breaks one, today, the seven days one under the other, and what the week
 * adds up to last. The athlete decided on 2026-12-22 that today comes first.
 *
 * A week that does not hold today has no block of today. Which day is today,
 * past or to come is the server's to say (`when`): nothing here compares dates.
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
  const words = useWords(calendarPageWords)
  const shared = useWords(sharedCalendarWords)
  // The answer's pairs, missed and unplanned, where each card finds its own.
  const matching = matchingOf(calendar)
  const today = week.days.find((one) => one.when === 'today')
  const generated = week.planned !== null
  return (
    <div className={styles.list}>
      <BreaksARule week={week} />
      {today !== undefined && (
        <section
          id={TODAY}
          aria-labelledby={`${TODAY}-heading`}
          className={styles.todayBlock}
        >
          <h3 id={`${TODAY}-heading`} className={styles.todayHeading}>
            {shared.today}{' '}
            <span className={styles.todayDate}>
              {formatDayOfWeek(today.day)}
            </span>
          </h3>
          <DayHolds
            one={today}
            generated={generated}
            matching={matching}
            timeZone={calendar.timezone}
          />
        </section>
      )}
      <ol className={styles.days}>
        {week.days.map((one) => {
          const isToday = one.when === 'today'
          return (
            <li
              key={one.day}
              data-day={one.day}
              aria-current={isToday ? 'date' : undefined}
              className={styles.listed}
            >
              <div className={styles.date}>
                <h3 className={styles.weekday}>{formatDayOfWeek(one.day)}</h3>
                {isToday && (
                  <span className={styles.today}>{shared.today}</span>
                )}
              </div>
              {isToday ? (
                <p className={styles.none}>
                  {/* A plain link: the address keeps the day it names. */}
                  <a href={`#${TODAY}`}>{words.shownAbove}</a>
                </p>
              ) : (
                <DayHolds
                  one={one}
                  generated={generated}
                  matching={matching}
                  timeZone={calendar.timezone}
                />
              )}
            </li>
          )
        })}
      </ol>
      <Summary week={week} ruleAbove />
    </div>
  )
}

/**
 * What a day holds: its events (step B2 of stage 5), then what was planned,
 * then what was done (spec 4.1).
 *
 * Only a day that is over says that it had no activity. Today and a day to
 * come say "Nothing planned" when their week was generated and holds nothing
 * for them. In a week nobody generated nothing is known to be planned, so a
 * day to come is only its date, and today says that it holds nothing yet
 * (the athlete's decision of 2026-12-22).
 */
function DayHolds({
  one: { when, events, planned, activities },
  generated,
  matching,
  timeZone,
}: {
  one: CalendarDay
  /** Whether a plan generated the day's week. */
  generated: boolean
  matching: ReturnType<typeof matchingOf>
  timeZone: string | null
}) {
  const words = useWords(calendarPageWords)
  const shared = useWords(sharedCalendarWords)
  const nothingAhead = events.length === 0 && planned.length === 0
  return (
    <>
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
      {when !== 'past' && generated && nothingAhead && (
        <p className={styles.none}>{words.nothingPlanned}</p>
      )}
      {activities.length > 0 && (
        <ul className={styles.cards}>
          {activities.map((activity) => (
            <ActivityCard
              key={activity.id}
              activity={activity}
              match={matching.byActivity.get(activity.id)}
              unplanned={matching.unplanned.has(activity.id)}
              timeZone={timeZone}
              compact={false}
            />
          ))}
        </ul>
      )}
      {when === 'past' && activities.length === 0 && (
        <p className={styles.none}>{shared.noActivity}</p>
      )}
      {when === 'today' &&
        !generated &&
        nothingAhead &&
        activities.length === 0 && (
          <p className={styles.none}>{words.nothingYet}</p>
        )}
    </>
  )
}
