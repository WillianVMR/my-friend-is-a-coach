import type { ReactNode } from 'react'
import { formatDuration, formatShare } from '../../format'
import { catalog } from '../../words/catalog'
import { plural } from '../../words/intl'
import { briefPartWords } from '../planning/briefLineWords'
import { outlineWords } from '../planning/outlineWords'
import { previewWords } from '../planning/previewWords'
import { distributionWords } from '../statistics/distributionWords'

/**
 * The words of the Methodology section: the one chosen, the form it is chosen
 * in and what it holds. What a methodology says of itself, its name, its
 * summary, its templates, its rules and what its sources back, is the server's
 * and comes in the language asked for; a source's title and author come as
 * published.
 *
 * "Save", "Saved." and "Cancel" are `settingsWords`', the phases and the sports
 * `planWords.ts`'s and the zones `zoneWords`'.
 */
export const methodologyWords = catalog({
  en: {
    lede: 'One methodology for the plan, chosen from those installed.',
    whatReadsIt: 'The plan generated on Planning reads the methodology.',
    importFirst:
      'Import the history first, under Intervals.icu above: the methodology belongs to an athlete, and there is none before anything has come in.',

    /** The one chosen before is not installed any more: there is only its id. */
    gone: (id: string) =>
      `The methodology chosen before, ${id}, is no longer installed. Choose another one.`,
    noneChosen: 'None chosen yet.',
    /**
     * The server's sentence that the methodology is not meant for the goal, and
     * where the goal is set: a link named as that section.
     */
    notMeantForGoal: (sentence: string, goal: ReactNode) => (
      <>
        {sentence} The goal is set under {goal}.
      </>
    ),
    /** The button that opens the form, once one is chosen and before. */
    change: 'Change the methodology',
    choose: 'Choose a methodology',

    /** The form's name for a screen reader, and its one field. */
    form: 'Choose the methodology',
    installed: 'Methodologies installed',

    /** The disclosure, by the methodology's name. */
    holds: (name: string) => `What ${name} holds`,

    week: 'The week',
    shares: 'Shares of the week',
    /** Both in seconds: the time planned under which the shares may miss, and by how much. */
    shortWeek: (under: number, tolerance: number) =>
      `In a week planned under ${formatDuration(under)}, each share may miss by up to ${formatDuration(tolerance)}.`,
    /** How many key sessions a week holds: one number, or the least and the most. */
    keySessionsAWeek: (count: number) => `Key sessions: ${count} a week.`,
    keySessionsAWeekRange: (least: number, most: number) =>
      `Key sessions: ${least} to ${most} a week.`,

    sessions: previewWords.en.sessions,
    keySessions: briefPartWords.en.keys,
    easySessions: 'Easy sessions',
    /** Of a key template that is its sport's long session, under its sport. */
    longTemplate: "The sport's long session",

    progression: 'Progression',
    rules: 'Rules',
    phases: outlineWords.en.phases,
    /** How long a phase lasts. */
    lasts: (weeks: number) =>
      plural(weeks, {
        one: `Length: ${weeks} week.`,
        other: `Length: ${weeks} weeks.`,
      }),

    sources: 'Sources',
    /** What a source backs, as the server sends it. */
    backs: (supports: string) => `Backs: ${supports}`,

    /** The columns of a table of shares. */
    zone: 'Zone',
    aim: distributionWords.en.aim,
    least: 'Least',
    most: 'Most',
  },
  pt: {
    lede: 'Uma só metodologia para o plano, escolhida entre as instaladas.',
    whatReadsIt: 'O plano gerado em Planejamento lê a metodologia.',
    importFirst:
      'Importe primeiro o histórico, na seção Intervals.icu, acima: a metodologia é escolhida para um atleta, e não há atleta antes de chegar algum dado.',

    gone: (id) =>
      `A metodologia escolhida antes, ${id}, não está mais instalada. Escolha outra.`,
    noneChosen: 'Nenhuma escolhida ainda.',
    notMeantForGoal: (sentence, goal) => (
      <>
        {sentence} O objetivo é definido na seção {goal}.
      </>
    ),
    change: 'Mudar de metodologia',
    choose: 'Escolher uma metodologia',

    form: 'Escolher a metodologia',
    installed: 'Metodologias instaladas',

    holds: (name) => `${name}: o que contém`,

    week: 'A semana',
    shares: 'Proporções da semana',
    shortWeek: (under, tolerance) =>
      `Em uma semana com tempo planejado de menos de ${formatDuration(under)}, cada proporção pode ficar até ${formatDuration(tolerance)} fora dos seus limites.`,
    keySessionsAWeek: (count) => `Treinos-chave: ${count} por semana.`,
    keySessionsAWeekRange: (least, most) =>
      `Treinos-chave: de ${least} a ${most} por semana.`,

    sessions: previewWords.pt.sessions,
    keySessions: briefPartWords.pt.keys,
    easySessions: 'Treinos leves',
    longTemplate: 'O treino longo deste esporte',

    progression: 'Progressão',
    rules: 'Regras',
    phases: outlineWords.pt.phases,
    lasts: (weeks) =>
      plural(weeks, {
        one: `Duração: ${weeks} semana.`,
        other: `Duração: ${weeks} semanas.`,
      }),

    sources: 'Fontes',
    backs: (supports) => `Sustenta: ${supports}`,

    zone: 'Zona',
    aim: distributionWords.pt.aim,
    least: 'Mínimo',
    most: 'Máximo',
  },
  es: {
    lede: 'Una sola metodología para el plan, elegida entre las instaladas.',
    whatReadsIt: 'El plan generado en Planificación lee la metodología.',
    importFirst:
      'Importa primero el historial, en la sección Intervals.icu, más arriba: la metodología se elige para un atleta, y no hay atleta antes de que llegue algún dato.',

    gone: (id) =>
      `La metodología elegida antes, ${id}, ya no está instalada. Elige otra.`,
    noneChosen: 'Ninguna elegida todavía.',
    notMeantForGoal: (sentence, goal) => (
      <>
        {sentence} El objetivo se define en la sección {goal}.
      </>
    ),
    change: 'Cambiar de metodología',
    choose: 'Elegir una metodología',

    form: 'Elegir la metodología',
    installed: 'Metodologías instaladas',

    holds: (name) => `${name}: qué contiene`,

    week: 'La semana',
    shares: 'Proporciones de la semana',
    shortWeek: (under, tolerance) =>
      `En una semana con un tiempo planificado de menos de ${formatDuration(under)}, cada proporción puede quedar hasta ${formatDuration(tolerance)} fuera de sus límites.`,
    keySessionsAWeek: (count) => `Sesiones clave: ${count} por semana.`,
    keySessionsAWeekRange: (least, most) =>
      `Sesiones clave: de ${least} a ${most} por semana.`,

    sessions: previewWords.es.sessions,
    keySessions: briefPartWords.es.keys,
    easySessions: 'Sesiones suaves',
    longTemplate: 'La sesión larga de este deporte',

    progression: 'Progresión',
    rules: 'Reglas',
    phases: outlineWords.es.phases,
    lasts: (weeks) =>
      plural(weeks, {
        one: `Duración: ${weeks} semana.`,
        other: `Duración: ${weeks} semanas.`,
      }),

    sources: 'Fuentes',
    backs: (supports) => `Respalda: ${supports}`,

    zone: 'Zona',
    aim: distributionWords.es.aim,
    least: 'Mínimo',
    most: 'Máximo',
  },
})

/** The most of a week a sport's long session may take, by the sport; it takes the share, 0 to 1. */
export const longSessionShareWords = catalog({
  en: {
    bike: (share: number) =>
      `The long ride: at most ${formatShare(share)} of the week.`,
    run: (share: number) =>
      `The long run: at most ${formatShare(share)} of the week.`,
    swim: (share: number) =>
      `The long swim: at most ${formatShare(share)} of the week.`,
  },
  pt: {
    bike: (share) =>
      `O pedal longo: no máximo ${formatShare(share)} da semana.`,
    run: (share) =>
      `A corrida longa: no máximo ${formatShare(share)} da semana.`,
    swim: (share) =>
      `O treino longo de natação: no máximo ${formatShare(share)} da semana.`,
  },
  es: {
    bike: (share) =>
      `La salida larga en bici: como máximo el ${formatShare(share)} de la semana.`,
    run: (share) =>
      `El rodaje largo: como máximo el ${formatShare(share)} de la semana.`,
    swim: (share) =>
      `La sesión larga de natación: como máximo el ${formatShare(share)} de la semana.`,
  },
})

/** Over a phase's own table of shares, by the phase. */
export const phaseSharesWords = catalog({
  en: {
    base: 'Shares of the week in base',
    build: 'Shares of the week in build',
    peak: 'Shares of the week in peak',
    taper: 'Shares of the week in taper',
  },
  pt: {
    base: 'Proporções da semana na fase de base',
    build: 'Proporções da semana na fase de construção',
    peak: 'Proporções da semana na fase de pico',
    taper: 'Proporções da semana na fase de polimento',
  },
  es: {
    base: 'Proporciones de la semana en la fase de base',
    build: 'Proporciones de la semana en la fase de construcción',
    peak: 'Proporciones de la semana en la fase de pico',
    taper: 'Proporciones de la semana en la fase de afinamiento',
  },
})

/** Over a phase's own key templates, by the phase. */
export const phaseKeySessionsWords = catalog({
  en: {
    base: 'Key sessions in base',
    build: 'Key sessions in build',
    peak: 'Key sessions in peak',
    taper: 'Key sessions in taper',
  },
  pt: {
    base: 'Treinos-chave na fase de base',
    build: 'Treinos-chave na fase de construção',
    peak: 'Treinos-chave na fase de pico',
    taper: 'Treinos-chave na fase de polimento',
  },
  es: {
    base: 'Sesiones clave en la fase de base',
    build: 'Sesiones clave en la fase de construcción',
    peak: 'Sesiones clave en la fase de pico',
    taper: 'Sesiones clave en la fase de afinamiento',
  },
})

/** The distance a key template is for, by the format, under its description. */
export const templateDistanceWords = catalog({
  en: {
    sprint: 'For the sprint distance',
    olympic: 'For the Olympic distance',
    half: 'For the half distance',
    full: 'For the full distance',
  },
  pt: {
    sprint: 'Para a distância sprint',
    olympic: 'Para a distância olímpica',
    half: 'Para a meia distância',
    full: 'Para a distância completa',
  },
  es: {
    sprint: 'Para la distancia sprint',
    olympic: 'Para la distancia olímpica',
    half: 'Para la media distancia',
    full: 'Para la distancia completa',
  },
})
