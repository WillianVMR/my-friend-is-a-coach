import { catalog } from '../../words/catalog'

/** The page of an activity: what it was, and what is said about its numbers and its copies. */
export const activityPageWords = catalog({
  en: {
    /** The heading while the activity itself is not there to name the page. */
    activity: 'Activity',
    indoor: 'Indoor',
    outdoor: 'Outdoor',
    setAside: 'Not counted: another recording of this workout is.',
    twoFtps:
      'Intervals.icu worked its load out with its own FTP, so the two loads differ where the FTPs do.',
    twoCss:
      'Intervals.icu worked its load from pace out with its own CSS, so the two loads differ where the two CSS values do.',
    twoThresholdPaces:
      'Intervals.icu worked its load from pace out with its own threshold pace, so the two loads differ where the threshold paces do.',
    /** `settings` is the name of that screen. */
    needsCss: (settings: string) =>
      `Our load from pace is not counted until your own CSS holds on this day. Set it under ${settings}.`,
    needsThresholdPace: (settings: string) =>
      `Our load from pace is not counted until your own threshold pace holds on this day. Set it under ${settings}.`,
    needsHeartRates: (settings: string) =>
      `Our load from heart rate is not counted until your own LTHR and maximum heart rate hold on this day. Set them under ${settings}.`,
    flaggedHeading: 'Flagged in the recording',
    flaggedNote:
      'A check does not trust what was recorded here. Times are counted from the start of the recording.',
    otherRecordings: 'Other recordings of this workout',
    /** Of one of those recordings, in its line. */
    counted: 'Counted',
    notCounted: 'Not counted',
    openAtIntervals: 'Open at Intervals.icu',
  },
  pt: {
    activity: 'Atividade',
    indoor: 'Em ambiente fechado',
    outdoor: 'Ao ar livre',
    setAside: 'Não conta: outro registro deste treino conta.',
    // "O próprio", not "seu", which would read as yours.
    twoFtps:
      'Intervals.icu calculou a carga com o próprio FTP, por isso as duas cargas diferem onde os FTPs diferem.',
    twoCss:
      'Intervals.icu calculou a carga por ritmo com o próprio CSS, por isso as duas cargas diferem onde os dois valores de CSS diferem.',
    twoThresholdPaces:
      'Intervals.icu calculou a carga por ritmo com o próprio ritmo de limiar, por isso as duas cargas diferem onde os ritmos de limiar diferem.',
    needsCss: (settings) =>
      `Nossa carga por ritmo não conta até que seu próprio CSS esteja em vigor neste dia. Defina-o em ${settings}.`,
    needsThresholdPace: (settings) =>
      `Nossa carga por ritmo não conta até que seu próprio ritmo de limiar esteja em vigor neste dia. Defina-o em ${settings}.`,
    needsHeartRates: (settings) =>
      `Nossa carga por frequência cardíaca não conta até que seu próprio LTHR e sua própria frequência cardíaca máxima estejam em vigor neste dia. Defina-os em ${settings}.`,
    flaggedHeading: 'Sinalizado no registro',
    flaggedNote:
      'Uma verificação não confia no que foi registrado aqui. Os tempos são contados desde o início do registro.',
    otherRecordings: 'Outros registros deste treino',
    counted: 'Conta',
    notCounted: 'Não conta',
    openAtIntervals: 'Abrir no Intervals.icu',
  },
  es: {
    activity: 'Actividad',
    indoor: 'En interior',
    outdoor: 'Al aire libre',
    setAside: 'No cuenta: cuenta otro registro de este entrenamiento.',
    twoFtps:
      'Intervals.icu calculó su carga con su propio FTP, por eso las dos cargas difieren donde difieren los FTP.',
    twoCss:
      'Intervals.icu calculó su carga por ritmo con su propio CSS, por eso las dos cargas difieren donde difieren los dos valores de CSS.',
    twoThresholdPaces:
      'Intervals.icu calculó su carga por ritmo con su propio ritmo umbral, por eso las dos cargas difieren donde difieren los ritmos umbral.',
    needsCss: (settings) =>
      `Nuestra carga por ritmo no cuenta hasta que tu propio CSS esté vigente este día. Defínelo en ${settings}.`,
    needsThresholdPace: (settings) =>
      `Nuestra carga por ritmo no cuenta hasta que tu propio ritmo umbral esté vigente este día. Defínelo en ${settings}.`,
    needsHeartRates: (settings) =>
      `Nuestra carga por frecuencia cardíaca no cuenta hasta que tu propio LTHR y tu propia frecuencia cardíaca máxima estén vigentes este día. Defínelos en ${settings}.`,
    flaggedHeading: 'Señalado en el registro',
    flaggedNote:
      'Una comprobación no confía en lo que se registró aquí. Los tiempos se cuentan desde el inicio del registro.',
    otherRecordings: 'Otros registros de este entrenamiento',
    counted: 'Cuenta',
    notCounted: 'No cuenta',
    openAtIntervals: 'Abrir en Intervals.icu',
  },
})

/**
 * The page's numbers: the names of the rows, no two alike in one language,
 * and what stands after a value.
 */
export const activityNumberWords = catalog({
  en: {
    movingTime: 'Moving time',
    startToFinish: 'Start to finish',
    distance: 'Distance',
    pace: 'Pace',
    gradeAdjustedPace: 'Grade-adjusted pace',
    averageHeartRate: 'Average heart rate',
    averagePower: 'Average power',
    normalizedPower: 'Normalized power',
    load: 'Load',
    ourLoadFromPace: 'Our load from pace',
    ourLoadFromHeartRate: 'Our load from heart rate',
    ftpUsed: 'FTP used',
    cssUsed: 'CSS used',
    thresholdPaceUsed: 'Threshold pace used',
    lthrUsed: 'LTHR used',
    maximumHeartRateUsed: 'Maximum heart rate used',
    restingHeartRateUsed: 'Resting heart rate used',
    /** Intervals.icu's number beside ours: for the same thing, and for a load of one kind. */
    beside: (theirs: string) => `(Intervals.icu ${theirs})`,
    besideFromPace: (theirs: string) =>
      `(Intervals.icu’s load from pace ${theirs})`,
    besideFromHeartRate: (theirs: string) =>
      `(Intervals.icu’s load from heart rate ${theirs})`,
    /** Right after an FTP, a CSS, a threshold pace or an LTHR, each masculine in the other languages. */
    yours: ', yours',
    /** Right after a maximum heart rate, which is feminine there. */
    yoursHeartRate: ', yours',
    /** Right after a resting heart rate. */
    fromWellness: ', from the day’s wellness',
  },
  pt: {
    movingTime: 'Tempo em movimento',
    startToFinish: 'Do início ao fim',
    distance: 'Distância',
    pace: 'Ritmo',
    gradeAdjustedPace: 'Ritmo ajustado à inclinação',
    averageHeartRate: 'Frequência cardíaca média',
    averagePower: 'Potência média',
    normalizedPower: 'Potência normalizada',
    load: 'Carga',
    ourLoadFromPace: 'Nossa carga por ritmo',
    ourLoadFromHeartRate: 'Nossa carga por frequência cardíaca',
    ftpUsed: 'FTP usado',
    cssUsed: 'CSS usado',
    thresholdPaceUsed: 'Ritmo de limiar usado',
    lthrUsed: 'LTHR usado',
    maximumHeartRateUsed: 'Frequência cardíaca máxima usada',
    restingHeartRateUsed: 'Frequência cardíaca em repouso usada',
    beside: (theirs) => `(Intervals.icu ${theirs})`,
    besideFromPace: (theirs) => `(carga por ritmo do Intervals.icu: ${theirs})`,
    besideFromHeartRate: (theirs) =>
      `(carga por frequência cardíaca do Intervals.icu: ${theirs})`,
    yours: ', o seu',
    yoursHeartRate: ', a sua',
    fromWellness: ', dos dados de bem-estar do dia',
  },
  es: {
    movingTime: 'Tiempo en movimiento',
    startToFinish: 'De principio a fin',
    distance: 'Distancia',
    pace: 'Ritmo',
    gradeAdjustedPace: 'Ritmo ajustado a la pendiente',
    averageHeartRate: 'Frecuencia cardíaca media',
    averagePower: 'Potencia media',
    normalizedPower: 'Potencia normalizada',
    load: 'Carga',
    ourLoadFromPace: 'Nuestra carga por ritmo',
    ourLoadFromHeartRate: 'Nuestra carga por frecuencia cardíaca',
    ftpUsed: 'FTP usado',
    cssUsed: 'CSS usado',
    thresholdPaceUsed: 'Ritmo umbral usado',
    lthrUsed: 'LTHR usado',
    maximumHeartRateUsed: 'Frecuencia cardíaca máxima usada',
    restingHeartRateUsed: 'Frecuencia cardíaca en reposo usada',
    beside: (theirs) => `(Intervals.icu ${theirs})`,
    besideFromPace: (theirs) => `(carga por ritmo de Intervals.icu: ${theirs})`,
    besideFromHeartRate: (theirs) =>
      `(carga por frecuencia cardíaca de Intervals.icu: ${theirs})`,
    yours: ', el tuyo',
    yoursHeartRate: ', la tuya',
    fromWellness: ', de los datos de bienestar del día',
  },
})

/**
 * A stretch a stream check flagged: what was wrong, by the kind of flag, at a
 * moment of the recording or from one to another; then what it is left out of.
 */
export const flaggedStretchWords = catalog({
  en: {
    powerAt: (time: string) => `Power too high to be real at ${time}.`,
    powerFrom: (start: string, end: string) =>
      `Power too high to be real from ${start} to ${end}.`,
    heartRateAt: (time: string) => `No heart rate was read at ${time}.`,
    heartRateFrom: (start: string, end: string) =>
      `No heart rate was read from ${start} to ${end}.`,
    gapAt: (time: string) =>
      `Nothing was recorded at ${time}, while the distance went on.`,
    gapFrom: (start: string, end: string) =>
      `Nothing was recorded from ${start} to ${end}, while the distance went on.`,
    leftOutOfPowerCurve:
      'Left out of the power curve, where it counts as no power.',
    onlyMarked: 'Only marked: no number of ours depends on it yet.',
  },
  pt: {
    powerAt: (time) => `Potência alta demais para ser real aos ${time}.`,
    powerFrom: (start, end) =>
      `Potência alta demais para ser real de ${start} a ${end}.`,
    heartRateAt: (time) => `Nenhuma frequência cardíaca foi lida aos ${time}.`,
    heartRateFrom: (start, end) =>
      `Nenhuma frequência cardíaca foi lida de ${start} a ${end}.`,
    gapAt: (time) =>
      `Nada foi registrado aos ${time}, enquanto a distância continuava aumentando.`,
    gapFrom: (start, end) =>
      `Nada foi registrado de ${start} a ${end}, enquanto a distância continuava aumentando.`,
    leftOutOfPowerCurve:
      'Fica fora da curva de potência, onde conta como ausência de potência.',
    onlyMarked:
      'Apenas sinalizado: nenhum número nosso depende disso por enquanto.',
  },
  es: {
    powerAt: (time) => `Potencia demasiado alta para ser real a los ${time}.`,
    powerFrom: (start, end) =>
      `Potencia demasiado alta para ser real de ${start} a ${end}.`,
    heartRateAt: (time) =>
      `No se leyó ninguna frecuencia cardíaca a los ${time}.`,
    heartRateFrom: (start, end) =>
      `No se leyó ninguna frecuencia cardíaca de ${start} a ${end}.`,
    gapAt: (time) =>
      `No se registró nada a los ${time}, mientras la distancia seguía aumentando.`,
    gapFrom: (start, end) =>
      `No se registró nada de ${start} a ${end}, mientras la distancia seguía aumentando.`,
    leftOutOfPowerCurve:
      'Queda fuera de la curva de potencia, donde cuenta como ausencia de potencia.',
    onlyMarked:
      'Solo señalado: ningún número nuestro depende de ello por ahora.',
  },
})
