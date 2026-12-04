import { useRef } from 'react'
import { Link } from 'react-router'
import { usePlan } from '../api/plan'
import { Pending } from '../components/Pending'
import { Problem } from '../components/Problem'
import { GenerateBlock } from './planning/GenerateBlock'
import { MadeFromSection } from './planning/MadeFromSection'
import { OutlineSection } from './planning/OutlineSection'
import styles from './planning/planning.module.css'
import { PublishBlock } from './planning/PublishBlock'
import { WeekSection } from './planning/WeekSection'
import titles from './Screen.module.css'

/**
 * The plan (spec 4.2): Generate, the week the newest plan generated, Publish
 * (step 13), its outline and what it was made from. It edits nothing before
 * stage 3.
 *
 * Every number, day and sentence is the server's; the screen writes them out
 * and computes none (decisions D1 and D2).
 */
export function PlanningPage() {
  const asked = usePlan()
  // After a Generate the focus goes to the week it made.
  const weekHeading = useRef<HTMLHeadingElement>(null)

  return (
    <>
      <h1 className={titles.title}>Planning</h1>
      {asked.isPending ? (
        <Pending />
      ) : asked.isError ? (
        <Problem
          error={asked.error}
          retrying={asked.isFetching}
          onRetry={() => void asked.refetch()}
        />
      ) : !asked.data.athlete || asked.data.next === null ? (
        <p className={styles.empty}>
          Import the history first: a plan belongs to an athlete, and there is
          none before anything has come in.{' '}
          <Link to="/settings#intervals">Import it on the Settings screen</Link>
        </p>
      ) : (
        <>
          <GenerateBlock
            plan={asked.data}
            next={asked.data.next}
            onGenerated={() => weekHeading.current?.focus()}
          />
          <WeekSection plan={asked.data.plan} heading={weekHeading} />
          {asked.data.plan !== null && (
            <>
              <PublishBlock />
              <OutlineSection plan={asked.data.plan} />
              <MadeFromSection plan={asked.data.plan} />
            </>
          )}
        </>
      )}
    </>
  )
}
