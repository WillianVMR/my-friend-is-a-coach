import { catalog } from '../../words/catalog'

/** The ways to another month, on a wide screen. */
export const otherMonthsWords = catalog({
  en: { others: 'Other months', before: 'Previous month', after: 'Next month' },
  pt: { others: 'Outros meses', before: 'Mês anterior', after: 'Próximo mês' },
  es: { others: 'Otros meses', before: 'Mes anterior', after: 'Mes siguiente' },
})

/** The ways to another week, on a phone. */
export const otherWeeksWords = catalog({
  en: { others: 'Other weeks', before: 'Previous week', after: 'Next week' },
  pt: {
    others: 'Outras semanas',
    before: 'Semana anterior',
    after: 'Próxima semana',
  },
  es: {
    others: 'Otras semanas',
    before: 'Semana anterior',
    after: 'Semana siguiente',
  },
})

/** The Calendar page: the month, the week as a list, and what is said once under them. */
export const calendarPageWords = catalog({
  en: {
    /** What a screen reader calls the calendar itself. */
    plannedAndDone: 'Planned and done',
    empty: 'Nothing to show yet. Import your history from Intervals.icu first.',
    /** Heads the column of what a week adds up to. */
    week: 'Week',
    shownAbove: 'Shown above.',
    nothingPlanned: 'Nothing planned',
    nothingYet: 'Nothing planned or recorded yet.',
    /** Starts with the mark a card's load carries. */
    loadNote: '* Load from Intervals.icu, until the sport has a model of ours.',
    /** After the mark of a flagged recording. */
    flagNote:
      'A check flagged part of the recording. The page of the activity says which part.',
    copyNote:
      'A copy is a second recording of the same workout. Only one of them counts.',
    seriesNote: (day: string) =>
      `Fitness, fatigue and form go up to ${day}, the day of the last sync.`,
    /** `settings` is the name of that screen. */
    syncOn: (settings: string) => `Sync on the ${settings} screen`,
  },
  pt: {
    plannedAndDone: 'Planejado e feito',
    empty:
      'Ainda não há nada para mostrar. Importe primeiro seu histórico do Intervals.icu.',
    week: 'Semana',
    shownAbove: 'Mostrado acima.',
    nothingPlanned: 'Nada planejado',
    nothingYet: 'Nada planejado nem registrado ainda.',
    loadNote:
      '* Carga do Intervals.icu, até que o esporte tenha um modelo nosso.',
    flagNote:
      'Uma verificação sinalizou parte do registro. A página da atividade diz qual parte.',
    copyNote:
      'Uma cópia é um segundo registro do mesmo treino. Só um deles conta.',
    seriesNote: (day) =>
      `Condicionamento, fadiga e forma vão até ${day}, o dia da última sincronização.`,
    syncOn: (settings) => `Sincronizar na tela ${settings}`,
  },
  es: {
    plannedAndDone: 'Planificado y hecho',
    empty:
      'Aún no hay nada que mostrar. Importa primero tu historial de Intervals.icu.',
    week: 'Semana',
    shownAbove: 'Se muestra arriba.',
    nothingPlanned: 'Nada planificado',
    nothingYet: 'Aún no hay nada planificado ni registrado.',
    loadNote:
      '* Carga de Intervals.icu, hasta que el deporte tenga un modelo nuestro.',
    flagNote:
      'Una comprobación señaló parte del registro. La página de la actividad dice qué parte.',
    copyNote:
      'Una copia es un segundo registro del mismo entrenamiento. Solo uno de ellos cuenta.',
    seriesNote: (day) =>
      `La condición física, la fatiga y la forma llegan hasta el ${day}, el día de la última sincronización.`,
    syncOn: (settings) => `Sincronizar en la pantalla ${settings}`,
  },
})
