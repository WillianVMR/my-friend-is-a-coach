import {
  formatDay,
  formatWeekdayAndDay,
  formatWeekdayInFull,
} from '../../format'
import { catalog } from '../../words/catalog'
import { plural } from '../../words/intl'
import { onItsWeekday } from '../../words/portuguese'
import { closed } from '../calendar/readinessWords'
import { brickWords } from './sessionWords'

/**
 * The words the parts of Planning share: a plan's codes, and the sentences
 * made of them. A catalog whose words are chosen by a code of the server's is
 * keyed by that code. `words.ts` keeps the English of some under names of its
 * own, and has a way to say each sentence in the language spoken.
 *
 * Because `words.ts` calls the English functions while another language may be
 * spoken, an English entry here never calls `listOf` or `plural`, which follow
 * the language spoken: a list is handed over joined, and English counts by
 * itself.
 */

/** The English of a catalog by code in small letters, as English writes a word inside a line. */
const inSmallLetters = <Code extends string>(
  words: Readonly<Record<Code, string>>,
) =>
  Object.fromEntries(
    Object.entries<string>(words).map(([code, word]) => [
      code,
      word.toLowerCase(),
    ]),
  ) as Record<Code, string>

/** A phase of a plan, standing alone. */
export const phaseWords = catalog({
  en: { base: 'Base', build: 'Build', peak: 'Peak', taper: 'Taper' },
  pt: { base: 'Base', build: 'Construção', peak: 'Pico', taper: 'Polimento' },
  es: {
    base: 'Base',
    build: 'Construcción',
    peak: 'Pico',
    taper: 'Afinamiento',
  },
})

/** A phase with its focus, by the focus's sport; it takes the phase's name. */
export const phaseFocusWords = catalog({
  en: {
    bike: (phase: string) => `${phase}, focus on the bike`,
    run: (phase: string) => `${phase}, focus on the run`,
    swim: (phase: string) => `${phase}, focus on the swim`,
  },
  pt: {
    bike: (phase) => `${phase}, com foco na bike`,
    run: (phase) => `${phase}, com foco na corrida`,
    swim: (phase) => `${phase}, com foco na natação`,
  },
  es: {
    bike: (phase) => `${phase}, con enfoque en la bici`,
    run: (phase) => `${phase}, con enfoque en la carrera a pie`,
    swim: (phase) => `${phase}, con enfoque en la natación`,
  },
})

/** A week in its plan's focus block, by the focus's sport. */
export const weekFocusWords = catalog({
  en: {
    bike: 'Focus: the bike.',
    run: 'Focus: the run.',
    swim: 'Focus: the swim.',
  },
  pt: { bike: 'Foco: bike.', run: 'Foco: corrida.', swim: 'Foco: natação.' },
  es: {
    bike: 'Enfoque: bici.',
    run: 'Enfoque: carrera a pie.',
    swim: 'Enfoque: natación.',
  },
})

/** A kind of week, standing alone under "Kind". Not a phase, though two are called alike. */
export const weekKindWords = catalog({
  en: { build: 'Build', recovery: 'Recovery', taper: 'Taper' },
  pt: { build: 'Construção', recovery: 'Recuperação', taper: 'Polimento' },
  es: { build: 'Construcción', recovery: 'Recuperación', taper: 'Afinamiento' },
})

/**
 * What gave a week its target load, in small letters: `standingAlone` of
 * `words.ts` gives it the capital it has beside its label. In a sentence,
 * `setBySentenceWords`. The limit on fitness gain is the methodology's rule,
 * which Settings lists; the most the availability holds is the load of the
 * heaviest week that can be built in it (spec 10.2).
 */
export const setByWords = catalog({
  en: {
    progression: "the plan's progression",
    ramp: 'the limit on fitness gain',
    ceiling: 'the most your availability holds',
    brief: "this week's brief",
  },
  pt: {
    progression: 'progressão do plano',
    ramp: 'limite de ganho de condicionamento',
    ceiling: 'máximo que cabe na sua disponibilidade',
    brief: 'orientações desta semana',
  },
  es: {
    progression: 'progresión del plan',
    ramp: 'límite de aumento de la condición física',
    ceiling: 'máximo que cabe en tu disponibilidad',
    brief: 'indicaciones de esta semana',
  },
})

/** A load and what set it, by the same codes; it takes the load as written. */
export const setBySentenceWords = catalog({
  en: {
    progression: (load: string) =>
      `${load}, set by ${setByWords.en.progression}.`,
    ramp: (load: string) => `${load}, set by ${setByWords.en.ramp}.`,
    ceiling: (load: string) => `${load}, set by ${setByWords.en.ceiling}.`,
    brief: (load: string) => `${load}, set by ${setByWords.en.brief}.`,
  },
  pt: {
    progression: (load) => `${load}, definida pela progressão do plano.`,
    ramp: (load) =>
      `${load}, definida pelo limite de ganho de condicionamento.`,
    ceiling: (load) =>
      `${load}, definida pelo máximo que cabe na sua disponibilidade.`,
    brief: (load) => `${load}, definida pelas orientações desta semana.`,
  },
  es: {
    progression: (load) => `${load}, definida por la progresión del plan.`,
    ramp: (load) =>
      `${load}, definida por el límite de aumento de la condición física.`,
    ceiling: (load) =>
      `${load}, definida por el máximo que cabe en tu disponibilidad.`,
    brief: (load) => `${load}, definida por las indicaciones de esta semana.`,
  },
})

/** One of a plan's sports, standing alone. A session's own is `sessionSportWords`. */
export const planSportWords = catalog({
  en: { bike: 'Bike', run: 'Run', swim: 'Swim' },
  pt: { bike: 'Bike', run: 'Corrida', swim: 'Natação' },
  es: { bike: 'Bici', run: 'Carrera', swim: 'Natación' },
})

/** The same inside a line. */
export const planSportInLineWords = catalog({
  en: inSmallLetters(planSportWords.en),
  pt: { bike: 'bike', run: 'corrida', swim: 'natação' },
  es: { bike: 'bici', run: 'carrera', swim: 'natación' },
})

/** A kind of brick inside a line: `brickWords` has it standing alone. */
export const brickInLineWords = catalog({
  en: inSmallLetters(brickWords.en),
  pt: {
    bike_run: 'bike e depois corrida',
    swim_bike: 'natação e depois bike',
    swim_run: 'natação e depois corrida',
    swim_bike_run: 'natação, bike e depois corrida',
  },
  es: {
    bike_run: 'bici y luego carrera',
    swim_bike: 'natación y luego bici',
    swim_run: 'natación y luego carrera',
    swim_bike_run: 'natación, bici y luego carrera',
  },
})

/** A sport's long session, standing alone. */
export const longWords = catalog({
  en: { bike: 'Long ride', run: 'Long run', swim: 'Long swim' },
  pt: { bike: 'Pedal longo', run: 'Corrida longa', swim: 'Natação longa' },
  es: { bike: 'Salida larga', run: 'Rodaje largo', swim: 'Natación larga' },
})

/** Whose brief a generated week was made with, as the heading of what it set. */
export const briefByWords = catalog({
  en: {
    athlete: "Set by you in this week's brief",
    coach: "Set by the coach in this week's brief",
  },
  pt: {
    athlete: 'Definido por você nas orientações desta semana',
    coach: 'Definido pelo treinador nas orientações desta semana',
  },
  es: {
    athlete: 'Definido por ti en las indicaciones de esta semana',
    coach: 'Definido por el entrenador en las indicaciones de esta semana',
  },
})

/** The distance a plan was made for, by the format whose key sessions it took. */
export const madeForDistanceWords = catalog({
  en: {
    sprint: 'Key sessions for the sprint distance.',
    olympic: 'Key sessions for the Olympic distance.',
    half: 'Key sessions for the half distance.',
    full: 'Key sessions for the full distance.',
  },
  pt: {
    sprint: 'Treinos-chave para a distância sprint.',
    olympic: 'Treinos-chave para a distância olímpica.',
    half: 'Treinos-chave para a meia distância.',
    full: 'Treinos-chave para a distância completa.',
  },
  es: {
    sprint: 'Sesiones clave para la distancia sprint.',
    olympic: 'Sesiones clave para la distancia olímpica.',
    half: 'Sesiones clave para la media distancia.',
    full: 'Sesiones clave para la distancia completa.',
  },
})

/** A marker goal's threshold test, by its marker, as a sentence names it. */
export const testWords = catalog({
  en: {
    ftp: 'FTP test',
    threshold_pace: 'threshold pace test',
    css: 'CSS test',
  },
  pt: {
    ftp: 'teste de FTP',
    threshold_pace: 'teste de ritmo de limiar',
    css: 'teste de CSS',
  },
  es: {
    ftp: 'test de FTP',
    threshold_pace: 'test de ritmo umbral',
    css: 'test de CSS',
  },
})

/** What a marker goal asks, by its marker, after the opening of `markerGoalWords`. */
export const raiseMarkerWords = catalog({
  en: {
    ftp: 'raise your FTP',
    threshold_pace: 'raise your threshold pace',
    css: 'raise your CSS',
  },
  pt: {
    ftp: 'aumentar seu FTP',
    threshold_pace: 'melhorar seu ritmo de limiar',
    css: 'melhorar seu CSS',
  },
  es: {
    ftp: 'subir tu FTP',
    threshold_pace: 'mejorar tu ritmo umbral',
    css: 'mejorar tu CSS',
  },
})

/**
 * The marker goal a plan read: `alone` in place of an event, `besideEvent`
 * after the event's line. They take the words of `raiseMarkerWords`, the first
 * and the last day of the focus block and the first of the test week.
 */
export const markerGoalWords = catalog({
  en: {
    alone: (raise: string, first: string, last: string, test: string) =>
      `Goal: ${raise}. Focus block from ${formatDay(first)} to ${formatDay(last)}, test in the week of ${formatDay(test)}.`,
    besideEvent: (raise: string, first: string, last: string, test: string) =>
      `Marker goal: ${raise}. Focus block from ${formatDay(first)} to ${formatDay(last)}, test in the week of ${formatDay(test)}.`,
  },
  pt: {
    alone: (raise, first, last, test) =>
      `Objetivo: ${raise}. Bloco de foco de ${formatDay(first)} a ${formatDay(last)}, teste na semana de ${formatDay(test)}.`,
    besideEvent: (raise, first, last, test) =>
      `Objetivo de limiar: ${raise}. Bloco de foco de ${formatDay(first)} a ${formatDay(last)}, teste na semana de ${formatDay(test)}.`,
  },
  es: {
    alone: (raise, first, last, test) =>
      `Objetivo: ${raise}. Bloque de enfoque del ${formatDay(first)} al ${formatDay(last)}, test en la semana del ${formatDay(test)}.`,
    besideEvent: (raise, first, last, test) =>
      `Objetivo de umbral: ${raise}. Bloque de enfoque del ${formatDay(first)} al ${formatDay(last)}, test en la semana del ${formatDay(test)}.`,
  },
})

/**
 * An event of a generated week, a whole sentence for each case. They take its
 * priority and its day, "2027-03-20", and the lighter days in words, already
 * joined, with how many they are. In Portuguese a day's month ends in a full
 * stop, so nothing but the sentence's own end may follow it: what English says
 * after a colon is a sentence of its own there, and in Spanish.
 */
export const weekEventWords = catalog({
  en: {
    alone: (priority: string, day: string) =>
      `${priority} event on ${formatWeekdayAndDay(day)}.`,
    lighter: (priority: string, day: string, days: string, count: number) =>
      `${priority} event on ${formatWeekdayAndDay(day)}: ${days} ${count === 1 ? 'is a lighter day' : 'are lighter days'}.`,
    free: (priority: string, day: string) =>
      `${priority} event on ${formatWeekdayAndDay(day)}: its day is kept free.`,
    freeAndLighter: (
      priority: string,
      day: string,
      days: string,
      count: number,
    ) =>
      `${priority} event on ${formatWeekdayAndDay(day)}: its day is kept free, and ${days} ${count === 1 ? 'is a lighter day' : 'are lighter days'}.`,
  },
  pt: {
    alone: (priority, day) => portugueseEvent(priority, day),
    lighter: (priority, day, days, count) =>
      `${portugueseEvent(priority, day)} ${portugueseLighter(days, count)}`,
    free: (priority, day) =>
      `${portugueseEvent(priority, day)} O dia da prova fica livre.`,
    freeAndLighter: (priority, day, days, count) =>
      `${portugueseEvent(priority, day)} O dia da prova fica livre. ${portugueseLighter(days, count)}`,
  },
  es: {
    alone: (priority, day) => spanishEvent(priority, day),
    lighter: (priority, day, days, count) =>
      `${spanishEvent(priority, day)} ${spanishLighter(days, count)}`,
    free: (priority, day) =>
      `${spanishEvent(priority, day)} El día de la prueba queda libre.`,
    freeAndLighter: (priority, day, days, count) =>
      `${spanishEvent(priority, day)} El día de la prueba queda libre. ${spanishLighter(days, count)}`,
  },
})

/** The sentences those cases are made of: the event on its day, and the lighter days. */
function portugueseEvent(priority: string, day: string): string {
  return closed(
    `Prova ${priority} ${onItsWeekday(day)} ${formatWeekdayAndDay(day)}`,
  )
}

function portugueseLighter(days: string, count: number): string {
  return `${plural(count, { one: 'Dia mais leve', other: 'Dias mais leves' })}: ${days}.`
}

function spanishEvent(priority: string, day: string): string {
  return closed(`Prueba ${priority} el ${formatWeekdayAndDay(day)}`)
}

function spanishLighter(days: string, count: number): string {
  return `${plural(count, { one: 'Día más suave', other: 'Días más suaves' })}: ${days}.`
}

/** The rest of what the parts of Planning say in the same words. */
export const planWords = catalog({
  en: {
    /** The name of the figure and of the column that `setByWords` stands under. */
    setBy: 'Target load set by',
    /** The line naming the two sessions of a double threshold day. */
    doubleDay: 'Double threshold day',
    /** A brick the week does not hold: its weekday, its kind inside a line, and the server's sentence of why. */
    brickLeftOut: (weekday: string, brick: string, sentence: string) =>
      `${weekday}’s brick (${brick}) is not in this week. ${sentence}`,
    /** The same of a double threshold day. */
    doubleLeftOut: (weekday: string, sentence: string) =>
      `${weekday}’s double threshold day is not in this week. ${sentence}`,
    /** A key template that is its sport's long session, by its name. */
    longTemplate: (name: string) => `${name} (long session)`,
    /** A level by its number, from 1: standing alone, and inside a line. */
    level: (level: number) => `Level ${level}`,
    levelInLine: (level: number) => `level ${level}`,
    /** A template's level as it stays, and as it moves. */
    levelStays: (name: string, level: number) => `${name}: level ${level}.`,
    levelMoves: (name: string, from: number, to: number) =>
      `${name}: level ${from} to level ${to}.`,
    /** Three days or more that follow each other, by the first and the last. */
    fromTo: (first: string, last: string) => `${first} to ${last}`,
    /** An event a plan read besides its own, in the outline's list. */
    event: (priority: string, day: string) =>
      `${priority} event on ${formatDay(day)}`,
    eventWithLighterDays: (priority: string, day: string, days: number) =>
      `${priority} event on ${formatDay(day)} (${days} ${days === 1 ? 'lighter day' : 'lighter days'})`,
    /** An A event the plan does not plan yet. */
    later: (name: string, day: string) =>
      `Later: ${name}, ${formatDay(day)}, not planned yet.`,
    /** A week that holds its plan's test, named by `testWords`. */
    testWeek: (test: string) => `Test week: ${test}.`,
    /** A session by its day, its title and its start, for a button's name and a list. */
    session: (day: string, title: string, start: string) =>
      `${formatWeekdayInFull(day)}'s ${title} at ${start}`,
  },
  pt: {
    setBy: 'Carga-alvo definida por',
    doubleDay: 'Dia de limiar duplo',
    brickLeftOut: (weekday, brick, sentence) =>
      `O brick de ${weekday} (${brick}) não está nesta semana. ${sentence}`,
    doubleLeftOut: (weekday, sentence) =>
      `O dia de limiar duplo de ${weekday} não está nesta semana. ${sentence}`,
    longTemplate: (name) => `${name} (treino longo)`,
    level: (level) => `Nível ${level}`,
    levelInLine: (level) => `nível ${level}`,
    levelStays: (name, level) => `${name}: nível ${level}.`,
    levelMoves: (name, from, to) =>
      `${name}: do nível ${from} para o nível ${to}.`,
    fromTo: (first, last) => `de ${first} a ${last}`,
    event: (priority, day) => `Prova ${priority} em ${formatDay(day)}`,
    eventWithLighterDays: (priority, day, days) =>
      `Prova ${priority} em ${formatDay(day)} (${days} ${plural(days, { one: 'dia mais leve', other: 'dias mais leves' })})`,
    later: (name, day) =>
      `Mais adiante: ${name}, ${formatDay(day)}, ainda sem plano.`,
    testWeek: (test) => `Semana de teste: ${test}.`,
    session: (day, title, start) =>
      `${title}, ${onItsWeekday(day)} ${formatWeekdayInFull(day)} ${isOneOClock(start) ? 'à' : 'às'} ${start}`,
  },
  es: {
    setBy: 'Carga objetivo definida por',
    doubleDay: 'Día de doble umbral',
    brickLeftOut: (weekday, brick, sentence) =>
      `El brick del ${weekday} (${brick}) no está en esta semana. ${sentence}`,
    doubleLeftOut: (weekday, sentence) =>
      `El día de doble umbral del ${weekday} no está en esta semana. ${sentence}`,
    longTemplate: (name) => `${name} (sesión larga)`,
    level: (level) => `Nivel ${level}`,
    levelInLine: (level) => `nivel ${level}`,
    levelStays: (name, level) => `${name}: nivel ${level}.`,
    levelMoves: (name, from, to) =>
      `${name}: del nivel ${from} al nivel ${to}.`,
    fromTo: (first, last) => `del ${first} al ${last}`,
    event: (priority, day) => `Prueba ${priority} el ${formatDay(day)}`,
    eventWithLighterDays: (priority, day, days) =>
      `Prueba ${priority} el ${formatDay(day)} (${days} ${plural(days, { one: 'día más suave', other: 'días más suaves' })})`,
    later: (name, day) =>
      `Más adelante: ${name}, ${formatDay(day)}, aún sin plan.`,
    testWeek: (test) => `Semana de test: ${test}.`,
    session: (day, title, start) =>
      `${title}, el ${formatWeekdayInFull(day)} ${isOneOClock(start) ? 'a la' : 'a las'} ${start}`,
  },
})

/** Both languages say the hour of one in the singular: "à 01:30", "a la 01:30". */
function isOneOClock(start: string): boolean {
  return start.startsWith('01:')
}
