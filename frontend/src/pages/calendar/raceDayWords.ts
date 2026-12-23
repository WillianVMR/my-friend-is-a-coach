import { catalog } from '../../words/catalog'
import { sessionSportWords } from '../planning/sessionWords'

/**
 * The sport of a leg of a race and of its warm-up. The server's sentences call
 * a race's ride "a bike", not the "pedal" of a session.
 */
export const raceSportWords = catalog({
  en: sessionSportWords.en,
  pt: { ...sessionSportWords.pt, bike: 'Bike' },
  es: sessionSportWords.es,
})

/** A threshold that is not set, as `raceDayWords.setIn` lists it. */
export const missingThresholdWords = catalog({
  en: {
    ftp: 'the FTP',
    lthr: "the bike's LTHR",
    threshold_pace: "the run's threshold pace",
    run_lthr: "the run's LTHR",
    css: 'the CSS',
  },
  pt: {
    ftp: 'o FTP',
    lthr: 'o LTHR da bike',
    threshold_pace: 'o ritmo de limiar da corrida',
    run_lthr: 'o LTHR da corrida',
    css: 'o CSS',
  },
  es: {
    ftp: 'el FTP',
    lthr: 'el LTHR de la bici',
    threshold_pace: 'el ritmo umbral de la carrera a pie',
    run_lthr: 'el LTHR de la carrera a pie',
    css: 'el CSS',
  },
})

/** The page of an event's race day. Numbers and times come formatted. */
export const raceDayWords = catalog({
  en: {
    raceDay: 'Race day',
    /** Two headings by how many there are, a number they do not say. */
    legs: (count: number) => (count === 1 ? 'The race' : 'The legs'),
    warmups: (count: number) => (count === 1 ? 'Warm-up' : 'Warm-ups'),
    /** `planning` is the name of that screen. */
    publishFrom: (planning: string) =>
      `Publish to Intervals.icu from ${planning}`,
    range: 'Range',
    /** In place of the range. */
    notWorkedOut: 'Not worked out',
    /** Before the share or the offset the range comes from. */
    from: 'From',
    powerEquivalent: 'Power equivalent',
    /** The same inside the line of a step. */
    power: (power: string) => `power ${power}`,
    cssOffset: (offset: string) => `CSS ${offset} per 100 m`,
    shareOfRunLthr: (share: string) => `${share} of the run's LTHR`,
    time: 'Time',
    timeRange: (fast: string, slow: string) => `${fast} to ${slow}`,
    /** Of a leg, after the server's sentence of whether it is sent. */
    lastSent: (when: string) => `Last sent on ${when}.`,
    /** `list` is of `missingThresholdWords`; `settings` is the name of that screen. */
    setIn: (list: string, settings: string) => `Set ${list} in ${settings}`,
  },
  pt: {
    raceDay: 'Dia da prova',
    legs: (count) => (count === 1 ? 'A prova' : 'Os trechos'),
    warmups: (count) => (count === 1 ? 'Aquecimento' : 'Aquecimentos'),
    publishFrom: (planning) =>
      `Publicar no Intervals.icu a partir de ${planning}`,
    range: 'Faixa',
    notWorkedOut: 'Não calculada',
    from: 'A partir de',
    powerEquivalent: 'Equivalente em potência',
    power: (power) => `potência ${power}`,
    cssOffset: (offset) => `CSS ${offset} por 100 m`,
    shareOfRunLthr: (share) => `${share} do LTHR da corrida`,
    time: 'Tempo',
    timeRange: (fast, slow) => `${fast} a ${slow}`,
    lastSent: (when) => `Enviado pela última vez em ${when}.`,
    setIn: (list, settings) => `Definir ${list} em ${settings}`,
  },
  es: {
    raceDay: 'Día de la prueba',
    legs: (count) => (count === 1 ? 'La prueba' : 'Los segmentos'),
    warmups: (count) => (count === 1 ? 'Calentamiento' : 'Calentamientos'),
    publishFrom: (planning) => `Publicar en Intervals.icu desde ${planning}`,
    range: 'Rango',
    notWorkedOut: 'No calculado',
    from: 'A partir de',
    powerEquivalent: 'Equivalente en potencia',
    power: (power) => `potencia ${power}`,
    cssOffset: (offset) => `CSS ${offset} por 100 m`,
    shareOfRunLthr: (share) => `${share} del LTHR de la carrera a pie`,
    time: 'Tiempo',
    timeRange: (fast, slow) => `${fast} a ${slow}`,
    lastSent: (when) => `Enviado por última vez el ${when}.`,
    setIn: (list, settings) => `Definir ${list} en ${settings}`,
  },
})
