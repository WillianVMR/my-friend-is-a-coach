import { formatDay } from '../../format'
import { catalog } from '../../words/catalog'

/** The question before a week already planned is replaced, on Planning and in the coach's panel. */
export const replaceWords = catalog({
  en: {
    /** It takes the week's first and last day, "2026-12-07". */
    replaceWeek: (first: string, last: string) =>
      `Replace the week of ${formatDay(first)} to ${formatDay(last)}? The week planned now stays on record and is no longer shown.`,
    editedByHand:
      'This week holds changes made by hand. Replacing it drops them.',
    published:
      'If this week was published, its events are removed from Intervals.icu at the next Publish.',
    replaceIt: 'Replace it',
    keepIt: 'Keep it',
  },
  pt: {
    replaceWeek: (first, last) =>
      `Substituir a semana de ${formatDay(first)} a ${formatDay(last)}? A semana que está planejada agora continua registrada e deixa de ser mostrada.`,
    editedByHand:
      'Esta semana tem alterações feitas à mão. Ao substituir a semana, elas são descartadas.',
    published:
      'Se esta semana foi publicada, os eventos dela são removidos do Intervals.icu na próxima publicação.',
    replaceIt: 'Substituir a semana',
    keepIt: 'Manter a semana',
  },
  es: {
    replaceWeek: (first, last) =>
      `¿Reemplazar la semana del ${formatDay(first)} al ${formatDay(last)}? La semana que está planificada ahora sigue registrada y deja de mostrarse.`,
    editedByHand:
      'Esta semana tiene cambios hechos a mano. Al reemplazar la semana, se descartan.',
    published:
      'Si esta semana se publicó, sus eventos se quitan de Intervals.icu en la próxima publicación.',
    replaceIt: 'Reemplazar la semana',
    keepIt: 'Mantener la semana',
  },
})
