import { useId } from 'react'
import titles from './Screen.module.css'
import { useArrival } from './settings/arrival'
import { AvailabilitySection } from './settings/AvailabilitySection'
import { CoachSection } from './settings/CoachSection'
import { DestinationsSection } from './settings/DestinationsSection'
import { GoalSection } from './settings/GoalSection'
import { IntervalsSection } from './settings/IntervalsSection'
import { MethodologySection } from './settings/MethodologySection'
import { PreferencesSection } from './settings/PreferencesSection'
import { ProfileSection } from './settings/ProfileSection'
import { SECTIONS } from './settings/sections'
import styles from './settings/settings.module.css'
import { StillMissing } from './settings/StillMissing'
import { ThresholdsSection } from './settings/ThresholdsSection'

/**
 * What the application is set up with (spec 4.4). So far that is the
 * connection to Intervals.icu, the athlete's profile (the sports practiced
 * and the time zone), their thresholds, their goal, when
 * they can train, their preferences for the plan, its methodology, the coach
 * and where the published workouts go from Intervals.icu; and, above them, what is
 * still missing before a week can be generated.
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
      <StillMissing />
      <IntervalsSection />
      <ProfileSection />
      <ThresholdsSection />
      <GoalSection />
      <AvailabilitySection />
      <PreferencesSection />
      <MethodologySection />
      <CoachSection />
      <DestinationsSection />
    </>
  )
}
