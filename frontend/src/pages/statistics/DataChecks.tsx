import { useId, useState } from 'react'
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
  const headingId = useId()
  const [opened, setOpened] = useState(false)

  return (
    <section aria-labelledby={headingId} className={styles.section}>
      <h2 id={headingId} className={styles.heading}>
        Data checks
      </h2>
      <p className={styles.checksLede}>
        Our numbers beside Intervals.icu&apos;s. Opening this asks Intervals.icu
        for its power curve.
      </p>
      <details
        className={styles.checks}
        onToggle={(event) => {
          if (event.currentTarget.open) setOpened(true)
        }}
      >
        <summary>The five checks</summary>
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
