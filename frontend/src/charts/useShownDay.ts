import { useState } from 'react'

/** What chose a day: a mouse that hovers, a finger, or the keyboard. */
export type ChosenBy = 'mouse' | 'touch' | 'keys'

/**
 * Which of `count` days a chart shows: the last one, until a pointer or a key
 * chooses another.
 *
 * The choice is kept as a distance back from the last day, so it stays the
 * same day when more or fewer days are drawn.
 */
export function useShownDay(count: number) {
  const [choice, setChoice] = useState<{ back: number; by: ChosenBy } | null>(
    null,
  )
  const last = count - 1
  const shown = choice === null ? last : Math.max(0, last - choice.back)
  return {
    shown,
    /**
     * Whether to offer a way back to the last day. A mouse needs none: it
     * only has to leave the chart. A finger or a key leaves its choice behind.
     */
    canGoBack: shown !== last && choice?.by !== 'mouse',
    choose: (index: number | null, by: ChosenBy) =>
      setChoice(index === null ? null : { back: last - index, by }),
    backToLast: () => setChoice(null),
  }
}
