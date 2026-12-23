import type { ReactNode } from 'react'
import type { PublishChecked, PublishRun } from '../../api/publish'
import {
  countOf,
  formatDateTime,
  formatDay,
  formatWeekdayAndDate,
} from '../../format'
import { catalog } from '../../words/catalog'
import { plural } from '../../words/intl'

/**
 * The words of the Publish block. The section's name is `sectionWords`', and
 * the answers to a session edited outside are `outsideAnswerWords`'.
 *
 * A result takes the server's whole answer, so that no count can stand in
 * another's place, and each count agrees with its own words.
 */
export const publishWords = catalog({
  en: {
    /** The first and the last day of what a publish sends, "2026-11-25". */
    sends: (first: string, last: string) =>
      `Publish sends the sessions from ${formatDay(first)} to ${formatDay(last)} to your Intervals.icu calendar.`,
    /** What a screen reader calls the counts, and their names. */
    wouldDo: 'What Publish would do',
    toSend: 'To send',
    changed: 'Changed, to send again',
    alreadySent: 'Already sent',
    toRemove: 'Events to remove',
    whyRemoved:
      'The events to remove are those of a week that was generated again, and of sessions skipped or deleted.',
    lastPublished: (instant: string) =>
      `Last published on ${formatDateTime(instant)}.`,
    /** The server refuses a publish in the same words, without the last stop. */
    turnedOff: 'Publishing is turned off on this service.',
    nothingToSend: 'There is nothing to send.',
    /** The button, and while it works. */
    publish: 'Publish',
    publishing: 'Publishing…',
    ran: ({ created, updated, removed }: PublishRun) =>
      `Published: ${countOf(created, 'session', 'sessions')} sent, ` +
      `${updated} changed and sent again, ` +
      `${countOf(removed, 'event', 'events')} removed.`,
    raceDays: 'Race days',
    /** A race by the link to it, and its day. */
    raceOn: (race: ReactNode, day: string) => (
      <>
        {race}, {formatWeekdayAndDate(day)}
      </>
    ),
    /** A leg of a race and what a publish would do with it, or the server's sentence of why it cannot. */
    raceLeg: (leg: string, says: string) => `${leg}: ${says}`,
    raceLegsRan: (run: PublishRun) =>
      `Race days: ${countOf(run.race_legs_created, 'leg', 'legs')} sent, ` +
      `${run.race_legs_updated} changed and sent again, ` +
      `${run.race_legs_removed} removed, ` +
      `${run.race_legs_unchanged} already sent` +
      `${run.race_legs_cannot > 0 ? `, ${run.race_legs_cannot} cannot be sent` : ''}.`,
    neverLookedAt:
      'Intervals.icu has not been looked at for outside edits yet.',
    lastLookedAt: (instant: string) =>
      `Intervals.icu was last looked at on ${formatDateTime(instant)}.`,
    /** The button of the check for outside edits, and while it works. */
    check: 'Check for outside edits',
    checking: 'Checking for outside edits…',
    /** The heading of the sessions edited outside, and of those among them the athlete acknowledged. */
    editedOutside: 'Edited outside',
    acknowledged: 'Acknowledged',
    /**
     * After what a publish did, when its check for outside edits did not run
     * to its end (step 21 of stage 3).
     */
    notLookedAfter:
      'Intervals.icu could not be looked at for outside edits after it.',
    nothingToLookAt: 'There was nothing to look at.',
    lookedNone: ({ sessions }: PublishChecked) =>
      `Looked at ${countOf(sessions, 'session', 'sessions')}: none was edited outside.`,
    lookedFound: ({ sessions, edited_outside }: PublishChecked) =>
      `Looked at ${countOf(sessions, 'session', 'sessions')}: ${edited_outside} edited outside.`,
  },
  pt: {
    sends: (first, last) =>
      `“Publicar” envia os treinos de ${formatDay(first)} a ${formatDay(last)} para o seu calendário do Intervals.icu.`,
    wouldDo: 'O que “Publicar” faria',
    toSend: 'A enviar',
    changed: 'Alterados, a enviar de novo',
    alreadySent: 'Já enviados',
    toRemove: 'Eventos a remover',
    whyRemoved:
      'Os eventos a remover são os de uma semana que foi gerada de novo e os de treinos pulados ou excluídos.',
    lastPublished: (instant) =>
      `Última publicação em ${formatDateTime(instant)}.`,
    turnedOff: 'A publicação está desativada neste serviço.',
    nothingToSend: 'Não há nada a enviar.',
    publish: 'Publicar',
    publishing: 'Publicando…',
    ran: ({ created, updated, removed }) =>
      `Publicado: ${plural(created, { one: `${created} treino enviado`, other: `${created} treinos enviados` })}, ` +
      `${plural(updated, { one: `${updated} alterado e enviado de novo`, other: `${updated} alterados e enviados de novo` })}, ` +
      `${plural(removed, { one: `${removed} evento removido`, other: `${removed} eventos removidos` })}.`,
    raceDays: 'Dias de prova',
    raceOn: (race, day) => (
      <>
        {race}, {formatWeekdayAndDate(day)}
      </>
    ),
    raceLeg: (leg, says) => `${leg}: ${says}`,
    raceLegsRan: ({
      race_legs_created: created,
      race_legs_updated: updated,
      race_legs_removed: removed,
      race_legs_unchanged: unchanged,
      race_legs_cannot: cannot,
    }) =>
      `Dias de prova: ${plural(created, { one: `${created} trecho enviado`, other: `${created} trechos enviados` })}, ` +
      `${plural(updated, { one: `${updated} alterado e enviado de novo`, other: `${updated} alterados e enviados de novo` })}, ` +
      `${plural(removed, { one: `${removed} removido`, other: `${removed} removidos` })}, ` +
      `${plural(unchanged, { one: `${unchanged} já enviado`, other: `${unchanged} já enviados` })}` +
      `${cannot > 0 ? plural(cannot, { one: `, ${cannot} não pode ser enviado`, other: `, ${cannot} não podem ser enviados` }) : ''}.`,
    neverLookedAt:
      'Ainda não foi verificado se há edições externas no Intervals.icu.',
    lastLookedAt: (instant) =>
      `Última verificação do Intervals.icu em ${formatDateTime(instant)}.`,
    check: 'Verificar se há edições externas',
    checking: 'Verificando se há edições externas…',
    editedOutside: 'Editados fora',
    acknowledged: 'Marcados como vistos',
    notLookedAfter:
      'Depois da publicação, não foi possível verificar edições externas no Intervals.icu.',
    nothingToLookAt: 'Não havia nada a verificar.',
    lookedNone: ({ sessions }) =>
      `${plural(sessions, { one: `${sessions} treino verificado`, other: `${sessions} treinos verificados` })}: ` +
      // Not by `plural`, which in Portuguese puts zero with one.
      `${sessions === 1 ? 'não foi editado fora' : 'nenhum foi editado fora'}.`,
    lookedFound: ({ sessions, edited_outside: edited }) =>
      `${plural(sessions, { one: `${sessions} treino verificado`, other: `${sessions} treinos verificados` })}: ` +
      `${plural(edited, { one: `${edited} editado fora`, other: `${edited} editados fora` })}.`,
  },
  es: {
    sends: (first, last) =>
      `«Publicar» envía las sesiones del ${formatDay(first)} al ${formatDay(last)} a tu calendario de Intervals.icu.`,
    wouldDo: 'Lo que haría «Publicar»',
    toSend: 'Por enviar',
    changed: 'Modificadas, por enviar de nuevo',
    alreadySent: 'Ya enviadas',
    toRemove: 'Eventos por quitar',
    whyRemoved:
      'Los eventos por quitar son los de una semana que se generó de nuevo y los de sesiones omitidas o eliminadas.',
    lastPublished: (instant) =>
      `Última publicación el ${formatDateTime(instant)}.`,
    turnedOff: 'La publicación está desactivada en este servicio.',
    nothingToSend: 'No hay nada que enviar.',
    publish: 'Publicar',
    publishing: 'Publicando…',
    ran: ({ created, updated, removed }) =>
      `Publicado: ${plural(created, { one: `${created} sesión enviada`, other: `${created} sesiones enviadas` })}, ` +
      `${plural(updated, { one: `${updated} modificada y enviada de nuevo`, other: `${updated} modificadas y enviadas de nuevo` })}, ` +
      `${plural(removed, { one: `${removed} evento quitado`, other: `${removed} eventos quitados` })}.`,
    // Not "Días de prueba", which are the days of a free trial.
    raceDays: 'Días de las pruebas',
    raceOn: (race, day) => (
      <>
        {race}, {formatWeekdayAndDate(day)}
      </>
    ),
    raceLeg: (leg, says) => `${leg}: ${says}`,
    raceLegsRan: ({
      race_legs_created: created,
      race_legs_updated: updated,
      race_legs_removed: removed,
      race_legs_unchanged: unchanged,
      race_legs_cannot: cannot,
    }) =>
      `Días de las pruebas: ${plural(created, { one: `${created} segmento enviado`, other: `${created} segmentos enviados` })}, ` +
      `${plural(updated, { one: `${updated} modificado y enviado de nuevo`, other: `${updated} modificados y enviados de nuevo` })}, ` +
      `${plural(removed, { one: `${removed} quitado`, other: `${removed} quitados` })}, ` +
      `${plural(unchanged, { one: `${unchanged} ya enviado`, other: `${unchanged} ya enviados` })}` +
      `${cannot > 0 ? plural(cannot, { one: `, ${cannot} no se puede enviar`, other: `, ${cannot} no se pueden enviar` }) : ''}.`,
    neverLookedAt:
      'Aún no se ha comprobado si hay ediciones externas en Intervals.icu.',
    lastLookedAt: (instant) =>
      `Última comprobación de Intervals.icu el ${formatDateTime(instant)}.`,
    check: 'Comprobar si hay ediciones externas',
    checking: 'Comprobando si hay ediciones externas…',
    editedOutside: 'Editadas fuera',
    acknowledged: 'Marcadas como vistas',
    notLookedAfter:
      'Después de la publicación no se pudo comprobar si había ediciones externas en Intervals.icu.',
    nothingToLookAt: 'No había nada que comprobar.',
    lookedNone: ({ sessions }) =>
      `${plural(sessions, { one: `${sessions} sesión comprobada`, other: `${sessions} sesiones comprobadas` })}: ` +
      `${sessions === 1 ? 'no se editó fuera' : 'ninguna se editó fuera'}.`,
    lookedFound: ({ sessions, edited_outside: edited }) =>
      `${plural(sessions, { one: `${sessions} sesión comprobada`, other: `${sessions} sesiones comprobadas` })}: ` +
      `${plural(edited, { one: `${edited} editada fuera`, other: `${edited} editadas fuera` })}.`,
  },
})

/** A leg under its race's heading, named by its sport in plain words. */
export const raceLegWords = catalog({
  en: { swim: 'The swim', bike: 'The ride', run: 'The run' },
  pt: { swim: 'A natação', bike: 'A bike', run: 'A corrida' },
  es: { swim: 'La natación', bike: 'La bici', run: 'La carrera a pie' },
})

/**
 * What a publish would do with a leg, after its name in `raceLegWords`, all of
 * them feminine in Portuguese and Spanish. Of a leg that cannot be sent the
 * server's sentence says why.
 */
export const raceLegActionWords = catalog({
  en: {
    create: 'to send',
    update: 'changed, to send again',
    remove: 'to remove from Intervals.icu',
    unchanged: 'already sent',
  },
  pt: {
    create: 'a enviar',
    update: 'alterada, a enviar de novo',
    remove: 'a remover do Intervals.icu',
    unchanged: 'já enviada',
  },
  es: {
    create: 'por enviar',
    update: 'modificada, por enviar de nuevo',
    remove: 'por quitar de Intervals.icu',
    unchanged: 'ya enviada',
  },
})
