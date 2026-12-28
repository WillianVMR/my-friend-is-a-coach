import { formatDateTime, formatDay, formatDays } from '../../format'
import { catalog } from '../../words/catalog'
import { plural } from '../../words/intl'

/**
 * The words of the Intervals.icu section around its parts: how the connection
 * stands, what the last sync found and what became of it. Its heading is
 * `sectionWords`', what waits `waitsWords`'.
 *
 * Why a sync failed is the server's to say, in the language spoken or in
 * technical English, with or without a last stop: its text always comes last
 * in our sentence, and what follows is a sentence of its own.
 */
export const intervalsWords = catalog({
  en: {
    lede: 'Where your training comes from. A sync asks about every day since two weeks before the last one, fetches the recordings of what is new and works out the numbers.',
    connection: 'Connection',
    /** In the other languages, said of the connection. */
    connected: 'Connected',
    notConnected: 'Not connected',
    lastSync: 'Last sync',
    historyImported: 'History imported',
    /** Of a sync or an import that has not been. */
    never: 'Never',
    /** The stored series of load, fitness, fatigue and form, and how many days it has. */
    dailySeries: 'Daily series',
    days: (count: number) =>
      plural(count, { one: `${count} day`, other: `${count} days` }),
    nothingYet:
      'Nothing has come in yet. Start with Import history below: a sync asks only about the last two weeks.',

    /** A sync refused because stored activities are missing, with the server's sentence. */
    refused: (error: string) => `The last sync was refused: ${error}`,
    refusedOn: (instant: string, error: string) =>
      `The last sync was refused on ${formatDateTime(instant)}: ${error}`,
    askedAbout: (oldest: string, newest: string) =>
      `It asked about ${formatDays(oldest, newest)}.`,
    /** After the days the missing ones were on; `gone` is how many are missing. */
    whileMissing: (_gone: number) =>
      'While they are missing, every sync is refused and brings nothing in. Start Import history below: it asks before it accepts that they are gone.',

    /** Activities that came without data: in the last sync, in the last import. */
    fromStrava: (sync: number, history: number) =>
      `Intervals.icu holds activities that came through Strava, which cannot be read: ${sync} in the last sync, ${history} in the last history import. Connect Garmin and Zwift to Intervals.icu directly.`,
    fromGarmin: (sync: number, history: number) =>
      `Intervals.icu no longer passes on some of your Garmin activities: ${sync} in the last sync, ${history} in the last history import. What is already stored here stays.`,

    /** A sync that failed for another reason. */
    failed: (error: string) => `The last attempt failed: ${error}`,
    failedOn: (instant: string, error: string) =>
      `The last attempt failed on ${formatDateTime(instant)}: ${error}`,

    found: 'What the last sync found',
    newActivities: 'New activities',
    changedActivities: 'Changed activities',
    goneActivities: 'Activities no longer there',
    unchangedActivities: 'Unchanged activities',
    newWellness: 'New wellness days',
    changedWellness: 'Changed wellness days',
    unchangedWellness: 'Unchanged wellness days',

    nothingWaits: 'Nothing is waiting to be fetched or worked out.',
    streamsRefused: (count: number) =>
      plural(count, {
        one: `Intervals.icu refused the streams of ${count} activity.`,
        other: `Intervals.icu refused the streams of ${count} activities.`,
      }),
    lapsRefused: (count: number) =>
      plural(count, {
        one: `Intervals.icu refused the laps of ${count} pool swim.`,
        other: `Intervals.icu refused the laps of ${count} pool swims.`,
      }),
    copies: (count: number) =>
      plural(count, {
        one: `${count} activity is set aside as a copy of another.`,
        other: `${count} activities are set aside as copies of another.`,
      }),
    syncSince: (day: string) =>
      `The last sync asked about the days since ${formatDay(day)}.`,
    importSince: (day: string) =>
      `The last history import asked about the days since ${formatDay(day)}.`,
  },
  pt: {
    lede: 'De onde vêm seus treinos. Uma sincronização consulta os dias a partir de duas semanas antes da última, busca os registros do que é novo e calcula os números.',
    connection: 'Conexão',
    connected: 'Ativa',
    notConnected: 'Inativa',
    lastSync: 'Última sincronização',
    historyImported: 'Histórico importado',
    never: 'Nunca',
    dailySeries: 'Histórico diário de carga',
    days: (count) =>
      plural(count, { one: `${count} dia`, other: `${count} dias` }),
    nothingYet:
      'Ainda não chegou nada. Comece por “Importar histórico”, abaixo: uma sincronização consulta só as duas últimas semanas.',

    refused: (error) => `A última sincronização foi recusada. Motivo: ${error}`,
    refusedOn: (instant, error) =>
      `A última sincronização foi recusada em ${formatDateTime(instant)}. Motivo: ${error}`,
    askedAbout: (oldest, newest) =>
      `O período consultado foi ${formatDays(oldest, newest)}.`,
    whileMissing: (gone) =>
      plural(gone, {
        one: 'Enquanto essa atividade faltar, toda sincronização é recusada e não traz nada. Use “Importar histórico”, abaixo: a importação pergunta antes de aceitar que ela não existe mais.',
        other:
          'Enquanto essas atividades faltarem, toda sincronização é recusada e não traz nada. Use “Importar histórico”, abaixo: a importação pergunta antes de aceitar que elas não existem mais.',
      }),

    fromStrava: (sync, history) =>
      `O Intervals.icu tem atividades que vieram pelo Strava e não podem ser lidas: ${sync} na última sincronização, ${history} na última importação do histórico. Conecte o Garmin e o Zwift diretamente ao Intervals.icu.`,
    fromGarmin: (sync, history) =>
      `O Intervals.icu não repassa mais algumas das suas atividades do Garmin: ${sync} na última sincronização, ${history} na última importação do histórico. O que já está salvo aqui permanece.`,

    failed: (error) => `A última tentativa falhou. Motivo: ${error}`,
    failedOn: (instant, error) =>
      `A última tentativa falhou em ${formatDateTime(instant)}. Motivo: ${error}`,

    found: 'O que a última sincronização encontrou',
    newActivities: 'Atividades novas',
    changedActivities: 'Atividades alteradas',
    goneActivities: 'Atividades que não estão mais lá',
    unchangedActivities: 'Atividades sem alterações',
    newWellness: 'Dias com dados de bem-estar novos',
    changedWellness: 'Dias com dados de bem-estar alterados',
    unchangedWellness: 'Dias com dados de bem-estar sem alterações',

    nothingWaits: 'Não há nada à espera de ser buscado ou calculado.',
    streamsRefused: (count) =>
      plural(count, {
        one: `O Intervals.icu recusou os dados detalhados de ${count} atividade.`,
        other: `O Intervals.icu recusou os dados detalhados de ${count} atividades.`,
      }),
    lapsRefused: (count) =>
      plural(count, {
        one: `O Intervals.icu recusou as voltas de ${count} treino de natação na piscina.`,
        other: `O Intervals.icu recusou as voltas de ${count} treinos de natação na piscina.`,
      }),
    copies: (count) =>
      plural(count, {
        one: `${count} atividade foi deixada de lado como cópia de outra.`,
        other: `${count} atividades foram deixadas de lado como cópias de outras.`,
      }),
    syncSince: (day) =>
      `A última sincronização consultou os dias a partir de ${formatDay(day)}.`,
    importSince: (day) =>
      `A última importação do histórico consultou os dias a partir de ${formatDay(day)}.`,
  },
  es: {
    lede: 'De dónde vienen tus entrenamientos. Una sincronización consulta los días a partir de dos semanas antes de la última, descarga los registros de lo nuevo y calcula los números.',
    connection: 'Conexión',
    connected: 'Activa',
    notConnected: 'Inactiva',
    lastSync: 'Última sincronización',
    historyImported: 'Historial importado',
    never: 'Nunca',
    dailySeries: 'Historial diario de carga',
    days: (count) =>
      plural(count, { one: `${count} día`, other: `${count} días` }),
    nothingYet:
      'Aún no ha llegado nada. Empieza por «Importar historial», más abajo: una sincronización consulta solo las dos últimas semanas.',

    refused: (error) => `La última sincronización se rechazó. Motivo: ${error}`,
    refusedOn: (instant, error) =>
      `La última sincronización se rechazó el ${formatDateTime(instant)}. Motivo: ${error}`,
    askedAbout: (oldest, newest) =>
      `El período consultado fue ${formatDays(oldest, newest)}.`,
    whileMissing: (gone) =>
      plural(gone, {
        one: 'Mientras falte esa actividad, toda sincronización se rechaza y no trae nada. Usa «Importar historial», más abajo: la importación pregunta antes de aceptar que ya no existe.',
        other:
          'Mientras falten esas actividades, toda sincronización se rechaza y no trae nada. Usa «Importar historial», más abajo: la importación pregunta antes de aceptar que ya no existen.',
      }),

    fromStrava: (sync, history) =>
      `Intervals.icu tiene actividades que llegaron a través de Strava y no se pueden leer: ${sync} en la última sincronización, ${history} en la última importación del historial. Conecta Garmin y Zwift directamente a Intervals.icu.`,
    fromGarmin: (sync, history) =>
      `Intervals.icu ya no transmite algunas de tus actividades de Garmin: ${sync} en la última sincronización, ${history} en la última importación del historial. Lo que ya está guardado aquí se queda.`,

    failed: (error) => `El último intento falló. Motivo: ${error}`,
    failedOn: (instant, error) =>
      `El último intento falló el ${formatDateTime(instant)}. Motivo: ${error}`,

    found: 'Lo que encontró la última sincronización',
    newActivities: 'Actividades nuevas',
    changedActivities: 'Actividades modificadas',
    goneActivities: 'Actividades que ya no están allí',
    unchangedActivities: 'Actividades sin cambios',
    newWellness: 'Días con datos de bienestar nuevos',
    changedWellness: 'Días con datos de bienestar modificados',
    unchangedWellness: 'Días con datos de bienestar sin cambios',

    nothingWaits: 'No hay nada pendiente de descargar ni de calcular.',
    streamsRefused: (count) =>
      plural(count, {
        one: `Intervals.icu rechazó los datos detallados de ${count} actividad.`,
        other: `Intervals.icu rechazó los datos detallados de ${count} actividades.`,
      }),
    lapsRefused: (count) =>
      plural(count, {
        one: `Intervals.icu rechazó las vueltas de ${count} sesión de natación en piscina.`,
        other: `Intervals.icu rechazó las vueltas de ${count} sesiones de natación en piscina.`,
      }),
    copies: (count) =>
      plural(count, {
        one: `${count} actividad se dejó de lado como copia de otra.`,
        other: `${count} actividades se dejaron de lado como copias de otras.`,
      }),
    syncSince: (day) =>
      `La última sincronización consultó los días a partir del ${formatDay(day)}.`,
    importSince: (day) =>
      `La última importación del historial consultó los días a partir del ${formatDay(day)}.`,
  },
})
