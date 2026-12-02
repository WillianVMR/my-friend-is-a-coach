import { useQueryClient, type QueryKey } from '@tanstack/react-query'
import { useEffect, useRef } from 'react'

/** Somewhere the focus may go: found when it is time, since it may only then be on the page. */
type Place = () => HTMLElement | null

/**
 * Where the focus goes when a form closes, or when the button pressed is
 * gone: the button that opens the form again, or what stands in its place,
 * and failing those the heading above. Otherwise the focused button leaves the
 * page, the focus falls to the body, and a keyboard starts again from the top.
 *
 * `shown` is the answer the component shows. After a save it is put where the
 * answer is kept, and the screen may take another render to show it, with
 * buttons that were not there before; so the focus moves once what is shown
 * is what is kept. Call the function it returns with the places to try, in
 * order, as the form closes.
 */
export function useReturnFocus(key: QueryKey, shown: unknown) {
  const client = useQueryClient()
  const pending = useRef<Place[] | null>(null)

  // After every render: the place may come on any of them.
  useEffect(() => {
    const places = pending.current
    if (places === null || client.getQueryData(key) !== shown) return
    pending.current = null
    for (const place of places) {
      const found = place()
      if (found !== null) {
        found.focus()
        return
      }
    }
  })

  return (...places: Place[]) => {
    pending.current = places
  }
}
