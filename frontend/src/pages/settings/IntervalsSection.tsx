import { useId, useState } from 'react'
import { useSyncStatus } from '../../api/sync'
import type { SyncStatus } from '../../api/types'
import { Figures } from '../../components/Figures'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { countOf, formatDateTime, formatDay, formatDays } from '../../format'
import { ApiKey } from './ApiKey'
import { GarminDoor } from './GarminDoor'
import { ImportHistory } from './ImportHistory'
import { MissingDays } from './MissingDays'
import { sectionName, type SectionId } from './sections'
import styles from './settings.module.css'
import { SyncNow } from './SyncNow'
import { waits } from './waits'

/**
 * The connection to Intervals.icu: whether there is one, when data last came
 * in and what is still to do (spec 4.4, 7.2 and 7.4).
 */
export function IntervalsSection() {
  const headingId = useId()
  const status = useSyncStatus()

  return (
    <section
      id={'intervals' satisfies SectionId}
      aria-labelledby={headingId}
      className={styles.section}
    >
      <h2 id={headingId} className={styles.heading} tabIndex={-1}>
        {sectionName('intervals')}
      </h2>
      <p className={styles.lede}>
        Where your training comes from. A sync asks about every day since two
        weeks before the last one, fetches the recordings of what is new and
        works out the numbers.
      </p>
      {status.isPending ? (
        <Pending />
      ) : status.isError ? (
        <Problem
          error={status.error}
          retrying={status.isFetching}
          onRetry={() => void status.refetch()}
        />
      ) : (
        <Connection status={status.data} />
      )}
    </section>
  )
}

function Connection({ status }: { status: SyncStatus }) {
  const found = status.last_result
  const stubs = status.strava_stubs
  const emptied = status.garmin_stubs
  // Only one of the two runs at a time: each button is held while the other runs.
  const [syncing, setSyncing] = useState(false)
  const [importing, setImporting] = useState(false)

  return (
    <>
      <Figures
        label="Connection"
        figures={[
          {
            name: 'Connection',
            value: status.configured ? 'Connected' : 'Not connected',
          },
          {
            name: 'Last sync',
            value: status.last_succeeded_at
              ? formatDateTime(status.last_succeeded_at)
              : 'Never',
          },
          {
            name: 'History imported',
            value: status.last_backfill
              ? formatDateTime(status.last_backfill.at)
              : 'Never',
          },
          {
            name: 'Daily series',
            value: countOf(status.daily_load_days, 'day', 'days'),
          },
        ]}
      />

      <ApiKey />

      {status.configured &&
        status.last_succeeded_at === null &&
        status.last_backfill === null && (
          <p className={styles.warning}>
            Nothing has come in yet. Start with Import history below: a sync
            asks only about the last two weeks.
          </p>
        )}

      {status.refused !== null && (
        // Said instead of the warning of a failed attempt, which would repeat
        // the same sentence.
        <p className={styles.warning}>
          The last sync was refused
          {status.last_failed_at
            ? ` on ${formatDateTime(status.last_failed_at)}`
            : ''}
          : {status.last_error} It asked about{' '}
          {formatDays(status.refused.oldest, status.refused.newest)}.{' '}
          <MissingDays deletions={status.refused} /> While they are missing,
          every sync is refused and brings nothing in. Start Import history
          below: it asks before it accepts that they are gone.
        </p>
      )}

      {stubs && (
        <p className={styles.warning}>
          Intervals.icu holds activities that came through Strava, which cannot
          be read: {stubs.last_sync} in the last sync, {stubs.last_backfill} in
          the last history import. Connect Garmin and Zwift to Intervals.icu
          directly.
        </p>
      )}

      {emptied && (
        <p className={styles.warning}>
          Intervals.icu no longer passes on some of your Garmin activities:{' '}
          {emptied.last_sync} in the last sync, {emptied.last_backfill} in the
          last history import. What is already stored here stays.
        </p>
      )}

      {status.last_error !== null && status.refused === null && (
        <p className={styles.warning}>
          The last attempt failed
          {status.last_failed_at
            ? ` on ${formatDateTime(status.last_failed_at)}`
            : ''}
          : {status.last_error}
        </p>
      )}

      {found && (
        <div className={styles.block}>
          <Figures
            label="What the last sync found"
            figures={[
              { name: 'New activities', value: `${found.activities_created}` },
              {
                name: 'Changed activities',
                value: `${found.activities_updated}`,
              },
              {
                name: 'Activities no longer there',
                value: `${found.activities_deleted}`,
              },
              {
                name: 'Unchanged activities',
                value: `${found.activities_unchanged}`,
              },
              { name: 'New wellness days', value: `${found.wellness_created}` },
              {
                name: 'Changed wellness days',
                value: `${found.wellness_updated}`,
              },
              {
                name: 'Unchanged wellness days',
                value: `${found.wellness_unchanged}`,
              },
            ]}
          />
        </div>
      )}

      <ul className={styles.notes}>
        {status.streams_pending === 0 &&
        status.laps_pending === 0 &&
        status.model_pending === 0 ? (
          <li>Nothing is waiting to be fetched or worked out.</li>
        ) : (
          <>
            {status.streams_pending > 0 && (
              <li>{waits(status.streams_pending, 'streams')}</li>
            )}
            {status.laps_pending > 0 && (
              <li>{waits(status.laps_pending, 'laps')}</li>
            )}
            {status.model_pending > 0 && (
              <li>{waits(status.model_pending, 'numbers')}</li>
            )}
          </>
        )}
        {status.streams_failed > 0 && (
          <li>
            Intervals.icu refused the streams of{' '}
            {countOf(status.streams_failed, 'activity', 'activities')}.
          </li>
        )}
        {status.laps_failed > 0 && (
          <li>
            Intervals.icu refused the laps of{' '}
            {countOf(status.laps_failed, 'pool swim', 'pool swims')}.
          </li>
        )}
        {status.duplicates > 0 && (
          <li>
            {status.duplicates === 1
              ? '1 activity is set aside as a copy of another.'
              : `${status.duplicates} activities are set aside as copies of another.`}
          </li>
        )}
        {found?.oldest && (
          <li>
            The last sync asked about the days since {formatDay(found.oldest)}.
          </li>
        )}
        {status.last_backfill && (
          <li>
            The last history import asked about the days since{' '}
            {formatDay(status.last_backfill.oldest)}.
          </li>
        )}
      </ul>

      <SyncNow
        connected={status.configured}
        held={importing}
        onBusy={setSyncing}
      />
      {status.configured && (
        <ImportHistory held={syncing} onBusy={setImporting} />
      )}
      {status.garmin !== null && <GarminDoor door={status.garmin} />}
    </>
  )
}
