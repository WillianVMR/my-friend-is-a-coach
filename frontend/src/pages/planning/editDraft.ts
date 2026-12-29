import type {
  CommandSent,
  EditTemplate,
  PlanSession,
  SessionCommand,
} from '../../api/types'
import { wordsNow } from '../../words/catalog'
import { planWords } from './planWords'

/**
 * A change to a generated week as it stands in a form on Planning (spec
 * 12.1; step 12 of stage 3): the fields as typed or chosen, and the command
 * they make.
 *
 * Nothing here checks a value or works out a number. Every list a field
 * offers is the server's (`GET /commands/options`), and what is sent is what
 * is chosen; the server says whether it can be. A form is held only while a
 * field it shows is empty.
 */
export interface EditDraft {
  /** A day the options list as open, "YYYY-MM-DD"; '' until one is chosen. */
  day: string
  /** "HH:MM" as typed; '' while the browser holds no whole time. */
  start: string
  /** The id of the session to swap with; '' until one is chosen. */
  other: string
  /** The id of a template the options list; '' until one is chosen. */
  template: string
  /** A level's index from 0, as a select holds it; '' until one is chosen. */
  level: string
  /** A length in seconds the options list, as a select holds it; '' until one is chosen. */
  seconds: string
}

/** Every field empty. */
export const EMPTY_DRAFT: EditDraft = {
  day: '',
  start: '',
  other: '',
  template: '',
  level: '',
  seconds: '',
}

/**
 * Where a session's form starts: every field empty, but a move's start,
 * which is the session's own (a ruling of step 12 of stage 3: a session is
 * mostly moved to another day at the same time).
 */
export function startingDraft(
  action: SessionCommand,
  session: PlanSession,
): EditDraft {
  return action === 'move_session'
    ? { ...EMPTY_DRAFT, start: session.start }
    : EMPTY_DRAFT
}

/** The commands that need no form: pressing one is its preview. */
export const WITHOUT_FORM: readonly SessionCommand[] = [
  'skip_session',
  'delete_session',
  'lock_session',
  'unlock_session',
]

/** The template a draft names, among those the options list. */
export const templateOf = (templates: EditTemplate[], draft: EditDraft) =>
  templates.find((one) => one.id === draft.template)

/** A template asks for a level: it has levels. */
export const asksLevel = (template: EditTemplate | undefined) =>
  template?.levels != null

/** A template asks for a length: an easy one, which has lengths. The benchmark ride has none. */
export const asksLength = (template: EditTemplate | undefined) =>
  template?.lengths != null

/**
 * A template that is one fixed session: not key, with neither levels nor
 * lengths, as the server lists the benchmark ride.
 */
export const isFixed = (template: EditTemplate | undefined) =>
  template !== undefined &&
  !template.key &&
  !asksLevel(template) &&
  !asksLength(template)

/**
 * The command a session's form makes, or null while a field it shows is
 * empty, which holds Preview. A level and a length are the values of a
 * select, which hold an index and a number of seconds the server listed.
 */
export function sessionCommand(
  action: SessionCommand,
  session: string,
  draft: EditDraft,
  templates: EditTemplate[],
): CommandSent | null {
  switch (action) {
    case 'move_session':
      return draft.day === '' || draft.start === ''
        ? null
        : { type: action, session, day: draft.day, start: draft.start }
    case 'swap_sessions':
      return draft.other === ''
        ? null
        : { type: action, one: session, other: draft.other }
    case 'replace_session': {
      const template = templateOf(templates, draft)
      if (template === undefined) return null
      if (!asksLevel(template)) {
        return { type: action, session, template: template.id }
      }
      return draft.level === ''
        ? null
        : {
            type: action,
            session,
            template: template.id,
            level: Number(draft.level),
          }
    }
    case 'resize_session':
      return draft.seconds === ''
        ? null
        : { type: action, session, seconds: Number(draft.seconds) }
    case 'change_level':
      return draft.level === ''
        ? null
        : { type: action, session, level: Number(draft.level) }
    case 'skip_session':
    case 'delete_session':
    case 'lock_session':
    case 'unlock_session':
      return { type: action, session }
  }
}

/**
 * The command the form of a session added makes, or null while a field it
 * shows is empty: a day, a start and a template, then a level for a template
 * with levels or a length for an easy one, and nothing more for a key
 * template without levels or for the benchmark ride.
 */
export function addCommand(
  draft: EditDraft,
  templates: EditTemplate[],
): CommandSent | null {
  const template = templateOf(templates, draft)
  if (draft.day === '' || draft.start === '' || template === undefined) {
    return null
  }
  const added = {
    type: 'add_session' as const,
    day: draft.day,
    start: draft.start,
    template: template.id,
  }
  if (asksLevel(template)) {
    return draft.level === '' ? null : { ...added, level: Number(draft.level) }
  }
  if (asksLength(template)) {
    return draft.seconds === ''
      ? null
      : { ...added, seconds: Number(draft.seconds) }
  }
  return added
}

/**
 * A session named as its line shows it, for a button's accessible name and a
 * choice in a list: "Tuesday's Endurance ride at 18:00".
 */
export const sessionName = ({ day, title, start }: NamedSession): string =>
  planWords.en.session(day, title, start)

/** `sessionName` in the language spoken; the title is the server's. */
export const sessionNameNow = ({ day, title, start }: NamedSession): string =>
  wordsNow(planWords).session(day, title, start)

type NamedSession = Pick<PlanSession, 'day' | 'start' | 'title'>
