import { formatAsItIs } from '../../format'
import { catalog } from '../../words/catalog'
import { plural } from '../../words/intl'
import { pontos, puntos } from './checksWords'

/**
 * The data check of the runs and swims: our load beside Intervals.icu's from
 * pace. Which one agrees is the server's verdict. Shares come already
 * formatted; the points and the counts are the server's, as sent.
 *
 * Portuguese says "treinos de corrida e de natação" of the two together, so
 * that one gender serves both.
 */
export const runsAndSwimsCheckWords = catalog({
  en: {
    heading: 'Data check: runs and swims',
    lede: (share: string, points: number) =>
      `Each run and swim is compared with Intervals.icu's load from pace, our formula worked out with the threshold pace Intervals.icu recorded on it, so that what is compared is the formula. Load agrees within ${share} or ${formatAsItIs(points)} points of Intervals.icu's, whichever is more. It is counted, and nothing is asked of it.`,
    notTrainingLoad:
      "Intervals.icu's training load for runs and swims is worked out from heart rate, a different formula, so it is not what is compared here.",
    /** How many of those compared have a load on the other screens from another threshold. */
    onAnotherThreshold: (count: number) =>
      count === 0
        ? 'No run or swim compared uses another threshold pace or CSS of yours.'
        : plural(count, {
            one: `${count} run or swim compared uses another threshold pace or CSS of yours.`,
            other: `${count} runs and swims compared use another threshold pace or CSS of yours.`,
          }),
    /** The group of the two counts, for a screen reader. */
    counts: 'Runs and swims that agree with Intervals.icu',
    noneYet: 'No run or swim to compare yet.',
    all: 'All runs and swims compared',
    outside: 'Runs and swims outside the tolerance',
    noneOutside: 'No run or swim is outside the tolerance.',
    showOutside: 'Show only the runs and swims outside the tolerance',
    showAll: (count: number) =>
      plural(count, {
        one: `Show all ${count} run or swim`,
        other: `Show all ${count} runs and swims`,
      }),
    /** Over Intervals.icu's load. */
    intervalsFromPace: 'Intervals.icu, from pace',
  },
  pt: {
    heading: 'Conferência dos dados: corrida e natação',
    lede: (share, points) =>
      `A carga de cada treino de corrida ou de natação é comparada com a carga por ritmo do Intervals.icu. Nossa fórmula usa o ritmo de limiar que o Intervals.icu registrou no treino, para que o que se compara seja a fórmula. A carga condiz quando a diferença em relação à do Intervals.icu não passa de ${share} ou de ${pontos(points)}, o que for maior. O resultado é contado, sem exigência de um mínimo.`,
    notTrainingLoad:
      'A carga de treino do Intervals.icu para corrida e natação é calculada a partir da frequência cardíaca, uma fórmula diferente, por isso não é ela que se compara aqui.',
    onAnotherThreshold: (count) =>
      count === 0
        ? 'Nenhum treino de corrida ou de natação comparado usa outro ritmo de limiar ou CSS seu.'
        : plural(count, {
            one: `${count} treino de corrida ou de natação comparado usa outro ritmo de limiar ou CSS seu.`,
            other: `${count} treinos de corrida e de natação comparados usam outro ritmo de limiar ou CSS seu.`,
          }),
    counts: 'Treinos de corrida e de natação que condizem com o Intervals.icu',
    noneYet:
      'Ainda não há nenhum treino de corrida ou de natação para comparar.',
    all: 'Todos os treinos de corrida e de natação comparados',
    outside: 'Treinos de corrida e de natação fora da tolerância',
    noneOutside:
      'Nenhum treino de corrida ou de natação está fora da tolerância.',
    showOutside:
      'Mostrar só os treinos de corrida e de natação fora da tolerância',
    showAll: (count) =>
      plural(count, {
        one: `Mostrar ${count} treino de corrida ou de natação`,
        other: `Mostrar todos os ${count} treinos de corrida e de natação`,
      }),
    intervalsFromPace: 'Intervals.icu, por ritmo',
  },
  es: {
    heading: 'Comprobación de datos: carrera y natación',
    lede: (share, points) =>
      `La carga de cada sesión de carrera o de natación se compara con la carga por ritmo de Intervals.icu. Nuestra fórmula usa el ritmo umbral que Intervals.icu registró en la sesión, para que lo que se compare sea la fórmula. La carga concuerda cuando la diferencia respecto a la de Intervals.icu no pasa del ${share} o de ${puntos(points)}, lo que sea mayor. El resultado se cuenta, sin exigir un mínimo.`,
    notTrainingLoad:
      'La carga de entrenamiento de Intervals.icu para carrera y natación se calcula a partir de la frecuencia cardíaca, una fórmula distinta, por eso no es la que se compara aquí.',
    onAnotherThreshold: (count) =>
      count === 0
        ? 'Ninguna sesión de carrera o de natación comparada usa otro ritmo umbral o CSS tuyo.'
        : plural(count, {
            one: `${count} sesión de carrera o de natación comparada usa otro ritmo umbral o CSS tuyo.`,
            other: `${count} sesiones de carrera y de natación comparadas usan otro ritmo umbral o CSS tuyo.`,
          }),
    counts:
      'Sesiones de carrera y de natación que concuerdan con Intervals.icu',
    noneYet: 'Aún no hay ninguna sesión de carrera o de natación que comparar.',
    all: 'Todas las sesiones de carrera y de natación comparadas',
    outside: 'Sesiones de carrera y de natación fuera de la tolerancia',
    noneOutside:
      'Ninguna sesión de carrera o de natación está fuera de la tolerancia.',
    showOutside:
      'Mostrar solo las sesiones de carrera y de natación fuera de la tolerancia',
    showAll: (count) =>
      plural(count, {
        one: `Mostrar ${count} sesión de carrera o de natación`,
        other: `Mostrar las ${count} sesiones de carrera y de natación`,
      }),
    intervalsFromPace: 'Intervals.icu, por ritmo',
  },
})
