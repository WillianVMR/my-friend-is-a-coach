import { catalog } from '../../words/catalog'

/**
 * The section of fitness, fatigue and form over time. The three themselves
 * are the Calendar's (`summaryWords`). Days and numbers come already formatted.
 */
export const fitnessWords = catalog({
  en: {
    heading: 'Fitness, fatigue and form',
    /** The period that leaves no day out. The sports' "All" agrees with them. */
    wholePeriod: 'All',
    dayShown: 'Day shown',
    dayShownInChart: 'Day shown in the chart',
    /** How much fitness changes in a week. */
    ramp: 'Ramp',
    backToLastDay: 'Back to the last day',
    /** The way to Settings follows it. */
    upTo: (day: string) => `Up to ${day}, the day of the last sync.`,
    /** A day of the chart, for a screen reader. */
    spoken: (day: string, fitness: string, fatigue: string, form: string) =>
      `${day}: fitness ${fitness}, fatigue ${fatigue}, form ${form}`,
    caption: 'Fitness, fatigue and form by day',
  },
  pt: {
    heading: 'Condicionamento, fadiga e forma',
    wholePeriod: 'Tudo',
    dayShown: 'Dia mostrado',
    dayShownInChart: 'Dia mostrado no gráfico',
    ramp: 'Rampa',
    backToLastDay: 'Voltar ao último dia',
    upTo: (day) => `Até ${day}, o dia da última sincronização.`,
    spoken: (day, fitness, fatigue, form) =>
      `${day}: condicionamento ${fitness}, fadiga ${fatigue}, forma ${form}`,
    caption: 'Condicionamento, fadiga e forma por dia',
  },
  es: {
    heading: 'Condición física, fatiga y forma',
    wholePeriod: 'Todo',
    dayShown: 'Día mostrado',
    dayShownInChart: 'Día mostrado en el gráfico',
    ramp: 'Rampa',
    backToLastDay: 'Volver al último día',
    upTo: (day) => `Hasta el ${day}, el día de la última sincronización.`,
    spoken: (day, fitness, fatigue, form) =>
      `${day}: condición física ${fitness}, fatiga ${fatigue}, forma ${form}`,
    caption: 'Condición física, fatiga y forma por día',
  },
})
