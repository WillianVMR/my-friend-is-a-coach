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
  MethodologySummary,
  MethodologyTemplate,
  ZoneShares,
} from '../../api/types'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { formatShare } from '../../format'
import { useWords } from '../../words/useLanguage'
import { zoneWords } from '../calendar/intensityWords'
import { phaseWords, planSportWords } from '../planning/planWords'
import {
  longSessionShareWords,
  methodologyWords,
  phaseKeySessionsWords,
  phaseSharesWords,
  templateDistanceWords,
} from './methodologyWords'
import { useReturnFocus } from './returnFocus'
import { sectionName, type SectionId } from './sections'
import styles from './settings.module.css'
import { settingsWords } from './settingsWords'

/**
 * The methodology the plan will follow, chosen from those installed (spec 3.4
 * and 9).
 *
 * The server says which are installed, which is chosen and what each holds:
 * the section repeats it, and computes nothing.
 */
export function MethodologySection() {
  const words = useWords(methodologyWords)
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
      <p className={styles.lede}>{words.lede}</p>
      <p className={styles.ledeNote}>{words.whatReadsIt}</p>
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
  const words = useWords(methodologyWords)
  const shared = useWords(settingsWords)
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
            <p className={styles.warning}>{words.gone(methodologies.gone)}</p>
          ) : (
            <p className={styles.methodologyNone}>{words.noneChosen}</p>
          )}
          {/* The server's warning and its sentence; it refuses nothing. */}
          {chosen !== null && methodologies.not_meant_for_goal !== null && (
            <p className={styles.warning}>
              {words.notMeantForGoal(
                methodologies.not_meant_for_goal,
                <a href={`#${'goal' satisfies SectionId}`}>
                  {sectionName('goal')}
                </a>,
              )}
            </p>
          )}
          <button
            ref={openButton}
            type="button"
            className={`button ${styles.methodologyButton}`}
            onClick={open}
          >
            {chosen !== null ? words.change : words.choose}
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
        {done ? shared.saved : null}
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
  const words = useWords(methodologyWords)
  const shared = useWords(settingsWords)
  const name = useId()
  const ids = useId()
  // The focus starts on the one picked, or on the first when none is.
  const focused = draft.picked ?? installed[0]?.id

  return (
    <form
      key={draft.opened}
      aria-label={words.form}
      className={styles.confirming}
      noValidate
      onSubmit={onSave}
    >
      <fieldset className={`${styles.priorities} ${styles.whole}`}>
        <legend>{words.installed}</legend>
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

/**
 * What the chosen methodology holds, in a disclosure. It is asked for only
 * once the disclosure is opened, and kept from then on.
 */
function Holds({ chosen }: { chosen: MethodologySummary }) {
  const words = useWords(methodologyWords)
  const [opened, setOpened] = useState(false)
  const asked = useMethodology(chosen.id, opened)

  return (
    <details
      className={styles.fold}
      onToggle={(event) => {
        if (event.currentTarget.open) setOpened(true)
      }}
    >
      <summary>{words.holds(chosen.name)}</summary>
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

/** Everything the server says one methodology holds, as it says it. */
function Detail({ detail }: { detail: MethodologyDetail }) {
  const words = useWords(methodologyWords)
  const longSessions = useWords(longSessionShareWords)
  const phases = useWords(phaseWords)
  const phaseShares = useWords(phaseSharesWords)
  const phaseKeySessions = useWords(phaseKeySessionsWords)
  const ids = useId()
  const id = (part: string) => `${ids}-${part}`
  const { distribution, key_sessions: keySessions } = detail
  const key = detail.templates.filter((one) => one.kind === 'key')
  const easy = detail.templates.filter((one) => one.kind === 'fill')

  return (
    <div className={styles.methodologyDetail}>
      <div role="group" aria-labelledby={id('week')}>
        <h3 id={id('week')} className={styles.subheading}>
          {words.week}
        </h3>
        <SharesTable
          caption={words.shares}
          low={distribution.low}
          moderate={distribution.moderate}
          high={distribution.high}
        />
        <p>
          {words.shortWeek(
            distribution.short_week_under_seconds,
            distribution.short_week_tolerance_seconds,
          )}
        </p>
        <KeySessionsAWeek
          least={keySessions.per_week_min}
          most={keySessions.per_week_max}
        />
        {keySessions.double_days !== null && (
          <p>{keySessions.double_days.sentence}</p>
        )}
        {detail.long_session.map((one) => (
          <p key={one.sport}>
            {longSessions[one.sport](one.max_share_of_week)}
          </p>
        ))}
      </div>

      <div role="group" aria-labelledby={id('sessions')}>
        <h3 id={id('sessions')} className={styles.subheading}>
          {words.sessions}
        </h3>
        <Templates id={id('key')} name={words.keySessions} templates={key} />
        <Templates id={id('easy')} name={words.easySessions} templates={easy} />
      </div>

      <div role="group" aria-labelledby={id('progression')}>
        <h3 id={id('progression')} className={styles.subheading}>
          {words.progression}
        </h3>
        <p>{detail.progression}</p>
      </div>

      {detail.rules.length > 0 && (
        <div>
          <h3 id={id('rules')} className={styles.subheading}>
            {words.rules}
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
            {words.phases}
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
                {phases[phase.name]}
              </h4>
              <SharesTable
                caption={phaseShares[phase.name]}
                low={phase.low}
                moderate={phase.moderate}
                high={phase.high}
              />
              {phase.weeks !== null && <p>{words.lasts(phase.weeks)}</p>}
              <KeySessionsAWeek
                least={phase.per_week_min}
                most={phase.per_week_max}
              />
              {phase.double_days !== null && (
                <p>{phase.double_days.sentence}</p>
              )}
              <p>{phase.progression}</p>
              {/* A phase's own key templates, as the server lists them. */}
              {phase.key_templates !== null && (
                <Templates
                  id={id(`phase-${phase.name}-key`)}
                  name={phaseKeySessions[phase.name]}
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
          {words.sources}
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
                {words.backs(one.supports)}
              </span>
            </li>
          ))}
        </ul>
      </div>
    </div>
  )
}

/** How many key sessions a week holds: one number when the least is the most. */
function KeySessionsAWeek({ least, most }: { least: number; most: number }) {
  const words = useWords(methodologyWords)
  return (
    <p>
      {least === most
        ? words.keySessionsAWeek(most)
        : words.keySessionsAWeekRange(least, most)}
    </p>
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
  const words = useWords(methodologyWords)
  const sports = useWords(planSportWords)
  const distances = useWords(templateDistanceWords)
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
              {sports[one.sport]}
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
                {distances[one.distance]}
              </span>
            )}
            {one.long && (
              <span className={styles.methodologyItemLine}>
                {words.longTemplate}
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
  const words = useWords(methodologyWords)
  const zones = useWords(zoneWords)
  const rows = [
    ['low', low],
    ['moderate', moderate],
    ['high', high],
  ] as const
  return (
    <div className={styles.tableFrame}>
      <table className={`${styles.table} ${styles.sharesTable}`}>
        <caption>{caption}</caption>
        <thead>
          <tr>
            <th scope="col">{words.zone}</th>
            <th scope="col">{words.aim}</th>
            <th scope="col">{words.least}</th>
            <th scope="col">{words.most}</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([zone, shares]) => (
            <tr key={zone}>
              <th scope="row">{zones[zone]}</th>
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
