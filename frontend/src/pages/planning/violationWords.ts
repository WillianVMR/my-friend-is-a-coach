import { formatWeekdayAndDay } from '../../format'
import { catalog } from '../../words/catalog'

/**
 * The words around the rules a week breaks: the headings of `ViolationList`
 * wherever it stands, the line under it, and where each rule is broken. The
 * sentence of a rule is the server's, in the language the request asked for.
 * "New" and "None." agree with the rule here, so no other list reads them.
 */
export const violationWords = catalog({
  en: {
    /** Over the rules of a week as it stands, and the line below them. */
    weekBreaks: 'Rules this week breaks',
    weekStays: 'A broken rule is a warning: the week stays as you made it.',
    /** In the preview of a change: after it, now, and the line while it can be applied. */
    afterTheChange: 'Rules broken after the change',
    now: 'Rules broken now',
    canApply: 'A broken rule is a warning. You can apply the change anyway.',
    /** In the history, under a change made. */
    afterThisChange: 'Rules broken after this change',
    none: 'None.',
    /** The mark of a rule the change breaks anew. */
    new: 'New',
    /** A rule broken on a day, "2027-01-22", or at a start of it, "20:30", and its sentence. */
    onDay: (day: string, sentence: string) =>
      `${formatWeekdayAndDay(day)}: ${sentence}`,
    onDayAt: (day: string, start: string, sentence: string) =>
      `${formatWeekdayAndDay(day)}, ${start}: ${sentence}`,
  },
  pt: {
    weekBreaks: 'Regras que esta semana quebra',
    weekStays: 'Uma regra quebrada é um aviso: a semana fica como você a fez.',
    afterTheChange: 'Regras quebradas depois da alteração',
    now: 'Regras quebradas agora',
    canApply:
      'Uma regra quebrada é um aviso. Você pode aplicar a alteração mesmo assim.',
    afterThisChange: 'Regras quebradas depois desta alteração',
    none: 'Nenhuma.',
    new: 'Nova',
    onDay: (day, sentence) => `${formatWeekdayAndDay(day)}: ${sentence}`,
    onDayAt: (day, start, sentence) =>
      `${formatWeekdayAndDay(day)}, ${start}: ${sentence}`,
  },
  es: {
    weekBreaks: 'Reglas que incumple esta semana',
    weekStays:
      'Una regla incumplida es un aviso: la semana queda como la hiciste.',
    afterTheChange: 'Reglas incumplidas después del cambio',
    now: 'Reglas incumplidas ahora',
    canApply:
      'Una regla incumplida es un aviso. Puedes aplicar el cambio de todos modos.',
    afterThisChange: 'Reglas incumplidas después de este cambio',
    none: 'Ninguna.',
    new: 'Nueva',
    onDay: (day, sentence) => `${formatWeekdayAndDay(day)}: ${sentence}`,
    onDayAt: (day, start, sentence) =>
      `${formatWeekdayAndDay(day)}, ${start}: ${sentence}`,
  },
})
