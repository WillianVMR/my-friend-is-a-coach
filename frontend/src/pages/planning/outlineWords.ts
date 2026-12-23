import { formatDay } from '../../format'
import { catalog } from '../../words/catalog'
import { listOf } from '../../words/intl'

/**
 * The words of the outline of a plan, beside its goal by a marker, its other
 * events and its phases (`planWords.ts`), and the names a week's figures share
 * with its table (`weekFigureWords`).
 */
export const outlineWords = catalog({
  en: {
    /** The event the plan aims at, by its name and its day, "2027-01-03". */
    goal: (event: string, day: string) =>
      `Goal: ${event} on ${formatDay(day)}.`,
    noEvent: 'No event: the plan is eight weeks of base.',
    noAEvent: 'No A event: the plan is eight weeks of base.',
    /** The other events the plan read, each by `planWords.event`. */
    alsoRead: (events: readonly string[]) => `Also read: ${events.join(', ')}.`,
    phases: 'Phases',
    /** A phase by its name, its focus included, before its days. */
    phase: (phase: string) => `${phase}:`,
    /** It takes the server's sentence of why. */
    noWeek: (sentence: string) =>
      `Warning: no week can be built in this phase. ${sentence}`,
    /** What a screen reader and the screen call the table, and its columns. */
    weeks: 'The weeks of the outline',
    /** Over the first day of each week. */
    weekOf: 'Week of',
    daysPlanned: 'Days planned',
    /** Whether a week is generated: the column, and what its cells say. */
    generated: 'Generated',
    yes: 'Yes',
    no: 'No',
  },
  pt: {
    goal: (event, day) => `Objetivo: ${event} em ${formatDay(day)}.`,
    noEvent: 'Sem prova: o plano é de oito semanas de base.',
    noAEvent: 'Sem prova A: o plano é de oito semanas de base.',
    alsoRead: (events) => `O plano também leva em conta: ${listOf(events)}.`,
    phases: 'Fases',
    phase: (phase) => `${phase}:`,
    noWeek: (sentence) =>
      `Aviso: não é possível criar nenhuma semana nesta fase. ${sentence}`,
    weeks: 'As semanas da estrutura do plano',
    weekOf: 'Semana de',
    daysPlanned: 'Dias planejados',
    generated: 'Gerada',
    yes: 'Sim',
    no: 'Não',
  },
  es: {
    goal: (event, day) => `Objetivo: ${event} el ${formatDay(day)}.`,
    noEvent: 'Sin prueba: el plan es de ocho semanas de base.',
    noAEvent: 'Sin prueba A: el plan es de ocho semanas de base.',
    alsoRead: (events) => `El plan también tiene en cuenta: ${listOf(events)}.`,
    phases: 'Fases',
    phase: (phase) => `${phase}:`,
    noWeek: (sentence) =>
      `Aviso: no se puede crear ninguna semana en esta fase. ${sentence}`,
    weeks: 'Las semanas de la estructura del plan',
    weekOf: 'Semana del',
    daysPlanned: 'Días planificados',
    generated: 'Generada',
    yes: 'Sí',
    no: 'No',
  },
})
