import titles from './Screen.module.css'
import { DailyCheckSection } from './statistics/DailyCheckSection'
import { FitnessSection } from './statistics/FitnessSection'
import { GradeAdjustedPaceCheckSection } from './statistics/GradeAdjustedPaceCheckSection'
import { HeartRateCheckSection } from './statistics/HeartRateCheckSection'
import { PowerCurveSection } from './statistics/PowerCurveSection'
import { RidesCheckSection } from './statistics/RidesCheckSection'
import { RunsAndSwimsCheckSection } from './statistics/RunsAndSwimsCheckSection'
import { ThresholdsSection } from './statistics/ThresholdsSection'

/** Long-term trends, with no planning controls (spec 4.3). */
export function StatisticsPage() {
  return (
    <>
      <h1 className={titles.title}>Statistics</h1>
      <ThresholdsSection />
      <FitnessSection />
      <PowerCurveSection />
      <DailyCheckSection />
      <RidesCheckSection />
      <RunsAndSwimsCheckSection />
      <GradeAdjustedPaceCheckSection />
      <HeartRateCheckSection />
    </>
  )
}
