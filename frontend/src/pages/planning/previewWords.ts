import { catalog } from '../../words/catalog'

/**
 * The words of the preview of a change: what it does to a week, its two sides
 * beside each other, and the buttons under it. Its parts are drawn on the
 * coach's card of changes too (`impactParts.tsx`), and are worded there as
 * they are here. "Now" and "After" are `changeWords`', the rules broken
 * `violationWords`'.
 */
export const previewWords = catalog({
  en: {
    /** The heading, by the change previewed: any change, a week made again, the thresholds applied. */
    whatChanges: 'What this changes',
    makeAgain: 'Make this week again',
    applyThresholds: 'Apply the thresholds in force',

    /** What a screen reader and the caption call the two tables. */
    thresholdsTable: 'The thresholds now and after the change',
    weekTable: 'The week now and after the change',

    /** The heading of the sessions the change touches, and in place of a side with none. */
    sessions: 'Sessions',
    noSessions: 'None.',

    /** The rows of the week's figures. */
    load: 'Load',
    /** A sport's time and its share of the week's, both already formatted. */
    timeAndShare: (time: string, share: string) =>
      `${time}, ${share} of the time`,
    fitness: 'Fitness on Sunday',
    fatigue: 'Fatigue on Sunday',
    form: 'Form on Sunday',

    zones: 'Time in the zones',
    noTime: 'No planned time.',

    apply: 'Apply',
    applying: 'Applying…',
    cancel: 'Cancel',
    previewAgain: 'Preview again',
  },
  pt: {
    whatChanges: 'O que esta alteração muda',
    makeAgain: 'Refazer esta semana',
    applyThresholds: 'Aplicar os limiares em vigor',

    thresholdsTable: 'Os limiares agora e depois da alteração',
    weekTable: 'A semana agora e depois da alteração',

    sessions: 'Treinos',
    noSessions: 'Nenhum.',

    load: 'Carga',
    timeAndShare: (time, share) => `${time}, ${share} do tempo`,
    fitness: 'Condicionamento no domingo',
    fatigue: 'Fadiga no domingo',
    form: 'Forma no domingo',

    zones: 'Tempo nas zonas',
    noTime: 'Nenhum tempo planejado.',

    apply: 'Aplicar',
    applying: 'Aplicando…',
    cancel: 'Cancelar',
    previewAgain: 'Pré-visualizar de novo',
  },
  es: {
    whatChanges: 'Lo que modifica este cambio',
    makeAgain: 'Rehacer esta semana',
    applyThresholds: 'Aplicar los umbrales vigentes',

    thresholdsTable: 'Los umbrales ahora y después del cambio',
    weekTable: 'La semana ahora y después del cambio',

    sessions: 'Sesiones',
    noSessions: 'Ninguna.',

    load: 'Carga',
    timeAndShare: (time, share) => `${time}, ${share} del tiempo`,
    fitness: 'Condición física el domingo',
    fatigue: 'Fatiga el domingo',
    form: 'Forma el domingo',

    zones: 'Tiempo en las zonas',
    noTime: 'Ningún tiempo planificado.',

    apply: 'Aplicar',
    applying: 'Aplicando…',
    cancel: 'Cancelar',
    previewAgain: 'Previsualizar de nuevo',
  },
})

/**
 * The marks the coach's card gives a session its change adds or deletes, by
 * code. They stand beside `sessionMarkWords`' and may not read like one of them.
 */
export const changedSessionMarkWords = catalog({
  en: { added: 'Added', deleted: 'Deleted' },
  pt: { added: 'Adicionado', deleted: 'Excluído' },
  es: { added: 'Añadida', deleted: 'Eliminada' },
})

/** A threshold of a plan's snapshot with the sport whose it is, by its field there. */
export const snapshotThresholdWords = catalog({
  en: {
    ftp: 'Bike FTP',
    lthr: 'Bike LTHR',
    threshold_pace: 'Run threshold pace',
    css: 'Swim CSS',
    run_lthr: 'Run LTHR',
  },
  pt: {
    ftp: 'FTP da bike',
    lthr: 'LTHR da bike',
    threshold_pace: 'Ritmo de limiar da corrida',
    css: 'CSS da natação',
    run_lthr: 'LTHR da corrida',
  },
  es: {
    ftp: 'FTP de la bici',
    lthr: 'LTHR de la bici',
    threshold_pace: 'Ritmo umbral de la carrera a pie',
    css: 'CSS de la natación',
    run_lthr: 'LTHR de la carrera a pie',
  },
})
