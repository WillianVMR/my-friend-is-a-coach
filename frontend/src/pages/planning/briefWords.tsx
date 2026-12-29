import type { ReactNode } from 'react'
import { catalog } from '../../words/catalog'
import { plural } from '../../words/intl'

/**
 * The words of the week's brief as a form, in the Generate block. The names of
 * its parts are `briefPartWords` and `longWords`, which a generated week's
 * lines have too; a sport's share is written by `splitInWordsNow`.
 */
export const briefWords = catalog({
  en: {
    heading: 'This week’s brief',
    /** While it is closed, and the button that opens it. */
    closed:
      'Generate fills the week as the methodology does, unless the brief says otherwise.',
    fillIn: 'Fill in this week’s brief',
    askTheCoach: 'Ask the coach to draft it',
    /** What that button puts in the coach's message box: the athlete's message, once sent. */
    draftIt: 'Draft the brief for the week Generate makes now.',
    close: 'Close the brief',
    /** Once it is open: what becomes of a part whose box is not ticked. */
    partLeftOff:
      'A part left off is filled by the methodology, as with no brief.',
    /** It takes the server's sentence, which comes without its stop. */
    refused: (sentence: string) =>
      `With no brief, this week is refused: ${sentence}.`,
    why: 'Why (optional)',

    /** The most a load may be, as written: where a higher one is taken, and where it is refused. */
    mostWarned: (most: string) =>
      `The methodology would ask at most ${most}. A higher load is planned as typed, and the week is marked with a warning.`,
    mostRefused: (most: string) => `At most ${most}.`,

    /** The athlete's own split; `settings` is the link to that screen, `shares` as `splitInWordsNow` gives them. */
    ownSplit: (settings: ReactNode, shares: string) => (
      <>
        Your own split, set on {settings}: {shares}.
      </>
    ),
    startsFromOwnSplit: (settings: ReactNode) => (
      <>The shares start from your own split, set on {settings}.</>
    ),
    /** What a split may be, each percentage as written; `all` is the whole. */
    splitRule: (step: string, least: string, all: string) =>
      `Each share in steps of ${step}, at least ${least}, all adding up to ${all}.`,

    /** A brick day by its weekday, with its kind inside a line, and with none. */
    brickOn: (weekday: string, brick: string) => `${weekday}: ${brick}`,
    noBrickOn: (weekday: string) => `${weekday}: no brick this week`,
    /** The choice of none. */
    noBrick: 'No brick',

    noKeyToSet: 'A brief sets no key session in this week.',
    noKeyThisWeek: 'No key session this week.',
    /** How many key sessions the week may have: one number, or from the least to the most. */
    takesKeys: (count: number) =>
      `This week takes ${count} ${plural(count, { one: 'key session', other: 'key sessions' })}.`,
    takesKeysBetween: (least: number, most: number) =>
      `This week takes ${least} to ${most} key sessions.`,
    keySession: (place: number) => `Key session ${place}`,
    level: 'Level',
    remove: 'Remove',
    /** The name of the button that reads `remove`. */
    removeKeySession: (place: number) => `Remove key session ${place}`,
    addKeySession: 'Add a key session',
  },
  pt: {
    heading: 'As orientações desta semana',
    closed:
      '“Gerar” preenche a semana como a metodologia faz, a menos que as orientações digam outra coisa.',
    fillIn: 'Preencher as orientações desta semana',
    askTheCoach: 'Pedir um rascunho ao treinador',
    draftIt:
      'Faça um rascunho das orientações para a semana que “Gerar” cria agora.',
    close: 'Fechar as orientações',
    partLeftOff:
      'Uma parte que fica desmarcada é preenchida pela metodologia, como quando não há orientações.',
    refused: (sentence) =>
      `Sem orientações, esta semana é recusada. ${sentence}.`,
    why: 'Motivo (opcional)',

    mostWarned: (most) =>
      `A metodologia pediria no máximo ${most}. Uma carga maior é planejada tal como foi digitada, e a semana fica marcada com um aviso.`,
    mostRefused: (most) => `No máximo ${most}.`,

    ownSplit: (settings, shares) => (
      <>
        Sua própria divisão por esporte, definida em {settings}: {shares}.
      </>
    ),
    startsFromOwnSplit: (settings) => (
      <>
        Os percentuais partem da sua própria divisão por esporte, definida em{' '}
        {settings}.
      </>
    ),
    splitRule: (step, least, all) =>
      `Os percentuais variam de ${step} em ${step}, são de no mínimo ${least} e somam ${all}.`,

    brickOn: (weekday, brick) => `${weekday}: ${brick}`,
    noBrickOn: (weekday) => `${weekday}: nenhum brick nesta semana`,
    noBrick: 'Nenhum brick',

    noKeyToSet: 'As orientações não podem definir treinos-chave nesta semana.',
    noKeyThisWeek: 'Nenhum treino-chave nesta semana.',
    takesKeys: (count) =>
      `Esta semana aceita ${count} ${plural(count, { one: 'treino-chave', other: 'treinos-chave' })}.`,
    takesKeysBetween: (least, most) =>
      `Esta semana aceita de ${least} a ${most} ${plural(most, { one: 'treino-chave', other: 'treinos-chave' })}.`,
    keySession: (place) => `Treino-chave ${place}`,
    level: 'Nível',
    remove: 'Remover',
    removeKeySession: (place) => `Remover o treino-chave ${place}`,
    addKeySession: 'Adicionar um treino-chave',
  },
  es: {
    heading: 'Las indicaciones de esta semana',
    closed:
      '«Generar» completa la semana como lo hace la metodología, salvo que las indicaciones digan otra cosa.',
    fillIn: 'Completar las indicaciones de esta semana',
    askTheCoach: 'Pedir un borrador al entrenador',
    draftIt:
      'Haz un borrador de las indicaciones para la semana que «Generar» crea ahora.',
    close: 'Cerrar las indicaciones',
    partLeftOff:
      'La metodología completa las partes que quedan sin marcar, como cuando no hay indicaciones.',
    refused: (sentence) =>
      `Sin indicaciones, esta semana se rechaza. ${sentence}.`,
    why: 'Motivo (opcional)',

    mostWarned: (most) =>
      `La metodología pediría como máximo ${most}. Una carga mayor se planifica tal como se escribió, y la semana queda marcada con un aviso.`,
    mostRefused: (most) => `Como máximo ${most}.`,

    ownSplit: (settings, shares) => (
      <>
        Tu propio reparto por deporte, definido en {settings}: {shares}.
      </>
    ),
    startsFromOwnSplit: (settings) => (
      <>
        Los porcentajes parten de tu propio reparto por deporte, definido en{' '}
        {settings}.
      </>
    ),
    splitRule: (step, least, all) =>
      `Cada porcentaje va de ${step} en ${step}, es del ${least} como mínimo, y todos suman el ${all}.`,

    brickOn: (weekday, brick) => `${weekday}: ${brick}`,
    noBrickOn: (weekday) => `${weekday}: ningún brick esta semana`,
    noBrick: 'Ningún brick',

    noKeyToSet:
      'Las indicaciones no pueden definir sesiones clave en esta semana.',
    noKeyThisWeek: 'Ninguna sesión clave esta semana.',
    takesKeys: (count) =>
      `Esta semana admite ${count} ${plural(count, { one: 'sesión clave', other: 'sesiones clave' })}.`,
    takesKeysBetween: (least, most) =>
      `Esta semana admite de ${least} a ${most} ${plural(most, { one: 'sesión clave', other: 'sesiones clave' })}.`,
    keySession: (place) => `Sesión clave ${place}`,
    level: 'Nivel',
    remove: 'Quitar',
    removeKeySession: (place) => `Quitar la sesión clave ${place}`,
    addKeySession: 'Añadir una sesión clave',
  },
})

/** What the box of each part says, which turns it on. A long session's is in `setLongWords`. */
export const setPartWords = catalog({
  en: {
    load: 'Set the load',
    split: 'Set the split',
    bricks: 'Set the bricks',
    days: 'Set the sports by day',
    keys: 'Set the key sessions',
  },
  pt: {
    load: 'Definir a carga',
    split: 'Definir a divisão por esporte',
    bricks: 'Definir os bricks',
    days: 'Definir os esportes por dia',
    keys: 'Definir os treinos-chave',
  },
  es: {
    load: 'Definir la carga',
    split: 'Definir el reparto por deporte',
    bricks: 'Definir los bricks',
    days: 'Definir los deportes por día',
    keys: 'Definir las sesiones clave',
  },
})

/** The same of a sport's long session, by the sport. */
export const setLongWords = catalog({
  en: {
    bike: 'Set the long ride',
    run: 'Set the long run',
    swim: 'Set the long swim',
  },
  pt: {
    bike: 'Definir o pedal longo',
    run: 'Definir a corrida longa',
    swim: 'Definir a natação longa',
  },
  es: {
    bike: 'Definir la salida larga',
    run: 'Definir el rodaje largo',
    swim: 'Definir la natación larga',
  },
})

/** A week that has no long session of a sport, by the sport. */
export const noLongWords = catalog({
  en: {
    bike: 'This week has no long ride.',
    run: 'This week has no long run.',
    swim: 'This week has no long swim.',
  },
  pt: {
    bike: 'Esta semana não tem pedal longo.',
    run: 'Esta semana não tem corrida longa.',
    swim: 'Esta semana não tem natação longa.',
  },
  es: {
    bike: 'Esta semana no tiene salida larga en bici.',
    run: 'Esta semana no tiene rodaje largo.',
    swim: 'Esta semana no tiene natación larga.',
  },
})

/** The name of the field of a sport's share, by the sport. */
export const sportInPercentWords = catalog({
  en: { bike: 'Bike, in %', run: 'Run, in %', swim: 'Swim, in %' },
  pt: { bike: 'Bike, em %', run: 'Corrida, em %', swim: 'Natação, em %' },
  es: { bike: 'Bici, en %', run: 'Carrera, en %', swim: 'Natación, en %' },
})
