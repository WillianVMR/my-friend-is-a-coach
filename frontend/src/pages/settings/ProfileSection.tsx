import { useQueryClient } from '@tanstack/react-query'
import { useId, useRef, useState, type FormEvent, type RefObject } from 'react'
import {
  profileKey,
  saveProfile,
  useProfile,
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
 * The athlete's profile (spec 3.1 and 4.4): the sports practiced, set here,
 * and the time zone, shown as the sync copied it from Intervals.icu and
 * changed there (decided by the athlete on 2026-12-05, step 1 of stage 3).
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

/** The sports as stored, in the boxes they are changed in, and the time zone. */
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
  const [readFrom, setReadFrom] = useState(profile)
  const [chosen, setChosen] = useState<PracticedSport[]>(profile.sports)
  const [sending, setSending] = useState(false)
  const [failure, setFailure] = useState<unknown>(null)
  const [done, setDone] = useState(false)
  const returnFocus = useReturnFocus(profileKey, profile)

  // A new answer, after a save or a sync, is what the boxes start from again.
  if (profile !== readFrom) {
    setReadFrom(profile)
    setChosen(profile.sports)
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
      const now = await saveProfile({ sports: chosen })
      // Show what the server answers: the profile as it then stands.
      client.setQueryData<Profile>(profileKey, now)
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
          Plans train the bike alone for now: run and swim sessions come later,
          with the triathlon weeks.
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
