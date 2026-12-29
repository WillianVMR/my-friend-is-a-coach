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
import { benchmarkSeriesKey } from '../../api/benchmarks'
import {
  confirmThreshold,
  cssFromTestTimes,
  ftpProposal,
  restingOn,
  thresholdProposalsKey,
  thresholdsKey,
  useThresholdProposals,
  useThresholds,
  useThresholdsAtIntervals,
  type ThresholdConfirmation,
  type ThresholdKind,
  type ThresholdOf,
  type Thresholds,
  type ThresholdSource,
} from '../../api/thresholds'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { formatPaceForRequest } from '../../format'
import { wordsNow } from '../../words/catalog'
import { asSent, asTyped } from '../../words/typed'
import { useWords } from '../../words/useLanguage'
import { planSportWords } from '../planning/planWords'
import { BenchmarkSeries } from './BenchmarkSeries'
import { sectionName, type SectionId } from './sections'
import styles from './settings.module.css'
import { settingsWords } from './settingsWords'
import {
  cssTestWords,
  countedFor,
  loadsWorkedOutWords,
  reachesWords,
  thresholdsSectionWords,
} from './thresholdsSectionWords'
import {
  isPace,
  thresholdKey,
  thresholdKindWords,
  thresholdOnButtonWords,
  thresholdSourceWords,
  thresholdUnitWords,
  typingHintNow,
  written,
} from './thresholdWords'
import { RIDES_SHOW_ID, WhatRidesShow } from './WhatRidesShow'
import { WhatRunsShow } from './WhatRunsShow'
import { WhatSwimsShow } from './WhatSwimsShow'

/** The sports, in the order their groups stand (decided, point 7). */
const SPORT_ORDER = [
  'bike',
  'run',
  'swim',
] as const satisfies readonly PracticedSport[]

/**
 * A value as it stands in a form: a pace written as the athlete types one in
 * the language spoken (1:45, 1:40.5), and any other value as its number.
 */
function inTheField(kind: ThresholdKind, value: number): string {
  return isPace(kind) ? asTyped(formatPaceForRequest(value)) : String(value)
}

/** Which threshold: three LTHRs are on the page, so the sport tells them apart. */
interface Which {
  sport: PracticedSport
  kind: ThresholdKind
}

const isThe = (one: Which | null, other: Which) =>
  one !== null && one.sport === other.sport && one.kind === other.kind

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
 * which the server reads, with the language's decimal mark made the server's;
 * any other value as a number (decided by the athlete on 2026-12-06, step 2
 * of stage 3).
 */
function confirmationOf(draft: Draft): ThresholdConfirmation {
  const { sport, kind, value, validFrom, source } = draft
  return isPace(kind)
    ? { sport, kind, pace: asSent(value), valid_from: validFrom, source }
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
  const words = useWords(thresholdsSectionWords)

  return (
    <section
      id={'thresholds' satisfies SectionId}
      aria-labelledby={headingId}
      className={styles.section}
    >
      <h2 id={headingId} className={styles.heading} tabIndex={-1}>
        {sectionName('thresholds')}
      </h2>
      <p className={styles.lede}>{words.lede}</p>
      <p className={styles.ledeNote}>{words.whatReadsThem}</p>
      {asked.isPending ? (
        <Pending />
      ) : asked.isError ? (
        <Problem
          error={asked.error}
          retrying={asked.isFetching}
          onRetry={() => void asked.refetch()}
        />
      ) : asked.data.today === null ? (
        <p className={styles.note}>{words.importFirst}</p>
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
  // The estimate the proposal rests on: the best 20 minutes or shorter efforts.
  const ftpProposed = ftpProposal(proposals.data)
  const proposed =
    ftpProposed?.verdict === 'proposed' ? restingOn(ftpProposed) : undefined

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
      // What the rides, the runs and the swims show is held against the FTP,
      // the threshold pace and the CSS in force. After a refusal too: an
      // estimate claimed as ours may no longer be.
      void client.invalidateQueries({ queryKey: thresholdProposalsKey })
      // The benchmark's series is held against the FTP in force too.
      void client.invalidateQueries({ queryKey: benchmarkSeriesKey })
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
          {sport === 'run' && (
            <WhatRunsShow
              onUse={(pace) =>
                start(
                  { sport: 'run', kind: 'threshold_pace' },
                  inTheField('threshold_pace', pace),
                  'estimated',
                )
              }
            />
          )}
          {sport === 'swim' && (
            <WhatSwimsShow
              onUse={(css) =>
                start(
                  { sport: 'swim', kind: 'css' },
                  inTheField('css', css),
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
      <BenchmarkSeries />
    </>
  )
}

/**
 * Where the thresholds of a sport not practiced are: they show once it is
 * ticked under Profile, and were kept meanwhile.
 */
function elsewhere(notShown: PracticedSport[]): string {
  const words = wordsNow(thresholdsSectionWords)
  if (notShown.includes('run') && notShown.includes('swim')) {
    return words.runAndSwimElsewhere
  }
  return notShown.includes('run') ? words.runElsewhere : words.swimElsewhere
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
  const sports = useWords(planSportWords)
  return (
    <div
      role="group"
      aria-labelledby={headingId}
      className={sport === 'bike' ? undefined : styles.block}
    >
      <h3 id={headingId} className={styles.subheading}>
        {sports[sport]}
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
  const words = useWords(thresholdsSectionWords)
  const { cancel } = useWords(settingsWords)
  const sources = useWords(thresholdSourceWords)
  const name = useWords(thresholdKindWords)[kind]
  const unit = useWords(thresholdUnitWords)[kind]
  const onButton = useWords(thresholdOnButtonWords)[thresholdKey(threshold)]
  const reaches = useWords(reachesWords)[thresholdKey(threshold)]
  const loadsWorkedOut = useWords(loadsWorkedOutWords)[countedFor(threshold)]
  const which = <span className={styles.unseen}>{onButton}</span>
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
              {words.since(held.valid_from, sources[held.source])}
            </span>
          </p>
        ) : (
          <p className={styles.holds}>
            <span className={styles.since}>{words.notSet}</span>
          </p>
        )}
        {proposed !== null && (
          <p className={styles.proposal}>
            {words.proposed(written(kind, proposed), (text) => (
              <a href={`#${RIDES_SHOW_ID}`}>{text}</a>
            ))}
          </p>
        )}
        {draft === null && (
          <button
            type="button"
            className={`${styles.quiet} ${styles.act}`}
            onClick={onStart}
          >
            {held ? words.change(which) : words.set(which)}
          </button>
        )}
      </div>

      {confirmed !== null && (
        // One announcement says both: that the value holds, and what it changed.
        <p role="status" className={styles.confirmed}>
          {words.confirmed}{' '}
          <span className={styles.loadsWorkedOut}>
            {loadsWorkedOut(confirmed)}
          </span>
        </p>
      )}
      {confirmed !== null && ftp && (
        <p className={styles.reminder}>{words.setInZwiftToo}</p>
      )}

      {draft !== null && (
        <form
          key={draft.opened}
          aria-label={words.newValue(name)}
          className={styles.confirming}
          // The server says whether a value can be, in its own sentence.
          noValidate
          onSubmit={onConfirm}
        >
          <div className={styles.field}>
            <label htmlFor={valueId}>{words.valueIn(name, unit)}</label>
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
              {typingHintNow(kind, threshold.lowest, threshold.highest)}
            </p>
          </div>
          {kind === 'css' && (
            <FromTestTimes
              onWorkedOut={(css) => {
                // Worked out from what the athlete typed: their own value.
                onType({ value: inTheField('css', css), source: 'manual' })
                field.current?.focus()
              }}
            />
          )}
          <div className={styles.field}>
            <label htmlFor={dayId}>{words.holdsFrom}</label>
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
              {reaches}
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
              {words.confirm}
            </button>
            <button
              type="button"
              className={styles.quiet}
              disabled={sending}
              onClick={onCancel}
            >
              {cancel}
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
          <summary>{words.heldBefore}</summary>
          <ul>
            {earlier.map((one) => (
              <li key={`${one.valid_from} ${one.confirmed_at}`}>
                {words.before(
                  written(kind, one.value),
                  one.valid_from,
                  sources[one.source],
                )}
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
  const words = useWords(cssTestWords)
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
      <legend id={legendId}>{words.legend}</legend>
      <p id={sayId} className={styles.hint}>
        {words.explained}
      </p>
      <div className={styles.testTimeFields}>
        <div className={styles.field}>
          <label htmlFor={longId}>{words.time400}</label>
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
          <label htmlFor={shortId}>{words.time200}</label>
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
        {words.workOut}
      </button>
      {failure !== null && (
        <p role="alert" className={styles.failure}>
          {explain(failure)}
        </p>
      )}
    </fieldset>
  )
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
  const words = useWords(thresholdsSectionWords)
  const names = useWords(thresholdKindWords)
  const onButton = useWords(thresholdOnButtonWords)
  const sports = useWords(planSportWords)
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
        {words.atIntervals}
      </h3>
      {!asked ? (
        <>
          <p className={styles.aside}>{words.seeAtIntervals}</p>
          <button
            type="button"
            className="button"
            onClick={() => setAsked(true)}
          >
            {words.lookUp}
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
        <p className={styles.aside}>{words.noneAtIntervals}</p>
      ) : (
        listed.map(({ sport, values }) => (
          // A list named for its sport, not a group: the sport's own group
          // of thresholds already bears the name.
          <div key={sport} className={styles.heldFor}>
            <h4 id={`${sportId}-${sport}`} className={styles.heldSport}>
              {sports[sport]}
            </h4>
            <ul
              aria-labelledby={`${sportId}-${sport}`}
              className={styles.candidates}
            >
              {values.map((one) => (
                <li key={one.kind} className={styles.candidate}>
                  <span className={styles.thresholdName}>
                    {names[one.kind]}
                  </span>
                  <span className={styles.holds}>
                    {sport === 'bike' &&
                    one.kind === 'ftp' &&
                    held.data.indoor_ftp
                      ? words.forTheTrainer(written(one.kind, one.value))
                      : written(one.kind, one.value)}
                  </span>
                  <button
                    type="button"
                    className={`${styles.quiet} ${styles.act}`}
                    onClick={() => onUse(one, one.value)}
                  >
                    {words.useThis(onButton[thresholdKey(one)], (text) => (
                      <span className={styles.unseen}>{text}</span>
                    ))}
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
