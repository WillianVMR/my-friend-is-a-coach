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

/**
 * The repeats of a key session one by one, under those charts: the table's
 * heads, its cells and the notes under it. How a held value stands against
 * its range, and "Not measured.", are `matchedWords`', as on the page of the
 * planned session. Lengths, ranges and beats come formatted.
 */
export const repeatsWords = catalog({
  en: {
    repeats: 'Repeats',
    /** The heads of the columns. */
    repeat: 'Repeat',
    held: 'Held',
    sinceTheFirst: 'Since the first',
    heartRateAtEnd: 'Heart rate at the end',
    target: 'Target',
    onTheClock: 'On the clock',
    /** Which repeat a row is, and the same where the session has more than one block. */
    place: (number: number, of: number) => `${number} of ${of}`,
    placeInBlock: (block: number, number: number, of: number) =>
      `Block ${block}, ${number} of ${of}`,
    /** A work step outside a block. */
    work: 'Work',
    /** A moment to another, as the charts' clock writes them. */
    fromTo: (start: string, end: string) => `${start}–${end}`,
    /** Read out in the place of a dash. */
    none: 'none',
    notFound: 'Not found on the recording.',
    /** The mark of a row. The note under the table starts with the same word. */
    flagged: 'Flagged',
    flaggedNote:
      'Flagged: a check does not trust part of that repeat. Its numbers are as recorded.',
    atEndNote: (seconds: number) =>
      `Heart rate at the end is the average of the last ${seconds} ${plural(seconds, { one: 'second', other: 'seconds' })} of each repeat.`,
    /** `length` is the shortest repeat that is given a rise. */
    riseNote: (length: string) =>
      `The rise since the first repeat is given for repeats of ${length} or longer.`,
    /** Under the charts, when boxes are drawn. */
    boxes:
      'The shaded boxes are the planned work: each as tall as its target range, placed where the work was done.',
  },
  pt: {
    repeats: 'Tiros',
    repeat: 'Tiro',
    held: 'Mantido',
    sinceTheFirst: 'Desde o primeiro',
    heartRateAtEnd: 'FC no fim',
    target: 'Alvo',
    onTheClock: 'No relógio',
    place: (number, of) => `${number} de ${of}`,
    placeInBlock: (block, number, of) => `Bloco ${block}, ${number} de ${of}`,
    work: 'Esforço',
    fromTo: (start, end) => `${start}–${end}`,
    none: 'sem valor',
    notFound: 'Não encontrado no registro.',
    flagged: 'Sinalizado',
    flaggedNote:
      'Sinalizado: uma verificação não confia em parte desse tiro. Os números estão como foram registrados.',
    atEndNote: (seconds) =>
      `A frequência cardíaca no fim é a média ${plural(seconds, { one: 'do último segundo', other: `dos últimos ${seconds} segundos` })} de cada tiro.`,
    riseNote: (length) =>
      `A subida desde o primeiro tiro é dada para tiros de ${length} ou mais.`,
    boxes:
      'As caixas sombreadas são o esforço planejado: cada uma tem a altura da faixa do alvo e fica onde o esforço foi feito.',
  },
  es: {
    repeats: 'Series',
    repeat: 'Serie',
    held: 'Mantenido',
    sinceTheFirst: 'Desde la primera',
    heartRateAtEnd: 'FC al final',
    target: 'Objetivo',
    onTheClock: 'En el reloj',
    place: (number, of) => `${number} de ${of}`,
    placeInBlock: (block, number, of) => `Bloque ${block}, ${number} de ${of}`,
    work: 'Trabajo',
    fromTo: (start, end) => `${start}–${end}`,
    none: 'sin valor',
    notFound: 'No se encontró en el registro.',
    flagged: 'Señalada',
    flaggedNote:
      'Señalada: una comprobación no confía en parte de esa serie. Sus números están como se registraron.',
    atEndNote: (seconds) =>
      `La frecuencia cardíaca al final es la media ${plural(seconds, { one: 'del último segundo', other: `de los últimos ${seconds} segundos` })} de cada serie.`,
    riseNote: (length) =>
      `La subida desde la primera serie se da para series de ${length} o más.`,
    boxes:
      'Los recuadros sombreados son el trabajo planificado: cada uno tiene la altura de su rango objetivo y está donde se hizo el trabajo.',
  },
})
