import { catalog } from '../../words/catalog'
import { plural } from '../../words/intl'

/**
 * What still waits after a sync or an import, a sentence for each thing that
 * is waited for. The laps are a pool swim's alone.
 */
export const waitsWords = catalog({
  en: {
    streams: (count: number) =>
      plural(count, {
        one: `${count} activity waits for its streams.`,
        other: `${count} activities wait for their streams.`,
      }),
    laps: (count: number) =>
      plural(count, {
        one: `${count} pool swim waits for its laps.`,
        other: `${count} pool swims wait for their laps.`,
      }),
    numbers: (count: number) =>
      plural(count, {
        one: `${count} activity waits for its numbers.`,
        other: `${count} activities wait for their numbers.`,
      }),
  },
  pt: {
    streams: (count) =>
      plural(count, {
        one: `${count} atividade aguarda os dados detalhados.`,
        other: `${count} atividades aguardam os dados detalhados.`,
      }),
    laps: (count) =>
      plural(count, {
        one: `${count} treino de natação na piscina aguarda as voltas.`,
        other: `${count} treinos de natação na piscina aguardam as voltas.`,
      }),
    numbers: (count) =>
      plural(count, {
        one: `${count} atividade aguarda o cálculo dos números.`,
        other: `${count} atividades aguardam o cálculo dos números.`,
      }),
  },
  es: {
    streams: (count) =>
      plural(count, {
        one: `${count} actividad espera sus datos detallados.`,
        other: `${count} actividades esperan sus datos detallados.`,
      }),
    laps: (count) =>
      plural(count, {
        one: `${count} sesión de natación en piscina espera sus vueltas.`,
        other: `${count} sesiones de natación en piscina esperan sus vueltas.`,
      }),
    numbers: (count) =>
      plural(count, {
        one: `${count} actividad espera el cálculo de sus números.`,
        other: `${count} actividades esperan el cálculo de sus números.`,
      }),
  },
})
