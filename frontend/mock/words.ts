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

/**
 * How an answer is written as JSON for a request's `Accept-Language`: in
 * Portuguese and in Spanish every string that is exactly the English of a
 * sentence becomes that language's; anything else is written as it is.
 */
export function wordedJson(sentences: WordedSentence[]) {
  const inLanguage = {
    pt: new Map(sentences.map((one) => [one.en, one.pt])),
    es: new Map(sentences.map((one) => [one.en, one.es])),
  }
  return (body: unknown, language: string | undefined): string => {
    if (language !== 'pt' && language !== 'es') return JSON.stringify(body)
    const words = inLanguage[language]
    return JSON.stringify(body, (_key, value: unknown) =>
      typeof value === 'string' ? (words.get(value) ?? value) : value,
    )
  }
}
