import { useQueryClient } from '@tanstack/react-query'
import { NavLink, Outlet } from 'react-router'
import { logout, sessionQueryKey } from '../api/auth'
import styles from './AppShell.module.css'
import { screens } from './screens'

/**
 * The frame around every screen: a top bar on desktop, a bottom bar on phones
 * (spec section 4). One <nav> serves both; the stylesheet moves it.
 */
export function AppShell() {
  const queryClient = useQueryClient()

  async function logOut() {
    await logout()
    queryClient.setQueryData(sessionQueryKey, false)
    // Drop everything that was fetched while logged in. The session query
    // stays: the route guard is subscribed to it.
    queryClient.removeQueries({
      predicate: (query) => query.queryKey[0] !== sessionQueryKey[0],
    })
  }

  return (
    <div className={styles.shell}>
      <header className={styles.header}>
        <span className={styles.wordmark}>My Friend Is a Coach</span>
        <nav aria-label="Screens" className={styles.nav}>
          {screens.map((screen) => (
            <NavLink key={screen.path} to={screen.path} className={styles.link}>
              <screen.Icon />
              <span>{screen.label}</span>
            </NavLink>
          ))}
        </nav>
        <button
          type="button"
          className={styles.logout}
          onClick={() => void logOut()}
        >
          Log out
        </button>
      </header>
      <main className={styles.main}>
        <Outlet />
      </main>
    </div>
  )
}
