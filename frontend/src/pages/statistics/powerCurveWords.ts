import { formatDuration, formatKilojoules, formatWatts } from '../../format'
import { catalog } from '../../words/catalog'

/**
 * The critical power under the power curve. Why there is none is the server's
 * sentence and has no entry here. Every number is the server's.
 */
export const powerCurveWords = catalog({
  en: {
    /** `from` and `to` are the shortest and the longest effort fitted, in seconds. */
    reading: (from: number, to: number, watts: number, joules: number) =>
      `The curve fitted to your best efforts from ${formatDuration(from)} to ${formatDuration(to)} in the last 90 days gives a critical power of ${formatWatts(watts)}, with ${formatKilojoules(joules)} of work above it.`,
    notAThreshold:
      'Critical power is a reading of your best efforts, not a threshold, and it changes no plan.',
  },
  pt: {
    reading: (from, to, watts, joules) =>
      `A curva ajustada aos seus melhores esforços de ${formatDuration(from)} a ${formatDuration(to)} nos últimos 90 dias dá uma potência crítica de ${formatWatts(watts)}, com ${formatKilojoules(joules)} de trabalho acima dela.`,
    notAThreshold:
      'A potência crítica é uma leitura dos seus melhores esforços, não um limiar, e não altera nenhum plano.',
  },
  es: {
    reading: (from, to, watts, joules) =>
      `La curva ajustada a tus mejores esfuerzos de ${formatDuration(from)} a ${formatDuration(to)} en los últimos 90 días da una potencia crítica de ${formatWatts(watts)}, con ${formatKilojoules(joules)} de trabajo por encima de ella.`,
    notAThreshold:
      'La potencia crítica es una lectura de tus mejores esfuerzos, no un umbral, y no modifica ningún plan.',
  },
})
