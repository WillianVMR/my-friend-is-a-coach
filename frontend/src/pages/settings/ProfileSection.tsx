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
import { useReturnFocus } from './returnFocus'
import type { SectionId } from './sections'
import styles from './settings.module.css'

/** The sports in the order the server keeps them, and their names. */
const SPORTS: Record<PracticedSport, string> = {
  bike: 'Bike',
  run: 'Run',
  swim: 'Swim',
}
const SPORT_ORDER = Object.keys(SPORTS) as PracticedSport[]

/**
 * The heart-rate weightings to choose from: the two published constants, on
 * equal terms and neither marked, then none (decided by the athlete on
 * 2026-12-07, step 4 of stage 3). The value of a choice is the radio's own
 * text; null is none.
 */
const WEIGHTINGS: { value: HrWeighting | null; label: string }[] = [
  { value: 1.67, label: '1.67' },
  { value: 1.92, label: '1.92' },
  { value: null, label: 'None' },
]

/**
 * The athlete's profile (spec 3.1 and 4.4): the sports practiced and the
 * heart-rate weighting, set here, and the time zone, shown as the sync copied
 * it from Intervals.icu and changed there (decided by the athlete on
 * 2026-12-05, step 1 of stage 3; the weighting on 2026-12-07, step 4).
 *
 * Units are metric and are not collected, so there is nothing to say of them.
 */
export function ProfileSection() {
  const headingId = useId()
  const heading = useRef<HTMLHeadingElement>(null)
  const asked = useProfile()

  return (
    <section
      id={'profile' satisfies SectionId}
      aria-labelledby={headingId}
      className={styles.section}
    >
      <h2 ref={heading} id={headingId} className={styles.heading} tabIndex={-1}>
        Profile
      </h2>
      <p className={styles.lede}>
        The sports you practice, and your time zone.
      </p>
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
        <p className={styles.note}>
          Import the history first, under Intervals.icu above: the profile
          belongs to an athlete, and there is none before anything has come in.
        </p>
      ) : (
        <Standing profile={asked.data} heading={heading} />
      )}
    </section>
  )
}

/** The sports and the weighting as stored, in the fields they are changed in, and the time zone. */
function Standing({
  profile,
  heading,
}: {
  profile: Profile
  /** The section's heading: where the focus goes when nothing nearer is there. */
  heading: RefObject<HTMLHeadingElement | null>
}) {
  const client = useQueryClient()
  const saveButton = useRef<HTMLButtonElement>(null)
  const whyId = useId()
  const weightingId = useId()
  const [readFrom, setReadFrom] = useState(profile)
  const [chosen, setChosen] = useState<PracticedSport[]>(profile.sports)
  const [weighting, setWeighting] = useState<HrWeighting | null>(
    profile.hr_weighting,
  )
  const [sending, setSending] = useState(false)
  const [failure, setFailure] = useState<unknown>(null)
  const [done, setDone] = useState(false)
  const returnFocus = useReturnFocus(profileKey, profile)

  // A new answer, after a save or a sync, is what the boxes start from again.
  if (profile !== readFrom) {
    setReadFrom(profile)
    setChosen(profile.sports)
    setWeighting(profile.hr_weighting)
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
      })
      // Show what the server answers: the profile as it then stands.
      client.setQueryData<Profile>(profileKey, now)
      // The server worked the loads out again with the weighting, and the
      // daily series after them, before it answered.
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
      <form
        className={styles.confirming}
        noValidate
        onSubmit={(event) => void save(event)}
      >
        <fieldset className={`${styles.priorities} ${styles.whole}`}>
          <legend>Sports you practice</legend>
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
                {SPORTS[sport]}
              </label>
            ))}
          </div>
        </fieldset>
        <p className={`${styles.aside} ${styles.whole}`}>
          Generate plans the sports ticked here.
        </p>
        <fieldset
          className={`${styles.priorities} ${styles.whole}`}
          aria-describedby={weightingId}
        >
          <legend>Heart-rate weighting</legend>
          <div className={styles.choices}>
            {WEIGHTINGS.map((one) => (
              <label key={one.label} className={styles.choice}>
                <input
                  type="radio"
                  name="hr_weighting"
                  value={one.label}
                  checked={weighting === one.value}
                  disabled={sending}
                  onChange={() => {
                    setWeighting(one.value)
                    setDone(false)
                  }}
                />
                {one.label}
              </label>
            ))}
          </div>
        </fieldset>
        <p id={weightingId} className={`${styles.aside} ${styles.whole}`}>
          The constant of the heart-rate load (Banister&rsquo;s TRIMP).
          Heart-rate loads of ours are worked out once it is set.
        </p>
        <div className={styles.confirmingButtons}>
          <button
            ref={saveButton}
            type="submit"
            className="button"
            disabled={sending || none}
            aria-describedby={none ? whyId : undefined}
          >
            Save
          </button>
          <p id={whyId} aria-live="polite" className={styles.why}>
            {none ? 'Choose at least one sport.' : null}
          </p>
        </div>
        {failure !== null && (
          <p role="alert" className={styles.failure}>
            {explain(failure)}
          </p>
        )}
      </form>
      <p role="status" className={styles.confirmed}>
        {done ? 'Saved.' : null}
      </p>
      <div className={styles.block}>
        <Figures
          label="Your time zone"
          figures={[{ name: 'Time zone', value: profile.timezone ?? '' }]}
        />
        <p className={styles.note}>
          It comes from Intervals.icu at each sync. Change it there.
        </p>
      </div>
    </>
  )
}
