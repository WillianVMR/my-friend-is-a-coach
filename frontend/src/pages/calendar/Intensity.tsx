import { useId } from 'react'
import type { PlannedIntensity, PlannedZone } from '../../api/calendar'
import type { Zone } from '../../api/types'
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
 * plan was made with, and whether it is within (spec 4.1, step 12). In words,
 * no chart, at both widths.
 *
 * Every number and the verdict are the server's: it judges a zone by W-DIST's
 * rule, the short week's tolerance included. When the file has changed or is
 * gone the shares come alone, with the server's sentence why.
 */
export function Intensity({ intensity }: { intensity: PlannedIntensity }) {
  const id = useId()
  return (
    <div role="group" aria-labelledby={id} className={styles.intensity}>
      <p id={id} className={styles.sideName}>
        Planned intensity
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
  const { target, min, max, within } = zone
  return (
    <li className={styles.zone}>
      <span>
        {ZONE_NAMES[zone.zone]}{' '}
        <strong className={styles.zoneShare}>{formatShare(zone.share)}</strong>
      </span>
      {target !== null && min !== null && max !== null && within !== null && (
        <>
          <span className={styles.unseen}>, </span>
          <span className={styles.zoneAim}>
            {`aim ${formatShare(target)}, ${formatShare(min)} to ${formatShare(max)}, `}
            <span className={within ? undefined : styles.outside}>
              {verdict(within, zone.share < min)}
            </span>
          </span>
        </>
      )}
    </li>
  )
}

/**
 * The server's verdict in the screen's words. Whether the zone is within is
 * the server's alone. Which way one that is not within misses is read from
 * the server's own least: under W-DIST's rule a share at or between its least
 * and its most is always within, so one that is not lies under its least or
 * over its most.
 */
function verdict(within: boolean, belowLeast: boolean): string {
  if (within) return 'within'
  return belowLeast ? 'under its least' : 'over its most'
}
