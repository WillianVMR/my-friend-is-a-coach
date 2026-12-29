import { screen, within } from '@testing-library/react'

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

/** The entry of a day in the phone's week, found by its heading ("Tue 24 Nov"). */
export async function listed(heading: string): Promise<HTMLElement> {
  const name = await screen.findByRole('heading', { level: 3, name: heading })
  return name.closest<HTMLElement>('[data-day]')!
}

/** The block of today, first on the phone's week, or null in another week. */
export const todayBlock = () =>
  screen.queryByRole('region', { name: /^Today / })

/**
 * Where the phone's week shows what a day holds: the block of today for the
 * day that is today, its entry in the list for any other.
 */
export async function shown(heading: string): Promise<HTMLElement> {
  const entry = await listed(heading)
  return entry.hasAttribute('aria-current') ? todayBlock()! : entry
}

/** Whether one element comes before another on the page. */
export const comesBefore = (one: Element, other: Element) =>
  (one.compareDocumentPosition(other) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0

/** The names of the lines of a chart, in the order they are drawn. */
export const lines = (chart: HTMLElement) =>
  [...chart.querySelectorAll('path[data-series]')].map((line) =>
    line.getAttribute('data-series'),
  )

/** The heads of a table's columns, from left to right. */
export const heads = (table: HTMLElement) =>
  within(table)
    .getAllByRole('columnheader')
    .map((head) => head.textContent)

/** The cells of one row of a table's body, its head first; the first row unless told. */
export const cells = (table: HTMLElement, row = 0) =>
  [...table.querySelectorAll('tbody tr')[row]!.children].map(
    (cell) => cell.textContent,
  )
