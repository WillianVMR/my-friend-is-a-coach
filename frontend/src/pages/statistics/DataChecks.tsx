import { useId, useState } from 'react'
import { useWords } from '../../words/useLanguage'
import { checksWords } from './checksWords'
import { DailyCheckSection } from './DailyCheckSection'
import { GradeAdjustedPaceCheckSection } from './GradeAdjustedPaceCheckSection'
import { HeartRateCheckSection } from './HeartRateCheckSection'
import { RidesCheckSection } from './RidesCheckSection'
import { RunsAndSwimsCheckSection } from './RunsAndSwimsCheckSection'
import styles from './statistics.module.css'

/**
 * The five data checks, in one disclosure at the end of the screen (spec 4.3).
 *
 * They are drawn, and so ask for their answers, only once it is first opened:
 * one of them has the backend ask Intervals.icu. From then on they stay, also
 * while it is closed, so closing it loses nothing.
 */
export function DataChecks() {
  const words = useWords(checksWords)
  const headingId = useId()
  const [opened, setOpened] = useState(false)

  return (
    <section aria-labelledby={headingId} className={styles.section}>
      <h2 id={headingId} className={styles.heading}>
        {words.heading}
      </h2>
      <p className={styles.checksLede}>{words.lede}</p>
      <details
        className={styles.checks}
        onToggle={(event) => {
          if (event.currentTarget.open) setOpened(true)
        }}
      >
        <summary>{words.fiveChecks}</summary>
        {opened && (
          <>
            <DailyCheckSection />
            <RidesCheckSection />
            <RunsAndSwimsCheckSection />
            <GradeAdjustedPaceCheckSection />
            <HeartRateCheckSection />
          </>
        )}
      </details>
    </section>
  )
}
