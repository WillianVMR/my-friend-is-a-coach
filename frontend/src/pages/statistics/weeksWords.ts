import { catalog } from '../../words/catalog'
import { plural } from '../../words/intl'

/** What the sections of Statistics with a bar a week share. Days come already formatted. */
export const weeksWords = catalog({
  en: {
    period: 'Period',
    weeks: (count: number) =>
      `${count} ${plural(count, { one: 'week', other: 'weeks' })}`,
    years: (count: number) =>
      `${count} ${plural(count, { one: 'year', other: 'years' })}`,
    /** What a bar stands for. */
    bars: 'Bars',
    eachWeek: 'Each week',
    fourWeeks: 'Four weeks',
    fourWeekAverage:
      'Each bar is the average per week of that week and the three before it.',
    week: 'Week',
    /** After the name of the week that holds today. */
    underWay: (week: string) => `${week} (under way)`,
    weekShown: 'Week shown',
    weekShownInChart: 'Week shown in the chart',
    backToThisWeek: 'Back to this week',
    /**
     * How many sessions of what is shown are marked, one whole entry for each
     * case: hot alone, at altitude alone, and both, where a session with the two
     * marks is in both counts.
     */
    markedHot: (hot: number) =>
      `${hot} ${plural(hot, { one: 'session', other: 'sessions' })} marked hot.`,
    markedAtAltitude: (high: number) =>
      `${high} ${plural(high, { one: 'session', other: 'sessions' })} marked at altitude.`,
    markedBoth: (hot: number, high: number) =>
      `${hot} ${plural(hot, { one: 'session', other: 'sessions' })} marked hot, ${high} at altitude.`,
    /** The same of four weeks, beside figures that are an average per week. */
    markedInFourWeeks: (marked: string) => `In the four weeks: ${marked}`,
    showTable: 'Show as table',
    hideTable: 'Hide the table',
  },
  pt: {
    period: 'Período',
    weeks: (count) =>
      `${count} ${plural(count, { one: 'semana', other: 'semanas' })}`,
    years: (count) =>
      `${count} ${plural(count, { one: 'ano', other: 'anos' })}`,
    bars: 'Barras',
    eachWeek: 'Cada semana',
    fourWeeks: 'Quatro semanas',
    fourWeekAverage:
      'Cada barra é a média por semana dessa semana e das três anteriores.',
    week: 'Semana',
    underWay: (week) => `${week} (em andamento)`,
    weekShown: 'Semana mostrada',
    weekShownInChart: 'Semana mostrada no gráfico',
    backToThisWeek: 'Voltar a esta semana',
    markedHot: (hot) =>
      `${hot} ${plural(hot, { one: 'treino marcado', other: 'treinos marcados' })} como no calor.`,
    markedAtAltitude: (high) =>
      `${high} ${plural(high, { one: 'treino marcado', other: 'treinos marcados' })} como em altitude.`,
    markedBoth: (hot, high) =>
      `${hot} ${plural(hot, { one: 'treino marcado', other: 'treinos marcados' })} como no calor, ${high} como em altitude.`,
    markedInFourWeeks: (marked) => `Nas quatro semanas: ${marked}`,
    showTable: 'Mostrar como tabela',
    hideTable: 'Ocultar a tabela',
  },
  es: {
    period: 'Periodo',
    weeks: (count) =>
      `${count} ${plural(count, { one: 'semana', other: 'semanas' })}`,
    years: (count) =>
      `${count} ${plural(count, { one: 'año', other: 'años' })}`,
    bars: 'Barras',
    eachWeek: 'Cada semana',
    fourWeeks: 'Cuatro semanas',
    fourWeekAverage:
      'Cada barra es la media por semana de esa semana y de las tres anteriores.',
    week: 'Semana',
    underWay: (week) => `${week} (en curso)`,
    weekShown: 'Semana mostrada',
    weekShownInChart: 'Semana mostrada en el gráfico',
    backToThisWeek: 'Volver a esta semana',
    markedHot: (hot) =>
      `${hot} ${plural(hot, { one: 'entrenamiento marcado', other: 'entrenamientos marcados' })} como con calor.`,
    markedAtAltitude: (high) =>
      `${high} ${plural(high, { one: 'entrenamiento marcado', other: 'entrenamientos marcados' })} como en altitud.`,
    markedBoth: (hot, high) =>
      `${hot} ${plural(hot, { one: 'entrenamiento marcado', other: 'entrenamientos marcados' })} como con calor, ${high} como en altitud.`,
    markedInFourWeeks: (marked) => `En las cuatro semanas: ${marked}`,
    showTable: 'Mostrar como tabla',
    hideTable: 'Ocultar la tabla',
  },
})
