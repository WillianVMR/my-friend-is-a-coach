import { catalog } from '../words/catalog'
import { plural } from '../words/intl'

/** The sentences of our own about a request that went wrong. The server words its own. */
export const explainWords = catalog({
  en: {
    unreachable: "Can't reach the server. It may still be waking up.",
    failed: 'The server answered with an error.',
    /** A turn of the coach that was cut off. */
    cutOff: 'The answer was cut off before it finished.',
    /** Said after a sentence of the server. */
    tryAgainIn: (minutes: number) =>
      `Try again in ${minutes} ${plural(minutes, { one: 'minute', other: 'minutes' })}.`,
  },
  pt: {
    unreachable:
      'Não foi possível conectar ao servidor. Ele ainda pode estar iniciando.',
    failed: 'O servidor respondeu com um erro.',
    cutOff: 'A resposta foi interrompida antes de terminar.',
    tryAgainIn: (minutes) =>
      `Tente de novo em ${minutes} ${plural(minutes, { one: 'minuto', other: 'minutos' })}.`,
  },
  es: {
    unreachable:
      'No se puede conectar con el servidor. Es posible que todavía se esté iniciando.',
    failed: 'El servidor respondió con un error.',
    cutOff: 'La respuesta se interrumpió antes de terminar.',
    tryAgainIn: (minutes) =>
      `Inténtalo de nuevo en ${minutes} ${plural(minutes, { one: 'minuto', other: 'minutos' })}.`,
  },
})
