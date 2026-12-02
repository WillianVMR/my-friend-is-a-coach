import { Link } from 'react-router'
import type { Deletions } from '../../api/types'
import { formatDay } from '../../format'

/**
 * The sentence that says on which days the missing activities were, each day
 * a link to it on the Calendar. Both days are the server's.
 */
export function MissingDays({ deletions }: { deletions: Deletions }) {
  return deletions.gone === 1 ? (
    <>The one missing is on {dayLink(deletions.first_gone)}.</>
  ) : (
    <>
      The first one missing is on {dayLink(deletions.first_gone)}, the last on{' '}
      {dayLink(deletions.last_gone)}.
    </>
  )
}

function dayLink(day: string) {
  return <Link to={`/calendar?day=${day}`}>{formatDay(day)}</Link>
}
