import { readFileSync } from 'node:fs'
import { join } from 'node:path'

/** One sentence of the server in its three languages, as `words.json` lists them. */
export interface WordedSentence {
  en: string
  pt: string
  es: string
}

/** The server's catalogs, written by its own export (`python -m app.words.export`). */
export function readWords(): WordedSentence[] {
  const file = join(import.meta.dirname, 'words.json')
  return JSON.parse(readFileSync(file, 'utf8')) as WordedSentence[]
}

const PLACEHOLDER = /\{[a-z_]+\}/g
/** What stands between the texts of a list the server puts in a sentence. */
const JOINT = '; '

/** The English of a sentence with one placeholder, on the two sides of it. */
interface Frame {
  one: WordedSentence
  before: string
  after: string
}

/** The sentences whose English holds one placeholder, and only one. */
function framesOf(sentences: WordedSentence[]): Frame[] {
  return sentences.flatMap((one) => {
    const [before, after, ...more] = one.en.split(PLACEHOLDER)
    return before !== undefined && after !== undefined && more.length === 0
      ? [{ one, before, after }]
      : []
  })
}

/**
 * The entries whose English, joined by "; ", is the whole of a value, as the
 * server finds them (`Catalogs._listed` in `app/words/catalog.py`): an entry
 * may hold "; " itself, so neighbouring parts are tried as one, and two ways
 * to read the list are no answer. A value that is itself an entry is that one.
 */
function listed(
  value: string,
  entries: Map<string, WordedSentence>,
): WordedSentence[] | undefined {
  const exact = entries.get(value)
  if (exact !== undefined) return [exact]
  const parts = value.split(JOINT)
  // The lists that the first parts can be, by how many parts: two are doubt enough.
  const lists: WordedSentence[][][] = [[[]]]
  for (let end = 1; end <= parts.length; end += 1) {
    const found = lists.flatMap((before, start) => {
      const entry = entries.get(parts.slice(start, end).join(JOINT))
      return entry === undefined ? [] : before.map((list) => [...list, entry])
    })
    lists.push(found.slice(0, 2))
  }
  const whole = lists[parts.length] ?? []
  return whole.length === 1 ? whole[0] : undefined
}

/**
 * How an answer is written as JSON for a request's `Accept-Language`: in
 * Portuguese and in Spanish every string that is exactly the English of a
 * sentence becomes that language's; anything else is written as it is.
 *
 * One kind of template is known: a sentence with one placeholder around a
 * value that is wholly entries joined by "; ", such as the rules in the way of
 * a week. Each is worded and they are joined again. With any other value, a
 * number or a list with a piece no entry is, the text is written as it is: the
 * mock fits no other template (R450).
 *
 * A sentence that is an entry with its last full stop is found without it
 * too, and then its wording has none either: a refusal drops the stop the
 * same sentence has as a field. The server does the same
 * (`app/words`). An exact entry goes first.
 *
 * A text that ends in line breaks, as a description from a methodology's file
 * does, is found without them, and they are put back after its wording. A line
 * break anywhere else, or a space before the last ones, makes another text.
 */
export function wordedJson(sentences: WordedSentence[]) {
  const entries = new Map(sentences.map((one) => [one.en, one]))
  const frames = framesOf(sentences)
  const framed = (text: string, language: 'pt' | 'es', withStop: boolean) => {
    // A stop put back must be the sentence's own, never the end of its value.
    const fitting = frames.filter(
      ({ before, after }) =>
        text.length > before.length + after.length &&
        text.startsWith(before) &&
        text.endsWith(after) &&
        (!withStop || after.endsWith('.')),
    )
    const [frame] = fitting
    if (frame === undefined || fitting.length > 1) return undefined
    const { one, before, after } = frame
    const value = text.slice(before.length, text.length - after.length)
    const list = listed(value, entries)?.map((each) => each[language])
    return list && one[language].replace(PLACEHOLDER, () => list.join(JOINT))
  }
  return (body: unknown, language: string | undefined): string => {
    if (language !== 'pt' && language !== 'es') return JSON.stringify(body)
    const wordedLine = (text: string): string => {
      const found =
        entries.get(text)?.[language] ?? framed(text, language, false)
      if (found !== undefined || text.endsWith('.')) return found ?? text
      const stopped =
        entries.get(`${text}.`)?.[language] ??
        framed(`${text}.`, language, true)
      return stopped?.replace(/\.$/, '') ?? text
    }
    const worded = (text: string): string => {
      const said = text.replace(/\n+$/, '')
      return wordedLine(said) + text.slice(said.length)
    }
    return JSON.stringify(body, (_key, value: unknown) =>
      typeof value === 'string' ? worded(value) : value,
    )
  }
}
