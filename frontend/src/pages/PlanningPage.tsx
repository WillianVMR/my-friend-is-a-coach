import { Fragment, type ReactNode, useCallback, useState } from 'react'
import { Link } from 'react-router'
import { usePlan, usePlanningWeeks } from '../api/plan'
import type { NextWeek, Plan } from '../api/types'
import { useArrival } from '../components/arrival'
import { OnThisPage, type PageSection } from '../components/OnThisPage'
import { Pending } from '../components/Pending'
import { Problem } from '../components/Problem'
import { frameWords } from '../layout/frameWords'
import { useWords } from '../words/useLanguage'
import { GenerateBlock } from './planning/GenerateBlock'
import { MadeFromSection } from './planning/MadeFromSection'
import { OutlineSection } from './planning/OutlineSection'
import { planningPageWords } from './planning/pageWords'
import styles from './planning/planning.module.css'
import { PublishBlock } from './planning/PublishBlock'
import { ReportBlock } from './planning/ReportBlock'
import { namedSection, weekSection } from './planning/sections'
import { WeekSections } from './planning/WeekSection'
import titles from './Screen.module.css'

/**
 * The plan (spec 4.2): this week and next week, each when it was generated
 * (step 12 of stage 3), Publish (step 13 of stage 2), the weekly report (spec
 * 13.3, stage 4 step 7), Generate, and the newest plan's outline and what it
 * was made from; under the title, links to them.
 *
 * Every number, day and sentence is the server's; the screen writes them out
 * and computes none (decisions D1 and D2).
 */
export function PlanningPage() {
  const asked = usePlan()
  const words = useWords(planningPageWords)
  const { planning, settings } = useWords(frameWords)

  return (
    <>
      <h1 className={titles.title}>{planning}</h1>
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
          {words.importFirst}{' '}
          <Link to="/settings#intervals">{words.importOn(settings)}</Link>
        </p>
      ) : (
        <Sections plan={asked.data} next={asked.data.next} />
      )}
    </>
  )
}

/** One place on the page: what is drawn there, and the sections it holds. */
type Part = { key: string; holds: readonly PageSection[]; drawn: ReactNode }

/**
 * The sections, in an order that follows from the weeks (decided by the
 * athlete on 2026-12-22): once a week is generated for this week or the next
 * the page opens on it, with Publish under it; with none, on the weekly
 * report and Generate, which make one. The report stands directly above
 * Generate in both.
 *
 * Nothing is drawn before the weeks have answered, so that no section jumps
 * while the page loads. From then on an order holds until an answer calls for
 * the other. Weeks that cannot be read stand first, with their error. A
 * section keeps its place in React by its key, so that what it holds (a brief
 * being filled, a message) outlives a change of the order.
 */
function Sections({ plan, next }: { plan: Plan; next: NextWeek }) {
  // After a Generate the focus goes to the heading of the week it made, by
  // the Monday the server answered, once that week's section is there.
  const [focus, setFocus] = useState<string | null>(null)
  const onFocused = useCallback(() => setFocus(null), [])

  // With no plan stored no week has been generated: nothing is asked.
  const stored = plan.plan
  const asked = usePlanningWeeks(plan, stored !== null)
  const weeks =
    stored === null || !asked.isSuccess ? [] : asked.data.weeks.map(weekSection)
  const answer =
    stored === null
      ? false
      : asked.isPending
        ? null
        : asked.isError || weeks.length > 0
  const [weeksFirst, setWeeksFirst] = useState(answer)
  if (answer !== null && answer !== weeksFirst) setWeeksFirst(answer)

  const making: Part[] = [
    { key: 'report', holds: [namedSection('report')], drawn: <ReportBlock /> },
    {
      key: 'generate',
      holds: [namedSection('generate')],
      drawn: <GenerateBlock plan={plan} next={next} onGenerated={setFocus} />,
    },
  ]
  const planned: Part[] = [
    {
      key: 'weeks',
      holds: weeks.length > 0 ? weeks : [namedSection('weeks')],
      drawn: (
        <WeekSections
          plan={plan}
          asked={asked}
          focus={focus}
          onFocused={onFocused}
        />
      ),
    },
  ]
  if (stored !== null) {
    planned.push({
      key: 'publish',
      holds: [namedSection('publish')],
      drawn: <PublishBlock />,
    })
  }
  const parts = weeksFirst ? [...planned, ...making] : [...making, ...planned]
  if (stored !== null) {
    parts.push(
      {
        key: 'outline',
        holds: [namedSection('outline')],
        drawn: <OutlineSection plan={stored} />,
      },
      {
        key: 'made-from',
        holds: [namedSection('made-from')],
        drawn: <MadeFromSection plan={stored} />,
      },
    )
  }
  const sections = parts.flatMap((part) => part.holds)
  useArrival(weeksFirst === null ? null : sections.map(({ id }) => id))

  if (weeksFirst === null) return <Pending />
  return (
    <>
      <OnThisPage sections={sections} className={styles.onThisPage} focuses />
      {parts.map(({ key, drawn }) => (
        <Fragment key={key}>{drawn}</Fragment>
      ))}
    </>
  )
}
