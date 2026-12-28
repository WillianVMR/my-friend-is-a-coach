import { useId } from 'react'
import { sectionName, type SectionId } from './sections'
import styles from './settings.module.css'

/**
 * Where the published workouts go from Intervals.icu, and the setup to do
 * once (spec 14.5): the checklist, as text. Decided by the athlete on
 * 2026-12-04 (step 13 of stage 2): the four steps, a link to the thresholds
 * for the FTP, and no ticks stored. The words are a ruling of step 13.
 *
 * It asks the server nothing, and leads to no other site.
 */
export function DestinationsSection() {
  const headingId = useId()

  return (
    <section
      id={'destinations' satisfies SectionId}
      aria-labelledby={headingId}
      className={styles.section}
    >
      <h2 id={headingId} className={styles.heading} tabIndex={-1}>
        {sectionName('destinations')}
      </h2>
      <p className={styles.lede}>
        Workouts go to Intervals.icu alone. Zwift, the watch and Google Calendar
        get them from there, once this is set up:
      </p>
      <ol aria-label="The setup" className={styles.setup}>
        <li>
          Connect Garmin Connect and Zwift to Intervals.icu directly, not
          through Strava.
        </li>
        <li>
          In Intervals.icu, turn on “Upload planned workouts” and set its
          filter.
        </li>
        <li>
          Subscribe Google Calendar to the export address of your Intervals.icu
          calendar: in Intervals.icu, Calendar, then Options, then Export
          Calendar.
        </li>
        <li>
          Make the FTP the same in Zwift, in Intervals.icu and here, under{' '}
          <a href={`#${'thresholds' satisfies SectionId}`}>Thresholds</a>: Zwift
          applies its own FTP to the percentages it is sent.
        </li>
      </ol>
    </section>
  )
}
