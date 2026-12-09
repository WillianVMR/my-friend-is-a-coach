import { Fragment } from 'react'
import type { TriathlonLegs } from '../../api/types'
import { legInWords } from './goalWords'
import styles from './settings.module.css'

/**
 * A triathlon's legs in words, "swim 1.5 km, ride 40 km, run 10 km", each leg
 * kept on one line so that no unit is left alone at the start of the next.
 */
export function Legs({ legs }: { legs: TriathlonLegs }) {
  return legInWords(legs).map((leg, index) => (
    <Fragment key={leg}>
      {index === 0 ? '' : ', '}
      <span className={styles.formatLeg}>{leg}</span>
    </Fragment>
  ))
}
