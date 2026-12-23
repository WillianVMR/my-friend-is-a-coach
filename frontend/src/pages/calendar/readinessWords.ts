import { catalog } from '../../words/catalog'

/** How each state of the server's begins the line of readiness: the state is a word. */
export const readinessStateWords = catalog({
  en: {
    green: 'Readiness: green.',
    amber: 'Readiness: amber.',
    red: 'Readiness: red.',
    not_enough_data: 'Readiness: not enough data.',
    no_recent_data: 'Readiness: no recent data.',
  },
  pt: {
    green: 'Prontidão: verde.',
    amber: 'Prontidão: amarela.',
    red: 'Prontidão: vermelha.',
    not_enough_data: 'Prontidão: dados insuficientes.',
    no_recent_data: 'Prontidão: sem dados recentes.',
  },
  es: {
    green: 'Disposición: verde.',
    amber: 'Disposición: amarilla.',
    red: 'Disposición: roja.',
    not_enough_data: 'Disposición: datos insuficientes.',
    no_recent_data: 'Disposición: sin datos recientes.',
  },
})

/** A sentence whose last word is a date: a Portuguese month brings its own full stop. */
export const closed = (sentence: string) =>
  sentence.endsWith('.') ? sentence : `${sentence}.`

/** The rest of what the line adds round the server's sentence. */
export const readinessWords = catalog({
  en: {
    readiness: 'Readiness',
    fromYesterday: (day: string) => closed(`From yesterday, ${day}`),
  },
  pt: {
    readiness: 'Prontidão',
    fromYesterday: (day) => closed(`De ontem, ${day}`),
  },
  es: {
    readiness: 'Disposición',
    fromYesterday: (day) => closed(`De ayer, ${day}`),
  },
})
