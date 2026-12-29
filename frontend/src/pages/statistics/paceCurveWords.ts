import { formatDay, formatDuration, formatMetres } from '../../format'
import { catalog } from '../../words/catalog'
import { plural } from '../../words/intl'

/**
 * The Pace curve section. Why there is no critical speed is the server's
 * sentence and has no entry here. Every number is the server's.
 */
export const paceCurveWords = catalog({
  en: {
    heading: 'Pace curve',
    noneYet:
      'No outdoor run of 3 minutes or more with an altitude profile yet.',
    /** Under `noneYet`. Never of none. */
    waitingForFirst: (count: number) =>
      plural(count, {
        one: `${count} run of the last 90 days still waits for its numbers, and may bring one.`,
        other: `${count} runs of the last 90 days still wait for their numbers, and may bring one.`,
      }),
    /** Before the choice between the two forms. */
    pace: 'Pace',
    hillCorrected: 'Hill-corrected',
    asRecorded: 'As recorded',
    ledeHillCorrected:
      'The fastest pace you held for each length of time, from your outdoor runs: what the same effort would have given on the flat.',
    ledeAsRecorded:
      'The fastest pace you held for each length of time, from your outdoor runs, with the hills left in.',
    last_90_days: 'Last 90 days',
    previous_90_days: 'The 90 days before',
    all_time: 'All time',
    /** A period with no run that long. */
    noRun: 'No run this long',
    durationShown: (seconds: number) =>
      `Duration shown: ${formatDuration(seconds)}`,
    durationShownInChart: 'Duration shown in the pace chart',
    bestPace: 'Best pace',
    setOn: 'Set on',
    runs: (today: string, last: number, before: number, all: number) =>
      `The last 90 days end on ${formatDay(today)}. Outdoor runs with an altitude profile: ${last} in the last 90 days, ${before} in the 90 before, ${all} in all.`,
    /**
     * `from` and `to` are the shortest and the longest effort fitted, in
     * seconds. The pace is already written.
     */
    reading: (from: number, to: number, pace: string, metres: number) =>
      `The curve fitted to your best efforts from ${formatDuration(from)} to ${formatDuration(to)} in the last 90 days, hill-corrected, gives a critical speed of ${pace}, with ${formatMetres(metres)} above it.`,
    notAThreshold:
      'Critical speed is a reading of your best efforts, not a threshold, and it changes no plan.',
    caption: 'Best pace by duration',
    duration: 'Duration',
  },
  pt: {
    heading: 'Curva de ritmo',
    noneYet:
      'Ainda não há nenhuma corrida ao ar livre de 3 minutos ou mais com perfil de altitude.',
    waitingForFirst: (count) =>
      plural(count, {
        one: `${count} corrida dos últimos 90 dias ainda aguarda o cálculo dos números e pode trazer um ritmo.`,
        other: `${count} corridas dos últimos 90 dias ainda aguardam o cálculo dos números e podem trazer um ritmo.`,
      }),
    pace: 'Ritmo',
    hillCorrected: 'Ajustado à inclinação',
    asRecorded: 'Como registrado',
    ledeHillCorrected:
      'O ritmo mais rápido que você manteve em cada duração nas corridas ao ar livre: o que o mesmo esforço teria dado no plano.',
    ledeAsRecorded:
      'O ritmo mais rápido que você manteve em cada duração nas corridas ao ar livre, sem corrigir as subidas e descidas.',
    last_90_days: 'Últimos 90 dias',
    previous_90_days: '90 dias anteriores',
    all_time: 'Todo o histórico',
    noRun: 'Nenhuma tão longa',
    durationShown: (seconds) => `Duração mostrada: ${formatDuration(seconds)}`,
    durationShownInChart: 'Duração mostrada no gráfico de ritmo',
    bestPace: 'Melhor ritmo',
    setOn: 'Dia',
    runs: (today, last, before, all) =>
      `Os últimos 90 dias terminam em ${formatDay(today)}. Corridas ao ar livre com perfil de altitude: ${last} nos últimos 90 dias, ${before} nos 90 anteriores, ${all} no total.`,
    reading: (from, to, pace, metres) =>
      `A curva ajustada aos seus melhores esforços de ${formatDuration(from)} a ${formatDuration(to)} nos últimos 90 dias, com as subidas e descidas corrigidas, dá uma velocidade crítica de ${pace}, com ${formatMetres(metres)} acima dela.`,
    notAThreshold:
      'A velocidade crítica é uma leitura dos seus melhores esforços, não um limiar, e não altera nenhum plano.',
    caption: 'Melhor ritmo por duração',
    duration: 'Duração',
  },
  es: {
    heading: 'Curva de ritmo',
    noneYet:
      'Aún no hay ninguna sesión de carrera al aire libre de 3 minutos o más con perfil de altitud.',
    waitingForFirst: (count) =>
      plural(count, {
        one: `${count} sesión de carrera de los últimos 90 días aún espera el cálculo de sus números y puede traer un ritmo.`,
        other: `${count} sesiones de carrera de los últimos 90 días aún esperan el cálculo de sus números y pueden traer un ritmo.`,
      }),
    pace: 'Ritmo',
    hillCorrected: 'Ajustado a la pendiente',
    asRecorded: 'Como se registró',
    ledeHillCorrected:
      'El ritmo más rápido que mantuviste en cada duración en las sesiones de carrera al aire libre: el que habría dado el mismo esfuerzo en llano.',
    ledeAsRecorded:
      'El ritmo más rápido que mantuviste en cada duración en las sesiones de carrera al aire libre, sin corregir las subidas y bajadas.',
    last_90_days: 'Últimos 90 días',
    previous_90_days: '90 días anteriores',
    all_time: 'Todo el historial',
    noRun: 'Ninguna tan larga',
    durationShown: (seconds) => `Duración mostrada: ${formatDuration(seconds)}`,
    durationShownInChart: 'Duración mostrada en el gráfico de ritmo',
    bestPace: 'Mejor ritmo',
    setOn: 'Día',
    runs: (today, last, before, all) =>
      `Los últimos 90 días terminan el ${formatDay(today)}. Sesiones de carrera al aire libre con perfil de altitud: ${last} en los últimos 90 días, ${before} en los 90 anteriores, ${all} en total.`,
    reading: (from, to, pace, metres) =>
      `La curva ajustada a tus mejores esfuerzos de ${formatDuration(from)} a ${formatDuration(to)} en los últimos 90 días, con las subidas y bajadas corregidas, da una velocidad crítica de ${pace}, con ${formatMetres(metres)} por encima de ella.`,
    notAThreshold:
      'La velocidad crítica es una lectura de tus mejores esfuerzos, no un umbral, y no modifica ningún plan.',
    caption: 'Mejor ritmo por duración',
    duration: 'Duración',
  },
})
