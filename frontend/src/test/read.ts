import { within } from '@testing-library/react'

/** The names and values of a list of figures, as the screen shows them. */
export function figures(list: HTMLElement): Record<string, string> {
  const names = within(list).getAllByRole('term')
  const values = within(list).getAllByRole('definition')
  return Object.fromEntries(
    names.map((name, index) => [
      name.textContent,
      values[index]?.textContent ?? '',
    ]),
  )
}
