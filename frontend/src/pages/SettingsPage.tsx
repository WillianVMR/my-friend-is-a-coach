import { useArrival } from '../components/arrival'
import { OnThisPage } from '../components/OnThisPage'
import titles from './Screen.module.css'
import { AvailabilitySection } from './settings/AvailabilitySection'
import { CoachSection } from './settings/CoachSection'
import { DestinationsSection } from './settings/DestinationsSection'
import { FilesSection } from './settings/FilesSection'
import { GoalSection } from './settings/GoalSection'
import { IntervalsSection } from './settings/IntervalsSection'
import { MethodologySection } from './settings/MethodologySection'
import { PreferencesSection } from './settings/PreferencesSection'
import { ProfileSection } from './settings/ProfileSection'
import { SECTIONS } from './settings/sections'
import styles from './settings/settings.module.css'
import { StillMissing } from './settings/StillMissing'
import { ThresholdsSection } from './settings/ThresholdsSection'

const IDS = SECTIONS.map((section) => section.id)

/**
 * What the application is set up with (spec 4.4). So far that is the
 * connection to Intervals.icu, the workouts added from files, the athlete's profile (the sports practiced
 * and the time zone), their thresholds, their goal, when
 * they can train, their preferences for the plan, its methodology, the coach
 * and where the published workouts go from Intervals.icu; and, above them, what is
 * still missing before a week can be generated.
 */
export function SettingsPage() {
  useArrival(IDS)
  return (
    <>
      <h1 className={titles.title}>Settings</h1>
      <OnThisPage sections={SECTIONS} className={styles.onThisPage} />
      <StillMissing />
      <IntervalsSection />
      <FilesSection />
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
