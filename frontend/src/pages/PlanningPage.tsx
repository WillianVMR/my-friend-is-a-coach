import { useCallback, useState } from 'react'
import { Link } from 'react-router'
import { usePlan } from '../api/plan'
import { Pending } from '../components/Pending'
import { Problem } from '../components/Problem'
import { GenerateBlock } from './planning/GenerateBlock'
import { MadeFromSection } from './planning/MadeFromSection'
import { OutlineSection } from './planning/OutlineSection'
import styles from './planning/planning.module.css'
import { PublishBlock } from './planning/PublishBlock'
import { ReportBlock } from './planning/ReportBlock'
import { WeekSections } from './planning/WeekSection'
import titles from './Screen.module.css'

/**
 * The plan (spec 4.2): the weekly report (spec 13.3, stage 4 step 7),
 * Generate, this week and next week, each when it was generated (step 12 of
 * stage 3), Publish (step 13 of stage 2), and the newest plan's outline and
 * what it was made from.
 *
 * Every number, day and sentence is the server's; the screen writes them out
 * and computes none (decisions D1 and D2).
 */
export function PlanningPage() {
  const asked = usePlan()
  // After a Generate the focus goes to the heading of the week it made, by
  // the Monday the server answered, once that week's section is there.
  const [focus, setFocus] = useState<string | null>(null)
  const onFocused = useCallback(() => setFocus(null), [])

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
          <ReportBlock />
          <GenerateBlock
            plan={asked.data}
            next={asked.data.next}
            onGenerated={(made) => setFocus(made)}
          />
          <WeekSections plan={asked.data} focus={focus} onFocused={onFocused} />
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
