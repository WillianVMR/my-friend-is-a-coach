import { useQueryClient } from '@tanstack/react-query'
import {
  useId,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
  type RefObject,
} from 'react'
import { explain } from '../../api/explain'
import { methodologiesKey } from '../../api/methodologies'
import {
  changeEvent,
  changeMarker,
  goalsKey,
  setEvent,
  setMarker,
  useGoals,
  type Goal,
  type Goals,
  type GoalState,
} from '../../api/goals'
import { Figures, type Figure } from '../../components/Figures'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { formatDay, formatDayInFull, formatKilometres } from '../../format'
import { EventForm } from './EventForm'
import {
  givenBack,
  newEvent,
  sent,
  storedEvent,
  type EventDraft,
} from './eventDraft'
import {
  DISCIPLINE_NAMES,
  focusBlockSentence,
  FORMAT_NAMES,
  LEG_NAMES,
  lighterDaysInWords,
  markerName,
  notPracticedSentence,
  nowSentence,
  REACHED,
  sportName,
  targetSentence,
  testWeekSentence,
} from './goalWords'
import { Legs } from './Legs'
import { MarkerForm } from './MarkerForm'
import {
  markerGivenBack,
  markerSent,
  newMarker,
  storedMarker,
  withLength,
  type MarkerDraft,
} from './markerDraft'
import { useReturnFocus } from './returnFocus'
import type { SectionId } from './sections'
import styles from './settings.module.css'

/** What an earlier goal is, in words. The server says which. */
const STATES: Record<GoalState, string> = {
  in_force: 'in force',
  past: 'past',
  set_aside: 'set aside',
}

/** What the section says after a write went through. */
type Done = 'Saved.' | 'Set aside.' | 'Taken back.'

/**
 * The athlete's goal: the event they train for or the threshold they raise
 * (a marker goal), or a base when there is neither, and the goals before it
 * (spec 3.2 and 4.4).
 *
 * The server says everything that is worked out here: whether a goal is in
 * force, past or may be taken back, a marker goal's block, test week and
 * whether its target is reached, and whether what was typed can be a goal.
 */
export function GoalSection() {
  const headingId = useId()
  const heading = useRef<HTMLHeadingElement>(null)
  const asked = useGoals()

  return (
    <section
      id={'goal' satisfies SectionId}
      aria-labelledby={headingId}
      className={styles.section}
    >
      <h2 ref={heading} id={headingId} className={styles.heading} tabIndex={-1}>
        Goal
      </h2>
      <p className={styles.lede}>
        What you train for: one event or one marker goal at a time, or a base
        when there is neither.
      </p>
      <p className={styles.ledeNote}>
        The plan generated on Planning reads the goal.
      </p>
      {asked.isPending ? (
        <Pending />
      ) : asked.isError ? (
        <Problem
          error={asked.error}
          retrying={asked.isFetching}
          onRetry={() => void asked.refetch()}
        />
      ) : asked.data.today === null || asked.data.in_force === null ? (
        <p className={styles.note}>
          Import the history first, under Intervals.icu above: a goal belongs to
          an athlete, and there is none before anything has come in.
        </p>
      ) : (
        <Standing
          goals={asked.data}
          today={asked.data.today}
          inForce={asked.data.in_force}
          heading={heading}
        />
      )}
    </section>
  )
}

/** The form that is open, of one kind or the other: never both. */
type Open =
  { kind: 'event'; draft: EventDraft } | { kind: 'marker'; draft: MarkerDraft }

/** What a write that did not go through was, so that its sentence stands beside it. */
interface Refusal {
  id: string
  error: unknown
}

function Standing({
  goals,
  today,
  inForce,
  heading,
}: {
  goals: Goals
  /** Today on the athlete's calendar, as the server says. */
  today: string
  /** The event or the marker goal in force, or the base. */
  inForce: Goal
  /** The section's heading: where the focus goes when nothing nearer is there. */
  heading: RefObject<HTMLHeadingElement | null>
}) {
  const client = useQueryClient()
  // The button that opens the form: Set an event, or Change once there is a goal.
  const opener = useRef<HTMLButtonElement>(null)
  // Set a marker goal, beside Set an event while the base is in force.
  const markerOpener = useRef<HTMLButtonElement>(null)
  const returnFocus = useReturnFocus(goalsKey, goals)
  /**
   * The form closes, or the button pressed is gone: the focus goes to the
   * button that opens a form now, `first` when it is there.
   */
  const closed = (first?: RefObject<HTMLButtonElement | null>) =>
    returnFocus(
      () => first?.current ?? null,
      () => opener.current,
      () => heading.current,
    )
  const [draft, setDraft] = useState<Open | null>(null)
  const [sending, setSending] = useState(false)
  const [failure, setFailure] = useState<unknown>(null)
  const [refusal, setRefusal] = useState<Refusal | null>(null)
  const [done, setDone] = useState<Done | null>(null)
  const earlierId = useId()

  const open = (next: (opened: number) => Open) => {
    setDraft((before) => next((before?.draft.opened ?? 0) + 1))
    setFailure(null)
    setRefusal(null)
    setDone(null)
  }

  const cancel = () => {
    const kind = draft?.kind
    setDraft(null)
    setFailure(null)
    closed(kind === 'marker' ? markerOpener : undefined)
  }

  /** Show what the server answers: the goals as they then stand. */
  const took = (now: Goals, said: Done) => {
    client.setQueryData<Goals>(goalsKey, now)
    // Whether the methodology chosen is meant for the goal is the server's,
    // and the goal has changed.
    void client.invalidateQueries({ queryKey: methodologiesKey })
    setDone(said)
  }

  async function save(event: FormEvent) {
    event.preventDefault()
    if (draft === null) return
    setSending(true)
    setFailure(null)
    try {
      let now: Goals
      if (draft.kind === 'marker') {
        const said = markerSent(draft.draft)
        now =
          draft.draft.id === null
            ? await setMarker(said)
            : await changeMarker(draft.draft.id, { ...said, status: 'active' })
      } else {
        const said = sent(draft.draft)
        now =
          draft.draft.id === null
            ? await setEvent(said)
            : await changeEvent(draft.draft.id, { ...said, status: 'active' })
      }
      took(now, 'Saved.')
      setDraft(null)
      closed()
    } catch (error) {
      setFailure(error)
    } finally {
      setSending(false)
    }
  }

  /** Set a goal aside, or take one back: the goal as the server gave it, with its new status. */
  async function move(goal: Goal, status: 'active' | 'set_aside') {
    if (goal.id === null) return
    setSending(true)
    setRefusal(null)
    setDone(null)
    try {
      const marker = goal.type === 'marker'
      const now = marker
        ? await changeMarker(goal.id, { ...markerGivenBack(goal), status })
        : await changeEvent(goal.id, { ...givenBack(goal), status })
      took(now, status === 'set_aside' ? 'Set aside.' : 'Taken back.')
      // The button pressed is gone: the one that sets a goal of its kind, or
      // Change, stands in its place.
      closed(marker ? markerOpener : undefined)
    } catch (error) {
      setRefusal({ id: goal.id, error })
    } finally {
      setSending(false)
    }
  }

  const form =
    draft === null ? null : draft.kind === 'marker' ? (
      <MarkerForm
        draft={draft.draft}
        today={today}
        lastDay={goals.last_day}
        bounds={goals.bounds}
        sending={sending}
        failure={failure}
        onType={(changes) =>
          setDraft((before) =>
            before?.kind === 'marker'
              ? { kind: 'marker', draft: { ...before.draft, ...changes } }
              : before,
          )
        }
        onLength={(weeks) =>
          setDraft((before) =>
            before?.kind === 'marker'
              ? {
                  kind: 'marker',
                  draft: {
                    ...before.draft,
                    ...withLength(before.draft, weeks, goals.test_days),
                  },
                }
              : before,
          )
        }
        onSave={(event) => void save(event)}
        onCancel={cancel}
      />
    ) : (
      <EventForm
        draft={draft.draft}
        today={today}
        lastDay={goals.last_day}
        formats={goals.formats}
        lightDays={goals.bounds.light_days}
        sending={sending}
        failure={failure}
        onType={(changes) =>
          setDraft((before) =>
            before?.kind === 'event'
              ? { kind: 'event', draft: { ...before.draft, ...changes } }
              : before,
          )
        }
        onSave={(event) => void save(event)}
        onCancel={cancel}
      />
    )
  const refused = (id: string | null) =>
    refusal !== null && refusal.id === id ? (
      <p role="alert" className={styles.failure}>
        {explain(refusal.error)}
      </p>
    ) : null

  return (
    <>
      {inForce.type === 'base' ? (
        <div className={styles.goal}>
          <p className={styles.goalSays}>
            No event or marker goal is set. The plan follows a base: structured
            training with no event in sight.
          </p>
          {form ?? (
            <div className={styles.goalButtons}>
              <button
                ref={opener}
                type="button"
                className="button"
                onClick={() =>
                  open((opened) => ({
                    kind: 'event',
                    draft: newEvent(opened, goals.bounds.light_days.default),
                  }))
                }
              >
                Set an event
              </button>
              <button
                ref={markerOpener}
                type="button"
                className="button"
                onClick={() =>
                  open((opened) => ({
                    kind: 'marker',
                    draft: newMarker(opened, goals.bounds, goals.test_days),
                  }))
                }
              >
                Set a marker goal
              </button>
            </div>
          )}
        </div>
      ) : (
        <InForce
          name={goalName(inForce)}
          details={
            inForce.type === 'marker' ? (
              <MarkerDetails goal={inForce} />
            ) : (
              <EventDetails event={inForce} />
            )
          }
          form={form}
          sending={sending}
          refusal={refused(inForce.id)}
          opener={opener}
          onChange={() =>
            open((opened) =>
              inForce.type === 'marker'
                ? {
                    kind: 'marker',
                    draft: storedMarker(inForce, opened, goals.bounds),
                  }
                : {
                    kind: 'event',
                    draft: storedEvent(
                      inForce,
                      opened,
                      goals.bounds.light_days.default,
                    ),
                  },
            )
          }
          onSetAside={() => void move(inForce, 'set_aside')}
        />
      )}

      <p role="status" className={styles.confirmed}>
        {done}
      </p>

      {goals.earlier.length > 0 && (
        <div className={styles.block}>
          <h3 id={earlierId} className={styles.subheading}>
            Earlier goals
          </h3>
          <ul aria-labelledby={earlierId} className={styles.events}>
            {goals.earlier.map((one) => (
              <li key={one.id} className={styles.candidate}>
                <span className={styles.thresholdName}>{goalName(one)}</span>
                <span className={`${styles.holds} ${styles.since}`}>
                  {whatItWas(one)}
                  {one.date === null
                    ? ''
                    : one.type === 'marker'
                      ? `test day ${formatDay(one.date)}, `
                      : `${formatDay(one.date)}, `}
                  {one.light_days === null
                    ? ''
                    : `${lighterDaysInWords(one.light_days)}, `}
                  {STATES[one.state]}
                </span>
                {one.can_take_back && (
                  <button
                    type="button"
                    className={`${styles.quiet} ${styles.act}`}
                    disabled={sending}
                    onClick={() => void move(one, 'active')}
                  >
                    {/* The space stands outside the hidden part, or the name runs together. */}
                    {'Take back '}
                    <span className={styles.unseen}>{goalName(one)}</span>
                  </button>
                )}
                {refused(one.id)}
              </li>
            ))}
          </ul>
        </div>
      )}
    </>
  )
}

/** A goal by its name: an event's own, a marker goal's by its threshold ("Raise your FTP"). */
function goalName(goal: Goal): string {
  if (goal.type === 'marker' && goal.marker !== null) {
    return markerName(goal.marker)
  }
  return goal.name ?? ''
}

/** The goal in force: what it is, and the ways to change it or set it aside. */
function InForce({
  name,
  details,
  form,
  sending,
  refusal,
  opener,
  onChange,
  onSetAside,
}: {
  name: string
  /** What the goal is, below its name. */
  details: ReactNode
  /** The open form, while the goal is being changed. */
  form: ReactNode
  sending: boolean
  /** The server's sentence, when setting it aside was refused. */
  refusal: ReactNode
  /** Held by Change, which opens the form. */
  opener: RefObject<HTMLButtonElement | null>
  onChange: () => void
  onSetAside: () => void
}) {
  const nameId = useId()

  return (
    <div role="group" aria-labelledby={nameId} className={styles.goal}>
      <h3 id={nameId} className={styles.eventName}>
        {name}
      </h3>
      {details}
      {form ?? (
        <div className={styles.goalButtons}>
          <button
            ref={opener}
            type="button"
            className="button"
            disabled={sending}
            onClick={onChange}
          >
            Change
          </button>
          <button
            type="button"
            className={styles.quiet}
            disabled={sending}
            onClick={onSetAside}
          >
            Set aside
          </button>
        </div>
      )}
      {refusal}
    </div>
  )
}

/** The event in force: its figures, and the sports the profile does not name. */
function EventDetails({ event }: { event: Goal }) {
  const figures: Figure[] = []
  if (event.date !== null) {
    figures.push({ name: 'Day', value: formatDayInFull(event.date) })
  }
  if (event.discipline !== null) {
    figures.push({
      name: 'Discipline',
      value: DISCIPLINE_NAMES[event.discipline],
    })
  }
  if (event.format !== null) {
    figures.push({ name: 'Format', value: FORMAT_NAMES[event.format] })
  }
  // A triathlon's legs, in race order, then its distance: the legs added up by the server.
  for (const { leg, name } of LEG_NAMES) {
    if (event.legs !== null) {
      figures.push({ name, value: formatKilometres(event.legs[leg]) })
    }
  }
  if (event.distance_km !== null) {
    figures.push({
      name: 'Distance',
      value: formatKilometres(event.distance_km),
    })
  }
  if (event.duration !== null) {
    // As the server writes it: hours and minutes, "5:30".
    figures.push({ name: 'Duration', value: event.duration })
  }
  if (event.priority !== null) {
    // A B event says its lighter days beside its letter: "B, 3 lighter days before".
    figures.push({
      name: 'Priority',
      value:
        event.light_days === null
          ? event.priority
          : `${event.priority}, ${lighterDaysInWords(event.light_days)}`,
    })
  }
  const notPracticed = notPracticedSentence(event.not_practiced)

  return (
    <>
      <Figures label="The event" figures={figures} />
      {notPracticed !== null && (
        <p className={styles.notPracticed}>{notPracticed}</p>
      )}
    </>
  )
}

/**
 * The marker goal in force: its sport, its test week, its block, its target
 * beside the threshold now and the server's verdict, and the sports the
 * profile does not name, which is what says the plan does not read it (step
 * 16 of stage 3, part 2: a marker goal of a sport planned is planned). Every
 * day, number and verdict is the server's.
 */
function MarkerDetails({ goal }: { goal: Goal }) {
  const sport = goal.sports[0]
  const notPracticed = notPracticedSentence(goal.not_practiced)
  const target =
    goal.marker === null || goal.target === null
      ? null
      : [
          targetSentence(goal.marker, goal.target),
          ...(goal.threshold_now === null
            ? []
            : [nowSentence(goal.marker, goal.threshold_now)]),
          ...(goal.reached === true ? [REACHED] : []),
        ].join(' ')

  return (
    <>
      {sport !== undefined && (
        <Figures
          label="The marker goal"
          figures={[{ name: 'Sport', value: sportName(sport) }]}
        />
      )}
      <div className={styles.markerSays}>
        {goal.test_week_first_day !== null &&
          goal.test_week_last_day !== null && (
            <p>
              {testWeekSentence(
                goal.test_week_first_day,
                goal.test_week_last_day,
              )}
            </p>
          )}
        {goal.focus_weeks !== null && goal.block_first_day !== null && (
          <p>{focusBlockSentence(goal.focus_weeks, goal.block_first_day)}</p>
        )}
        {target !== null && <p>{target}</p>}
        {notPracticed !== null && (
          <p className={styles.notPracticed}>{notPracticed}</p>
        )}
      </div>
    </>
  )
}

/**
 * What an earlier goal was, before its day: an event's discipline, and a
 * triathlon's format and legs, "Triathlon, Olympic (swim 1.5 km, ride 40 km,
 * run 10 km), "; a marker goal's sport, "Bike, ".
 */
function whatItWas(goal: Goal): ReactNode {
  if (goal.type === 'marker') {
    const sport = goal.sports[0]
    return sport === undefined ? '' : `${sportName(sport)}, `
  }
  if (goal.discipline === null) return ''
  const discipline = DISCIPLINE_NAMES[goal.discipline]
  if (goal.format === null) return `${discipline}, `
  return (
    <>
      {`${discipline}, ${FORMAT_NAMES[goal.format]}`}
      {goal.legs !== null && (
        <>
          {' ('}
          <Legs legs={goal.legs} />
          {')'}
        </>
      )}
      {', '}
    </>
  )
}
