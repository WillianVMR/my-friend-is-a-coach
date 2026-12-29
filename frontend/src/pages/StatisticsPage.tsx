import titles from './Screen.module.css'
import { ComplianceSection } from './statistics/ComplianceSection'
import { DataChecks } from './statistics/DataChecks'
import { FitnessSection } from './statistics/FitnessSection'
import { IntensitySection } from './statistics/IntensitySection'
import { PaceCurveSection } from './statistics/PaceCurveSection'
import { PowerCurveSection } from './statistics/PowerCurveSection'
import { RecoverySection } from './statistics/RecoverySection'
import { ThresholdsSection } from './statistics/ThresholdsSection'
import { VolumeSection } from './statistics/VolumeSection'

/** Long-term trends, with no planning controls (spec 4.3). */
export function StatisticsPage() {
  return (
    <>
      <h1 className={titles.title}>Statistics</h1>
      <ThresholdsSection />
      <FitnessSection />
      <VolumeSection />
      <IntensitySection />
      <ComplianceSection />
      <PowerCurveSection />
      <PaceCurveSection />
      <RecoverySection />
      <DataChecks />
    </>
  )
}
