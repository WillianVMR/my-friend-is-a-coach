import { useQueryClient } from '@tanstack/react-query'
import {
  useId,
  useRef,
  useState,
  type FormEvent,
  type KeyboardEvent,
  type ReactNode,
} from 'react'
import {
  askLoadsAgain,
  useProfile,
  type PracticedSport,
} from '../../api/athlete'
import { explain } from '../../api/explain'
import { askPlanAgain } from '../../api/plan'
import {
  confirmThreshold,
  cssFromTestTimes,
  thresholdProposalsKey,
  thresholdsKey,
  useThresholdProposals,
  useThresholds,
  useThresholdsAtIntervals,
  type PaceThresholdKind,
  type ThresholdConfirmation,
  type ThresholdKind,
  type ThresholdOf,
  type Thresholds,
  type ThresholdSource,
} from '../../api/thresholds'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import {
  countOf,
  formatDay,
  formatHeartRate,
  formatPace,
  formatWatts,
} from '../../format'
import type { SectionId } from './sections'
import styles from './settings.module.css'
import { RIDES_SHOW_ID, WhatRidesShow } from './WhatRidesShow'

/** The sports, in the order their groups stand (decided, point 7), and their names. */
const SPORTS: Record<PracticedSport, string> = {
  bike: 'Bike',
  run: 'Run',
  swim: 'Swim',
}
const SPORT_ORDER = Object.keys(SPORTS) as PracticedSport[]

/** A threshold's name, as its row is headed. */
const NAMES: Record<ThresholdKind, string> = {
  ftp: 'FTP',
  lthr: 'LTHR',
  max_hr: 'Maximum heart rate',
  threshold_pace: 'Threshold pace',
  css: 'CSS',
}

/** A threshold's name inside a sentence, after the sport whose it is. */
const SPOKEN: Record<ThresholdKind, string> = {
  ftp: 'FTP',
  lthr: 'LTHR',
  max_hr: 'maximum heart rate',
  threshold_pace: 'threshold pace',
  css: 'CSS',
}

/** The unit a value is typed in, as its field's label says it. */
const UNITS: Record<ThresholdKind, string> = {
  ftp: 'in watts',
  lthr: 'in beats per minute',
  max_hr: 'in beats per minute',
  threshold_pace: 'per kilometre',
  css: 'per 100 m',
}

/**
 * How a pace is written, as the hint under its field says: the server's own
 * forms (`PACE_FORM` and `CSS_FORM` in the backend's pace.py), only a CSS
 * taking a half second.
 */
const PACE_FORMS: Record<PaceThresholdKind, string> = {
  threshold_pace: 'Minutes and two digits of seconds, like 4:05',
  css: 'Minutes and two digits of seconds, like 1:40, or with a half second, like 1:40.5',
}

const SOURCES: Record<ThresholdSource, string> = {
  manual: 'typed by hand',
  imported: 'from Intervals.icu',
  estimated: 'from our estimate',
}

const isPace = (kind: ThresholdKind): kind is PaceThresholdKind =>
  kind === 'threshold_pace' || kind === 'css'

/**
 * A value as it is shown: watts, beats per minute, or a pace per kilometre
 * or per 100 m. The pace's seconds are the server's; they are only written.
 */
function written(kind: ThresholdKind, value: number): string {
  switch (kind) {
    case 'ftp':
      return formatWatts(value)
    case 'threshold_pace':
      return `${formatPace(value)}/km`
    case 'css':
      return `${formatPace(value)}/100 m`
    default:
      return formatHeartRate(value)
  }
}

/**
 * A value as it stands in a form: a pace written as the athlete writes one
 * (1:45), to be sent back as that text, and any other value as its number.
 */
function inTheField(kind: ThresholdKind, value: number): string {
  return isPace(kind) ? formatPace(value) : String(value)
}

/**
 * Which threshold a short button is about, for a screen reader. The bike's
 * keep the names they had when they were the only ones; another sport's say
 * whose they are, since the run and the swim have an LTHR too (a ruling of
 * step 2 of stage 3).
 */
function whoseName(sport: PracticedSport, kind: ThresholdKind): string {
  return sport === 'bike' ? NAMES[kind] : `the ${sport}’s ${SPOKEN[kind]}`
}

/** Which threshold: three LTHRs are on the page, so the sport tells them apart. */
interface Which {
  sport: PracticedSport
  kind: ThresholdKind
}

const isThe = (one: Which | null, other: Which) =>
  one !== null && one.sport === other.sport && one.kind === other.kind

/**
 * What the loads a threshold is worked out with reach, as its day and its
 * announcement say: every threshold works loads out again. The bike's FTP
 * the rides' from power, the run's threshold pace the runs' and the swim's
 * CSS the swims' (decided by the athlete on 2026-12-07, step 3 of stage 3),
 * and an LTHR or a maximum heart rate the heart-rate loads of its sport: the
 * bike's those of a ride without measured power and of any other activity
 * (step 4 of stage 3).
 */
function reaches({ sport, kind }: Which): {
  one: string
  many: string
  every: string
} {
  const byHeartRate = kind === 'lthr' || kind === 'max_hr'
  if (byHeartRate && sport === 'bike') {
    return {
      one: 'activity',
      many: 'activities',
      every:
        'The heart-rate load of every ride without measured power and of every activity of another sport',
    }
  }
  const { one, many } = SPORT_ACTIVITIES[sport]
  return {
    one,
    many,
    every: `The ${byHeartRate ? 'heart-rate load' : 'load'} of every ${one}`,
  }
}

/** One activity of each sport and many, as the sentences of loads name them. */
const SPORT_ACTIVITIES: Record<PracticedSport, { one: string; many: string }> =
  {
    bike: { one: 'ride', many: 'rides' },
    run: { one: 'run', many: 'runs' },
    swim: { one: 'swim', many: 'swims' },
  }

/** What the server said of the last confirmation, for the threshold it was. */
interface Confirmed extends Which {
  /** How many activities had their load worked out again. */
  loadsChanged: number
}

/** A value on its way to being confirmed: what stands in the form. */
interface Draft extends Which {
  /** As typed, or as put in: a number, or a pace written like 4:05. */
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
 * What is sent for a draft. A pace goes as the text that stands in the form,
 * which the server reads; any other value as a number (decided by the
 * athlete on 2026-12-06, step 2 of stage 3).
 */
function confirmationOf(draft: Draft): ThresholdConfirmation {
  const { sport, kind, value, validFrom, source } = draft
  return isPace(kind)
    ? { sport, kind, pace: value, valid_from: validFrom, source }
    : { sport, kind, value: Number(value), valid_from: validFrom, source }
}

/**
 * The athlete's thresholds: what holds, since when, and a way to confirm a
 * new value (spec 3.1 and 4.4), a group for each sport.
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
        Your thresholds, for each sport you practice. The bike&rsquo;s FTP is
        the trainer&rsquo;s: power is only prescribed there. A value changes
        only when you confirm one here.
      </p>
      <p className={styles.ledeNote}>
        The load of a ride is worked out with the FTP that holds on its day, of
        a run with the threshold pace and of a swim with the CSS, and with the
        one Intervals.icu recorded on the days before your first. A run&rsquo;s
        or a swim&rsquo;s load counts towards your fitness only from the first
        day of yours on: before it, Intervals.icu&rsquo;s own load counts. The
        plan generated on Planning reads the bike&rsquo;s FTP and LTHR, the
        run&rsquo;s threshold pace and the swim&rsquo;s CSS, for the sports it
        plans. A heart-rate load reads the LTHR and maximum heart rate of its
        sport, the bike&rsquo;s for a ride without measured power and for any
        other activity, and counts only once both of yours hold.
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
        <BySport thresholds={asked.data} today={asked.data.today} />
      )}
    </section>
  )
}

function BySport({
  thresholds,
  today,
}: {
  thresholds: Thresholds
  /** Today on the athlete's calendar, as the server says. */
  today: string
}) {
  const client = useQueryClient()
  const profile = useProfile()
  const [draft, setDraft] = useState<Draft | null>(null)
  const [sending, setSending] = useState(false)
  const [failure, setFailure] = useState<unknown>(null)
  const [confirmed, setConfirmed] = useState<Confirmed | null>(null)
  // Read here too for the note at the FTP; the block below reads the same answer.
  const proposals = useThresholdProposals()
  const proposed = proposals.data?.proposals.find(
    (one) => one.kind === 'ftp' && one.verdict === 'proposed',
  )?.estimate

  // The bike's always: the planner plans the bike. The run's and the swim's
  // only for a sport practiced, and a sport not practiced keeps its values
  // (decided by the athlete on 2026-12-06, step 2 of stage 3). Until the
  // profile is read, or when it cannot be, the bike's alone.
  const practiced = profile.data?.sports ?? []
  const shown = SPORT_ORDER.filter(
    (sport) => sport === 'bike' || practiced.includes(sport),
  )
  const notShown = SPORT_ORDER.filter((sport) => !shown.includes(sport))

  const start = (which: Which, value: string, source: Draft['source']) => {
    setDraft((before) => ({
      sport: which.sport,
      kind: which.kind,
      value,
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
      const { loads_changed: loadsChanged, ...now } = await confirmThreshold(
        confirmationOf(draft),
      )
      client.setQueryData<Thresholds>(thresholdsKey, now)
      // An FTP or an LTHR may be what a week was still missing.
      askPlanAgain(client)
      setConfirmed({ sport: draft.sport, kind: draft.kind, loadsChanged })
      setDraft(null)
      // The server worked the loads out again, and the daily series after
      // them, before it answered, whichever threshold it was: every number the
      // Statistics screen shows, each activity on the Calendar and the page of
      // any one of them may have changed.
      askLoadsAgain(client)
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
      {shown.map((sport) => (
        <SportGroup key={sport} sport={sport}>
          <div>
            {thresholds.thresholds
              .filter((one) => one.sport === sport)
              .map((one) => (
                <Threshold
                  key={one.kind}
                  threshold={one}
                  today={today}
                  draft={isThe(draft, one) ? draft : null}
                  sending={sending}
                  failure={isThe(draft, one) ? failure : null}
                  confirmed={
                    confirmed !== null && isThe(confirmed, one)
                      ? confirmed.loadsChanged
                      : null
                  }
                  proposed={
                    sport === 'bike' && one.kind === 'ftp'
                      ? (proposed?.value ?? null)
                      : null
                  }
                  onStart={() =>
                    start(
                      one,
                      one.in_force === null
                        ? ''
                        : inTheField(one.kind, one.in_force.value),
                      'manual',
                    )
                  }
                  onType={(changes) =>
                    setDraft((before) => before && { ...before, ...changes })
                  }
                  onCancel={cancel}
                  onConfirm={(event) => void confirm(event)}
                />
              ))}
          </div>
          {sport === 'bike' && (
            <WhatRidesShow
              onUse={(value) =>
                start(
                  { sport: 'bike', kind: 'ftp' },
                  String(value),
                  'estimated',
                )
              }
            />
          )}
        </SportGroup>
      ))}
      <AtIntervals
        shown={shown}
        onUse={(which, value) =>
          start(which, inTheField(which.kind, value), 'imported')
        }
      />
      {profile.isError ? (
        <div className={styles.block}>
          <Problem
            error={profile.error}
            retrying={profile.isFetching}
            onRetry={() => void profile.refetch()}
          />
        </div>
      ) : profile.isSuccess && notShown.length > 0 ? (
        <p className={styles.note}>{elsewhere(notShown)}</p>
      ) : null}
    </>
  )
}

/**
 * Where the thresholds of a sport not practiced are: they show once it is
 * ticked under Profile, and were kept meanwhile.
 */
function elsewhere(notShown: PracticedSport[]): string {
  if (notShown.includes('run') && notShown.includes('swim')) {
    return 'The run’s and the swim’s thresholds show here once you tick Run or Swim under Profile above.'
  }
  if (notShown.includes('run')) {
    return 'The run’s thresholds show here once you tick Run under Profile above.'
  }
  return 'The swim’s thresholds show here once you tick Swim under Profile above.'
}

/** One sport's thresholds, under its own sub-heading. */
function SportGroup({
  sport,
  children,
}: {
  sport: PracticedSport
  children: ReactNode
}) {
  const headingId = useId()
  return (
    <div
      role="group"
      aria-labelledby={headingId}
      className={sport === 'bike' ? undefined : styles.block}
    >
      <h3 id={headingId} className={styles.subheading}>
        {SPORTS[sport]}
      </h3>
      {children}
    </div>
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
  threshold: ThresholdOf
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
  const field = useRef<HTMLInputElement>(null)
  const { sport, kind, in_force: held, earlier } = threshold
  const name = NAMES[kind]
  // Only the FTP is kept in Zwift too.
  const ftp = sport === 'bike' && kind === 'ftp'

  return (
    <div role="group" aria-labelledby={nameId} className={styles.threshold}>
      <div className={styles.holding}>
        <h4 id={nameId} className={styles.thresholdName}>
          {name}
        </h4>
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
            <span className={styles.unseen}>{whoseName(sport, kind)}</span>
          </button>
        )}
      </div>

      {confirmed !== null && (
        // One announcement says both: that the value holds, and what it changed.
        <p role="status" className={styles.confirmed}>
          Confirmed.{' '}
          <span className={styles.loadsWorkedOut}>
            {loadsWorkedOut(confirmed, threshold)}
          </span>
        </p>
      )}
      {confirmed !== null && ftp && (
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
              {name}, {UNITS[kind]}
            </label>
            {isPace(kind) ? (
              // Text, sent as typed: the server reads a pace (decided by the
              // athlete on 2026-12-06, step 2 of stage 3).
              <input
                ref={field}
                id={valueId}
                className={styles.input}
                type="text"
                autoComplete="off"
                spellCheck={false}
                autoFocus
                value={draft.value}
                aria-describedby={hintId}
                onChange={(event) =>
                  onType({ value: event.target.value, source: 'manual' })
                }
              />
            ) : (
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
            )}
            <p id={hintId} className={styles.hint}>
              {isPace(kind)
                ? `${PACE_FORMS[kind]}, from ${formatPace(threshold.lowest)} to ${formatPace(threshold.highest)}.`
                : `A whole number from ${threshold.lowest} to ${threshold.highest}.`}
            </p>
          </div>
          {kind === 'css' && (
            <FromTestTimes
              onWorkedOut={(css) => {
                // Worked out from what the athlete typed: their own value.
                onType({ value: formatPace(css), source: 'manual' })
                field.current?.focus()
              }}
            />
          )}
          <div className={styles.field}>
            <label htmlFor={dayId}>Holds from</label>
            <input
              id={dayId}
              className={styles.input}
              type="date"
              max={today}
              value={draft.validFrom}
              aria-describedby={dayHintId}
              onChange={(event) => onType({ validFrom: event.target.value })}
            />
            <p id={dayHintId} className={styles.hint}>
              {reaches(threshold).every} from this day on is worked out again
              with this {SPOKEN[kind]}.
            </p>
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
 * The CSS from a 400 m and a 200 m test time (spec 8.4), inside the CSS's
 * form. The server works it out from the times as typed; the answer is put
 * into the CSS field as a pace, and holds only once it is confirmed there
 * with its day (decided by the athlete on 2026-12-06, step 2 of stage 3).
 * The times are not kept, here or on the server.
 *
 * Its fields stand inside the CSS's form, where a form of its own cannot, so
 * Enter in one of them works the CSS out rather than confirming it.
 */
function FromTestTimes({
  onWorkedOut,
}: {
  /** Put the CSS the server answered into the form, in seconds per 100 m. */
  onWorkedOut: (css: number) => void
}) {
  const legendId = useId()
  const sayId = useId()
  const longId = useId()
  const shortId = useId()
  const [long, setLong] = useState('')
  const [short, setShort] = useState('')
  const [asking, setAsking] = useState(false)
  const [failure, setFailure] = useState<unknown>(null)
  const blank = long.trim() === '' || short.trim() === ''

  async function workOut() {
    // The button stays where it is while the server answers, so the focus
    // stays on it; a second press meanwhile sends nothing.
    if (asking || blank) return
    setAsking(true)
    setFailure(null)
    try {
      const { css } = await cssFromTestTimes({
        time_400m: long,
        time_200m: short,
      })
      onWorkedOut(css)
    } catch (error) {
      setFailure(error)
    } finally {
      setAsking(false)
    }
  }

  const onEnter = (event: KeyboardEvent<HTMLInputElement>) => {
    if (event.key !== 'Enter') return
    event.preventDefault()
    void workOut()
  }

  return (
    <fieldset
      className={styles.testTimes}
      aria-labelledby={legendId}
      aria-describedby={sayId}
    >
      <legend id={legendId}>Or work it out from test times</legend>
      <p id={sayId} className={styles.hint}>
        An all-out 400 m and an all-out 200 m, timed on the same day.
      </p>
      <div className={styles.testTimeFields}>
        <div className={styles.field}>
          <label htmlFor={longId}>400 m time</label>
          <input
            id={longId}
            className={styles.input}
            type="text"
            autoComplete="off"
            spellCheck={false}
            value={long}
            onChange={(event) => setLong(event.target.value)}
            onKeyDown={onEnter}
          />
        </div>
        <div className={styles.field}>
          <label htmlFor={shortId}>200 m time</label>
          <input
            id={shortId}
            className={styles.input}
            type="text"
            autoComplete="off"
            spellCheck={false}
            value={short}
            onChange={(event) => setShort(event.target.value)}
            onKeyDown={onEnter}
          />
        </div>
      </div>
      <button
        type="button"
        className={styles.quiet}
        disabled={blank}
        onClick={() => void workOut()}
      >
        Work out the CSS
      </button>
      {failure !== null && (
        <p role="alert" className={styles.failure}>
          {explain(failure)}
        </p>
      )}
    </fieldset>
  )
}

/** How many loads a confirmed threshold worked out again, as the server counted them. */
function loadsWorkedOut(count: number, which: Which): string {
  const { one, many } = reaches(which)
  if (count === 0) return `No ${one}’s load changed.`
  return `The load of ${countOf(count, one, many)} was worked out again.`
}

/**
 * What Intervals.icu holds for the same thresholds, to confirm here: for
 * each sport whose group is shown, and none for another.
 *
 * Asked only when the athlete wants to see it: answering, the server asks
 * Intervals.icu. A value from there is not taken over. It is put into the
 * form, where it is confirmed like one typed by hand.
 */
function AtIntervals({
  shown,
  onUse,
}: {
  /** The sports whose groups are shown, in their order. */
  shown: PracticedSport[]
  onUse: (which: Which, value: number) => void
}) {
  const headingId = useId()
  const sportId = useId()
  const [asked, setAsked] = useState(false)
  const held = useThresholdsAtIntervals(asked)
  const listed = shown
    .map((sport) => ({
      sport,
      values: held.data?.thresholds.filter((one) => one.sport === sport) ?? [],
    }))
    .filter((group) => group.values.length > 0)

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
      ) : listed.length === 0 ? (
        <p className={styles.aside}>Intervals.icu holds none of these.</p>
      ) : (
        listed.map(({ sport, values }) => (
          // A list named for its sport, not a group: the sport's own group
          // of thresholds already bears the name.
          <div key={sport} className={styles.heldFor}>
            <h4 id={`${sportId}-${sport}`} className={styles.heldSport}>
              {SPORTS[sport]}
            </h4>
            <ul
              aria-labelledby={`${sportId}-${sport}`}
              className={styles.candidates}
            >
              {values.map((one) => (
                <li key={one.kind} className={styles.candidate}>
                  <span className={styles.thresholdName}>
                    {NAMES[one.kind]}
                  </span>
                  <span className={styles.holds}>
                    {written(one.kind, one.value)}
                    {sport === 'bike' &&
                    one.kind === 'ftp' &&
                    held.data.indoor_ftp
                      ? ', its FTP for the trainer'
                      : ''}
                  </span>
                  <button
                    type="button"
                    className={`${styles.quiet} ${styles.act}`}
                    onClick={() => onUse(one, one.value)}
                  >
                    {'Use this '}
                    <span className={styles.unseen}>
                      as {whoseName(sport, one.kind)}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </div>
        ))
      )}
    </div>
  )
}
