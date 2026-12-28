import type { MissingCase } from '../../api/types'
import type { PageSection } from '../../components/OnThisPage'
import { wordsNow } from '../../words/catalog'
import { sectionWords } from './sectionWords'

/**
 * The sections of the Settings page, in the order they stand, and where each
 * is: the links under the title lead there, and so does an address that
 * names one, such as `/settings#goal`. Their names follow the language, so
 * they are not held here: a component asks `sectionName` or `namedSection` as
 * it renders.
 */
export const SECTIONS = [
  'intervals',
  'files',
  'profile',
  'thresholds',
  'goal',
  'availability',
  'preferences',
  'methodology',
  'coach',
  'destinations',
] as const

export type SectionId = (typeof SECTIONS)[number]

/** The name of a section in the language spoken: its heading, and its link. */
export const sectionName = (id: SectionId): string => wordsNow(sectionWords)[id]

/** A section with its name in the language spoken, for "On this page". */
export const namedSection = (id: SectionId): PageSection => ({
  id,
  name: sectionName(id),
})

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
