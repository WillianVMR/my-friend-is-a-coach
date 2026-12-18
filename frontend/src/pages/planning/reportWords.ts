import type {
  LoadUnjudged,
  LoadVerdict,
  MadeFromTemplate,
  ReportClass,
  ReportSession,
  TemplateChange,
} from '../../api/types'
import { MATCH_WORDS, MISSED, UNPLANNED } from '../calendar/match'
import { levelName } from './words'

/**
 * The weekly report's codes in the screen's words (spec 13.3, stage 4 step
 * 7). Only words: every verdict, number and rule's sentence is the server's.
 */

/** The server's verdict on the week's load, in words. */
export const LOAD_VERDICT_WORDS: Record<LoadVerdict, string> = {
  below: 'Below its target.',
  within: 'Within its target.',
  above: 'Above its target.',
}

/** Why the server gave the week's load no verdict, in words. */
export const LOAD_UNJUDGED_WORDS: Record<LoadUnjudged, string> = {
  not_generated: 'Not judged: the week was not generated.',
  no_target: 'Not judged: the week had no load to aim at.',
  series_short: 'Not judged yet: the load series does not reach its Sunday.',
}

/** A session the matching has not classed yet. */
export const NOT_CLASSED = 'Not judged yet'

/**
 * The class of a planned session of the week judged, in the words the
 * Calendar says it with: a pair with no class is "Done", as there.
 */
export function classWords(kind: ReportClass | null, carried: boolean): string {
  switch (kind) {
    case 'missed':
      return MISSED
    case 'unplanned':
      return UNPLANNED
    case null:
      return carried ? MATCH_WORDS.none : NOT_CLASSED
    default:
      return MATCH_WORDS[kind]
  }
}

/**
 * A key template by its name: the title of a session of the report that it
 * made, which is the template's name in the methodology file, as the brief
 * names it; its id when no session of the report holds it.
 */
export function templateNamer(
  sessions: readonly Pick<ReportSession, 'template_id' | 'title'>[],
): (id: string) => string {
  const names = new Map<string, string>()
  for (const one of sessions) {
    if (one.template_id !== null && !names.has(one.template_id)) {
      names.set(one.template_id, one.title)
    }
  }
  return (id) => names.get(id) ?? id
}

/**
 * A template's level now and after, by name: "Short intervals: level 2 to
 * level 3", or one level when it stays.
 */
export function levelsInWords(
  name: string,
  change: Pick<TemplateChange | MadeFromTemplate, 'level' | 'after'>,
): string {
  const now = levelName(change.level).toLowerCase()
  return change.after === change.level
    ? `${name}: ${now}.`
    : `${name}: ${now} to ${levelName(change.after).toLowerCase()}.`
}
