import { formatHours, formatHoursAsSent } from '../../format'
import { catalog } from '../../words/catalog'
import { plural } from '../../words/intl'

/**
 * The words of the Availability section: the usual week, its limits and the
 * form they are changed in. The rows of a day's windows are
 * `windowRowsWords`', a window in words is `windowInWords`, the hint of the
 * weekly hours `decimalHintWords`' and the single days `singleDaysWords`'.
 */
export const availabilityWords = catalog({
  en: {
    lede: 'When you can train: windows of time on each day of the week, and limits on the week.',
    whatReadsThem:
      'The plan generated on Planning reads the windows, the days that differ and the limits.',
    importFirst:
      'Import the history first, under Intervals.icu above: the week belongs to an athlete, and there is none before anything has come in.',
    /** The time zone is shown by its own name, "Europe/Lisbon". */
    clock: (timezone: string) =>
      `The times are on your own clock, in the time zone ${timezone}.`,
    /** The button, and the name of the form it opens. */
    changeWeek: 'Change the week',

    week: 'The week',
    /** Beside a weekday. */
    noWindow: 'No window',
    limits: 'Limits',
    sessionsADay: (most: number) =>
      plural(most, {
        one: `At most ${most} session a day.`,
        other: `At most ${most} sessions a day.`,
      }),
    noWeeklyHours:
      'No limit on the hours of a week: the windows are the limit.',
    weeklyHours: (most: number) => `At most ${formatHoursAsSent(most)} a week.`,
    windowsAddUp: (seconds: number) =>
      `The windows add up to ${formatHours(seconds)} a week.`,

    /** Two fields of the form. */
    sessionsADayAtMost: 'Sessions a day, at most',
    weeklyHoursAtMost: 'Weekly hours, at most',
  },
  pt: {
    lede: 'Quando você pode treinar: janelas de treino em cada dia da semana e limites para a semana.',
    whatReadsThem:
      'O plano gerado em Planejamento lê as janelas, os dias diferentes da semana habitual e os limites.',
    importFirst:
      'Importe primeiro o histórico, na seção Intervals.icu, acima: não há semana sem atleta, e não há atleta antes de chegar algum dado.',
    clock: (timezone) =>
      `Os horários estão no seu horário local, no fuso horário ${timezone}.`,
    changeWeek: 'Alterar a semana',

    week: 'A semana',
    noWindow: 'Nenhuma janela',
    limits: 'Limites',
    sessionsADay: (most) =>
      plural(most, {
        one: `No máximo ${most} treino por dia.`,
        other: `No máximo ${most} treinos por dia.`,
      }),
    noWeeklyHours: 'Sem limite de horas por semana: as janelas são o limite.',
    weeklyHours: (most) => `No máximo ${formatHoursAsSent(most)} por semana.`,
    windowsAddUp: (seconds) =>
      `As janelas somam ${formatHours(seconds)} por semana.`,

    sessionsADayAtMost: 'Treinos por dia, no máximo',
    weeklyHoursAtMost: 'Horas semanais, no máximo',
  },
  es: {
    lede: 'Cuándo puedes entrenar: franjas horarias en cada día de la semana y límites para la semana.',
    whatReadsThem:
      'El plan generado en Planificación lee las franjas, los días distintos de la semana habitual y los límites.',
    importFirst:
      'Importa primero el historial, en la sección Intervals.icu, más arriba: no hay semana sin atleta, y no hay atleta antes de que llegue algún dato.',
    clock: (timezone) =>
      `Los horarios están en tu hora local, en la zona horaria ${timezone}.`,
    changeWeek: 'Modificar la semana',

    week: 'La semana',
    noWindow: 'Ninguna franja',
    limits: 'Límites',
    sessionsADay: (most) =>
      plural(most, {
        one: `Como máximo ${most} sesión por día.`,
        other: `Como máximo ${most} sesiones por día.`,
      }),
    noWeeklyHours: 'Sin límite de horas por semana: las franjas son el límite.',
    weeklyHours: (most) => `Como máximo ${formatHoursAsSent(most)} por semana.`,
    windowsAddUp: (seconds) =>
      `Las franjas suman ${formatHours(seconds)} por semana.`,

    sessionsADayAtMost: 'Sesiones por día, como máximo',
    weeklyHoursAtMost: 'Horas semanales, como máximo',
  },
})
