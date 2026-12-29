import { useId } from 'react'
import { useCheckIn, type FuelGroup } from '../../api/checkIn'
import type { FuelSaid } from '../../api/types'
import { formatWhole } from '../../format'
import type { WordsOf } from '../../words/catalog'
import { useWords } from '../../words/useLanguage'
import own from './fuelTaken.module.css'
import { fuelTakenWords, gutWords } from './fuelTakenWords'

/**
 * What the athlete took during a workout (step F2). Every number is the
 * server's, the grams an hour and the target included, and nothing here says
 * whether it was enough (decisions D1 and D2).
 */

type Words = WordsOf<(typeof fuelTakenWords)['en']>

/** The word of a number of the gut's scale; its bounds are the server's. */
function wordOfGut(
  gut: number,
  words: Readonly<Record<number, string>>,
): string | undefined {
  return words[gut]
}

/** The two questions of the form, and under them what is stored. The form keeps what is typed. */
export function FuelTaken({
  fuel,
  carbs,
  gut,
  onCarbs,
  onGut,
}: {
  fuel: FuelGroup
  /** As typed: an empty text is no answer. */
  carbs: string
  gut: string
  onCarbs: (typed: string) => void
  onGut: (chosen: string) => void
}) {
  const words = useWords(fuelTakenWords)
  const gutNames = useWords(gutWords)
  const carbsId = useId()
  const hintId = useId()
  const gutId = useId()
  const guts = Array.from(
    { length: fuel.gut_max - fuel.gut_min + 1 },
    (_, index) => fuel.gut_min + index,
  )

  return (
    <>
      <div className={own.fields}>
        <div className={own.field}>
          <label htmlFor={carbsId}>{words.carbohydrate}</label>
          {/* The form checks no value: any number typed is the server's to judge. */}
          <input
            id={carbsId}
            className={own.input}
            type="number"
            inputMode="numeric"
            step={1}
            autoComplete="off"
            value={carbs}
            aria-describedby={hintId}
            onChange={(event) => onCarbs(event.target.value)}
          />
          <p id={hintId} className={own.hint}>
            {words.inAll}
          </p>
        </div>
        <div className={own.field}>
          <label htmlFor={gutId}>{words.gut}</label>
          <select
            id={gutId}
            className={own.input}
            value={gut}
            onChange={(event) => onGut(event.target.value)}
          >
            <option value="" />
            {guts.map((one) => {
              const word = wordOfGut(one, gutNames)
              return (
                <option key={one} value={one}>
                  {word === undefined
                    ? formatWhole(one)
                    : words.gutChoice(formatWhole(one), word)}
                </option>
              )
            })}
          </select>
        </div>
      </div>
      {fuel.answer !== null && (
        <div className={own.under}>
          <TakenAgainstPlanned fuel={fuel} />
        </div>
      )}
    </>
  )
}

/** What was taken and how the gut felt, under an answer. Nothing without either. */
export function FuelAnswered({ fuel }: { fuel: FuelGroup }) {
  const words = useWords(fuelTakenWords)
  const gutNames = useWords(gutWords)
  if (fuel.answer === null) return null
  const { gut } = fuel.answer
  const word = gut === null ? undefined : wordOfGut(gut, gutNames)
  return (
    <>
      <TakenAgainstPlanned fuel={fuel} />
      {gut !== null && word !== undefined && (
        <p className={own.line}>
          {words.gutSaid(formatWhole(gut), formatWhole(fuel.gut_max), word)}
        </p>
      )}
    </>
  )
}

/** What was taken during the activity that carried a planned session out. Nothing until it is read. */
export function TakenDuring({ activityId }: { activityId: string }) {
  const words = useWords(fuelTakenWords)
  const fuel = useCheckIn(activityId).data?.fuel
  const taken = fuel === undefined ? null : takenSentence(fuel, words)
  return taken === null ? null : <p className={own.during}>{taken}</p>
}

function TakenAgainstPlanned({ fuel }: { fuel: FuelGroup }) {
  const words = useWords(fuelTakenWords)
  const taken = takenSentence(fuel, words)
  return (
    <>
      {taken !== null && <p className={own.line}>{taken}</p>}
      {fuel.target !== null && (
        <p className={own.line}>{plannedSentence(fuel.target, words)}</p>
      )}
    </>
  )
}

/** Null when no carbohydrate is stored. */
function takenSentence(fuel: FuelGroup, words: Words): string | null {
  const grams = fuel.answer?.carbs_g ?? null
  if (grams === null) return null
  return fuel.taken_g_per_hour === null
    ? words.taken(formatWhole(grams))
    : words.takenAnHour(formatWhole(grams), formatWhole(fuel.taken_g_per_hour))
}

function plannedSentence(target: FuelSaid, words: Words): string {
  switch (target.kind) {
    case 'none':
      return words.plannedNone
    case 'optional':
      return words.plannedOptional
    case 'not_in_water':
      return words.plannedNotInWater
    case 'range':
      // A range has its numbers (`FuelSaid`).
      return words.planned(
        formatWhole(target.low_g_per_hour!),
        formatWhole(target.high_g_per_hour!),
      )
  }
}
