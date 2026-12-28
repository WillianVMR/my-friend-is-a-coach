import type { PracticedSport } from '../../api/athlete'
import type {
  PaceThresholdKind,
  ThresholdKind,
  ThresholdSource,
} from '../../api/thresholds'
import { formatHeartRate, formatPace, formatWatts } from '../../format'
import { catalog, wordsNow, type WordsOf } from '../../words/catalog'
import { planSportWords } from '../planning/planWords'

/**
 * A threshold in words, in one place: Settings, where thresholds are set,
 * Planning, which names those of a plan, and Statistics, which draws them over
 * time, say them the same way.
 *
 * Each catalog is keyed by the code of what it says. `SPORT_NAMES`, `NAMES`,
 * `SPOKEN`, `UNITS`, `SOURCES` and `typingHint` are the English of these, for
 * what is not worded yet: Statistics and Settings' marker goal.
 */

/** A threshold's name, as its row is headed: under its sport, or with it elsewhere. */
export const thresholdKindWords = catalog({
  en: {
    ftp: 'FTP',
    lthr: 'LTHR',
    max_hr: 'Maximum heart rate',
    threshold_pace: 'Threshold pace',
    css: 'CSS',
  },
  pt: {
    ftp: 'FTP',
    lthr: 'LTHR',
    max_hr: 'Frequência cardíaca máxima',
    threshold_pace: 'Ritmo de limiar',
    css: 'CSS',
  },
  es: {
    ftp: 'FTP',
    lthr: 'LTHR',
    max_hr: 'Frecuencia cardíaca máxima',
    threshold_pace: 'Ritmo umbral',
    css: 'CSS',
  },
})

/** Each of the nine thresholds with the sport whose it is, standing alone. */
export const thresholdNameWords = catalog({
  en: {
    bike_ftp: 'Bike FTP',
    bike_lthr: 'Bike LTHR',
    bike_max_hr: 'Bike maximum heart rate',
    run_threshold_pace: 'Run threshold pace',
    run_lthr: 'Run LTHR',
    run_max_hr: 'Run maximum heart rate',
    swim_css: 'Swim CSS',
    swim_lthr: 'Swim LTHR',
    swim_max_hr: 'Swim maximum heart rate',
  },
  pt: {
    bike_ftp: 'FTP da bike',
    bike_lthr: 'LTHR da bike',
    bike_max_hr: 'Frequência cardíaca máxima da bike',
    run_threshold_pace: 'Ritmo de limiar da corrida',
    run_lthr: 'LTHR da corrida',
    run_max_hr: 'Frequência cardíaca máxima da corrida',
    swim_css: 'CSS da natação',
    swim_lthr: 'LTHR da natação',
    swim_max_hr: 'Frequência cardíaca máxima da natação',
  },
  es: {
    bike_ftp: 'FTP de la bici',
    bike_lthr: 'LTHR de la bici',
    bike_max_hr: 'Frecuencia cardíaca máxima de la bici',
    run_threshold_pace: 'Ritmo umbral de la carrera a pie',
    run_lthr: 'LTHR de la carrera a pie',
    run_max_hr: 'Frecuencia cardíaca máxima de la carrera a pie',
    swim_css: 'CSS de la natación',
    swim_lthr: 'LTHR de la natación',
    swim_max_hr: 'Frecuencia cardíaca máxima de la natación',
  },
})

/** The same nine inside a sentence, with their article. */
export const thresholdInLineWords = catalog({
  en: {
    bike_ftp: 'the bike’s FTP',
    bike_lthr: 'the bike’s LTHR',
    bike_max_hr: 'the bike’s maximum heart rate',
    run_threshold_pace: 'the run’s threshold pace',
    run_lthr: 'the run’s LTHR',
    run_max_hr: 'the run’s maximum heart rate',
    swim_css: 'the swim’s CSS',
    swim_lthr: 'the swim’s LTHR',
    swim_max_hr: 'the swim’s maximum heart rate',
  },
  pt: {
    bike_ftp: 'o FTP da bike',
    bike_lthr: 'o LTHR da bike',
    bike_max_hr: 'a frequência cardíaca máxima da bike',
    run_threshold_pace: 'o ritmo de limiar da corrida',
    run_lthr: 'o LTHR da corrida',
    run_max_hr: 'a frequência cardíaca máxima da corrida',
    swim_css: 'o CSS da natação',
    swim_lthr: 'o LTHR da natação',
    swim_max_hr: 'a frequência cardíaca máxima da natação',
  },
  es: {
    bike_ftp: 'el FTP de la bici',
    bike_lthr: 'el LTHR de la bici',
    bike_max_hr: 'la frecuencia cardíaca máxima de la bici',
    run_threshold_pace: 'el ritmo umbral de la carrera a pie',
    run_lthr: 'el LTHR de la carrera a pie',
    run_max_hr: 'la frecuencia cardíaca máxima de la carrera a pie',
    swim_css: 'el CSS de la natación',
    swim_lthr: 'el LTHR de la natación',
    swim_max_hr: 'la frecuencia cardíaca máxima de la natación',
  },
})

/**
 * The same nine after the verb of a short button ("Change", "Set", "Use this
 * as"), for a screen reader. In English the bike's keep the names they had
 * when they were the only ones, and another sport's say whose they are, since
 * the run and the swim have an LTHR too (a ruling of step 2 of stage 3). The
 * other languages say whose each is.
 */
export const thresholdOnButtonWords = catalog({
  en: {
    ...thresholdInLineWords.en,
    bike_ftp: thresholdKindWords.en.ftp,
    bike_lthr: thresholdKindWords.en.lthr,
    bike_max_hr: thresholdKindWords.en.max_hr,
  },
  pt: thresholdInLineWords.pt,
  es: thresholdInLineWords.es,
})

/** One of the nine, as the catalogs above are keyed. */
export type ThresholdKey = keyof typeof thresholdNameWords.en

/** The key of a threshold. The server knows these nine and no other pair. */
export const thresholdKey = (which: {
  sport: PracticedSport
  kind: ThresholdKind
}) => `${which.sport}_${which.kind}` as ThresholdKey

/** The unit a value is typed in, after the name and a comma in its field's label. */
export const thresholdUnitWords = catalog({
  en: {
    ftp: 'in watts',
    lthr: 'in beats per minute',
    max_hr: 'in beats per minute',
    threshold_pace: 'per kilometre',
    css: 'per 100 m',
  },
  pt: {
    ftp: 'em watts',
    lthr: 'em batimentos por minuto',
    max_hr: 'em batimentos por minuto',
    threshold_pace: 'por quilômetro',
    css: 'por 100 m',
  },
  es: {
    ftp: 'en vatios',
    lthr: 'en latidos por minuto',
    max_hr: 'en latidos por minuto',
    threshold_pace: 'por kilómetro',
    css: 'por 100 m',
  },
})

/**
 * Where a value came from, after a day and a comma. In Portuguese and Spanish
 * it says "value", so that it agrees with no threshold's name.
 */
export const thresholdSourceWords = catalog({
  en: {
    manual: 'typed by hand',
    imported: 'from Intervals.icu',
    estimated: 'from our estimate',
  },
  pt: {
    manual: 'valor digitado à mão',
    imported: 'valor do Intervals.icu',
    estimated: 'valor da nossa estimativa',
  },
  es: {
    manual: 'valor introducido a mano',
    imported: 'valor de Intervals.icu',
    estimated: 'valor de nuestra estimación',
  },
})

/**
 * The hint under a field, with its bounds already written. A pace is written
 * in the server's own forms (`PACE_FORM` and `CSS_FORM` in the backend's
 * pace.py), only a CSS taking a half second, with the mark the field takes in
 * the language (`words/typed.ts`).
 */
export const typingHintWords = catalog({
  en: {
    threshold_pace: (lowest: string, highest: string) =>
      `Minutes and two digits of seconds, like 4:05, from ${lowest} to ${highest}.`,
    css: (lowest: string, highest: string) =>
      `Minutes and two digits of seconds, like 1:40, or with a half second, like 1:40.5, from ${lowest} to ${highest}.`,
    wholeNumber: (lowest: string, highest: string) =>
      `A whole number from ${lowest} to ${highest}.`,
  },
  pt: {
    threshold_pace: (lowest, highest) =>
      `Minutos e dois dígitos de segundos, como 4:05, de ${lowest} a ${highest}.`,
    css: (lowest, highest) =>
      `Minutos e dois dígitos de segundos, como 1:40, ou com meio segundo, como 1:40,5, de ${lowest} a ${highest}.`,
    wholeNumber: (lowest, highest) =>
      `Um número inteiro de ${lowest} a ${highest}.`,
  },
  es: {
    threshold_pace: (lowest, highest) =>
      `Minutos y dos dígitos de segundos, como 4:05, de ${lowest} a ${highest}.`,
    css: (lowest, highest) =>
      `Minutos y dos dígitos de segundos, como 1:40, o con medio segundo, como 1:40,5, de ${lowest} a ${highest}.`,
    wholeNumber: (lowest, highest) =>
      `Un número entero de ${lowest} a ${highest}.`,
  },
})

/** The sports, as their groups of thresholds are headed: the English of `planSportWords`. */
export const SPORT_NAMES: Record<PracticedSport, string> = planSportWords.en

export const NAMES: Record<ThresholdKind, string> = thresholdKindWords.en

/** A threshold's name inside a sentence, after the sport whose it is. In English alone. */
export const SPOKEN: Record<ThresholdKind, string> = {
  ftp: 'FTP',
  lthr: 'LTHR',
  max_hr: 'maximum heart rate',
  threshold_pace: 'threshold pace',
  css: 'CSS',
}

export const UNITS: Record<ThresholdKind, string> = thresholdUnitWords.en

export const SOURCES: Record<ThresholdSource, string> = thresholdSourceWords.en

const hintIn = (
  words: WordsOf<typeof typingHintWords.en>,
  kind: ThresholdKind,
  lowest: number,
  highest: number,
) =>
  isPace(kind)
    ? words[kind](formatPace(lowest), formatPace(highest))
    : words.wholeNumber(String(lowest), String(highest))

/** The hint under the field of a marker goal's target, from the server's bounds. In English. */
export const typingHint = (
  kind: ThresholdKind,
  lowest: number,
  highest: number,
): string => hintIn(typingHintWords.en, kind, lowest, highest)

/** The hint under a field a value is typed in, from the server's bounds. */
export const typingHintNow = (
  kind: ThresholdKind,
  lowest: number,
  highest: number,
): string => hintIn(wordsNow(typingHintWords), kind, lowest, highest)

export const isPace = (kind: ThresholdKind): kind is PaceThresholdKind =>
  kind === 'threshold_pace' || kind === 'css'

/**
 * A value as it is shown: watts, beats per minute, or a pace per kilometre
 * or per 100 m. The pace's seconds are the server's; they are only written.
 */
export function written(kind: ThresholdKind, value: number): string {
  switch (kind) {
    case 'ftp':
      return formatWatts(value)
    case 'threshold_pace':
      return `${formatPace(value)}/km`
    case 'css':
      return `${formatPace(value)}/100 m`
    default:
      return formatHeartRate(value)
  }
}
