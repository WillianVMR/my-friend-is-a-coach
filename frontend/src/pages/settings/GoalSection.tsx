import { useQueryClient } from '@tanstack/react-query'
import {
  useId,
  useRef,
  useState,
  type FormEvent,
  type ReactNode,
  type RefCallback,
  type RefObject,
} from 'react'
import { Link } from 'react-router'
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
import { wordsNow } from '../../words/catalog'
import { useWords } from '../../words/useLanguage'
import { EventForm } from './EventForm'
import {
  givenBack,
  newEvent,
  sent,
  storedEvent,
  type EventDraft,
} from './eventDraft'
import { disciplineWords, triathlonFormatWords } from './eventWords'
import {
  focusBlockSentence,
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
import { sectionName, type SectionId } from './sections'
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
 * The athlete's goals: the events they train for and the thresholds they
 * raise (marker goals), several at once since step 17 of stage 3, or a base
 * when there is none, and the goals before them (spec 3.2 and 4.4).
 *
 * The server says everything that is worked out here: which goals are in
 * force and in what order, whether one is past or may be taken back, a marker
 * goal's block, test week and whether its target is reached, and whether what
 * was typed can be a goal. The screen reads the lists in the order given.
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
        {sectionName('goal')}
      </h2>
      <p className={styles.lede}>
        What you train for: the events and marker goals you set, or a base when
        there is none.
      </p>
      <p className={styles.ledeNote}>
        The plan generated on Planning reads the goals.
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
          Import the history first, under Intervals.icu above: a goal belongs to
          an athlete, and there is none before anything has come in.
        </p>
      ) : (
        <Standing
          goals={asked.data}
          today={asked.data.today}
          heading={heading}
        />
      )}
    </section>
  )
}

/**
 * The form that is open, of one kind or the other: one for the whole section,
 * a new goal (its draft's id null) or the change of one goal in force.
 */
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
  heading,
}: {
  goals: Goals
  /** Today on the athlete's calendar, as the server says. */
  today: string
  /** The section's heading: where the focus goes when nothing nearer is there. */
  heading: RefObject<HTMLHeadingElement | null>
}) {
  const client = useQueryClient()
  // Set an event and Set a marker goal, under the goals in force.
  const eventOpener = useRef<HTMLButtonElement>(null)
  const markerOpener = useRef<HTMLButtonElement>(null)
  // Each goal in force's Change, by the goal's id.
  const changers = useRef(new Map<string, HTMLButtonElement>())
  const returnFocus = useReturnFocus(goalsKey, goals)
  const openerOf = (kind: 'event' | 'marker') =>
    kind === 'marker' ? markerOpener : eventOpener
  /** The Change of a goal in force, when it is on the page. */
  const changer = (id: string | null) => () =>
    id === null ? null : (changers.current.get(id) ?? null)
  /**
   * The form closes, or the button pressed is gone: the focus goes to the
   * first of `places` that is on the page, else to the heading.
   */
  const closed = (...places: (() => HTMLElement | null)[]) =>
    returnFocus(...places, () => heading.current)
  const [draft, setDraft] = useState<Open | null>(null)
  const [sending, setSending] = useState(false)
  const [failure, setFailure] = useState<unknown>(null)
  const [refusal, setRefusal] = useState<Refusal | null>(null)
  // Closed when the page opens; the athlete's to open and close.
  const [earlierOpen, setEarlierOpen] = useState(false)
  const [done, setDone] = useState<Done | null>(null)
  const earlierId = useId()

  /** Open a form: the one open before, if any, closes. */
  const open = (next: (opened: number) => Open) => {
    setDraft((before) => next((before?.draft.opened ?? 0) + 1))
    setFailure(null)
    setRefusal(null)
    setDone(null)
  }

  const cancel = () => {
    if (draft === null) return
    const { kind } = draft
    const { id } = draft.draft
    setDraft(null)
    setFailure(null)
    closed(changer(id), () => openerOf(kind).current)
  }

  /** Show what the server answers: the goals as they then stand. */
  const took = (now: Goals, said: Done) => {
    client.setQueryData<Goals>(goalsKey, now)
    // Whether the methodology chosen is meant for the goal is the server's,
    // and the goals have changed.
    void client.invalidateQueries({ queryKey: methodologiesKey })
    setDone(said)
  }

  async function save(event: FormEvent) {
    event.preventDefault()
    if (draft === null) return
    const { kind } = draft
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
      // The goal saved: the one changed, or a new one, the goal in force the
      // answer holds that was not in force before. Only its id is read.
      const before = new Set(goals.in_force.map((one) => one.id))
      const saved =
        draft.draft.id ??
        now.in_force.find((one) => !before.has(one.id))?.id ??
        null
      took(now, 'Saved.')
      setDraft(null)
      closed(changer(saved), () => openerOf(kind).current)
    } catch (error) {
      setFailure(error)
    } finally {
      setSending(false)
    }
  }

  /** Set a goal aside, or take one back: the goal as the server gave it, with its new status. */
  async function move(goal: Goal, status: 'active' | 'set_aside') {
    if (goal.id === null) return
    const kind = goal.type === 'marker' ? 'marker' : 'event'
    setSending(true)
    setRefusal(null)
    setDone(null)
    try {
      const now =
        kind === 'marker'
          ? await changeMarker(goal.id, { ...markerGivenBack(goal), status })
          : await changeEvent(goal.id, { ...givenBack(goal), status })
      took(now, status === 'set_aside' ? 'Set aside.' : 'Taken back.')
      // The goal set aside is in the fold now: open it, so its Take back shows.
      if (status === 'set_aside') setEarlierOpen(true)
      // The button pressed is gone: a goal taken back has its Change, and the
      // button that sets a goal of its kind stands under the goals.
      closed(
        status === 'active' ? changer(goal.id) : () => null,
        () => openerOf(kind).current,
      )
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
  /** The form, when it is open for the goal of `id` (null: a new goal). */
  const formFor = (id: string | null) =>
    draft !== null && draft.draft.id === id ? form : null
  const refused = (id: string | null) =>
    refusal !== null && refusal.id === id ? (
      <p role="alert" className={styles.failure}>
        {explain(refusal.error)}
      </p>
    ) : null

  return (
    <>
      {goals.in_force.map((goal) => (
        <InForce
          key={goal.id}
          name={goalName(goal)}
          details={
            goal.type === 'marker' ? (
              <MarkerDetails goal={goal} />
            ) : (
              <EventDetails event={goal} />
            )
          }
          form={formFor(goal.id)}
          sending={sending}
          refusal={refused(goal.id)}
          opener={(button) => {
            if (goal.id === null) return
            if (button === null) changers.current.delete(goal.id)
            else changers.current.set(goal.id, button)
          }}
          onChange={() =>
            open((opened) =>
              goal.type === 'marker'
                ? {
                    kind: 'marker',
                    draft: storedMarker(goal, opened, goals.bounds),
                  }
                : {
                    kind: 'event',
                    draft: storedEvent(
                      goal,
                      opened,
                      goals.bounds.light_days.default,
                    ),
                  },
            )
          }
          onSetAside={() => void move(goal, 'set_aside')}
        />
      ))}
      <div className={styles.goal}>
        {goals.base !== null && (
          <p className={styles.goalSays}>
            No event or marker goal is set. The plan follows a base: structured
            training with no event in sight.
          </p>
        )}
        {formFor(null) ?? (
          <div className={styles.goalButtons}>
            <button
              ref={eventOpener}
              type="button"
              className="button"
              disabled={sending}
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
              disabled={sending}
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

      <p role="status" className={styles.confirmed}>
        {done}
      </p>

      {goals.earlier.length > 0 && (
        <details
          className={styles.fold}
          open={earlierOpen}
          onToggle={(event) => setEarlierOpen(event.currentTarget.open)}
        >
          <summary>
            <h3 id={earlierId} className={styles.subheading}>
              Earlier goals
            </h3>
          </summary>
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
        </details>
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

/** A goal in force: what it is, and the ways to change it or set it aside. */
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
  /** Given Change, which opens the form, as it comes and goes. */
  opener: RefCallback<HTMLButtonElement>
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

/**
 * An event in force: its figures, the sports the profile does not name, and
 * the server's sentence when the plan does not plan it yet (step 17 of stage
 * 3, part 1), as given, with its own full stop.
 */
function EventDetails({ event }: { event: Goal }) {
  const disciplines = useWords(disciplineWords)
  const formats = useWords(triathlonFormatWords)
  const figures: Figure[] = []
  if (event.date !== null) {
    figures.push({ name: 'Day', value: formatDayInFull(event.date) })
  }
  if (event.discipline !== null) {
    figures.push({
      name: 'Discipline',
      value: disciplines[event.discipline],
    })
  }
  if (event.format !== null) {
    figures.push({ name: 'Format', value: formats[event.format] })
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
      {event.not_planned_yet !== null && (
        <p className={styles.notPracticed}>{event.not_planned_yet}</p>
      )}
      {/* An event in force has a race day (step B2 of stage 5); the server says which is in force. */}
      {event.id !== null && event.state === 'in_force' && (
        <p className={styles.raceDay}>
          <Link to={`/calendar/event/${event.id}`}>
            {/* The space stands outside the hidden part, or the name runs together. */}
            {'Race day '}
            <span className={styles.unseen}>of {event.name}</span>
          </Link>
        </p>
      )}
    </>
  )
}

/**
 * The marker goal in force: its sport, its test week, its block, its target
 * beside the threshold now and the server's verdict, and the sports the
 * profile does not name, which is what says the plan does not read it (step
 * 16 of stage 3, part 2: a marker goal of a sport planned is planned), and
 * the server's sentence when the plan does not read it yet (step 17 of stage
 * 3, part 1), and what its test week is in the plan towards the A event
 * (`test_week_note`, part 2), each as given. Every day, number, verdict and
 * sentence is the server's.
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
        {goal.not_planned_yet !== null && (
          <p className={styles.notPracticed}>{goal.not_planned_yet}</p>
        )}
        {goal.test_week_note !== null && (
          <p className={styles.notPracticed}>{goal.test_week_note}</p>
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
  const discipline = wordsNow(disciplineWords)[goal.discipline]
  if (goal.format === null) return `${discipline}, `
  return (
    <>
      {`${discipline}, ${wordsNow(triathlonFormatWords)[goal.format]}`}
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
