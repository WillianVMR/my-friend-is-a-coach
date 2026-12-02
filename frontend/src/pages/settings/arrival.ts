import { useIsFetching, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'
import { useLocation } from 'react-router'
import { SECTIONS } from './sections'

const IDS: readonly string[] = SECTIONS.map((section) => section.id)

/**
 * Bring the section the address names into view, and put the focus on its
 * heading, so that a keyboard and a screen reader land there too.
 *
 * The browser does this by itself only for what is on the page when it loads,
 * and the sections fill in as their answers come. So it is done here, once
 * nothing the page asks for is on its way any more, when the place no longer
 * moves; and once for each time the address is opened.
 */
export function useArrival() {
  const { hash, key } = useLocation()
  const client = useQueryClient()
  // Read to run again when an answer comes; the count itself is asked below.
  const fetching = useIsFetching()
  const arrived = useRef<string | null>(null)

  useEffect(() => {
    const id = hash.slice(1)
    if (!IDS.includes(id) || arrived.current === key) return
    if (fetching > 0 || client.isFetching() > 0) return
    const section = document.getElementById(id)
    if (section === null) return
    arrived.current = key
    section.querySelector('h2')?.focus({ preventScroll: true })
    section.scrollIntoView({ block: 'start' })
  }, [hash, key, fetching, client])
}
