import { useState } from 'react'

/** What chose a point: a mouse that hovers, a finger, or the keyboard. */
export type ChosenBy = 'mouse' | 'touch' | 'keys'

/**
 * Which of `count` points along a chart is shown: its home, until a pointer
 * or a key chooses another.
 *
 * The home of a chart over days is its last day. The choice is kept as a
 * distance back from the last point, so on such a chart it stays the same day
 * when more or fewer days are drawn.
 */
export function useShown(count: number, home: number = count - 1) {
  const [choice, setChoice] = useState<{ back: number; by: ChosenBy } | null>(
    null,
  )
  const last = count - 1
  const shown = choice === null ? home : Math.max(0, last - choice.back)
  return {
    shown,
    /**
     * Whether to offer a way back home. A mouse needs none: it only has to
     * leave the chart. A finger or a key leaves its choice behind.
     */
    canGoBack: shown !== home && choice?.by !== 'mouse',
    choose: (index: number | null, by: ChosenBy) =>
      setChoice(index === null ? null : { back: last - index, by }),
    goHome: () => setChoice(null),
  }
}
