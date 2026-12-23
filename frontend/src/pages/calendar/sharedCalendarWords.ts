import { catalog } from '../../words/catalog'

/**
 * The words that stand on more than one of the Calendar's pages: the month
 * and the week, an activity, a planned session, a race day.
 */
export const sharedCalendarWords = catalog({
  en: {
    backToCalendar: 'Back to the calendar',
    /** An activity with no name. */
    untitled: 'Untitled',
    /** Right after a number that is not ours, its comma included. */
    fromIntervals: ', from Intervals.icu',
    /** `load` is already formatted. */
    load: (load: string) => `Load ${load}`,
    keySession: 'Key session',
    /** What a screen reader calls the group of a page's figures. */
    numbers: 'Numbers',
    steps: 'Steps',
    heartRateCeiling: 'Heart rate ceiling',
    /** Inside a sentence. Feminine in Portuguese and Spanish. */
    thresholdSpeed: 'threshold speed',
    /** Of an event: A, B or C. */
    priority: (letter: string) => `Priority ${letter}`,
    today: 'Today',
    /** A day, or a week, on which nothing was done. */
    noActivity: 'No activity',
  },
  pt: {
    backToCalendar: 'Voltar ao calendário',
    untitled: 'Sem título',
    fromIntervals: ', do Intervals.icu',
    load: (load) => `Carga ${load}`,
    keySession: 'Treino-chave',
    numbers: 'Números',
    steps: 'Etapas',
    heartRateCeiling: 'Teto de frequência cardíaca',
    thresholdSpeed: 'velocidade de limiar',
    priority: (letter) => `Prioridade ${letter}`,
    today: 'Hoje',
    noActivity: 'Nenhuma atividade',
  },
  es: {
    backToCalendar: 'Volver al calendario',
    untitled: 'Sin título',
    fromIntervals: ', de Intervals.icu',
    load: (load) => `Carga ${load}`,
    keySession: 'Sesión clave',
    numbers: 'Números',
    steps: 'Pasos',
    heartRateCeiling: 'Techo de frecuencia cardíaca',
    thresholdSpeed: 'velocidad umbral',
    priority: (letter) => `Prioridad ${letter}`,
    today: 'Hoy',
    noActivity: 'Ninguna actividad',
  },
})

/** What a step is for, by the server's code. A race's warm-up has the first three. */
export const stepKindWords = catalog({
  en: {
    warmup: 'Warm-up',
    work: 'Work',
    recovery: 'Recovery',
    cooldown: 'Cool-down',
  },
  pt: {
    warmup: 'Aquecimento',
    work: 'Esforço',
    recovery: 'Recuperação',
    cooldown: 'Desaquecimento',
  },
  es: {
    warmup: 'Calentamiento',
    work: 'Trabajo',
    recovery: 'Recuperación',
    cooldown: 'Enfriamiento',
  },
})

/**
 * A planned session by its sport, as one phrase: on the Calendar's card and
 * on the session's page. In English the card sets its two words apart
 * (`PlannedCard`).
 */
export const plannedSportWords = catalog({
  en: { bike: 'Planned ride', run: 'Planned run', swim: 'Planned swim' },
  pt: {
    bike: 'Pedal planejado',
    run: 'Corrida planejada',
    swim: 'Natação planejada',
  },
  es: {
    bike: 'Bici planificada',
    run: 'Carrera planificada',
    swim: 'Natación planificada',
  },
})
