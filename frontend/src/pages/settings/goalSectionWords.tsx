import type { ReactNode } from 'react'
import { formatDay } from '../../format'
import { catalog } from '../../words/catalog'
import { plural } from '../../words/intl'
import { raceDayWords } from '../calendar/raceDayWords'
import styles from './settings.module.css'

/**
 * The words of the Goal section: the goals in force, what sets and changes
 * them, and the earlier ones. What its forms say too is in `goalWords.ts`. A
 * day is given as the server sends it; a value comes already written.
 *
 * In Portuguese and Spanish an event is feminine and a marker goal masculine,
 * so what is said of either names "the goal", or agrees with nothing.
 */
export const goalSectionWords = catalog({
  en: {
    lede: 'What you train for: the events and marker goals you set, or a base when there is none.',
    whatReadsThem: 'The plan generated on Planning reads the goals.',
    importFirst:
      'Import the history first, under Intervals.icu above: a goal belongs to an athlete, and there is none before anything has come in.',
    base: 'No event or marker goal is set. The plan follows a base: structured training with no event in sight.',
    setAside: 'Set aside',
    earlier: 'Earlier goals',
    /** The button, and after it, for a screen reader, the goal's name. */
    takeBack: (goal: string) => <>Take back {unseen(goal)}</>,

    /** What a screen reader calls the figures of a goal in force. */
    theEvent: 'The event',
    theMarkerGoal: 'The marker goal',
    /** The names of figures; the others of an event are `eventPartWords`. */
    swim_km: 'Swim',
    bike_km: 'Ride',
    run_km: 'Run',
    distance: 'Distance',
    sport: 'Sport',
    /** A B event's priority with the clause of its lighter days (`lighterDaysWords`). */
    priorityAndLighterDays: (priority: string, lighterDays: string) =>
      `${priority}, ${lighterDays}`,
    /** The link to the race day, and after it, for a screen reader, the event's name. */
    raceDay: (event: string) => (
      <>
        {raceDayWords.en.raceDay} {unseen(`of ${event}`)}
      </>
    ),

    /** Of a marker goal: its test week, from its first to its last day, and its block. */
    testWeek: (first: string, last: string) =>
      `Test in the week of ${formatDay(first)} to ${formatDay(last)}.`,
    focusBlock: (weeks: number, first: string) =>
      `Focus block: ${weeks} weeks, from ${formatDay(first)}.`,
    /** Its target, the athlete's own value in force, and the server's verdict that it is reached. */
    target: (value: string) => `Target: ${value}.`,
    now: (value: string) => `Now: ${value}.`,
    reached: 'Reached.',
  },
  pt: {
    lede: 'Para o que você treina: as provas e os objetivos de limiar que você define, ou uma base quando não há nenhum.',
    whatReadsThem: 'O plano gerado em Planejamento lê os objetivos.',
    importFirst:
      'Importe primeiro o histórico, em Intervals.icu, acima: não há objetivo sem atleta, e não há atleta antes de chegar algum dado.',
    base: 'Não há nenhuma prova nem nenhum objetivo de limiar definido. O plano segue uma base: treino estruturado, sem nenhuma prova à vista.',
    setAside: 'Deixar de lado',
    earlier: 'Objetivos anteriores',
    takeBack: (goal) => <>Retomar {unseen(goal)}</>,

    theEvent: 'A prova',
    theMarkerGoal: 'O objetivo de limiar',
    swim_km: 'Natação',
    bike_km: 'Bike',
    run_km: 'Corrida',
    distance: 'Distância',
    sport: 'Esporte',
    priorityAndLighterDays: (priority, lighterDays) =>
      `${priority}, ${lighterDays}`,
    raceDay: (event) => (
      <>
        {raceDayWords.pt.raceDay} {unseen(event)}
      </>
    ),

    testWeek: (first, last) =>
      `Teste na semana de ${formatDay(first)} a ${formatDay(last)}.`,
    focusBlock: (weeks, first) =>
      plural(weeks, {
        one: `Bloco de foco: ${weeks} semana, a partir de ${formatDay(first)}.`,
        other: `Bloco de foco: ${weeks} semanas, a partir de ${formatDay(first)}.`,
      }),
    target: (value) => `Alvo: ${value}.`,
    now: (value) => `Agora: ${value}.`,
    reached: 'Alcançado.',
  },
  es: {
    lede: 'Para qué entrenas: las pruebas y los objetivos de umbral que defines, o una base cuando no hay ninguno.',
    whatReadsThem: 'El plan generado en Planificación lee los objetivos.',
    importFirst:
      'Importa primero el historial, en Intervals.icu, más arriba: no hay objetivo sin atleta, y no hay atleta antes de que llegue algún dato.',
    base: 'No hay ninguna prueba ni ningún objetivo de umbral definido. El plan sigue una base: entrenamiento estructurado, sin ninguna prueba a la vista.',
    setAside: 'Dejar de lado',
    earlier: 'Objetivos anteriores',
    takeBack: (goal) => <>Retomar {unseen(goal)}</>,

    theEvent: 'La prueba',
    theMarkerGoal: 'El objetivo de umbral',
    swim_km: 'Natación',
    bike_km: 'Bici',
    run_km: 'Carrera a pie',
    distance: 'Distancia',
    sport: 'Deporte',
    priorityAndLighterDays: (priority, lighterDays) =>
      `${priority}, ${lighterDays}`,
    raceDay: (event) => (
      <>
        {raceDayWords.es.raceDay} {unseen(event)}
      </>
    ),

    testWeek: (first, last) =>
      `Test en la semana del ${formatDay(first)} al ${formatDay(last)}.`,
    focusBlock: (weeks, first) =>
      plural(weeks, {
        one: `Bloque de enfoque: ${weeks} semana, a partir del ${formatDay(first)}.`,
        other: `Bloque de enfoque: ${weeks} semanas, a partir del ${formatDay(first)}.`,
      }),
    target: (value) => `Valor objetivo: ${value}.`,
    now: (value) => `Ahora: ${value}.`,
    reached: 'Alcanzado.',
  },
})

/**
 * The end of a name that only a screen reader says. The space before it stands
 * outside the hidden part, or the name runs together.
 */
function unseen(end: string) {
  return <span className={styles.unseen}>{end}</span>
}

/** What the section announces once a goal was set aside or taken back. "Saved." is `settingsWords`'. */
export const goalDoneWords = catalog({
  en: { setAside: 'Set aside.', takenBack: 'Taken back.' },
  pt: {
    setAside: 'Objetivo deixado de lado.',
    takenBack: 'Objetivo retomado.',
  },
  es: {
    setAside: 'Objetivo dejado de lado.',
    takenBack: 'Objetivo retomado.',
  },
})

/** What an earlier goal is, by the server's code: the end of its line. */
export const goalStateWords = catalog({
  en: { in_force: 'in force', past: 'past', set_aside: 'set aside' },
  pt: {
    in_force: 'em vigor',
    past: 'já passou',
    set_aside: 'deixado de lado',
  },
  es: {
    in_force: 'vigente',
    past: 'ya pasó',
    set_aside: 'dejado de lado',
  },
})

/**
 * The clauses of an earlier goal's line, in no order; null for one the goal
 * does not have. Each reads on its own, so that any stands beside any.
 */
interface EarlierGoal {
  /** The sport of a marker goal, or an event's discipline (`triathlon`, for one with a format). */
  what: ReactNode
  day: string | null
  lighterDays: string | null
  state: string
}

/** Clauses with a comma between them, without those that are null. */
const withCommas = (...clauses: ReactNode[]) =>
  clauses
    .filter((clause) => clause !== null)
    .reduce((said, clause) => (
      <>
        {said}, {clause}
      </>
    ))

/** The line of an earlier goal: `line` puts its clauses in order. */
export const earlierGoalWords = catalog({
  en: {
    line: ({ what, day, lighterDays, state }: EarlierGoal) =>
      withCommas(what, day, lighterDays, state),
    /** A triathlon by its format, and by its legs when it has them. */
    triathlon: (discipline: string, format: string) =>
      `${discipline}, ${format}`,
    triathlonOfLegs: (discipline: string, format: string, legs: ReactNode) => (
      <>
        {discipline}, {format} ({legs})
      </>
    ),
    /** The day of an event, and of a marker goal's test. */
    eventDay: (day: string) => formatDay(day),
    testDay: (day: string) => `test day ${formatDay(day)}`,
  },
  pt: {
    line: ({ what, day, lighterDays, state }) =>
      withCommas(what, day, lighterDays, state),
    triathlon: (discipline, format) => `${discipline}, ${format}`,
    triathlonOfLegs: (discipline, format, legs) => (
      <>
        {discipline}, {format} ({legs})
      </>
    ),
    eventDay: (day) => formatDay(day),
    testDay: (day) => `dia do teste: ${formatDay(day)}`,
  },
  es: {
    line: ({ what, day, lighterDays, state }) =>
      withCommas(what, day, lighterDays, state),
    triathlon: (discipline, format) => `${discipline}, ${format}`,
    triathlonOfLegs: (discipline, format, legs) => (
      <>
        {discipline}, {format} ({legs})
      </>
    ),
    eventDay: (day) => formatDay(day),
    testDay: (day) => `día del test: ${formatDay(day)}`,
  },
})

/** A triathlon's three legs on a line, in race order: each is of `legInLineWords`. */
export const legsLineWords = catalog({
  en: {
    line: (swim: ReactNode, bike: ReactNode, run: ReactNode) => (
      <>
        {swim}, {bike}, {run}
      </>
    ),
  },
  pt: {
    line: (swim, bike, run) => (
      <>
        {swim}, {bike}, {run}
      </>
    ),
  },
  es: {
    line: (swim, bike, run) => (
      <>
        {swim}, {bike}, {run}
      </>
    ),
  },
})
