import { catalog } from '../../words/catalog'

/**
 * The codes of an event in words, each catalog keyed by the server's code.
 * `goalWords.ts` keeps their English under the names Settings reads.
 */

/** The disciplines. The order of the English is the order the form offers them in. */
export const disciplineWords = catalog({
  en: {
    cycling: 'Cycling',
    running: 'Running',
    swimming: 'Swimming',
    triathlon: 'Triathlon',
  },
  pt: {
    cycling: 'Ciclismo',
    running: 'Corrida',
    swimming: 'Natação',
    triathlon: 'Triathlon',
  },
  es: {
    cycling: 'Ciclismo',
    running: 'Carrera',
    swimming: 'Natación',
    triathlon: 'Triatlón',
  },
})

/** A triathlon's formats, the named ones in the server's order, then custom. */
export const triathlonFormatWords = catalog({
  en: {
    sprint: 'Sprint',
    olympic: 'Olympic',
    half: 'Half distance',
    full: 'Full distance',
    custom: 'Custom',
  },
  pt: {
    sprint: 'Sprint',
    olympic: 'Olímpico',
    half: 'Meia distância',
    full: 'Distância completa',
    custom: 'Personalizado',
  },
  es: {
    sprint: 'Sprint',
    olympic: 'Olímpico',
    half: 'Media distancia',
    full: 'Distancia completa',
    custom: 'Personalizado',
  },
})
