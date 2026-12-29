import { catalog } from '../../words/catalog'
import { listOf } from '../../words/intl'

/**
 * The words of a week's brief said in lines, as `briefLines.ts` puts them
 * together.
 */

/** The parts of a brief, as a line is named. A long session's line has the name of `longWords`. */
export const briefPartWords = catalog({
  en: {
    load: 'Load',
    split: 'Split',
    bricks: 'Bricks',
    days: 'Sports by day',
    keys: 'Key sessions',
  },
  pt: {
    load: 'Carga',
    split: 'Divisão por esporte',
    bricks: 'Bricks',
    days: 'Esportes por dia',
    keys: 'Treinos-chave',
  },
  es: {
    load: 'Carga',
    split: 'Reparto por deporte',
    bricks: 'Bricks',
    days: 'Deportes por día',
    keys: 'Sesiones clave',
  },
})

/**
 * The parts a brief did not set, inside a line of the coach's card: the parts
 * above, and the long session of a sport that has one, by the sport.
 */
export const briefPartInLineWords = catalog({
  en: {
    load: 'load',
    split: 'split',
    bricks: 'bricks',
    days: 'sports by day',
    keys: 'key sessions',
    bike: 'long ride',
    run: 'long run',
  },
  pt: {
    load: 'carga',
    split: 'divisão por esporte',
    bricks: 'bricks',
    days: 'esportes por dia',
    keys: 'treinos-chave',
    bike: 'pedal longo',
    run: 'corrida longa',
  },
  es: {
    load: 'carga',
    split: 'reparto por deporte',
    bricks: 'bricks',
    days: 'deportes por día',
    keys: 'sesiones clave',
    bike: 'salida larga en bici',
    run: 'rodaje largo',
  },
})

/** What stands in a line after its name. */
export const briefValueWords = catalog({
  en: {
    noBrick: 'no brick',
    noKey: 'none',
    /** The shares of a split, each in the words of `splitShareWords`. */
    shares: (shares: string[]) => shares.join(', '),
    /** The sports of one day, in small letters. */
    sports: (sports: string[]) => sports.join(' and '),
  },
  pt: {
    noBrick: 'nenhum brick',
    noKey: 'nenhum',
    shares: (shares) => listOf(shares),
    sports: (sports) => listOf(sports),
  },
  es: {
    noBrick: 'ningún brick',
    noKey: 'ninguna',
    shares: (shares) => listOf(shares),
    sports: (sports) => listOf(sports),
  },
})

/** A sport's share of a split, by the sport; it takes the percentage as written. */
export const splitShareWords = catalog({
  en: {
    bike: (percent: string) => `Bike ${percent}`,
    run: (percent: string) => `Run ${percent}`,
    swim: (percent: string) => `Swim ${percent}`,
  },
  pt: {
    bike: (percent) => `bike ${percent}`,
    run: (percent) => `corrida ${percent}`,
    swim: (percent) => `natação ${percent}`,
  },
  es: {
    bike: (percent) => `bici ${percent}`,
    run: (percent) => `carrera ${percent}`,
    swim: (percent) => `natación ${percent}`,
  },
})
