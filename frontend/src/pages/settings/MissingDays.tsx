import { Link } from 'react-router'
import type { Deletions } from '../../api/types'
import { formatDay } from '../../format'
import { useWords } from '../../words/useLanguage'
import { missingWords } from './missingWords'

/**
 * The sentence that says on which days the missing activities were, each day
 * a link to it on the Calendar. Both days are the server's.
 */
export function MissingDays({ deletions }: { deletions: Deletions }) {
  const words = useWords(missingWords)
  return deletions.gone === 1
    ? words.theOneOn(dayLink(deletions.first_gone))
    : words.firstAndLast(
        dayLink(deletions.first_gone),
        dayLink(deletions.last_gone),
      )
}

function dayLink(day: string) {
  return <Link to={`/calendar?day=${day}`}>{formatDay(day)}</Link>
}
