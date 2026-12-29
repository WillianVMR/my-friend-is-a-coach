import { useQueryClient } from '@tanstack/react-query'
import { useId, useRef, useState, type FormEvent, type RefObject } from 'react'
import { useProfile } from '../../api/athlete'
import { explain } from '../../api/explain'
import { askPlanAgain } from '../../api/plan'
import {
  preferencesKey,
  savePreferences,
  usePreferences,
  type BrickKind,
  type Bricks,
  type EasyRides,
  type Preferences,
  type PreferencesSent,
} from '../../api/preferences'
import type { PracticedSport, Weekday } from '../../api/types'
import { Figures } from '../../components/Figures'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { formatPercent } from '../../format'
import { useWords } from '../../words/useLanguage'
import { environmentWords } from '../calendar/plannedSessionWords'
import { briefWords, sportInPercentWords } from '../planning/briefWords'
import { longWords, planSportWords } from '../planning/planWords'
import { brickWords } from '../planning/sessionWords'
import { standingAlone, weekdayNow } from '../planning/words'
import {
  ledeFor,
  preferencesLedeWords,
  preferencesWords,
} from './preferencesWords'
import { useReturnFocus } from './returnFocus'
import { sectionName, type SectionId } from './sections'
import styles from './settings.module.css'
import { settingsWords } from './settingsWords'
import { WEEKDAYS } from './weekdays'

/** Where easy rides are done, in the order it is offered. */
const EASY_RIDES: readonly EasyRides[] = ['trainer', 'outdoor']

/** A weekday where it stands alone: a label, an option or a figure. */
const weekdayAlone = (day: Weekday) => standingAlone(weekdayNow(day))

/**
 * The kinds of brick in the order they are offered, with the sports of their
 * legs: a kind is offered when the athlete practices all of them.
 */
const BRICK_KINDS: readonly {
  kind: BrickKind
  legs: readonly PracticedSport[]
}[] = [
  { kind: 'bike_run', legs: ['bike', 'run'] },
  { kind: 'swim_bike', legs: ['swim', 'bike'] },
  { kind: 'swim_run', legs: ['swim', 'run'] },
  { kind: 'swim_bike_run', legs: ['swim', 'bike', 'run'] },
]

/** The brick days in weekday order, Monday first, as they are sent. */
const inWeekdayOrder = (bricks: Bricks): Bricks =>
  Object.fromEntries(
    WEEKDAYS.flatMap((day) => {
      const kind = bricks[day]
      return kind === undefined ? [] : [[day, kind]]
    }),
  )

/**
 * The split as it is sent, an object of sport to percent, from the list the
 * server answers; null for none. When the split's part is hidden it is sent
 * back as stored, so that a save never clears it.
 */
const splitSent = (split: Preferences['split']): PreferencesSent['split'] =>
  split === null
    ? null
    : Object.fromEntries(split.map(({ sport, percent }) => [sport, percent]))

/**
 * The bricks are shown only to an athlete of two sports or more, and so is
 * the athlete's own split.
 */
const showsBricks = (sports: readonly PracticedSport[]) => sports.length >= 2

/** The days ticked, in weekday order, Monday first, as they are sent. */
const doublesTicked = (
  doubles: readonly Weekday[],
  day: Weekday,
  ticked: boolean,
): Weekday[] =>
  WEEKDAYS.filter((one) => (one === day ? ticked : doubles.includes(one)))

/**
 * A share as typed, as it is sent: the number typed. A number field holds
 * only a number or nothing, and Save waits while one holds nothing; were it
 * anything else, 0 goes, for the server to refuse in its sentence.
 */
function shareSent(text: string): number {
  const read = Number(text.trim())
  return Number.isFinite(read) ? read : 0
}

/**
 * How the athlete likes their week to go: the day of the long ride, a rest
 * day, where easy rides are done, for an athlete who runs the day of the long
 * run and, for one of two sports or more, the days of the bricks (spec 3 and
 * 4.4), and the double threshold days when the methodology chosen plans them,
 * as the server says (`doubles_offered`).
 *
 * The server says whether they can be: the form sends what is chosen, and
 * shows the server's sentence when it cannot.
 */
export function PreferencesSection() {
  const words = useWords(preferencesWords)
  const ledes = useWords(preferencesLedeWords)
  const headingId = useId()
  const heading = useRef<HTMLHeadingElement>(null)
  const asked = usePreferences()
  // The long run's day only for an athlete who runs, as the run's thresholds
  // (step 8 of stage 3). Until the profile is read, or when it cannot be, it
  // is not shown; the form sends what is stored all the same.
  const sports = useProfile().data?.sports ?? []
  const runs = sports.includes('run')
  const doublesShown = asked.data?.doubles_offered === true
  const lede = ledes[ledeFor(runs, showsBricks(sports), doublesShown)]

  return (
    <section
      id={'preferences' satisfies SectionId}
      aria-labelledby={headingId}
      className={styles.section}
    >
      <h2 ref={heading} id={headingId} className={styles.heading} tabIndex={-1}>
        {sectionName('preferences')}
      </h2>
      <p className={styles.lede}>{lede}</p>
      <p className={styles.ledeNote}>{words.whatReadsThem}</p>
      {asked.isPending ? (
        <Pending />
      ) : asked.isError ? (
        <Problem
          error={asked.error}
          retrying={asked.isFetching}
          onRetry={() => void asked.refetch()}
        />
      ) : !asked.data.athlete ? (
        <p className={styles.note}>{words.importFirst}</p>
      ) : (
        <Standing
          preferences={asked.data}
          runs={runs}
          sports={sports}
          heading={heading}
        />
      )}
    </section>
  )
}

/**
 * What stands in the form: the choices as made, and how many times it was
 * opened. `split` is the split as stored, sent while its part is hidden or
 * untouched; `splitOn` and `shares` are its part's, as typed, by sport, and
 * `splitTouched` says whether the box was turned or a share typed since the
 * form opened: only then is the split sent as the part shows it.
 */
interface Draft extends PreferencesSent {
  splitOn: boolean
  splitTouched: boolean
  shares: Partial<Record<PracticedSport, string>>
  opened: number
}

/** The preferences as stored, and the form they are changed in. */
function Standing({
  preferences,
  runs,
  sports,
  heading,
}: {
  preferences: Preferences
  /** Whether the profile names the run: the long run's day is shown only then. */
  runs: boolean
  /** The sports practiced: the bricks are shown only for two or more. */
  sports: PracticedSport[]
  /** The section's heading: where the focus goes when nothing nearer is there. */
  heading: RefObject<HTMLHeadingElement | null>
}) {
  const words = useWords(preferencesWords)
  const { saved } = useWords(settingsWords)
  const long = useWords(longWords)
  const places = useWords(environmentWords)
  const bricks = useWords(brickWords)
  const sportNames = useWords(planSportWords)
  const client = useQueryClient()
  const changeButton = useRef<HTMLButtonElement>(null)
  const [draft, setDraft] = useState<Draft | null>(null)
  const [sending, setSending] = useState(false)
  const [failure, setFailure] = useState<unknown>(null)
  const [done, setDone] = useState(false)
  const returnFocus = useReturnFocus(preferencesKey, preferences)
  // The bricks only for an athlete of two sports or more. Until the profile
  // is read, or when it cannot be, they are not shown; the form sends what
  // is stored all the same.
  const bricksShown = showsBricks(sports)
  const stored = WEEKDAYS.flatMap((day) => {
    const kind = preferences.bricks[day]
    return kind === undefined ? [] : [{ day, kind }]
  })
  // The split's part goes with the bricks: shown to an athlete of two sports
  // or more, and otherwise the stored split is sent back as it is.
  const splitShown = bricksShown
  const dayInWords = (day: Weekday | null) =>
    day === null ? words.noPreference : weekdayAlone(day)
  /** The form closes: the focus goes back to the button that opens it. */
  const closed = () =>
    returnFocus(
      () => changeButton.current,
      () => heading.current,
    )

  const open = () => {
    setDraft((before) => ({
      long_ride_day: preferences.long_ride_day,
      rest_day: preferences.rest_day,
      easy_rides: preferences.easy_rides,
      // Kept when it is not shown, so that a save never clears it.
      long_run_day: preferences.long_run_day,
      // Kept when they are not shown, likewise.
      bricks: preferences.bricks,
      // Sent as stored while its part is not shown, likewise.
      split: splitSent(preferences.split),
      // Sent as stored while their part is not shown, so a save never clears
      // them.
      doubles: preferences.doubles,
      // On when the plan reads the split stored; off with none, and off for
      // a split the plan does not read, which is kept unless the part is
      // changed. The fields start from the split read, and otherwise from
      // where the server says a split starts.
      splitOn: preferences.split !== null && preferences.split_read,
      splitTouched: false,
      shares: Object.fromEntries(
        (preferences.split_read && preferences.split !== null
          ? preferences.split
          : preferences.split_start
        ).map(({ sport, percent }) => [sport, String(percent)]),
      ),
      opened: (before?.opened ?? 0) + 1,
    }))
    setFailure(null)
    setDone(false)
  }

  const cancel = () => {
    setDraft(null)
    setFailure(null)
    closed()
  }

  async function save(event: FormEvent) {
    event.preventDefault()
    if (draft === null) return
    setSending(true)
    setFailure(null)
    try {
      const now = await savePreferences({
        long_ride_day: draft.long_ride_day,
        rest_day: draft.rest_day,
        easy_rides: draft.easy_rides,
        long_run_day: draft.long_run_day,
        bricks: inWeekdayOrder(draft.bricks),
        // The split as stored unless its part is shown and was changed, so
        // a save never changes a split the athlete did not touch.
        split: !(splitShown && draft.splitTouched)
          ? draft.split
          : draft.splitOn
            ? Object.fromEntries(
                sports.map((sport) => [
                  sport,
                  shareSent(draft.shares[sport] ?? ''),
                ]),
              )
            : null,
        doubles: draft.doubles,
      })
      // Show what the server answers: the preferences as they then stand.
      client.setQueryData<Preferences>(preferencesKey, now)
      // Easy rides outdoors need an LTHR.
      askPlanAgain(client)
      setDone(true)
      setDraft(null)
      closed()
    } catch (error) {
      setFailure(error)
    } finally {
      setSending(false)
    }
  }

  return (
    <>
      {draft === null ? (
        <>
          <Figures
            label={words.yours}
            figures={[
              {
                name: long.bike,
                value: dayInWords(preferences.long_ride_day),
              },
              { name: words.restDay, value: dayInWords(preferences.rest_day) },
              ...(runs
                ? [
                    {
                      name: long.run,
                      value: dayInWords(preferences.long_run_day),
                    },
                  ]
                : []),
              {
                name: words.easyRides,
                value: places[preferences.easy_rides],
              },
            ]}
          />
          <p className={styles.wish}>{words.restDayIsAWish}</p>
          {runs && <p className={styles.wish}>{words.longRunDay}</p>}
          {bricksShown &&
            (stored.length === 0 ? (
              <p className={styles.wish}>{words.noBrickAnyDay}</p>
            ) : (
              <Figures
                label={words.yourBricks}
                figures={stored.map(({ day, kind }) => ({
                  name: weekdayAlone(day),
                  value: bricks[kind],
                }))}
              />
            ))}
          {bricksShown && <p className={styles.wish}>{words.whatABrickIs}</p>}
          {bricksShown && <p className={styles.wish}>{words.brickDay}</p>}
          {splitShown && (
            <>
              <h3 className={`${styles.subheading} ${styles.splitHeading}`}>
                {words.ownSplit}
              </h3>
              <p className={styles.wish}>{words.whatTheSplitIs}</p>
              {preferences.split === null ? (
                <p className={styles.wish}>{words.noSplit}</p>
              ) : (
                // Apart from the button under it, as the lines of the other parts are.
                <div className={styles.splitShares}>
                  <Figures
                    label={words.ownSplit}
                    figures={preferences.split.map(({ sport, percent }) => ({
                      name: sportNames[sport],
                      value: formatPercent(percent),
                    }))}
                  />
                </div>
              )}
              {preferences.split !== null && !preferences.split_read && (
                <p className={styles.wish}>{words.splitNotRead}</p>
              )}
            </>
          )}
          {preferences.doubles_offered && (
            <>
              <h3 className={`${styles.subheading} ${styles.splitHeading}`}>
                {words.doubleDays}
              </h3>
              <p className={styles.wish}>{words.whatADoubleDayIs}</p>
              <p className={styles.wish}>
                {preferences.doubles.length === 0
                  ? words.noDoubleDay
                  : words.yourDoubleDays(preferences.doubles.map(weekdayNow))}
              </p>
            </>
          )}
          <button
            ref={changeButton}
            type="button"
            className="button"
            onClick={open}
          >
            {words.change}
          </button>
        </>
      ) : (
        <PreferencesForm
          draft={draft}
          runs={runs}
          sports={bricksShown ? sports : null}
          splitRules={preferences.split_rules}
          notRead={preferences.split !== null && !preferences.split_read}
          doublesShown={preferences.doubles_offered}
          sending={sending}
          failure={failure}
          onType={(changes) =>
            setDraft((before) => before && { ...before, ...changes })
          }
          onSave={(event) => void save(event)}
          onCancel={cancel}
        />
      )}
      <p role="status" className={styles.confirmed}>
        {done ? saved : null}
      </p>
    </>
  )
}

/**
 * The one form the preferences are changed in. It checks nothing itself: the
 * same day for the long ride and the rest day, a long run the day after the
 * long ride, or a brick on the rest day, is sent, and the server says why it
 * cannot be.
 */
function PreferencesForm({
  draft,
  runs,
  sports,
  splitRules,
  notRead,
  doublesShown,
  sending,
  failure,
  onType,
  onSave,
  onCancel,
}: {
  draft: Draft
  /** Whether the long run's day is shown, and so can be changed. */
  runs: boolean
  /** The sports practiced when the bricks and the split are shown, and null when not. */
  sports: PracticedSport[] | null
  /** What a split is held to, for the hint: the server's. */
  splitRules: Preferences['split_rules']
  /** A split is stored that the plan does not read: it is kept unless the part is changed. */
  notRead: boolean
  /** Whether the double threshold days are offered, as the server says, and so can be changed. */
  doublesShown: boolean
  sending: boolean
  failure: unknown
  onType: (changes: Partial<Draft>) => void
  onSave: (event: FormEvent) => void
  onCancel: () => void
}) {
  const words = useWords(preferencesWords)
  const shared = useWords(settingsWords)
  const long = useWords(longWords)
  const places = useWords(environmentWords)
  const kinds = useWords(brickWords)
  const brief = useWords(briefWords)
  const shareFields = useWords(sportInPercentWords)
  const longRideId = useId()
  const restDayId = useId()
  const restHintId = useId()
  const longRunId = useId()
  const longRunHintId = useId()
  const easyName = useId()
  const bricksId = useId()
  const bricksHintId = useId()
  const sharesId = useId()
  const splitIsId = useId()
  const splitHintId = useId()
  const doublesHintId = useId()
  // Save waits while the split is on and a share is empty, as Settings holds
  // Save while a day or a time is empty; nothing else of the split is checked.
  const splitHeld =
    sports !== null &&
    draft.splitOn &&
    sports.some((sport) => (draft.shares[sport] ?? '').trim() === '')

  const days = (
    <>
      <option value="">{words.noPreference}</option>
      {WEEKDAYS.map((day) => (
        <option key={day} value={day}>
          {weekdayAlone(day)}
        </option>
      ))}
    </>
  )
  const chosen = (value: string) => (value === '' ? null : (value as Weekday))

  return (
    <form
      key={draft.opened}
      aria-label={words.change}
      className={styles.confirming}
      noValidate
      onSubmit={onSave}
    >
      <div className={styles.field}>
        <label htmlFor={longRideId}>{long.bike}</label>
        <select
          id={longRideId}
          className={`${styles.input} ${styles.select}`}
          autoFocus
          value={draft.long_ride_day ?? ''}
          onChange={(event) =>
            onType({ long_ride_day: chosen(event.target.value) })
          }
        >
          {days}
        </select>
      </div>
      <div className={styles.field}>
        <label htmlFor={restDayId}>{words.restDay}</label>
        <select
          id={restDayId}
          className={`${styles.input} ${styles.select}`}
          value={draft.rest_day ?? ''}
          aria-describedby={restHintId}
          onChange={(event) => onType({ rest_day: chosen(event.target.value) })}
        >
          {days}
        </select>
        <p id={restHintId} className={styles.hint}>
          {words.aWish}
        </p>
      </div>
      {runs && (
        <div className={styles.field}>
          <label htmlFor={longRunId}>{long.run}</label>
          <select
            id={longRunId}
            className={`${styles.input} ${styles.select}`}
            value={draft.long_run_day ?? ''}
            aria-describedby={longRunHintId}
            onChange={(event) =>
              onType({ long_run_day: chosen(event.target.value) })
            }
          >
            {days}
          </select>
          <p id={longRunHintId} className={styles.hint}>
            {words.longRunDay}
          </p>
        </div>
      )}
      {sports !== null && (
        <fieldset
          className={`${styles.priorities} ${styles.whole}`}
          aria-describedby={bricksHintId}
        >
          <legend>{words.bricks}</legend>
          <div id={bricksHintId}>
            <p className={styles.hint}>{words.whatABrickIs}</p>
            <p className={styles.hint}>{words.brickDay}</p>
            <p className={styles.hint}>{words.brickAlone}</p>
            <p className={styles.hint}>{words.brickPlanned}</p>
          </div>
          <div className={styles.bricks}>
            {WEEKDAYS.map((day) => {
              const stored = draft.bricks[day]
              // The kinds of the sports practiced, and the one stored even
              // when it is not among them, so that nothing stored is lost.
              const offered = BRICK_KINDS.filter(
                ({ kind, legs }) =>
                  kind === stored || legs.every((leg) => sports.includes(leg)),
              )
              const id = `${bricksId}-${day}`
              return (
                <div key={day} className={styles.brick}>
                  <label htmlFor={id}>{weekdayAlone(day)}</label>
                  <select
                    id={id}
                    className={`${styles.input} ${styles.select}`}
                    value={stored ?? ''}
                    onChange={(event) => {
                      const { [day]: _left, ...others } = draft.bricks
                      const kind = event.target.value
                      onType({
                        bricks:
                          kind === ''
                            ? others
                            : { ...others, [day]: kind as BrickKind },
                      })
                    }}
                  >
                    <option value="">{words.none}</option>
                    {offered.map(({ kind }) => (
                      <option key={kind} value={kind}>
                        {kinds[kind]}
                      </option>
                    ))}
                  </select>
                </div>
              )
            })}
          </div>
        </fieldset>
      )}
      {sports !== null && (
        <fieldset
          className={`${styles.priorities} ${styles.whole}`}
          aria-describedby={splitIsId}
        >
          <legend>{words.ownSplit}</legend>
          <p id={splitIsId} className={styles.hint}>
            {words.whatTheSplitIs}
          </p>
          <label className={styles.splitSwitch}>
            <input
              type="checkbox"
              checked={draft.splitOn}
              onChange={(event) =>
                onType({ splitOn: event.target.checked, splitTouched: true })
              }
            />
            {words.setOwnSplit}
          </label>
          {draft.splitOn ? (
            <>
              <p id={splitHintId} className={styles.hint}>
                {brief.splitRule(
                  formatPercent(splitRules.step),
                  formatPercent(splitRules.least),
                  formatPercent(100),
                )}
              </p>
              <div className={styles.bricks}>
                {sports.map((sport) => {
                  const id = `${sharesId}-${sport}`
                  return (
                    <div key={sport} className={styles.brick}>
                      <label htmlFor={id}>{shareFields[sport]}</label>
                      <input
                        id={id}
                        className={styles.input}
                        type="number"
                        inputMode="numeric"
                        step={1}
                        value={draft.shares[sport] ?? ''}
                        aria-describedby={splitHintId}
                        onChange={(event) =>
                          onType({
                            shares: {
                              ...draft.shares,
                              [sport]: event.target.value,
                            },
                            splitTouched: true,
                          })
                        }
                      />
                    </div>
                  )
                })}
              </div>
            </>
          ) : (
            <p className={styles.hint}>
              {notRead ? words.splitKept : words.splitOff}
            </p>
          )}
        </fieldset>
      )}
      {doublesShown && (
        <fieldset
          className={`${styles.priorities} ${styles.whole}`}
          aria-describedby={doublesHintId}
        >
          <legend>{words.doubleDays}</legend>
          <p id={doublesHintId} className={styles.hint}>
            {words.whatADoubleDayIs}
          </p>
          <div className={styles.choices}>
            {WEEKDAYS.map((day) => (
              <label key={day} className={styles.choice}>
                <input
                  type="checkbox"
                  checked={draft.doubles.includes(day)}
                  onChange={(event) =>
                    onType({
                      doubles: doublesTicked(
                        draft.doubles,
                        day,
                        event.target.checked,
                      ),
                    })
                  }
                />
                {weekdayAlone(day)}
              </label>
            ))}
          </div>
        </fieldset>
      )}
      <fieldset className={`${styles.priorities} ${styles.whole}`}>
        <legend>{words.easyRides}</legend>
        <div className={styles.choices}>
          {EASY_RIDES.map((where) => (
            <label key={where} className={styles.choice}>
              <input
                type="radio"
                name={easyName}
                value={where}
                checked={draft.easy_rides === where}
                onChange={() => onType({ easy_rides: where })}
              />
              {places[where]}
            </label>
          ))}
        </div>
      </fieldset>
      <div className={styles.confirmingButtons}>
        <button
          type="submit"
          className="button"
          disabled={sending || splitHeld}
        >
          {shared.save}
        </button>
        <button
          type="button"
          className={styles.quiet}
          disabled={sending}
          onClick={onCancel}
        >
          {shared.cancel}
        </button>
      </div>
      {failure !== null && (
        <p role="alert" className={styles.failure}>
          {explain(failure)}
        </p>
      )}
    </form>
  )
}
