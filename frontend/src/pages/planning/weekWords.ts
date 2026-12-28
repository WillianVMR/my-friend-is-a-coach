import { catalog } from '../../words/catalog'

/**
 * The words of a generated week on Planning, beside those its parts share
 * with the rest of the screen (`planWords.ts`) and with the Calendar
 * (`sharedCalendarWords`, `sessionWords.ts`). The rules it breaks have theirs
 * in `violationWords.ts`. The buttons that change a week are not worded yet:
 * they are English in their own components.
 */

/** The names of the week's figures. "Planned load" is `plannedSessionWords`', what set the target `planWords`'. */
export const weekFigureWords = catalog({
  en: {
    phase: 'Phase',
    /** Of a week: `weekKindWords` stands under it. */
    kind: 'Kind',
    targetLoad: 'Target load',
    time: 'Time',
  },
  pt: {
    phase: 'Fase',
    kind: 'Tipo',
    targetLoad: 'Carga-alvo',
    time: 'Tempo',
  },
  es: {
    phase: 'Fase',
    kind: 'Tipo',
    targetLoad: 'Carga objetivo',
    time: 'Tiempo',
  },
})

export const weekWords = catalog({
  en: {
    /** While no week of this week or the next has been generated, and the link to Generate after it. */
    noWeek: 'No week has been generated for this week or the next yet.',
    generateOne: 'Generate one',
    /** What a screen reader calls the figures, the sums by sport and the list of days. */
    inNumbers: 'The week in numbers',
    bySport: 'The week by sport',
    days: 'Days of the week',
    editedByHand: 'This week was changed by hand.',
    /** It takes the shares in one line, as `splitInWordsNow` gives them. */
    ownSplit: (shares: string) => `Planned with your own split: ${shares}.`,
    aboveTarget:
      'Above its target: the planned load is more than the target load.',
    /** What changed since the week was generated; the second of each when Generate can make it again. */
    eventChanged:
      'The event changed since this week was generated. The week stays as it was made.',
    eventChangedGenerateAgain:
      'The event changed since this week was generated. The week stays as it was made. Generate again to plan it for the event now in force.',
    goalChanged:
      'The marker goal changed since this week was generated. The week stays as it was made.',
    goalChangedGenerateAgain:
      'The marker goal changed since this week was generated. The week stays as it was made. Generate again to plan it for the marker goal now in force.',
    thresholdsChanged:
      'This week was made with thresholds that no longer hold. Its targets stay as they were made.',
    /** A week with no session, and how to plan it again. */
    nothingPlanned: 'No session is planned in this week.',
    generateItAgain: 'To plan it again, generate this week again.',
    hasBegun:
      'This week has begun, so it cannot be generated again. Add sessions by hand.',
    /** The name of the line with the reason of the week's brief. */
    why: 'Why',
    /** The name of a line of the brief, before what it set. */
    briefLine: (name: string) => `${name}:`,
    /** A share, already formatted, of the week's time. */
    ofTheTime: (share: string) => `${share} of the time`,
    /** A day with none. */
    noSession: 'No session',
    /** The line naming a brick, by its kind inside a line. */
    brick: (kind: string) => `Brick: ${kind}`,
    /** A leg of a brick, beside its sport. */
    brickLeg: (leg: number, legs: number) => `Brick, leg ${leg} of ${legs}`,
    /** The name of a session's button that reads `askAboutThisWords`; it takes `sessionNameNow`. */
    askAbout: (session: string) => `Ask the coach about this: ${session}`,
  },
  pt: {
    noWeek: 'Nem esta semana nem a próxima foram geradas ainda.',
    generateOne: 'Gerar uma',
    inNumbers: 'A semana em números',
    bySport: 'A semana por esporte',
    days: 'Dias da semana',
    editedByHand: 'Esta semana foi alterada à mão.',
    ownSplit: (shares) =>
      `Planejada com sua própria divisão por esporte: ${shares}.`,
    aboveTarget: 'Acima do alvo: a carga planejada é maior que a carga-alvo.',
    eventChanged:
      'A prova mudou desde que esta semana foi gerada. A semana fica como foi feita.',
    eventChangedGenerateAgain:
      'A prova mudou desde que esta semana foi gerada. A semana fica como foi feita. Gere de novo para planejá-la para a prova atual.',
    goalChanged:
      'O objetivo de limiar mudou desde que esta semana foi gerada. A semana fica como foi feita.',
    goalChangedGenerateAgain:
      'O objetivo de limiar mudou desde que esta semana foi gerada. A semana fica como foi feita. Gere de novo para planejá-la para o objetivo de limiar atual.',
    thresholdsChanged:
      'Esta semana foi feita com limiares que não são mais os atuais. Os alvos dela ficam como foram feitos.',
    nothingPlanned: 'Nenhum treino está planejado nesta semana.',
    generateItAgain: 'Para replanejar esta semana, gere-a de novo.',
    hasBegun:
      'Esta semana já começou, por isso não pode ser gerada de novo. Adicione treinos à mão.',
    why: 'Motivo',
    briefLine: (name) => `${name}:`,
    ofTheTime: (share) => `${share} do tempo`,
    noSession: 'Nenhum treino',
    brick: (kind) => `Brick: ${kind}`,
    brickLeg: (leg, legs) => `Brick, trecho ${leg} de ${legs}`,
    askAbout: (session) => `Perguntar ao treinador sobre isto: ${session}`,
  },
  es: {
    noWeek: 'Ni esta semana ni la próxima se han generado aún.',
    generateOne: 'Generar una',
    inNumbers: 'La semana en números',
    bySport: 'La semana por deporte',
    days: 'Días de la semana',
    editedByHand: 'Esta semana se modificó a mano.',
    ownSplit: (shares) =>
      `Planificada con tu propio reparto por deporte: ${shares}.`,
    aboveTarget:
      'Por encima del objetivo: la carga planificada es mayor que la carga objetivo.',
    eventChanged:
      'La prueba cambió desde que se generó esta semana. La semana queda como se hizo.',
    eventChangedGenerateAgain:
      'La prueba cambió desde que se generó esta semana. La semana queda como se hizo. Genera de nuevo para planificarla para la prueba actual.',
    goalChanged:
      'El objetivo de umbral cambió desde que se generó esta semana. La semana queda como se hizo.',
    goalChangedGenerateAgain:
      'El objetivo de umbral cambió desde que se generó esta semana. La semana queda como se hizo. Genera de nuevo para planificarla para el objetivo de umbral actual.',
    thresholdsChanged:
      'Esta semana se hizo con umbrales que ya no son los actuales. Sus objetivos quedan como se hicieron.',
    nothingPlanned: 'No hay ninguna sesión planificada en esta semana.',
    generateItAgain: 'Para volver a planificar esta semana, genérala de nuevo.',
    hasBegun:
      'Esta semana ya empezó, por eso no se puede generar de nuevo. Añade sesiones a mano.',
    why: 'Motivo',
    briefLine: (name) => `${name}:`,
    ofTheTime: (share) => `${share} del tiempo`,
    noSession: 'Ninguna sesión',
    brick: (kind) => `Brick: ${kind}`,
    brickLeg: (leg, legs) => `Brick, segmento ${leg} de ${legs}`,
    askAbout: (session) => `Preguntar al entrenador sobre esto: ${session}`,
  },
})
