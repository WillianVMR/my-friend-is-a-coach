import { useQueryClient } from '@tanstack/react-query'
import { useId, useRef, useState, type FormEvent, type RefObject } from 'react'
import {
  askLoadsAgain,
  profileKey,
  saveProfile,
  useProfile,
  type HrWeighting,
  type PracticedSport,
  type Profile,
} from '../../api/athlete'
import { explain } from '../../api/explain'
import { Figures } from '../../components/Figures'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { formatFactor } from '../../format'
import { useWords } from '../../words/useLanguage'
import { planSportWords } from '../planning/planWords'
import { profileWords } from './profileWords'
import { useReturnFocus } from './returnFocus'
import { sectionName, type SectionId } from './sections'
import styles from './settings.module.css'
import { settingsWords } from './settingsWords'

/** The sports in the order the server keeps them. */
const SPORT_ORDER = ['bike', 'run', 'swim'] as const

/**
 * The heart-rate weightings to choose from: the two published constants, on
 * equal terms and neither marked, then none (decided by the athlete on
 * 2026-12-07, step 4 of stage 3). null is none.
 */
const WEIGHTINGS: (HrWeighting | null)[] = [1.67, 1.92, null]

/**
 * The athlete's profile (spec 3.1 and 4.4): the sports practiced, the
 * heart-rate weighting and the two numbers that mark a workout hot and at
 * altitude, set here, and the time zone, shown as the sync copied
 * it from Intervals.icu and changed there (decided by the athlete on
 * 2026-12-05, step 1 of stage 3; the weighting on 2026-12-07, step 4).
 *
 * Units are metric and are not collected, so there is nothing to say of them.
 */
export function ProfileSection() {
  const headingId = useId()
  const heading = useRef<HTMLHeadingElement>(null)
  const asked = useProfile()
  const words = useWords(profileWords)

  return (
    <section
      id={'profile' satisfies SectionId}
      aria-labelledby={headingId}
      className={styles.section}
    >
      <h2 ref={heading} id={headingId} className={styles.heading} tabIndex={-1}>
        {sectionName('profile')}
      </h2>
      <p className={styles.lede}>{words.lede}</p>
      {asked.isPending ? (
        <Pending />
      ) : asked.isError ? (
        <Problem
          error={asked.error}
          retrying={asked.isFetching}
          onRetry={() => void asked.refetch()}
        />
      ) : // An athlete practices one sport at least: none means there is no athlete.
      asked.data.sports.length === 0 ? (
        <p className={styles.note}>{words.importFirst}</p>
      ) : (
        <Standing profile={asked.data} heading={heading} />
      )}
    </section>
  )
}

/** A stored number as its field holds it; none is an empty field. */
const asField = (value: number | null) => (value === null ? '' : String(value))

/** What stands in a field as it is sent: an empty one is none. */
const fromField = (text: string) => (text === '' ? null : Number(text))

/** What is stored, in the fields it is changed in, and the time zone. */
function Standing({
  profile,
  heading,
}: {
  profile: Profile
  /** The section's heading: where the focus goes when nothing nearer is there. */
  heading: RefObject<HTMLHeadingElement | null>
}) {
  const client = useQueryClient()
  const words = useWords(profileWords)
  const shared = useWords(settingsWords)
  const sportNames = useWords(planSportWords)
  const saveButton = useRef<HTMLButtonElement>(null)
  const whyId = useId()
  const weightingId = useId()
  const hotId = useId()
  const altitudeId = useId()
  const numbersId = useId()
  const [readFrom, setReadFrom] = useState(profile)
  const [chosen, setChosen] = useState<PracticedSport[]>(profile.sports)
  const [weighting, setWeighting] = useState<HrWeighting | null>(
    profile.hr_weighting,
  )
  const [hotFrom, setHotFrom] = useState(asField(profile.hot_from_c))
  const [altitudeFrom, setAltitudeFrom] = useState(
    asField(profile.altitude_from_m),
  )
  const [sending, setSending] = useState(false)
  const [failure, setFailure] = useState<unknown>(null)
  const [done, setDone] = useState(false)
  const returnFocus = useReturnFocus(profileKey, profile)

  // A new answer, after a save or a sync, is what the fields start from again.
  if (profile !== readFrom) {
    setReadFrom(profile)
    setChosen(profile.sports)
    setWeighting(profile.hr_weighting)
    setHotFrom(asField(profile.hot_from_c))
    setAltitudeFrom(asField(profile.altitude_from_m))
  }

  const none = chosen.length === 0

  const tick = (sport: PracticedSport, on: boolean) => {
    // In the order the server keeps them, whatever the order of the ticks.
    setChosen((before) =>
      SPORT_ORDER.filter((one) => (one === sport ? on : before.includes(one))),
    )
    setDone(false)
  }

  async function save(event: FormEvent) {
    event.preventDefault()
    // The server refuses an empty set too; the button cannot be pressed for it.
    if (none) return
    setSending(true)
    setFailure(null)
    setDone(false)
    try {
      const now = await saveProfile({
        sports: chosen,
        hr_weighting: weighting,
        hot_from_c: fromField(hotFrom),
        altitude_from_m: fromField(altitudeFrom),
      })
      // Show what the server answers: the profile as it then stands.
      client.setQueryData<Profile>(profileKey, now)
      // The server worked the loads out again with the weighting, and the
      // daily series after them, before it answered. The two numbers mark
      // workouts, which Statistics and the page of one say.
      askLoadsAgain(client)
      setDone(true)
    } catch (error) {
      setFailure(error)
    } finally {
      setSending(false)
      // Save was disabled while it was sent, and a disabled button loses the focus.
      returnFocus(
        () => saveButton.current,
        () => heading.current,
      )
    }
  }

  return (
    <>
      {/* The server says whether a number can be, in its own sentence, so no
          limit stands on the two fields. The browser alone holds back a text it
          cannot read as a number, which would go as an empty field and erase
          the number stored. */}
      <form
        className={styles.confirming}
        onSubmit={(event) => void save(event)}
      >
        <fieldset className={`${styles.priorities} ${styles.whole}`}>
          <legend>{words.sports}</legend>
          <div className={styles.choices}>
            {SPORT_ORDER.map((sport) => (
              <label key={sport} className={styles.choice}>
                <input
                  type="checkbox"
                  value={sport}
                  checked={chosen.includes(sport)}
                  disabled={sending}
                  onChange={(event) => tick(sport, event.target.checked)}
                />
                {sportNames[sport]}
              </label>
            ))}
          </div>
        </fieldset>
        <p className={`${styles.aside} ${styles.whole}`}>
          {words.generatePlans}
        </p>
        <fieldset
          className={`${styles.priorities} ${styles.whole}`}
          aria-describedby={weightingId}
        >
          <legend>{words.weighting}</legend>
          <div className={styles.choices}>
            {WEIGHTINGS.map((one) => (
              <label key={one ?? 'none'} className={styles.choice}>
                <input
                  type="radio"
                  name="hr_weighting"
                  value={one ?? 'none'}
                  checked={weighting === one}
                  disabled={sending}
                  onChange={() => {
                    setWeighting(one)
                    setDone(false)
                  }}
                />
                {one === null ? words.noWeighting : formatFactor(one)}
              </label>
            ))}
          </div>
        </fieldset>
        <p id={weightingId} className={`${styles.aside} ${styles.whole}`}>
          {words.weightingHelp}
        </p>
        <div className={styles.field}>
          <label htmlFor={hotId}>{words.hotFrom}</label>
          <input
            id={hotId}
            className={styles.input}
            type="number"
            step="any"
            value={hotFrom}
            disabled={sending}
            aria-describedby={numbersId}
            onChange={(event) => {
              setHotFrom(event.target.value)
              setDone(false)
            }}
          />
        </div>
        <div className={styles.field}>
          <label htmlFor={altitudeId}>{words.altitudeFrom}</label>
          <input
            id={altitudeId}
            className={styles.input}
            type="number"
            step="any"
            value={altitudeFrom}
            disabled={sending}
            aria-describedby={numbersId}
            onChange={(event) => {
              setAltitudeFrom(event.target.value)
              setDone(false)
            }}
          />
        </div>
        <p id={numbersId} className={`${styles.aside} ${styles.whole}`}>
          {words.numbersHelp}
        </p>
        <div className={styles.confirmingButtons}>
          <button
            ref={saveButton}
            type="submit"
            className="button"
            disabled={sending || none}
            aria-describedby={none ? whyId : undefined}
          >
            {shared.save}
          </button>
          <p id={whyId} aria-live="polite" className={styles.why}>
            {none ? words.chooseOne : null}
          </p>
        </div>
        {failure !== null && (
          <p role="alert" className={styles.failure}>
            {explain(failure)}
          </p>
        )}
      </form>
      <p role="status" className={styles.confirmed}>
        {done ? shared.saved : null}
      </p>
      <div className={styles.block}>
        <Figures
          label={words.yourTimeZone}
          figures={[{ name: words.timeZone, value: profile.timezone ?? '' }]}
        />
        <p className={styles.note}>{words.timeZoneFrom}</p>
      </div>
    </>
  )
}
