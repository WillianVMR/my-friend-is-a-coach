import type {
  Goal,
  GoalMarker,
  PracticedSport,
  TriathlonLegs,
} from '../../api/types'
import { catalog, wordsNow } from '../../words/catalog'
import { plural } from '../../words/intl'
import { raiseMarkerWords } from '../planning/planWords'
import { standingAlone } from '../planning/words'
import { thresholdNameWords } from './thresholdWords'

/**
 * The words of a goal that its section on Settings and its two forms share
 * (spec 3.2). Those of the section alone are in `goalSectionWords.tsx`, those
 * of the forms in `goalFormWords.ts`, and the disciplines and the formats,
 * which the page of a race day says too, in `eventWords.ts`.
 */

/** What names both the button that opens a form and the form. */
export const setGoalWords = catalog({
  en: { event: 'Set an event', marker: 'Set a marker goal' },
  pt: {
    event: 'Definir uma prova',
    marker: 'Definir um objetivo de limiar',
  },
  es: {
    event: 'Definir una prueba',
    marker: 'Definir un objetivo de umbral',
  },
})

/** The parts of an event, as its figures and the fields of its form name them. */
export const eventPartWords = catalog({
  en: {
    day: 'Day',
    discipline: 'Discipline',
    format: 'Format',
    duration: 'Duration',
    priority: 'Priority',
  },
  pt: {
    day: 'Dia',
    discipline: 'Modalidade',
    format: 'Formato',
    duration: 'Duração',
    priority: 'Prioridade',
  },
  es: {
    day: 'Día',
    discipline: 'Disciplina',
    format: 'Formato',
    duration: 'Duración',
    priority: 'Prioridad',
  },
})

/** A triathlon's legs, in race order. */
export const LEGS: readonly (keyof TriathlonLegs)[] = [
  'swim_km',
  'bike_km',
  'run_km',
]

/** A leg with its distance, inside a line. The distance comes with its unit. */
export const legInLineWords = catalog({
  en: {
    swim_km: (distance: string) => `swim ${distance}`,
    bike_km: (distance: string) => `ride ${distance}`,
    run_km: (distance: string) => `run ${distance}`,
  },
  pt: {
    swim_km: (distance) => `natação ${distance}`,
    bike_km: (distance) => `bike ${distance}`,
    run_km: (distance) => `corrida ${distance}`,
  },
  es: {
    swim_km: (distance) => `natación ${distance}`,
    bike_km: (distance) => `bici ${distance}`,
    run_km: (distance) => `carrera a pie ${distance}`,
  },
})

/** A marker goal's name, by its threshold: "Raise your FTP". Planning says it in the same words. */
export const markerName = (marker: GoalMarker) =>
  standingAlone(wordsNow(raiseMarkerWords)[marker])

/** A B event's lighter days, a clause of a line or of a figure. */
export const lighterDaysWords = catalog({
  en: {
    before: (days: number) =>
      plural(days, {
        one: `${days} lighter day before`,
        other: `${days} lighter days before`,
      }),
  },
  pt: {
    before: (days) =>
      plural(days, {
        one: `${days} dia mais leve antes`,
        other: `${days} dias mais leves antes`,
      }),
  },
  es: {
    before: (days) =>
      plural(days, {
        one: `${days} día más suave antes`,
        other: `${days} días más suaves antes`,
      }),
  },
})

/** A threshold a marker goal may raise, with the sport whose it is, as the form offers it. */
export const markerChoiceWords = catalog({
  en: {
    ftp: 'FTP (Bike)',
    threshold_pace: 'Threshold pace (Run)',
    css: 'CSS (Swim)',
  },
  pt: {
    ftp: thresholdNameWords.pt.bike_ftp,
    threshold_pace: thresholdNameWords.pt.run_threshold_pace,
    css: thresholdNameWords.pt.swim_css,
  },
  es: {
    ftp: thresholdNameWords.es.bike_ftp,
    threshold_pace: thresholdNameWords.es.run_threshold_pace,
    css: thresholdNameWords.es.swim_css,
  },
})

/**
 * What a line under a goal says when its sports are not all the profile's, a
 * sentence for each choice of sports. In Portuguese and Spanish the sports
 * after "não" and "no" are joined by "nem" and "ni".
 */
export const notPracticedWords = catalog({
  en: {
    bike: 'Your profile does not name the bike. The plan trains the sports of your profile.',
    run: 'Your profile does not name the run. The plan trains the sports of your profile.',
    swim: 'Your profile does not name the swim. The plan trains the sports of your profile.',
    bike_run:
      'Your profile does not name the bike and the run. The plan trains the sports of your profile.',
    bike_swim:
      'Your profile does not name the bike and the swim. The plan trains the sports of your profile.',
    run_swim:
      'Your profile does not name the run and the swim. The plan trains the sports of your profile.',
    bike_run_swim:
      'Your profile does not name the bike, the run and the swim. The plan trains the sports of your profile.',
  },
  pt: {
    bike: 'Seu perfil não inclui a bike. O plano é feito para os esportes do seu perfil.',
    run: 'Seu perfil não inclui a corrida. O plano é feito para os esportes do seu perfil.',
    swim: 'Seu perfil não inclui a natação. O plano é feito para os esportes do seu perfil.',
    bike_run:
      'Seu perfil não inclui a bike nem a corrida. O plano é feito para os esportes do seu perfil.',
    bike_swim:
      'Seu perfil não inclui a bike nem a natação. O plano é feito para os esportes do seu perfil.',
    run_swim:
      'Seu perfil não inclui a corrida nem a natação. O plano é feito para os esportes do seu perfil.',
    bike_run_swim:
      'Seu perfil não inclui a bike, a corrida nem a natação. O plano é feito para os esportes do seu perfil.',
  },
  es: {
    bike: 'Tu perfil no incluye la bici. El plan se hace para los deportes de tu perfil.',
    run: 'Tu perfil no incluye la carrera a pie. El plan se hace para los deportes de tu perfil.',
    swim: 'Tu perfil no incluye la natación. El plan se hace para los deportes de tu perfil.',
    bike_run:
      'Tu perfil no incluye la bici ni la carrera a pie. El plan se hace para los deportes de tu perfil.',
    bike_swim:
      'Tu perfil no incluye la bici ni la natación. El plan se hace para los deportes de tu perfil.',
    run_swim:
      'Tu perfil no incluye la carrera a pie ni la natación. El plan se hace para los deportes de tu perfil.',
    bike_run_swim:
      'Tu perfil no incluye la bici, la carrera a pie ni la natación. El plan se hace para los deportes de tu perfil.',
  },
})

/** The order the server lists a goal's sports in, which is that of the keys above. */
const SPORTS: readonly PracticedSport[] = ['bike', 'run', 'swim']

/** The sentence of `notPracticedWords` for the sports the server lists, or null when it lists none. */
export function notPracticedSentence(
  sports: Goal['not_practiced'],
): string | null {
  if (sports.length === 0) return null
  const key = SPORTS.filter((sport) => sports.includes(sport)).join('_')
  return wordsNow(notPracticedWords)[key as keyof typeof notPracticedWords.en]
}
