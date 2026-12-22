import { catalog } from './catalog'
import { plural } from './intl'

/** The few words `src/format.ts` writes itself. Units are not words: they stay as they are. */
export const formatWords = catalog({
  en: {
    /** Between the two ends of a range: +2 to +6 s. */
    to: 'to',
    hours: (count: number) => (count === 1 ? 'hour' : 'hours'),
  },
  pt: {
    to: 'a',
    hours: (count) => plural(count, { one: 'hora', other: 'horas' }),
  },
  es: {
    to: 'a',
    hours: (count) => plural(count, { one: 'hora', other: 'horas' }),
  },
})
