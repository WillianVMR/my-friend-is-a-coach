import { useId, useState } from 'react'
import { useWeekHistory } from '../../api/commands'
import { explain } from '../../api/explain'
import type {
  ChangedSession,
  ChangeEntry,
  HistorySession,
  PlanHistory,
} from '../../api/types'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { formatDateTime } from '../../format'
import { useWords } from '../../words/useLanguage'
import { SessionLine } from './impactParts'
import styles from './planning.module.css'
import { ViolationList } from './violations'
import { violationWords } from './violationWords'
import { useEditor } from './weekEditor'
import { CHANGE_KINDS, DRAFTED_BY, PLAN_BRIEF_BY } from './words'

/**
 * "History" under a generated week on Planning (spec 4.2, 12.4; step 13 of
 * stage 3): the week's changes, newest first, and Undo or Revert on those
 * that take one now (rulings approved with the plan).
 *
 * Closed until opened, and nothing is asked until it is first opened; it
 * stays as the athlete left it while the page stands. Every verdict is the
 * server's: which change is the newest, whether it takes a revert, why not,
 * whether a later change also changed its sessions, whether it was reverted
 * and which change a revert reverts. The screen decides nothing by place,
 * date or status, and pairs nothing itself.
 *
 * Undo and Revert go through the week's editor: the revert is previewed at
 * once in the impact panel, which is the confirmation, and applied with the
 * preview's token like any change, one at a time.
 */
export function HistoryPart({ weekStart }: { weekStart: string }) {
  const buttonId = useId()
  const [open, setOpen] = useState(false)
  // Asked once first opened, and kept so while the page stands.
  const [asked, setAsked] = useState(false)
  const history = useWeekHistory(weekStart, asked)

  return (
    <>
      <button
        id={buttonId}
        type="button"
        className={styles.quiet}
        aria-expanded={open}
        onClick={() => {
          setOpen(!open)
          setAsked(true)
        }}
      >
        History
      </button>
      {open && (
        <div role="group" aria-labelledby={buttonId} className={styles.history}>
          {history.isPending ? (
            <Pending />
          ) : history.isError ? (
            <Problem
              error={history.error}
              retrying={history.isFetching}
              onRetry={() => void history.refetch()}
            />
          ) : (
            <>
              {/* The week takes no edit, so no change takes a revert: said once, with its full stop. */}
              {history.data.refused !== null && (
                <p className={styles.says}>{history.data.refused}.</p>
              )}
              {history.data.plans.map((plan) => (
                <PlanPart
                  key={plan.plan}
                  plan={plan}
                  // With no earlier plan nothing is said of plans.
                  saysPlan={history.data.plans.length > 1}
                />
              ))}
            </>
          )}
        </div>
      )}
    </>
  )
}

/**
 * A plan of the week and its changes. The current plan's changes take a
 * revert where the server says so; an earlier plan's are to read only, as
 * the server answers them (decided by the athlete on 2026-12-08, step 13 of
 * stage 3).
 *
 * Whose brief made the plan, and why, is said when the server gives it (step
 * 8 of stage 4), whether or not the plan has a line of its own.
 */
function PlanPart({
  plan,
  saysPlan,
}: {
  plan: PlanHistory
  saysPlan: boolean
}) {
  const lineId = useId()
  const when = formatDateTime(plan.made_at)
  return (
    <div className={styles.historyPlan}>
      {saysPlan && (
        <h3 id={lineId} className={styles.historyPlanLine}>
          {plan.current
            ? `Generated on ${when}.`
            : `Generated on ${when}, replaced since.`}
        </h3>
      )}
      {plan.brief_by !== null && (
        <p className={styles.historyWho}>{PLAN_BRIEF_BY[plan.brief_by]}</p>
      )}
      {plan.brief_why !== null && <Why why={plan.brief_why} />}
      {plan.current && plan.changes.length === 0 && (
        <p className={styles.says}>Nothing was changed in this week.</p>
      )}
      {plan.changes.length > 0 && (
        <ol
          aria-labelledby={saysPlan ? lineId : undefined}
          aria-label={saysPlan ? undefined : 'Changes'}
          className={styles.historyList}
        >
          {plan.changes.map((entry) => (
            <Entry key={entry.id} entry={entry} />
          ))}
        </ol>
      )}
    </div>
  )
}

/**
 * What a change did in words: each kind once, in the order first sent; a
 * revert by the instant of the change it reverts, from the server's
 * `reverts`.
 */
function whatOf(entry: ChangeEntry): string {
  if (entry.reverts !== null) {
    return `Reverted the change of ${formatDateTime(entry.reverts.made_at)}`
  }
  const words: string[] = []
  for (const kind of entry.kinds) {
    if (kind === 'revert_change') continue
    const word = CHANGE_KINDS[kind]
    if (!words.includes(word)) words.push(word)
  }
  return words.join(', ')
}

/** A reason as the server stored it, after "Why:". */
function Why({ why }: { why: string }) {
  return (
    <p className={styles.historyWho}>
      <span className={styles.briefSetName}>Why:</span> {why}
    </p>
  )
}

/**
 * One change: when, what, who drafted it and why when someone did (step 8 of
 * stage 4), its sessions before and after, the rules broken after it, and its
 * Undo or Revert.
 */
function Entry({ entry }: { entry: ChangeEntry }) {
  const words = useWords(violationWords)
  const editor = useEditor()
  const laterId = useId()
  const when = formatDateTime(entry.made_at)
  const isThis =
    editor?.opened?.kind === 'revert' && editor.opened.change === entry.id
  // Said only where a revert is offered (a ruling of step 13 of stage 3):
  // `changed_later` is true too for a change whose own revert set it back.
  const later = entry.takes_revert && entry.changed_later
  // One action at a time: while a change is previewed or a request is out,
  // the button waits, and says why.
  const waits = editor === null || editor.oneAtATime
  const word = entry.newest ? 'Undo' : 'Revert'
  const describedBy = [
    waits && editor !== null ? editor.waitsId : null,
    later ? laterId : null,
  ].filter((one) => one !== null)

  return (
    <li className={styles.historyEntry}>
      <p className={styles.historyWhen}>{when}</p>
      <p className={styles.historyWhat}>
        {whatOf(entry)}
        {entry.reverted && (
          <>
            {' '}
            <span className={styles.mark}>Reverted</span>
          </>
        )}
      </p>
      {entry.drafted_by !== null && (
        <p className={styles.historyWho}>{DRAFTED_BY[entry.drafted_by]}</p>
      )}
      {entry.why !== null && <Why why={entry.why} />}
      <ul aria-label="Sessions" className={styles.historySessions}>
        {entry.sessions.map((one, index) => (
          <Changed key={`${index} ${one.after.id}`} changed={one} />
        ))}
      </ul>
      {entry.violations.length > 0 && (
        <div className={styles.warnings}>
          <ViolationList
            heading={words.afterThisChange}
            level={4}
            violations={entry.violations}
          />
        </div>
      )}
      {entry.takes_revert && editor !== null && (
        <div className={styles.historyRevert}>
          <button
            id={editor.revertButtonId(entry.id)}
            type="button"
            className="button"
            aria-label={`${word} the change of ${when}`}
            aria-describedby={
              describedBy.length > 0 ? describedBy.join(' ') : undefined
            }
            disabled={waits}
            onClick={(event) => editor.revert(entry.id, event.currentTarget)}
          >
            {isThis && editor.pressed === 'revert' ? 'Previewing…' : word}
          </button>
          {later && (
            <p id={laterId} className={styles.says}>
              A later change also changed these sessions. Reverting this one
              sets them back to how they were before it, so that later change to
              them is lost too.
            </p>
          )}
        </div>
      )}
      {!entry.takes_revert && entry.refused !== null && (
        <p className={styles.says}>{entry.refused}.</p>
      )}
      {isThis && editor !== null && editor.refused !== null && (
        <p role="alert" className={styles.failure}>
          {explain(editor.refused)}
        </p>
      )}
    </li>
  )
}

/** A session the change touched or added, as it was before and as the change left it. */
function Changed({ changed }: { changed: ChangedSession }) {
  return (
    <li className={styles.impactSides}>
      <Side name="Before" session={changed.before} />
      <Side name="After" session={changed.after} />
    </li>
  )
}

function Side({
  name,
  session,
}: {
  name: string
  session: HistorySession | null
}) {
  return (
    <div className={styles.impactSide}>
      <p className={styles.impactSideName}>{name}</p>
      {session === null ? (
        // A session the change added was not there before it.
        <p className={styles.says}>Not there</p>
      ) : session.deleted ? (
        <p className={styles.says}>Deleted</p>
      ) : (
        <ul className={styles.sessions}>
          <SessionLine session={session} />
        </ul>
      )}
    </div>
  )
}
