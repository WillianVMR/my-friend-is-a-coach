import { formatDateTime } from '../../format'
import { catalog } from '../../words/catalog'

/**
 * The words of the account's own Intervals.icu key. "Cancel" is
 * `settingsWords`'; what is announced names the key, as the buttons do.
 * "Developer Settings" is a name on Intervals.icu's own page, so it stays as
 * that page has it.
 */
export const apiKeyWords = catalog({
  en: {
    heading: 'API key',
    /** The buttons under a key saved here: each opens what does it. */
    replace: 'Replace key',
    remove: 'Remove key',
    label: 'Intervals.icu API key',
    help: 'Find it on the Settings page of Intervals.icu, under Developer Settings. It is stored encrypted and never shown again.',
    save: 'Save key',
    saving: 'Saving…',
    removeQuestion: 'Remove the API key saved here?',
    removeMeans:
      'What has already come in stays. If the server has a key for this account, that one is used from then on; otherwise nothing more comes in from Intervals.icu and nothing is published to it.',
    /** The two answers to the question, and the first while it works. */
    removeIt: 'Remove the key',
    removing: 'Removing…',
    keep: 'Keep it',
    /** What is announced once the key is stored, and once it is gone. */
    saved: 'Saved.',
    removed: 'Removed.',
  },
  pt: {
    heading: 'Chave de API',
    replace: 'Substituir chave',
    remove: 'Remover chave',
    label: 'Chave de API do Intervals.icu',
    help: 'Encontre-a na página Settings do Intervals.icu, em Developer Settings. Ela é salva com criptografia e nunca mais é mostrada.',
    save: 'Salvar chave',
    saving: 'Salvando…',
    removeQuestion: 'Remover a chave de API salva aqui?',
    removeMeans:
      'O que já chegou fica. Se o servidor tiver uma chave para esta conta, ela passa a ser usada; caso contrário, nada mais chega do Intervals.icu e nada é publicado nele.',
    removeIt: 'Remover a chave',
    removing: 'Removendo…',
    keep: 'Manter',
    saved: 'Chave salva.',
    removed: 'Chave removida.',
  },
  es: {
    heading: 'Clave de API',
    replace: 'Reemplazar clave',
    remove: 'Quitar clave',
    label: 'Clave de API de Intervals.icu',
    help: 'Encuéntrala en la página Settings de Intervals.icu, en Developer Settings. Se guarda cifrada y no se vuelve a mostrar.',
    save: 'Guardar clave',
    saving: 'Guardando…',
    removeQuestion: '¿Quitar la clave de API guardada aquí?',
    removeMeans:
      'Lo que ya llegó se queda. Si el servidor tiene una clave para esta cuenta, se usa esa a partir de entonces; si no, no llega nada más de Intervals.icu y no se publica nada en él.',
    removeIt: 'Quitar la clave',
    removing: 'Quitando…',
    keep: 'Conservar',
    saved: 'Clave guardada.',
    removed: 'Clave quitada.',
  },
})

/**
 * Which key is in use, and what can be done about it: a sentence for each
 * state. In the other languages the connection is what is made, so that no
 * word agrees with the athlete.
 */
export const keyInUseWords = catalog({
  en: {
    savedHere: 'Connected with the API key saved here.',
    savedHereOn: (instant: string) =>
      `Connected with the API key saved here on ${formatDateTime(instant)}.`,
    /** The server's key: where one of the account's own can be saved, and where it cannot. */
    onServer:
      'Connected with the API key set on the server. A key saved here is used instead.',
    onServerOnly: 'Connected with the API key set on the server.',
    /** No key: the same two. */
    none: 'Save your Intervals.icu API key to connect.',
    noneNorStore:
      'No API key can be saved here: this server is not set up to store keys.',
  },
  pt: {
    savedHere: 'Conexão feita com a chave de API salva aqui.',
    savedHereOn: (instant) =>
      `Conexão feita com a chave de API salva aqui em ${formatDateTime(instant)}.`,
    onServer:
      'Conexão feita com a chave de API definida no servidor. Uma chave salva aqui é usada no lugar dela.',
    onServerOnly: 'Conexão feita com a chave de API definida no servidor.',
    none: 'Salve sua chave de API do Intervals.icu para conectar.',
    noneNorStore:
      'Não é possível salvar uma chave de API aqui: este servidor não está configurado para salvar chaves.',
  },
  es: {
    savedHere: 'Conexión hecha con la clave de API guardada aquí.',
    savedHereOn: (instant) =>
      `Conexión hecha con la clave de API guardada aquí el ${formatDateTime(instant)}.`,
    onServer:
      'Conexión hecha con la clave de API definida en el servidor. Una clave guardada aquí se usa en su lugar.',
    onServerOnly: 'Conexión hecha con la clave de API definida en el servidor.',
    none: 'Guarda tu clave de API de Intervals.icu para establecer la conexión.',
    noneNorStore:
      'No se puede guardar una clave de API aquí: este servidor no está configurado para guardar claves.',
  },
})
