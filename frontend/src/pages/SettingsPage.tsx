import titles from './Screen.module.css'
import { IntervalsSection } from './settings/IntervalsSection'

/**
 * What the application is set up with (spec 4.4). In stage 1 that is the
 * connection to Intervals.icu; profile, goals and availability follow.
 */
export function SettingsPage() {
  return (
    <>
      <h1 className={titles.title}>Settings</h1>
      <IntervalsSection />
    </>
  )
}
