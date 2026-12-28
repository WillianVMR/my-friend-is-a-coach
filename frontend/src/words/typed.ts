import { decimalMark } from './intl'

/**
 * A decimal as the athlete types it, and as the API takes it.
 *
 * The API reads and writes one form in every language, with a decimal point
 * ("1:40.5"). In Portuguese and Spanish a field takes a comma instead and
 * refuses a point, the mirror of the English, where a comma is refused
 * ("1,000" would then be one kilometre). So the two marks change places on the
 * way: a comma typed is sent as a point, and a point typed is sent as a comma,
 * which the server refuses in its own sentence. Nothing is judged here, and
 * nothing is read as a number.
 *
 * In English both give the text as it is.
 */

const marksSwapped = (text: string) =>
  decimalMark() === '.'
    ? text
    : text.replace(/[.,]/g, (mark) => (mark === '.' ? ',' : '.'))

/** What stands in a field, as it goes into a request: "1:40,5" as "1:40.5" in Portuguese. */
export function asSent(typed: string): string {
  return marksSwapped(typed)
}

/** What a request holds, as it fills a field: "1:40.5" as "1:40,5" in Portuguese. */
export function asTyped(sent: string): string {
  return marksSwapped(sent)
}
