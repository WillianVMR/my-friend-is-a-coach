import { useEffect, useId, useRef, type ReactNode } from 'react'
import { Link } from 'react-router'
import { useCoachStatus } from '../../api/coach'
import { planKey, usePlanningWeeks, useWeekBrief } from '../../api/plan'
import type {
  BrickKind,
  NextWeek,
  Plan,
  PlannedSport,
  WeekBriefOptions,
  Weekday,
} from '../../api/types'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import {
  formatDuration,
  formatNumber,
  formatPercent,
  formatShare,
} from '../../format'
import { type AskCoach, useAskCoach } from '../../layout/coach/askCoach'
import { frameWords } from '../../layout/frameWords'
import { useWords } from '../../words/useLanguage'
import { useReturnFocus } from '../settings/returnFocus'
import type { SectionId } from '../settings/sections'
import {
  type BriefDraft,
  anyOn,
  daysWithSports,
  hasSplit,
  newKeyRow,
  startingDraft,
} from './briefDraft'
import { splitInWordsNow } from './briefLines'
import { briefPartWords } from './briefLineWords'
import {
  briefWords,
  noLongWords,
  setLongWords,
  setPartWords,
  sportInPercentWords,
} from './briefWords'
import {
  brickInLineWords,
  longWords,
  planSportWords,
  setBySentenceWords,
} from './planWords'
import styles from './planning.module.css'
import { brickWords } from './sessionWords'
import {
  keyTemplateNameNow,
  levelInLineNow,
  levelNameNow,
  standingAlone,
  weekdayNow,
} from './words'

/**
 * The week's brief, in the Generate block (the week brief, stage 3): closed at
 * first, and asking nothing until it is opened. Opened, it asks the server
 * what a brief of the week Generate makes may hold, and offers a group for
 * each thing a brief may set, each off at first and showing what the
 * methodology fills.
 *
 * It checks nothing and works out nothing: every list, bound and starting
 * value is the server's, and Generate sends what is set (`briefOf`). `draft`
 * is null while the part is closed, or until the server has answered.
 */
export function BriefPart({
  plan,
  next,
  open,
  draft,
  onOpen,
  onClose,
  onDraft,
}: {
  plan: Plan
  next: NextWeek
  open: boolean
  draft: BriefDraft | null
  onOpen: () => void
  onClose: () => void
  onDraft: (draft: BriefDraft) => void
}) {
  const words = useWords(briefWords)
  const headingId = useId()
  const heading = useRef<HTMLHeadingElement>(null)
  const openButton = useRef<HTMLButtonElement>(null)
  const returnFocus = useReturnFocus(planKey, plan)

  const close = () => {
    onClose()
    returnFocus(
      () => openButton.current,
      () => heading.current,
    )
  }

  return (
    <div className={styles.brief}>
      <h3
        ref={heading}
        id={headingId}
        className={styles.briefHeading}
        tabIndex={-1}
      >
        {words.heading}
      </h3>
      {open ? (
        <Opened
          plan={plan}
          next={next}
          draft={draft}
          onDraft={onDraft}
          onClose={close}
        />
      ) : (
        <>
          <p className={styles.says}>{words.closed}</p>
          <div className={styles.briefButtons}>
            <button
              ref={openButton}
              type="button"
              className={styles.quiet}
              onClick={onOpen}
            >
              {words.fillIn}
            </button>
            <AskTheCoach />
          </div>
        </>
      )}
    </div>
  )
}

/**
 * What the coach's message box is given by "Ask the coach to draft it". It is
 * a message to the coach and not a word of the screen: English in every
 * language, until the coach's panel is worded.
 */
const DRAFT_IT = 'Draft the brief for the week Generate makes now.'

/**
 * "Ask the coach to draft it" (step C3 of the coach): it opens the coach's
 * panel with a sentence in its message box, unsent, and is there only when
 * the coach is connected, as the server says, and the screen is in the frame
 * that holds the panel. While whether it is connected is not known, nothing.
 */
function AskTheCoach() {
  const askCoach = useAskCoach()
  return askCoach === null ? null : <AskButton askCoach={askCoach} />
}

function AskButton({ askCoach }: { askCoach: AskCoach }) {
  const words = useWords(briefWords)
  const status = useCoachStatus()
  if (status.data?.connected !== true) return null
  return (
    <button
      type="button"
      className={styles.quiet}
      onClick={() => askCoach.ask(DRAFT_IT)}
    >
      {words.askTheCoach}
    </button>
  )
}

/**
 * The part opened: what the server says a brief may hold, asked for the
 * Monday it named, and the groups once it has answered.
 */
function Opened({
  plan,
  next,
  draft,
  onDraft,
  onClose,
}: {
  plan: Plan
  next: NextWeek
  draft: BriefDraft | null
  onDraft: (draft: BriefDraft) => void
  onClose: () => void
}) {
  const words = useWords(briefWords)
  const asked = useWeekBrief(next.week_start)
  // The week already planned is the plan's own week, which the page holds:
  // its brief, when it has one, is where the groups start. It is read
  // through the page's own request of this week and the next, so nothing
  // more is asked.
  const ownWeek = next.planned && plan.plan?.week_start === next.week_start
  const weeks = usePlanningWeeks(plan, ownWeek)
  const planned = ownWeek
    ? (weeks.data?.weeks.find((one) => one.week_start === next.week_start)
        ?.brief ?? null)
    : null
  const waiting = ownWeek && weeks.isPending

  useEffect(() => {
    if (draft === null && asked.data !== undefined && !waiting) {
      onDraft(startingDraft(asked.data, planned))
    }
  }, [draft, asked.data, waiting, planned, onDraft])

  const closeButton = (
    <button type="button" className={styles.quiet} onClick={onClose}>
      {words.close}
    </button>
  )

  if (asked.isError) {
    return (
      <>
        <Problem
          error={asked.error}
          retrying={asked.isFetching}
          onRetry={() => void asked.refetch()}
        />
        {closeButton}
      </>
    )
  }
  if (draft === null) return <Pending />
  return (
    <>
      <p className={styles.says}>{words.partLeftOff}</p>
      {draft.options.refused !== null && (
        <p className={styles.warning}>{words.refused(draft.options.refused)}</p>
      )}
      <Groups draft={draft} onDraft={onDraft} />
      {closeButton}
    </>
  )
}

/** Every group the server's answer lists, then the reason once one is on. */
function Groups({
  draft,
  onDraft,
}: {
  draft: BriefDraft
  onDraft: (draft: BriefDraft) => void
}) {
  const words = useWords(briefWords)
  const { options } = draft
  const whyId = useId()
  const change = (changes: Partial<BriefDraft>) =>
    onDraft({ ...draft, ...changes })

  return (
    <div className={styles.briefGroups}>
      <LoadGroup draft={draft} change={change} />
      {hasSplit(options) && <SplitGroup draft={draft} change={change} />}
      {options.bricks.length > 0 && (
        <BricksGroup draft={draft} change={change} />
      )}
      {daysWithSports(options).length > 0 && (
        <DaysGroup draft={draft} change={change} />
      )}
      <KeysGroup draft={draft} change={change} />
      {options.long.map((one) => (
        <LongGroup
          key={one.sport}
          sport={one.sport}
          draft={draft}
          change={change}
        />
      ))}
      {anyOn(draft) && (
        <div className={styles.briefField}>
          <label htmlFor={whyId}>{words.why}</label>
          <input
            id={whyId}
            className={styles.briefInput}
            type="text"
            value={draft.why}
            onChange={(event) => change({ why: event.target.value })}
          />
        </div>
      )}
    </div>
  )
}

type Change = (changes: Partial<BriefDraft>) => void

/** A weekday as a label, or at the start of a line, in the language spoken. */
const dayName = (weekday: Weekday) => standingAlone(weekdayNow(weekday))

/**
 * One thing a brief may set: its legend, the box that turns it on, and either
 * what the methodology fills (off) or the fields (on).
 */
function Group({
  legend,
  turnOn,
  on,
  onTurn,
  off,
  children,
}: {
  legend: string
  turnOn: string
  on: boolean
  onTurn: (on: boolean) => void
  off: ReactNode
  children: ReactNode
}) {
  return (
    <fieldset className={styles.briefGroup}>
      <legend>{legend}</legend>
      <label className={styles.briefSwitch}>
        <input
          type="checkbox"
          checked={on}
          onChange={(event) => onTurn(event.target.checked)}
        />
        {turnOn}
      </label>
      {on ? children : off}
    </fieldset>
  )
}

function LoadGroup({ draft, change }: { draft: BriefDraft; change: Change }) {
  const words = useWords(briefWords)
  const { load } = useWords(briefPartWords)
  const setPart = useWords(setPartWords)
  const setBySentence = useWords(setBySentenceWords)
  const id = useId()
  const hintId = useId()
  const { methodology, set_by, most, above_most } = draft.options.load
  return (
    <Group
      legend={load}
      turnOn={setPart.load}
      on={draft.load.on}
      onTurn={(on) => change({ load: { ...draft.load, on } })}
      off={
        <p className={styles.briefOff}>
          {setBySentence[set_by](formatNumber(methodology))}
        </p>
      }
    >
      <div className={styles.briefField}>
        <label htmlFor={id}>{load}</label>
        <input
          id={id}
          className={styles.briefInput}
          type="number"
          inputMode="decimal"
          value={draft.load.text}
          aria-describedby={most === null ? undefined : hintId}
          onChange={(event) =>
            change({ load: { on: true, text: event.target.value } })
          }
        />
        {most !== null && (
          <p id={hintId} className={styles.briefHint}>
            {/* The server says what becomes of a load above the most (decided by
                the athlete on 2026-12-11): taken as typed and warned, or refused
                in a week that aims at nothing. */}
            {above_most === 'warned'
              ? words.mostWarned(formatNumber(most))
              : words.mostRefused(formatNumber(most))}
          </p>
        )}
      </div>
    </Group>
  )
}

function SplitGroup({ draft, change }: { draft: BriefDraft; change: Change }) {
  const words = useWords(briefWords)
  const part = useWords(briefPartWords)
  const setPart = useWords(setPartWords)
  const inPercent = useWords(sportInPercentWords)
  const screens = useWords(frameWords)
  const ids = useId()
  const hintId = useId()
  const { sports, split } = draft.options
  const shares = splitInWordsNow(
    split.methodology.map((one) => ({
      sport: one.sport,
      percent: formatShare(one.share),
    })),
  )
  // Where the athlete's own split is set: the Preferences section of Settings.
  const settings = (
    <Link to={`/settings#${'preferences' satisfies SectionId}`}>
      {screens.settings}
    </Link>
  )
  return (
    <Group
      legend={part.split}
      turnOn={setPart.split}
      on={draft.split.on}
      onTurn={(on) => change({ split: { ...draft.split, on } })}
      off={
        // With no brief the week aims at the athlete's own split when the
        // plan reads one, else at the default's: the server says whose.
        split.source === 'athlete' ? (
          <p className={styles.briefOff}>{words.ownSplit(settings, shares)}</p>
        ) : (
          <p className={styles.briefOff}>{standingAlone(shares)}.</p>
        )
      }
    >
      {split.source === 'athlete' && (
        <p className={styles.briefHint}>{words.startsFromOwnSplit(settings)}</p>
      )}
      <p id={hintId} className={styles.briefHint}>
        {words.splitRule(
          formatPercent(split.step),
          formatPercent(split.least),
          formatPercent(100),
        )}
      </p>
      <div className={styles.briefRow}>
        {sports.map((sport) => {
          const id = `${ids}-${sport}`
          return (
            <div key={sport} className={styles.briefField}>
              <label htmlFor={id}>{inPercent[sport]}</label>
              <input
                id={id}
                className={styles.briefInput}
                type="number"
                inputMode="numeric"
                step={1}
                value={draft.split.texts[sport] ?? ''}
                aria-describedby={hintId}
                onChange={(event) =>
                  change({
                    split: {
                      on: true,
                      texts: {
                        ...draft.split.texts,
                        [sport]: event.target.value,
                      },
                    },
                  })
                }
              />
            </div>
          )
        })}
      </div>
    </Group>
  )
}

function BricksGroup({ draft, change }: { draft: BriefDraft; change: Change }) {
  const words = useWords(briefWords)
  const part = useWords(briefPartWords)
  const setPart = useWords(setPartWords)
  const brick = useWords(brickWords)
  const brickInLine = useWords(brickInLineWords)
  const ids = useId()
  const { bricks } = draft.options
  return (
    <Group
      legend={part.bricks}
      turnOn={setPart.bricks}
      on={draft.bricks.on}
      onTurn={(on) => change({ bricks: { ...draft.bricks, on } })}
      off={
        <ul className={styles.briefList}>
          {bricks.map((one) => (
            <li key={one.day}>
              {one.methodology === null
                ? words.noBrickOn(dayName(one.day))
                : words.brickOn(dayName(one.day), brickInLine[one.methodology])}
            </li>
          ))}
        </ul>
      }
    >
      <div className={styles.briefRow}>
        {bricks.map((one) => {
          const id = `${ids}-${one.day}`
          return (
            <div key={one.day} className={styles.briefField}>
              <label htmlFor={id}>{dayName(one.day)}</label>
              <select
                id={id}
                className={styles.briefInput}
                value={draft.bricks.kinds[one.day] ?? ''}
                onChange={(event) =>
                  change({
                    bricks: {
                      on: true,
                      kinds: {
                        ...draft.bricks.kinds,
                        [one.day]: event.target.value as BrickKind | '',
                      },
                    },
                  })
                }
              >
                <option value="">{words.noBrick}</option>
                {one.kinds.map((kind) => (
                  <option key={kind} value={kind}>
                    {brick[kind]}
                  </option>
                ))}
              </select>
            </div>
          )
        })}
      </div>
    </Group>
  )
}

function DaysGroup({ draft, change }: { draft: BriefDraft; change: Change }) {
  const part = useWords(briefPartWords)
  const setPart = useWords(setPartWords)
  const sportName = useWords(planSportWords)
  const tick = (day: Weekday, sport: PlannedSport) => {
    const ticked = draft.days.ticked[day] ?? []
    change({
      days: {
        on: true,
        ticked: {
          ...draft.days.ticked,
          [day]: ticked.includes(sport)
            ? ticked.filter((one) => one !== sport)
            : [...ticked, sport],
        },
      },
    })
  }
  return (
    <Group
      legend={part.days}
      turnOn={setPart.days}
      on={draft.days.on}
      onTurn={(on) => change({ days: { ...draft.days, on } })}
      off={null}
    >
      <div className={styles.briefDays}>
        {daysWithSports(draft.options).map((one) => (
          <fieldset key={one.day} className={styles.briefDay}>
            <legend>{dayName(one.day)}</legend>
            <div className={styles.briefChoices}>
              {one.allowed.map((sport) => (
                <label key={sport} className={styles.briefChoice}>
                  <input
                    type="checkbox"
                    checked={(draft.days.ticked[one.day] ?? []).includes(sport)}
                    onChange={() => tick(one.day, sport)}
                  />
                  {sportName[sport]}
                </label>
              ))}
            </div>
          </fieldset>
        ))}
      </div>
    </Group>
  )
}

/** A key session by its template's name and level, as the server lists the templates, in the language spoken. */
const keyInWords = (
  options: WeekBriefOptions,
  template: string,
  level: number | null,
) => {
  const found = options.keys.templates.find((one) => one.id === template)
  const name = found === undefined ? template : keyTemplateNameNow(found)
  return level === null ? name : `${name}, ${levelInLineNow(level)}`
}

function KeysGroup({ draft, change }: { draft: BriefDraft; change: Change }) {
  const words = useWords(briefWords)
  const part = useWords(briefPartWords)
  const setPart = useWords(setPartWords)
  const ids = useId()
  const hintId = useId()
  const { options } = draft
  const { templates, least, most } = options.keys
  const rows = draft.keys.rows
  const setRows = (next: typeof rows, counter = draft.keys.next) =>
    change({ keys: { on: true, rows: next, next: counter } })

  // A week whose most is the server's 0 takes no key session from a brief: a
  // marker goal's test week, whose one key session is the test, or a week
  // whose events give up every key session (step 16 of stage 3, part 2). The
  // group offers nothing then, and lists none: the test is no template.
  if (most === 0) {
    return (
      <fieldset className={styles.briefGroup}>
        <legend>{part.keys}</legend>
        <p className={styles.briefOff}>{words.noKeyToSet}</p>
      </fieldset>
    )
  }

  return (
    <Group
      legend={part.keys}
      turnOn={setPart.keys}
      on={draft.keys.on}
      onTurn={(on) => change({ keys: { ...draft.keys, on } })}
      off={
        options.keys.methodology.length === 0 ? (
          <p className={styles.briefOff}>{words.noKeyThisWeek}</p>
        ) : (
          <ul className={styles.briefList}>
            {options.keys.methodology.map((one, index) => (
              <li key={index}>
                {keyInWords(options, one.template, one.level)}
              </li>
            ))}
          </ul>
        )
      }
    >
      <p id={hintId} className={styles.briefHint}>
        {least === most
          ? words.takesKeys(most)
          : words.takesKeysBetween(least, most)}
      </p>
      <ol className={styles.briefKeys} aria-describedby={hintId}>
        {rows.map((one, index) => {
          const template = templates.find((each) => each.id === one.template)
          const templateId = `${ids}-${one.row}-template`
          const levelId = `${ids}-${one.row}-level`
          const name = words.keySession(index + 1)
          return (
            <li key={one.row} className={styles.briefKey}>
              <div role="group" aria-label={name} className={styles.briefRow}>
                <div className={styles.briefField}>
                  <label htmlFor={templateId}>{name}</label>
                  <select
                    id={templateId}
                    className={styles.briefInput}
                    value={one.template}
                    onChange={(event) => {
                      const chosen = templates.find(
                        (each) => each.id === event.target.value,
                      )
                      setRows(
                        rows.map((each) =>
                          each.row === one.row
                            ? {
                                ...each,
                                template: event.target.value,
                                level: chosen?.level ?? null,
                              }
                            : each,
                        ),
                      )
                    }}
                  >
                    {templates.map((each) => (
                      <option key={each.id} value={each.id}>
                        {keyTemplateNameNow(each)}
                      </option>
                    ))}
                  </select>
                </div>
                {template?.levels != null && (
                  <div className={styles.briefField}>
                    <label htmlFor={levelId}>{words.level}</label>
                    <select
                      id={levelId}
                      className={styles.briefInput}
                      value={one.level ?? ''}
                      onChange={(event) =>
                        setRows(
                          rows.map((each) =>
                            each.row === one.row
                              ? { ...each, level: Number(event.target.value) }
                              : each,
                          ),
                        )
                      }
                    >
                      {Array.from({ length: template.levels }, (_, level) => (
                        <option key={level} value={level}>
                          {levelNameNow(level)}
                        </option>
                      ))}
                    </select>
                  </div>
                )}
                <button
                  type="button"
                  className={styles.quiet}
                  aria-label={words.removeKeySession(index + 1)}
                  onClick={() =>
                    setRows(rows.filter((each) => each.row !== one.row))
                  }
                >
                  {words.remove}
                </button>
              </div>
            </li>
          )
        })}
      </ol>
      {templates.length > 0 && (
        <button
          type="button"
          className={styles.quiet}
          onClick={() =>
            setRows(
              [...rows, newKeyRow(options, draft.keys.next)],
              draft.keys.next + 1,
            )
          }
        >
          {words.addKeySession}
        </button>
      )}
    </Group>
  )
}

function LongGroup({
  sport,
  draft,
  change,
}: {
  sport: PlannedSport
  draft: BriefDraft
  change: Change
}) {
  const id = useId()
  const found = draft.options.long.find((one) => one.sport === sport)!
  const set = draft.long[sport] ?? {
    on: false,
    seconds: found.methodology ?? found.least,
  }
  const name = useWords(longWords)[sport]
  const setLong = useWords(setLongWords)
  const noLong = useWords(noLongWords)
  return (
    <Group
      legend={name}
      turnOn={setLong[sport]}
      on={set.on}
      onTurn={(on) =>
        change({ long: { ...draft.long, [sport]: { ...set, on } } })
      }
      off={
        <p className={styles.briefOff}>
          {found.methodology === null
            ? noLong[sport]
            : `${formatDuration(found.methodology)}.`}
        </p>
      }
    >
      <div className={styles.briefField}>
        <label htmlFor={id}>{name}</label>
        <select
          id={id}
          className={styles.briefInput}
          value={set.seconds}
          onChange={(event) =>
            change({
              long: {
                ...draft.long,
                [sport]: { on: true, seconds: Number(event.target.value) },
              },
            })
          }
        >
          {found.lengths.map((seconds) => (
            <option key={seconds} value={seconds}>
              {formatDuration(seconds)}
            </option>
          ))}
        </select>
      </div>
    </Group>
  )
}
