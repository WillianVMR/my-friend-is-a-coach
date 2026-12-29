import { useId } from 'react'
import type { FuelSaid } from '../../api/types'
import { formatWhole } from '../../format'
import type { WordsOf } from '../../words/catalog'
import { useWords } from '../../words/useLanguage'
import styles from './activity.module.css'
import { TakenDuring } from './FuelTaken'
import { fuelWords } from './fuelWords'

/**
 * How much carbohydrate to take during a planned session (step F1). Every
 * number is the server's, and its kind and flags alone choose what is said:
 * nothing here is worked out or compared (decisions D1 and D2). Under it stands
 * what was taken, when the activity that carried the session out says it.
 */
export function Fuel({
  fuel,
  doneBy,
}: {
  fuel: FuelSaid
  /** The id of that activity, by the server's match. Null when none did. */
  doneBy: string | null
}) {
  const words = useWords(fuelWords)
  const id = useId()

  return (
    <section aria-labelledby={id} className={styles.section}>
      <h2 id={id} className={styles.heading}>
        {words.fuel}
      </h2>
      {sentencesOf(fuel, words).map((sentence) => (
        <p key={sentence} className={styles.said}>
          {sentence}
        </p>
      ))}
      <p className={styles.note}>{words.guidance}</p>
      {doneBy !== null && <TakenDuring activityId={doneBy} />}
    </section>
  )
}

/** What is said of a session's fuel, in order: what to take first, its brick last. */
function sentencesOf(
  fuel: FuelSaid,
  words: WordsOf<(typeof fuelWords)['en']>,
): string[] {
  const said = [whatToTake(fuel, words)]
  if (fuel.lower_end_enough) said.push(words.lowerEnd)
  if (fuel.mix_above_g_per_hour !== null) {
    said.push(words.mix(formatWhole(fuel.mix_above_g_per_hour)))
  }
  if (fuel.practised_up_to_g_per_hour !== null) {
    // Only a range has it, so its high end is there too (`FuelSaid`).
    said.push(
      words.practisedUpTo(formatWhole(fuel.practised_up_to_g_per_hour)),
      words.notShownFaster(formatWhole(fuel.high_g_per_hour!)),
    )
  }
  if (fuel.by_brick) said.push(words.byBrick)
  return said
}

function whatToTake(
  fuel: FuelSaid,
  words: WordsOf<(typeof fuelWords)['en']>,
): string {
  switch (fuel.kind) {
    case 'none':
      return words.none
    case 'optional':
      return words.optional
    case 'not_in_water':
      return words.notInWater
    case 'range':
      // A range has all four numbers (`FuelSaid`).
      return words.range(
        formatWhole(fuel.low_g_per_hour!),
        formatWhole(fuel.high_g_per_hour!),
        formatWhole(fuel.low_g!),
        formatWhole(fuel.high_g!),
      )
  }
}
