import type { GoalDiscipline } from '../../api/types'
import { catalog } from '../../words/catalog'

/**
 * The codes of an event in words, each catalog keyed by the server's code. The
 * goal on Settings and the page of a race day read them.
 */

/** The disciplines, in the order the form offers them. */
export const DISCIPLINES: readonly GoalDiscipline[] = [
  'cycling',
  'running',
  'swimming',
  'triathlon',
]

/** A discipline by its code. */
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

/** A triathlon's formats by their codes. The server lists the named ones in order; custom comes after them. */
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
