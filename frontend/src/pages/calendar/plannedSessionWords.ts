import { catalog } from '../../words/catalog'

/** Where a planned session is done, by the server's code. */
export const environmentWords = catalog({
  en: {
    trainer: 'On the trainer',
    outdoor: 'Outdoors',
    treadmill: 'On the treadmill',
    pool: 'In the pool',
    open_water: 'In open water',
  },
  pt: {
    trainer: 'No rolo',
    outdoor: 'Ao ar livre',
    treadmill: 'Na esteira',
    pool: 'Na piscina',
    open_water: 'Em águas abertas',
  },
  es: {
    trainer: 'En rodillo',
    outdoor: 'Al aire libre',
    treadmill: 'En cinta',
    pool: 'En piscina',
    open_water: 'En aguas abiertas',
  },
})

/** The page of a planned session. `planning` and `settings` are the names of those screens. */
export const plannedSessionWords = catalog({
  en: {
    /** The heading while the session itself is not there to name the page. */
    plannedSession: 'Planned session',
    openPlanning: (planning: string) => `Open ${planning}`,
    change: (planning: string) => `Change it on ${planning}`,
    /** A leg of a brick: its place, and the brick's kind in small letters. */
    brickLeg: (leg: number, legs: number, brick: string) =>
      `Leg ${leg} of ${legs} of a brick: ${brick}. Each leg starts when the one before it ends.`,
    length: 'Length',
    plannedLoad: 'Planned load',
    /** After the server's sentence of what to do after a threshold test. */
    thresholdsIn: (settings: string) => `Thresholds in ${settings}`,
    /** The watts of a benchmark ride and the FTP they come from, both written, between the server's two sentences. */
    benchmarkAt: (steady: string, ftp: string) =>
      `Steady at ${steady}, from an FTP of ${ftp}.`,
    /** What a screen reader calls the group of thresholds, and the line above them. */
    thresholds: 'The thresholds the targets came from',
    targetsFrom: 'Targets worked out from',
    thresholdPace: 'Threshold pace',
    /** In place of a threshold the plan was made without. */
    noThreshold: 'None',
    /** The heading of the workout text. */
    toBeSent: 'To be sent',
    published: 'Published',
    publishedOn: (when: string) => `Published on ${when}`,
    notPublished: 'Not published',
    anotherLength: (there: string, here: string) =>
      `Intervals.icu read this workout as another length: ${there} there, ${here} here.`,
    noText:
      'This session has targets of two kinds, so no workout text can be written for it.',
  },
  pt: {
    plannedSession: 'Treino planejado',
    openPlanning: (planning) => `Abrir ${planning}`,
    change: (planning) => `Alterar em ${planning}`,
    brickLeg: (leg, legs, brick) =>
      `Trecho ${leg} de ${legs} de um brick: ${brick}. Cada trecho começa quando o anterior termina.`,
    length: 'Duração',
    plannedLoad: 'Carga planejada',
    thresholdsIn: (settings) => `Limiares em ${settings}`,
    benchmarkAt: (steady, ftp) =>
      `Potência constante de ${steady}, a partir de um FTP de ${ftp}.`,
    thresholds: 'Os limiares dos quais vieram os alvos',
    targetsFrom: 'Alvos calculados a partir de',
    thresholdPace: 'Ritmo de limiar',
    noThreshold: 'Nenhum',
    toBeSent: 'A enviar',
    published: 'Publicado',
    publishedOn: (when) => `Publicado em ${when}`,
    notPublished: 'Não publicado',
    anotherLength: (there, here) =>
      `Intervals.icu leu este treino com outra duração: ${there} lá, ${here} aqui.`,
    noText:
      'Este treino tem alvos de dois tipos, por isso não é possível escrever um texto de treino para ele.',
  },
  es: {
    plannedSession: 'Sesión planificada',
    openPlanning: (planning) => `Abrir ${planning}`,
    change: (planning) => `Modificar en ${planning}`,
    brickLeg: (leg, legs, brick) =>
      `Segmento ${leg} de ${legs} de un brick: ${brick}. Cada segmento empieza cuando termina el anterior.`,
    length: 'Duración',
    plannedLoad: 'Carga planificada',
    thresholdsIn: (settings) => `Umbrales en ${settings}`,
    benchmarkAt: (steady, ftp) =>
      `Potencia constante de ${steady}, a partir de un FTP de ${ftp}.`,
    thresholds: 'Los umbrales de los que salieron los objetivos',
    targetsFrom: 'Objetivos calculados a partir de',
    thresholdPace: 'Ritmo umbral',
    noThreshold: 'Ninguno',
    toBeSent: 'Por enviar',
    published: 'Publicada',
    publishedOn: (when) => `Publicada el ${when}`,
    notPublished: 'No publicada',
    anotherLength: (there, here) =>
      `Intervals.icu leyó este entrenamiento con otra duración: ${there} allí, ${here} aquí.`,
    noText:
      'Esta sesión tiene objetivos de dos tipos, por eso no se puede escribir un texto de entrenamiento para ella.',
  },
})
