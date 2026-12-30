import { catalog } from '../../words/catalog'
import { listOf, plural } from '../../words/intl'

/** What was recorded of an activity, drawn on its page (spec 4.1). */
export const recordingWords = catalog({
  en: {
    recording: 'Recording',
    power: 'Power',
    pace: 'Pace',
    heartRate: 'Heart rate',
    altitude: 'Altitude',
    /** The altitude over the road's distance, a chart of its own. */
    profile: 'Altitude profile',
    gradient: 'Gradient',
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
    /** Under the charts, when the profile is among them. */
    profileNote:
      'The altitude profile runs over distance, so the line is steeper where the road is steeper. The altitude chart above it runs over time.',
    /** `length` comes formatted: the metres the server read the gradient over. */
    gradientNote: (length: string) =>
      `The gradient at a point is read over a stretch of ${length} of road with the point in its middle.`,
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
    profile: 'Perfil de altitude',
    gradient: 'Inclinação',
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
    profileNote:
      'O perfil de altitude é traçado pela distância, por isso a linha fica mais inclinada onde o percurso é mais íngreme. O gráfico de altitude acima dele é traçado pelo tempo.',
    gradientNote: (length) =>
      `A inclinação em cada ponto é medida em um trecho de ${length} do percurso, com o ponto no meio.`,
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
    profile: 'Perfil de altitud',
    gradient: 'Pendiente',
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
    profileNote:
      'El perfil de altitud sigue la distancia, por eso la línea se inclina más donde el recorrido es más empinado. El gráfico de altitud de arriba sigue el tiempo.',
    gradientNote: (length) =>
      `La pendiente en cada punto se mide sobre un tramo de ${length} de recorrido centrado en él.`,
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
    sinceTheFirst: 'Heart rate since the first',
    heartRateAtEnd: 'Heart rate at the end',
    target: 'Target',
    onTheClock: 'Start and end',
    /** Which repeat a row is, and the same where the session has more than one block. */
    place: (number: number, of: number) => `${number} of ${of}`,
    placeInBlock: (block: number, number: number, of: number) =>
      `Block ${block}, repeat ${number} of ${of}`,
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
      `The rise in heart rate since the first repeat is given for repeats of ${length} or longer.`,
    /** Under the charts, when boxes are drawn. */
    boxes:
      'The shaded boxes are the planned work: each as tall as its target range, placed where the work was done.',
  },
  pt: {
    repeats: 'Tiros',
    repeat: 'Tiro',
    held: 'Média',
    sinceTheFirst: 'FC desde o 1º tiro',
    heartRateAtEnd: 'FC no fim',
    target: 'Alvo',
    onTheClock: 'Início e fim',
    place: (number, of) => `${number} de ${of}`,
    placeInBlock: (block, number, of) =>
      `Bloco ${block}, tiro ${number} de ${of}`,
    work: 'Esforço',
    fromTo: (start, end) => `${start}–${end}`,
    none: 'sem valor',
    notFound: 'Não encontrado no registro.',
    flagged: 'Sinalizado',
    flaggedNote:
      'Sinalizado: uma verificação não confia em parte desse tiro. Os números estão como foram registrados.',
    atEndNote: (seconds) =>
      `A FC no fim é a média ${plural(seconds, { one: 'do último segundo', other: `dos últimos ${seconds} segundos` })} de cada tiro.`,
    riseNote: (length) =>
      `A subida da FC desde o primeiro tiro só aparece em tiros de ${length} ou mais.`,
    boxes:
      'As áreas sombreadas mostram o esforço planejado: a altura é a faixa do alvo, e a posição é o momento em que o esforço foi feito.',
  },
  es: {
    repeats: 'Series',
    repeat: 'Serie',
    held: 'Media',
    sinceTheFirst: 'FC desde la 1.ª serie',
    heartRateAtEnd: 'FC al final',
    target: 'Objetivo',
    onTheClock: 'Inicio y fin',
    place: (number, of) => `${number} de ${of}`,
    placeInBlock: (block, number, of) =>
      `Bloque ${block}, serie ${number} de ${of}`,
    work: 'Trabajo',
    fromTo: (start, end) => `${start}–${end}`,
    none: 'sin valor',
    notFound: 'No se encontró en el registro.',
    flagged: 'Señalada',
    flaggedNote:
      'Señalada: una comprobación no confía en parte de esa serie. Sus números están como se registraron.',
    atEndNote: (seconds) =>
      `La FC al final es la media ${plural(seconds, { one: 'del último segundo', other: `de los últimos ${seconds} segundos` })} de cada serie.`,
    riseNote: (length) =>
      `La subida de la FC desde la primera serie solo aparece en series de ${length} o más.`,
    boxes:
      'Las áreas sombreadas muestran el trabajo planificado: la altura es el rango objetivo y la posición es el momento en que se hizo el trabajo.',
  },
})

/**
 * The climbs of the road, under the charts and after the repeats: the table's
 * heads, its cells and the notes under it. The clock's "0:12:00–0:20:00" is
 * `repeatsWords`'. `length` and `gradient` are the least a climb is, in the
 * server's numbers and already formatted.
 */
export const climbsWords = catalog({
  en: {
    climbs: 'Climbs',
    /** The heads of the columns. */
    climb: 'Climb',
    onTheClock: 'Start and end',
    length: 'Length',
    gain: 'Height gained',
    gradient: 'Gradient',
    time: 'Time',
    climbRate: 'Height gained per hour',
    heartRate: 'Heart rate',
    power: 'Power',
    pace: 'Pace',
    /** The mark of a row. The note under the table starts with the same word. */
    flagged: 'Flagged',
    flaggedNote:
      'Flagged: a check does not trust part of that climb. Its numbers are as recorded.',
    averagesNote: (columns: string[]) =>
      `Averages over the climb: ${listOf(columns)}.`,
    ruleNote: (length: string, gradient: string) =>
      `A climb here is ${length} or longer at an average of ${gradient} or steeper.`,
    timeNote:
      "The time is on the recording's clock, so a pause on the way up counts.",
    /** In the place of the table. */
    noClimb: (length: string, gradient: string) =>
      `No climb here of ${length} or longer at an average of ${gradient} or steeper.`,
    /** Under the charts, when boxes are drawn on the altitude. */
    boxes:
      'On the altitude charts, the shaded boxes are the climbs: each from its start to its top, as tall as the height gained.',
  },
  pt: {
    climbs: 'Subidas',
    climb: 'Subida',
    onTheClock: 'Início e fim',
    length: 'Extensão',
    gain: 'Ganho de altitude',
    gradient: 'Inclinação',
    time: 'Tempo',
    climbRate: 'Ganho de altitude por hora',
    heartRate: 'FC',
    power: 'Potência',
    pace: 'Ritmo',
    flagged: 'Sinalizada',
    flaggedNote:
      'Sinalizada: uma verificação não confia em parte dessa subida. Os números estão como foram registrados.',
    averagesNote: (columns) => `Médias ao longo da subida: ${listOf(columns)}.`,
    ruleNote: (length, gradient) =>
      `Aqui, uma subida tem ${length} ou mais, com inclinação média de ${gradient} ou mais.`,
    timeNote:
      'O tempo é contado do início ao fim da subida no registro, incluindo as pausas no caminho.',
    noClimb: (length, gradient) =>
      `Nenhuma subida aqui de ${length} ou mais com inclinação média de ${gradient} ou mais.`,
    boxes:
      'Nos gráficos de altitude, as áreas sombreadas são as subidas: cada uma vai do início ao topo, e a altura da área mostra o ganho de altitude.',
  },
  es: {
    climbs: 'Subidas',
    climb: 'Subida',
    onTheClock: 'Inicio y fin',
    length: 'Longitud',
    gain: 'Desnivel',
    gradient: 'Pendiente',
    time: 'Tiempo',
    climbRate: 'Desnivel por hora',
    heartRate: 'FC',
    power: 'Potencia',
    pace: 'Ritmo',
    flagged: 'Señalada',
    flaggedNote:
      'Señalada: una comprobación no confía en parte de esa subida. Sus números están como se registraron.',
    averagesNote: (columns) =>
      `Medias a lo largo de la subida: ${listOf(columns)}.`,
    ruleNote: (length, gradient) =>
      `Aquí, una subida tiene ${length} o más, con una pendiente media del ${gradient} o más.`,
    timeNote:
      'El tiempo se cuenta del inicio al fin de la subida en el registro, incluidas las pausas en el camino.',
    noClimb: (length, gradient) =>
      `Ninguna subida aquí de ${length} o más con una pendiente media del ${gradient} o más.`,
    boxes:
      'En los gráficos de altitud, las áreas sombreadas son las subidas: cada una va del inicio a la cima, y la altura del área muestra el desnivel.',
  },
})

/** The columns of the climbs that are averages, as the note under the table names them. */
export const climbAverageWords = catalog({
  en: {
    gradient: 'gradient',
    heartRate: 'heart rate',
    power: 'power',
    pace: 'pace',
  },
  pt: {
    gradient: 'inclinação',
    heartRate: 'FC',
    power: 'potência',
    pace: 'ritmo',
  },
  es: {
    gradient: 'pendiente',
    heartRate: 'FC',
    power: 'potencia',
    pace: 'ritmo',
  },
})

/**
 * The route, under the charts: asked for with a button, then drawn as a line, on a
 * map where it has a place. `start` and `finish` stand beside their marks.
 */
export const routeWords = catalog({
  en: {
    show: 'Show the route',
    asking: 'Asking Intervals.icu for the route…',
    route: 'Route',
    start: 'Start',
    finish: 'Finish',
    /** Read out in the place of the picture: with no climb marked, and with some. */
    picture:
      'The shape of the route, with north at the top and the start and the finish marked.',
    pictureWithClimbs: (climbs: number) =>
      `The shape of the route, with north at the top and the start, the finish and ${climbs} ${plural(climbs, { one: 'climb', other: 'climbs' })} marked.`,
    /** Under the picture with no map. The next two are under the map too. */
    note: 'The line is the shape of the route, with north at the top. There is no map under it, and nothing here says where it is.',
    dot: 'The dot is the moment shown in the charts.',
    climbs: 'The thicker, darker stretches of the line are the climbs.',
    virtual:
      "The road is a virtual one, such as Zwift's, so it is not where you were.",
    mapLoading: 'Loading the map…',
    /** Over the line, in the map's place. */
    noMap:
      'The map could not be loaded, so this is the line alone; reloading the page may bring it.',
    /** The map's own name, read out: with no climb marked, and with some. */
    map: 'The route on a map, with the start and the finish marked.',
    mapWithClimbs: (climbs: number) =>
      `The route on a map, with the start, the finish and ${climbs} ${plural(climbs, { one: 'climb', other: 'climbs' })} marked.`,
    zoomIn: 'Zoom in',
    zoomOut: 'Zoom out',
    /** Under the map. */
    mapNote:
      "The map's pictures come from OpenStreetMap, which sees the area shown. Your positions are not kept.",
  },
  pt: {
    show: 'Mostrar o percurso',
    asking: 'Pedindo o percurso ao Intervals.icu…',
    route: 'Percurso',
    start: 'Início',
    finish: 'Fim',
    picture:
      'A forma do percurso, com o norte no alto e o início e o fim marcados.',
    pictureWithClimbs: (climbs) =>
      `A forma do percurso, com o norte no alto e o início, o fim e ${climbs} ${plural(climbs, { one: 'subida', other: 'subidas' })} marcados.`,
    note: 'A linha é a forma do percurso, com o norte no alto. Não há mapa por baixo dela, e nada aqui diz onde fica.',
    dot: 'O ponto é o momento mostrado nos gráficos.',
    climbs: 'Os trechos mais grossos e escuros da linha são as subidas.',
    virtual:
      'O percurso é virtual, como os do Zwift, por isso não é onde você esteve.',
    mapLoading: 'Carregando o mapa…',
    noMap:
      'Não foi possível carregar o mapa, por isso esta é só a linha; recarregar a página pode trazê-lo.',
    map: 'O percurso em um mapa, com o início e o fim marcados.',
    mapWithClimbs: (climbs) =>
      `O percurso em um mapa, com o início, o fim e ${climbs} ${plural(climbs, { one: 'subida', other: 'subidas' })} marcados.`,
    zoomIn: 'Aproximar',
    zoomOut: 'Afastar',
    mapNote:
      'As imagens do mapa vêm do OpenStreetMap, que vê a área mostrada. As suas posições não são guardadas.',
  },
  es: {
    show: 'Mostrar el recorrido',
    asking: 'Pidiendo el recorrido a Intervals.icu…',
    route: 'Recorrido',
    start: 'Inicio',
    finish: 'Fin',
    picture:
      'La forma del recorrido, con el norte arriba y el inicio y el fin marcados.',
    pictureWithClimbs: (climbs) =>
      `La forma del recorrido, con el norte arriba y el inicio, el fin y ${climbs} ${plural(climbs, { one: 'subida', other: 'subidas' })} marcados.`,
    note: 'La línea es la forma del recorrido, con el norte arriba. No hay ningún mapa debajo, y nada aquí dice dónde está.',
    dot: 'El punto es el momento mostrado en los gráficos.',
    climbs: 'Los tramos más gruesos y oscuros de la línea son las subidas.',
    virtual:
      'El recorrido es virtual, como los de Zwift, por eso no es donde estuviste.',
    mapLoading: 'Cargando el mapa…',
    noMap:
      'No se pudo cargar el mapa, por eso esta es solo la línea; recargar la página puede traerlo.',
    map: 'El recorrido en un mapa, con el inicio y el fin marcados.',
    mapWithClimbs: (climbs) =>
      `El recorrido en un mapa, con el inicio, el fin y ${climbs} ${plural(climbs, { one: 'subida', other: 'subidas' })} marcados.`,
    zoomIn: 'Acercar',
    zoomOut: 'Alejar',
    mapNote:
      'Las imágenes del mapa vienen de OpenStreetMap, que ve la zona mostrada. Tus posiciones no se guardan.',
  },
})
