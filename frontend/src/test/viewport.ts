/**
 * How wide the screen is, for a test.
 *
 * The test environment has no layout and no `matchMedia`. The Calendar asks
 * it whether the screen is wide, because a month and a week are different
 * requests, not one page laid out twice. A test is on a wide screen unless
 * it says it is on a phone.
 */

let wide = true

export function installViewport() {
  wide = true
  window.matchMedia = (query: string) =>
    ({
      matches: wide,
      media: query,
      addEventListener: () => {},
      removeEventListener: () => {},
    }) as unknown as MediaQueryList
}

/** Call before rendering. */
export function onAPhone() {
  wide = false
}
