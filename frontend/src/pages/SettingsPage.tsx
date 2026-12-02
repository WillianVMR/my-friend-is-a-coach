import titles from './Screen.module.css'
import { GoalSection } from './settings/GoalSection'
import { IntervalsSection } from './settings/IntervalsSection'
import { ThresholdsSection } from './settings/ThresholdsSection'

/**
 * What the application is set up with (spec 4.4). So far that is the
 * connection to Intervals.icu and the athlete's thresholds; goals,
 * availability and the methodology follow.
 */
export function SettingsPage() {
  return (
    <>
      <h1 className={titles.title}>Settings</h1>
      <IntervalsSection />
      <ThresholdsSection />
      <GoalSection />
    </>
  )
}
