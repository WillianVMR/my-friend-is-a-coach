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
  countOf,
  formatChange,
  formatDay,
  formatDuration,
  formatNumber,
  formatShare,
  formatWatts,
  formatWattsChange,
} from '../../format'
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
  const headingId = useId()
  const check = useDataCheck()

  return (
    <section aria-labelledby={headingId} className={styles.check}>
      <h3 id={headingId} className={styles.checkHeading}>
        Data check: rides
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
  const [all, setAll] = useState(false)
  const outside = check.rides.filter(
    (ride) => !ride.load_agrees || !ride.normalized_watts_agrees,
  )

  return (
    <>
      <p className={styles.lede}>
        Load agrees within {formatShare(check.load_tolerance_share)} or{' '}
        {check.load_tolerance_points} points of Intervals.icu&apos;s, whichever
        is more, and {formatShare(check.load_required_share)} of the rides have
        to agree. Normalized power agrees within{' '}
        {check.normalized_power_tolerance_watts} W, with ours rounded to whole
        watts as theirs is; it is counted, and nothing is asked of it.
      </p>
      <p className={styles.note}>
        Each load here is worked out with the FTP Intervals.icu used, so that
        what is compared is the formula.
      </p>
      {check.rides.length > 0 && (
        <p className={styles.note}>
          {onAnotherFtp(check.rides_on_another_ftp)}
        </p>
      )}

      <div role="group" aria-label="Rides that agree with Intervals.icu">
        <dl className={styles.verdicts}>
          <div className={styles.verdict}>
            <dt>Load</dt>
            <dd>
              {check.load.agreeing} of {check.load.compared} rides{' '}
              <Met met={check.load.met} />
            </dd>
          </div>
          <div className={styles.verdict}>
            <dt>Normalized power</dt>
            <dd>
              {check.normalized_power.agreeing} of{' '}
              {check.normalized_power.compared} rides
            </dd>
          </div>
        </dl>
      </div>

      {check.rides.length === 0 ? (
        <p className={styles.empty}>No ride to compare yet.</p>
      ) : (
        <>
          {all || outside.length > 0 ? (
            <div className={styles.tableFrame}>
              <RidesTable
                caption={
                  all ? 'All rides compared' : 'Rides outside the tolerance'
                }
                rides={all ? check.rides : outside}
              />
            </div>
          ) : (
            <p className={styles.note}>No ride is outside the tolerance.</p>
          )}
          <button
            type="button"
            className={styles.quiet}
            onClick={() => setAll(!all)}
          >
            {all
              ? 'Show only the rides outside the tolerance'
              : `Show all ${check.rides.length} rides`}
          </button>
        </>
      )}
    </>
  )
}

/**
 * How many of the rides compared have a load on the other screens worked out
 * with an FTP of the athlete's other than Intervals.icu's. The server counts
 * them; it is said, and judged against nothing.
 */
function onAnotherFtp(count: number): string {
  if (count === 0) return 'No ride compared uses another FTP of yours.'
  return `${countOf(count, 'ride compared uses', 'rides compared use')} another FTP of yours on the other screens.`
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
  return (
    <table className={styles.table}>
      <caption>{caption}</caption>
      <thead>
        <tr>
          <th scope="col">Day</th>
          <th scope="col" className={styles.name}>
            Ride
          </th>
          <th scope="col">Load difference</th>
          <th scope="col">Power difference</th>
          <th scope="col">Load</th>
          <th scope="col">Intervals.icu</th>
          <th scope="col">Normalized power</th>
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
  const check = usePowerCurveCheck()

  return (
    <div className={styles.block}>
      <h4 className={styles.subheading}>Power curve</h4>
      <p className={styles.lede}>
        Each side&apos;s best power over all the rides, at the five durations
        the check looks at. Intervals.icu is asked for its own here, so this
        part loads by itself.
      </p>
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
  const tolerance = formatShare(check.tolerance_share)
  // One row for each value that is outside, under the ride it belongs to.
  const outside = check.rides_outside.flatMap((ride) =>
    ride.values
      .filter((value) => !value.agrees)
      .map((value) => ({ ride, value })),
  )

  return (
    <>
      <div role="group" aria-label="Power curve against Intervals.icu">
        <dl className={styles.verdicts}>
          <div className={styles.verdict}>
            <dt>Within {tolerance} at every duration</dt>
            <dd>
              <Met met={check.met} />
            </dd>
          </div>
        </dl>
      </div>

      <div className={styles.tableFrame}>
        <table className={styles.table}>
          <caption>Best power over all rides</caption>
          <thead>
            <tr>
              <th scope="col">Duration</th>
              <th scope="col">Ours</th>
              <th scope="col">Intervals.icu</th>
              <th scope="col">Difference</th>
              <th scope="col">Within {tolerance}</th>
              <th scope="col">Rides within {tolerance}</th>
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
                    <td>Nothing to compare</td>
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
                    <td>{duration.agrees ? 'Yes' : 'No'}</td>
                  </>
                )}
                <td>
                  {duration.rides_agreeing} of {duration.rides_compared}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {outside.length === 0 ? (
        <p className={styles.note}>
          No ride is outside the tolerance at any duration.
        </p>
      ) : (
        <div className={styles.tableFrame}>
          <table className={styles.table}>
            <caption>Values outside the tolerance</caption>
            <thead>
              <tr>
                <th scope="col">Day</th>
                <th scope="col" className={styles.name}>
                  Ride
                </th>
                <th scope="col">Duration</th>
                <th scope="col">Difference</th>
                <th scope="col">Ours</th>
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
  if (rides.length === 0) return null
  const one = rides.length === 1
  return (
    <div className={styles.setAside}>
      <p className={styles.note}>
        {countOf(rides.length, 'ride is', 'rides are')} set aside: part of{' '}
        {one ? 'its' : 'their'} power was flagged. Our curve counts that part as
        no power and Intervals.icu keeps it, so the two differ on purpose.
      </p>
      <div className={styles.tableFrame}>
        <table className={styles.table}>
          <caption>Rides set aside</caption>
          <thead>
            <tr>
              <th scope="col">Day</th>
              <th scope="col" className={styles.name}>
                Ride
              </th>
              <th scope="col">Duration</th>
              <th scope="col">Ours</th>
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
  return (
    <a
      href={`https://intervals.icu/activities/${encodeURIComponent(id)}`}
      target="_blank"
      rel="noreferrer"
    >
      {name ?? 'Untitled ride'}
    </a>
  )
}

/** Said in words and with a mark, never by color alone. */
function Met({ met }: { met: boolean }) {
  return (
    <span className={met ? styles.met : styles.notMet}>
      {met ? 'Met' : 'Not met'}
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
