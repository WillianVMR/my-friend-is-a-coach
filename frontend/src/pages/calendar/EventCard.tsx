import { Link } from 'react-router'
import type { CalendarEvent } from '../../api/types'
import { useWords } from '../../words/useLanguage'
import styles from './calendar.module.css'
import { cardWords } from './cardWords'
import { sharedCalendarWords } from './sharedCalendarWords'

/**
 * An event on its day (step B2 of stage 5): "Event" and its priority, then
 * its name. An event in force leads to its race day; a past one has none,
 * and is shown without a link. Which is which is the server's `state`.
 *
 * Drawn apart from a planned session and an activity: a solid outline in
 * ink, with the flag of its priority, in the month and in the week alike.
 */
export function EventCard({ event }: { event: CalendarEvent }) {
  const words = useWords(cardWords)
  const shared = useWords(sharedCalendarWords)
  return (
    <li className={styles.event} data-state={event.state}>
      <span className={styles.kind}>
        <span className={styles.eventWord}>{words.event}</span>
        <span>{shared.priority(event.priority)}</span>
      </span>
      {event.state === 'in_force' ? (
        <Link
          className={styles.name}
          to={`/calendar/event/${event.id}`}
          title={event.name}
        >
          {event.name}
        </Link>
      ) : (
        <span className={styles.name} title={event.name}>
          {event.name}
        </span>
      )}
    </li>
  )
}
