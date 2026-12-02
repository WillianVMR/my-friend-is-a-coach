/**
 * The sections of the Settings page, in the order they stand, and where each
 * is: the links under the title lead there, and so does an address that
 * names one, such as `/settings#goal`.
 */
export const SECTIONS = [
  { id: 'intervals', name: 'Intervals.icu' },
  { id: 'thresholds', name: 'Thresholds' },
  { id: 'goal', name: 'Goal' },
  { id: 'availability', name: 'Availability' },
  { id: 'preferences', name: 'Preferences' },
  { id: 'methodology', name: 'Methodology' },
] as const

export type SectionId = (typeof SECTIONS)[number]['id']
