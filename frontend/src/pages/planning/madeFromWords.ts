import { formatDateTime, formatDay } from '../../format'
import { catalog } from '../../words/catalog'

/**
 * The words of what a plan was made from. FTP, LTHR and CSS are typed in the
 * page: they are the same in every language. "Threshold pace" is
 * `plannedSessionWords`'.
 */
export const madeFromWords = catalog({
  en: {
    /** What a screen reader calls the figures. */
    whatFrom: 'What the plan was made from',
    /** Before the day. */
    madeOn: 'Made on',
    methodology: 'Methodology',
    /** The methodology's file is gone: its id stands for its name. */
    notInstalled: (id: string) => `${id}. It is no longer installed.`,
    fileChanged: (name: string) =>
      `${name}. Its file has changed since the plan was made.`,
    /** In place of an LTHR. */
    noLthr: 'None',
    runLthr: "Run's LTHR",
    referenceLoad: 'Reference load',
    fitnessBefore: 'Fitness before the week',
    /** Before the last day of the load series: of the plan's sports, and of the bike alone. */
    seriesUpTo: 'Series up to',
    bikeSeriesUpTo: 'Bike series up to',
    /** In place of that day. */
    noSeries: 'No series',
    thresholdsApplied:
      'The thresholds are the ones applied to this week since the plan was made.',
    weeklyRules: 'The weekly rules',
    /** The report the plan was confirmed from: its week's first day, "2026-11-30", and the instant it was written. */
    confirmedFrom: (week: string, written: string) =>
      `Confirmed from the report of the week of ${formatDay(week)}, written ${formatDateTime(written)}.`,
    changedNothing: 'They changed nothing in this plan.',
  },
  pt: {
    whatFrom: 'A partir do que o plano foi feito',
    madeOn: 'Feito em',
    methodology: 'Metodologia',
    notInstalled: (id) => `${id}. Ela não está mais instalada.`,
    fileChanged: (name) =>
      `${name}. O arquivo dela mudou desde que o plano foi feito.`,
    noLthr: 'Nenhum',
    runLthr: 'LTHR da corrida',
    referenceLoad: 'Carga de referência',
    fitnessBefore: 'Condicionamento antes da semana',
    seriesUpTo: 'Histórico de carga até',
    bikeSeriesUpTo: 'Histórico de carga da bike até',
    noSeries: 'Nenhum histórico',
    thresholdsApplied:
      'Os limiares são os que foram aplicados a esta semana depois que o plano foi feito.',
    weeklyRules: 'As regras semanais',
    confirmedFrom: (week, written) =>
      `Confirmado a partir do relatório da semana de ${formatDay(week)}, escrito em ${formatDateTime(written)}.`,
    changedNothing: 'Elas não mudaram nada neste plano.',
  },
  es: {
    whatFrom: 'A partir de qué se hizo el plan',
    madeOn: 'Hecho el',
    methodology: 'Metodología',
    notInstalled: (id) => `${id}. Ya no está instalada.`,
    fileChanged: (name) =>
      `${name}. Su archivo cambió desde que se hizo el plan.`,
    noLthr: 'Ninguno',
    runLthr: 'LTHR de la carrera a pie',
    referenceLoad: 'Carga de referencia',
    fitnessBefore: 'Condición física antes de la semana',
    seriesUpTo: 'Historial de carga hasta',
    bikeSeriesUpTo: 'Historial de carga de la bici hasta',
    noSeries: 'Ningún historial',
    thresholdsApplied:
      'Los umbrales son los que se aplicaron a esta semana después de que se hizo el plan.',
    weeklyRules: 'Las reglas semanales',
    confirmedFrom: (week, written) =>
      `Confirmado a partir del informe de la semana del ${formatDay(week)}, escrito el ${formatDateTime(written)}.`,
    changedNothing: 'No cambiaron nada en este plan.',
  },
})
