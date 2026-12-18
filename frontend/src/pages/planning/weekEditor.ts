import { useQueryClient } from '@tanstack/react-query'
import {
  createContext,
  type RefObject,
  useContext,
  useEffect,
  useId,
  useRef,
  useState,
} from 'react'
import {
  applyCommands,
  askAgainAfterEdit,
  previewCommands,
  showApplied,
  weekHistoryKey,
} from '../../api/commands'
import { applyAdaptation, previewAdaptation } from '../../api/adaptWeek'
import { ApiError } from '../../api/http'
import type {
  CommandSent,
  CommandsPreview,
  EditOptions,
  PlannedWeek,
  PlanSession,
  SessionCommand,
  WeekAdaptation,
} from '../../api/types'
import {
  EMPTY_DRAFT,
  type EditDraft,
  sessionCommand,
  startingDraft,
  WITHOUT_FORM,
} from './editDraft'

/**
 * The editor of one generated week on Planning (spec 4.2, 12.1 to 12.3; step
 * 12 of stage 3): which session's actions are open or whether a session is
 * being added, the form as typed, the preview shown and the requests out.
 *
 * It offers only what the server's options list and decides nothing by a
 * date, a status or a key flag of its own (a ruling approved with the plan).
 * One action at a time (decided by the athlete on 2026-12-08, step 12 of
 * stage 3): a preview shows one change, and while it is shown, or a request
 * is out, no other session's actions, no add and no removal can be opened.
 * "Remove this week" is one more thing it opens, and its preview and apply
 * are those of any change (decided by the athlete on 2026-12-08, step 12 of
 * stage 3).
 *
 * An Undo or a Revert of the week's History is one more thing it opens (step
 * 13 of stage 3): the revert of one stored change, previewed at once with no
 * question first, the impact panel being the confirmation as for a skip, and
 * applied like any change (a ruling approved with the plan).
 *
 * "Make again" and "Apply thresholds" are two more things it opens (step 14
 * of stage 3, R15, a ruling approved with the plan): each previews its one
 * command at once, with no form and no question, the impact panel being the
 * confirmation as for a revert, and is applied like any change. Each is
 * offered where the options say so (`regenerates`, `applies_thresholds`),
 * and nowhere else.
 *
 * "Adapt the rest of this week" is one more thing it opens (step 8 of stage
 * 4), where the options say so (`adapts`): pressed, it asks the server what
 * the rules find and the one change they propose, with no question first.
 * The proposal is shown in the editor's own preview, the impact panel being
 * the confirmation, and is applied through the adaptation's own route with
 * the preview's token; with no proposal the server's sentence is shown and
 * nothing can be applied. One action at a time holds while it is open.
 */

/**
 * What is open under the week: one session's actions, the form of a session
 * added, the question before the week's sessions are removed, the revert of
 * one change of the week's History, named by its id, the week made again, or
 * the thresholds in force applied.
 */
export type Opened =
  | { kind: 'session'; id: string }
  | { kind: 'add' }
  | { kind: 'remove' }
  | { kind: 'revert'; change: string }
  | { kind: 'regenerate' }
  | { kind: 'thresholds' }
  | { kind: 'adapt' }

/** The button whose request is out, so that it alone says so. */
export type Pressed =
  | 'preview'
  | 'apply'
  | 'again'
  | 'remove'
  | 'revert'
  | 'regenerate'
  | 'thresholds'
  | 'adapt'
  | SessionCommand

/** What adapting the week answered, and the button that asked. */
export interface Adapted {
  answer: WeekAdaptation
  from: HTMLElement | null
}

/** A preview answered: the commands it shows, the server's answer and the button that asked. */
export interface Shown {
  commands: CommandSent[]
  answer: CommandsPreview
  from: HTMLElement | null
}

export interface Editor {
  week: PlannedWeek
  /** What an edit of the week may hold, when it takes one; null while it is read or when refused. */
  options: EditOptions | null
  opened: Opened | null
  /** The action chosen among the open session's, with its form or none. */
  action: SessionCommand | null
  draft: EditDraft
  pressed: Pressed | null
  /** The server's refusal of the last preview asked from a form or an action. */
  refused: unknown
  shown: Shown | null
  /**
   * What adapting the week answered while it is open; its proposal, when it
   * has one, is `shown` too.
   */
  adapted: WeekAdaptation | null
  /** An apply or a Preview again that failed; `again` offers to preview anew. */
  failed: { error: unknown; again: boolean } | null
  /** What the live region says: "Changed." once a change is applied. */
  announced: string
  /** The id of the sentence that says why a button waits. */
  waitsId: string
  changeButtonId: (session: string) => string
  addButtonId: string
  removeButtonId: string
  /** The id of the Undo or Revert button of a change of the History. */
  revertButtonId: (change: string) => string
  /** The id of "Make again". */
  regenerateButtonId: string
  /** The id of "Apply thresholds". */
  thresholdsButtonId: string
  /** The id of "Adapt the rest of this week". */
  adaptButtonId: string
  /** No other session's actions and no add may be opened now. */
  oneAtATime: boolean
  toggleSession: (session: string) => void
  toggleAdd: () => void
  toggleRemove: () => void
  close: () => void
  choose: (
    action: SessionCommand,
    session: PlanSession,
    from: HTMLElement,
  ) => void
  setDraft: (draft: EditDraft) => void
  /** Preview the revert of the change of this id, opened in place of anything else. */
  revert: (change: string, from: HTMLElement) => void
  /** Preview the week made again, opened in place of anything else. */
  regenerate: (from: HTMLElement) => void
  /** Preview the thresholds in force applied, opened in place of anything else. */
  applyThresholds: (from: HTMLElement) => void
  /** Ask what adapting the week would do, opened in place of anything else. */
  adapt: (from: HTMLElement) => void
  preview: (
    commands: CommandSent[],
    from: HTMLElement,
    pressed: Pressed,
  ) => void
  cancel: () => void
  apply: () => void
  previewAgain: (from: HTMLElement) => void
}

export const EditorContext = createContext<Editor | null>(null)

/** The editor of the week the component stands in, or null outside one. */
export const useEditor = () => useContext(EditorContext)

/** The editor's state for one week. `heading` is the week's heading, where the focus goes after an apply. */
export function useWeekEditor(
  week: PlannedWeek,
  options: EditOptions | undefined,
  heading: RefObject<HTMLElement | null>,
): Editor {
  const client = useQueryClient()
  const ids = useId()
  const [opened, setOpened] = useState<Opened | null>(null)
  const [action, setAction] = useState<SessionCommand | null>(null)
  const [draft, setDraft] = useState<EditDraft>(EMPTY_DRAFT)
  const [pressed, setPressed] = useState<Pressed | null>(null)
  const [refused, setRefused] = useState<unknown>(null)
  const [shown, setShown] = useState<Shown | null>(null)
  const [adapted, setAdapted] = useState<Adapted | null>(null)
  const [failed, setFailed] = useState<Editor['failed']>(null)
  const [announced, setAnnounced] = useState('')
  // A request out holds every other: nothing is sent twice by a second press.
  const out = useRef(false)

  // Where the focus goes once the next render is on the screen.
  const focusNext = useRef<(() => HTMLElement | null) | null>(null)
  useEffect(() => {
    const place = focusNext.current
    if (place === null) return
    focusNext.current = null
    place()?.focus()
  })

  const changeButtonId = (session: string) => `${ids}-change-${session}`
  const addButtonId = `${ids}-add`
  const removeButtonId = `${ids}-remove`
  const revertButtonId = (change: string) => `${ids}-revert-${change}`
  const regenerateButtonId = `${ids}-regenerate`
  const thresholdsButtonId = `${ids}-thresholds`
  const adaptButtonId = `${ids}-adapt`
  const byId = (id: string) => () => document.getElementById(id)

  const reset = () => {
    setOpened(null)
    setAction(null)
    setDraft(EMPTY_DRAFT)
    setRefused(null)
    setShown(null)
    setAdapted(null)
    setFailed(null)
  }

  /** The button that opened what is open, where the focus goes back. */
  const buttonOf = (was: Opened) => {
    switch (was.kind) {
      case 'add':
        return addButtonId
      case 'remove':
        return removeButtonId
      case 'revert':
        return revertButtonId(was.change)
      case 'regenerate':
        return regenerateButtonId
      case 'thresholds':
        return thresholdsButtonId
      case 'adapt':
        return adaptButtonId
      case 'session':
        return changeButtonId(was.id)
    }
  }

  const close = () => {
    if (out.current) return
    const was = opened
    reset()
    if (was !== null) {
      focusNext.current = byId(buttonOf(was))
    }
  }

  const open = (next: Opened) => {
    reset()
    setAnnounced('')
    setOpened(next)
  }

  const toggleSession = (session: string) => {
    if (out.current) return
    if (opened?.kind === 'session' && opened.id === session) close()
    else open({ kind: 'session', id: session })
  }

  const toggleAdd = () => {
    if (out.current) return
    if (opened?.kind === 'add') close()
    else open({ kind: 'add' })
  }

  const toggleRemove = () => {
    if (out.current) return
    if (opened?.kind === 'remove') close()
    else open({ kind: 'remove' })
  }

  async function preview(
    commands: CommandSent[],
    from: HTMLElement,
    which: Pressed,
  ) {
    if (out.current) return
    out.current = true
    setPressed(which)
    setRefused(null)
    setFailed(null)
    setShown(null)
    try {
      const answer = await previewCommands(week.week_start, commands)
      setShown({ commands, answer, from })
    } catch (error) {
      setRefused(error)
      // A revert refused since the History was read: the History is asked
      // again, so that what it says of the change is the server's now.
      if (
        which === 'revert' &&
        error instanceof ApiError &&
        error.status === 422
      ) {
        void client.invalidateQueries({
          queryKey: weekHistoryKey(week.week_start),
        })
      }
    } finally {
      out.current = false
      setPressed(null)
    }
  }

  const revert = (change: string, from: HTMLElement) => {
    if (out.current) return
    open({ kind: 'revert', change })
    void preview([{ type: 'revert_change', change }], from, 'revert')
  }

  // A week made again and thresholds applied: one command each, naming
  // nothing, previewed at once as a revert is.
  const regenerate = (from: HTMLElement) => {
    if (out.current) return
    open({ kind: 'regenerate' })
    void preview([{ type: 'regenerate_week' }], from, 'regenerate')
  }

  const applyThresholds = (from: HTMLElement) => {
    if (out.current) return
    open({ kind: 'thresholds' })
    void preview([{ type: 'apply_threshold' }], from, 'thresholds')
  }

  /**
   * What adapting the week answered, kept; its proposal, when it has one, is
   * shown as any change previewed, with the commands and the preview the
   * server answered.
   */
  const showAdaptation = (answer: WeekAdaptation, from: HTMLElement | null) => {
    setAdapted({ answer, from })
    setShown(
      answer.proposal === null
        ? null
        : {
            commands: answer.proposal.commands,
            answer: answer.proposal.preview,
            from,
          },
    )
  }

  async function adapt(from: HTMLElement) {
    if (out.current) return
    open({ kind: 'adapt' })
    out.current = true
    setPressed('adapt')
    try {
      showAdaptation(await previewAdaptation(week.week_start), from)
    } catch (error) {
      setRefused(error)
    } finally {
      out.current = false
      setPressed(null)
    }
  }

  const choose = (
    chosen: SessionCommand,
    session: PlanSession,
    from: HTMLElement,
  ) => {
    if (out.current) return
    setAction(chosen)
    setRefused(null)
    setShown(null)
    setFailed(null)
    if (WITHOUT_FORM.includes(chosen)) {
      const command = sessionCommand(chosen, session.id, EMPTY_DRAFT, [])
      if (command !== null) void preview([command], from, chosen)
    } else {
      setDraft(startingDraft(chosen, session))
    }
  }

  const cancel = () => {
    if (out.current || (shown === null && adapted === null)) return
    const from = shown?.from ?? adapted?.from ?? null
    setShown(null)
    // What adapting answered closes with its preview, or alone when it proposed nothing.
    setAdapted(null)
    setFailed(null)
    focusNext.current = () =>
      from !== null && from.isConnected ? from : heading.current
  }

  async function apply() {
    if (out.current || shown === null) return
    out.current = true
    setPressed('apply')
    setFailed(null)
    try {
      // A change the rules proposed is applied through their own route,
      // which stores who drafted it and why; any other through the editor's.
      const applied =
        opened?.kind === 'adapt'
          ? await applyAdaptation(week.week_start, shown.answer.token)
          : await applyCommands(
              week.week_start,
              shown.commands,
              shown.answer.token,
            )
      showApplied(client, applied)
      reset()
      setAnnounced('Changed.')
      // The button pressed may be gone with the change: the week's heading.
      focusNext.current = () => heading.current
    } catch (error) {
      // Only the sentence tells a week no longer as previewed from another
      // refusal of an apply, so every 409 offers to preview again.
      setFailed({
        error,
        again: error instanceof ApiError && error.status === 409,
      })
    } finally {
      out.current = false
      setPressed(null)
      // Answered or failed in any way: a failed apply may have landed.
      askAgainAfterEdit(client)
    }
  }

  async function previewAgain(from: HTMLElement) {
    if (out.current || shown === null) return
    out.current = true
    setPressed('again')
    const { commands } = shown
    if (opened?.kind === 'adapt') {
      // The rules are asked again: what they find and propose may have changed.
      try {
        const answer = await previewAdaptation(week.week_start)
        setFailed(null)
        showAdaptation(answer, shown.from ?? from)
      } catch (error) {
        setFailed({ error, again: true })
      } finally {
        out.current = false
        setPressed(null)
      }
      return
    }
    try {
      const answer = await previewCommands(week.week_start, commands)
      setFailed(null)
      setShown({ commands, answer, from: shown.from ?? from })
    } catch (error) {
      setFailed({ error, again: true })
    } finally {
      out.current = false
      setPressed(null)
    }
  }

  return {
    week,
    options: options !== undefined && options.refused === null ? options : null,
    opened,
    action,
    draft,
    pressed,
    refused,
    shown,
    adapted: adapted?.answer ?? null,
    failed,
    announced,
    waitsId: `${ids}-waits`,
    changeButtonId,
    addButtonId,
    removeButtonId,
    revertButtonId,
    regenerateButtonId,
    thresholdsButtonId,
    adaptButtonId,
    oneAtATime: shown !== null || adapted !== null || pressed !== null,
    toggleSession,
    toggleAdd,
    toggleRemove,
    close,
    choose,
    setDraft,
    revert,
    regenerate,
    applyThresholds,
    adapt: (from) => void adapt(from),
    preview: (commands, from, which) => void preview(commands, from, which),
    cancel,
    apply: () => void apply(),
    previewAgain: (from) => void previewAgain(from),
  }
}
