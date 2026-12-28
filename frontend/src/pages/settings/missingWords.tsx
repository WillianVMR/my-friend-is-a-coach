import type { ReactNode } from 'react'
import { formatDays } from '../../format'
import { catalog } from '../../words/catalog'
import { plural } from '../../words/intl'

/**
 * The words about stored activities that are missing from Intervals.icu: on
 * which days they were, and what an import asks about them. A day in
 * `theOneOn` and `firstAndLast` is a link to it on the Calendar. How many are
 * missing is the server's sentence, which stands above the question.
 *
 * In Portuguese and Spanish the explanation says "what is missing", so that it
 * reads right for one and for many.
 */
export const missingWords = catalog({
  en: {
    theOneOn: (day: ReactNode) => <>The one missing is on {day}.</>,
    firstAndLast: (first: ReactNode, last: ReactNode) => (
      <>
        The first one missing is on {first}, the last on {last}.
      </>
    ),
    heading: 'Activities are missing from Intervals.icu',
    askedAbout: (oldest: string, newest: string) =>
      `The import asked about ${formatDays(oldest, newest)}.`,
    explained:
      'If you removed them at Intervals.icu, accept it: they are marked as deleted here and leave the Calendar, the loads and the fitness. If one returns at Intervals.icu, the next import brings it back. If you did not remove them, leave them: nothing changes, and the next import asks again.',
    accept: (gone: number) =>
      plural(gone, {
        one: `Accept that ${gone} activity is gone`,
        other: `Accept that ${gone} activities are gone`,
      }),
    leave: 'Leave them',
  },
  pt: {
    theOneOn: (day) => <>A que falta é de {day}.</>,
    firstAndLast: (first, last) => (
      <>
        A primeira que falta é de {first}, e a última, de {last}.
      </>
    ),
    heading: 'Faltam atividades no Intervals.icu',
    askedAbout: (oldest, newest) =>
      `O período consultado pela importação foi ${formatDays(oldest, newest)}.`,
    explained:
      'Se você removeu do Intervals.icu o que falta, aceite: isso é marcado aqui como excluído e sai do Calendário, das cargas e do condicionamento. Se uma atividade voltar ao Intervals.icu, a próxima importação a traz de volta. Se você não removeu, deixe como está: nada muda, e a próxima importação pergunta de novo.',
    accept: (gone) =>
      plural(gone, {
        one: `Aceitar que ${gone} atividade não existe mais`,
        other: `Aceitar que ${gone} atividades não existem mais`,
      }),
    leave: 'Deixar como está',
  },
  es: {
    theOneOn: (day) => <>La que falta es del {day}.</>,
    firstAndLast: (first, last) => (
      <>
        La primera que falta es del {first}, y la última, del {last}.
      </>
    ),
    heading: 'Faltan actividades en Intervals.icu',
    askedAbout: (oldest, newest) =>
      `El período consultado por la importación fue ${formatDays(oldest, newest)}.`,
    explained:
      'Si quitaste de Intervals.icu lo que falta, acéptalo: se marca aquí como eliminado y sale del Calendario, de las cargas y de la condición física. Si una actividad vuelve a Intervals.icu, la próxima importación la trae de nuevo. Si no lo quitaste, déjalo como está: nada cambia, y la próxima importación vuelve a preguntar.',
    accept: (gone) =>
      plural(gone, {
        one: `Aceptar que ${gone} actividad ya no existe`,
        other: `Aceptar que ${gone} actividades ya no existen`,
      }),
    leave: 'Dejar como está',
  },
})
