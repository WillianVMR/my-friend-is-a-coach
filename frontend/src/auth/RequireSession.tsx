import { Navigate, Outlet, useLocation } from 'react-router'
import { useSession } from '../api/auth'
import { AccountSession } from './AccountSession'
import styles from './RequireSession.module.css'

/** Everything inside needs a login; without one, go to the login page. */
export function RequireSession() {
  const session = useSession()
  const location = useLocation()

  if (session.isPending) {
    return <p className={styles.notice}>Checking your session…</p>
  }

  if (session.isError) {
    return (
      <div className={styles.notice}>
        <p role="alert">Can't reach the server. It may be waking up.</p>
        <button
          type="button"
          className="button"
          disabled={session.isFetching}
          onClick={() => void session.refetch()}
        >
          Try again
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
