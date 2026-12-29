import { formatAsItIs } from '../../format'
import { catalog } from '../../words/catalog'
import { plural } from '../../words/intl'
import { pontos, puntos } from './checksWords'

/**
 * The data check of the grade-adjusted pace, and of the two loads worked out
 * from it. Which run agrees is the server's verdict. Shares come already
 * formatted; the points and the counts are the server's, as sent.
 */
export const gradeAdjustedPaceCheckWords = catalog({
  en: {
    heading: 'Data check: grade-adjusted pace',
    lede: (paceShare: string, loadShare: string, points: number) =>
      `Each run outdoors is compared with Intervals.icu's grade-adjusted pace: ours is the run's pace over our grade factor. Paces agree within ${paceShare} of Intervals.icu's. Where a run carries Intervals.icu's load from pace, our formula is worked out with the threshold pace Intervals.icu recorded on it, on the recorded distance and on the distance with our grade factor; loads agree within ${loadShare} or ${formatAsItIs(points)} points of Intervals.icu's, whichever is more. It is counted, and nothing is asked of it.`,
    /** The group of the three counts, for a screen reader, and their names. */
    counts: 'Grade-adjusted runs that agree with Intervals.icu',
    paces: 'Paces',
    loadsOnRecordedDistance: 'Loads on the recorded distance',
    loadsOnGradedDistance: 'Loads on the distance with our factor',
    pacesAgreeing: (agreeing: number, compared: number, share: string) =>
      `${agreeing} of ${compared} within ${share}`,
    noPaceCompared: 'No pace compared',
    noLoadCompared: 'No load compared',
    noneYet: 'No run to compare yet.',
    all: 'All runs compared',
    outside: 'Runs outside a tolerance',
    noneOutside: 'No run is outside a tolerance.',
    showOutside: 'Show only the runs outside a tolerance',
    showAll: (count: number) =>
      plural(count, {
        one: `Show all ${count} run`,
        other: `Show all ${count} runs`,
      }),
    /** The head of a column of names. */
    run: 'Run',
    paceDifference: 'Pace difference',
    gradeFactor: 'Grade factor',
    intervalsLoad: 'Intervals.icu load from pace',
    loadOnRecordedDistance: 'Load, recorded distance',
    loadOnGradedDistance: 'Load, distance with our factor',
    /**
     * In place of what a run does not carry: a pace, a load, how far the two
     * paces are apart, and whether they agree.
     */
    noPace: 'None',
    noLoad: 'None',
    noDifference: 'None',
    noVerdict: 'None',
  },
  pt: {
    heading: 'Conferência dos dados: ritmo ajustado à inclinação',
    lede: (paceShare, loadShare, points) =>
      `Cada corrida ao ar livre é comparada com o ritmo ajustado à inclinação do Intervals.icu: o nosso é o ritmo da corrida dividido pelo nosso fator de inclinação. Os ritmos condizem quando a diferença em relação ao do Intervals.icu não passa de ${paceShare}. Quando uma corrida traz a carga por ritmo do Intervals.icu, nossa fórmula usa o ritmo de limiar que o Intervals.icu registrou nela, uma vez com a distância registrada e outra com a distância ajustada pelo nosso fator de inclinação; as cargas condizem quando a diferença em relação à do Intervals.icu não passa de ${loadShare} ou de ${pontos(points)}, o que for maior. O resultado é contado, sem exigência de um mínimo.`,
    counts:
      'Corridas com ritmo ajustado à inclinação que condizem com o Intervals.icu',
    paces: 'Ritmos',
    loadsOnRecordedDistance: 'Cargas com a distância registrada',
    loadsOnGradedDistance: 'Cargas com a distância ajustada pelo nosso fator',
    pacesAgreeing: (agreeing, compared, share) =>
      `${agreeing} de ${compared} com diferença de até ${share}`,
    noPaceCompared: 'Nenhum ritmo comparado',
    noLoadCompared: 'Nenhuma carga comparada',
    noneYet: 'Ainda não há nenhuma corrida para comparar.',
    all: 'Todas as corridas comparadas',
    outside: 'Corridas fora de alguma tolerância',
    noneOutside: 'Nenhuma corrida está fora de nenhuma tolerância.',
    showOutside: 'Mostrar só as corridas fora de alguma tolerância',
    showAll: (count) =>
      plural(count, {
        one: `Mostrar ${count} corrida`,
        other: `Mostrar todas as ${count} corridas`,
      }),
    run: 'Corrida',
    paceDifference: 'Diferença de ritmo',
    gradeFactor: 'Fator de inclinação',
    intervalsLoad: 'Carga por ritmo do Intervals.icu',
    loadOnRecordedDistance: 'Carga, distância registrada',
    loadOnGradedDistance: 'Carga, distância ajustada pelo nosso fator',
    noPace: 'Nenhum',
    noLoad: 'Nenhuma',
    // "Nenhuma" of a difference would say that the two are equal.
    noDifference: 'Sem valor',
    noVerdict: 'Sem resultado',
  },
  es: {
    heading: 'Comprobación de datos: ritmo ajustado a la pendiente',
    lede: (paceShare, loadShare, points) =>
      `Cada sesión de carrera al aire libre se compara con el ritmo ajustado a la pendiente de Intervals.icu: el nuestro es el ritmo de la sesión dividido por nuestro factor de pendiente. Los ritmos concuerdan cuando la diferencia respecto al de Intervals.icu no pasa del ${paceShare}. Cuando una sesión trae la carga por ritmo de Intervals.icu, nuestra fórmula usa el ritmo umbral que Intervals.icu registró en ella, una vez con la distancia registrada y otra con la distancia ajustada por nuestro factor de pendiente; las cargas concuerdan cuando la diferencia respecto a la de Intervals.icu no pasa del ${loadShare} o de ${puntos(points)}, lo que sea mayor. El resultado se cuenta, sin exigir un mínimo.`,
    counts:
      'Sesiones de carrera con ritmo ajustado a la pendiente que concuerdan con Intervals.icu',
    paces: 'Ritmos',
    loadsOnRecordedDistance: 'Cargas con la distancia registrada',
    loadsOnGradedDistance:
      'Cargas con la distancia ajustada por nuestro factor',
    pacesAgreeing: (agreeing, compared, share) =>
      `${agreeing} de ${compared} con una diferencia de hasta un ${share}`,
    noPaceCompared: 'Ningún ritmo comparado',
    noLoadCompared: 'Ninguna carga comparada',
    noneYet: 'Aún no hay ninguna sesión de carrera que comparar.',
    all: 'Todas las sesiones de carrera comparadas',
    outside: 'Sesiones de carrera fuera de alguna tolerancia',
    noneOutside: 'Ninguna sesión de carrera está fuera de ninguna tolerancia.',
    showOutside:
      'Mostrar solo las sesiones de carrera fuera de alguna tolerancia',
    showAll: (count) =>
      plural(count, {
        one: `Mostrar ${count} sesión de carrera`,
        other: `Mostrar las ${count} sesiones de carrera`,
      }),
    run: 'Sesión de carrera',
    paceDifference: 'Diferencia de ritmo',
    gradeFactor: 'Factor de pendiente',
    intervalsLoad: 'Carga por ritmo de Intervals.icu',
    loadOnRecordedDistance: 'Carga, distancia registrada',
    loadOnGradedDistance: 'Carga, distancia ajustada por nuestro factor',
    noPace: 'Ninguno',
    noLoad: 'Ninguna',
    noDifference: 'Sin valor',
    noVerdict: 'Sin resultado',
  },
})
