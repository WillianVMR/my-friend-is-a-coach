import type { GarminFetchShown } from '../../api/types'
import { formatDateTime, formatDay } from '../../format'
import { catalog } from '../../words/catalog'
import { plural } from '../../words/intl'

/**
 * What came of a try at Garmin's door, by its code. It stands after the try's
 * day and time. In the other languages each names what it speaks of, so that
 * it agrees with nothing around it.
 */
export const garminOutcomeWords = catalog({
  en: {
    granted: 'let in',
    wrong_key: 'key not accepted',
    refused: 'refused',
    rate_limited: 'too many requests',
    unreachable: 'no usable answer',
    other: 'an unexpected answer',
    /** The same, with the status it came with. */
    otherWith: (status: number) => `an unexpected answer (${status})`,
    /** No answer was noted: the server went away meanwhile. */
    stopped: 'the server stopped before the answer',
  },
  pt: {
    granted: 'entrada permitida',
    wrong_key: 'chave não aceita',
    refused: 'entrada recusada',
    rate_limited: 'solicitações demais',
    unreachable: 'nenhuma resposta utilizável',
    other: 'resposta inesperada',
    otherWith: (status) => `resposta inesperada (${status})`,
    stopped: 'o servidor parou antes da resposta',
  },
  es: {
    granted: 'entrada permitida',
    wrong_key: 'clave no aceptada',
    refused: 'entrada rechazada',
    rate_limited: 'demasiadas solicitudes',
    unreachable: 'ninguna respuesta utilizable',
    other: 'respuesta inesperada',
    otherWith: (status) => `respuesta inesperada (${status})`,
    stopped: 'el servidor se detuvo antes de la respuesta',
  },
})

/**
 * How a fetch from Garmin ended, by its code, as a sentence of its own. One
 * that is `done` needs none.
 */
export const garminFetchEndedWords = catalog({
  en: {
    busy: 'The fetch stopped because a sync was running. The next one carries on.',
    out_of_time: 'The fetch ran out of time. The next one carries on.',
    rate_limited: 'The fetch stopped: too many requests to Garmin.',
    unauthorized:
      'The fetch stopped: Garmin did not accept the access it had given.',
    unreachable: 'The fetch stopped: no usable answer from Garmin.',
    other: 'The fetch stopped: an unexpected answer from Garmin.',
    /** No end was noted: it is under way, or the server went away meanwhile. */
    unfinished:
      'The fetch has not finished: it is still running, or the server stopped.',
  },
  pt: {
    busy: 'A busca parou porque havia uma sincronização em andamento. A próxima continua.',
    out_of_time: 'O tempo da busca acabou. A próxima continua.',
    rate_limited: 'A busca parou: solicitações demais ao Garmin.',
    unauthorized:
      'A busca parou: o Garmin não aceitou o acesso que tinha dado.',
    unreachable: 'A busca parou: nenhuma resposta utilizável do Garmin.',
    other: 'A busca parou: resposta inesperada do Garmin.',
    unfinished:
      'A busca não foi concluída: ainda está em andamento, ou o servidor parou.',
  },
  es: {
    busy: 'La descarga se detuvo porque había una sincronización en curso. La próxima continúa.',
    out_of_time: 'Se acabó el tiempo de la descarga. La próxima continúa.',
    rate_limited: 'La descarga se detuvo: demasiadas solicitudes a Garmin.',
    unauthorized:
      'La descarga se detuvo: Garmin no aceptó el acceso que había dado.',
    unreachable:
      'La descarga se detuvo: ninguna respuesta utilizable de Garmin.',
    other: 'La descarga se detuvo: respuesta inesperada de Garmin.',
    unfinished:
      'La descarga no ha terminado: sigue en curso, o el servidor se detuvo.',
  },
})

/** The last day of the key, by the server's verdict on it. */
export const garminKeyWords = catalog({
  en: {
    soon: (day: string) =>
      `The Garmin key ends on ${formatDay(day)}. Set a new one on the server to keep fetching.`,
    ended: (day: string) =>
      `The Garmin key ended on ${formatDay(day)}. Set a new one on the server to keep fetching.`,
  },
  pt: {
    soon: (day) =>
      `A chave do Garmin vence em ${formatDay(day)}. Defina uma nova no servidor para continuar buscando.`,
    ended: (day) =>
      `A chave do Garmin venceu em ${formatDay(day)}. Defina uma nova no servidor para continuar buscando.`,
  },
  es: {
    soon: (day) =>
      `La clave de Garmin vence el ${formatDay(day)}. Define una nueva en el servidor para seguir descargando.`,
    ended: (day) =>
      `La clave de Garmin venció el ${formatDay(day)}. Define una nueva en el servidor para seguir descargando.`,
  },
})

/** The words around the tries and the last fetch. `outcome` is one of the above. */
export const garminDoorWords = catalog({
  en: {
    heading: 'Garmin',
    noTryYet: 'A key is set. The first try comes with the next scheduled sync.',
    noneCounted: 'No try has counted yet.',
    letIn: (granted: number, counted: number) =>
      plural(counted, {
        one: `Garmin let this server in on ${granted} of ${counted} try.`,
        other: `Garmin let this server in on ${granted} of ${counted} tries.`,
      }),
    lastTry: (instant: string, outcome: string) =>
      `Last try: ${formatDateTime(instant)}, ${outcome}.`,
    noFetchYet: 'Nothing was fetched from Garmin yet.',
    lastLooked: (instant: string) => `Last looked ${formatDateTime(instant)}.`,
    /** The workouts Garmin lists, and what became of them. */
    lists: (found: GarminFetchShown) => {
      const workouts = plural(found.listed, {
        one: `${found.listed} workout`,
        other: `${found.listed} workouts`,
      })
      return `Garmin lists ${workouts}: ${found.here_already} here already, ${found.from_garmin} fetched from Garmin, ${found.unread} that could not be read and ${found.waiting} waiting.`
    },
    /** What opens the list, and a line of it. */
    eachTry: 'Each try',
    oneTry: (instant: string, outcome: string) =>
      `${formatDateTime(instant)}: ${outcome}`,
  },
  pt: {
    heading: 'Garmin',
    noTryYet:
      'Há uma chave definida. A primeira tentativa vem com a próxima sincronização programada.',
    noneCounted: 'Nenhuma tentativa contou até agora.',
    letIn: (granted, counted) =>
      plural(counted, {
        one: `O Garmin deixou este servidor entrar em ${granted} de ${counted} tentativa.`,
        other: `O Garmin deixou este servidor entrar em ${granted} de ${counted} tentativas.`,
      }),
    lastTry: (instant, outcome) =>
      `Última tentativa: ${formatDateTime(instant)}, ${outcome}.`,
    noFetchYet: 'Nada foi buscado no Garmin até agora.',
    lastLooked: (instant) => `Última consulta em ${formatDateTime(instant)}.`,
    lists: ({ listed, here_already, from_garmin, unread, waiting }) => {
      const workouts = plural(listed, {
        one: `${listed} treino`,
        other: `${listed} treinos`,
      })
      const here = plural(here_already, {
        one: `${here_already} já salvo aqui`,
        other: `${here_already} já salvos aqui`,
      })
      const fetched = plural(from_garmin, {
        one: `${from_garmin} trazido do Garmin`,
        other: `${from_garmin} trazidos do Garmin`,
      })
      const refused = plural(unread, {
        one: `${unread} que não pôde ser lido`,
        other: `${unread} que não puderam ser lidos`,
      })
      return `O Garmin lista ${workouts}: ${here}, ${fetched}, ${refused} e ${waiting} à espera.`
    },
    eachTry: 'Todas as tentativas',
    oneTry: (instant, outcome) => `${formatDateTime(instant)}: ${outcome}`,
  },
  es: {
    heading: 'Garmin',
    noTryYet:
      'Hay una clave definida. El primer intento llega con la próxima sincronización programada.',
    noneCounted: 'Ningún intento ha contado hasta ahora.',
    letIn: (granted, counted) =>
      plural(counted, {
        one: `Garmin dejó entrar a este servidor en ${granted} de ${counted} intento.`,
        other: `Garmin dejó entrar a este servidor en ${granted} de ${counted} intentos.`,
      }),
    lastTry: (instant, outcome) =>
      `Último intento: ${formatDateTime(instant)}, ${outcome}.`,
    noFetchYet: 'Aún no se ha descargado nada de Garmin.',
    lastLooked: (instant) => `Última consulta el ${formatDateTime(instant)}.`,
    lists: ({ listed, here_already, from_garmin, unread, waiting }) => {
      const workouts = plural(listed, {
        one: `${listed} entrenamiento`,
        other: `${listed} entrenamientos`,
      })
      const here = plural(here_already, {
        one: `${here_already} ya guardado aquí`,
        other: `${here_already} ya guardados aquí`,
      })
      const fetched = plural(from_garmin, {
        one: `${from_garmin} traído de Garmin`,
        other: `${from_garmin} traídos de Garmin`,
      })
      const refused = plural(unread, {
        one: `${unread} que no se pudo leer`,
        other: `${unread} que no se pudieron leer`,
      })
      const left = plural(waiting, {
        one: `${waiting} pendiente`,
        other: `${waiting} pendientes`,
      })
      return `Garmin lista ${workouts}: ${here}, ${fetched}, ${refused} y ${left}.`
    },
    eachTry: 'Todos los intentos',
    oneTry: (instant, outcome) => `${formatDateTime(instant)}: ${outcome}`,
  },
})
