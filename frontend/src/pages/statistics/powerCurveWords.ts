import {
  formatDay,
  formatDuration,
  formatKilojoules,
  formatWatts,
} from '../../format'
import { catalog } from '../../words/catalog'

/**
 * The Power curve section, and the critical power under it. The three periods
 * are the pace curve's (`paceCurveWords`). Why there is no critical power is
 * the server's sentence and has no entry here. Every number is the server's.
 */
export const powerCurveWords = catalog({
  en: {
    heading: 'Power curve',
    noneYet: 'No ride with trainer power yet.',
    lede: 'The highest power you held for each length of time, in watts, from the rides with trainer power.',
    /** A period with no ride that long. */
    noRide: 'No ride this long',
    durationShownInChart: 'Duration shown in the chart',
    bestPower: 'Best power',
    /** How many rides each of the three periods has. */
    rides: (today: string, last: number, before: number, all: number) =>
      `The last 90 days end on ${formatDay(today)}. Rides with trainer power: ${last} in the last 90 days, ${before} in the 90 before, ${all} in all.`,
    caption: 'Best power by duration',
    /**
     * One length of time, for a screen reader: the best of each period, in
     * watts, and null where it has no ride that long.
     */
    spoken: (
      seconds: number,
      last: number | null,
      before: number | null,
      all: number | null,
    ) => {
      const said = (watts: number | null) =>
        watts === null ? 'no ride this long' : formatWatts(watts)
      return `${formatDuration(seconds)}: last 90 days ${said(last)}, the 90 days before ${said(before)}, all time ${said(all)}`
    },
    /** `from` and `to` are the shortest and the longest effort fitted, in seconds. */
    reading: (from: number, to: number, watts: number, joules: number) =>
      `The curve fitted to your best efforts from ${formatDuration(from)} to ${formatDuration(to)} in the last 90 days gives a critical power of ${formatWatts(watts)}, with ${formatKilojoules(joules)} of work above it.`,
    notAThreshold:
      'Critical power is a reading of your best efforts, not a threshold, and it changes no plan.',
  },
  pt: {
    heading: 'Curva de potência',
    noneYet: 'Ainda não há nenhum pedal com potência medida no rolo.',
    lede: 'A maior potência que você manteve em cada duração, em watts, nos pedais com potência medida no rolo.',
    noRide: 'Nenhum tão longo',
    durationShownInChart: 'Duração mostrada no gráfico',
    bestPower: 'Melhor potência',
    rides: (today, last, before, all) =>
      `Os últimos 90 dias terminam em ${formatDay(today)}. Pedais com potência medida no rolo: ${last} nos últimos 90 dias, ${before} nos 90 anteriores, ${all} no total.`,
    caption: 'Melhor potência por duração',
    spoken: (seconds, last, before, all) => {
      const said = (watts: number | null) =>
        watts === null ? 'nenhum pedal tão longo' : formatWatts(watts)
      return `${formatDuration(seconds)}. Últimos 90 dias: ${said(last)}. 90 dias anteriores: ${said(before)}. Todo o histórico: ${said(all)}`
    },
    reading: (from, to, watts, joules) =>
      `A curva ajustada aos seus melhores esforços de ${formatDuration(from)} a ${formatDuration(to)} nos últimos 90 dias dá uma potência crítica de ${formatWatts(watts)}, com ${formatKilojoules(joules)} de trabalho acima dela.`,
    notAThreshold:
      'A potência crítica é uma leitura dos seus melhores esforços, não um limiar, e não altera nenhum plano.',
  },
  es: {
    heading: 'Curva de potencia',
    noneYet:
      'Aún no hay ninguna sesión en bici con potencia medida en el rodillo.',
    lede: 'La mayor potencia que mantuviste en cada duración, en vatios, en las sesiones en bici con potencia medida en el rodillo.',
    noRide: 'Ninguna tan larga',
    durationShownInChart: 'Duración mostrada en el gráfico',
    bestPower: 'Mejor potencia',
    rides: (today, last, before, all) =>
      `Los últimos 90 días terminan el ${formatDay(today)}. Sesiones en bici con potencia medida en el rodillo: ${last} en los últimos 90 días, ${before} en los 90 anteriores, ${all} en total.`,
    caption: 'Mejor potencia por duración',
    spoken: (seconds, last, before, all) => {
      const said = (watts: number | null) =>
        watts === null ? 'ninguna sesión en bici tan larga' : formatWatts(watts)
      return `${formatDuration(seconds)}. Últimos 90 días: ${said(last)}. 90 días anteriores: ${said(before)}. Todo el historial: ${said(all)}`
    },
    reading: (from, to, watts, joules) =>
      `La curva ajustada a tus mejores esfuerzos de ${formatDuration(from)} a ${formatDuration(to)} en los últimos 90 días da una potencia crítica de ${formatWatts(watts)}, con ${formatKilojoules(joules)} de trabajo por encima de ella.`,
    notAThreshold:
      'La potencia crítica es una lectura de tus mejores esfuerzos, no un umbral, y no modifica ningún plan.',
  },
})
