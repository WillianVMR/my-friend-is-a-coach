import type { ReactNode } from 'react'
import { currentLanguage, type Language } from './language'

/**
 * The words of one area of the application, in every language, side by side in
 * one file. An entry is a string, or a function when values go in, which gives
 * a string or, where a value is an element, a React node. So each language
 * orders its own words and picks its own plural (`plural` in `intl.ts`).
 *
 * English is the measure: the type check refuses a language that lacks an
 * entry, has one too many, or whose function takes other values than the
 * English one, fewer included. A language with no use for a value still takes
 * it, as `(_count) => ...`.
 */

type Entry = string | ((...values: never[]) => ReactNode)

/** An entry as any language may write it: a string stays a string, for a label or a title. */
type Worded<English> = English extends (...values: infer Values) => infer Said
  ? (...values: Values) => [Said] extends [string] ? string : ReactNode
  : string

/** What a component gets of a catalog whose English is `English`. */
export type WordsOf<English> = {
  readonly [Name in keyof English]: Worded<English[Name]>
}

export type Catalog<English> = Readonly<Record<Language, WordsOf<English>>>

type Takes<Said> = Said extends (...values: infer Values) => unknown
  ? Values['length']
  : null

/** What is wrong with a language beside the English; nothing is, when it asks for no more than was given. */
type AsEnglish<English, Words> = {
  [Name in keyof Words]: Name extends keyof English
    ? [Takes<English[Name]>] extends [Takes<Words[Name]>]
      ? Words[Name]
      : 'takes other values than the English entry'
    : 'is not an entry of the English'
}

/** Define a catalog. The values of an English function are given their types there; the others follow. */
export function catalog<
  English extends Record<string, Entry>,
  Portuguese extends WordsOf<English>,
  Spanish extends WordsOf<English>,
>(words: {
  en: English
  pt: Portuguese & AsEnglish<English, Portuguese>
  es: Spanish & AsEnglish<English, Spanish>
}): Catalog<English> {
  return words as unknown as Catalog<English>
}

/** A catalog's words in the current language, outside a component. In one, `useWords`. */
export function wordsNow<English>(from: Catalog<English>): WordsOf<English> {
  return from[currentLanguage()]
}
