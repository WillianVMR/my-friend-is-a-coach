import { catalog } from '../../words/catalog'
import { plural } from '../../words/intl'

/** What was recorded of an activity, drawn on its page (spec 4.1). */
export const recordingWords = catalog({
  en: {
    recording: 'Recording',
    power: 'Power',
    pace: 'Pace',
    heartRate: 'Heart rate',
    altitude: 'Altitude',
    distance: 'Distance',
    /** Beside a point's average. `value` is already formatted: a power or a heart rate. */
    highest: (value: string) => `highest ${value}`,
    /** The same beside a pace. */
    fastest: (value: string) => `fastest ${value}`,
    /** A moment on the recording's clock, over the numbers of that moment. */
    at: (time: string) => `At ${time}`,
    /** Read out in the place of a number that is not there. */
    noReading: 'no reading',
    momentShown: 'Moment shown in the charts',
    /** How to read the charts, by what the fainter lines are, if there are any. */
    pointsWithHighest: (seconds: number) =>
      `Each point of the charts stands for ${seconds} ${plural(seconds, { one: 'second', other: 'seconds' })}: its average, and the highest as the fainter line.`,
    pointsWithFastest: (seconds: number) =>
      `Each point of the charts stands for ${seconds} ${plural(seconds, { one: 'second', other: 'seconds' })}: its average, and the fastest as the fainter line.`,
    pointsWithBoth: (seconds: number) =>
      `Each point of the charts stands for ${seconds} ${plural(seconds, { one: 'second', other: 'seconds' })}: its average, and as the fainter line the fastest pace and the highest heart rate.`,
    breaks: 'A break in a line is a pause or a stretch with no reading.',
    hatched: 'Hatched stretches are flagged in the recording, listed below.',
    showTable: 'Show as table',
    hideTable: 'Hide the table',
    pointByPoint: 'The recording, point by point',
    /** The heads of that table's columns, where they are not the names above. */
    time: 'Time',
    heartRateColumn: 'Heart rate',
    highestPower: 'Highest power',
    highestHeartRate: 'Highest heart rate',
    fastestPace: 'Fastest pace',
  },
  pt: {
    recording: 'Registro',
    power: 'Potência',
    pace: 'Ritmo',
    heartRate: 'Frequência cardíaca',
    altitude: 'Altitude',
    distance: 'Distância',
    highest: (value) => `máxima ${value}`,
    fastest: (value) => `mais rápido ${value}`,
    at: (time) => `Aos ${time}`,
    noReading: 'sem leitura',
    momentShown: 'Momento mostrado nos gráficos',
    pointsWithHighest: (seconds) =>
      `Cada ponto dos gráficos representa ${seconds} ${plural(seconds, { one: 'segundo', other: 'segundos' })}: a média e, na linha mais clara, o valor mais alto.`,
    pointsWithFastest: (seconds) =>
      `Cada ponto dos gráficos representa ${seconds} ${plural(seconds, { one: 'segundo', other: 'segundos' })}: a média e, na linha mais clara, o mais rápido.`,
    pointsWithBoth: (seconds) =>
      `Cada ponto dos gráficos representa ${seconds} ${plural(seconds, { one: 'segundo', other: 'segundos' })}: a média e, na linha mais clara, o ritmo mais rápido e a frequência cardíaca mais alta.`,
    breaks: 'Uma interrupção na linha é uma pausa ou um trecho sem leitura.',
    hatched:
      'Os trechos hachurados estão sinalizados no registro, listados abaixo.',
    showTable: 'Mostrar como tabela',
    hideTable: 'Ocultar a tabela',
    pointByPoint: 'O registro, ponto a ponto',
    time: 'Tempo',
    heartRateColumn: 'FC',
    highestPower: 'Potência máxima',
    highestHeartRate: 'FC máxima',
    fastestPace: 'Ritmo mais rápido',
  },
  es: {
    recording: 'Registro',
    power: 'Potencia',
    pace: 'Ritmo',
    heartRate: 'Frecuencia cardíaca',
    altitude: 'Altitud',
    distance: 'Distancia',
    highest: (value) => `máxima ${value}`,
    fastest: (value) => `más rápido ${value}`,
    at: (time) => `A los ${time}`,
    noReading: 'sin lectura',
    momentShown: 'Momento mostrado en los gráficos',
    pointsWithHighest: (seconds) =>
      `Cada punto de los gráficos representa ${seconds} ${plural(seconds, { one: 'segundo', other: 'segundos' })}: la media y, en la línea más clara, el valor más alto.`,
    pointsWithFastest: (seconds) =>
      `Cada punto de los gráficos representa ${seconds} ${plural(seconds, { one: 'segundo', other: 'segundos' })}: la media y, en la línea más clara, el más rápido.`,
    pointsWithBoth: (seconds) =>
      `Cada punto de los gráficos representa ${seconds} ${plural(seconds, { one: 'segundo', other: 'segundos' })}: la media y, en la línea más clara, el ritmo más rápido y la frecuencia cardíaca más alta.`,
    breaks: 'Un corte en la línea es una pausa o un tramo sin lectura.',
    hatched:
      'Los tramos rayados están señalados en el registro, listados abajo.',
    showTable: 'Mostrar como tabla',
    hideTable: 'Ocultar la tabla',
    pointByPoint: 'El registro, punto a punto',
    time: 'Tiempo',
    heartRateColumn: 'FC',
    highestPower: 'Potencia máxima',
    highestHeartRate: 'FC máxima',
    fastestPace: 'Ritmo más rápido',
  },
})
