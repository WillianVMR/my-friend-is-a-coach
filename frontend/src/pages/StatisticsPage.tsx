import titles from './Screen.module.css'
import { DailyCheckSection } from './statistics/DailyCheckSection'
import { FitnessSection } from './statistics/FitnessSection'
import { PowerCurveSection } from './statistics/PowerCurveSection'
import { RidesCheckSection } from './statistics/RidesCheckSection'
import { RunsAndSwimsCheckSection } from './statistics/RunsAndSwimsCheckSection'

/** Long-term trends, with no planning controls (spec 4.3). */
export function StatisticsPage() {
  return (
    <>
      <h1 className={titles.title}>Statistics</h1>
      <FitnessSection />
      <PowerCurveSection />
      <DailyCheckSection />
      <RidesCheckSection />
      <RunsAndSwimsCheckSection />
    </>
  )
}
