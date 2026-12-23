import type { ComponentType } from 'react'
import type { frameWords } from './frameWords'
import {
  CalendarIcon,
  PlanningIcon,
  SettingsIcon,
  StatisticsIcon,
} from './icons'

export interface ScreenLink {
  path: string
  /** Its name, as an entry of the frame's words: a word here would keep its language. */
  name: keyof typeof frameWords.en
  Icon: ComponentType
}

/** The four screens of spec section 4, in the order they appear there. */
export const screens: ScreenLink[] = [
  { path: '/calendar', name: 'calendar', Icon: CalendarIcon },
  { path: '/planning', name: 'planning', Icon: PlanningIcon },
  { path: '/statistics', name: 'statistics', Icon: StatisticsIcon },
  { path: '/settings', name: 'settings', Icon: SettingsIcon },
]
