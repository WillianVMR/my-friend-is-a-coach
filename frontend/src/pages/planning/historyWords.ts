import { formatDateTime } from '../../format'
import { catalog } from '../../words/catalog'

/**
 * The words of the History of a week: its plans, and the changes made to it.
 * "After" and "Previewing…" are `changeWords`', "Why:" is `weekWords`',
 * "Sessions" `previewWords`', the rules broken after a change
 * `violationWords`', and a session's own words `impactParts.tsx`'s. The
 * server says why a change takes no revert.
 *
 * An instant is given as the server sends it. What was generated is the week,
 * and what is undone, reverted, drafted or proposed is a change: the other
 * languages agree with those.
 */
export const historyWords = catalog({
  en: {
    /** The button, and the name of what it opens. */
    history: 'History',
    /** A plan of the week, by the instant it was made: the one that stands, and an earlier one. */
    generatedOn: (instant: string) =>
      `Generated on ${formatDateTime(instant)}.`,
    generatedOnReplaced: (instant: string) =>
      `Generated on ${formatDateTime(instant)}, replaced since.`,
    nothingChanged: 'Nothing was changed in this week.',
    /** What a screen reader calls the list when no line stands over it. */
    changes: 'Changes',
    /** What a revert did, by the instant of the change it reverts. */
    revertedChangeOf: (instant: string) =>
      `Reverted the change of ${formatDateTime(instant)}`,
    /** The mark of a change that was reverted. */
    reverted: 'Reverted',
    /** The button of the newest change and that of an older one, then their names with the change's instant. */
    undo: 'Undo',
    revert: 'Revert',
    undoChangeOf: (instant: string) =>
      `Undo the change of ${formatDateTime(instant)}`,
    revertChangeOf: (instant: string) =>
      `Revert the change of ${formatDateTime(instant)}`,
    laterChange:
      'A later change also changed these sessions. Reverting this one sets them back to how they were before it, so that later change to them is lost too.',
    /** The side of a session before the change; `changeWords.after` is over the other. */
    before: 'Before',
    /** In place of a session that the change added, before it, and of one that it deleted. */
    notThere: 'Not there',
    deleted: 'Deleted',
  },
  pt: {
    history: 'Histórico',
    generatedOn: (instant) => `Gerada em ${formatDateTime(instant)}.`,
    generatedOnReplaced: (instant) =>
      `Gerada em ${formatDateTime(instant)}, substituída depois.`,
    nothingChanged: 'Nada foi alterado nesta semana.',
    changes: 'Alterações',
    revertedChangeOf: (instant) =>
      `Reversão da alteração de ${formatDateTime(instant)}`,
    reverted: 'Alteração revertida',
    undo: 'Desfazer',
    revert: 'Reverter',
    undoChangeOf: (instant) =>
      `Desfazer a alteração de ${formatDateTime(instant)}`,
    revertChangeOf: (instant) =>
      `Reverter a alteração de ${formatDateTime(instant)}`,
    laterChange:
      'Uma alteração posterior também alterou estes treinos. Reverter esta alteração os deixa como eram antes dela, por isso a alteração posterior feita neles também se perde.',
    before: 'Antes',
    notThere: 'Não existia',
    deleted: 'Excluído',
  },
  es: {
    history: 'Historial',
    generatedOn: (instant) => `Generada el ${formatDateTime(instant)}.`,
    generatedOnReplaced: (instant) =>
      `Generada el ${formatDateTime(instant)}, reemplazada después.`,
    nothingChanged: 'No se modificó nada en esta semana.',
    changes: 'Cambios',
    revertedChangeOf: (instant) =>
      `Reversión del cambio del ${formatDateTime(instant)}`,
    reverted: 'Cambio revertido',
    undo: 'Deshacer',
    revert: 'Revertir',
    undoChangeOf: (instant) =>
      `Deshacer el cambio del ${formatDateTime(instant)}`,
    revertChangeOf: (instant) =>
      `Revertir el cambio del ${formatDateTime(instant)}`,
    laterChange:
      'Un cambio posterior también modificó estas sesiones. Revertir este cambio las deja como estaban antes de él, por eso el cambio posterior hecho en ellas también se pierde.',
    before: 'Antes',
    notThere: 'No existía',
    deleted: 'Eliminada',
  },
})

/**
 * What a change did, by the kind of each command it holds; `revertedChangeOf`
 * says a revert. They are said one after the other ("Moved, Skipped"), so all
 * have one voice: what became of the session, which the word agrees with, or
 * of the thing the entry names. They are not a session's marks
 * (`sessionMarkWords`), which say how it is now.
 */
export const changeKindWords = catalog({
  en: {
    move_session: 'Moved',
    swap_sessions: 'Swapped',
    replace_session: 'Replaced',
    resize_session: 'Resized',
    change_level: 'Changed the level',
    skip_session: 'Skipped',
    delete_session: 'Deleted',
    lock_session: 'Locked',
    unlock_session: 'Unlocked',
    add_session: 'Added',
    // A week made again and thresholds applied (step 14 of stage 3, R16).
    regenerate_week: 'Made again',
    apply_threshold: 'Thresholds applied',
    // The coach's sessions the athlete used from a draft (step C4 of the coach).
    write_sessions: "Used the coach's sessions",
  },
  pt: {
    move_session: 'Movido',
    swap_sessions: 'Trocado',
    replace_session: 'Substituído',
    resize_session: 'Duração alterada',
    change_level: 'Nível alterado',
    skip_session: 'Pulado',
    delete_session: 'Excluído',
    lock_session: 'Travado',
    unlock_session: 'Destravado',
    add_session: 'Adicionado',
    regenerate_week: 'Semana refeita',
    apply_threshold: 'Limiares aplicados',
    write_sessions: 'Treinos do treinador aplicados',
  },
  es: {
    move_session: 'Movida',
    swap_sessions: 'Intercambiada',
    replace_session: 'Reemplazada',
    resize_session: 'Duración modificada',
    change_level: 'Nivel modificado',
    skip_session: 'Omitida',
    delete_session: 'Eliminada',
    lock_session: 'Bloqueada',
    unlock_session: 'Desbloqueada',
    add_session: 'Añadida',
    regenerate_week: 'Semana rehecha',
    apply_threshold: 'Umbrales aplicados',
    write_sessions: 'Sesiones del entrenador aplicadas',
  },
})

/** Who drafted a change that the athlete confirmed, by the server's code. */
export const draftedByWords = catalog({
  en: { coach: 'Drafted by the coach.', engine: 'Proposed by the rules.' },
  pt: {
    coach: 'Alteração redigida pelo treinador.',
    engine: 'Alteração proposta pelas regras.',
  },
  es: {
    coach: 'Cambio redactado por el entrenador.',
    engine: 'Cambio propuesto por las reglas.',
  },
})

/** Whose brief a plan of the week was made with, by the server's code. */
export const planBriefByWords = catalog({
  en: {
    athlete: 'Made with your brief.',
    coach: "Made with the coach's brief.",
  },
  pt: {
    athlete: 'Feita com suas orientações.',
    coach: 'Feita com as orientações do treinador.',
  },
  es: {
    athlete: 'Hecha con tus indicaciones.',
    coach: 'Hecha con las indicaciones del entrenador.',
  },
})
