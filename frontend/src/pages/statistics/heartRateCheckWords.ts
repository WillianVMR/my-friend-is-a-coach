import { formatAsItIs } from '../../format'
import { catalog } from '../../words/catalog'
import { plural } from '../../words/intl'
import { pontos, puntos } from './checksWords'

/**
 * The data check of the heart-rate loads. Which activity agrees is the
 * server's verdict. Shares come already formatted; the points and the counts
 * are the server's, as sent.
 */
export const heartRateCheckWords = catalog({
  en: {
    heading: 'Data check: heart-rate load',
    lede: (share: string, points: number) =>
      `Each activity with a heart-rate load of Intervals.icu's is compared with ours, our formula worked out with the LTHR, maximum and resting heart rate Intervals.icu recorded on it, so that what is compared is the formula. Load agrees within ${share} or ${formatAsItIs(points)} points of Intervals.icu's, whichever is more. It is counted, and nothing is asked of it.`,
    /** `settings` is the name of that screen. */
    noWeighting: (settings: string) =>
      `Nothing is compared until the heart-rate weighting is set under ${settings}.`,
    /** How many of those compared have a load on the other screens from other heart rates. */
    onOtherHeartRates: (count: number) =>
      count === 0
        ? 'No activity compared uses another LTHR or maximum heart rate of yours.'
        : plural(count, {
            one: `${count} activity compared uses another LTHR or maximum heart rate of yours.`,
            other: `${count} activities compared use another LTHR or maximum heart rate of yours.`,
          }),
    /** The group of the counts, for a screen reader. */
    counts: 'Heart-rate loads that agree with Intervals.icu',
    ridesWithPower: 'Rides with power',
    outdoorRides: 'Outdoor rides',
    otherActivities: 'Other activities',
    noRideWithPowerCompared: 'No ride with power compared',
    noOutdoorRideCompared: 'No outdoor ride compared',
    noOtherActivityCompared: 'No other activity compared',
    noneYet:
      "No activity with a heart-rate load of Intervals.icu's to compare yet.",
    all: 'All heart-rate loads compared',
    outside: 'Heart-rate loads outside the tolerance',
    noneOutside: 'No activity is outside the tolerance.',
    showOutside: 'Show only the activities outside the tolerance',
    showAll: (count: number) =>
      plural(count, {
        one: `Show all ${count} activity`,
        other: `Show all ${count} activities`,
      }),
    /** Over Intervals.icu's load. */
    intervalsFromHeartRate: 'Intervals.icu, from heart rate',
    /** The kinds of one activity; a run and a swim are Volume's. */
    rideWithPower: 'Ride with power',
    outdoorRide: 'Outdoor ride',
    other: 'Other',
  },
  pt: {
    heading: 'Conferência dos dados: carga por frequência cardíaca',
    lede: (share, points) =>
      `Em cada atividade com uma carga por frequência cardíaca do Intervals.icu, essa carga é comparada com a nossa. Nossa fórmula usa o LTHR e as frequências cardíacas máxima e em repouso que o Intervals.icu registrou na atividade, para que o que se compara seja a fórmula. A carga condiz quando a diferença em relação à do Intervals.icu não passa de ${share} ou de ${pontos(points)}, o que for maior. O resultado é contado, sem exigência de um mínimo.`,
    noWeighting: (settings) =>
      `Nada é comparado até que a ponderação da frequência cardíaca seja definida em ${settings}.`,
    onOtherHeartRates: (count) =>
      count === 0
        ? 'Nenhuma atividade comparada usa outro LTHR seu ou outra frequência cardíaca máxima sua.'
        : plural(count, {
            one: `${count} atividade comparada usa outro LTHR seu ou outra frequência cardíaca máxima sua.`,
            other: `${count} atividades comparadas usam outro LTHR seu ou outra frequência cardíaca máxima sua.`,
          }),
    counts: 'Cargas por frequência cardíaca que condizem com o Intervals.icu',
    ridesWithPower: 'Pedais com potência',
    outdoorRides: 'Pedais ao ar livre',
    otherActivities: 'Outras atividades',
    noRideWithPowerCompared: 'Nenhum pedal com potência comparado',
    noOutdoorRideCompared: 'Nenhum pedal ao ar livre comparado',
    noOtherActivityCompared: 'Nenhuma outra atividade comparada',
    noneYet:
      'Ainda não há nenhuma atividade com carga por frequência cardíaca do Intervals.icu para comparar.',
    all: 'Todas as cargas por frequência cardíaca comparadas',
    outside: 'Cargas por frequência cardíaca fora da tolerância',
    noneOutside: 'Nenhuma atividade está fora da tolerância.',
    showOutside: 'Mostrar só as atividades fora da tolerância',
    showAll: (count) =>
      plural(count, {
        one: `Mostrar ${count} atividade`,
        other: `Mostrar todas as ${count} atividades`,
      }),
    intervalsFromHeartRate: 'Intervals.icu, por frequência cardíaca',
    rideWithPower: 'Pedal com potência',
    outdoorRide: 'Pedal ao ar livre',
    other: 'Outra',
  },
  es: {
    heading: 'Comprobación de datos: carga por frecuencia cardíaca',
    lede: (share, points) =>
      `En cada actividad con una carga por frecuencia cardíaca de Intervals.icu, esa carga se compara con la nuestra. Nuestra fórmula usa el LTHR y las frecuencias cardíacas máxima y en reposo que Intervals.icu registró en la actividad, para que lo que se compare sea la fórmula. La carga concuerda cuando la diferencia respecto a la de Intervals.icu no pasa del ${share} o de ${puntos(points)}, lo que sea mayor. El resultado se cuenta, sin exigir un mínimo.`,
    noWeighting: (settings) =>
      `No se compara nada hasta que la ponderación de la frecuencia cardíaca esté definida en ${settings}.`,
    onOtherHeartRates: (count) =>
      count === 0
        ? 'Ninguna actividad comparada usa otro LTHR tuyo u otra frecuencia cardíaca máxima tuya.'
        : plural(count, {
            one: `${count} actividad comparada usa otro LTHR tuyo u otra frecuencia cardíaca máxima tuya.`,
            other: `${count} actividades comparadas usan otro LTHR tuyo u otra frecuencia cardíaca máxima tuya.`,
          }),
    counts: 'Cargas por frecuencia cardíaca que concuerdan con Intervals.icu',
    ridesWithPower: 'Sesiones en bici con potencia',
    outdoorRides: 'Salidas en bici al aire libre',
    otherActivities: 'Otras actividades',
    noRideWithPowerCompared: 'Ninguna sesión en bici con potencia comparada',
    noOutdoorRideCompared: 'Ninguna salida en bici al aire libre comparada',
    noOtherActivityCompared: 'Ninguna otra actividad comparada',
    noneYet:
      'Aún no hay ninguna actividad con carga por frecuencia cardíaca de Intervals.icu que comparar.',
    all: 'Todas las cargas por frecuencia cardíaca comparadas',
    outside: 'Cargas por frecuencia cardíaca fuera de la tolerancia',
    noneOutside: 'Ninguna actividad está fuera de la tolerancia.',
    showOutside: 'Mostrar solo las actividades fuera de la tolerancia',
    showAll: (count) =>
      plural(count, {
        one: `Mostrar ${count} actividad`,
        other: `Mostrar las ${count} actividades`,
      }),
    intervalsFromHeartRate: 'Intervals.icu, por frecuencia cardíaca',
    rideWithPower: 'Sesión en bici con potencia',
    outdoorRide: 'Salida en bici al aire libre',
    other: 'Otra',
  },
})
