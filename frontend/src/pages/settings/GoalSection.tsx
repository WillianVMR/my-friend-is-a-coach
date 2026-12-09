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
import {
  changeEvent,
  goalsKey,
  setEvent,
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
  FORMAT_NAMES,
  LEG_NAMES,
  lighterDaysInWords,
  notPracticedSentence,
} from './goalWords'
import { Legs } from './Legs'
import { useReturnFocus } from './returnFocus'
import type { SectionId } from './sections'
import styles from './settings.module.css'

/** What an earlier event is, in words. The server says which. */
const STATES: Record<GoalState, string> = {
  in_force: 'in force',
  past: 'past',
  set_aside: 'set aside',
}

/** What the section says after a write went through. */
type Done = 'Saved.' | 'Set aside.' | 'Taken back.'

/**
 * The athlete's goal: the event they train for, or a base when there is none,
 * and the events before it (spec 3.2 and 4.4).
 *
 * The server says everything that is worked out here: whether an event is in
 * force, past or may be taken back, and whether what was typed can be one.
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
        What you train for: one event at a time, or a base when there is no
        event.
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
  /** The event in force, or the base. */
  inForce: Goal
  /** The section's heading: where the focus goes when nothing nearer is there. */
  heading: RefObject<HTMLHeadingElement | null>
}) {
  const client = useQueryClient()
  // The button that opens the form: Set an event, or Change once there is one.
  const opener = useRef<HTMLButtonElement>(null)
  const returnFocus = useReturnFocus(goalsKey, goals)
  /** The form closes: the focus goes to the button that opens it now. */
  const closed = () =>
    returnFocus(
      () => opener.current,
      () => heading.current,
    )
  const [draft, setDraft] = useState<EventDraft | null>(null)
  const [sending, setSending] = useState(false)
  const [failure, setFailure] = useState<unknown>(null)
  const [refusal, setRefusal] = useState<Refusal | null>(null)
  const [done, setDone] = useState<Done | null>(null)
  const earlierId = useId()

  const open = (next: (opened: number) => EventDraft) => {
    setDraft((before) => next((before?.opened ?? 0) + 1))
    setFailure(null)
    setRefusal(null)
    setDone(null)
  }

  const cancel = () => {
    setDraft(null)
    setFailure(null)
    closed()
  }

  /** Show what the server answers: the goals as they then stand. */
  const took = (now: Goals, said: Done) => {
    client.setQueryData<Goals>(goalsKey, now)
    setDone(said)
  }

  async function save(event: FormEvent) {
    event.preventDefault()
    if (draft === null) return
    setSending(true)
    setFailure(null)
    try {
      const said = sent(draft)
      const now =
        draft.id === null
          ? await setEvent(said)
          : await changeEvent(draft.id, { ...said, status: 'active' })
      took(now, 'Saved.')
      setDraft(null)
      closed()
    } catch (error) {
      setFailure(error)
    } finally {
      setSending(false)
    }
  }

  /** Set an event aside, or take one back: the event as the server gave it, with its new status. */
  async function move(goal: Goal, status: 'active' | 'set_aside') {
    if (goal.id === null) return
    setSending(true)
    setRefusal(null)
    setDone(null)
    try {
      const now = await changeEvent(goal.id, { ...givenBack(goal), status })
      took(now, status === 'set_aside' ? 'Set aside.' : 'Taken back.')
      // The button pressed is gone: Set an event, or Change, stands in its place.
      closed()
    } catch (error) {
      setRefusal({ id: goal.id, error })
    } finally {
      setSending(false)
    }
  }

  const form = draft && (
    <EventForm
      draft={draft}
      today={today}
      lastDay={goals.last_day}
      formats={goals.formats}
      lightDays={goals.bounds.light_days}
      sending={sending}
      failure={failure}
      onType={(changes) =>
        setDraft((before) => before && { ...before, ...changes })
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
            No event is set. The plan follows a base: structured training with
            no event in sight.
          </p>
          {form ?? (
            <button
              ref={opener}
              type="button"
              className="button"
              onClick={() =>
                open((opened) =>
                  newEvent(opened, goals.bounds.light_days.default),
                )
              }
            >
              Set an event
            </button>
          )}
        </div>
      ) : (
        <InForce
          event={inForce}
          form={form}
          sending={sending}
          refusal={refused(inForce.id)}
          opener={opener}
          onChange={() =>
            open((opened) =>
              storedEvent(inForce, opened, goals.bounds.light_days.default),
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
            Earlier events
          </h3>
          <ul aria-labelledby={earlierId} className={styles.events}>
            {goals.earlier.map((one) => (
              <li key={one.id} className={styles.candidate}>
                <span className={styles.thresholdName}>{one.name}</span>
                <span className={`${styles.holds} ${styles.since}`}>
                  {whatItWas(one)}
                  {one.date === null ? '' : `${formatDay(one.date)}, `}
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
                    <span className={styles.unseen}>{one.name}</span>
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

/** The event in force: what it is, and the ways to change it or set it aside. */
function InForce({
  event,
  form,
  sending,
  refusal,
  opener,
  onChange,
  onSetAside,
}: {
  event: Goal
  /** The open form, while the event is being changed. */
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
    <div role="group" aria-labelledby={nameId} className={styles.goal}>
      <h3 id={nameId} className={styles.eventName}>
        {event.name}
      </h3>
      <Figures label="The event" figures={figures} />
      {notPracticed !== null && (
        <p className={styles.notPracticed}>{notPracticed}</p>
      )}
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

/**
 * What an earlier event was, before its day: its discipline, and a
 * triathlon's format and legs, "Triathlon, Olympic (swim 1.5 km, ride 40 km,
 * run 10 km), ".
 */
function whatItWas(goal: Goal): ReactNode {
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
