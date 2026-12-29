import { frameWords } from '../layout/frameWords'
import { useWords } from '../words/useLanguage'
import titles from './Screen.module.css'
import { BenchmarksSection } from './statistics/BenchmarksSection'
import { ComplianceSection } from './statistics/ComplianceSection'
import { DataChecks } from './statistics/DataChecks'
import { FitnessSection } from './statistics/FitnessSection'
import { HeatAltitudeSection } from './statistics/HeatAltitudeSection'
import { IntensitySection } from './statistics/IntensitySection'
import { PaceCurveSection } from './statistics/PaceCurveSection'
import { PowerCurveSection } from './statistics/PowerCurveSection'
import { RecoverySection } from './statistics/RecoverySection'
import { ThresholdsSection } from './statistics/ThresholdsSection'
import { VolumeSection } from './statistics/VolumeSection'

/** Long-term trends, with no planning controls (spec 4.3). */
export function StatisticsPage() {
  const { statistics } = useWords(frameWords)
  return (
    <>
      <h1 className={titles.title}>{statistics}</h1>
      <ThresholdsSection />
      <FitnessSection />
      <VolumeSection />
      <IntensitySection />
      <ComplianceSection />
      <BenchmarksSection />
      <PowerCurveSection />
      <PaceCurveSection />
      <RecoverySection />
      <HeatAltitudeSection />
      <DataChecks />
    </>
  )
}
