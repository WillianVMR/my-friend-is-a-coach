import type { TriathlonLegs } from '../../api/types'
import { formatKilometres } from '../../format'
import { useWords } from '../../words/useLanguage'
import { legsLineWords } from './goalSectionWords'
import { legInLineWords } from './goalWords'
import styles from './settings.module.css'

/**
 * A triathlon's legs in words, "swim 1.5 km, ride 40 km, run 10 km", each leg
 * as the server gives it and kept on one line, so that no unit is left alone
 * at the start of the next.
 */
export function Legs({ legs }: { legs: TriathlonLegs }) {
  const words = useWords(legInLineWords)
  const { line } = useWords(legsLineWords)
  const leg = (which: keyof TriathlonLegs) => (
    <span className={styles.formatLeg}>
      {words[which](formatKilometres(legs[which]))}
    </span>
  )
  return line(leg('swim_km'), leg('bike_km'), leg('run_km'))
}
