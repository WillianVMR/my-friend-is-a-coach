import type { ReactNode } from 'react'
import { formatWeekdayAndDay } from '../../format'
import { catalog } from '../../words/catalog'
import { onItsWeekday } from '../../words/portuguese'

/**
 * A pair on its two pages: what was done of a planned session, and the
 * session an activity carried out. Numbers and lengths come formatted; a
 * `ReactNode` is a length kept whole on its line. A day comes as it is,
 * "2026-11-24": in Portuguese the word before it goes by the weekday.
 */
export const matchedWords = catalog({
  en: {
    /** The two headings. The second is followed by the session's title. */
    whatWasDone: 'What was done',
    plannedAs: 'Planned as',
    doneOn: (day: string) =>
      `Done on ${formatWeekdayAndDay(day)}, not on the day it was planned for.`,
    plannedFor: (day: string) =>
      `Planned for ${formatWeekdayAndDay(day)}, not for the day it was done.`,
    timeDone: 'Time done',
    loadDone: 'Load done',
    timePlanned: 'Time planned',
    loadPlanned: 'Load planned',
    /** In place of the time done, and of the load done. */
    timeNotRecorded: 'Not recorded',
    noLoad: 'None',
    /** After what was done, a time or a load: what was planned, and how much of it that is. */
    ofPlanned: (planned: string) => `of ${planned} planned`,
    ofPlannedWithShare: (planned: string, share: string) =>
      `of ${planned} planned, ${share}`,
    /** After what was planned: how much of the time, and of the load, was done. */
    shareOfTimeDone: (share: string) => `${share} done`,
    shareOfLoadDone: (share: string) => `${share} done`,
    workInRange: 'Work in range',
    /** After the time in range. */
    ofWork: (work: ReactNode, share: string) => (
      <>
        of {work}, {share}
      </>
    ),
    /** Each before its time. */
    belowRange: 'Below the range',
    aboveRange: 'Above the range',
    notDone: 'Not done or not read',
    /** The verdict on the work, before the server's sentence. */
    notMeasured: 'Not measured.',
    /** The verdicts on the heart rate ceiling. */
    notChecked: 'Not checked.',
    held: 'Held.',
    over: 'Over.',
    aboveBeats: (time: ReactNode, beats: string, share: string) => (
      <>
        {time} above {beats}, {share} of the work
      </>
    ),
    /** The same where the steps have ceilings of their own. */
    aboveCeiling: (time: ReactNode, share: string) => (
      <>
        {time} above the ceiling, {share} of the work
      </>
    ),
  },
  pt: {
    whatWasDone: 'O que foi feito',
    plannedAs: 'Planejado como',
    doneOn: (day) =>
      `Feito ${onItsWeekday(day)} ${formatWeekdayAndDay(day)}, não no dia para o qual foi planejado.`,
    plannedFor: (day) =>
      `Planejado para ${formatWeekdayAndDay(day)}, não para o dia em que foi feito.`,
    timeDone: 'Tempo feito',
    loadDone: 'Carga feita',
    timePlanned: 'Tempo planejado',
    loadPlanned: 'Carga planejada',
    timeNotRecorded: 'Não registrado',
    noLoad: 'Nenhuma',
    ofPlanned: (planned) => `de ${planned} no plano`,
    ofPlannedWithShare: (planned, share) => `de ${planned} no plano, ${share}`,
    shareOfTimeDone: (share) => `${share} feito`,
    shareOfLoadDone: (share) => `${share} feita`,
    workInRange: 'Esforço dentro da faixa',
    ofWork: (work, share) => (
      <>
        de {work}, {share}
      </>
    ),
    belowRange: 'Abaixo da faixa',
    aboveRange: 'Acima da faixa',
    notDone: 'Não feito ou não lido',
    notMeasured: 'Não medido.',
    notChecked: 'Não verificado.',
    held: 'Respeitado.',
    over: 'Ultrapassado.',
    aboveBeats: (time, beats, share) => (
      <>
        {time} acima de {beats}, {share} do esforço
      </>
    ),
    aboveCeiling: (time, share) => (
      <>
        {time} acima do teto, {share} do esforço
      </>
    ),
  },
  es: {
    whatWasDone: 'Lo que se hizo',
    plannedAs: 'Planificada como',
    doneOn: (day) =>
      `Hecha el ${formatWeekdayAndDay(day)}, no el día para el que estaba planificada.`,
    plannedFor: (day) =>
      `Planificada para el ${formatWeekdayAndDay(day)}, no para el día en que se hizo.`,
    timeDone: 'Tiempo hecho',
    loadDone: 'Carga hecha',
    timePlanned: 'Tiempo planificado',
    loadPlanned: 'Carga planificada',
    timeNotRecorded: 'No registrado',
    noLoad: 'Ninguna',
    ofPlanned: (planned) => `de ${planned} en el plan`,
    ofPlannedWithShare: (planned, share) =>
      `de ${planned} en el plan, ${share}`,
    shareOfTimeDone: (share) => `${share} hecho`,
    shareOfLoadDone: (share) => `${share} hecha`,
    workInRange: 'Trabajo dentro del rango',
    ofWork: (work, share) => (
      <>
        de {work}, {share}
      </>
    ),
    belowRange: 'Por debajo del rango',
    aboveRange: 'Por encima del rango',
    notDone: 'No hecho o no leído',
    notMeasured: 'No medido.',
    notChecked: 'No comprobado.',
    held: 'Respetado.',
    over: 'Superado.',
    aboveBeats: (time, beats, share) => (
      <>
        {time} por encima de {beats}, {share} del trabajo
      </>
    ),
    aboveCeiling: (time, share) => (
      <>
        {time} por encima del techo, {share} del trabajo
      </>
    ),
  },
})

/** What the work's target was read against, by the server's code, said once beside the row. */
export const workChannelWords = catalog({
  en: {
    power: 'by power, as a 30-second mean',
    pace: 'by pace',
    heart_rate: 'by heart rate',
  },
  pt: {
    power: 'por potência, como média de 30 segundos',
    pace: 'por ritmo',
    heart_rate: 'por frequência cardíaca',
  },
  es: {
    power: 'por potencia, como media de 30 segundos',
    pace: 'por ritmo',
    heart_rate: 'por frecuencia cardíaca',
  },
})
