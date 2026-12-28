import { useId } from 'react'
import { useCoachStatus, type CoachStatus } from '../../api/coach'
import { Figures, type Figure } from '../../components/Figures'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { sectionName, type SectionId } from './sections'
import styles from './settings.module.css'

/**
 * The coach (spec 4.4 and 15): whether it is connected, to which provider
 * and model, the turns of the day and what talking to it sends.
 *
 * The server says all of it. The section shows it as given, works nothing
 * out, and writes nothing.
 */
export function CoachSection() {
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
      <p className={styles.lede}>
        The coach reads your training and explains it, in the panel the header
        opens. It can draft a week&apos;s brief for you to generate, and changes
        nothing itself.
      </p>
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
  const sentId = useId()
  const connected: Figure[] =
    status.connected && status.provider !== null && status.model !== null
      ? [
          { name: 'Provider', value: status.provider },
          { name: 'Model', value: status.model },
        ]
      : []

  return (
    <>
      <Figures
        label="The coach"
        figures={[
          {
            name: 'Connection',
            value: status.connected ? 'Connected' : 'Not connected',
          },
          ...connected,
          {
            name: 'Turns today',
            value: `${status.turns_today} of ${status.turns_per_day}`,
          },
        ]}
      />
      {!status.connected && (
        <p className={styles.note}>
          The coach is not connected: whoever hosts the application connects it
          on the server, as the README explains.
        </p>
      )}
      <details className={styles.fold}>
        <summary>
          <h3 id={sentId} className={styles.subheading}>
            What talking to the coach sends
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
