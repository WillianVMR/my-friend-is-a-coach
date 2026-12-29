import { catalog } from '../../words/catalog'
import { plural } from '../../words/intl'

/**
 * The words of the coach's panel around what is said in it. What the coach and
 * the athlete write, and a conversation's title, are shown as they are, and how
 * a turn ended, what a tool reads and a refusal are the server's words. The
 * drafts' cards have theirs in `draftWords.tsx`.
 */
export const panelWords = catalog({
  en: {
    /** What a screen reader calls the panel, apart from the Coach section of Settings. */
    panel: 'Coach panel',
    newConversation: 'New conversation',
    notConnected: 'The coach is not connected.',
    /** The link to that section; it takes the section's name and the screen's. */
    seeSection: (section: string, settings: string) =>
      `See the ${section} section in ${settings}`,
    intro:
      "Ask the coach about your training, your plan or the method. It reads and explains, and it can draft a week's brief for you to generate. It changes nothing itself.",
  },
  pt: {
    panel: 'Painel do treinador',
    newConversation: 'Nova conversa',
    notConnected: 'O treinador não está conectado.',
    seeSection: (section, settings) => `Ver a seção ${section} em ${settings}`,
    intro:
      'Pergunte ao treinador sobre seus treinos, seu plano ou o método. Ele lê e explica, e pode fazer um rascunho das orientações de uma semana, para você gerar a semana. Ele não altera nada por conta própria.',
  },
  es: {
    panel: 'Panel del entrenador',
    newConversation: 'Nueva conversación',
    notConnected: 'El entrenador no está conectado.',
    seeSection: (section, settings) =>
      `Ver la sección ${section} en ${settings}`,
    intro:
      'Pregunta al entrenador sobre tus entrenamientos, tu plan o el método. Lee y explica, y puede hacer un borrador de las indicaciones de una semana, para que generes la semana. No modifica nada por su cuenta.',
  },
})

/** What the status line says while a turn runs, by the code the turn keeps (`useTurn`). */
export const turnStatusWords = catalog({
  en: { thinking: 'The coach is thinking', stopping: 'Stopping' },
  pt: { thinking: 'O treinador está pensando', stopping: 'Interrompendo' },
  es: {
    thinking: 'El entrenador está pensando',
    stopping: 'Deteniendo la respuesta',
  },
})

/** What stands around the messages of a conversation. */
export const messageWords = catalog({
  en: {
    /** Before a message, for a screen reader: whose it is. */
    you: 'You:',
    theCoach: 'The coach:',
    /** What a screen reader calls the list of what a reply read. */
    read: 'What the coach read',
    /**
     * Under a reply with numbers nothing the application gave supports (spec
     * 15.4). They come as the coach wrote them, so one may hold a comma.
     */
    unsupported: (numbers: string[]) =>
      numbers.length === 1
        ? `The application did not give this number: ${numbers.join(', ')}. Check it before you rely on it.`
        : `The application did not give these numbers: ${numbers.join(', ')}. Check them before you rely on them.`,
  },
  pt: {
    you: 'Você:',
    theCoach: 'O treinador:',
    read: 'O que o treinador leu',
    unsupported: (numbers) =>
      plural(numbers.length, {
        one: `O aplicativo não forneceu este número: ${numbers.join('; ')}. Confira-o antes de confiar nele.`,
        other: `O aplicativo não forneceu estes números: ${numbers.join('; ')}. Confira-os antes de confiar neles.`,
      }),
  },
  es: {
    you: 'Tú:',
    theCoach: 'El entrenador:',
    read: 'Lo que leyó el entrenador',
    unsupported: (numbers) =>
      plural(numbers.length, {
        one: `La aplicación no proporcionó este número: ${numbers.join('; ')}. Compruébalo antes de confiar en él.`,
        other: `La aplicación no proporcionó estos números: ${numbers.join('; ')}. Compruébalos antes de confiar en ellos.`,
      }),
  },
})

/** The workouts a message points at: "Planned" and "Done" agree with the workout. */
export const chipWords = catalog({
  en: {
    planned: 'Planned',
    done: 'Done',
    /** What a screen reader calls the workouts of the next message, and those of one sent. */
    attached: 'Attached workouts',
    pointedAt: 'Workouts it points at',
    /** The name of the button that takes a workout off, by its title. */
    remove: (title: string) => `Remove ${title}`,
  },
  pt: {
    planned: 'Planejado',
    done: 'Feito',
    attached: 'Treinos anexados',
    pointedAt: 'Treinos a que a mensagem se refere',
    remove: (title) => `Remover ${title}`,
  },
  es: {
    planned: 'Planificado',
    done: 'Hecho',
    attached: 'Entrenamientos adjuntos',
    pointedAt: 'Entrenamientos a los que se refiere el mensaje',
    remove: (title) => `Quitar ${title}`,
  },
})

/** Where the athlete writes. The two numbers are the server's limits (spec 16). */
export const messageBoxWords = catalog({
  en: {
    label: 'Message to the coach',
    longest: 'A message to the coach can be at most 4,000 characters.',
    mostAttached: 'A message can point at three workouts at most.',
    send: 'Send',
    stop: 'Stop',
  },
  pt: {
    label: 'Mensagem ao treinador',
    longest: 'Uma mensagem ao treinador pode ter no máximo 4.000 caracteres.',
    mostAttached: 'Uma mensagem pode se referir a no máximo três treinos.',
    send: 'Enviar',
    stop: 'Interromper',
  },
  es: {
    label: 'Mensaje al entrenador',
    longest:
      'Un mensaje al entrenador puede tener 4000 caracteres como máximo.',
    mostAttached:
      'Un mensaje puede referirse a tres entrenamientos como máximo.',
    send: 'Enviar',
    stop: 'Detener',
  },
})

/** The earlier conversations, and the question before one is deleted. Each title is the athlete's. */
export const earlierWords = catalog({
  en: {
    heading: 'Earlier conversations',
    delete: 'Delete',
    /** The name of the button that reads `delete`. */
    deleteOne: (title: string) => `Delete ${title}`,
    question: (title: string) => `Delete “${title}”? It cannot be undone.`,
    deleteIt: 'Delete it',
    keepIt: 'Keep it',
  },
  pt: {
    heading: 'Conversas anteriores',
    delete: 'Excluir',
    deleteOne: (title) => `Excluir ${title}`,
    question: (title) => `Excluir “${title}”? Não é possível desfazer.`,
    deleteIt: 'Excluir',
    keepIt: 'Manter',
  },
  es: {
    heading: 'Conversaciones anteriores',
    delete: 'Eliminar',
    deleteOne: (title) => `Eliminar ${title}`,
    question: (title) => `¿Eliminar «${title}»? No se puede deshacer.`,
    deleteIt: 'Eliminar',
    keepIt: 'Conservar',
  },
})
