import type { LeftOutReason } from '../../api/types'
import { catalog } from '../../words/catalog'
import { plural } from '../../words/intl'

/** One of the two places where the zones meet by power and pace, already written. */
interface PowerAndPaceLine {
  ftp: string
  speed: string
  /** From the CSS, per 100 m. */
  seconds: string
}

/**
 * The Intensity section: the time of each week in the three zones. The zones' names are
 * the Calendar's (`intensityWords.ts`) and the sports' are Volume's. Days, times and
 * shares come already formatted.
 */
export const distributionWords = catalog({
  en: {
    heading: 'Intensity',
    /** Before the choice between the two ways of counting. */
    countedBy: 'Counted by',
    powerAndPace: 'Power and pace',
    heartRate: 'Heart rate',
    sport: 'Sport',
    allSports: 'All',
    /** A week together with the three before it, by its last day. */
    fourWeeksTo: (day: string) => `Four weeks to ${day}`,
    /** What is shown and how it is counted; the ways are joined into one list. */
    shownBy: (weeks: string, ways: string) => `${weeks}: ${ways}`,
    shownByHeartRate: (weeks: string) => `${weeks}: by heart rate`,
    done: 'Done',
    aim: 'Aim',
    range: 'Range',
    timeCounted: 'Time counted',
    timeCountedIs: (time: string) => `Time counted: ${time}`,
    nothingThisWeek: 'Nothing counted this way this week.',
    nothingInFourWeeks: 'Nothing counted this way in these four weeks.',
    nothingInPeriod: 'Nothing was counted this way in this period.',
    noSportInPeriod: 'No ride, run or swim in this period.',
    thin: 'Too little of the time trained was counted this way to rely on these shares, so the bar is drawn fainter.',
    /** Each reason with its activities, joined into one list. */
    leftOut: (reasons: string) => `Not counted this way: ${reasons}.`,
    onIntervals: (count: number, of: number) =>
      `Activities counted on a threshold of Intervals.icu, not your own: ${count} of ${of}.`,
    otherSports: (count: number, time: string) =>
      `Other sports: ${count} ${plural(count, { one: 'activity', other: 'activities' })}, ${time}, in neither view.`,
    /** The seconds stand as the server gives them, 0 included. */
    powerAndPaceLines: (low: PowerAndPaceLine, high: PowerAndPaceLine) =>
      `Low is up to ${low.ftp} of FTP, up to ${low.speed} of threshold speed, or slower than CSS + ${low.seconds} per 100 m. High is above ${high.ftp} of FTP, above ${high.speed} of threshold speed, or faster than CSS + ${high.seconds} per 100 m.`,
    heartRateLines: (low: string, high: string) =>
      `Low is under ${low} of LTHR, and High is from ${high}.`,
    secondBySecond:
      'What was done is counted second by second, a pool swim lap by lap, while a plan counts a whole step by its target, so the two can differ a little in a week done as planned.',
    marks: 'The short lines across a bar show where the aim divides it.',
    fourWeekSum:
      'Each bar is the time of that week and the three before it added up.',
    caption: 'Share of the time in each zone by week',
    notes: 'Notes',
  },
  pt: {
    heading: 'Intensidade',
    countedBy: 'Contado por',
    powerAndPace: 'Potência e ritmo',
    heartRate: 'Frequência cardíaca',
    sport: 'Esporte',
    allSports: 'Todos',
    fourWeeksTo: (day) => `Quatro semanas até ${day}`,
    shownBy: (weeks, ways) => `${weeks}: ${ways}`,
    shownByHeartRate: (weeks) => `${weeks}: por frequência cardíaca`,
    done: 'Feito',
    aim: 'Alvo',
    range: 'Faixa',
    timeCounted: 'Tempo contado',
    timeCountedIs: (time) => `Tempo contado: ${time}`,
    nothingThisWeek: 'Nada foi contado desta forma nesta semana.',
    nothingInFourWeeks: 'Nada foi contado desta forma nestas quatro semanas.',
    nothingInPeriod: 'Nada foi contado desta forma neste período.',
    noSportInPeriod:
      'Nenhuma atividade de bike, corrida ou natação neste período.',
    thin: 'Do tempo treinado, foi contado desta forma muito pouco para confiar nestas proporções, por isso a barra aparece mais clara.',
    leftOut: (reasons) => `Não contado desta forma: ${reasons}.`,
    onIntervals: (count, of) =>
      `Atividades contadas com um limiar do Intervals.icu, não com o seu: ${count} de ${of}.`,
    otherSports: (count, time) =>
      `Outros esportes: ${count} ${plural(count, { one: 'atividade', other: 'atividades' })}, ${time}, em nenhuma das duas visões.`,
    powerAndPaceLines: (low, high) =>
      `Baixa vai até ${low.ftp} do FTP, até ${low.speed} da velocidade de limiar ou, na piscina, em ritmo mais lento que CSS + ${low.seconds} por 100 m. Alta fica acima de ${high.ftp} do FTP, acima de ${high.speed} da velocidade de limiar ou, na piscina, em ritmo mais rápido que CSS + ${high.seconds} por 100 m.`,
    heartRateLines: (low, high) =>
      `Baixa fica abaixo de ${low} do LTHR, e Alta começa em ${high}.`,
    secondBySecond:
      'O que foi feito é contado segundo a segundo, e a natação em piscina volta a volta, enquanto um plano conta uma etapa inteira pelo alvo dela, por isso os dois podem diferir um pouco em uma semana feita como planejado.',
    marks: 'Os traços curtos sobre uma barra mostram onde o alvo a divide.',
    fourWeekSum: 'Cada barra soma o tempo dessa semana e das três anteriores.',
    caption: 'Proporção do tempo em cada zona por semana',
    notes: 'Observações',
  },
  es: {
    heading: 'Intensidad',
    countedBy: 'Contado por',
    powerAndPace: 'Potencia y ritmo',
    heartRate: 'Frecuencia cardíaca',
    sport: 'Deporte',
    allSports: 'Todos',
    fourWeeksTo: (day) => `Cuatro semanas hasta el ${day}`,
    shownBy: (weeks, ways) => `${weeks}: ${ways}`,
    shownByHeartRate: (weeks) => `${weeks}: por frecuencia cardíaca`,
    done: 'Hecho',
    aim: 'Objetivo',
    range: 'Rango',
    timeCounted: 'Tiempo contado',
    timeCountedIs: (time) => `Tiempo contado: ${time}`,
    nothingThisWeek: 'No se contó nada de esta forma esta semana.',
    nothingInFourWeeks:
      'No se contó nada de esta forma en estas cuatro semanas.',
    nothingInPeriod: 'No se contó nada de esta forma en este periodo.',
    noSportInPeriod:
      'Ninguna actividad de bici, carrera o natación en este periodo.',
    thin: 'Del tiempo entrenado, se contó de esta forma muy poco para fiarse de estas proporciones, por eso la barra aparece más clara.',
    leftOut: (reasons) => `No contado de esta forma: ${reasons}.`,
    onIntervals: (count, of) =>
      `Actividades contadas con un umbral de Intervals.icu, no con el tuyo: ${count} de ${of}.`,
    otherSports: (count, time) =>
      `Otros deportes: ${count} ${plural(count, { one: 'actividad', other: 'actividades' })}, ${time}, en ninguna de las dos vistas.`,
    powerAndPaceLines: (low, high) =>
      `Baja llega hasta el ${low.ftp} del FTP, hasta el ${low.speed} de la velocidad umbral o, en la piscina, a un ritmo más lento que CSS + ${low.seconds} por 100 m. Alta queda por encima del ${high.ftp} del FTP, por encima del ${high.speed} de la velocidad umbral o, en la piscina, a un ritmo más rápido que CSS + ${high.seconds} por 100 m.`,
    heartRateLines: (low, high) =>
      `Baja queda por debajo del ${low} del LTHR, y Alta empieza en el ${high}.`,
    secondBySecond:
      'Lo hecho se cuenta segundo a segundo, y la natación en piscina vuelta a vuelta, mientras que un plan cuenta un paso entero por su objetivo, por eso los dos pueden diferir un poco en una semana hecha según lo planificado.',
    marks:
      'Las líneas cortas sobre una barra muestran dónde la divide el objetivo.',
    fourWeekSum:
      'Cada barra suma el tiempo de esa semana y de las tres anteriores.',
    caption: 'Proporción del tiempo en cada zona por semana',
    notes: 'Notas',
  },
})

/** How each sport is counted by power and pace, as it stands in a list. */
export const countedByWords = catalog({
  en: {
    bike: 'rides by power',
    run: 'runs by pace',
    swim: 'pool swims by their laps',
  },
  pt: {
    bike: 'bike por potência',
    run: 'corrida por ritmo',
    swim: 'natação em piscina por voltas',
  },
  es: {
    bike: 'bici por potencia',
    run: 'carrera por ritmo',
    swim: 'natación en piscina por vueltas',
  },
})

type LeftOut = Record<LeftOutReason, (count: number, time: string) => string>

const activities = (count: number) =>
  `${count} ${plural(count, { one: 'activity', other: 'activities' })}`
const atividades = (count: number) =>
  `${count} ${plural(count, { one: 'atividade', other: 'atividades' })}`
const actividades = (count: number) =>
  `${count} ${plural(count, { one: 'actividad', other: 'actividades' })}`

const en: LeftOut = {
  no_recording: (count, time) =>
    `${activities(count)} with no recording (${time})`,
  no_power: (count, time) =>
    `${activities(count)} with no power recorded (${time})`,
  no_pace: (count, time) =>
    `${activities(count)} with no pace recorded (${time})`,
  no_laps: (count, time) =>
    `${activities(count)} with no laps to read (${time})`,
  no_heart_rate: (count, time) =>
    `${activities(count)} with no heart rate (${time})`,
  no_threshold: (count, time) =>
    `${activities(count)} with no threshold on that day (${time})`,
  not_worked_out: (count, time) =>
    `${activities(count)} not worked out yet (${time})`,
  nothing_counted: (count, time) =>
    `${activities(count)} with nothing to count (${time})`,
}

/** Why a way of counting left activities out, as each reason stands in a list. */
export const leftOutWords = catalog({
  en,
  pt: {
    no_recording: (count, time) =>
      `${atividades(count)} sem registro (${time})`,
    no_power: (count, time) =>
      `${atividades(count)} sem potência registrada (${time})`,
    no_pace: (count, time) =>
      `${atividades(count)} sem ritmo registrado (${time})`,
    no_laps: (count, time) =>
      `${atividades(count)} sem voltas para ler (${time})`,
    no_heart_rate: (count, time) =>
      `${atividades(count)} sem frequência cardíaca (${time})`,
    no_threshold: (count, time) =>
      `${atividades(count)} sem limiar naquele dia (${time})`,
    not_worked_out: (count, time) =>
      `${atividades(count)} ainda sem cálculo (${time})`,
    nothing_counted: (count, time) =>
      `${atividades(count)} sem nada a contar (${time})`,
  },
  es: {
    no_recording: (count, time) =>
      `${actividades(count)} sin registro (${time})`,
    no_power: (count, time) =>
      `${actividades(count)} sin potencia registrada (${time})`,
    no_pace: (count, time) =>
      `${actividades(count)} sin ritmo registrado (${time})`,
    no_laps: (count, time) =>
      `${actividades(count)} sin vueltas que leer (${time})`,
    no_heart_rate: (count, time) =>
      `${actividades(count)} sin frecuencia cardíaca (${time})`,
    no_threshold: (count, time) =>
      `${actividades(count)} sin umbral ese día (${time})`,
    not_worked_out: (count, time) =>
      `${actividades(count)} aún sin calcular (${time})`,
    nothing_counted: (count, time) =>
      `${actividades(count)} sin nada que contar (${time})`,
  },
})
