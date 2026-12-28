import { useQueryClient } from '@tanstack/react-query'
import { useId, useRef, useState, type FormEvent, type RefObject } from 'react'
import { explain } from '../../api/explain'
import {
  chooseMethodology,
  methodologiesKey,
  useMethodologies,
  useMethodology,
  type Methodologies,
} from '../../api/methodologies'
import { askPlanAgain } from '../../api/plan'
import type {
  MethodologyDetail,
  MethodologySport,
  MethodologySummary,
  MethodologyTemplate,
  NamedTriathlonFormat,
  PhaseName,
  ZoneShares,
} from '../../api/types'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { countOf, formatDuration, formatShare } from '../../format'
import { useReturnFocus } from './returnFocus'
import { sectionName, type SectionId } from './sections'
import styles from './settings.module.css'

/** The phases of a plan, in words (spec 10.2). */
const PHASE_NAMES: Record<PhaseName, string> = {
  base: 'Base',
  build: 'Build',
  peak: 'Peak',
  taper: 'Taper',
}

/** The long session of each sport, in words. */
const LONG_SESSION: Record<MethodologySport, string> = {
  bike: 'The long ride',
  run: 'The long run',
  swim: 'The long swim',
}

/** The sport of a template, in words. */
const SPORT_NAMES: Record<MethodologySport, string> = {
  bike: 'Bike',
  run: 'Run',
  swim: 'Swim',
}

/** The distance a key template is for, in words (long distance, stage 3). */
const DISTANCE_WORDS: Record<NamedTriathlonFormat, string> = {
  sprint: 'For the sprint distance',
  olympic: 'For the Olympic distance',
  half: 'For the half distance',
  full: 'For the full distance',
}

/** A key template that is its sport's long session, in words (long distance, stage 3). */
const LONG_TEMPLATE = "The sport's long session"

/**
 * The methodology the plan will follow, chosen from those installed (spec 3.4
 * and 9).
 *
 * The server says which are installed, which is chosen and what each holds:
 * the section repeats it, and computes nothing.
 */
export function MethodologySection() {
  const headingId = useId()
  const heading = useRef<HTMLHeadingElement>(null)
  const asked = useMethodologies()

  return (
    <section
      id={'methodology' satisfies SectionId}
      aria-labelledby={headingId}
      className={styles.section}
    >
      <h2 ref={heading} id={headingId} className={styles.heading} tabIndex={-1}>
        {sectionName('methodology')}
      </h2>
      <p className={styles.lede}>
        One methodology for the plan, chosen from those installed.
      </p>
      <p className={styles.ledeNote}>
        The plan generated on Planning reads the methodology.
      </p>
      {asked.isPending ? (
        <Pending />
      ) : asked.isError ? (
        <Problem
          error={asked.error}
          retrying={asked.isFetching}
          onRetry={() => void asked.refetch()}
        />
      ) : !asked.data.athlete ? (
        <p className={styles.note}>
          Import the history first, under Intervals.icu above: the methodology
          belongs to an athlete, and there is none before anything has come in.
        </p>
      ) : (
        <Standing methodologies={asked.data} heading={heading} />
      )}
    </section>
  )
}

/** What stands in the form: the id picked, and how many times it was opened. */
interface Draft {
  picked: string | null
  opened: number
}

/** The methodology chosen, what it holds, and the form a choice is made in. */
function Standing({
  methodologies,
  heading,
}: {
  methodologies: Methodologies
  /** The section's heading: where the focus goes when nothing nearer is there. */
  heading: RefObject<HTMLHeadingElement | null>
}) {
  const client = useQueryClient()
  const openButton = useRef<HTMLButtonElement>(null)
  const [draft, setDraft] = useState<Draft | null>(null)
  const [sending, setSending] = useState(false)
  const [failure, setFailure] = useState<unknown>(null)
  const [done, setDone] = useState(false)
  const returnFocus = useReturnFocus(methodologiesKey, methodologies)
  /** The form closes: the focus goes back to the button that opens it. */
  const closed = () =>
    returnFocus(
      () => openButton.current,
      () => heading.current,
    )

  const chosen =
    methodologies.installed.find((one) => one.id === methodologies.chosen) ??
    null

  const open = () => {
    setDraft((before) => ({
      picked: methodologies.chosen,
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
    if (draft === null || draft.picked === null) return
    setSending(true)
    setFailure(null)
    try {
      const now = await chooseMethodology(draft.picked)
      // Show what the server answers: the methodologies as they then stand.
      client.setQueryData<Methodologies>(methodologiesKey, now)
      // The methodology, and through it whether an LTHR is needed, may be
      // what a week was still missing.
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
          {chosen !== null ? (
            <div className={styles.methodologyChosen}>
              <p className={styles.eventName}>{chosen.name}</p>
              <p className={styles.methodologySummary}>{chosen.summary}</p>
              {chosen.meant_for !== null && (
                <p className={styles.methodologySummary}>
                  {chosen.meant_for.sentence}
                </p>
              )}
            </div>
          ) : methodologies.gone !== null ? (
            <p className={styles.warning}>
              The methodology chosen before, {methodologies.gone}, is no longer
              installed. Choose another one.
            </p>
          ) : (
            <p className={styles.methodologyNone}>None chosen yet.</p>
          )}
          {/* The server's warning and its sentence; it refuses nothing. */}
          {chosen !== null && methodologies.not_meant_for_goal !== null && (
            <p className={styles.warning}>
              {methodologies.not_meant_for_goal} The goal is set under{' '}
              <a href={`#${'goal' satisfies SectionId}`}>Goal</a>.
            </p>
          )}
          <button
            ref={openButton}
            type="button"
            className={`button ${styles.methodologyButton}`}
            onClick={open}
          >
            {chosen !== null
              ? 'Change the methodology'
              : 'Choose a methodology'}
          </button>
        </>
      ) : (
        <ChoiceForm
          installed={methodologies.installed}
          draft={draft}
          sending={sending}
          failure={failure}
          onPick={(picked) =>
            setDraft((before) => before && { ...before, picked })
          }
          onSave={(event) => void save(event)}
          onCancel={cancel}
        />
      )}
      {/* Right after the button, and always in the page, so that it announces. */}
      <p role="status" className={styles.confirmed}>
        {done ? 'Saved.' : null}
      </p>
      {draft === null && chosen !== null && (
        <Holds key={chosen.id} chosen={chosen} />
      )}
    </>
  )
}

/**
 * The one form the methodology is chosen in. It checks nothing itself: it
 * sends the id picked, and the server says why it cannot be.
 */
function ChoiceForm({
  installed,
  draft,
  sending,
  failure,
  onPick,
  onSave,
  onCancel,
}: {
  installed: MethodologySummary[]
  draft: Draft
  sending: boolean
  failure: unknown
  onPick: (id: string) => void
  onSave: (event: FormEvent) => void
  onCancel: () => void
}) {
  const name = useId()
  const ids = useId()
  // The focus starts on the one picked, or on the first when none is.
  const focused = draft.picked ?? installed[0]?.id

  return (
    <form
      key={draft.opened}
      aria-label="Choose the methodology"
      className={styles.confirming}
      noValidate
      onSubmit={onSave}
    >
      <fieldset className={`${styles.priorities} ${styles.whole}`}>
        <legend>Methodologies installed</legend>
        <div className={styles.methodologyChoices}>
          {installed.map((one) => (
            <label key={one.id} className={styles.methodologyChoice}>
              <input
                type="radio"
                name={name}
                value={one.id}
                checked={draft.picked === one.id}
                autoFocus={one.id === focused}
                aria-labelledby={`${ids}-name-${one.id}`}
                aria-describedby={`${ids}-summary-${one.id}`}
                onChange={() => onPick(one.id)}
              />
              <span>
                <span
                  id={`${ids}-name-${one.id}`}
                  className={styles.methodologyChoiceName}
                >
                  {one.name}
                </span>
                <span
                  id={`${ids}-summary-${one.id}`}
                  className={styles.methodologyChoiceSummary}
                >
                  {one.summary}
                  {one.meant_for !== null && ` ${one.meant_for.sentence}`}
                </span>
              </span>
            </label>
          ))}
        </div>
      </fieldset>
      <div className={styles.confirmingButtons}>
        <button
          type="submit"
          className="button"
          disabled={sending || draft.picked === null}
        >
          Save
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
  )
}

/**
 * What the chosen methodology holds, in a disclosure. It is asked for only
 * once the disclosure is opened, and kept from then on.
 */
function Holds({ chosen }: { chosen: MethodologySummary }) {
  const [opened, setOpened] = useState(false)
  const asked = useMethodology(chosen.id, opened)

  return (
    <details
      className={styles.fold}
      onToggle={(event) => {
        if (event.currentTarget.open) setOpened(true)
      }}
    >
      <summary>What {chosen.name} holds</summary>
      {!opened ? null : asked.isPending ? (
        <Pending />
      ) : asked.isError ? (
        <Problem
          error={asked.error}
          retrying={asked.isFetching}
          onRetry={() => void asked.refetch()}
        />
      ) : (
        <Detail detail={asked.data} />
      )}
    </details>
  )
}

/** "1 to 2 a week", or "2 a week" when the least and the most are the same. */
function perWeek(min: number, max: number): string {
  return min === max ? `${min} a week` : `${min} to ${max} a week`
}

/** Everything the server says one methodology holds, as it says it. */
function Detail({ detail }: { detail: MethodologyDetail }) {
  const ids = useId()
  const id = (part: string) => `${ids}-${part}`
  const { distribution, key_sessions: keySessions } = detail
  const key = detail.templates.filter((one) => one.kind === 'key')
  const easy = detail.templates.filter((one) => one.kind === 'fill')

  return (
    <div className={styles.methodologyDetail}>
      <div role="group" aria-labelledby={id('week')}>
        <h3 id={id('week')} className={styles.subheading}>
          The week
        </h3>
        <SharesTable
          caption="Shares of the week"
          low={distribution.low}
          moderate={distribution.moderate}
          high={distribution.high}
        />
        <p>
          In a week planned under{' '}
          {formatDuration(distribution.short_week_under_seconds)}, each share
          may miss by up to{' '}
          {formatDuration(distribution.short_week_tolerance_seconds)}.
        </p>
        <p>
          Key sessions:{' '}
          {perWeek(keySessions.per_week_min, keySessions.per_week_max)}.
        </p>
        {keySessions.double_days !== null && (
          <p>{keySessions.double_days.sentence}</p>
        )}
        {detail.long_session.map((one) => (
          <p key={one.sport}>
            {LONG_SESSION[one.sport]}: at most{' '}
            {formatShare(one.max_share_of_week)} of the week.
          </p>
        ))}
      </div>

      <div role="group" aria-labelledby={id('sessions')}>
        <h3 id={id('sessions')} className={styles.subheading}>
          Sessions
        </h3>
        <Templates id={id('key')} name="Key sessions" templates={key} />
        <Templates id={id('easy')} name="Easy sessions" templates={easy} />
      </div>

      <div role="group" aria-labelledby={id('progression')}>
        <h3 id={id('progression')} className={styles.subheading}>
          Progression
        </h3>
        <p>{detail.progression}</p>
      </div>

      {detail.rules.length > 0 && (
        <div>
          <h3 id={id('rules')} className={styles.subheading}>
            Rules
          </h3>
          <ul aria-labelledby={id('rules')} className={styles.methodologyList}>
            {detail.rules.map((one) => (
              <li key={one.rule}>{one.sentence}</li>
            ))}
          </ul>
        </div>
      )}

      {detail.phases.length > 0 && (
        <div role="group" aria-labelledby={id('phases')}>
          <h3 id={id('phases')} className={styles.subheading}>
            Phases
          </h3>
          {detail.phases.map((phase) => (
            <div
              key={phase.name}
              role="group"
              aria-labelledby={id(`phase-${phase.name}`)}
              className={styles.methodologyPhase}
            >
              <h4
                id={id(`phase-${phase.name}`)}
                className={styles.methodologyPhaseName}
              >
                {PHASE_NAMES[phase.name]}
              </h4>
              <SharesTable
                caption={`Shares of the week in ${PHASE_NAMES[phase.name].toLowerCase()}`}
                low={phase.low}
                moderate={phase.moderate}
                high={phase.high}
              />
              {phase.weeks !== null && (
                <p>Length: {countOf(phase.weeks, 'week', 'weeks')}.</p>
              )}
              <p>
                Key sessions: {perWeek(phase.per_week_min, phase.per_week_max)}.
              </p>
              {phase.double_days !== null && (
                <p>{phase.double_days.sentence}</p>
              )}
              <p>{phase.progression}</p>
              {/* A phase's own key templates, as the server lists them. */}
              {phase.key_templates !== null && (
                <Templates
                  id={id(`phase-${phase.name}-key`)}
                  name={`Key sessions in ${PHASE_NAMES[phase.name].toLowerCase()}`}
                  templates={phase.key_templates}
                  level="h5"
                />
              )}
            </div>
          ))}
        </div>
      )}

      <div>
        <h3 id={id('sources')} className={styles.subheading}>
          Sources
        </h3>
        <ul aria-labelledby={id('sources')} className={styles.methodologyList}>
          {detail.sources.map((one) => (
            <li key={`${one.title} ${one.supports}`}>
              <span className={styles.methodologyItemName}>
                {one.url === null ? (
                  one.title
                ) : (
                  <a href={one.url} rel="noreferrer">
                    {one.title}
                  </a>
                )}
              </span>
              <span className={styles.methodologyItemLine}>
                {one.year === null ? one.author : `${one.author}, ${one.year}`}
              </span>
              <span className={styles.methodologyItemLine}>
                Backs: {one.supports}
              </span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}

/**
 * The templates of one kind, by name, each with its sport and its
 * description, the distance a key template is for and whether it is its
 * sport's long session, in the server's order.
 */
function Templates({
  id,
  name,
  templates,
  level = 'h4',
}: {
  id: string
  name: string
  templates: MethodologyTemplate[]
  /** The heading's level: a phase's own key templates stand under its name. */
  level?: 'h4' | 'h5'
}) {
  if (templates.length === 0) return null
  const Heading = level
  return (
    <>
      <Heading id={id} className={styles.methodologyPhaseName}>
        {name}
      </Heading>
      <ul aria-labelledby={id} className={styles.methodologyList}>
        {templates.map((one) => (
          <li key={one.id}>
            <span className={styles.methodologyItemName}>{one.name}</span>
            <span className={styles.methodologyItemLine}>
              {SPORT_NAMES[one.sport]}
            </span>
            <span className={styles.methodologyItemLine}>
              {one.description}
            </span>
            {/* The sentence is the server's (the Norwegian step of stage 3). */}
            {one.hr_ceiling !== null && (
              <span className={styles.methodologyItemLine}>
                {one.hr_ceiling}
              </span>
            )}
            {one.distance !== null && (
              <span className={styles.methodologyItemLine}>
                {DISTANCE_WORDS[one.distance]}
              </span>
            )}
            {one.long && (
              <span className={styles.methodologyItemLine}>
                {LONG_TEMPLATE}
              </span>
            )}
          </li>
        ))}
      </ul>
    </>
  )
}

/** The shares of the week's time in each zone: the aim, the least and the most. */
function SharesTable({
  caption,
  low,
  moderate,
  high,
}: {
  caption: string
  low: ZoneShares
  moderate: ZoneShares
  high: ZoneShares
}) {
  const zones: [string, ZoneShares][] = [
    ['Low', low],
    ['Moderate', moderate],
    ['High', high],
  ]
  return (
    <div className={styles.tableFrame}>
      <table className={`${styles.table} ${styles.sharesTable}`}>
        <caption>{caption}</caption>
        <thead>
          <tr>
            <th scope="col">Zone</th>
            <th scope="col">Aim</th>
            <th scope="col">Least</th>
            <th scope="col">Most</th>
          </tr>
        </thead>
        <tbody>
          {zones.map(([name, shares]) => (
            <tr key={name}>
              <th scope="row">{name}</th>
              <td>{formatShare(shares.target)}</td>
              <td>{formatShare(shares.min)}</td>
              <td>{formatShare(shares.max)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
