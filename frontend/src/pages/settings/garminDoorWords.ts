import { formatDateTime } from '../../format'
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
    other: 'uma resposta inesperada',
    otherWith: (status) => `uma resposta inesperada (${status})`,
    stopped: 'o servidor parou antes da resposta',
  },
  es: {
    granted: 'entrada permitida',
    wrong_key: 'clave no aceptada',
    refused: 'entrada rechazada',
    rate_limited: 'demasiadas solicitudes',
    unreachable: 'ninguna respuesta utilizable',
    other: 'una respuesta inesperada',
    otherWith: (status) => `una respuesta inesperada (${status})`,
    stopped: 'el servidor se detuvo antes de la respuesta',
  },
})

/** The words around the tries. `outcome` is one of the above. */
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
    onlyATest: 'This only tests the connection. No Garmin data is read.',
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
    onlyATest: 'Isto só testa a conexão. Nenhum dado do Garmin é lido.',
    eachTry: 'Cada tentativa',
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
    onlyATest: 'Esto solo prueba la conexión. No se lee ningún dato de Garmin.',
    eachTry: 'Cada intento',
    oneTry: (instant, outcome) => `${formatDateTime(instant)}: ${outcome}`,
  },
})
