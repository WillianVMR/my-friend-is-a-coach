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
    showTable: 'Mostrar como tabla',
    hideTable: 'Ocultar la tabla',
  },
})
