import type { ReactNode } from 'react'
import {
  formatDateTime,
  formatDay,
  formatDays,
  formatNumber,
  formatWatts,
  formatWeekdayAndDay,
} from '../../format'
import { catalog } from '../../words/catalog'
import { written } from '../settings/thresholdWords'
import own from './report.module.css'

/**
 * The words of the weekly report. Its heading is `sectionWords`', "Key
 * session" `sharedCalendarWords`', a session's class `matchingWords.ts`'s, a
 * template's level `planWords`'. The sentence of every rule is the server's.
 *
 * A line that takes more than one form has an entry for each, and no entry
 * takes a piece that may be missing. A day and an instant are given as the
 * server sends them, a percentage and a length of time already formatted.
 */
export const reportBlockWords = catalog({
  en: {
    writtenOn: (instant: string) => `Written ${formatDateTime(instant)}.`,
    /** The button: over a report written, and with none yet; and while it works. */
    writeAgain: 'Write it again now',
    write: 'Write it now',
    writing: 'Writing…',
    weekOf: (first: string, last: string) =>
      `The week of ${formatDays(first, last)}.`,
    plannedAndDone: 'Planned and done',
    /** Over the activities that no session planned. */
    notPlanned: 'Not planned',
    nextWeek: 'Changes for next week',
    /** What the next week builds on: a load, and the Monday of its week. */
    basis: (load: number, monday: string) =>
      `Next week's load starts from ${formatNumber(load)}, the load of the week of ${formatDay(monday)}.`,
    counted: (counted: number, needed: number) =>
      `Sessions that count towards the next level: ${counted} of ${needed}.`,
    /** A threshold proposed and the one in force: watts, seconds per km, seconds per 100 m. */
    ftpProposed: (value: number, inForce: number) =>
      `FTP proposed: ${formatWatts(value)}, in force ${formatWatts(inForce)}.`,
    paceProposed: (value: number, inForce: number) =>
      `Threshold pace proposed: ${written('threshold_pace', value)}, in force ${written('threshold_pace', inForce)}.`,
    cssProposed: (value: number, inForce: number) =>
      `CSS proposed: ${written('css', value)}, in force ${written('css', inForce)}.`,
    /** The link after a proposal; `settings` is the name of that screen. */
    lookAtIt: (settings: string) => `Look at it in ${settings}`,
  },
  pt: {
    writtenOn: (instant) => `Escrito em ${formatDateTime(instant)}.`,
    writeAgain: 'Escrever de novo agora',
    write: 'Escrever agora',
    writing: 'Escrevendo…',
    weekOf: (first, last) => `A semana de ${formatDays(first, last)}.`,
    plannedAndDone: 'Planejado e feito',
    notPlanned: 'Não planejadas',
    nextWeek: 'Alterações para a próxima semana',
    basis: (load, monday) =>
      `A carga da próxima semana parte de ${formatNumber(load)}, a carga da semana de ${formatDay(monday)}.`,
    counted: (counted, needed) =>
      `Treinos que contam para o próximo nível: ${counted} de ${needed}.`,
    ftpProposed: (value, inForce) =>
      `FTP proposto: ${formatWatts(value)}, em vigor ${formatWatts(inForce)}.`,
    paceProposed: (value, inForce) =>
      `Ritmo de limiar proposto: ${written('threshold_pace', value)}, em vigor ${written('threshold_pace', inForce)}.`,
    cssProposed: (value, inForce) =>
      `CSS proposto: ${written('css', value)}, em vigor ${written('css', inForce)}.`,
    lookAtIt: (settings) => `Ver em ${settings}`,
  },
  es: {
    writtenOn: (instant) => `Escrito el ${formatDateTime(instant)}.`,
    writeAgain: 'Escribir de nuevo ahora',
    write: 'Escribir ahora',
    writing: 'Escribiendo…',
    weekOf: (first, last) => `La semana del ${formatDays(first, last)}.`,
    plannedAndDone: 'Planificado y hecho',
    notPlanned: 'No planificadas',
    nextWeek: 'Cambios para la próxima semana',
    basis: (load, monday) =>
      `La carga de la próxima semana parte de ${formatNumber(load)}, la carga de la semana del ${formatDay(monday)}.`,
    counted: (counted, needed) =>
      `Sesiones que cuentan para el próximo nivel: ${counted} de ${needed}.`,
    ftpProposed: (value, inForce) =>
      `FTP propuesto: ${formatWatts(value)}, vigente ${formatWatts(inForce)}.`,
    paceProposed: (value, inForce) =>
      `Ritmo umbral propuesto: ${written('threshold_pace', value)}, vigente ${written('threshold_pace', inForce)}.`,
    cssProposed: (value, inForce) =>
      `CSS propuesto: ${written('css', value)}, vigente ${written('css', inForce)}.`,
    lookAtIt: (settings) => `Ver en ${settings}`,
  },
})

/** The name a line begins with. */
const name = (word: string) => <span className={own.name}>{word}</span>

/**
 * The week's load, a line for each form it takes: against its target with the
 * percentage of it, against a target that gives none (of 0), without a
 * target, and the last two while the load is not known. The verdict is a
 * sentence of its own after it.
 */
export const loadLineWords = catalog({
  en: {
    ofTarget: (load: number, target: number, percent: string) => (
      <>
        {name('Load')} {formatNumber(load)} of a target of{' '}
        {formatNumber(target)}, {percent}.
      </>
    ),
    ofTargetAlone: (load: number, target: number) => (
      <>
        {name('Load')} {formatNumber(load)} of a target of{' '}
        {formatNumber(target)}.
      </>
    ),
    alone: (load: number) => (
      <>
        {name('Load')} {formatNumber(load)}.
      </>
    ),
    unknownOfTarget: (target: number) => (
      <>
        {name('Load')} Not known yet of a target of {formatNumber(target)}.
      </>
    ),
    unknown: () => <>{name('Load')} Not known yet.</>,
  },
  pt: {
    ofTarget: (load, target, percent) => (
      <>
        {name('Carga')} {formatNumber(load)} de um alvo de{' '}
        {formatNumber(target)} ({percent}).
      </>
    ),
    ofTargetAlone: (load, target) => (
      <>
        {name('Carga')} {formatNumber(load)} de um alvo de{' '}
        {formatNumber(target)}.
      </>
    ),
    alone: (load) => (
      <>
        {name('Carga')} {formatNumber(load)}.
      </>
    ),
    unknownOfTarget: (target) => (
      <>
        {name('Carga')} ainda desconhecida, de um alvo de {formatNumber(target)}
        .
      </>
    ),
    unknown: () => <>{name('Carga')} ainda desconhecida.</>,
  },
  es: {
    ofTarget: (load, target, percent) => (
      <>
        {name('Carga')} {formatNumber(load)} de un objetivo de{' '}
        {formatNumber(target)} ({percent}).
      </>
    ),
    ofTargetAlone: (load, target) => (
      <>
        {name('Carga')} {formatNumber(load)} de un objetivo de{' '}
        {formatNumber(target)}.
      </>
    ),
    alone: (load) => (
      <>
        {name('Carga')} {formatNumber(load)}.
      </>
    ),
    unknownOfTarget: (target) => (
      <>
        {name('Carga')} aún desconocida, de un objetivo de{' '}
        {formatNumber(target)}.
      </>
    ),
    unknown: () => <>{name('Carga')} aún desconocida.</>,
  },
})

/** The server's verdict on the week's load, by its code. */
export const loadVerdictWords = catalog({
  en: {
    below: 'Below its target.',
    within: 'Within its target.',
    above: 'Above its target.',
  },
  pt: {
    below: 'Abaixo do alvo.',
    within: 'No alvo.',
    above: 'Acima do alvo.',
  },
  es: {
    below: 'Por debajo del objetivo.',
    within: 'Dentro del objetivo.',
    above: 'Por encima del objetivo.',
  },
})

/** Why the server gave the week's load no verdict, by its code. They agree with the load. */
export const loadUnjudgedWords = catalog({
  en: {
    not_generated: 'Not judged: the week was not generated.',
    no_target: 'Not judged: the week had no load to aim at.',
    series_short: 'Not judged yet: the load series does not reach its Sunday.',
  },
  pt: {
    not_generated: 'Não avaliada: a semana não foi gerada.',
    no_target: 'Não avaliada: a semana não tinha carga-alvo.',
    series_short:
      'Ainda não avaliada: o histórico de carga não chega até o domingo da semana.',
  },
  es: {
    not_generated: 'Sin evaluar: la semana no se generó.',
    no_target: 'Sin evaluar: la semana no tenía carga objetivo.',
    series_short:
      'Aún sin evaluar: el historial de carga no llega hasta el domingo de la semana.',
  },
})

/**
 * What was done of a session, in three clauses that are always there: the
 * activity, its time and its load. Each has an entry for each of its forms
 * that reads on its own, so that any stands beside any, and `line` puts the
 * three in order.
 */
export const doneLineWords = catalog({
  en: {
    line: (activity: ReactNode, time: string, load: string) => (
      <>
        {activity}: {time}; {load}.
      </>
    ),

    /** The link to the activity, by its day: the clause by itself when done on the day planned. */
    activityOf: (day: string) => `The activity of ${formatWeekdayAndDay(day)}`,
    /** The clause when it was done on the day before or after; it takes the link. */
    onAnotherDay: (activity: ReactNode) => (
      <>{activity}, not on the day it was planned for</>
    ),

    /** The time done of the time planned; the percentage is of it. */
    timeOf: (done: string, planned: string, percent: string) =>
      `${done} of ${planned} planned, ${percent}`,
    timeOfAlone: (done: string, planned: string) =>
      `${done} of ${planned} planned`,
    noTime: 'time not recorded',

    loadOf: (done: number, planned: number, percent: string) =>
      `load ${formatNumber(done)} of ${formatNumber(planned)} planned, ${percent}`,
    /** Of a planned load of 0, which gives no percentage. */
    loadOfAlone: (done: number, planned: number) =>
      `load ${formatNumber(done)} of ${formatNumber(planned)} planned`,
    noLoad: 'no load',
  },
  pt: {
    line: (activity, time, load) => (
      <>
        {activity}: {time}; {load}.
      </>
    ),

    activityOf: (day) => `A atividade de ${formatWeekdayAndDay(day)}`,
    onAnotherDay: (activity) => (
      <>{activity}, não no dia para o qual o treino foi planejado</>
    ),

    timeOf: (done, planned, percent) =>
      `${done} de ${planned} no plano (${percent})`,
    timeOfAlone: (done, planned) => `${done} de ${planned} no plano`,
    noTime: 'tempo não registrado',

    loadOf: (done, planned, percent) =>
      `carga ${formatNumber(done)} de ${formatNumber(planned)} no plano (${percent})`,
    loadOfAlone: (done, planned) =>
      `carga ${formatNumber(done)} de ${formatNumber(planned)} no plano`,
    noLoad: 'sem carga',
  },
  es: {
    line: (activity, time, load) => (
      <>
        {activity}: {time}; {load}.
      </>
    ),

    activityOf: (day) => `La actividad del ${formatWeekdayAndDay(day)}`,
    onAnotherDay: (activity) => (
      <>{activity}, no el día para el que estaba planificada la sesión</>
    ),

    timeOf: (done, planned, percent) =>
      `${done} de ${planned} en el plan (${percent})`,
    timeOfAlone: (done, planned) => `${done} de ${planned} en el plan`,
    noTime: 'tiempo no registrado',

    loadOf: (done, planned, percent) =>
      `carga ${formatNumber(done)} de ${formatNumber(planned)} en el plan (${percent})`,
    loadOfAlone: (done, planned) =>
      `carga ${formatNumber(done)} de ${formatNumber(planned)} en el plan`,
    noLoad: 'sin carga',
  },
})

/** What was recorded of an activity nothing planned: its time and load, or the one there is. */
export const unplannedLineWords = catalog({
  en: {
    timeAndLoad: (time: string, load: number) =>
      `${time}, load ${formatNumber(load)}.`,
    timeAlone: (time: string) => `${time}.`,
    loadAlone: (load: number) => `load ${formatNumber(load)}.`,
  },
  pt: {
    timeAndLoad: (time, load) => `${time}, carga ${formatNumber(load)}.`,
    timeAlone: (time) => `${time}.`,
    loadAlone: (load) => `carga ${formatNumber(load)}.`,
  },
  es: {
    timeAndLoad: (time, load) => `${time}, carga ${formatNumber(load)}.`,
    timeAlone: (time) => `${time}.`,
    loadAlone: (load) => `carga ${formatNumber(load)}.`,
  },
})

/** A session the matching has given no class yet, and no activity carried out. */
export const notClassedWords = catalog({
  en: { notClassed: 'Not judged yet' },
  pt: { notClassed: 'Ainda não avaliado' },
  es: { notClassed: 'Aún sin evaluar' },
})
