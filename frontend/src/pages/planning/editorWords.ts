import { formatDay } from '../../format'
import { catalog } from '../../words/catalog'

/**
 * The words of the editor of a generated week: a session's actions and their
 * forms, a session added, the week made again or removed, and the thresholds
 * in force applied. What it shares with the preview and the history is in
 * `changeWords.ts`. A button that a sentence of the server's names says the
 * server's word.
 */
export const editorWords = catalog({
  en: {
    /** A session's button, and its name; it takes `sessionNameNow`, as every `session` here. */
    change: 'Change',
    changeSession: (session: string) => `Change ${session}`,
    actionsFor: (session: string) => `Actions for ${session}`,
    /** The server's sentence, with a last stop: a test holds it to `mock/words.json`. */
    askTheCoach: 'Ask the coach to change this session.',
    /** Under the form of a replace. */
    replaceHelp:
      'An easy session keeps this one’s length; a key session’s length is set by its template and level.',

    addSession: 'Add a session',
    makeAgain: 'Make again',
    applyThresholds: 'Apply thresholds',
    preview: 'Preview',

    /** Each field of a form, and its first choice, of nothing. */
    day: 'Day',
    chooseDay: 'Choose a day',
    start: 'Start',
    template: 'Template',
    chooseTemplate: 'Choose a template',
    level: 'Level',
    chooseLevel: 'Choose a level',
    length: 'Length',
    chooseLength: 'Choose a length',
    swapWith: 'Swap with',
    chooseSession: 'Choose a session',
    /** A template in the list, by its name and its sport inside a line. */
    templateOfSport: (template: string, sport: string) =>
      `${template}, ${sport}`,
    /** Under the start: the windows of the day chosen, each of `windowWords`, already joined. */
    noWindow: 'No window that day.',
    windows: (windows: string) => `Windows that day: ${windows}.`,

    removeWeek: 'Remove this week',
    /** The question it asks first takes the week's first and last day, "2026-12-07". */
    removeQuestion: (first: string, last: string) =>
      `Remove the sessions of the week of ${formatDay(first)} to ${formatDay(last)}?`,
    removeHow:
      'Every session from today on is deleted, as one change. You see what it changes before it is applied.',
    passedStay: 'Sessions of days that have passed stay.',
    removePublished:
      'If a session was published, its event is removed from Intervals.icu at the next Publish.',
    previewRemoval: 'Preview the removal',
    keepWeek: 'Keep the week',

    /** Why a button waits, for a screen reader. */
    oneAtATime:
      'One change at a time: apply or cancel the change previewed first.',
    /** Said aloud once a change is applied. */
    changed: 'Changed.',
  },
  pt: {
    change: 'Alterar',
    changeSession: (session) => `Alterar: ${session}`,
    actionsFor: (session) => `Ações do treino: ${session}`,
    askTheCoach: 'Peça ao treinador para alterar este treino.',
    replaceHelp:
      'Um treino leve mantém a duração deste; a duração de um treino-chave é definida pelo modelo e pelo nível dele.',

    addSession: 'Adicionar um treino',
    makeAgain: 'Refazer',
    applyThresholds: 'Aplicar os limiares',
    preview: 'Pré-visualizar',

    day: 'Dia',
    chooseDay: 'Escolha um dia',
    start: 'Início',
    template: 'Modelo de treino',
    chooseTemplate: 'Escolha um modelo de treino',
    level: 'Nível',
    chooseLevel: 'Escolha um nível',
    length: 'Duração',
    chooseLength: 'Escolha uma duração',
    swapWith: 'Trocar com',
    chooseSession: 'Escolha um treino',
    templateOfSport: (template, sport) => `${template}, ${sport}`,
    noWindow: 'Nenhuma janela nesse dia.',
    windows: (windows) => `Janelas nesse dia: ${windows}.`,

    removeWeek: 'Remover esta semana',
    removeQuestion: (first, last) =>
      `Remover os treinos da semana de ${formatDay(first)} a ${formatDay(last)}?`,
    removeHow:
      'Todos os treinos de hoje em diante são excluídos, em uma única alteração. Você vê o que ela muda antes que seja aplicada.',
    passedStay: 'Os treinos de dias que já passaram permanecem.',
    removePublished:
      'Se um treino foi publicado, o evento dele é removido do Intervals.icu na próxima publicação.',
    previewRemoval: 'Pré-visualizar a remoção',
    keepWeek: 'Manter a semana',

    oneAtATime:
      'Uma alteração de cada vez: primeiro aplique ou cancele a que está na pré-visualização.',
    changed: 'Alteração aplicada.',
  },
  es: {
    change: 'Modificar',
    changeSession: (session) => `Modificar: ${session}`,
    actionsFor: (session) => `Acciones de la sesión: ${session}`,
    askTheCoach: 'Pide al entrenador que modifique esta sesión.',
    replaceHelp:
      'Una sesión suave conserva la duración de esta; la duración de una sesión clave la definen su plantilla y su nivel.',

    addSession: 'Añadir una sesión',
    makeAgain: 'Rehacer',
    applyThresholds: 'Aplicar los umbrales',
    preview: 'Previsualizar',

    day: 'Día',
    chooseDay: 'Elige un día',
    start: 'Inicio',
    template: 'Plantilla de sesión',
    chooseTemplate: 'Elige una plantilla de sesión',
    level: 'Nivel',
    chooseLevel: 'Elige un nivel',
    length: 'Duración',
    chooseLength: 'Elige una duración',
    swapWith: 'Intercambiar con',
    chooseSession: 'Elige una sesión',
    templateOfSport: (template, sport) => `${template}, ${sport}`,
    noWindow: 'Ninguna franja ese día.',
    windows: (windows) => `Franjas de ese día: ${windows}.`,

    removeWeek: 'Quitar esta semana',
    removeQuestion: (first, last) =>
      `¿Quitar las sesiones de la semana del ${formatDay(first)} al ${formatDay(last)}?`,
    removeHow:
      'Todas las sesiones de hoy en adelante se eliminan, en un solo cambio. Ves lo que modifica antes de que se aplique.',
    passedStay: 'Las sesiones de días que ya pasaron permanecen.',
    removePublished:
      'Si una sesión se publicó, su evento se quita de Intervals.icu en la próxima publicación.',
    previewRemoval: 'Previsualizar la eliminación',
    keepWeek: 'Mantener la semana',

    oneAtATime:
      'Un cambio a la vez: primero aplica o cancela el que está en la previsualización.',
    changed: 'Cambio aplicado.',
  },
})

/** What a session takes, by the command its button sends. `words.ts` keeps the English as `ACTION_NAMES`. */
export const actionWords = catalog({
  en: {
    move_session: 'Move',
    swap_sessions: 'Swap with…',
    replace_session: 'Replace',
    resize_session: 'Change length',
    change_level: 'Change level',
    skip_session: 'Skip',
    delete_session: 'Delete',
    lock_session: 'Lock',
    unlock_session: 'Unlock',
  },
  pt: {
    move_session: 'Mover',
    swap_sessions: 'Trocar com…',
    replace_session: 'Substituir',
    resize_session: 'Alterar a duração',
    change_level: 'Alterar o nível',
    skip_session: 'Pular',
    delete_session: 'Excluir',
    lock_session: 'Travar',
    unlock_session: 'Destravar',
  },
  es: {
    move_session: 'Mover',
    swap_sessions: 'Intercambiar con…',
    replace_session: 'Reemplazar',
    resize_session: 'Modificar la duración',
    change_level: 'Modificar el nivel',
    skip_session: 'Omitir',
    delete_session: 'Eliminar',
    lock_session: 'Bloquear',
    unlock_session: 'Desbloquear',
  },
})

/** The name of the form of each action that has one; it takes the session as `sessionNameNow` names it. */
export const actionFormWords = catalog({
  en: {
    move_session: (session: string) => `Move ${session}`,
    swap_sessions: (session: string) => `Swap with… ${session}`,
    replace_session: (session: string) => `Replace ${session}`,
    resize_session: (session: string) => `Change length ${session}`,
    change_level: (session: string) => `Change level ${session}`,
  },
  pt: {
    move_session: (session) => `Mover: ${session}`,
    swap_sessions: (session) => `Trocar com outro treino: ${session}`,
    replace_session: (session) => `Substituir: ${session}`,
    resize_session: (session) => `Alterar a duração: ${session}`,
    change_level: (session) => `Alterar o nível: ${session}`,
  },
  es: {
    move_session: (session) => `Mover: ${session}`,
    swap_sessions: (session) => `Intercambiar con otra sesión: ${session}`,
    replace_session: (session) => `Reemplazar: ${session}`,
    resize_session: (session) => `Modificar la duración: ${session}`,
    change_level: (session) => `Modificar el nivel: ${session}`,
  },
})

/**
 * A window of a day, as the editor's hint lists it. Settings says the same in
 * its own words (`windowInWords`), which are English until its step.
 */
export const windowWords = catalog({
  en: {
    /** Its times as the server writes them, and the sports it is for. */
    window: (start: string, end: string, sports: string) =>
      `${start} to ${end}, ${sports}`,
    anySport: 'any sport',
    /** It takes the sport inside a line. Several are joined by `listOf`. */
    onlySport: (sport: string) => `${sport} only`,
  },
  pt: {
    window: (start, end, sports) => `${start} a ${end}, ${sports}`,
    anySport: 'qualquer esporte',
    onlySport: (sport) => `só ${sport}`,
  },
  es: {
    window: (start, end, sports) => `${start} a ${end}, ${sports}`,
    anySport: 'cualquier deporte',
    onlySport: (sport) => `solo ${sport}`,
  },
})
