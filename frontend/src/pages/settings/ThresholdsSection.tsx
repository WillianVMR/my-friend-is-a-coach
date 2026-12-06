import { useQueryClient } from '@tanstack/react-query'
import { useId, useState, type FormEvent } from 'react'
import { explain } from '../../api/explain'
import { askPlanAgain } from '../../api/plan'
import {
  confirmThreshold,
  thresholdProposalsKey,
  thresholdsKey,
  useThresholdProposals,
  useThresholds,
  useThresholdsAtIntervals,
  type BikeThresholdKind,
  type ThresholdKind,
  type ThresholdOf,
  type Thresholds,
  type ThresholdSource,
} from '../../api/thresholds'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { countOf, formatDay, formatHeartRate, formatWatts } from '../../format'
import type { SectionId } from './sections'
import styles from './settings.module.css'
import { RIDES_SHOW_ID, WhatRidesShow } from './WhatRidesShow'

const NAMES: Record<BikeThresholdKind, string> = {
  ftp: 'FTP',
  lthr: 'LTHR',
  max_hr: 'Maximum heart rate',
}

const UNITS: Record<BikeThresholdKind, string> = {
  ftp: 'watts',
  lthr: 'beats per minute',
  max_hr: 'beats per minute',
}

const SOURCES: Record<ThresholdSource, string> = {
  manual: 'typed by hand',
  imported: 'from Intervals.icu',
  estimated: 'from our estimate',
}

function written(kind: BikeThresholdKind, value: number): string {
  return kind === 'ftp' ? formatWatts(value) : formatHeartRate(value)
}

/** One of the bike's thresholds. */
type BikeThreshold = ThresholdOf & { kind: BikeThresholdKind }

/**
 * Whether a threshold, or what Intervals.icu holds for one, is the bike's:
 * this section shows the bike's alone. The server answers the run's and the
 * swim's too, which are left out here.
 */
function ofTheBike<One extends { sport: string; kind: ThresholdKind }>(
  one: One,
): one is One & { kind: BikeThresholdKind } {
  return one.sport === 'bike' && one.kind in NAMES
}

/** What the server said of the last confirmation, for the threshold it was. */
interface Confirmed {
  kind: BikeThresholdKind
  /** How many activities had their load worked out again. */
  loadsChanged: number
}

/** A value on its way to being confirmed: what stands in the form. */
interface Draft {
  kind: BikeThresholdKind
  value: string
  validFrom: string
  /**
   * Where the value came from. Typing over one from Intervals.icu or from our
   * estimate makes it the athlete's own; changing only the day does not.
   */
  source: ThresholdSource
  /** Counts the times a form was opened, so that each opening is a new form. */
  opened: number
}

/**
 * The athlete's thresholds: what holds, since when, and a way to confirm a
 * new value (spec 3.1 and 4.4).
 *
 * A threshold never changes without the athlete confirming it. So every
 * change here goes through the same form, whether the value is typed or
 * taken from what Intervals.icu holds, and the server alone says whether a
 * value can be: this screen works nothing out.
 */
export function ThresholdsSection() {
  const headingId = useId()
  const asked = useThresholds()

  return (
    <section
      id={'thresholds' satisfies SectionId}
      aria-labelledby={headingId}
      className={styles.section}
    >
      <h2 id={headingId} className={styles.heading} tabIndex={-1}>
        Thresholds
      </h2>
      <p className={styles.lede}>
        The bike&rsquo;s thresholds. The FTP is the trainer&rsquo;s: power is
        only prescribed there. A value changes only when you confirm one here.
      </p>
      <p className={styles.ledeNote}>
        The load of a ride is worked out with the FTP that holds on its day, and
        with the one Intervals.icu recorded on the days before your first. The
        plan generated on Planning reads the FTP and the LTHR. Nothing reads the
        maximum heart rate yet.
      </p>
      {asked.isPending ? (
        <Pending />
      ) : asked.isError ? (
        <Problem
          error={asked.error}
          retrying={asked.isFetching}
          onRetry={() => void asked.refetch()}
        />
      ) : asked.data.today === null ? (
        <p className={styles.note}>
          Import the history first, under Intervals.icu above: a threshold
          belongs to an athlete, and there is none before anything has come in.
        </p>
      ) : (
        <Bike thresholds={asked.data} today={asked.data.today} />
      )}
    </section>
  )
}

function Bike({
  thresholds,
  today,
}: {
  thresholds: Thresholds
  /** Today on the athlete's calendar, as the server says. */
  today: string
}) {
  const client = useQueryClient()
  const [draft, setDraft] = useState<Draft | null>(null)
  const [sending, setSending] = useState(false)
  const [failure, setFailure] = useState<unknown>(null)
  const [confirmed, setConfirmed] = useState<Confirmed | null>(null)
  // Read here too for the note at the FTP; the block below reads the same answer.
  const proposals = useThresholdProposals()
  const proposed = proposals.data?.proposals.find(
    (one) => one.kind === 'ftp' && one.verdict === 'proposed',
  )?.estimate

  const start = (
    kind: BikeThresholdKind,
    value: number | null,
    source: Draft['source'],
  ) => {
    setDraft((before) => ({
      kind,
      value: value === null ? '' : String(value),
      validFrom: today,
      source,
      opened: (before?.opened ?? 0) + 1,
    }))
    setFailure(null)
    setConfirmed(null)
  }

  const cancel = () => {
    setDraft(null)
    setFailure(null)
  }

  async function confirm(event: FormEvent) {
    event.preventDefault()
    if (draft === null) return
    setSending(true)
    setFailure(null)
    try {
      const { loads_changed: loadsChanged, ...now } = await confirmThreshold({
        sport: 'bike',
        kind: draft.kind,
        value: Number(draft.value),
        valid_from: draft.validFrom,
        source: draft.source,
      })
      client.setQueryData<Thresholds>(thresholdsKey, now)
      // An FTP or an LTHR may be what a week was still missing.
      askPlanAgain(client)
      setConfirmed({ kind: draft.kind, loadsChanged })
      setDraft(null)
      if (draft.kind === 'ftp') {
        // The server worked the loads out again, and the daily series after
        // them, before it answered: every number the Statistics screen shows,
        // each activity on the Calendar and the page of any one of them may
        // have changed. A heart rate changes none of them.
        void client.invalidateQueries({ queryKey: ['stats'] })
        void client.invalidateQueries({ queryKey: ['calendar'] })
        void client.invalidateQueries({ queryKey: ['activities'] })
      }
    } catch (error) {
      setFailure(error)
    } finally {
      setSending(false)
      // What the rides show is held against the FTP in force. After a
      // refusal too: an estimate claimed as ours may no longer be.
      void client.invalidateQueries({ queryKey: thresholdProposalsKey })
    }
  }

  return (
    <>
      <div className={styles.thresholds}>
        {thresholds.thresholds.filter(ofTheBike).map((one) => (
          <Threshold
            key={one.kind}
            threshold={one}
            today={today}
            draft={draft?.kind === one.kind ? draft : null}
            sending={sending}
            failure={draft?.kind === one.kind ? failure : null}
            confirmed={
              confirmed?.kind === one.kind ? confirmed.loadsChanged : null
            }
            proposed={one.kind === 'ftp' ? (proposed?.value ?? null) : null}
            onStart={() =>
              start(one.kind, one.in_force?.value ?? null, 'manual')
            }
            onType={(changes) =>
              setDraft((before) => before && { ...before, ...changes })
            }
            onCancel={cancel}
            onConfirm={(event) => void confirm(event)}
          />
        ))}
      </div>
      <WhatRidesShow onUse={(value) => start('ftp', value, 'estimated')} />
      <AtIntervals onUse={(kind, value) => start(kind, value, 'imported')} />
    </>
  )
}

function Threshold({
  threshold,
  today,
  draft,
  sending,
  failure,
  confirmed,
  proposed,
  onStart,
  onType,
  onCancel,
  onConfirm,
}: {
  threshold: BikeThreshold
  today: string
  /** What stands in this threshold's form; null while it is closed. */
  draft: Draft | null
  sending: boolean
  failure: unknown
  /**
   * How many loads were worked out again when a value was just confirmed
   * for it; null when none was.
   */
  confirmed: number | null
  /** The value the rides propose for it, when they propose one. */
  proposed: number | null
  onStart: () => void
  onType: (changes: Partial<Draft>) => void
  onCancel: () => void
  onConfirm: (event: FormEvent) => void
}) {
  const nameId = useId()
  const valueId = useId()
  const hintId = useId()
  const dayId = useId()
  const dayHintId = useId()
  const { kind, in_force: held, earlier } = threshold
  const name = NAMES[kind]

  return (
    <div role="group" aria-labelledby={nameId} className={styles.threshold}>
      <div className={styles.holding}>
        <h3 id={nameId} className={styles.thresholdName}>
          {name}
        </h3>
        {held ? (
          <p className={styles.holds}>
            <span className={styles.thresholdValue}>
              {written(kind, held.value)}
            </span>{' '}
            <span className={styles.since}>
              since {formatDay(held.valid_from)}, {SOURCES[held.source]}
            </span>
          </p>
        ) : (
          <p className={styles.holds}>
            <span className={styles.since}>Not set</span>
          </p>
        )}
        {proposed !== null && (
          <p className={styles.proposal}>
            Proposed: {written(kind, proposed)}. See{' '}
            <a href={`#${RIDES_SHOW_ID}`}>what your rides show</a>.
          </p>
        )}
        {draft === null && (
          <button
            type="button"
            className={`${styles.quiet} ${styles.act}`}
            onClick={onStart}
          >
            {/* The space stands outside the hidden part, or the name runs together. */}
            {held ? 'Change ' : 'Set '}
            <span className={styles.unseen}>{name}</span>
          </button>
        )}
      </div>

      {confirmed !== null && (
        // One announcement says both: that the value holds, and what it changed.
        <p role="status" className={styles.confirmed}>
          Confirmed.
          {kind === 'ftp' && (
            <>
              {' '}
              <span className={styles.loadsWorkedOut}>
                {loadsWorkedOut(confirmed)}
              </span>
            </>
          )}
        </p>
      )}
      {confirmed !== null && kind === 'ftp' && (
        <p className={styles.reminder}>
          Zwift and Intervals.icu each keep an FTP of their own, and this
          application changes neither: set the same value there.
        </p>
      )}

      {draft !== null && (
        <form
          key={draft.opened}
          aria-label={`${name}, a new value`}
          className={styles.confirming}
          // The server says whether a value can be, in its own sentence.
          noValidate
          onSubmit={onConfirm}
        >
          <div className={styles.field}>
            <label htmlFor={valueId}>
              {name}, in {UNITS[kind]}
            </label>
            <input
              id={valueId}
              className={styles.input}
              type="number"
              inputMode="numeric"
              min={threshold.lowest}
              max={threshold.highest}
              step={1}
              autoFocus
              value={draft.value}
              aria-describedby={hintId}
              onChange={(event) =>
                onType({ value: event.target.value, source: 'manual' })
              }
            />
            <p id={hintId} className={styles.hint}>
              A whole number from {threshold.lowest} to {threshold.highest}.
            </p>
          </div>
          <div className={styles.field}>
            <label htmlFor={dayId}>Holds from</label>
            <input
              id={dayId}
              className={styles.input}
              type="date"
              max={today}
              value={draft.validFrom}
              aria-describedby={kind === 'ftp' ? dayHintId : undefined}
              onChange={(event) => onType({ validFrom: event.target.value })}
            />
            {kind === 'ftp' && (
              <p id={dayHintId} className={styles.hint}>
                The load of every ride from this day on is worked out again with
                this FTP.
              </p>
            )}
          </div>
          <div className={styles.confirmingButtons}>
            <button
              type="submit"
              className="button"
              disabled={
                sending || draft.value.trim() === '' || draft.validFrom === ''
              }
            >
              Confirm
            </button>
            <button
              type="button"
              className={styles.quiet}
              disabled={sending}
              onClick={onCancel}
            >
              Cancel
            </button>
          </div>
          {failure !== null && (
            <p role="alert" className={styles.failure}>
              {explain(failure)}
            </p>
          )}
        </form>
      )}

      {earlier.length > 0 && (
        <details className={styles.earlier}>
          <summary>What held before</summary>
          <ul>
            {earlier.map((one) => (
              <li key={`${one.valid_from} ${one.confirmed_at}`}>
                {written(kind, one.value)} from {formatDay(one.valid_from)},{' '}
                {SOURCES[one.source]}
              </li>
            ))}
          </ul>
        </details>
      )}
    </div>
  )
}

/** How many loads a confirmed FTP worked out again, as the server counted them. */
function loadsWorkedOut(count: number): string {
  if (count === 0) return 'No ride’s load changed.'
  return `The load of ${countOf(count, 'ride', 'rides')} was worked out again.`
}

/**
 * What Intervals.icu holds for the same thresholds, to confirm here.
 *
 * Asked only when the athlete wants to see it: answering, the server asks
 * Intervals.icu. A value from there is not taken over. It is put into the
 * form, where it is confirmed like one typed by hand.
 */
function AtIntervals({
  onUse,
}: {
  onUse: (kind: BikeThresholdKind, value: number) => void
}) {
  const headingId = useId()
  const [asked, setAsked] = useState(false)
  const held = useThresholdsAtIntervals(asked)
  const bikes = held.data?.thresholds.filter(ofTheBike) ?? []

  return (
    <div role="group" aria-labelledby={headingId} className={styles.block}>
      <h3 id={headingId} className={styles.subheading}>
        What Intervals.icu holds
      </h3>
      {!asked ? (
        <>
          <p className={styles.aside}>
            See what Intervals.icu holds for these now. Nothing is taken over
            until you confirm it.
          </p>
          <button
            type="button"
            className="button"
            onClick={() => setAsked(true)}
          >
            Look it up at Intervals.icu
          </button>
        </>
      ) : held.isPending ? (
        <Pending />
      ) : held.isError ? (
        <Problem
          error={held.error}
          retrying={held.isFetching}
          onRetry={() => void held.refetch()}
        />
      ) : bikes.length === 0 ? (
        <p className={styles.aside}>Intervals.icu holds none of these.</p>
      ) : (
        <ul className={styles.candidates}>
          {bikes.map((one) => (
            <li key={one.kind} className={styles.candidate}>
              <span className={styles.thresholdName}>{NAMES[one.kind]}</span>
              <span className={styles.holds}>
                {written(one.kind, one.value)}
                {one.kind === 'ftp' && held.data.indoor_ftp
                  ? ', its FTP for the trainer'
                  : ''}
              </span>
              <button
                type="button"
                className={`${styles.quiet} ${styles.act}`}
                onClick={() => onUse(one.kind, one.value)}
              >
                {'Use this '}
                <span className={styles.unseen}>as {NAMES[one.kind]}</span>
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}
