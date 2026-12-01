import { useSyncExternalStore } from 'react'

/**
 * From this width on there is room for a month: seven days and the week's
 * sums side by side. Below it the Calendar shows one week as a list
 * (decision D18). `calendar.module.css` uses the same width.
 */
const WIDE = '(min-width: 60rem)'

function subscribe(listener: () => void) {
  const query = window.matchMedia(WIDE)
  query.addEventListener('change', listener)
  return () => query.removeEventListener('change', listener)
}

/**
 * Whether the screen is wide enough for the month.
 *
 * Asked in code, not left to the stylesheet alone: a month and a week are
 * different requests, not one answer laid out twice.
 */
export function useWide(): boolean {
  return useSyncExternalStore(subscribe, () => window.matchMedia(WIDE).matches)
}
