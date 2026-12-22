import { useId } from 'react'
import { Link } from 'react-router'
import { usePlan } from '../../api/plan'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import type { PlanningSectionId } from '../planning/sections'
import { WHERE } from './sections'
import styles from './settings.module.css'

/**
 * What is still missing before a week can be generated (spec 4.5): exactly
 * what Generate refuses before it builds one, each in the server's sentence
 * and leading to the section of this page where it is put right. A goal is
 * not among them: a plan without one follows a base.
 *
 * Before anything has come in it says nothing: the Intervals.icu section
 * already leads to the import. It loads and fails by itself, like a section.
 */
export function StillMissing() {
  const headingId = useId()
  const asked = usePlan()

  if (asked.isSuccess && (!asked.data.athlete || asked.data.next === null)) {
    return null
  }

  return (
    <section aria-labelledby={headingId} className={styles.section}>
      <h2 id={headingId} className={styles.heading}>
        Before a week can be generated
      </h2>
      {asked.isPending ? (
        <Pending />
      ) : asked.isError ? (
        <Problem
          error={asked.error}
          retrying={asked.isFetching}
          onRetry={() => void asked.refetch()}
        />
      ) : asked.data.missing.length > 0 ? (
        <ul aria-labelledby={headingId} className={styles.missing}>
          {asked.data.missing.map((one) => (
            <li key={one.case}>
              <a href={`#${WHERE[one.case]}`}>{one.sentence}</a>
            </li>
          ))}
        </ul>
      ) : (
        <p className={styles.ready}>
          Everything a week needs is here.{' '}
          <Link to={`/planning#${'generate' satisfies PlanningSectionId}`}>
            Generate it on the Planning screen
          </Link>
        </p>
      )}
    </section>
  )
}
