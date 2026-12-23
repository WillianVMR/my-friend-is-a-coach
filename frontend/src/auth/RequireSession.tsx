import { Navigate, Outlet, useLocation } from 'react-router'
import { useSession } from '../api/auth'
import { sharedWords } from '../components/sharedWords'
import { useWords } from '../words/useLanguage'
import { AccountSession } from './AccountSession'
import styles from './RequireSession.module.css'

/** Everything inside needs a login; without one, go to the login page. */
export function RequireSession() {
  const session = useSession()
  const location = useLocation()
  const words = useWords(sharedWords)

  if (session.isPending) {
    return <p className={styles.notice}>{words.checkingSession}</p>
  }

  if (session.isError) {
    return (
      <div className={styles.notice}>
        <p role="alert">{words.sessionUnreachable}</p>
        <button
          type="button"
          className="button"
          disabled={session.isFetching}
          onClick={() => void session.refetch()}
        >
          {words.tryAgain}
        </button>
      </div>
    )
  }

  if (!session.data) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />
  }

  return (
    <AccountSession key={session.data.name} session={session.data}>
      <Outlet />
    </AccountSession>
  )
}
