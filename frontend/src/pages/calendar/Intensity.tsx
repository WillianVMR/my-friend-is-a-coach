import { useId } from 'react'
import type { PlannedIntensity, PlannedZone } from '../../api/calendar'
import type { Zone, ZoneVerdict } from '../../api/types'
import { formatShare } from '../../format'
import styles from './calendar.module.css'

const ZONE_NAMES: Record<Zone, string> = {
  low: 'Low',
  moderate: 'Moderate',
  high: 'High',
}

/**
 * A generated week's planned time in the three zones, as shares, each beside
 * the target, least and most of the week's phase in the methodology file the
 * plan was made with, and whether it is within or under its least or over its
 * most (spec 4.1, step 12). In words, no chart, at both widths.
 *
 * Every number and the verdict are the server's: it judges a zone by W-DIST's
 * rule, the short week's tolerance included, and says which bound a zone
 * misses. When the file has changed or is gone the shares come alone, with the
 * server's sentence why.
 *
 * `name` heads it: "Planned intensity" on the Calendar, a side of a change in
 * Planning's impact panel (step 12 of stage 3).
 */
export function Intensity({
  intensity,
  name = 'Planned intensity',
}: {
  intensity: PlannedIntensity
  name?: string
}) {
  const id = useId()
  return (
    <div role="group" aria-labelledby={id} className={styles.intensity}>
      <p id={id} className={styles.sideName}>
        {name}
      </p>
      <ul className={styles.zones}>
        {intensity.zones.map((zone) => (
          <ZoneLine key={zone.zone} zone={zone} />
        ))}
      </ul>
      {intensity.no_target !== null && (
        <p className={styles.noTarget}>{intensity.no_target.sentence}</p>
      )}
    </div>
  )
}

function ZoneLine({ zone }: { zone: PlannedZone }) {
  const { target, min, max, verdict } = zone
  return (
    <li className={styles.zone}>
      <span>
        {ZONE_NAMES[zone.zone]}{' '}
        <strong className={styles.zoneShare}>{formatShare(zone.share)}</strong>
      </span>
      {target !== null && min !== null && max !== null && verdict !== null && (
        <>
          <span className={styles.unseen}>, </span>
          <span className={styles.zoneAim}>
            {`aim ${formatShare(target)}, ${formatShare(min)} to ${formatShare(max)}, `}
            <span className={verdict === 'within' ? undefined : styles.outside}>
              {VERDICT_WORDS[verdict]}
            </span>
          </span>
        </>
      )}
    </li>
  )
}

/**
 * The server's verdict in the screen's words. The verdict is the server's
 * alone, within or which bound the zone misses by W-DIST's rule; the screen
 * compares no number.
 */
const VERDICT_WORDS: Record<ZoneVerdict, string> = {
  within: 'within',
  below_min: 'under its least',
  above_max: 'over its most',
}
