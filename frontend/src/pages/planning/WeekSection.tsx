import { type ReactNode, useEffect, useId, useRef } from 'react'
import { Link } from 'react-router'
import { useEditOptions } from '../../api/commands'
import { explain } from '../../api/explain'
import type { usePlanningWeeks } from '../../api/plan'
import type {
  EditViolation,
  Plan,
  PlannedWeek,
  PlanSession,
  SessionBrick,
  SessionDouble,
  StoredPlan,
  WeekBriefSet,
} from '../../api/types'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { SectionLink } from '../../components/OnThisPage'
import { AskAboutThis } from '../../layout/coach/AskAboutThis'
import {
  formatDayOfWeek,
  formatDuration,
  formatHours,
  formatNumber,
  formatPercent,
  formatShare,
} from '../../format'
import { useWords } from '../../words/useLanguage'
import { shiftDays } from '../calendar/days'
import { plannedSessionWords } from '../calendar/plannedSessionWords'
import { sharedCalendarWords } from '../calendar/sharedCalendarWords'
import { AdaptPanel, AdaptWeek } from './AdaptWeek'
import { AddSession } from './AddSession'
import { briefLinesNow, splitInWordsNow } from './briefLines'
import { changeWords } from './changeWords'
import { sessionNameNow } from './editDraft'
import { editorWords } from './editorWords'
import { HistoryPart } from './HistoryPart'
import { ImpactPanel } from './ImpactPanel'
import { MakeAgain } from './MakeAgain'
import { RemoveWeek } from './RemoveWeek'
import styles from './planning.module.css'
import {
  briefByWords,
  brickInLineWords,
  phaseWords,
  planSportWords,
  planWords,
  setByWords,
  weekKindWords,
} from './planWords'
import { SECTIONS, sectionName, weekSection } from './sections'
import { ChangeButton, SessionActions } from './SessionActions'
import { sessionMarkWords, sessionSportWords } from './sessionWords'
import { ViolationList } from './violations'
import { violationWords } from './violationWords'
import { EditorContext, useEditor, useWeekEditor } from './weekEditor'
import { weekFigureWords, weekWords } from './weekWords'
import {
  doublePlaceNow,
  doublesLeftOutSentenceNow,
  leftOutSentenceNow,
  sessionMarkCodes,
  standingAlone,
  testWeekLineNow,
  weekEventSentenceNow,
  weekFocusSentenceNow,
} from './words'

/**
 * This week and next week, each when it was generated, each in a section of
 * its own, oldest first (decided by the athlete on 2026-12-08, step 12 of
 * stage 3). They come from one request, from `today` to `next.week_end` as
 * GET /plan gave them; the server answers every generated week that shares a
 * day with that period, so the screen works out no day and no week. The page
 * asks for them (`asked`), since the order of its sections follows from the
 * answer. A newest plan whose week is older than this week shows no week here
 * (a ruling approved with the plan): the Calendar has it.
 *
 * `focus` is the Monday of the week a Generate made: once that week's
 * section is on the screen its heading takes the focus, and `onFocused` is
 * told.
 */
export function WeekSections({
  plan,
  asked,
  focus,
  onFocused,
}: {
  plan: Plan
  /** The weeks as the page asks them; not asked with no plan stored. */
  asked: ReturnType<typeof usePlanningWeeks>
  focus: string | null
  onFocused: () => void
}) {
  // With no plan stored no week has been generated: nothing was asked.
  if (plan.plan === null) return <NoWeek />
  if (asked.isPending) {
    return (
      <Holder>
        <Pending />
      </Holder>
    )
  }
  if (asked.isError) {
    return (
      <Holder>
        <Problem
          error={asked.error}
          retrying={asked.isFetching}
          onRetry={() => void asked.refetch()}
        />
      </Holder>
    )
  }
  if (asked.data.weeks.length === 0) return <NoWeek />
  const newest = plan.plan
  return (
    <>
      {asked.data.weeks.map((week) => (
        <WeekSection
          key={week.week_start}
          week={week}
          plan={newest}
          newest={week.week_start === newest.week_start}
          nextMonday={plan.next?.week_start ?? null}
          focus={focus === week.week_start}
          onFocused={onFocused}
        />
      ))}
    </>
  )
}

/** What is said while no week of this week or the next has been generated. */
function NoWeek() {
  const words = useWords(weekWords)
  return (
    <Holder>
      <p className={styles.empty}>
        {words.noWeek}{' '}
        <SectionLink id={SECTIONS.generate.id}>{words.generateOne}</SectionLink>
      </p>
    </Holder>
  )
}

/**
 * Where the weeks stand while they are on their way, cannot be read, or none
 * has been generated. A ruling of step 12 of stage 3: it is headed "This week
 * and next", so a screen reader finds the place the weeks will be, and a
 * failure stands apart from the rest of the page.
 */
function Holder({ children }: { children: ReactNode }) {
  const headingId = useId()
  return (
    <section
      id={SECTIONS.weeks.id}
      aria-labelledby={headingId}
      className={styles.section}
    >
      <h2 id={headingId} className={styles.heading} tabIndex={-1}>
        {sectionName('weeks')}
      </h2>
      {children}
    </section>
  )
}

/**
 * One generated week, headed by its days. The sentences about the newest
 * plan, the thresholds that no longer hold and "Apply thresholds", stand only
 * in the section of the week that plan generated (`newest`): comparing two
 * days the server gave is not working one out.
 */
function WeekSection({
  week,
  plan,
  newest,
  nextMonday,
  focus,
  onFocused,
}: {
  week: PlannedWeek
  plan: StoredPlan
  newest: boolean
  /** The Monday of the week Generate makes, as GET /plan gave it. */
  nextMonday: string | null
  focus: boolean
  onFocused: () => void
}) {
  const headingId = useId()
  const words = useWords(editorWords)
  const section = weekSection(week)
  const heading = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    if (focus) {
      heading.current?.focus()
      onFocused()
    }
  }, [focus, onFocused])

  // What an edit of the week may hold, and the editor of the week (step 12
  // of stage 3): the screen offers only what the options list.
  const options = useEditOptions(week.week_start)
  const editor = useWeekEditor(week, options.data, heading)

  return (
    <section
      id={section.id}
      aria-labelledby={headingId}
      className={styles.section}
    >
      <h2 ref={heading} id={headingId} className={styles.heading} tabIndex={-1}>
        {section.name}
      </h2>
      {options.isError && (
        <Problem
          error={options.error}
          retrying={options.isFetching}
          onRetry={() => void options.refetch()}
        />
      )}
      {/* The server's sentence of why the week takes no edit; nothing is offered then. */}
      {options.data?.refused != null && (
        <p className={`${styles.warning} ${styles.refused}`}>
          {options.data.refused}.
        </p>
      )}
      <EditorContext.Provider value={editor}>
        <Week
          week={week}
          plan={plan}
          newest={newest}
          generatesIt={week.week_start === nextMonday}
        />
        {/*
         * The buttons in a row; what one opens goes under them. The week's
         * History stands after them (step 13 of stage 3), whether or not the
         * week takes an edit. "Make again" stands between "Add a session" and
         * "Remove this week" (step 14 of stage 3), and "Adapt the rest of
         * this week" after "Make again", where the options offer it (step 8
         * of stage 4); what it answers opens where a preview opens.
         */}
        <div className={styles.weekEdits}>
          <AddSession />
          <MakeAgain />
          <AdaptWeek />
          <RemoveWeek />
          <HistoryPart weekStart={week.week_start} />
        </div>
        <ImpactPanel />
        <AdaptPanel />
      </EditorContext.Provider>
      {/* Hidden, so it is read only as the description of a button that waits. */}
      <p id={editor.waitsId} hidden>
        {words.oneAtATime}
      </p>
      <p role="status" className={styles.done}>
        {editor.changed && words.changed}
      </p>
    </section>
  )
}

function Week({
  week,
  plan,
  newest,
  generatesIt,
}: {
  week: PlannedWeek
  plan: StoredPlan
  newest: boolean
  /** The week is the one Generate makes: comparing two Mondays the server gave. */
  generatesIt: boolean
}) {
  const words = useWords(weekWords)
  const names = useWords(weekFigureWords)
  const phases = useWords(phaseWords)
  const kinds = useWords(weekKindWords)
  const setBy = useWords(setByWords)
  const { setBy: setByName } = useWords(planWords)
  const { plannedLoad } = useWords(plannedSessionWords)
  const figures = [
    { key: 'phase', name: names.phase, value: phases[week.phase] },
    { key: 'kind', name: names.kind, value: kinds[week.kind] },
    {
      key: 'target_load',
      name: names.targetLoad,
      value: formatNumber(week.target_load),
    },
    // What set the target, in the Outline's words (the week brief, stage 3).
    {
      key: 'set_by',
      name: setByName,
      value: standingAlone(setBy[week.set_by]),
    },
    { key: 'load', name: plannedLoad, value: formatNumber(week.load) },
    { key: 'seconds', name: names.time, value: formatHours(week.seconds) },
  ]

  return (
    <>
      <div role="group" aria-label={words.inNumbers}>
        <dl className={styles.figures}>
          {figures.map(({ key, name, value }) => (
            <div key={key} className={styles.figure}>
              <dt>{name}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
      </div>
      <BySport week={week} />
      {week.edited && <p className={styles.says}>{words.editedByHand}</p>}
      {week.brief !== null && <BriefSet brief={week.brief} />}
      {week.own_split !== null && (
        <p className={styles.says}>
          {words.ownSplit(
            splitInWordsNow(
              week.own_split.map((one) => ({
                sport: one.sport,
                percent: formatPercent(one.percent),
              })),
            ),
          )}
        </p>
      )}
      {week.events.map((one) => (
        <p key={`${one.day}-${one.priority}`} className={styles.says}>
          {weekEventSentenceNow(one)}
        </p>
      ))}
      {/*
       * The marker goal's focus and its test week (step 16 of stage 3, part
       * 2), each from the server's own field; a test left out is said with
       * the server's sentence, where a brick left out is.
       */}
      {week.focus !== null && (
        <p className={styles.says}>{weekFocusSentenceNow(week.focus)}</p>
      )}
      {week.test !== null && week.test.planned && (
        <p className={styles.says}>{testWeekLineNow(week.test.marker)}</p>
      )}
      {/*
       * A ruling of step 11 of stage 2: a week above its target says so and
       * leaves out what limited the easy riding. The server judges the next
       * amount of easy riding up, so such a week mostly answers that the
       * target stopped it, which beside "above its target" reads as a
       * contradiction.
       */}
      {week.above_target ? (
        <p className={styles.warning}>{words.aboveTarget}</p>
      ) : (
        <p className={styles.says}>{week.limited_by.sentence}</p>
      )}
      {newest && plan.made_from.thresholds_changed && (
        <ThresholdsNotice
          event={
            <>
              {plan.made_from.event_changed && (
                <p>
                  <EventChanged isNext={plan.is_next} />
                </p>
              )}
              {plan.made_from.goal_changed && (
                <p>
                  <GoalChanged isNext={plan.is_next} />
                </p>
              )}
            </>
          }
        />
      )}
      {newest &&
        !plan.made_from.thresholds_changed &&
        plan.made_from.event_changed && (
          <p className={styles.warning}>
            <EventChanged isNext={plan.is_next} />
          </p>
        )}
      {newest &&
        !plan.made_from.thresholds_changed &&
        plan.made_from.goal_changed && (
          <p className={styles.warning}>
            <GoalChanged isNext={plan.is_next} />
          </p>
        )}
      {week.left_out.map((one) => (
        <p key={one.day} className={styles.says}>
          {leftOutSentenceNow(one)}
        </p>
      ))}
      {week.test !== null && week.test.sentence !== null && (
        <p className={styles.says}>{week.test.sentence}</p>
      )}
      {week.doubles_left_out.map((one) => (
        <p key={one.day} className={styles.says}>
          {doublesLeftOutSentenceNow(one)}
        </p>
      ))}
      {/*
       * The benchmark ride a recovery week was asked for and has no room for
       * (step B4, part 2): the server's sentence, as given, after the other
       * things left out. A week that holds the ride lists it as any session.
       */}
      {week.benchmark_left_out !== null && (
        <p className={styles.says}>{week.benchmark_left_out}</p>
      )}
      {week.warnings.length > 0 && <Warnings warnings={week.warnings} />}
      {week.sessions.length === 0 ? (
        <NoSession generatesIt={generatesIt} />
      ) : (
        <Days week={week} />
      )}
    </>
  )
}

/**
 * The event changed since the week was generated, as the server says
 * (`event_changed`; events, stage 3), with how to plan it for the event now in
 * force when the week is the one Generate makes.
 */
function EventChanged({ isNext }: { isNext: boolean }) {
  const words = useWords(weekWords)
  return isNext ? words.eventChangedGenerateAgain : words.eventChanged
}

/**
 * The marker goal changed since the week was generated, as the server says
 * (`goal_changed`; step 16 of stage 3, part 2), in the form of the event's
 * sentence, after it when both stand.
 */
function GoalChanged({ isNext }: { isNext: boolean }) {
  const words = useWords(weekWords)
  return isNext ? words.goalChangedGenerateAgain : words.goalChanged
}

/**
 * A week made with thresholds that no longer hold, as the server says
 * (`thresholds_changed`, R13), and "Apply thresholds" where the week's
 * options say it takes one (`applies_thresholds`, R15; rulings approved with
 * the plan, step 14 of stage 3). The screen relates the two to nothing
 * else. Pressed, the button previews the one command at once in the impact
 * panel, as "Make again" does; a refusal is the server's sentence, said here.
 * When the event changed too, its sentence (`event`) stands in the same box
 * right after the thresholds' and before the button, in the same look (a
 * ruling of step 14 of stage 3, after the merge of the events step), and so
 * does the marker goal's after it (step 16 of stage 3, part 2).
 */
function ThresholdsNotice({ event }: { event: ReactNode }) {
  const words = useWords(weekWords)
  const { applyThresholds } = useWords(editorWords)
  const { previewing } = useWords(changeWords)
  const editor = useEditor()
  const offered = editor?.options?.applies_thresholds === true
  const isThis = editor?.opened?.kind === 'thresholds'
  // One action at a time: while a change is previewed or a request is out,
  // the button waits, and says why.
  const waits = editor?.oneAtATime === true
  return (
    <div className={`${styles.warning} ${styles.thresholdsNotice}`}>
      <p>{words.thresholdsChanged}</p>
      {event}
      {editor !== null && offered && (
        <button
          id={editor.thresholdsButtonId}
          type="button"
          className="button"
          aria-describedby={waits ? editor.waitsId : undefined}
          disabled={waits}
          onClick={(event) => editor.applyThresholds(event.currentTarget)}
        >
          {isThis && editor.pressed === 'thresholds'
            ? previewing
            : applyThresholds}
        </button>
      )}
      {editor !== null && isThis && editor.refused !== null && (
        <p role="alert" className={styles.failure}>
          {explain(editor.refused)}
        </p>
      )}
    </div>
  )
}

/**
 * Where the days were, in a week with no listed session, however it came to
 * have none (a removal, decided by the athlete on 2026-12-08, step 12 of
 * stage 3, or every session deleted one by one): that nothing is planned,
 * and how to plan it again, by whether GET /plan names it as the week
 * Generate makes (`next.week_start`), and nothing the screen works out.
 */
function NoSession({ generatesIt }: { generatesIt: boolean }) {
  const words = useWords(weekWords)
  return (
    <div className={styles.noSession}>
      <p className={styles.says}>{words.nothingPlanned}</p>
      <p className={styles.says}>
        {generatesIt ? words.generateItAgain : words.hasBegun}
      </p>
    </div>
  )
}

/**
 * The rules the week breaks, as its newest change stored them (a ruling
 * approved with the plan), or, with no change, as Generate stored them for a
 * load the athlete typed above the most (2026-12-11): one line a warning, the server's sentence, which
 * ends with its own full stop, after where it is. A broken rule warns and
 * never blocks (decided in step 11 of stage 3), and the screen says so.
 */
function Warnings({ warnings }: { warnings: EditViolation[] }) {
  const words = useWords(violationWords)
  return (
    <div className={styles.warnings}>
      <ViolationList
        heading={words.weekBreaks}
        level={3}
        violations={warnings}
      />
      <p className={styles.says}>{words.weekStays}</p>
    </div>
  )
}

/**
 * What the week's brief set, one line for each field it set, in the words of
 * the brief's form, and the reason when one was given (the week brief, stage
 * 3). Every value is the server's, as the plan's copy holds it.
 */
function BriefSet({ brief }: { brief: WeekBriefSet }) {
  const headingId = useId()
  const words = useWords(weekWords)
  const by = useWords(briefByWords)
  const lines = briefLinesNow(brief)
  if (brief.why !== null) {
    lines.push({ code: 'why', name: words.why, value: brief.why })
  }

  return (
    <div className={styles.briefSet}>
      <h3 id={headingId} className={styles.briefSetHeading}>
        {by[brief.by]}
      </h3>
      <ul aria-labelledby={headingId} className={styles.briefSetList}>
        {lines.map(({ code, name, value }) => (
          <li key={code}>
            <span className={styles.briefSetName}>{words.briefLine(name)}</span>{' '}
            {value}
          </li>
        ))}
      </ul>
    </div>
  )
}

/** The legs of one brick, in the order the server gives them, and the brick they make. */
interface BrickLegs {
  brick: SessionBrick
  legs: PlanSession[]
}

/** The two sessions of a double threshold day, in the order the server gives them. */
interface DoubleSessions {
  double: SessionDouble
  pair: PlanSession[]
}

/**
 * A day's sessions as the server gives them, the legs of a brick held
 * together: a run of sessions that each say they are a leg is one brick. The
 * screen finds a leg by its `brick` alone, never by its start or its sport.
 * The two sessions of a double threshold day are held together too, where the
 * first stands, found by their `double` alone: a session the server places
 * after the first joins the day's double (double-threshold days, stage 3).
 */
function grouped(
  sessions: PlanSession[],
): (PlanSession | BrickLegs | DoubleSessions)[] {
  const items: (PlanSession | BrickLegs | DoubleSessions)[] = []
  let double: DoubleSessions | null = null
  for (const one of sessions) {
    const last = items[items.length - 1]
    if (one.double !== null) {
      if (double !== null && one.double.session > 1) double.pair.push(one)
      else {
        double = { double: one.double, pair: [one] }
        items.push(double)
      }
    } else if (one.brick === null) items.push(one)
    else if (last !== undefined && 'legs' in last && one.brick.leg > 1) {
      last.legs.push(one)
    } else items.push({ brick: one.brick, legs: [one] })
  }
  return items
}

/**
 * What each of the plan's sports adds up to in the week, as the server worked
 * it out (`by_sport`): its time, its planned load and its share of the week's
 * time. A ruling of step 10 of stage 3: a week of one sport shows nothing
 * here, since the week's own figures already say it all, and a cyclist's
 * Planning stays as it was.
 */
function BySport({ week }: { week: PlannedWeek }) {
  const words = useWords(weekWords)
  const shared = useWords(sharedCalendarWords)
  const sports = useWords(planSportWords)
  if (week.by_sport.length < 2) return null
  return (
    <div role="group" aria-label={words.bySport}>
      <dl className={styles.bySport}>
        {week.by_sport.map((one) => (
          <div key={one.sport} className={styles.bySportRow}>
            <dt>{sports[one.sport]}</dt>
            <dd>
              <span>{formatHours(one.seconds)}</span>
              <span>{shared.load(formatNumber(one.load))}</span>
              <span>{words.ofTheTime(formatShare(one.share))}</span>
            </dd>
          </div>
        ))}
      </dl>
    </div>
  )
}

/**
 * The days from the week's first to its last, as the server gives them, each
 * with its sessions. Listing the days between two days is calendar arithmetic;
 * where the week starts and ends is the server's.
 */
function Days({ week }: { week: PlannedWeek }) {
  const ids = useId()
  const words = useWords(weekWords)
  // A week of the bike alone says no sport beside its sessions, as before
  // runs and swims were planned; any other week names each session's.
  const sayTheSport = week.by_sport.some((one) => one.sport !== 'bike')
  const days: string[] = []
  for (
    let day = week.week_start;
    day <= week.week_end;
    day = shiftDays(day, 1)
  ) {
    days.push(day)
  }

  return (
    <ol aria-label={words.days} className={styles.weekDays}>
      {days.map((day) => {
        const sessions = week.sessions.filter((one) => one.day === day)
        const dayId = `${ids}-${day}`
        return (
          <li key={day} aria-labelledby={dayId} className={styles.day}>
            <h3 id={dayId} className={styles.dayName}>
              {formatDayOfWeek(day)}
            </h3>
            {sessions.length === 0 ? (
              <p className={styles.none}>{words.noSession}</p>
            ) : (
              <ul className={styles.sessions}>
                {grouped(sessions).map((item) =>
                  'legs' in item ? (
                    <Brick
                      key={item.legs.map((one) => one.id).join(' ')}
                      brick={item}
                      sayTheSport={sayTheSport}
                    />
                  ) : 'pair' in item ? (
                    <DoubleDay
                      key={item.pair.map((one) => one.id).join(' ')}
                      sessions={item.pair}
                      sayTheSport={sayTheSport}
                    />
                  ) : (
                    <Session
                      key={item.id}
                      session={item}
                      sayTheSport={sayTheSport}
                    />
                  ),
                )}
              </ul>
            )}
          </li>
        )
      })}
    </ol>
  )
}

/**
 * The legs of a brick as one thing: a line naming the brick, "Brick: bike,
 * then run", and the legs under it in the order the server gives them.
 */
function Brick({
  brick: { brick, legs },
  sayTheSport,
}: {
  brick: BrickLegs
  sayTheSport: boolean
}) {
  const nameId = useId()
  const words = useWords(weekWords)
  const bricks = useWords(brickInLineWords)
  return (
    <li className={styles.brick}>
      <p id={nameId} className={styles.brickName}>
        {words.brick(bricks[brick.kind])}
      </p>
      <ul aria-labelledby={nameId} className={styles.sessions}>
        {legs.map((one) => (
          <Session key={one.id} session={one} sayTheSport={sayTheSport} />
        ))}
      </ul>
    </li>
  )
}

/**
 * The two sessions of a double threshold day as one thing, as a brick's legs
 * are: a line naming the day, and the two under it in the order the server
 * gives them.
 */
function DoubleDay({
  sessions,
  sayTheSport,
}: {
  sessions: PlanSession[]
  sayTheSport: boolean
}) {
  const nameId = useId()
  const { doubleDay } = useWords(planWords)
  return (
    <li className={styles.brick}>
      <p id={nameId} className={styles.brickName}>
        {doubleDay}
      </p>
      <ul aria-labelledby={nameId} className={styles.sessions}>
        {sessions.map((one) => (
          <Session key={one.id} session={one} sayTheSport={sayTheSport} />
        ))}
      </ul>
    </li>
  )
}

/**
 * A planned session: when, what, how long, its load, and why it is there.
 * Its title leads to its page, which belongs to the Calendar (step 12). In a
 * week that is not of the bike alone it says its sport in a word, so that a
 * ride, a run and a swim are told apart without a colour. Its marks, changed
 * by hand, locked, skipped, breaking a rule and edited outside, are words
 * read from the server's fields (rulings approved with the plan, step 12 of
 * stage 3).
 */
function Session({
  session,
  sayTheSport,
}: {
  session: PlanSession
  sayTheSport: boolean
}) {
  const words = useWords(weekWords)
  const shared = useWords(sharedCalendarWords)
  const sports = useWords(sessionSportWords)
  const markNames = useWords(sessionMarkWords)
  const marks = sessionMarkCodes(session)
  return (
    <li className={session.key ? styles.keySession : styles.session}>
      <p className={styles.sessionTitle}>
        <Link to={`/calendar/planned/${session.id}`}>
          {/* A skipped session is drawn apart, its title struck through, and says so in words. */}
          {session.skipped ? <s>{session.title}</s> : session.title}
        </Link>
      </p>
      {marks.length > 0 && (
        <p className={styles.marks}>
          {marks.map((mark) => (
            <span key={mark} className={styles.mark}>
              {markNames[mark]}
            </span>
          ))}
        </p>
      )}
      <p className={styles.sessionNumbers}>
        {sayTheSport && (
          <span className={styles.sport}>{sports[session.sport]}</span>
        )}
        {session.brick !== null && (
          <span className={styles.leg}>
            {words.brickLeg(session.brick.leg, session.brick.legs)}
          </span>
        )}
        {session.double !== null && (
          <span className={styles.leg}>{doublePlaceNow(session.double)}</span>
        )}
        <span>{session.start}</span>
        <span>{formatDuration(session.seconds)}</span>
        <span>{shared.load(formatNumber(session.load))}</span>
      </p>
      {session.key && <p className={styles.keyWord}>{shared.keySession}</p>}
      <p className={styles.reason}>{session.reason.sentence}</p>
      <div className={styles.sessionButtons}>
        <ChangeButton session={session} />
        <AskAboutThis
          workout={{
            kind: 'planned_session',
            id: session.id,
            day: session.day,
            title: session.title,
          }}
          name={words.askAbout(sessionNameNow(session))}
        />
      </div>
      <SessionActions session={session} />
    </li>
  )
}
