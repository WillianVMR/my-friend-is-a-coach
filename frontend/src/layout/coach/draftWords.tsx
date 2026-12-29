import type { ReactNode } from 'react'
import { formatDay } from '../../format'
import { unseen } from '../../pages/settings/unseen'
import { catalog } from '../../words/catalog'
import { listOf } from '../../words/intl'

/**
 * The words of the cards of the coach's drafts: a week's brief, a week's
 * sessions and a change of a week. What they share with Planning and the
 * Calendar, a session, its marks, the figures of a week and the rules it
 * breaks, is worded there. The coach's reason and a session's purpose are the
 * coach's own words, and a title and a rule's sentence the server's.
 */

/** The name of each card, by the week's first and last day, "2026-12-14". */
export const draftHeadingWords = catalog({
  en: {
    brief: (first: string, last: string) =>
      `The coach's brief for the week of ${formatDay(first)} to ${formatDay(last)}`,
    sessions: (first: string, last: string) =>
      `The coach's sessions for the week of ${formatDay(first)} to ${formatDay(last)}`,
    change: (first: string, last: string) =>
      `The coach's change for the week of ${formatDay(first)} to ${formatDay(last)}`,
  },
  pt: {
    brief: (first, last) =>
      `As orientações do treinador para a semana de ${formatDay(first)} a ${formatDay(last)}`,
    sessions: (first, last) =>
      `Os treinos do treinador para a semana de ${formatDay(first)} a ${formatDay(last)}`,
    change: (first, last) =>
      `A alteração proposta pelo treinador para a semana de ${formatDay(first)} a ${formatDay(last)}`,
  },
  es: {
    brief: (first, last) =>
      `Las indicaciones del entrenador para la semana del ${formatDay(first)} al ${formatDay(last)}`,
    sessions: (first, last) =>
      `Las sesiones del entrenador para la semana del ${formatDay(first)} al ${formatDay(last)}`,
    change: (first, last) =>
      `El cambio propuesto por el entrenador para la semana del ${formatDay(first)} al ${formatDay(last)}`,
  },
})

/**
 * What a draft says of where it stands. The cards compare two of these with a
 * refusal of the server's, to say the same thing once: `replaced` is the
 * server's sentence with a last stop, and `weekChanged` the first of its two.
 * A test holds both to `mock/words.json` in every language.
 */
export const draftStandingWords = catalog({
  en: {
    replaced: 'A newer draft replaced this one.',
    weekChanged: 'The week changed since this draft.',
    /** A brief: its week was generated from it, or is no longer the one Generate makes. */
    briefUsed: 'This week is planned with this brief.',
    generateMovedOn: 'Generate no longer makes this week.',
    sessionsUsed: 'This week uses these sessions.',
    changeUsed: 'This week has this change.',
    /** An offered draft of a week under way. */
    underWay: 'This week has started. Days that have passed stay as they are.',
  },
  pt: {
    replaced: 'Um rascunho mais recente substituiu este.',
    weekChanged: 'A semana mudou desde este rascunho.',
    briefUsed: 'Esta semana está planejada com estas orientações.',
    generateMovedOn: '“Gerar” não cria mais esta semana.',
    sessionsUsed: 'Esta semana usa estes treinos.',
    changeUsed: 'Esta semana tem esta alteração.',
    underWay:
      'Esta semana já começou. Os dias que já passaram ficam como estão.',
  },
  es: {
    replaced: 'Un borrador más reciente reemplazó a este.',
    weekChanged: 'La semana cambió desde este borrador.',
    briefUsed: 'Esta semana está planificada con estas indicaciones.',
    generateMovedOn: '«Generar» ya no crea esta semana.',
    sessionsUsed: 'Esta semana usa estas sesiones.',
    changeUsed: 'Esta semana tiene este cambio.',
    underWay:
      'Esta semana ya empezó. Los días que ya pasaron se quedan como están.',
  },
})

/** The button of each card. While a draft is generated or applied it reads Planning's words. */
export const draftButtonWords = catalog({
  en: {
    generate: 'Generate this week',
    use: 'Use this week',
    using: 'Using…',
    apply: 'Apply this change',
  },
  pt: {
    generate: 'Gerar esta semana',
    use: 'Usar esta semana',
    using: 'Usando…',
    apply: 'Aplicar esta alteração',
  },
  es: {
    generate: 'Generar esta semana',
    use: 'Usar esta semana',
    using: 'Usando…',
    apply: 'Aplicar este cambio',
  },
})

/** What a card holds. */
export const draftWords = catalog({
  en: {
    /** What a screen reader calls the lines of a brief. */
    theBrief: 'The brief',
    /** The parts a brief left, after their name: each in the words of `briefPartInLineWords`. */
    notSet: 'Not set:',
    partsNotSet: (parts: string[]) => `${parts.join(', ')}.`,
    takesAway: 'Takes away:',
    /** A session taken away, by its day, already formatted. */
    takenAway: (day: string, title: string) => `${day}: ${title}`,
    weekItMakes: 'The week this makes',
    /** A leg of a brick, by the brick's kind inside a line. */
    brickLeg: (kind: string, leg: number, legs: number) =>
      `Brick: ${kind}, leg ${leg} of ${legs}`,
    /** What a sport adds up to in the week, both already formatted. */
    timeAndLoad: (time: string, load: string) => `${time}, load ${load}`,
    /** The button that opens a session the coach wrote; it takes its title. */
    purposeAndSteps: (title: string): ReactNode => (
      <>Purpose and steps {unseen(`of ${title}`)}</>
    ),
  },
  pt: {
    theBrief: 'As orientações',
    notSet: 'Sem definir:',
    partsNotSet: (parts) => `${listOf(parts)}.`,
    takesAway: 'Treinos que saem da semana:',
    takenAway: (day, title) => `${day}: ${title}`,
    weekItMakes: 'A semana resultante',
    brickLeg: (kind, leg, legs) => `Brick: ${kind}, trecho ${leg} de ${legs}`,
    timeAndLoad: (time, load) => `${time}, carga ${load}`,
    purposeAndSteps: (title) => <>Finalidade e etapas{unseen(`: ${title}`)}</>,
  },
  es: {
    theBrief: 'Las indicaciones',
    notSet: 'Sin definir:',
    partsNotSet: (parts) => `${listOf(parts)}.`,
    takesAway: 'Sesiones que salen de la semana:',
    takenAway: (day, title) => `${day}: ${title}`,
    weekItMakes: 'La semana resultante',
    brickLeg: (kind, leg, legs) => `Brick: ${kind}, segmento ${leg} de ${legs}`,
    timeAndLoad: (time, load) => `${time}, carga ${load}`,
    purposeAndSteps: (title) => <>Finalidad y pasos{unseen(`: ${title}`)}</>,
  },
})
