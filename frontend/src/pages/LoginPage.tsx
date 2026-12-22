import { useQueryClient } from '@tanstack/react-query'
import { useRef, useState, type FormEvent } from 'react'
import { Navigate, useLocation } from 'react-router'
import { fetchSession, login, sessionQueryKey, useSession } from '../api/auth'
import { ApiError } from '../api/http'
import styles from './LoginPage.module.css'

/** The password was right, and the browser did not hold on to the session's cookie. */
const NOT_KEPT =
  'Your browser did not keep the login. Allow cookies for this site and try again.'

function explain(error: unknown): string {
  if (error instanceof ApiError && error.status === 401) {
    return 'Wrong name or password.'
  }
  if (error instanceof ApiError && error.status === 429) {
    if (error.retryAfterSeconds === null) {
      return 'Too many attempts. Try again later.'
    }
    const minutes = Math.ceil(error.retryAfterSeconds / 60)
    return `Too many attempts. Try again in ${minutes} ${minutes === 1 ? 'minute' : 'minutes'}.`
  }
  return "Can't reach the server. It may be waking up; try again in a minute."
}

/** The longest name the server takes (`MAX_NAME_LENGTH` in `app/api/auth.py`). */
const LONGEST_NAME = 64

export function LoginPage() {
  const session = useSession()
  const queryClient = useQueryClient()
  const location = useLocation()
  const passwordField = useRef<HTMLInputElement>(null)
  const [name, setName] = useState('')
  const [password, setPassword] = useState('')
  const [problem, setProblem] = useState<string | null>(null)
  const [busy, setBusy] = useState(false)

  // Where the visitor was heading before being sent here.
  const from = (location.state as { from?: string } | null)?.from
  const destination = from ?? '/calendar'

  if (session.data) {
    return <Navigate to={destination} replace />
  }

  async function submit(event: FormEvent) {
    event.preventDefault()
    setBusy(true)
    setProblem(null)
    try {
      await login(name.trim(), password)
      // The server says whose account is open: without a name typed, only it knows.
      const opened = await fetchSession()
      if (opened === null) {
        setProblem(NOT_KEPT)
        setBusy(false)
        return
      }
      queryClient.setQueryData(sessionQueryKey, opened)
    } catch (error) {
      setProblem(explain(error))
      setPassword('')
      setBusy(false)
      passwordField.current?.focus()
    }
  }

  return (
    <main className={styles.page}>
      <form className={styles.form} onSubmit={(event) => void submit(event)}>
        <h1 className={styles.name}>My Friend Is a Coach</h1>
        <div className={styles.laneLine} aria-hidden="true" />

        <label className={styles.label} htmlFor="name">
          Name
        </label>
        <input
          id="name"
          name="username"
          className={styles.input}
          type="text"
          autoComplete="username"
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
          maxLength={LONGEST_NAME}
          value={name}
          onChange={(event) => setName(event.target.value)}
          aria-describedby="name-help"
        />
        <p id="name-help" className={styles.help}>
          The owner can leave this empty.
        </p>

        <label className={styles.label} htmlFor="password">
          Password
        </label>
        <input
          ref={passwordField}
          id="password"
          name="password"
          className={styles.input}
          type="password"
          autoComplete="current-password"
          autoFocus
          required
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          aria-describedby={problem ? 'login-problem' : undefined}
        />

        {problem && (
          <p id="login-problem" role="alert" className={styles.problem}>
            {problem}
          </p>
        )}

        <button type="submit" className="button" disabled={busy}>
          Log in
        </button>
      </form>
    </main>
  )
}
