import { catalog } from '../../words/catalog'

/**
 * The words of the Coach section around what the server says of the coach. The
 * sentences under `sends` are the server's own, and stay in English until the
 * coach's panel is worded (step 11 of the languages).
 */
export const coachWords = catalog({
  en: {
    lede: "The coach reads your training and explains it, in the panel the header opens. It can draft a week's brief for you to generate, and changes nothing itself.",
    /** What a screen reader calls the figures. */
    theCoach: 'The coach',
    connection: 'Connection',
    /** In the other languages, said of the connection. */
    connected: 'Connected',
    notConnected: 'Not connected',
    provider: 'Provider',
    model: 'Model',
    /** A turn is a message to the coach, with what it answers. */
    turnsToday: 'Turns today',
    turns: (today: number, perDay: number) => `${today} of ${perDay}`,
    whoConnectsIt:
      'The coach is not connected: whoever hosts the application connects it on the server, as the README explains.',
    sends: 'What talking to the coach sends',
  },
  pt: {
    lede: 'O treinador lê seus treinos e os explica, no painel que se abre pelo cabeçalho. Ele pode fazer um rascunho das orientações de uma semana, para você gerar a semana, e não altera nada por conta própria.',
    theCoach: 'O treinador',
    connection: 'Conexão',
    connected: 'Ativa',
    notConnected: 'Inativa',
    provider: 'Provedor',
    model: 'Modelo',
    turnsToday: 'Mensagens hoje',
    turns: (today, perDay) => `${today} de ${perDay}`,
    whoConnectsIt:
      'O treinador não está conectado: quem hospeda o aplicativo faz a conexão no servidor, como explica o README.',
    sends: 'O que é enviado quando você fala com o treinador',
  },
  es: {
    lede: 'El entrenador lee tus entrenamientos y los explica, en el panel que se abre desde el encabezado. Puede hacer un borrador de las indicaciones de una semana, para que generes la semana, y no modifica nada por su cuenta.',
    theCoach: 'El entrenador',
    connection: 'Conexión',
    connected: 'Activa',
    notConnected: 'Inactiva',
    provider: 'Proveedor',
    model: 'Modelo',
    turnsToday: 'Mensajes hoy',
    turns: (today, perDay) => `${today} de ${perDay}`,
    whoConnectsIt:
      'El entrenador no está conectado: quien aloja la aplicación hace la conexión en el servidor, como explica el README.',
    sends: 'Lo que se envía cuando hablas con el entrenador',
  },
})
