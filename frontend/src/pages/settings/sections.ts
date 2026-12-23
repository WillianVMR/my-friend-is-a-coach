import type { MissingCase } from '../../api/types'

/**
 * The sections of the Settings page, in the order they stand, and where each
 * is: the links under the title lead there, and so does an address that
 * names one, such as `/settings#goal`.
 */
export const SECTIONS = [
  { id: 'intervals', name: 'Intervals.icu' },
  { id: 'files', name: 'Files' },
  { id: 'profile', name: 'Profile' },
  { id: 'thresholds', name: 'Thresholds' },
  { id: 'goal', name: 'Goal' },
  { id: 'availability', name: 'Availability' },
  { id: 'preferences', name: 'Preferences' },
  { id: 'methodology', name: 'Methodology' },
  { id: 'coach', name: 'Coach' },
  { id: 'destinations', name: 'Destinations' },
] as const

export type SectionId = (typeof SECTIONS)[number]['id']

/** The section of Settings where each thing that is missing is put right. */
export const WHERE: Record<MissingCase, SectionId> = {
  stale_sync: 'intervals',
  no_ftp: 'thresholds',
  no_lthr: 'thresholds',
  no_threshold_pace: 'thresholds',
  no_css: 'thresholds',
  no_window: 'availability',
  no_run_window: 'availability',
  no_swim_window: 'availability',
  no_methodology: 'methodology',
}
