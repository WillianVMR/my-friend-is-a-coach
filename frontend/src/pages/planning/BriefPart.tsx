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
} from '../../api/types'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import {
  countOf,
  formatDuration,
  formatNumber,
  formatShare,
} from '../../format'
import { type AskCoach, useAskCoach } from '../../layout/coach/askCoach'
import { useReturnFocus } from '../settings/returnFocus'
import type { SectionId } from '../settings/sections'
import { WEEKDAY_NAMES } from '../settings/weekdays'
import {
  type BriefDraft,
  anyOn,
  daysWithSports,
  hasSplit,
  newKeyRow,
  startingDraft,
} from './briefDraft'
import styles from './planning.module.css'
import {
  BRICK_NAMES,
  LONG_NAMES,
  SET_BY_NAMES,
  SPORT_NAMES,
  keyTemplateName,
  levelName,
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
        This week&rsquo;s brief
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
          <p className={styles.says}>
            Generate fills the week as the methodology does, unless the brief
            says otherwise.
          </p>
          <div className={styles.briefButtons}>
            <button
              ref={openButton}
              type="button"
              className={styles.quiet}
              onClick={onOpen}
            >
              Fill in this week&rsquo;s brief
            </button>
            <AskTheCoach />
          </div>
        </>
      )}
    </div>
  )
}

/** What the coach's message box is given by "Ask the coach to draft it". */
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
  const status = useCoachStatus()
  if (status.data?.connected !== true) return null
  return (
    <button
      type="button"
      className={styles.quiet}
      onClick={() => askCoach.ask(DRAFT_IT)}
    >
      Ask the coach to draft it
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
      Close the brief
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
      <p className={styles.says}>
        A part left off is filled by the methodology, as with no brief.
      </p>
      {draft.options.refused !== null && (
        <p className={styles.warning}>
          With no brief, this week is refused: {draft.options.refused}.
        </p>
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
          <label htmlFor={whyId}>Why (optional)</label>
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
  const id = useId()
  const hintId = useId()
  const { methodology, set_by, most, above_most } = draft.options.load
  return (
    <Group
      legend="Load"
      turnOn="Set the load"
      on={draft.load.on}
      onTurn={(on) => change({ load: { ...draft.load, on } })}
      off={
        <p className={styles.briefOff}>
          {formatNumber(methodology)}, set by{' '}
          {SET_BY_NAMES[set_by].toLowerCase()}.
        </p>
      }
    >
      <div className={styles.briefField}>
        <label htmlFor={id}>Load</label>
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
              ? `The methodology would ask at most ${formatNumber(most)}. A higher load is planned as typed, and the week is marked with a warning.`
              : `At most ${formatNumber(most)}.`}
          </p>
        )}
      </div>
    </Group>
  )
}

function SplitGroup({ draft, change }: { draft: BriefDraft; change: Change }) {
  const ids = useId()
  const hintId = useId()
  const { sports, split } = draft.options
  const shares = split.methodology
    .map((one) => `${SPORT_NAMES[one.sport]} ${formatShare(one.share)}`)
    .join(', ')
  // Where the athlete's own split is set: the Preferences section of Settings.
  const settings = (
    <Link to={`/settings#${'preferences' satisfies SectionId}`}>Settings</Link>
  )
  return (
    <Group
      legend="Split"
      turnOn="Set the split"
      on={draft.split.on}
      onTurn={(on) => change({ split: { ...draft.split, on } })}
      off={
        // With no brief the week aims at the athlete's own split when the
        // plan reads one, else at the default's: the server says whose.
        split.source === 'athlete' ? (
          <p className={styles.briefOff}>
            Your own split, set on {settings}: {shares}.
          </p>
        ) : (
          <p className={styles.briefOff}>{shares}.</p>
        )
      }
    >
      {split.source === 'athlete' && (
        <p className={styles.briefHint}>
          The shares start from your own split, set on {settings}.
        </p>
      )}
      <p id={hintId} className={styles.briefHint}>
        Each share in steps of {split.step}%, at least {split.least}%, all
        adding up to 100%.
      </p>
      <div className={styles.briefRow}>
        {sports.map((sport) => {
          const id = `${ids}-${sport}`
          return (
            <div key={sport} className={styles.briefField}>
              <label htmlFor={id}>{SPORT_NAMES[sport]}, in %</label>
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
  const ids = useId()
  const { bricks } = draft.options
  return (
    <Group
      legend="Bricks"
      turnOn="Set the bricks"
      on={draft.bricks.on}
      onTurn={(on) => change({ bricks: { ...draft.bricks, on } })}
      off={
        <ul className={styles.briefList}>
          {bricks.map((one) => (
            <li key={one.day}>
              {WEEKDAY_NAMES[one.day]}:{' '}
              {one.methodology === null
                ? 'no brick this week'
                : BRICK_NAMES[one.methodology].toLowerCase()}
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
              <label htmlFor={id}>{WEEKDAY_NAMES[one.day]}</label>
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
                <option value="">No brick</option>
                {one.kinds.map((kind) => (
                  <option key={kind} value={kind}>
                    {BRICK_NAMES[kind]}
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
  const tick = (day: keyof typeof WEEKDAY_NAMES, sport: PlannedSport) => {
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
      legend="Sports by day"
      turnOn="Set the sports by day"
      on={draft.days.on}
      onTurn={(on) => change({ days: { ...draft.days, on } })}
      off={null}
    >
      <div className={styles.briefDays}>
        {daysWithSports(draft.options).map((one) => (
          <fieldset key={one.day} className={styles.briefDay}>
            <legend>{WEEKDAY_NAMES[one.day]}</legend>
            <div className={styles.briefChoices}>
              {one.allowed.map((sport) => (
                <label key={sport} className={styles.briefChoice}>
                  <input
                    type="checkbox"
                    checked={(draft.days.ticked[one.day] ?? []).includes(sport)}
                    onChange={() => tick(one.day, sport)}
                  />
                  {SPORT_NAMES[sport]}
                </label>
              ))}
            </div>
          </fieldset>
        ))}
      </div>
    </Group>
  )
}

/** "1 key session", "2 key sessions", "1 to 2 key sessions". */
const keysBounds = ({ least, most }: WeekBriefOptions['keys']) =>
  least === most
    ? countOf(most, 'key session', 'key sessions')
    : `${least} to ${most} key sessions`

/** A key session by its template's name and level, as the server lists the templates. */
const keyInWords = (
  options: WeekBriefOptions,
  template: string,
  level: number | null,
) => {
  const found = options.keys.templates.find((one) => one.id === template)
  const name = found === undefined ? template : keyTemplateName(found)
  return level === null ? name : `${name}, ${levelName(level).toLowerCase()}`
}

/** What the key sessions' group says in a week that takes none from a brief. */
const NO_KEYS_TO_SET = 'A brief sets no key session in this week.'

function KeysGroup({ draft, change }: { draft: BriefDraft; change: Change }) {
  const ids = useId()
  const hintId = useId()
  const { options } = draft
  const { templates } = options.keys
  const rows = draft.keys.rows
  const setRows = (next: typeof rows, counter = draft.keys.next) =>
    change({ keys: { on: true, rows: next, next: counter } })

  // A week whose most is the server's 0 takes no key session from a brief: a
  // marker goal's test week, whose one key session is the test, or a week
  // whose events give up every key session (step 16 of stage 3, part 2). The
  // group offers nothing then, and lists none: the test is no template.
  if (options.keys.most === 0) {
    return (
      <fieldset className={styles.briefGroup}>
        <legend>Key sessions</legend>
        <p className={styles.briefOff}>{NO_KEYS_TO_SET}</p>
      </fieldset>
    )
  }

  return (
    <Group
      legend="Key sessions"
      turnOn="Set the key sessions"
      on={draft.keys.on}
      onTurn={(on) => change({ keys: { ...draft.keys, on } })}
      off={
        options.keys.methodology.length === 0 ? (
          <p className={styles.briefOff}>No key session this week.</p>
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
        This week takes {keysBounds(options.keys)}.
      </p>
      <ol className={styles.briefKeys} aria-describedby={hintId}>
        {rows.map((one, index) => {
          const template = templates.find((each) => each.id === one.template)
          const templateId = `${ids}-${one.row}-template`
          const levelId = `${ids}-${one.row}-level`
          const name = `Key session ${index + 1}`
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
                        {keyTemplateName(each)}
                      </option>
                    ))}
                  </select>
                </div>
                {template?.levels != null && (
                  <div className={styles.briefField}>
                    <label htmlFor={levelId}>Level</label>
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
                          {levelName(level)}
                        </option>
                      ))}
                    </select>
                  </div>
                )}
                <button
                  type="button"
                  className={styles.quiet}
                  aria-label={`Remove key session ${index + 1}`}
                  onClick={() =>
                    setRows(rows.filter((each) => each.row !== one.row))
                  }
                >
                  Remove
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
          Add a key session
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
  const name = LONG_NAMES[sport]
  return (
    <Group
      legend={name}
      turnOn={`Set the ${name.toLowerCase()}`}
      on={set.on}
      onTurn={(on) =>
        change({ long: { ...draft.long, [sport]: { ...set, on } } })
      }
      off={
        <p className={styles.briefOff}>
          {found.methodology === null
            ? `This week has no ${name.toLowerCase()}.`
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
