import { useLayoutEffect, useState } from 'react'

/** Until the page has told us how wide the chart is. Also its width in tests. */
export const DEFAULT_WIDTH = 640
const MIN_WIDTH = 240

/**
 * The width a chart has on the page.
 *
 * Measured before the first paint, so the chart is never seen at a width
 * that is not its own, and again whenever its place changes size. Where
 * nothing can be measured, as in the tests, the default stands.
 */
export function useWidth(
  frame: React.RefObject<HTMLDivElement | null>,
): number {
  const [width, setWidth] = useState(DEFAULT_WIDTH)
  useLayoutEffect(() => {
    const element = frame.current
    if (element === null) return
    const take = (measured: number) => {
      if (measured > 0) setWidth(Math.max(MIN_WIDTH, Math.round(measured)))
    }
    take(element.getBoundingClientRect().width)
    if (typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(([entry]) => {
      if (entry) take(entry.contentRect.width)
    })
    observer.observe(element)
    return () => observer.disconnect()
  }, [frame])
  return width
}
