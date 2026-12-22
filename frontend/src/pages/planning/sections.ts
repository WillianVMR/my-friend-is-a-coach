import type { PageSection } from '../../components/OnThisPage'
import type { PlannedWeek } from '../../api/types'
import { formatDay } from '../../format'

/**
 * The sections of Planning that always have the same name. Which of them are
 * drawn, and in what order, is the page's (`PlanningPage`); an address may
 * name one, such as `/planning#publish`. `weeks` stands where the weeks do
 * while there is none to show.
 */
export const SECTIONS = {
  report: { id: 'report', name: 'Weekly report' },
  generate: { id: 'generate', name: 'Generate' },
  weeks: { id: 'weeks', name: 'This week and next' },
  publish: { id: 'publish', name: 'Publish' },
  outline: { id: 'outline', name: 'The outline' },
  'made-from': { id: 'made-from', name: 'Made from' },
} as const satisfies Record<string, PageSection>

export type PlanningSectionId = keyof typeof SECTIONS

/** A generated week's section, by its first day as the server gave it. */
export function weekSection(week: PlannedWeek): PageSection {
  return {
    id: `week-${week.week_start}`,
    name: `Week of ${formatDay(week.week_start)} to ${formatDay(week.week_end)}`,
  }
}
