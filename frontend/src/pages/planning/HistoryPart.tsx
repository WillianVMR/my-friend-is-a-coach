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
import { wordsNow } from '../../words/catalog'
import { useWords } from '../../words/useLanguage'
import { changeWords } from './changeWords'
import {
  changeKindWords,
  draftedByWords,
  historyWords,
  planBriefByWords,
} from './historyWords'
import { SessionLine } from './impactParts'
import styles from './planning.module.css'
import { previewWords } from './previewWords'
import { ViolationList } from './violations'
import { violationWords } from './violationWords'
import { useEditor } from './weekEditor'
import { weekWords } from './weekWords'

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
  const words = useWords(historyWords)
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
        {words.history}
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
  const words = useWords(historyWords)
  const briefBy = useWords(planBriefByWords)
  const lineId = useId()
  return (
    <div className={styles.historyPlan}>
      {saysPlan && (
        <h3 id={lineId} className={styles.historyPlanLine}>
          {plan.current
            ? words.generatedOn(plan.made_at)
            : words.generatedOnReplaced(plan.made_at)}
        </h3>
      )}
      {plan.brief_by !== null && (
        <p className={styles.historyWho}>{briefBy[plan.brief_by]}</p>
      )}
      {plan.brief_why !== null && <Why why={plan.brief_why} />}
      {plan.current && plan.changes.length === 0 && (
        <p className={styles.says}>{words.nothingChanged}</p>
      )}
      {plan.changes.length > 0 && (
        <ol
          aria-labelledby={saysPlan ? lineId : undefined}
          aria-label={saysPlan ? undefined : words.changes}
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
 * What a change did in words, in the language spoken: each word once, in the
 * order first sent; a revert by the instant of the change it reverts, from
 * the server's `reverts`.
 */
function whatOf(entry: ChangeEntry): string {
  if (entry.reverts !== null) {
    return wordsNow(historyWords).revertedChangeOf(entry.reverts.made_at)
  }
  const kinds = wordsNow(changeKindWords)
  const words: string[] = []
  for (const kind of entry.kinds) {
    if (kind === 'revert_change') continue
    const word = kinds[kind]
    if (!words.includes(word)) words.push(word)
  }
  return words.join(', ')
}

/** A reason as the server stored it, after "Why:". */
function Why({ why }: { why: string }) {
  const words = useWords(weekWords)
  return (
    <p className={styles.historyWho}>
      <span className={styles.briefSetName}>{words.briefLine(words.why)}</span>{' '}
      {why}
    </p>
  )
}

/**
 * One change: when, what, who drafted it and why when someone did (step 8 of
 * stage 4), its sessions before and after, the rules broken after it, and its
 * Undo or Revert.
 */
function Entry({ entry }: { entry: ChangeEntry }) {
  const words = useWords(historyWords)
  const draftedBy = useWords(draftedByWords)
  const { previewing } = useWords(changeWords)
  const { sessions } = useWords(previewWords)
  const { afterThisChange } = useWords(violationWords)
  const editor = useEditor()
  const laterId = useId()
  const isThis =
    editor?.opened?.kind === 'revert' && editor.opened.change === entry.id
  // Said only where a revert is offered (a ruling of step 13 of stage 3):
  // `changed_later` is true too for a change whose own revert set it back.
  const later = entry.takes_revert && entry.changed_later
  // One action at a time: while a change is previewed or a request is out,
  // the button waits, and says why.
  const waits = editor === null || editor.oneAtATime
  const word = entry.newest ? words.undo : words.revert
  const describedBy = [
    waits && editor !== null ? editor.waitsId : null,
    later ? laterId : null,
  ].filter((one) => one !== null)

  return (
    <li className={styles.historyEntry}>
      <p className={styles.historyWhen}>{formatDateTime(entry.made_at)}</p>
      <p className={styles.historyWhat}>
        {whatOf(entry)}
        {entry.reverted && (
          <>
            {' '}
            <span className={styles.mark}>{words.reverted}</span>
          </>
        )}
      </p>
      {entry.drafted_by !== null && (
        <p className={styles.historyWho}>{draftedBy[entry.drafted_by]}</p>
      )}
      {entry.why !== null && <Why why={entry.why} />}
      <ul aria-label={sessions} className={styles.historySessions}>
        {entry.sessions.map((one, index) => (
          <Changed key={`${index} ${one.after.id}`} changed={one} />
        ))}
      </ul>
      {entry.violations.length > 0 && (
        <div className={styles.warnings}>
          <ViolationList
            heading={afterThisChange}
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
            aria-label={(entry.newest
              ? words.undoChangeOf
              : words.revertChangeOf)(entry.made_at)}
            aria-describedby={
              describedBy.length > 0 ? describedBy.join(' ') : undefined
            }
            disabled={waits}
            onClick={(event) => editor.revert(entry.id, event.currentTarget)}
          >
            {isThis && editor.pressed === 'revert' ? previewing : word}
          </button>
          {later && (
            <p id={laterId} className={styles.says}>
              {words.laterChange}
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
  const { before } = useWords(historyWords)
  const { after } = useWords(changeWords)
  return (
    <li className={styles.impactSides}>
      <Side name={before} session={changed.before} />
      <Side name={after} session={changed.after} />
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
  const words = useWords(historyWords)
  return (
    <div className={styles.impactSide}>
      <p className={styles.impactSideName}>{name}</p>
      {session === null ? (
        // A session the change added was not there before it.
        <p className={styles.says}>{words.notThere}</p>
      ) : session.deleted ? (
        <p className={styles.says}>{words.deleted}</p>
      ) : (
        <ul className={styles.sessions}>
          <SessionLine session={session} />
        </ul>
      )}
    </div>
  )
}
