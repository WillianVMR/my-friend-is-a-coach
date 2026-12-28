import type { ReactNode } from 'react'
import {
  formatDay,
  formatShare,
  formatShareChange,
  formatWatts,
} from '../../format'
import { catalog } from '../../words/catalog'
import { plural } from '../../words/intl'

/**
 * The words of what the rides, the runs and the swims show about a threshold.
 * Each sport has a catalog of its own: a ride, a run and a swim differ in
 * gender in Portuguese and Spanish, so no sentence takes the sport as a value.
 * The verdicts are keyed by the server's codes. What an estimate assumes and
 * why there is none are the server's sentences, a threshold's name is
 * `thresholdWords.ts`'s, and "Use this" is `thresholdsSectionWords.useThis`.
 *
 * A day, a power and a share are given as the server sends them, a pace
 * already written. `strong` marks the value a sentence is about.
 */

/** The heads of the tables of efforts and laps. A head does not wrap: keep it short. */
export const shownTableWords = catalog({
  en: {
    duration: 'Duration',
    power: 'Power',
    distance: 'Distance',
    time: 'Time',
    day: 'Day',
  },
  pt: {
    duration: 'Duração',
    power: 'Potência',
    distance: 'Distância',
    time: 'Tempo',
    day: 'Dia',
  },
  es: {
    duration: 'Duración',
    power: 'Potencia',
    distance: 'Distancia',
    time: 'Tiempo',
    day: 'Día',
  },
})

type Mark = (text: string) => ReactNode

export const ridesShowWords = catalog({
  en: {
    /** The server names it so in its sentences: a test holds the two together. */
    heading: 'What your rides show',
    /** The same inside a sentence that leads to the block. */
    headingInLine: 'what your rides show',
    noEstimate: (first: string, last: string) =>
      `No ride with trainer power between ${formatDay(first)} and ${formatDay(last)} reaches 20 minutes, so there is no estimate.`,
    /** Where the estimate from shorter efforts stands below. */
    noneFromTwentyMinutes: (first: string, last: string) =>
      `No ride with trainer power between ${formatDay(first)} and ${formatDay(last)} reaches 20 minutes, so there is no estimate from the best 20 minutes.`,
    /** Rides still waiting for their numbers, with no estimate and with one. Never of none. */
    waitingForOne: (count: number) =>
      plural(count, {
        one: `${count} ride of these days still waits for its numbers, and may bring one.`,
        other: `${count} rides of these days still wait for their numbers, and may bring one.`,
      }),
    waitingToRaise: (count: number) =>
      plural(count, {
        one: `${count} ride of these days still waits for its numbers, and may raise it.`,
        other: `${count} rides of these days still wait for their numbers, and may raise it.`,
      }),

    /** `name` is null for a ride without one; the link leads to the ride. */
    best: (watts: number, day: string, name: string | null, link: Mark) => (
      <>
        Best 20 minutes: {formatWatts(watts)} on {formatDay(day)}, in{' '}
        {link(name ?? 'that ride')}.
      </>
    ),
    shareOfBest: (share: number, value: number, strong: Mark) => (
      <>
        {formatShare(share)} of it: {strong(formatWatts(value))}.
      </>
    ),
    from: (count: number, first: string, last: string) =>
      plural(count, {
        one: `From ${count} ride between ${formatDay(first)} and ${formatDay(last)}.`,
        other: `From ${count} rides between ${formatDay(first)} and ${formatDay(last)}.`,
      }),

    tooFewToCheck:
      'There are too few efforts from 3 to 15 minutes to check it against.',
    /** One of the two after it says whether that supports the estimate. */
    crossCheck: (criticalPower: number, difference: number) =>
      `Efforts from 3 to 15 minutes give a critical power of ${formatWatts(criticalPower)}, ${formatShareChange(difference)} against the estimate.`,
    supports: (tolerance: number) =>
      `That supports it: it may be higher, or up to ${formatShare(tolerance)} lower.`,
    doesNotSupport: (tolerance: number) =>
      `That is more than ${formatShare(tolerance)} lower, so they do not support it.`,
    behindTheCheck: 'The efforts behind the cross-check',
    behindShorter: 'The efforts behind the estimate from shorter efforts',
    /** The caption of both tables. */
    bestPower: 'Best power from 3 to 15 minutes',

    shorter: (
      value: number,
      share: number,
      criticalPower: number,
      strong: Mark,
    ) => (
      <>
        From shorter efforts: {strong(formatWatts(value))}, {formatShare(share)}{' '}
        of their critical power of {formatWatts(criticalPower)}.
      </>
    ),
    /** The name of its button for a screen reader; `which` is of `thresholdOnButtonWords`. */
    useShorter: (which: string) =>
      `Use the estimate from shorter efforts as ${which}`,
    /** Of the estimate the verdict does not rest on. */
    standing: (difference: number, held: number, margin: number) =>
      `It is ${formatShareChange(difference)} against your FTP of ${formatWatts(held)}. Within ${formatShare(margin)} either way, an estimate is in line with it.`,
  },
  pt: {
    heading: 'O que os pedais mostram',
    headingInLine: 'o que os pedais mostram',
    noEstimate: (first, last) =>
      `Nenhum pedal com potência do rolo entre ${formatDay(first)} e ${formatDay(last)} chega a 20 minutos, por isso não há estimativa.`,
    noneFromTwentyMinutes: (first, last) =>
      `Nenhum pedal com potência do rolo entre ${formatDay(first)} e ${formatDay(last)} chega a 20 minutos, por isso não há estimativa a partir dos melhores 20 minutos.`,
    waitingForOne: (count) =>
      plural(count, {
        one: `${count} pedal destes dias ainda aguarda o cálculo dos números e pode trazer uma estimativa.`,
        other: `${count} pedais destes dias ainda aguardam o cálculo dos números e podem trazer uma estimativa.`,
      }),
    waitingToRaise: (count) =>
      plural(count, {
        one: `${count} pedal destes dias ainda aguarda o cálculo dos números e pode aumentar a estimativa.`,
        other: `${count} pedais destes dias ainda aguardam o cálculo dos números e podem aumentar a estimativa.`,
      }),

    best: (watts, day, name, link) => (
      <>
        Melhores 20 minutos: {formatWatts(watts)} em {formatDay(day)},{' '}
        {name === null ? link('nesse pedal') : <>no pedal {link(name)}</>}.
      </>
    ),
    shareOfBest: (share, value, strong) => (
      <>
        {formatShare(share)} dessa potência: {strong(formatWatts(value))}.
      </>
    ),
    from: (count, first, last) =>
      plural(count, {
        one: `A partir de ${count} pedal entre ${formatDay(first)} e ${formatDay(last)}.`,
        other: `A partir de ${count} pedais entre ${formatDay(first)} e ${formatDay(last)}.`,
      }),

    tooFewToCheck:
      'Não há esforços de 3 a 15 minutos suficientes para verificar a estimativa.',
    crossCheck: (criticalPower, difference) =>
      `Os esforços de 3 a 15 minutos dão uma potência crítica de ${formatWatts(criticalPower)}, com diferença de ${formatShareChange(difference)} em relação à estimativa.`,
    supports: (tolerance) =>
      `Isso sustenta a estimativa: essa potência pode ser maior, ou até ${formatShare(tolerance)} menor.`,
    doesNotSupport: (tolerance) =>
      `Essa potência é mais de ${formatShare(tolerance)} menor, por isso os esforços não sustentam a estimativa.`,
    behindTheCheck: 'Os esforços em que a verificação se baseia',
    behindShorter:
      'Os esforços em que se baseia a estimativa a partir de esforços mais curtos',
    bestPower: 'Melhor potência de 3 a 15 minutos',

    shorter: (value, share, criticalPower, strong) => (
      <>
        A partir de esforços mais curtos: {strong(formatWatts(value))},{' '}
        {formatShare(share)} da potência crítica deles, de{' '}
        {formatWatts(criticalPower)}.
      </>
    ),
    useShorter: (which) =>
      `Usar a estimativa a partir de esforços mais curtos como ${which}`,
    standing: (difference, held, margin) =>
      `A diferença desta estimativa em relação ao seu FTP de ${formatWatts(held)} é de ${formatShareChange(difference)}. Até ${formatShare(margin)} para mais ou para menos, uma estimativa condiz com ele.`,
  },
  es: {
    heading: 'Lo que muestran las salidas en bici',
    headingInLine: 'lo que muestran las salidas en bici',
    // On the trainer it is "sesión en bici"; "salida" is of any ride.
    noEstimate: (first, last) =>
      `Ninguna sesión en bici con potencia del rodillo entre el ${formatDay(first)} y el ${formatDay(last)} llega a 20 minutos, por eso no hay ninguna estimación.`,
    noneFromTwentyMinutes: (first, last) =>
      `Ninguna sesión en bici con potencia del rodillo entre el ${formatDay(first)} y el ${formatDay(last)} llega a 20 minutos, por eso no hay ninguna estimación a partir de los mejores 20 minutos.`,
    waitingForOne: (count) =>
      plural(count, {
        one: `${count} salida en bici de estos días aún espera el cálculo de sus números y puede traer una estimación.`,
        other: `${count} salidas en bici de estos días aún esperan el cálculo de sus números y pueden traer una estimación.`,
      }),
    waitingToRaise: (count) =>
      plural(count, {
        one: `${count} salida en bici de estos días aún espera el cálculo de sus números y puede aumentar la estimación.`,
        other: `${count} salidas en bici de estos días aún esperan el cálculo de sus números y pueden aumentar la estimación.`,
      }),

    best: (watts, day, name, link) => (
      <>
        Mejores 20 minutos: {formatWatts(watts)} el {formatDay(day)}, en{' '}
        {name === null ? (
          link('esa salida en bici')
        ) : (
          <>la salida en bici {link(name)}</>
        )}
        .
      </>
    ),
    shareOfBest: (share, value, strong) => (
      <>
        El {formatShare(share)} de esa potencia: {strong(formatWatts(value))}.
      </>
    ),
    from: (count, first, last) =>
      plural(count, {
        one: `A partir de ${count} salida en bici entre el ${formatDay(first)} y el ${formatDay(last)}.`,
        other: `A partir de ${count} salidas en bici entre el ${formatDay(first)} y el ${formatDay(last)}.`,
      }),

    tooFewToCheck:
      'No hay suficientes esfuerzos de 3 a 15 minutos para comprobar la estimación.',
    crossCheck: (criticalPower, difference) =>
      `Los esfuerzos de 3 a 15 minutos dan una potencia crítica de ${formatWatts(criticalPower)}, con una diferencia de ${formatShareChange(difference)} respecto a la estimación.`,
    supports: (tolerance) =>
      `Eso respalda la estimación: esa potencia puede ser mayor, o hasta un ${formatShare(tolerance)} menor.`,
    doesNotSupport: (tolerance) =>
      `Esa potencia es más de un ${formatShare(tolerance)} menor, por eso los esfuerzos no respaldan la estimación.`,
    behindTheCheck: 'Los esfuerzos en los que se basa la comprobación',
    behindShorter:
      'Los esfuerzos en los que se basa la estimación a partir de esfuerzos más cortos',
    bestPower: 'Mejor potencia de 3 a 15 minutos',

    shorter: (value, share, criticalPower, strong) => (
      <>
        A partir de esfuerzos más cortos: {strong(formatWatts(value))}, el{' '}
        {formatShare(share)} de su potencia crítica, de{' '}
        {formatWatts(criticalPower)}.
      </>
    ),
    useShorter: (which) =>
      `Usar la estimación a partir de esfuerzos más cortos como ${which}`,
    standing: (difference, held, margin) =>
      `La diferencia de esta estimación respecto a tu FTP de ${formatWatts(held)} es de ${formatShareChange(difference)}. Hasta un ${formatShare(margin)} por encima o por debajo, una estimación concuerda con él.`,
  },
})

/** What the estimate a verdict rests on makes of the FTP in force, by the verdict's code. */
export const rideVerdictWords = catalog({
  en: {
    candidate:
      'No FTP is set yet. Your rides show at least this much, so it can be your first FTP.',
    in_line: (held: number, margin: number) =>
      `It is in line with your FTP of ${formatWatts(held)}: within ${formatShare(margin)}.`,
    proposed: (held: number, difference: number) =>
      `It is ${formatShareChange(difference)} against your FTP of ${formatWatts(held)}: a new FTP is proposed.`,
    unsupported: (held: number, difference: number) =>
      `It is ${formatShareChange(difference)} against your FTP of ${formatWatts(held)}, but it is not proposed: the shorter efforts do not support it.`,
    below: (held: number, difference: number) =>
      `It is ${formatShareChange(difference)} against your FTP of ${formatWatts(held)}. It is not proposed: a best effort shows what you rode, not what you could have.`,
  },
  pt: {
    candidate:
      'Ainda não há nenhum FTP definido. Os pedais mostram pelo menos este valor, por isso ele pode ser seu primeiro FTP.',
    in_line: (held, margin) =>
      `Esta estimativa condiz com seu FTP de ${formatWatts(held)}: a diferença não passa de ${formatShare(margin)}.`,
    proposed: (held, difference) =>
      `A diferença desta estimativa em relação ao seu FTP de ${formatWatts(held)} é de ${formatShareChange(difference)}: um novo FTP é proposto.`,
    unsupported: (held, difference) =>
      `A diferença desta estimativa em relação ao seu FTP de ${formatWatts(held)} é de ${formatShareChange(difference)}, mas a estimativa não é proposta: os esforços mais curtos não a sustentam.`,
    below: (held, difference) =>
      `A diferença desta estimativa em relação ao seu FTP de ${formatWatts(held)} é de ${formatShareChange(difference)}. A estimativa não é proposta: o melhor esforço mostra o que você pedalou, não o que poderia ter pedalado.`,
  },
  es: {
    candidate:
      'Aún no hay ningún FTP definido. Las salidas en bici muestran al menos este valor, por eso puede ser tu primer FTP.',
    in_line: (held, margin) =>
      `Esta estimación concuerda con tu FTP de ${formatWatts(held)}: la diferencia no pasa del ${formatShare(margin)}.`,
    proposed: (held, difference) =>
      `La diferencia de esta estimación respecto a tu FTP de ${formatWatts(held)} es de ${formatShareChange(difference)}: se propone un nuevo FTP.`,
    unsupported: (held, difference) =>
      `La diferencia de esta estimación respecto a tu FTP de ${formatWatts(held)} es de ${formatShareChange(difference)}, pero la estimación no se propone: los esfuerzos más cortos no la respaldan.`,
    below: (held, difference) =>
      `La diferencia de esta estimación respecto a tu FTP de ${formatWatts(held)} es de ${formatShareChange(difference)}. La estimación no se propone: el mejor esfuerzo muestra lo que pedaleaste, no lo que podrías haber pedaleado.`,
  },
})
