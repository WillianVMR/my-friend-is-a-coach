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
import { wordsNow } from '../../words/catalog'
import { useWords } from '../../words/useLanguage'
import { apiKeyWords, keyInUseWords } from './apiKeyWords'
import { useReturnFocus } from './returnFocus'
import styles from './settings.module.css'
import { settingsWords } from './settingsWords'

/**
 * The API key the account reaches Intervals.icu with (spec 5.6): which one is
 * in use, and the way to save, replace or remove one of its own.
 */
export function ApiKey() {
  const words = useWords(apiKeyWords)
  const asked = useConnection()
  const heading = useRef<HTMLHeadingElement>(null)

  return (
    <div className={styles.block}>
      <h3 ref={heading} tabIndex={-1} className={styles.subheading}>
        {words.heading}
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
  const words = useWords(apiKeyWords)
  const shared = useWords(settingsWords)
  const client = useQueryClient()
  const field = useRef<HTMLInputElement>(null)
  const replaceButton = useRef<HTMLButtonElement>(null)
  const removeButton = useRef<HTMLButtonElement>(null)
  const [opened, setOpened] = useState<'replace' | 'remove' | null>(null)
  const [sending, setSending] = useState(false)
  const [failure, setFailure] = useState<unknown>(null)
  const [done, setDone] = useState<'saved' | 'removed' | null>(null)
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
    said: 'saved' | 'removed',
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
    const saved = await send(() => saveKey(apiKey), 'saved')
    returnFocus(
      () => (saved ? replaceButton.current : field.current),
      () => heading.current,
    )
  }

  async function remove() {
    const removed = await send(removeKey, 'removed')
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
              {words.replace}
            </button>
          )}
          <button
            ref={removeButton}
            type="button"
            className={styles.quiet}
            onClick={() => open('remove')}
          >
            {words.remove}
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
          {done === 'saved' ? shared.saved : words.removed}
        </p>
      )}
    </>
  )
}

/** Which key is in use, and what can be done about it. */
function inUse({ source, set_at, can_store }: IntervalsConnection): string {
  const words = wordsNow(keyInUseWords)
  if (source === 'typed') {
    return set_at === null ? words.savedHere : words.savedHereOn(set_at)
  }
  if (source === 'server') {
    return can_store ? words.onServer : words.onServerOnly
  }
  return can_store ? words.none : words.noneNorStore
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
  const words = useWords(apiKeyWords)
  const shared = useWords(settingsWords)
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
        <label htmlFor={fieldId}>{words.label}</label>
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
          {words.help}
        </p>
      </div>
      <div className={styles.confirmingButtons}>
        <button type="submit" className="button" disabled={sending}>
          {sending ? words.saving : words.save}
        </button>
        {onCancel !== null && (
          <button
            type="button"
            className={styles.quiet}
            disabled={sending}
            onClick={onCancel}
          >
            {shared.cancel}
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
  const words = useWords(apiKeyWords)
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
      <p id={questionId}>{words.removeQuestion}</p>
      <p id={meansId}>{words.removeMeans}</p>
      <div className={styles.confirmingButtons}>
        <button
          ref={acceptButton}
          type="button"
          className="button"
          disabled={sending}
          onClick={onAccept}
        >
          {sending ? words.removing : words.removeIt}
        </button>
        <button
          type="button"
          className={styles.quiet}
          disabled={sending}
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
