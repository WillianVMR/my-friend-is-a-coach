import type { PageSection } from '../../components/OnThisPage'
import type { PlannedWeek } from '../../api/types'
import { wordsNow } from '../../words/catalog'
import { sectionWords, weekSectionWords } from './sectionWords'

/**
 * The sections of Planning that are always the same. Which of them are
 * drawn, and in what order, is the page's (`PlanningPage`); an address may
 * name one, such as `/planning#publish`. `weeks` stands where the weeks do
 * while there is none to show. Their names follow the language, so they are
 * not held here: a component asks `sectionName` or `namedSection` as it
 * renders.
 */
export const SECTIONS = {
  report: { id: 'report' },
  generate: { id: 'generate' },
  weeks: { id: 'weeks' },
  publish: { id: 'publish' },
  outline: { id: 'outline' },
  'made-from': { id: 'made-from' },
} as const satisfies Record<string, Pick<PageSection, 'id'>>

export type PlanningSectionId = keyof typeof SECTIONS

/** The name of a section in the language spoken: its heading, and its link. */
export const sectionName = (id: PlanningSectionId): string =>
  wordsNow(sectionWords)[id]

/** A section with its name in the language spoken, for "On this page". */
export const namedSection = (id: PlanningSectionId): PageSection => ({
  id: SECTIONS[id].id,
  name: sectionName(id),
})

/** A generated week's section, by its first day as the server gave it, named in the language spoken. */
export function weekSection(week: PlannedWeek): PageSection {
  return {
    id: `week-${week.week_start}`,
    name: wordsNow(weekSectionWords).name(week.week_start, week.week_end),
  }
}
