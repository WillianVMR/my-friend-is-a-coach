import { useId } from 'react'
import { useWords } from '../../words/useLanguage'
import { destinationsWords } from './destinationsWords'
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
  const words = useWords(destinationsWords)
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
      <p className={styles.lede}>{words.lede}</p>
      <ol aria-label={words.setup} className={styles.setup}>
        <li>{words.connect}</li>
        <li>{words.turnOn}</li>
        <li>{words.subscribe}</li>
        <li>
          {words.sameFtp(
            <a href={`#${'thresholds' satisfies SectionId}`}>
              {sectionName('thresholds')}
            </a>,
          )}
        </li>
      </ol>
    </section>
  )
}
