import { useQueryClient } from '@tanstack/react-query'
import {
  useEffect,
  useId,
  useRef,
  useState,
  type FormEvent,
  type Ref,
  type RefObject,
} from 'react'
import { explain } from '../../api/explain'
import {
  askAgainAfterKey,
  askConnectionAgain,
  connectionKey,
  removeKey,
  saveKey,
  useConnection,
} from '../../api/intervals'
import type { IntervalsConnection } from '../../api/types'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { formatDateTime } from '../../format'
import { useReturnFocus } from './returnFocus'
import styles from './settings.module.css'

/**
 * The API key the account reaches Intervals.icu with (spec 5.6): which one is
 * in use, and the way to save, replace or remove one of its own.
 */
export function ApiKey() {
  const asked = useConnection()
  const heading = useRef<HTMLHeadingElement>(null)

  return (
    <div className={styles.block}>
      <h3 ref={heading} tabIndex={-1} className={styles.subheading}>
        API key
      </h3>
      {asked.isPending ? (
        <Pending />
      ) : asked.isError ? (
        <Problem
          error={asked.error}
          retrying={asked.isFetching}
          onRetry={() => void asked.refetch()}
        />
      ) : (
        <Standing connection={asked.data} heading={heading} />
      )}
    </div>
  )
}

function Standing({
  connection,
  heading,
}: {
  connection: IntervalsConnection
  /** The block's heading: where the focus goes when nothing nearer is there. */
  heading: RefObject<HTMLHeadingElement | null>
}) {
  const client = useQueryClient()
  const field = useRef<HTMLInputElement>(null)
  const replaceButton = useRef<HTMLButtonElement>(null)
  const removeButton = useRef<HTMLButtonElement>(null)
  const [opened, setOpened] = useState<'replace' | 'remove' | null>(null)
  const [sending, setSending] = useState(false)
  const [failure, setFailure] = useState<unknown>(null)
  const [done, setDone] = useState<string | null>(null)
  const returnFocus = useReturnFocus(connectionKey, connection)
  const typed = connection.source === 'typed'

  const open = (what: 'replace' | 'remove') => {
    setOpened(what)
    setFailure(null)
    setDone(null)
  }

  /** Send a save or a removal, and show the connection it answers. */
  async function send(
    call: () => Promise<IntervalsConnection>,
    said: string,
  ): Promise<boolean> {
    setSending(true)
    setFailure(null)
    setDone(null)
    try {
      const now = await call()
      client.setQueryData<IntervalsConnection>(connectionKey, now)
      askAgainAfterKey(client)
      setOpened(null)
      setDone(said)
      return true
    } catch (error) {
      setFailure(error)
      askConnectionAgain(client)
      return false
    } finally {
      setSending(false)
    }
  }

  async function save(apiKey: string) {
    const saved = await send(() => saveKey(apiKey), 'Saved.')
    returnFocus(
      () => (saved ? replaceButton.current : field.current),
      () => heading.current,
    )
  }

  async function remove() {
    const removed = await send(removeKey, 'Removed.')
    returnFocus(
      () => (removed ? null : removeButton.current),
      () => heading.current,
    )
  }

  return (
    <>
      <p className={styles.aside}>{inUse(connection)}</p>
      {typed && opened === null && (
        <div className={styles.confirmingButtons}>
          {connection.can_store && (
            <button
              ref={replaceButton}
              type="button"
              className={styles.quiet}
              onClick={() => open('replace')}
            >
              Replace key
            </button>
          )}
          <button
            ref={removeButton}
            type="button"
            className={styles.quiet}
            onClick={() => open('remove')}
          >
            Remove key
          </button>
        </div>
      )}
      {connection.can_store && (!typed || opened === 'replace') && (
        <KeyForm
          field={field}
          // Opened by a button, it takes the keyboard. Standing there, it does not.
          takesFocus={typed}
          sending={sending}
          failure={failure}
          onSave={save}
          onCancel={
            typed
              ? () => {
                  setOpened(null)
                  setFailure(null)
                  returnFocus(() => replaceButton.current)
                }
              : null
          }
        />
      )}
      {typed && opened === 'remove' && (
        <RemoveQuestion
          sending={sending}
          failure={failure}
          acceptButton={removeButton}
          onAccept={() => void remove()}
          onKeep={() => {
            setOpened(null)
            setFailure(null)
            returnFocus(() => removeButton.current)
          }}
        />
      )}
      {done !== null && (
        <p role="status" className={styles.confirmed}>
          {done}
        </p>
      )}
    </>
  )
}

/** Which key is in use, and what can be done about it. */
function inUse({ source, set_at, can_store }: IntervalsConnection): string {
  if (source === 'typed') {
    return set_at === null
      ? 'Connected with the API key saved here.'
      : `Connected with the API key saved here on ${formatDateTime(set_at)}.`
  }
  if (source === 'server') {
    return can_store
      ? 'Connected with the API key set on the server. A key saved here is used instead.'
      : 'Connected with the API key set on the server.'
  }
  return can_store
    ? 'Save your Intervals.icu API key to connect.'
    : 'No API key can be saved here: this server is not set up to store keys.'
}

/**
 * The field an API key is typed in. What is typed is held here alone, until
 * the save is answered, and is gone then whatever the answer.
 */
function KeyForm({
  field,
  takesFocus,
  sending,
  failure,
  onSave,
  onCancel,
}: {
  field: RefObject<HTMLInputElement | null>
  takesFocus: boolean
  sending: boolean
  failure: unknown
  onSave: (apiKey: string) => Promise<void>
  /** Null when there is nothing to go back to. */
  onCancel: (() => void) | null
}) {
  const fieldId = useId()
  const helpId = useId()
  const failureId = useId()
  const [apiKey, setApiKey] = useState('')

  async function submit(event: FormEvent) {
    event.preventDefault()
    // A key copied from a page may bring a space with it.
    await onSave(apiKey.trim())
    setApiKey('')
  }

  return (
    <form
      className={styles.confirming}
      noValidate
      onSubmit={(event) => void submit(event)}
    >
      <div className={styles.field}>
        <label htmlFor={fieldId}>Intervals.icu API key</label>
        <input
          ref={field}
          id={fieldId}
          className={styles.input}
          type="password"
          // Browsers ignore "off" on a password field and offer to save it as
          // a login. Chromium does not take a field marked as a one-time code
          // for a password. The others are how 1Password, Bitwarden and
          // LastPass are told to leave a field alone.
          autoComplete="one-time-code"
          data-1p-ignore=""
          data-bwignore=""
          data-lpignore="true"
          autoFocus={takesFocus}
          disabled={sending}
          value={apiKey}
          onChange={(event) => setApiKey(event.target.value)}
          aria-describedby={
            failure === null ? helpId : `${failureId} ${helpId}`
          }
        />
        <p id={helpId} className={styles.hint}>
          Find it on the Settings page of Intervals.icu, under Developer
          Settings. It is stored encrypted and never shown again.
        </p>
      </div>
      <div className={styles.confirmingButtons}>
        <button type="submit" className="button" disabled={sending}>
          {sending ? 'Saving\u2026' : 'Save key'}
        </button>
        {onCancel !== null && (
          <button
            type="button"
            className={styles.quiet}
            disabled={sending}
            onClick={onCancel}
          >
            Cancel
          </button>
        )}
      </div>
      {failure !== null && (
        <p id={failureId} role="alert" className={styles.failure}>
          {explain(failure)}
        </p>
      )}
    </form>
  )
}

/**
 * Whether to remove the key. It takes the keyboard when it appears, so a
 * keyboard is at the question and a screen reader says it, as the question of
 * a history import does.
 */
function RemoveQuestion({
  sending,
  failure,
  acceptButton,
  onAccept,
  onKeep,
}: {
  sending: boolean
  failure: unknown
  acceptButton: Ref<HTMLButtonElement>
  onAccept: () => void
  onKeep: () => void
}) {
  const questionId = useId()
  const meansId = useId()
  const group = useRef<HTMLDivElement>(null)
  useEffect(() => group.current?.focus(), [])

  return (
    <div
      ref={group}
      role="group"
      aria-labelledby={questionId}
      aria-describedby={meansId}
      tabIndex={-1}
      className={styles.question}
    >
      <p id={questionId}>Remove the API key saved here?</p>
      <p id={meansId}>
        What has already come in stays. If the server has a key for this
        account, that one is used from then on; otherwise nothing more comes in
        from Intervals.icu and nothing is published to it.
      </p>
      <div className={styles.confirmingButtons}>
        <button
          ref={acceptButton}
          type="button"
          className="button"
          disabled={sending}
          onClick={onAccept}
        >
          {sending ? 'Removing\u2026' : 'Remove the key'}
        </button>
        <button
          type="button"
          className={styles.quiet}
          disabled={sending}
          onClick={onKeep}
        >
          Keep it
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
