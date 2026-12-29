import serverWords from '../../mock/words.json'
import type { Language } from '../words/language'

/**
 * A sentence of the server's in `language`, as its catalogs have it
 * (`mock/words.json`), by its English there to the letter. A test answers with
 * it as the server would, and holds to it a sentence the screen says too.
 */
export function serverSays(english: string, language: Language): string {
  const entry = serverWords.find((one) => one.en === english)
  if (entry === undefined) {
    throw new Error(
      `mock/words.json does not hold "${english}": export the words again`,
    )
  }
  return entry[language]
}
