import { useId } from 'react'
import { useCoachStatus, type CoachStatus } from '../../api/coach'
import { Figures, type Figure } from '../../components/Figures'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { useWords } from '../../words/useLanguage'
import { coachWords } from './coachWords'
import { sectionName, type SectionId } from './sections'
import styles from './settings.module.css'

/**
 * The coach (spec 4.4 and 15): whether it is connected, to which provider
 * and model, the turns of the day and what talking to it sends.
 *
 * The server says all of it. The section shows it as given, works nothing
 * out, and writes nothing. What talking to the coach sends is the server's
 * list, in English whatever is spoken until the coach's panel is worded.
 */
export function CoachSection() {
  const words = useWords(coachWords)
  const headingId = useId()
  const status = useCoachStatus()

  return (
    <section
      id={'coach' satisfies SectionId}
      aria-labelledby={headingId}
      className={styles.section}
    >
      <h2 id={headingId} className={styles.heading} tabIndex={-1}>
        {sectionName('coach')}
      </h2>
      <p className={styles.lede}>{words.lede}</p>
      {status.isPending ? (
        <Pending />
      ) : status.isError ? (
        <Problem
          error={status.error}
          retrying={status.isFetching}
          onRetry={() => void status.refetch()}
        />
      ) : (
        <Standing status={status.data} />
      )}
    </section>
  )
}

function Standing({ status }: { status: CoachStatus }) {
  const words = useWords(coachWords)
  const sentId = useId()
  const connected: Figure[] =
    status.connected && status.provider !== null && status.model !== null
      ? [
          { name: words.provider, value: status.provider },
          { name: words.model, value: status.model },
        ]
      : []

  return (
    <>
      <Figures
        label={words.theCoach}
        figures={[
          {
            name: words.connection,
            value: status.connected ? words.connected : words.notConnected,
          },
          ...connected,
          {
            name: words.turnsToday,
            value: words.turns(status.turns_today, status.turns_per_day),
          },
        ]}
      />
      {!status.connected && (
        <p className={styles.note}>{words.whoConnectsIt}</p>
      )}
      <details className={styles.fold}>
        <summary>
          <h3 id={sentId} className={styles.subheading}>
            {words.sends}
          </h3>
        </summary>
        <ul aria-labelledby={sentId} className={styles.coachSent}>
          {status.sent_to_provider.map((sentence) => (
            <li key={sentence}>{sentence}</li>
          ))}
        </ul>
      </details>
    </>
  )
}
