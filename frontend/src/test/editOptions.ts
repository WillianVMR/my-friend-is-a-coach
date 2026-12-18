import type { EditOptions } from '../api/types'

/**
 * What an edit of a generated week may hold, for tests of Planning (step 12
 * of stage 3). Every week section reads its options, so a test of Planning
 * that shows a week answers them. Made up.
 */

/** The address of the options of the week from `weekStart`. */
export const editOptionsPath = (weekStart: string) =>
  `/api/v1/commands/options?week_start=${weekStart}`

/** The Sundays of the Mondays the made-up weeks of the tests start on. */
const SUNDAYS: Record<string, string> = {
  '2026-11-30': '2026-12-06',
  '2026-12-07': '2026-12-13',
  '2026-12-14': '2026-12-20',
  '2027-01-18': '2027-01-24',
}

/** A week that takes an edit and offers nothing: no session takes a command and none can be added. */
export function nothingToOffer(weekStart: string): EditOptions {
  return {
    week_start: weekStart,
    week_end: SUNDAYS[weekStart] ?? weekStart,
    refused: null,
    days: [],
    sessions: [],
    templates: [],
    adds: false,
    regenerates: false,
    applies_thresholds: false,
    adapts: false,
  }
}

/**
 * Routes that answer every made-up week's options with nothing to offer, so
 * a test of something else sees the week as before the editor.
 */
export const nothingToOfferRoutes: Record<string, () => Response> =
  Object.fromEntries(
    Object.keys(SUNDAYS).map((monday) => [
      `GET ${editOptionsPath(monday)}`,
      () => Response.json(nothingToOffer(monday)),
    ]),
  )
