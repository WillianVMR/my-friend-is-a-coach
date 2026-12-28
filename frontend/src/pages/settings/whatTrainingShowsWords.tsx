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
      `Nenhum pedal com potência medida no rolo entre ${formatDay(first)} e ${formatDay(last)} chega a 20 minutos, por isso não há estimativa.`,
    noneFromTwentyMinutes: (first, last) =>
      `Nenhum pedal com potência medida no rolo entre ${formatDay(first)} e ${formatDay(last)} chega a 20 minutos, por isso não há estimativa a partir dos melhores 20 minutos.`,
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
      `A diferença desta estimativa em relação ao seu FTP de ${formatWatts(held)} é de ${formatShareChange(difference)}. Uma estimativa condiz com o FTP quando a diferença é de até ${formatShare(margin)}, para mais ou para menos.`,
  },
  es: {
    // The estimates read trainer rides alone, and on the trainer it is
    // "sesión en bici"; "salida en bici" is of any ride.
    heading: 'Lo que muestran las sesiones en bici',
    headingInLine: 'lo que muestran las sesiones en bici',
    noEstimate: (first, last) =>
      `Ninguna sesión en bici con potencia medida en el rodillo entre el ${formatDay(first)} y el ${formatDay(last)} llega a 20 minutos, por eso no hay ninguna estimación.`,
    noneFromTwentyMinutes: (first, last) =>
      `Ninguna sesión en bici con potencia medida en el rodillo entre el ${formatDay(first)} y el ${formatDay(last)} llega a 20 minutos, por eso no hay ninguna estimación a partir de los mejores 20 minutos.`,
    waitingForOne: (count) =>
      plural(count, {
        one: `${count} sesión en bici de estos días aún espera el cálculo de sus números y puede traer una estimación.`,
        other: `${count} sesiones en bici de estos días aún esperan el cálculo de sus números y pueden traer una estimación.`,
      }),
    waitingToRaise: (count) =>
      plural(count, {
        one: `${count} sesión en bici de estos días aún espera el cálculo de sus números y puede aumentar la estimación.`,
        other: `${count} sesiones en bici de estos días aún esperan el cálculo de sus números y pueden aumentar la estimación.`,
      }),

    best: (watts, day, name, link) => (
      <>
        Mejores 20 minutos: {formatWatts(watts)} el {formatDay(day)}, en{' '}
        {name === null ? (
          link('esa sesión en bici')
        ) : (
          <>la sesión en bici {link(name)}</>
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
        one: `A partir de ${count} sesión en bici entre el ${formatDay(first)} y el ${formatDay(last)}.`,
        other: `A partir de ${count} sesiones en bici entre el ${formatDay(first)} y el ${formatDay(last)}.`,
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
      `La diferencia de esta estimación respecto a tu FTP de ${formatWatts(held)} es de ${formatShareChange(difference)}. Una estimación concuerda con el FTP cuando la diferencia es de hasta un ${formatShare(margin)}, por encima o por debajo.`,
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
      'Aún no hay ningún FTP definido. Las sesiones en bici muestran al menos este valor, por eso puede ser tu primer FTP.',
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

export const runsShowWords = catalog({
  en: {
    heading: 'What your runs show',
    /** With no pace. The count may be 0. */
    read: (count: number, first: string, last: string) =>
      plural(count, {
        one: `Between ${formatDay(first)} and ${formatDay(last)}, ${count} outdoor run was read.`,
        other: `Between ${formatDay(first)} and ${formatDay(last)}, ${count} outdoor runs were read.`,
      }),
    /** Runs still waiting for their numbers, with no pace and with one. Never of none. */
    waitingForOne: (count: number) =>
      plural(count, {
        one: `${count} run of these days still waits for its numbers, and may bring one.`,
        other: `${count} runs of these days still wait for their numbers, and may bring one.`,
      }),
    waitingToChange: (count: number) =>
      plural(count, {
        one: `${count} run of these days still waits for its numbers, and may change it.`,
        other: `${count} runs of these days still wait for their numbers, and may change it.`,
      }),
    pointTo: (
      count: number,
      first: string,
      last: string,
      pace: string,
      strong: Mark,
    ) =>
      plural(count, {
        one: (
          <>
            Your best efforts on {count} outdoor run between {formatDay(first)}{' '}
            and {formatDay(last)}, hills corrected, point to a threshold pace of{' '}
            {strong(pace)}.
          </>
        ),
        other: (
          <>
            Your best efforts on {count} outdoor runs between {formatDay(first)}{' '}
            and {formatDay(last)}, hills corrected, point to a threshold pace of{' '}
            {strong(pace)}.
          </>
        ),
      }),
    behindIt: 'The best efforts behind it',
    furthest: 'Your furthest distance from 3 to 30 minutes, hills corrected',
  },
  pt: {
    heading: 'O que as corridas mostram',
    // The count stands last, so that 0 meets no singular.
    read: (count, first, last) =>
      `Entre ${formatDay(first)} e ${formatDay(last)}, corridas ao ar livre analisadas: ${count}.`,
    waitingForOne: (count) =>
      plural(count, {
        one: `${count} corrida destes dias ainda aguarda o cálculo dos números e pode trazer um ritmo.`,
        other: `${count} corridas destes dias ainda aguardam o cálculo dos números e podem trazer um ritmo.`,
      }),
    waitingToChange: (count) =>
      plural(count, {
        one: `${count} corrida destes dias ainda aguarda o cálculo dos números e pode alterar o ritmo.`,
        other: `${count} corridas destes dias ainda aguardam o cálculo dos números e podem alterar o ritmo.`,
      }),
    pointTo: (count, first, last, pace, strong) =>
      plural(count, {
        one: (
          <>
            Seus melhores esforços em {count} corrida ao ar livre entre{' '}
            {formatDay(first)} e {formatDay(last)}, com as subidas e descidas
            corrigidas, indicam um ritmo de limiar de {strong(pace)}.
          </>
        ),
        other: (
          <>
            Seus melhores esforços em {count} corridas ao ar livre entre{' '}
            {formatDay(first)} e {formatDay(last)}, com as subidas e descidas
            corrigidas, indicam um ritmo de limiar de {strong(pace)}.
          </>
        ),
      }),
    behindIt: 'Os melhores esforços em que isso se baseia',
    furthest:
      'Sua maior distância em cada duração, de 3 a 30 minutos, com as subidas e descidas corrigidas',
  },
  es: {
    heading: 'Lo que muestran las sesiones de carrera',
    read: (count, first, last) =>
      `Entre el ${formatDay(first)} y el ${formatDay(last)}, sesiones de carrera al aire libre analizadas: ${count}.`,
    waitingForOne: (count) =>
      plural(count, {
        one: `${count} sesión de carrera de estos días aún espera el cálculo de sus números y puede traer un ritmo.`,
        other: `${count} sesiones de carrera de estos días aún esperan el cálculo de sus números y pueden traer un ritmo.`,
      }),
    waitingToChange: (count) =>
      plural(count, {
        one: `${count} sesión de carrera de estos días aún espera el cálculo de sus números y puede modificar el ritmo.`,
        other: `${count} sesiones de carrera de estos días aún esperan el cálculo de sus números y pueden modificar el ritmo.`,
      }),
    pointTo: (count, first, last, pace, strong) =>
      plural(count, {
        one: (
          <>
            Tus mejores esfuerzos en {count} sesión de carrera al aire libre
            entre el {formatDay(first)} y el {formatDay(last)}, con las subidas
            y bajadas corregidas, indican un ritmo umbral de {strong(pace)}.
          </>
        ),
        other: (
          <>
            Tus mejores esfuerzos en {count} sesiones de carrera al aire libre
            entre el {formatDay(first)} y el {formatDay(last)}, con las subidas
            y bajadas corregidas, indican un ritmo umbral de {strong(pace)}.
          </>
        ),
      }),
    behindIt: 'Los mejores esfuerzos en los que se basa esto',
    furthest:
      'Tu mayor distancia en cada duración, de 3 a 30 minutos, con las subidas y bajadas corregidas',
  },
})

/** What the pace makes of the one in force, by the verdict's code. A pace is already written. */
export const runVerdictWords = catalog({
  en: {
    candidate: 'No threshold pace is set yet. This one can be your first.',
    in_line: (held: string, margin: number) =>
      `It is in line with your threshold pace of ${held}: within ${formatShare(margin)}. There is nothing to take.`,
    faster: (held: string, difference: number) =>
      `It is faster than your threshold pace of ${held}: ${formatShareChange(difference)} in time per kilometre. A new threshold pace is proposed.`,
    slower: (held: string, difference: number) =>
      `It is slower than your threshold pace of ${held}: ${formatShareChange(difference)} in time per kilometre. It is not proposed: a best effort shows what you ran, not what you could have.`,
  },
  pt: {
    candidate:
      'Ainda não há nenhum ritmo de limiar definido. Este pode ser seu primeiro ritmo de limiar.',
    in_line: (held, margin) =>
      `Este ritmo condiz com seu ritmo de limiar de ${held}: a diferença não passa de ${formatShare(margin)}. Não há nada para adotar.`,
    faster: (held, difference) =>
      `Este ritmo é mais rápido que seu ritmo de limiar de ${held}: ${formatShareChange(difference)} no tempo por quilômetro. Um novo ritmo de limiar é proposto.`,
    slower: (held, difference) =>
      `Este ritmo é mais lento que seu ritmo de limiar de ${held}: ${formatShareChange(difference)} no tempo por quilômetro. Ele não é proposto: o melhor esforço mostra o que você correu, não o que poderia ter corrido.`,
  },
  es: {
    candidate:
      'Aún no hay ningún ritmo umbral definido. Este puede ser tu primer ritmo umbral.',
    in_line: (held, margin) =>
      `Este ritmo concuerda con tu ritmo umbral de ${held}: la diferencia no pasa del ${formatShare(margin)}. No hay nada que adoptar.`,
    faster: (held, difference) =>
      `Este ritmo es más rápido que tu ritmo umbral de ${held}: ${formatShareChange(difference)} en el tiempo por kilómetro. Se propone un nuevo ritmo umbral.`,
    slower: (held, difference) =>
      `Este ritmo es más lento que tu ritmo umbral de ${held}: ${formatShareChange(difference)} en el tiempo por kilómetro. No se propone: el mejor esfuerzo muestra lo que corriste, no lo que podrías haber corrido.`,
  },
})

export const swimsShowWords = catalog({
  en: {
    heading: 'What your swims show',
    /** With no CSS. The count may be 0. */
    read: (count: number, first: string, last: string) =>
      plural(count, {
        one: `Between ${formatDay(first)} and ${formatDay(last)}, ${count} pool swim was read.`,
        other: `Between ${formatDay(first)} and ${formatDay(last)}, ${count} pool swims were read.`,
      }),
    /** Pool swims still waiting for their laps, with no CSS and with one. Never of none. */
    waitingForOne: (count: number) =>
      plural(count, {
        one: `${count} pool swim of these days still waits for its laps, and may bring one.`,
        other: `${count} pool swims of these days still wait for their laps, and may bring one.`,
      }),
    waitingToChange: (count: number) =>
      plural(count, {
        one: `${count} pool swim of these days still waits for its laps, and may change it.`,
        other: `${count} pool swims of these days still wait for their laps, and may change it.`,
      }),
    pointTo: (
      count: number,
      first: string,
      last: string,
      css: string,
      strong: Mark,
    ) =>
      plural(count, {
        one: (
          <>
            The fastest 400 m and the fastest 200 m laps of your {count} pool
            swim between {formatDay(first)} and {formatDay(last)} point to a CSS
            of {strong(css)}.
          </>
        ),
        other: (
          <>
            The fastest 400 m and the fastest 200 m laps of your {count} pool
            swims between {formatDay(first)} and {formatDay(last)} point to a
            CSS of {strong(css)}.
          </>
        ),
      }),
    behindIt: 'The laps behind it',
    fastest: 'Your fastest 400 m and 200 m laps in the pool',
  },
  pt: {
    heading: 'O que os treinos de natação mostram',
    // The count stands last, so that 0 meets no singular.
    read: (count, first, last) =>
      `Entre ${formatDay(first)} e ${formatDay(last)}, treinos de natação na piscina analisados: ${count}.`,
    waitingForOne: (count) =>
      plural(count, {
        one: `${count} treino de natação na piscina destes dias ainda aguarda as voltas e pode trazer um CSS.`,
        other: `${count} treinos de natação na piscina destes dias ainda aguardam as voltas e podem trazer um CSS.`,
      }),
    waitingToChange: (count) =>
      plural(count, {
        one: `${count} treino de natação na piscina destes dias ainda aguarda as voltas e pode alterar o CSS.`,
        other: `${count} treinos de natação na piscina destes dias ainda aguardam as voltas e podem alterar o CSS.`,
      }),
    pointTo: (count, first, last, css, strong) =>
      plural(count, {
        // "Your 1 session" is not said: the only one is.
        one: (
          <>
            As voltas mais rápidas de 400 m e 200 m do seu único treino de
            natação na piscina entre {formatDay(first)} e {formatDay(last)}{' '}
            indicam um CSS de {strong(css)}.
          </>
        ),
        other: (
          <>
            As voltas mais rápidas de 400 m e 200 m dos seus {count} treinos de
            natação na piscina entre {formatDay(first)} e {formatDay(last)}{' '}
            indicam um CSS de {strong(css)}.
          </>
        ),
      }),
    behindIt: 'As voltas em que isso se baseia',
    fastest: 'Suas voltas mais rápidas de 400 m e 200 m na piscina',
  },
  es: {
    heading: 'Lo que muestran las sesiones de natación',
    read: (count, first, last) =>
      `Entre el ${formatDay(first)} y el ${formatDay(last)}, sesiones de natación en piscina analizadas: ${count}.`,
    waitingForOne: (count) =>
      plural(count, {
        one: `${count} sesión de natación en piscina de estos días aún espera sus vueltas y puede traer un CSS.`,
        other: `${count} sesiones de natación en piscina de estos días aún esperan sus vueltas y pueden traer un CSS.`,
      }),
    waitingToChange: (count) =>
      plural(count, {
        one: `${count} sesión de natación en piscina de estos días aún espera sus vueltas y puede modificar el CSS.`,
        other: `${count} sesiones de natación en piscina de estos días aún esperan sus vueltas y pueden modificar el CSS.`,
      }),
    pointTo: (count, first, last, css, strong) =>
      plural(count, {
        one: (
          <>
            Las vueltas más rápidas de 400 m y 200 m de tu única sesión de
            natación en piscina entre el {formatDay(first)} y el{' '}
            {formatDay(last)} indican un CSS de {strong(css)}.
          </>
        ),
        other: (
          <>
            Las vueltas más rápidas de 400 m y 200 m de tus {count} sesiones de
            natación en piscina entre el {formatDay(first)} y el{' '}
            {formatDay(last)} indican un CSS de {strong(css)}.
          </>
        ),
      }),
    behindIt: 'Las vueltas en las que se basa esto',
    fastest: 'Tus vueltas más rápidas de 400 m y 200 m en piscina',
  },
})

/** What the CSS makes of the one in force, by the verdict's code. A CSS is already written. */
export const swimVerdictWords = catalog({
  en: {
    candidate: 'No CSS is set yet. This one can be your first.',
    in_line: (held: string, margin: number) =>
      `It is in line with your CSS of ${held}: within ${formatShare(margin)}. There is nothing to take.`,
    faster: (held: string, difference: number) =>
      `It is faster than your CSS of ${held}: ${formatShareChange(difference)} in time per 100 m. A new CSS is proposed.`,
    slower: (held: string, difference: number) =>
      `It is slower than your CSS of ${held}: ${formatShareChange(difference)} in time per 100 m. It is not proposed: a lap in training shows what you swam, not what you could have.`,
  },
  pt: {
    candidate:
      'Ainda não há nenhum CSS definido. Este pode ser seu primeiro CSS.',
    in_line: (held, margin) =>
      `Este CSS condiz com seu CSS de ${held}: a diferença não passa de ${formatShare(margin)}. Não há nada para adotar.`,
    faster: (held, difference) =>
      `Este CSS é mais rápido que seu CSS de ${held}: ${formatShareChange(difference)} no tempo por 100 m. Um novo CSS é proposto.`,
    slower: (held, difference) =>
      `Este CSS é mais lento que seu CSS de ${held}: ${formatShareChange(difference)} no tempo por 100 m. Ele não é proposto: uma volta em um treino mostra o que você nadou, não o que poderia ter nadado.`,
  },
  es: {
    candidate: 'Aún no hay ningún CSS definido. Este puede ser tu primer CSS.',
    in_line: (held, margin) =>
      `Este CSS concuerda con tu CSS de ${held}: la diferencia no pasa del ${formatShare(margin)}. No hay nada que adoptar.`,
    faster: (held, difference) =>
      `Este CSS es más rápido que tu CSS de ${held}: ${formatShareChange(difference)} en el tiempo por 100 m. Se propone un nuevo CSS.`,
    slower: (held, difference) =>
      `Este CSS es más lento que tu CSS de ${held}: ${formatShareChange(difference)} en el tiempo por 100 m. No se propone: una vuelta en un entrenamiento muestra lo que nadaste, no lo que podrías haber nadado.`,
  },
})
