import { formatWeekdayAndDay } from '../../format'
import { catalog } from '../../words/catalog'

/**
 * The words around what adapting the week under way answered. Every sentence
 * of it is the server's, "Why:" is `weekWords`', and the change it proposes is
 * shown in the words of any preview (`previewWords.ts`).
 */
export const adaptWords = catalog({
  en: {
    /** The button, and the heading of what it opens. */
    adapt: 'Adapt the rest of this week',
    whatWasFound: 'What was found',
    /** Before the server's sentence of a session: its day, "2027-01-19", and its title. */
    ofSession: (day: string, title: string) =>
      `${formatWeekdayAndDay(day)}, ${title}:`,
  },
  pt: {
    adapt: 'Adaptar o resto desta semana',
    whatWasFound: 'O que foi encontrado',
    ofSession: (day, title) => `${formatWeekdayAndDay(day)}, ${title}:`,
  },
  es: {
    adapt: 'Adaptar el resto de esta semana',
    whatWasFound: 'Lo que se encontró',
    ofSession: (day, title) => `${formatWeekdayAndDay(day)}, ${title}:`,
  },
})
