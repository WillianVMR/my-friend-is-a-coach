import { useQueryClient } from '@tanstack/react-query'
import { useId, useState, type FormEvent } from 'react'
import { explain } from '../../api/explain'
import {
  confirmThreshold,
  thresholdsKey,
  useThresholds,
  useThresholdsAtIntervals,
  type ThresholdKind,
  type ThresholdOf,
  type Thresholds,
  type ThresholdSource,
} from '../../api/thresholds'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { formatDay, formatHeartRate, formatWatts } from '../../format'
import styles from './settings.module.css'

const NAMES: Record<ThresholdKind, string> = {
  ftp: 'FTP',
  lthr: 'LTHR',
  max_hr: 'Maximum heart rate',
}

const UNITS: Record<ThresholdKind, string> = {
  ftp: 'watts',
  lthr: 'beats per minute',
  max_hr: 'beats per minute',
}

const SOURCES: Record<ThresholdSource, string> = {
  manual: 'typed by hand',
  imported: 'from Intervals.icu',
  estimated: 'from our estimate',
}

function written(kind: ThresholdKind, value: number): string {
  return kind === 'ftp' ? formatWatts(value) : formatHeartRate(value)
}

/** A value on its way to being confirmed: what stands in the form. */
interface Draft {
  kind: ThresholdKind
  value: string
  validFrom: string
  /** Where the value came from. Typing over one from Intervals.icu makes it the athlete's own. */
  source: 'manual' | 'imported'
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
    <section aria-labelledby={headingId} className={styles.section}>
      <h2 id={headingId} className={styles.heading}>
        Thresholds
      </h2>
      <p className={styles.lede}>
        The bike&rsquo;s thresholds, which your targets are worked out from. The
        FTP is the trainer&rsquo;s: power is only prescribed there. A value
        changes only when you confirm one here.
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
          Sync with Intervals.icu first: a threshold belongs to an athlete, and
          there is none before the first sync.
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
  const [confirmed, setConfirmed] = useState<ThresholdKind | null>(null)

  const start = (
    kind: ThresholdKind,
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
      const now = await confirmThreshold({
        sport: 'bike',
        kind: draft.kind,
        value: Number(draft.value),
        valid_from: draft.validFrom,
        source: draft.source,
      })
      client.setQueryData(thresholdsKey, now)
      setConfirmed(draft.kind)
      setDraft(null)
    } catch (error) {
      setFailure(error)
    } finally {
      setSending(false)
    }
  }

  return (
    <>
      <div className={styles.thresholds}>
        {thresholds.thresholds.map((one) => (
          <Threshold
            key={one.kind}
            threshold={one}
            today={today}
            draft={draft?.kind === one.kind ? draft : null}
            sending={sending}
            failure={draft?.kind === one.kind ? failure : null}
            confirmed={confirmed === one.kind}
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
  onStart,
  onType,
  onCancel,
  onConfirm,
}: {
  threshold: ThresholdOf
  today: string
  /** What stands in this threshold's form; null while it is closed. */
  draft: Draft | null
  sending: boolean
  failure: unknown
  /** Whether a value was just confirmed for it. */
  confirmed: boolean
  onStart: () => void
  onType: (changes: Partial<Draft>) => void
  onCancel: () => void
  onConfirm: (event: FormEvent) => void
}) {
  const nameId = useId()
  const valueId = useId()
  const hintId = useId()
  const dayId = useId()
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

      {confirmed && (
        <p role="status" className={styles.confirmed}>
          Confirmed.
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
              onChange={(event) => onType({ validFrom: event.target.value })}
            />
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
  onUse: (kind: ThresholdKind, value: number) => void
}) {
  const headingId = useId()
  const [asked, setAsked] = useState(false)
  const held = useThresholdsAtIntervals(asked)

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
      ) : held.data.thresholds.length === 0 ? (
        <p className={styles.aside}>Intervals.icu holds none of these.</p>
      ) : (
        <ul className={styles.candidates}>
          {held.data.thresholds.map((one) => (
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
