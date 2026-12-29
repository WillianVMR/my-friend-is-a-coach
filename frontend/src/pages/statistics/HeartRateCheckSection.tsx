import { useId, useState } from 'react'
import {
  useDataCheck,
  type HeartRateActivityCheck,
  type HeartRateCheck,
  type HeartRateGroup,
} from '../../api/stats'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import {
  formatChange,
  formatDay,
  formatNumber,
  formatShare,
} from '../../format'
import { frameWords } from '../../layout/frameWords'
import { useWords } from '../../words/useLanguage'
import { activityPageWords } from '../calendar/activityPageWords'
import { weekFigureWords } from '../planning/weekWords'
import { checksWords } from './checksWords'
import { heartRateCheckWords } from './heartRateCheckWords'
import { recoveryWords } from './recoveryWords'
import { Marked } from './RidesCheckSection'
import styles from './statistics.module.css'
import { volumeWords } from './volumeWords'

/**
 * Our heart-rate load of each activity next to Intervals.icu's (spec 8.5 and
 * 8.8).
 *
 * Reported only, like the runs and swims: there is no verdict on the whole.
 * Which activity agrees is decided by the backend; nothing here compares two
 * numbers. Nothing is compared until the athlete chose a weighting, and the
 * weighting itself is never shown here.
 */
export function HeartRateCheckSection() {
  const words = useWords(heartRateCheckWords)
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
        <HeartRate check={check.data.heart_rate} />
      )}
    </section>
  )
}

function HeartRate({ check }: { check: HeartRateCheck }) {
  const words = useWords(heartRateCheckWords)
  const shared = useWords(checksWords)
  const { settings } = useWords(frameWords)
  const [all, setAll] = useState(false)
  const outside = check.activities.filter((one) => !one.load_agrees)
  const share = formatShare(check.load_tolerance_share)
  const points = check.load_tolerance_points
  /** The groups counted, in the order they are read, and what one with none says. */
  const groups = [
    {
      key: 'rides_with_power',
      label: words.ridesWithPower,
      none: words.noRideWithPowerCompared,
    },
    {
      key: 'outdoor_rides',
      label: words.outdoorRides,
      none: words.noOutdoorRideCompared,
    },
    { key: 'runs', label: shared.runs, none: shared.noRunCompared },
    { key: 'swims', label: shared.swims, none: shared.noSwimCompared },
    {
      key: 'others',
      label: words.otherActivities,
      none: words.noOtherActivityCompared,
    },
  ] as const

  return (
    <>
      <p className={styles.lede}>{words.lede(share, points)}</p>
      {!check.weighting_set ? (
        <p className={styles.empty}>{words.noWeighting(settings)}</p>
      ) : (
        <>
          {check.activities.length > 0 && (
            <p className={styles.note}>
              {words.onOtherHeartRates(check.on_other_heart_rates)}
            </p>
          )}

          <div role="group" aria-label={words.counts}>
            <dl className={styles.verdicts}>
              {groups.map(({ key, label, none }) => (
                <div key={key} className={styles.verdict}>
                  <dt>{label}</dt>
                  <dd>
                    {check[key].compared === 0
                      ? none
                      : shared.loadsAgreeing(
                          check[key].agreeing,
                          check[key].compared,
                          share,
                          points,
                        )}
                  </dd>
                </div>
              ))}
            </dl>
          </div>

          {check.activities.length === 0 ? (
            <p className={styles.empty}>{words.noneYet}</p>
          ) : (
            <>
              {all || outside.length > 0 ? (
                <div className={styles.tableFrame}>
                  <HeartRateTable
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
                {all
                  ? words.showOutside
                  : words.showAll(check.activities.length)}
              </button>
            </>
          )}
        </>
      )}
    </>
  )
}

/**
 * Activities, newest first as they come. The difference stands right after
 * the activity, set in bold when the server says it is outside the
 * tolerance, and the kind comes last, as on the other tables: on a phone what
 * scrolls out of sight should be the detail, not the finding.
 */
function HeartRateTable({
  caption,
  activities,
}: {
  caption: string
  activities: HeartRateActivityCheck[]
}) {
  const words = useWords(heartRateCheckWords)
  const shared = useWords(checksWords)
  const { load, run, swim } = useWords(volumeWords)
  const { activity } = useWords(activityPageWords)
  const { kind } = useWords(weekFigureWords)
  const { day: dayLabel } = useWords(recoveryWords)
  /** How each group is called, and what stands in for a name the device did not give. */
  const groups: Record<HeartRateGroup, { name: string; untitled: string }> = {
    ride_with_power: {
      name: words.rideWithPower,
      untitled: shared.untitledRide,
    },
    outdoor_ride: { name: words.outdoorRide, untitled: shared.untitledRide },
    run: { name: run, untitled: shared.untitledRun },
    swim: { name: swim, untitled: shared.untitledSwim },
    other: { name: words.other, untitled: shared.untitledActivity },
  }
  return (
    <table className={styles.table}>
      <caption>{caption}</caption>
      <thead>
        <tr>
          <th scope="col">{dayLabel}</th>
          <th scope="col" className={styles.name}>
            {activity}
          </th>
          <th scope="col">{shared.loadDifference}</th>
          <th scope="col">{load}</th>
          <th scope="col">{words.intervalsFromHeartRate}</th>
          <th scope="col">{kind}</th>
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
                {one.name ?? groups[one.group].untitled}
              </a>
            </td>
            <td>
              <Marked outside={!one.load_agrees}>
                {formatChange(one.load_difference)}
              </Marked>
            </td>
            <td>{formatNumber(one.load)}</td>
            <td>{formatNumber(one.intervals_hr_load)}</td>
            <td>{groups[one.group].name}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}
