import { useId, useState, type ReactNode } from 'react'
import {
  useDataCheck,
  usePowerCurveCheck,
  type PowerCurveCheck,
  type RideCheck,
  type RidesCheck,
} from '../../api/stats'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import {
  formatChange,
  formatDay,
  formatDuration,
  formatNumber,
  formatShare,
  formatWatts,
  formatWattsChange,
} from '../../format'
import { useWords } from '../../words/useLanguage'
import { activityNumberWords } from '../calendar/activityPageWords'
import { summaryWords } from '../calendar/summaryWords'
import { outlineWords } from '../planning/outlineWords'
import { checksWords } from './checksWords'
import { paceCurveWords } from './paceCurveWords'
import { powerCurveWords } from './powerCurveWords'
import { recoveryWords } from './recoveryWords'
import { ridesCheckWords } from './ridesCheckWords'
import styles from './statistics.module.css'

/**
 * Our numbers of each ride next to Intervals.icu's (spec 4.3 and 8.8).
 *
 * Normalized power and load are compared from what is stored. The power
 * curve is not: the backend has to ask Intervals.icu for its own, so that
 * part loads, and can fail, by itself.
 *
 * Which ride agrees, and whether enough do, is decided by the backend.
 * Nothing here compares two numbers.
 */
export function RidesCheckSection() {
  const words = useWords(ridesCheckWords)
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
        <Rides check={check.data.rides} />
      )}
      <CurveCheck />
    </section>
  )
}

function Rides({ check }: { check: RidesCheck }) {
  const words = useWords(ridesCheckWords)
  const { load, normalizedPower } = useWords(activityNumberWords)
  const [all, setAll] = useState(false)
  const outside = check.rides.filter(
    (ride) => !ride.load_agrees || !ride.normalized_watts_agrees,
  )

  return (
    <>
      <p className={styles.lede}>
        {words.lede(
          formatShare(check.load_tolerance_share),
          check.load_tolerance_points,
          formatShare(check.load_required_share),
          check.normalized_power_tolerance_watts,
        )}
      </p>
      <p className={styles.note}>{words.whoseFtp}</p>
      {check.rides.length > 0 && (
        <p className={styles.note}>
          {words.onAnotherFtp(check.rides_on_another_ftp)}
        </p>
      )}

      <div role="group" aria-label={words.counts}>
        <dl className={styles.verdicts}>
          <div className={styles.verdict}>
            <dt>{load}</dt>
            <dd>
              {words.ridesAgreeing(check.load.agreeing, check.load.compared)}{' '}
              <Met met={check.load.met} />
            </dd>
          </div>
          <div className={styles.verdict}>
            <dt>{normalizedPower}</dt>
            <dd>
              {words.ridesAgreeing(
                check.normalized_power.agreeing,
                check.normalized_power.compared,
              )}
            </dd>
          </div>
        </dl>
      </div>

      {check.rides.length === 0 ? (
        <p className={styles.empty}>{words.noneYet}</p>
      ) : (
        <>
          {all || outside.length > 0 ? (
            <div className={styles.tableFrame}>
              <RidesTable
                caption={all ? words.all : words.outside}
                rides={all ? check.rides : outside}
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
            {all ? words.showOutside : words.showAll(check.rides.length)}
          </button>
        </>
      )}
    </>
  )
}

/**
 * Rides, newest first as they come.
 *
 * The differences stand before the values they come from: on a phone the
 * table is wider than the screen, and what scrolls out of sight should be the
 * detail, not the finding.
 */
function RidesTable({
  caption,
  rides,
}: {
  caption: string
  rides: RideCheck[]
}) {
  const words = useWords(ridesCheckWords)
  const { loadDifference } = useWords(checksWords)
  const { load, normalizedPower } = useWords(activityNumberWords)
  const { day: dayLabel } = useWords(recoveryWords)
  return (
    <table className={styles.table}>
      <caption>{caption}</caption>
      <thead>
        <tr>
          <th scope="col">{dayLabel}</th>
          <th scope="col" className={styles.name}>
            {words.ride}
          </th>
          <th scope="col">{loadDifference}</th>
          <th scope="col">{words.powerDifference}</th>
          <th scope="col">{load}</th>
          <th scope="col">Intervals.icu</th>
          <th scope="col">{normalizedPower}</th>
          <th scope="col">Intervals.icu</th>
        </tr>
      </thead>
      <tbody>
        {rides.map((ride) => (
          <tr key={ride.intervals_id}>
            <th scope="row">{formatDay(ride.day)}</th>
            <td className={styles.name}>
              <RideLink id={ride.intervals_id} name={ride.name} />
            </td>
            <td>
              <Marked outside={!ride.load_agrees}>
                {formatChange(ride.load_difference)}
              </Marked>
            </td>
            <td>
              <Marked outside={!ride.normalized_watts_agrees}>
                {formatWattsChange(ride.normalized_watts_difference)}
              </Marked>
            </td>
            <td>{formatNumber(ride.load)}</td>
            <td>{ride.intervals_load}</td>
            <td>{formatWatts(ride.normalized_watts)}</td>
            <td>{formatWatts(ride.intervals_normalized_watts)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  )
}

/** The power curve next to Intervals.icu's, which the backend has to ask it for. */
function CurveCheck() {
  const words = useWords(ridesCheckWords)
  const { heading } = useWords(powerCurveWords)
  const check = usePowerCurveCheck()

  return (
    <div className={styles.block}>
      <h4 className={styles.subheading}>{heading}</h4>
      <p className={styles.lede}>{words.curveLede}</p>
      {check.isPending ? (
        <Pending />
      ) : check.isError ? (
        <Problem
          error={check.error}
          retrying={check.isFetching}
          onRetry={() => void check.refetch()}
        />
      ) : (
        <Curve check={check.data} />
      )}
    </div>
  )
}

function Curve({ check }: { check: PowerCurveCheck }) {
  const words = useWords(ridesCheckWords)
  const { ours, difference, within } = useWords(checksWords)
  const { duration: durationLabel } = useWords(paceCurveWords)
  const { day: dayLabel } = useWords(recoveryWords)
  const { yes, no } = useWords(outlineWords)
  const { ofAll } = useWords(summaryWords)
  const tolerance = formatShare(check.tolerance_share)
  // One row for each value that is outside, under the ride it belongs to.
  const outside = check.rides_outside.flatMap((ride) =>
    ride.values
      .filter((value) => !value.agrees)
      .map((value) => ({ ride, value })),
  )

  return (
    <>
      <div role="group" aria-label={words.curveVerdict}>
        <dl className={styles.verdicts}>
          <div className={styles.verdict}>
            <dt>{words.withinAtEveryDuration(tolerance)}</dt>
            <dd>
              <Met met={check.met} />
            </dd>
          </div>
        </dl>
      </div>

      <div className={styles.tableFrame}>
        <table className={styles.table}>
          <caption>{words.curveCaption}</caption>
          <thead>
            <tr>
              <th scope="col">{durationLabel}</th>
              <th scope="col">{ours}</th>
              <th scope="col">Intervals.icu</th>
              <th scope="col">{difference}</th>
              <th scope="col">{within(tolerance)}</th>
              <th scope="col">{words.ridesWithin(tolerance)}</th>
            </tr>
          </thead>
          <tbody>
            {check.durations.map((duration) => (
              <tr key={duration.seconds}>
                <th scope="row">{formatDuration(duration.seconds)}</th>
                {duration.ours === null ||
                duration.intervals === null ||
                duration.difference === null ? (
                  <>
                    <td>{words.nothingToCompare}</td>
                    <td />
                    <td />
                    <td />
                  </>
                ) : (
                  <>
                    <td>{formatWatts(duration.ours)}</td>
                    <td>{formatWatts(duration.intervals)}</td>
                    <td>
                      <Marked outside={duration.agrees === false}>
                        {formatChange(duration.difference)} W
                      </Marked>
                    </td>
                    <td>{duration.agrees ? yes : no}</td>
                  </>
                )}
                <td>
                  {ofAll(duration.rides_agreeing, duration.rides_compared)}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {outside.length === 0 ? (
        <p className={styles.note}>{words.noneOutsideAtAnyDuration}</p>
      ) : (
        <div className={styles.tableFrame}>
          <table className={styles.table}>
            <caption>{words.valuesOutside}</caption>
            <thead>
              <tr>
                <th scope="col">{dayLabel}</th>
                <th scope="col" className={styles.name}>
                  {words.ride}
                </th>
                <th scope="col">{durationLabel}</th>
                <th scope="col">{difference}</th>
                <th scope="col">{ours}</th>
                <th scope="col">Intervals.icu</th>
              </tr>
            </thead>
            <tbody>
              {outside.map(({ ride, value }) => (
                <tr key={`${ride.intervals_id} ${value.seconds}`}>
                  <th scope="row">{formatDay(ride.day)}</th>
                  <td className={styles.name}>
                    <RideLink id={ride.intervals_id} name={ride.name} />
                  </td>
                  <td>{formatDuration(value.seconds)}</td>
                  <td>
                    <Marked outside>{formatChange(value.difference)} W</Marked>
                  </td>
                  <td>{formatWatts(value.ours)}</td>
                  <td>{formatWatts(value.intervals)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      <SetAside rides={check.rides_set_aside} />
    </>
  )
}

/**
 * The rides a stream check flagged a power spike in (spec 7.4).
 *
 * Our curve counts the spike as no power and Intervals.icu keeps it, so the
 * two differ on purpose. Such a ride is counted nowhere above. It is listed
 * here with both sides, and no difference is marked: none is a fault.
 */
function SetAside({ rides }: { rides: PowerCurveCheck['rides_set_aside'] }) {
  const words = useWords(ridesCheckWords)
  const { ours } = useWords(checksWords)
  const { duration: durationLabel } = useWords(paceCurveWords)
  const { day: dayLabel } = useWords(recoveryWords)
  if (rides.length === 0) return null
  return (
    <div className={styles.setAside}>
      <p className={styles.note}>{words.setAside(rides.length)}</p>
      <div className={styles.tableFrame}>
        <table className={styles.table}>
          <caption>{words.setAsideCaption}</caption>
          <thead>
            <tr>
              <th scope="col">{dayLabel}</th>
              <th scope="col" className={styles.name}>
                {words.ride}
              </th>
              <th scope="col">{durationLabel}</th>
              <th scope="col">{ours}</th>
              <th scope="col">Intervals.icu</th>
            </tr>
          </thead>
          <tbody>
            {rides.flatMap((ride) =>
              ride.values.map((value) => (
                <tr key={`${ride.intervals_id} ${value.seconds}`}>
                  <th scope="row">{formatDay(ride.day)}</th>
                  <td className={styles.name}>
                    <RideLink id={ride.intervals_id} name={ride.name} />
                  </td>
                  <td>{formatDuration(value.seconds)}</td>
                  <td>{formatWatts(value.ours)}</td>
                  <td>{formatWatts(value.intervals)}</td>
                </tr>
              )),
            )}
          </tbody>
        </table>
      </div>
    </div>
  )
}

/** The ride by its name, leading to the same ride at Intervals.icu. */
function RideLink({ id, name }: { id: string; name: string | null }) {
  const { untitledRide } = useWords(checksWords)
  return (
    <a
      href={`https://intervals.icu/activities/${encodeURIComponent(id)}`}
      target="_blank"
      rel="noreferrer"
    >
      {name ?? untitledRide}
    </a>
  )
}

/** Said in words and with a mark, never by color alone. */
function Met({ met }: { met: boolean }) {
  const words = useWords(checksWords)
  return (
    <span className={met ? styles.met : styles.notMet}>
      {met ? words.met : words.notMet}
    </span>
  )
}

/** A value, set in bold when it is outside the tolerance. */
export function Marked({
  outside,
  children,
}: {
  outside: boolean
  children: ReactNode
}) {
  return outside ? (
    <strong className={styles.outside}>{children}</strong>
  ) : (
    children
  )
}
