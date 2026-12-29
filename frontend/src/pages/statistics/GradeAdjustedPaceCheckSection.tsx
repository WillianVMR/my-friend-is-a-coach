import { useId, useState } from 'react'
import {
  useDataCheck,
  type Count,
  type GradeAdjustedPaceCheck,
  type GradeAdjustedRunCheck,
} from '../../api/stats'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import {
  formatChange,
  formatDay,
  formatFactor,
  formatNumber,
  formatPace,
  formatShare,
} from '../../format'
import { useWords } from '../../words/useLanguage'
import { outlineWords } from '../planning/outlineWords'
import { checksWords } from './checksWords'
import { gradeAdjustedPaceCheckWords } from './gradeAdjustedPaceCheckWords'
import { recoveryWords } from './recoveryWords'
import { Marked } from './RidesCheckSection'
import styles from './statistics.module.css'

/**
 * Our grade-adjusted pace of each run next to Intervals.icu's, and our load
 * from pace on the recorded distance and on the distance with our grade
 * factor next to Intervals.icu's load from pace (spec 8.3 and 8.8).
 *
 * Reported only: the spec asks for no share of them, so there is no verdict
 * on the whole. Which run agrees is decided by the backend; nothing here
 * compares two numbers.
 */
export function GradeAdjustedPaceCheckSection() {
  const words = useWords(gradeAdjustedPaceCheckWords)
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
        <GradeAdjusted check={check.data.grade_adjusted_pace} />
      )}
    </section>
  )
}

/** Whether the server judged any of a run's numbers outside its tolerance. */
const isOutside = (run: GradeAdjustedRunCheck) =>
  run.pace_agrees === false ||
  run.load_on_recorded_distance_agrees === false ||
  run.load_on_graded_distance_agrees === false

function GradeAdjusted({ check }: { check: GradeAdjustedPaceCheck }) {
  const words = useWords(gradeAdjustedPaceCheckWords)
  const { loadsAgreeing } = useWords(checksWords)
  const [all, setAll] = useState(false)
  const outside = check.runs.filter(isOutside)
  const paceShare = formatShare(check.pace_tolerance_share)
  const loadShare = formatShare(check.load_tolerance_share)
  const points = check.load_tolerance_points
  const loads = ({ agreeing, compared }: Count) =>
    compared === 0
      ? words.noLoadCompared
      : loadsAgreeing(agreeing, compared, loadShare, points)

  return (
    <>
      <p className={styles.lede}>{words.lede(paceShare, loadShare, points)}</p>

      <div role="group" aria-label={words.counts}>
        <dl className={styles.verdicts}>
          <div className={styles.verdict}>
            <dt>{words.paces}</dt>
            <dd>
              {check.paces.compared === 0
                ? words.noPaceCompared
                : words.pacesAgreeing(
                    check.paces.agreeing,
                    check.paces.compared,
                    paceShare,
                  )}
            </dd>
          </div>
          <div className={styles.verdict}>
            <dt>{words.loadsOnRecordedDistance}</dt>
            <dd>{loads(check.loads_on_recorded_distance)}</dd>
          </div>
          <div className={styles.verdict}>
            <dt>{words.loadsOnGradedDistance}</dt>
            <dd>{loads(check.loads_on_graded_distance)}</dd>
          </div>
        </dl>
      </div>

      {check.runs.length === 0 ? (
        <p className={styles.empty}>{words.noneYet}</p>
      ) : (
        <>
          {all || outside.length > 0 ? (
            <div className={styles.tableFrame}>
              <RunsTable
                caption={all ? words.all : words.outside}
                share={paceShare}
                runs={all ? check.runs : outside}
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
            {all ? words.showOutside : words.showAll(check.runs.length)}
          </button>
        </>
      )}
    </>
  )
}

/** A load, marked when the server says it is outside, or none. */
function Load({
  value,
  agrees,
}: {
  value: number | null
  agrees: boolean | null
}) {
  const { noLoad } = useWords(gradeAdjustedPaceCheckWords)
  if (value === null) return noLoad
  return <Marked outside={agrees === false}>{formatNumber(value)}</Marked>
}

/**
 * Runs, newest first as they come. The pace difference and the server's
 * verdict on it stand right after the run, the loads last: on a phone what
 * scrolls out of sight should be the detail, not the finding.
 */
function RunsTable({
  caption,
  share,
  runs,
}: {
  caption: string
  /** How far apart two paces that agree may be, already formatted. */
  share: string
  runs: GradeAdjustedRunCheck[]
}) {
  const words = useWords(gradeAdjustedPaceCheckWords)
  const { ours, within, untitledRun } = useWords(checksWords)
  const { yes, no } = useWords(outlineWords)
  const { day: dayLabel } = useWords(recoveryWords)
  /** A pace per kilometre, or none. */
  const pace = (seconds: number | null) =>
    seconds === null ? words.noPace : `${formatPace(seconds)}/km`
  return (
    <table className={styles.table}>
      <caption>{caption}</caption>
      <thead>
        <tr>
          <th scope="col">{dayLabel}</th>
          <th scope="col" className={styles.name}>
            {words.run}
          </th>
          <th scope="col">{words.paceDifference}</th>
          <th scope="col">{within(share)}</th>
          <th scope="col">{words.gradeFactor}</th>
          <th scope="col">{ours}</th>
          <th scope="col">Intervals.icu</th>
          <th scope="col">{words.intervalsLoad}</th>
          <th scope="col">{words.loadOnRecordedDistance}</th>
          <th scope="col">{words.loadOnGradedDistance}</th>
        </tr>
      </thead>
      <tbody>
        {runs.map((run) => (
          <tr key={run.intervals_id}>
            <th scope="row">{formatDay(run.day)}</th>
            <td className={styles.name}>
              <a
                href={`https://intervals.icu/activities/${encodeURIComponent(run.intervals_id)}`}
                target="_blank"
                rel="noreferrer"
              >
                {run.name ?? untitledRun}
              </a>
            </td>
            <td>
              {run.pace_difference === null ? (
                words.noDifference
              ) : (
                <Marked outside={run.pace_agrees === false}>
                  {formatChange(run.pace_difference)} s/km
                </Marked>
              )}
            </td>
            <td>
              {run.pace_agrees === null
                ? words.noVerdict
                : run.pace_agrees
                  ? yes
                  : no}
            </td>
            <td>{formatFactor(run.grade_factor)}</td>
            <td>{pace(run.grade_adjusted_pace)}</td>
            <td>{pace(run.intervals_grade_adjusted_pace)}</td>
            <td>
              {run.intervals_pace_load === null
                ? words.noLoad
                : formatNumber(run.intervals_pace_load)}
            </td>
            <td>
              <Load
                value={run.load_on_recorded_distance}
                agrees={run.load_on_recorded_distance_agrees}
              />
            </td>
            <td>
              <Load
                value={run.load_on_graded_distance}
                agrees={run.load_on_graded_distance_agrees}
              />
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
