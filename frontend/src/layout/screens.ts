import type { ComponentType } from 'react'
import {
  CalendarIcon,
  PlanningIcon,
  SettingsIcon,
  StatisticsIcon,
} from './icons'

export interface ScreenLink {
  path: string
  label: string
  Icon: ComponentType
}

/** The four screens of spec section 4, in the order they appear there. */
export const screens: ScreenLink[] = [
  { path: '/calendar', label: 'Calendar', Icon: CalendarIcon },
  { path: '/planning', label: 'Planning', Icon: PlanningIcon },
  { path: '/statistics', label: 'Statistics', Icon: StatisticsIcon },
  { path: '/settings', label: 'Settings', Icon: SettingsIcon },
]
