import { useQueryClient } from '@tanstack/react-query'
import { useRef, useState, type FormEvent } from 'react'
import { Navigate, useLocation } from 'react-router'
import { fetchSession, login, sessionQueryKey, useSession } from '../api/auth'
import { ApiError } from '../api/http'
import { wordsNow } from '../words/catalog'
import { useWords } from '../words/useLanguage'
import styles from './LoginPage.module.css'
import { loginWords } from './loginWords'

function explain(error: unknown): string {
  const words = wordsNow(loginWords)
  if (error instanceof ApiError && error.status === 401) {
    return words.wrong
  }
  if (error instanceof ApiError && error.status === 429) {
    if (error.retryAfterSeconds === null) {
      return words.tooMany
    }
    return words.tooManyFor(Math.ceil(error.retryAfterSeconds / 60))
  }
  return words.unreachable
}

/** The longest name the server takes (`MAX_NAME_LENGTH` in `app/api/auth.py`). */
const LONGEST_NAME = 64

export function LoginPage() {
  const words = useWords(loginWords)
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
        setProblem(wordsNow(loginWords).notKept)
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
          {words.name}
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
          {words.nameHelp}
        </p>

        <label className={styles.label} htmlFor="password">
          {words.password}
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
          {words.logIn}
        </button>
      </form>
    </main>
  )
}
