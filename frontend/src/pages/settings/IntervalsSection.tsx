import { useId, useState } from 'react'
import { useSyncStatus } from '../../api/sync'
import type { SyncStatus } from '../../api/types'
import { Figures } from '../../components/Figures'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { formatDateTime } from '../../format'
import { useWords } from '../../words/useLanguage'
import { ApiKey } from './ApiKey'
import { GarminDoor } from './GarminDoor'
import { ImportHistory } from './ImportHistory'
import { intervalsWords } from './intervalsWords'
import { MissingDays } from './MissingDays'
import { sectionName, type SectionId } from './sections'
import styles from './settings.module.css'
import { SyncNow } from './SyncNow'
import { whatWaits } from './waits'

/**
 * The connection to Intervals.icu: whether there is one, when data last came
 * in and what is still to do (spec 4.4, 7.2 and 7.4).
 */
export function IntervalsSection() {
  const words = useWords(intervalsWords)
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
      <p className={styles.lede}>{words.lede}</p>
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
  const words = useWords(intervalsWords)
  const found = status.last_result
  const stubs = status.strava_stubs
  const emptied = status.garmin_stubs
  const waiting = whatWaits({
    streams: status.streams_pending,
    laps: status.laps_pending,
    numbers: status.model_pending,
  })
  // Only one of the two runs at a time: each button is held while the other runs.
  const [syncing, setSyncing] = useState(false)
  const [importing, setImporting] = useState(false)

  return (
    <>
      <Figures
        label={words.connection}
        figures={[
          {
            name: words.connection,
            value: status.configured ? words.connected : words.notConnected,
          },
          {
            name: words.lastSync,
            value: status.last_succeeded_at
              ? formatDateTime(status.last_succeeded_at)
              : words.never,
          },
          {
            name: words.historyImported,
            value: status.last_backfill
              ? formatDateTime(status.last_backfill.at)
              : words.never,
          },
          {
            name: words.dailySeries,
            value: words.days(status.daily_load_days),
          },
        ]}
      />

      <ApiKey />

      {status.configured &&
        status.last_succeeded_at === null &&
        status.last_backfill === null && (
          <p className={styles.warning}>{words.nothingYet}</p>
        )}

      {status.refused !== null && (
        // Said instead of the warning of a failed attempt, which would repeat
        // the same sentence.
        <p className={styles.warning}>
          {status.last_failed_at
            ? words.refusedOn(status.last_failed_at, status.last_error ?? '')
            : words.refused(status.last_error ?? '')}{' '}
          {words.askedAbout(status.refused.oldest, status.refused.newest)}{' '}
          <MissingDays deletions={status.refused} />{' '}
          {words.whileMissing(status.refused.gone)}
        </p>
      )}

      {stubs && (
        <p className={styles.warning}>
          {words.fromStrava(stubs.last_sync, stubs.last_backfill)}
        </p>
      )}

      {emptied && (
        <p className={styles.warning}>
          {words.fromGarmin(emptied.last_sync, emptied.last_backfill)}
        </p>
      )}

      {status.last_error !== null && status.refused === null && (
        <p className={styles.warning}>
          {status.last_failed_at
            ? words.failedOn(status.last_failed_at, status.last_error)
            : words.failed(status.last_error)}
        </p>
      )}

      {found && (
        <div className={styles.block}>
          <Figures
            label={words.found}
            figures={[
              {
                name: words.newActivities,
                value: `${found.activities_created}`,
              },
              {
                name: words.changedActivities,
                value: `${found.activities_updated}`,
              },
              {
                name: words.goneActivities,
                value: `${found.activities_deleted}`,
              },
              {
                name: words.unchangedActivities,
                value: `${found.activities_unchanged}`,
              },
              { name: words.newWellness, value: `${found.wellness_created}` },
              {
                name: words.changedWellness,
                value: `${found.wellness_updated}`,
              },
              {
                name: words.unchangedWellness,
                value: `${found.wellness_unchanged}`,
              },
            ]}
          />
        </div>
      )}

      <ul className={styles.notes}>
        {waiting.length === 0 ? (
          <li>{words.nothingWaits}</li>
        ) : (
          waiting.map(({ what, sentence }) => <li key={what}>{sentence}</li>)
        )}
        {status.streams_failed > 0 && (
          <li>{words.streamsRefused(status.streams_failed)}</li>
        )}
        {status.laps_failed > 0 && (
          <li>{words.lapsRefused(status.laps_failed)}</li>
        )}
        {status.duplicates > 0 && <li>{words.copies(status.duplicates)}</li>}
        {found?.oldest && <li>{words.syncSince(found.oldest)}</li>}
        {status.last_backfill && (
          <li>{words.importSince(status.last_backfill.oldest)}</li>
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
