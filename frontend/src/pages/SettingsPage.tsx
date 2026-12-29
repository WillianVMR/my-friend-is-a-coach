import { useArrival } from '../components/arrival'
import { OnThisPage } from '../components/OnThisPage'
import { frameWords } from '../layout/frameWords'
import { offersAChoice } from '../words/offered'
import { useWords } from '../words/useLanguage'
import titles from './Screen.module.css'
import { AvailabilitySection } from './settings/AvailabilitySection'
import { CoachSection } from './settings/CoachSection'
import { DestinationsSection } from './settings/DestinationsSection'
import { FilesSection } from './settings/FilesSection'
import { GoalSection } from './settings/GoalSection'
import { IntervalsSection } from './settings/IntervalsSection'
import { LanguageSection } from './settings/LanguageSection'
import { MethodologySection } from './settings/MethodologySection'
import { PreferencesSection } from './settings/PreferencesSection'
import { ProfileSection } from './settings/ProfileSection'
import {
  BENCHMARK_SERIES,
  namedSection,
  shownSections,
} from './settings/sections'
import styles from './settings/settings.module.css'
import { StillMissing } from './settings/StillMissing'
import { ThresholdsSection } from './settings/ThresholdsSection'

/**
 * What the application is set up with (spec 4.4). So far that is the
 * connection to Intervals.icu, the workouts added from files, the athlete's
 * profile (the sports practiced and the time zone), the language where there is
 * one to choose, their thresholds, their goal, when they can train, their
 * preferences for the plan, its methodology, the coach and where the published
 * workouts go from Intervals.icu; and, above them, what is still missing before
 * a week can be generated.
 */
export function SettingsPage() {
  const sections = shownSections()
  useArrival([...sections, BENCHMARK_SERIES])
  const { settings } = useWords(frameWords)
  return (
    <>
      <h1 className={titles.title}>{settings}</h1>
      <OnThisPage
        sections={sections.map(namedSection)}
        className={styles.onThisPage}
      />
      <StillMissing />
      <IntervalsSection />
      <FilesSection />
      <ProfileSection />
      {offersAChoice() && <LanguageSection />}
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
