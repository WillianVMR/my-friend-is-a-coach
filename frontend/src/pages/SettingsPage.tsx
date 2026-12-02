import { useId } from 'react'
import titles from './Screen.module.css'
import { useArrival } from './settings/arrival'
import { GoalSection } from './settings/GoalSection'
import { IntervalsSection } from './settings/IntervalsSection'
import { SECTIONS } from './settings/sections'
import styles from './settings/settings.module.css'
import { ThresholdsSection } from './settings/ThresholdsSection'

/**
 * What the application is set up with (spec 4.4). So far that is the
 * connection to Intervals.icu, the athlete's thresholds and their goal;
 * availability and the methodology follow.
 */
export function SettingsPage() {
  const nameId = useId()
  useArrival()
  return (
    <>
      <h1 className={titles.title}>Settings</h1>
      <nav aria-labelledby={nameId} className={styles.onThisPage}>
        <p id={nameId} className={styles.onThisPageName}>
          On this page
        </p>
        <ul>
          {SECTIONS.map((section) => (
            <li key={section.id}>
              <a href={`#${section.id}`}>{section.name}</a>
            </li>
          ))}
        </ul>
      </nav>
      <IntervalsSection />
      <ThresholdsSection />
      <GoalSection />
    </>
  )
}
