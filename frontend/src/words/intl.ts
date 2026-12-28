import { currentLanguage, LOCALES, type Language } from './language'

/**
 * What the browser itself knows of the current language (`Intl`): its dates,
 * its numbers, which plural a number takes and how a list is joined.
 */

/**
 * Something made once for each language, from its locale, and given for the
 * language the application speaks when it is asked for:
 *
 *     const whole = inEachLanguage((locale) => new Intl.NumberFormat(locale))
 *     whole().format(1000)
 */
export function inEachLanguage<T>(make: (locale: string) => T): () => T {
  const made = new Map<Language, T>()
  return () => {
    const language = currentLanguage()
    let found = made.get(language)
    if (found === undefined) {
      found = make(LOCALES[language])
      made.set(language, found)
    }
    return found
  }
}

/** The decimal mark of the current language: a point in English, a comma in the other two. */
export const decimalMark = inEachLanguage(
  (locale) =>
    new Intl.NumberFormat(locale)
      .formatToParts(0.5)
      .find((part) => part.type === 'decimal')?.value ?? '.',
)

const pluralRules = inEachLanguage((locale) => new Intl.PluralRules(locale))

/** The forms of a word. `other` stands for every form that is not given. */
export type PluralForms<T> = { other: T } & Partial<
  Record<Intl.LDMLPluralRule, T>
>

/**
 * The form `count` takes in the current language:
 * `plural(hours, { one: 'hora', other: 'horas' })`. In Portuguese 0 and 1.5
 * take the singular, in English and Spanish they do not.
 */
export function plural<T>(count: number, forms: PluralForms<T>): T {
  return forms[pluralRules().select(count)] ?? forms.other
}

const conjunction = inEachLanguage(
  (locale) => new Intl.ListFormat(locale, { type: 'conjunction' }),
)

/** Things joined with "and": "bike, run and swim", "bike, run e swim". */
export function listOf(items: readonly string[]): string {
  return conjunction().format(items)
}
