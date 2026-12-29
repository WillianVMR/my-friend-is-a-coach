import { useId, useState } from 'react'
import {
  useDataCheck,
  type PacedActivityCheck,
  type RunsAndSwimsCheck,
} from '../../api/stats'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import {
  formatChange,
  formatDay,
  formatNumber,
  formatShare,
} from '../../format'
import { useWords } from '../../words/useLanguage'
import { activityPageWords } from '../calendar/activityPageWords'
import { checksWords } from './checksWords'
import { distributionWords } from './distributionWords'
import { recoveryWords } from './recoveryWords'
import { Marked } from './RidesCheckSection'
import { runsAndSwimsCheckWords } from './runsAndSwimsCheckWords'
import styles from './statistics.module.css'
import { volumeWords } from './volumeWords'

/**
 * Our load of each run and swim next to Intervals.icu's load from pace
 * (spec 8.5 and 8.8).
 *
 * Reported only: the spec asks for no share of them, so there is no verdict
 * on the whole. Which activity agrees is decided by the backend; nothing
 * here compares two numbers.
 */
export function RunsAndSwimsCheckSection() {
  const words = useWords(runsAndSwimsCheckWords)
  const headingId = useId()
  const check = useDataCheck()

  return (
    <section aria-labelledby={headingId} className={styles.check}>
      <h3 id={headingId} className={styles.checkHeading}>
        {words.heading}
      </h3>
      {check.isPending ? (
        <Pending />
      ) : check.isError ? (
        <Problem
          error={check.error}
          retrying={check.isFetching}
          onRetry={() => void check.refetch()}
        />
      ) : (
        <RunsAndSwims check={check.data.runs_and_swims} />
      )}
    </section>
  )
}

function RunsAndSwims({ check }: { check: RunsAndSwimsCheck }) {
  const words = useWords(runsAndSwimsCheckWords)
  const shared = useWords(checksWords)
  const [all, setAll] = useState(false)
  const outside = check.activities.filter((one) => !one.load_agrees)
  const share = formatShare(check.load_tolerance_share)
  const points = check.load_tolerance_points

  return (
    <>
      <p className={styles.lede}>{words.lede(share, points)}</p>
      <p className={styles.note}>{words.notTrainingLoad}</p>
      {check.activities.length > 0 && (
        <p className={styles.note}>
          {words.onAnotherThreshold(check.on_another_threshold)}
        </p>
      )}

      <div role="group" aria-label={words.counts}>
        <dl className={styles.verdicts}>
          <div className={styles.verdict}>
            <dt>{shared.runs}</dt>
            <dd>
              {check.runs.compared === 0
                ? shared.noRunCompared
                : shared.loadsAgreeing(
                    check.runs.agreeing,
                    check.runs.compared,
                    share,
                    points,
                  )}
            </dd>
          </div>
          <div className={styles.verdict}>
            <dt>{shared.swims}</dt>
            <dd>
              {check.swims.compared === 0
                ? shared.noSwimCompared
                : shared.loadsAgreeing(
                    check.swims.agreeing,
                    check.swims.compared,
                    share,
                    points,
                  )}
            </dd>
          </div>
        </dl>
      </div>

      {check.activities.length === 0 ? (
        <p className={styles.empty}>{words.noneYet}</p>
      ) : (
        <>
          {all || outside.length > 0 ? (
            <div className={styles.tableFrame}>
              <PacedTable
                caption={all ? words.all : words.outside}
                activities={all ? check.activities : outside}
              />
            </div>
          ) : (
            <p className={styles.note}>{words.noneOutside}</p>
          )}
          <button
            type="button"
            className={styles.quiet}
            onClick={() => setAll(!all)}
          >
            {all ? words.showOutside : words.showAll(check.activities.length)}
          </button>
        </>
      )}
    </>
  )
}

/**
 * Runs and swims, newest first as they come. The difference stands right
 * after the activity, set in bold when the server says it is outside the
 * tolerance, and the sport comes last, as on the rides' table: on a phone
 * what scrolls out of sight should be the detail, not the finding.
 */
function PacedTable({
  caption,
  activities,
}: {
  caption: string
  activities: PacedActivityCheck[]
}) {
  const words = useWords(runsAndSwimsCheckWords)
  const { loadDifference, untitledRun, untitledSwim } = useWords(checksWords)
  const { load, run, swim } = useWords(volumeWords)
  const { activity } = useWords(activityPageWords)
  const { sport } = useWords(distributionWords)
  const { day: dayLabel } = useWords(recoveryWords)
  return (
    <table className={styles.table}>
      <caption>{caption}</caption>
      <thead>
        <tr>
          <th scope="col">{dayLabel}</th>
          <th scope="col" className={styles.name}>
            {activity}
          </th>
          <th scope="col">{loadDifference}</th>
          <th scope="col">{load}</th>
          <th scope="col">{words.intervalsFromPace}</th>
          <th scope="col">{sport}</th>
        </tr>
      </thead>
      <tbody>
        {activities.map((one) => (
          <tr key={one.intervals_id}>
            <th scope="row">{formatDay(one.day)}</th>
            <td className={styles.name}>
              <a
                href={`https://intervals.icu/activities/${encodeURIComponent(one.intervals_id)}`}
                target="_blank"
                rel="noreferrer"
              >
                {one.name ?? (one.sport === 'run' ? untitledRun : untitledSwim)}
              </a>
            </td>
            <td>
              <Marked outside={!one.load_agrees}>
                {formatChange(one.load_difference)}
              </Marked>
            </td>
            <td>{formatNumber(one.load)}</td>
            <td>{formatNumber(one.intervals_pace_load)}</td>
            <td>{one.sport === 'run' ? run : swim}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
