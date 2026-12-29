import { useIsFetching, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'
import { useLocation, useNavigationType } from 'react-router'

/**
 * Put the focus on a section's heading and the section at the top of the window.
 * A part of a section has an `h3` for its heading.
 */
export function land(section: HTMLElement) {
  const heading = section.querySelector('h2') ?? section.querySelector('h3')
  heading?.focus({ preventScroll: true })
  section.scrollIntoView({ block: 'start' })
}

/** What `SectionLink` leaves with an address it has brought into view itself. */
export const LANDED = { landed: true }

/**
 * Bring the section the address names into view, and put the focus on its
 * heading, so that a keyboard and a screen reader land there too. Settings and
 * Planning share it; `ids` are the sections the page has, or null while the
 * page does not know them yet. A name that is not among them does nothing,
 * and goes on doing nothing should a section of that name come later.
 *
 * The browser does this by itself only for what is on the page when it loads,
 * and the sections fill in as their answers come. So it is done here, once
 * nothing the page asks for is on its way any more, when the place no longer
 * moves; and once for each time the address is opened.
 */
export function useArrival(ids: readonly string[] | null) {
  const { hash, key, state } = useLocation()
  const opened = useNavigationType()
  // Opened by a link of the page that has landed already. Going back to the
  // address, or loading it again, is an arrival like any other.
  const landed =
    opened !== 'POP' &&
    (state as Partial<typeof LANDED> | null)?.landed === true
  const client = useQueryClient()
  // Read to run again when an answer comes; the count itself is asked below.
  const fetching = useIsFetching()
  const arrived = useRef<string | null>(null)
  // An address that named no section of the page, left alone from then on.
  const nowhere = useRef<string | null>(null)

  useEffect(() => {
    if (ids === null || arrived.current === key) return
    const id = hash.slice(1)
    if (landed) {
      arrived.current = key
      return
    }
    if (!ids.includes(id)) nowhere.current = key + hash
    if (nowhere.current === key + hash) return
    if (fetching > 0 || client.isFetching() > 0) return
    const section = document.getElementById(id)
    if (section === null) return
    arrived.current = key
    land(section)
  }, [ids, hash, key, landed, fetching, client])
}
