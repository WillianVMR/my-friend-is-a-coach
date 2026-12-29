import { useQueryClient } from '@tanstack/react-query'
import { useId, useState } from 'react'
import {
  activityKey,
  sayAboutCopies,
  type ActivityDetail,
  type Said,
} from '../../api/activities'
import { checkInKey } from '../../api/checkIn'
import { explain } from '../../api/explain'
import { syncStatusKey } from '../../api/sync'
import { thresholdProposalsKey } from '../../api/thresholds'
import { wordsNow } from '../../words/catalog'
import { useWords } from '../../words/useLanguage'
import styles from './activity.module.css'
import { whichCountsWords } from './whichCountsWords'

/**
 * The athlete's word on a recording and its copies (spec 7.3).
 *
 * The rules decide which recording of a workout counts. Here the athlete can
 * overrule them: count this recording instead, or call it no copy of anything.
 * Either can be taken back, and then the rules decide again. So nothing asks
 * "are you sure".
 *
 * Shown on a recording that is set aside, and on one the athlete has spoken
 * about. A recording that counts by the rules alone has nothing to choose.
 *
 * What a choice changes is worked out by the server and comes back as the
 * activity's new detail. The Calendar, Statistics, the count of copies on
 * Settings and what the rides show are asked for again: all of them add up or
 * read the recordings that count.
 */
export function WhichCounts({ activity }: { activity: ActivityDetail }) {
  const words = useWords(whichCountsWords)
  const headingId = useId()
  const client = useQueryClient()
  const [sending, setSending] = useState(false)
  const [failure, setFailure] = useState<unknown>(null)

  if (activity.counts && activity.choice === null) return null

  async function say(choice: Said) {
    setSending(true)
    setFailure(null)
    try {
      const now = await sayAboutCopies(activity.id, choice)
      client.setQueryData(activityKey(activity.id), now)
      // The other recordings of the workout changed with it.
      void client.invalidateQueries({
        queryKey: ['activities'],
        predicate: (query) => query.queryKey[1] !== activity.id,
      })
      // Whether this one takes a check-in goes by whether it counts.
      void client.invalidateQueries({ queryKey: checkInKey(activity.id) })
      void client.invalidateQueries({ queryKey: ['calendar'] })
      void client.invalidateQueries({ queryKey: ['stats'] })
      void client.invalidateQueries({ queryKey: syncStatusKey })
      void client.invalidateQueries({ queryKey: thresholdProposalsKey })
    } catch (error) {
      setFailure(error)
    } finally {
      setSending(false)
    }
  }

  return (
    <section aria-labelledby={headingId} className={styles.section}>
      <h2 id={headingId} className={styles.heading}>
        {words.whichCounts}
      </h2>
      <p className={styles.said}>{whatWasSaid(activity)}</p>
      <div className={styles.choices}>
        {!activity.counts && (
          <>
            <button
              type="button"
              className="button"
              disabled={sending}
              onClick={() => void say('counts')}
            >
              {words.countThis}
            </button>
            <button
              type="button"
              className={styles.quiet}
              disabled={sending}
              onClick={() => void say('alone')}
            >
              {words.notACopy}
            </button>
          </>
        )}
        {activity.choice !== null && (
          <button
            type="button"
            className={styles.quiet}
            disabled={sending}
            onClick={() => void say('rules')}
          >
            {words.letTheRules}
          </button>
        )}
      </div>
      {failure !== null && (
        <p role="alert" className={styles.failure}>
          {explain(failure)}
        </p>
      )}
    </section>
  )
}

/** Where things stand, in the athlete's own terms. */
function whatWasSaid({ counts, choice }: ActivityDetail): string {
  const words = wordsNow(whichCountsWords)
  if (choice === 'alone') return words.alone
  if (choice === 'counts') return counts ? words.chosen : words.chosenBefore
  return words.byTheRules
}
