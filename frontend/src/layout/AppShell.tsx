import { useQueryClient } from '@tanstack/react-query'
import { useId, useRef, useState } from 'react'
import { NavLink, Outlet } from 'react-router'
import { logout, sessionQueryKey } from '../api/auth'
import styles from './AppShell.module.css'
import { CoachPanel } from './coach/CoachPanel'
import { screens } from './screens'

/**
 * The frame around every screen: a top bar on desktop, a bottom bar on phones
 * (spec section 4). One <nav> serves both; the stylesheet moves it.
 *
 * The header opens the coach on every screen. Its panel lives here, not in a
 * page, so it stays open with its conversation from one screen to the next.
 * Nothing of it is in the address: reloading the page closes it.
 */
export function AppShell() {
  const queryClient = useQueryClient()
  const panelId = useId()
  const [coachOpen, setCoachOpen] = useState(false)
  // The panel is put on the page the first time it opens, and then kept.
  const [coachOpened, setCoachOpened] = useState(false)
  const coachButton = useRef<HTMLButtonElement>(null)

  async function logOut() {
    await logout()
    queryClient.setQueryData(sessionQueryKey, false)
    // Drop everything that was fetched while logged in. The session query
    // stays: the route guard is subscribed to it.
    queryClient.removeQueries({
      predicate: (query) => query.queryKey[0] !== sessionQueryKey[0],
    })
  }

  function toggleCoach() {
    setCoachOpened(true)
    setCoachOpen((open) => !open)
  }

  function closeCoach(returnFocus: boolean) {
    setCoachOpen(false)
    if (returnFocus) coachButton.current?.focus()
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
        <div className={styles.actions}>
          <button
            ref={coachButton}
            type="button"
            className={styles.coach}
            aria-expanded={coachOpen}
            aria-controls={coachOpened ? panelId : undefined}
            onClick={toggleCoach}
          >
            Coach
          </button>
          <button
            type="button"
            className={styles.logout}
            onClick={() => void logOut()}
          >
            Log out
          </button>
        </div>
      </header>
      <div className={styles.body}>
        <main className={styles.main}>
          <Outlet />
        </main>
        {coachOpened && (
          <CoachPanel id={panelId} open={coachOpen} onClose={closeCoach} />
        )}
      </div>
    </div>
  )
}
