import type { PhaseName, SetBy, WeekKind } from '../../api/types'

/**
 * The codes of a plan in the screen's words (spec 10.1 and 10.2). Only words:
 * the sentences of a plan are the server's, and are shown as it sends them.
 */

export const PHASE_NAMES: Record<PhaseName, string> = {
  base: 'Base',
  build: 'Build',
  peak: 'Peak',
  taper: 'Taper',
}

export const KIND_NAMES: Record<WeekKind, string> = {
  build: 'Build',
  recovery: 'Recovery',
  taper: 'Taper',
}

/** What gave a week its target load. */
export const SET_BY_NAMES: Record<SetBy, string> = {
  progression: 'The progression',
  ramp: 'The ramp limit',
  ceiling: 'The ceiling',
}
