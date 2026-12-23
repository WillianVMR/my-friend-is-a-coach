import { catalog } from '../../words/catalog'
import { listOf } from '../../words/intl'

/**
 * What a planned session is called, wherever one is shown: its sport, its
 * brick, its double threshold day, its marks, and what was found of its event
 * edited outside. A catalog whose words are chosen by a code of the server's
 * is keyed by that code.
 *
 * The rest of Planning's words are still English, in `words.ts`, which also
 * keeps the English of these under the names Planning and the coach read.
 */

/** The sport of a session, standing alone. In small letters beside other words. */
export const sessionSportWords = catalog({
  en: { bike: 'Ride', run: 'Run', swim: 'Swim' },
  pt: { bike: 'Pedal', run: 'Corrida', swim: 'Natação' },
  es: { bike: 'Bici', run: 'Carrera', swim: 'Natación' },
})

/** The kinds of brick, in race order. In small letters after a colon. */
export const brickWords = catalog({
  en: {
    bike_run: 'Bike, then run',
    swim_bike: 'Swim, then bike',
    swim_run: 'Swim, then run',
    swim_bike_run: 'Swim, bike, then run',
  },
  pt: {
    bike_run: 'Bike e depois corrida',
    swim_bike: 'Natação e depois bike',
    swim_run: 'Natação e depois corrida',
    swim_bike_run: 'Natação, bike e depois corrida',
  },
  es: {
    bike_run: 'Bici y luego carrera',
    swim_bike: 'Natación y luego bici',
    swim_run: 'Natación y luego carrera',
    swim_bike_run: 'Natación, bici y luego carrera',
  },
})

/** A session of a double threshold day: its place on a card, and in a sentence. */
export const doubleDayWords = catalog({
  en: {
    place: (session: number, sessions: number) =>
      `Double threshold ${session} of ${sessions}`,
    sentence: (session: number, sessions: number) =>
      `Session ${session} of ${sessions} of a double threshold day: two threshold sessions on one day, each in its own window.`,
  },
  pt: {
    place: (session, sessions) => `Limiar duplo ${session} de ${sessions}`,
    sentence: (session, sessions) =>
      `Treino ${session} de ${sessions} de um dia de limiar duplo: dois treinos de limiar no mesmo dia, cada um na sua própria janela.`,
  },
  es: {
    place: (session, sessions) => `Doble umbral ${session} de ${sessions}`,
    sentence: (session, sessions) =>
      `Sesión ${session} de ${sessions} de un día de doble umbral: dos sesiones de umbral en un mismo día, cada una en su propia franja.`,
  },
})

/**
 * The marks of a planned session. No two of them, nor one of these and a word
 * of `calendar/matchingWords.ts`, may read the same in a language: the marks
 * of a session are told apart by their words.
 */
export const sessionMarkWords = catalog({
  en: {
    manual: 'Changed by hand',
    locked: 'Locked',
    skipped: 'Skipped',
    warned: 'Breaks a rule',
    outside: 'Edited outside',
    written: 'Written by the coach',
  },
  pt: {
    manual: 'Alterado à mão',
    locked: 'Travado',
    skipped: 'Pulado',
    warned: 'Quebra uma regra',
    outside: 'Editado fora',
    written: 'Escrito pelo treinador',
  },
  es: {
    manual: 'Modificada a mano',
    locked: 'Bloqueada',
    skipped: 'Omitida',
    warned: 'Incumple una regla',
    outside: 'Editada fuera',
    written: 'Escrita por el entrenador',
  },
})

/** The same marks for the month's narrow cell, where one stands on a line: 14 letters at most. */
export const sessionMarkShortWords = catalog({
  en: {
    ...sessionMarkWords.en,
    manual: 'By hand',
    written: 'By the coach',
  },
  pt: {
    ...sessionMarkWords.pt,
    manual: 'À mão',
    warned: 'Quebra regra',
    written: 'Do treinador',
  },
  es: {
    ...sessionMarkWords.es,
    manual: 'A mano',
    warned: 'Incumple regla',
    written: 'Del entrenador',
  },
})

/** What can differ of an event edited outside, as it stands in the list of `outsideWords`. */
export const driftFieldWords = catalog({
  en: {
    start: 'its day or start',
    sport: 'its sport',
    title: 'its title',
    text: 'its workout text',
    indoor: 'whether it is indoors',
    category: 'its category',
  },
  pt: {
    start: 'o dia ou o início',
    sport: 'o esporte',
    title: 'o título',
    text: 'o texto do treino',
    indoor: 'se é em ambiente fechado',
    category: 'a categoria',
  },
  es: {
    start: 'el día o el inicio',
    sport: 'el deporte',
    title: 'el título',
    text: 'el texto del entrenamiento',
    indoor: 'si es en interior',
    category: 'la categoría',
  },
})

/** What the check for outside edits found of a session's event. */
export const outsideWords = catalog({
  en: {
    differs: (fields: string[]) =>
      `Its event in Intervals.icu was changed there: ${listOf(fields)}.`,
    missing:
      'Its event is not on your Intervals.icu calendar in the days a publish sends. It was deleted there, or moved out of those days.',
  },
  pt: {
    differs: (fields) =>
      `O evento deste treino no Intervals.icu foi alterado lá: ${listOf(fields)}.`,
    missing:
      'O evento deste treino não está no seu calendário do Intervals.icu nos dias que uma publicação envia. Ele foi excluído lá ou movido para fora desses dias.',
  },
  es: {
    differs: (fields) =>
      `El evento de esta sesión en Intervals.icu se modificó allí: ${listOf(fields)}.`,
    missing:
      'El evento de esta sesión no está en tu calendario de Intervals.icu en los días que envía una publicación. Se eliminó allí o se movió fuera de esos días.',
  },
})
