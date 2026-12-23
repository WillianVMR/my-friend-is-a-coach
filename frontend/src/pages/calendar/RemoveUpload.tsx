import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useId, useRef, useState, type Ref } from 'react'
import { useNavigate } from 'react-router'
import { activityKey, type ActivityDetail } from '../../api/activities'
import { explain } from '../../api/explain'
import { forgetUpload, removeUpload } from '../../api/files'
import { ApiError } from '../../api/http'
import { useReturnFocus } from '../settings/returnFocus'
import styles from './activity.module.css'

/** What the button, its question and the two answers say. */
export interface RemovalWords {
  open: string
  question: string
  remove: string
  keep: string
}

/**
 * Removing an activity that Intervals.icu has not, which asks first: an upload
 * is erased here (spec 7.7), and a workout from Garmin is hidden for good. The
 * words say which. Then the Calendar is shown at its day, in the place of the
 * page in the browser's history, so that going back does not land on what is
 * gone. Give it the activity's id as its key: a question is about one activity.
 *
 * What the browser holds of the activity is dropped once this page is left, and
 * not before: while the page stands it would ask for it again. That is
 * also so when a request got no answer, since it may be gone.
 */
export function RemoveUpload({
  activity,
  words,
}: {
  activity: ActivityDetail
  words: RemovalWords
}) {
  const { id, day } = activity
  const client = useQueryClient()
  const navigate = useNavigate()
  const openButton = useRef<HTMLButtonElement>(null)
  const removeButton = useRef<HTMLButtonElement>(null)
  const [asking, setAsking] = useState(false)
  const [removing, setRemoving] = useState(false)
  const [failure, setFailure] = useState<unknown>(null)
  const returnFocus = useReturnFocus(activityKey(id), activity)
  const left = useRef(false)
  const mayBeGone = useRef(false)
  useEffect(() => {
    left.current = false
    return () => {
      left.current = true
      if (mayBeGone.current) forgetUpload(client, id)
    }
  }, [client, id])

  async function remove() {
    setRemoving(true)
    setFailure(null)
    let removed = false
    try {
      await removeUpload(id)
      removed = true
    } catch (error) {
      setFailure(error)
      setRemoving(false)
      returnFocus(() => removeButton.current)
      // A refusal removed nothing. Anything else may have.
      if (error instanceof ApiError && error.status < 500) return
    }
    mayBeGone.current = true
    if (left.current) forgetUpload(client, id)
    else if (removed) {
      void navigate(`/calendar?day=${day}`, { replace: true })
    }
  }

  if (!asking) {
    return (
      <p className={styles.out}>
        <button
          ref={openButton}
          type="button"
          className={styles.quiet}
          onClick={() => setAsking(true)}
        >
          {words.open}
        </button>
      </p>
    )
  }
  return (
    <Question
      words={words}
      removing={removing}
      failure={failure}
      removeButton={removeButton}
      onRemove={() => void remove()}
      onKeep={() => {
        setAsking(false)
        setFailure(null)
        returnFocus(() => openButton.current)
      }}
    />
  )
}

/** It takes the keyboard when it appears, so a screen reader says it. */
function Question({
  words,
  removing,
  failure,
  removeButton,
  onRemove,
  onKeep,
}: {
  words: RemovalWords
  removing: boolean
  failure: unknown
  removeButton: Ref<HTMLButtonElement>
  onRemove: () => void
  onKeep: () => void
}) {
  const questionId = useId()
  const group = useRef<HTMLDivElement>(null)
  useEffect(() => group.current?.focus(), [])

  return (
    <div
      ref={group}
      role="group"
      aria-labelledby={questionId}
      tabIndex={-1}
      className={styles.question}
    >
      <p id={questionId}>{words.question}</p>
      <div className={styles.choices}>
        <button
          ref={removeButton}
          type="button"
          className="button"
          disabled={removing}
          onClick={onRemove}
        >
          {words.remove}
        </button>
        <button
          type="button"
          className={styles.quiet}
          disabled={removing}
          onClick={onKeep}
        >
          {words.keep}
        </button>
      </div>
      {failure !== null && (
        <p role="alert" className={styles.failure}>
          {explain(failure)}
        </p>
      )}
    </div>
  )
}
