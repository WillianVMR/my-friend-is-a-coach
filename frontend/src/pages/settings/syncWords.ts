import { catalog } from '../../words/catalog'
import { plural } from '../../words/intl'

/**
 * The words of the two buttons that bring data in. What still waits is
 * `waitsWords`', a sentence for each thing after `fetchingTheRest`. An entry
 * that takes a `reason` takes what `explain` says, which ends in a stop.
 */
export const syncWords = catalog({
  en: {
    sync: 'Sync now',
    syncing: 'Syncing…',
    asking: 'Asking Intervals.icu what has changed.',
    /** While the batches run, after a sync and after an import. */
    fetchingTheRest: 'Fetching what is left.',
    synced: 'Synced.',
    notEverything:
      'Synced, but not everything could be finished. Try again later.',
    restFailed: (reason: string) =>
      `The sync went through. What was left could not be finished: ${reason}`,
  },
  pt: {
    sync: 'Sincronizar agora',
    syncing: 'Sincronizando…',
    asking: 'Consultando no Intervals.icu o que mudou.',
    fetchingTheRest: 'Buscando o que resta.',
    synced: 'Sincronização feita.',
    notEverything:
      'Sincronização feita, mas não foi possível concluir tudo. Tente de novo mais tarde.',
    restFailed: (reason) =>
      `A sincronização foi feita. Não foi possível concluir o que restava: ${reason}`,
  },
  es: {
    sync: 'Sincronizar ahora',
    syncing: 'Sincronizando…',
    asking: 'Consultando en Intervals.icu qué ha cambiado.',
    fetchingTheRest: 'Descargando lo que queda.',
    synced: 'Sincronización hecha.',
    notEverything:
      'Sincronización hecha, pero no se pudo terminar todo. Inténtalo de nuevo más tarde.',
    restFailed: (reason) =>
      `La sincronización se hizo. No se pudo terminar lo que quedaba: ${reason}`,
  },
})

/** The history import. `months` is how far back it asks, always many. */
export const importWords = catalog({
  en: {
    heading: 'History',
    about: (months: number) =>
      `An import asks Intervals.icu about the last ${months} months again. It brings in what a sync does not reach, and the same history twice changes nothing. It marks nothing as deleted without asking you first.`,
    start: 'Import history',
    importing: 'Importing…',
    asking: (months: number) =>
      `Asking Intervals.icu for the last ${months} months.`,
    imported: 'Imported.',
    notEverything:
      'Imported, but not everything could be finished. Sync now carries on.',
    /** The question about missing activities was answered by leaving them. */
    nothingChanged: 'Nothing was changed.',
    restFailed: (reason: string) =>
      `Imported, but what was left could not be finished: ${reason} Sync now carries on.`,
    /** What the import found: with nothing marked as deleted, and with some. */
    found: (
      created: number,
      changed: number,
      unchanged: number,
      wellness: number,
    ) =>
      `The history is in: ${plural(created, { one: `${created} new activity`, other: `${created} new activities` })}, ${changed} changed, ${unchanged} unchanged, and ${plural(wellness, { one: `${wellness} new wellness day`, other: `${wellness} new wellness days` })}.`,
    foundWithGone: (
      created: number,
      changed: number,
      unchanged: number,
      gone: number,
      wellness: number,
    ) =>
      `The history is in: ${plural(created, { one: `${created} new activity`, other: `${created} new activities` })}, ${changed} changed, ${unchanged} unchanged, ${gone} no longer there, and ${plural(wellness, { one: `${wellness} new wellness day`, other: `${wellness} new wellness days` })}.`,
    canLeave:
      'You can leave this page. What is fetched stays, and every sync carries on with what waits.',
  },
  pt: {
    heading: 'Histórico',
    about: (months) =>
      `Uma importação consulta de novo os últimos ${months} meses no Intervals.icu. Ela traz o que uma sincronização não alcança, e importar o mesmo histórico duas vezes não altera nada. Ela não marca nada como excluído sem perguntar a você antes.`,
    start: 'Importar histórico',
    importing: 'Importando…',
    asking: (months) =>
      `Consultando no Intervals.icu os últimos ${months} meses.`,
    imported: 'Importação feita.',
    notEverything:
      'Importação feita, mas não foi possível concluir tudo. “Sincronizar agora” continua daí.',
    nothingChanged: 'Nada foi alterado.',
    restFailed: (reason) =>
      `Importação feita, mas não foi possível concluir o que restava: ${reason} “Sincronizar agora” continua daí.`,
    found: (created, changed, unchanged, wellness) =>
      `O histórico chegou: ${plural(created, { one: `${created} atividade nova`, other: `${created} atividades novas` })}, ${plural(changed, { one: `${changed} alterada`, other: `${changed} alteradas` })}, ${unchanged} sem alterações e ${plural(wellness, { one: `${wellness} dia com dados de bem-estar novos`, other: `${wellness} dias com dados de bem-estar novos` })}.`,
    foundWithGone: (created, changed, unchanged, gone, wellness) =>
      `O histórico chegou: ${plural(created, { one: `${created} atividade nova`, other: `${created} atividades novas` })}, ${plural(changed, { one: `${changed} alterada`, other: `${changed} alteradas` })}, ${unchanged} sem alterações, ${plural(gone, { one: `${gone} que não está mais lá`, other: `${gone} que não estão mais lá` })} e ${plural(wellness, { one: `${wellness} dia com dados de bem-estar novos`, other: `${wellness} dias com dados de bem-estar novos` })}.`,
    canLeave:
      'Você pode sair desta página. O que já foi buscado fica, e cada sincronização continua com o que está à espera.',
  },
  es: {
    heading: 'Historial',
    about: (months) =>
      `Una importación vuelve a consultar los últimos ${months} meses en Intervals.icu. Trae lo que una sincronización no alcanza, e importar el mismo historial dos veces no modifica nada. No marca nada como eliminado sin preguntarte antes.`,
    start: 'Importar historial',
    importing: 'Importando…',
    asking: (months) =>
      `Consultando en Intervals.icu los últimos ${months} meses.`,
    imported: 'Importación hecha.',
    notEverything:
      'Importación hecha, pero no se pudo terminar todo. «Sincronizar ahora» continúa desde ahí.',
    nothingChanged: 'No se modificó nada.',
    restFailed: (reason) =>
      `Importación hecha, pero no se pudo terminar lo que quedaba: ${reason} «Sincronizar ahora» continúa desde ahí.`,
    found: (created, changed, unchanged, wellness) =>
      `El historial ha llegado: ${plural(created, { one: `${created} actividad nueva`, other: `${created} actividades nuevas` })}, ${plural(changed, { one: `${changed} modificada`, other: `${changed} modificadas` })}, ${unchanged} sin cambios y ${plural(wellness, { one: `${wellness} día con datos de bienestar nuevos`, other: `${wellness} días con datos de bienestar nuevos` })}.`,
    foundWithGone: (created, changed, unchanged, gone, wellness) =>
      `El historial ha llegado: ${plural(created, { one: `${created} actividad nueva`, other: `${created} actividades nuevas` })}, ${plural(changed, { one: `${changed} modificada`, other: `${changed} modificadas` })}, ${unchanged} sin cambios, ${plural(gone, { one: `${gone} que ya no está allí`, other: `${gone} que ya no están allí` })} y ${plural(wellness, { one: `${wellness} día con datos de bienestar nuevos`, other: `${wellness} días con datos de bienestar nuevos` })}.`,
    canLeave:
      'Puedes salir de esta página. Lo que ya se descargó se queda, y cada sincronización continúa con lo que está pendiente.',
  },
})
