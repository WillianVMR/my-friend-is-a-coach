import { catalog } from '../../words/catalog'

/**
 * What a planned session and the activity that carried it out are called.
 * `match.ts` reads these; it also keeps their English under the names the
 * weekly report reads.
 */

/** The class of a pair, by the server's code; `none` is a pair with no ratio to judge by. */
export const matchClassWords = catalog({
  en: {
    done_as_planned: 'Done as planned',
    partial: 'Partial',
    exceeded: 'Exceeded',
    none: 'Done',
  },
  pt: {
    done_as_planned: 'Feito como planejado',
    partial: 'Parcial',
    exceeded: 'Acima do planejado',
    none: 'Feito',
  },
  es: {
    done_as_planned: 'Hecha según lo planificado',
    partial: 'Parcial',
    exceeded: 'Por encima de lo planificado',
    none: 'Hecha',
  },
})

/** The same for the month's narrow cell. English needs no shorter one. */
export const matchClassShortWords = catalog({
  en: matchClassWords.en,
  pt: {
    ...matchClassWords.pt,
    done_as_planned: 'Como planejado',
    exceeded: 'Acima do plano',
  },
  es: {
    ...matchClassWords.es,
    done_as_planned: 'Según el plan',
    exceeded: 'Supera el plan',
  },
})

/** What has no pair: a session nothing carried out, and an activity of no session. */
export const unpairedWords = catalog({
  en: { missed: 'Missed', unplanned: 'Unplanned' },
  pt: { missed: 'Não feito', unplanned: 'Fora do plano' },
  es: { missed: 'No hecha', unplanned: 'Fuera del plan' },
})
