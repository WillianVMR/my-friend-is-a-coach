import { catalog } from '../../words/catalog'

/** What Planning says before anything has come in. `settings` is the name of that screen. */
export const planningPageWords = catalog({
  en: {
    importFirst:
      'Import the history first: a plan belongs to an athlete, and there is none before anything has come in.',
    /** The link after it. */
    importOn: (settings: string) => `Import it on the ${settings} screen`,
  },
  pt: {
    importFirst:
      'Importe primeiro o histórico: não há plano sem atleta, e não há atleta antes de chegar algum dado.',
    importOn: (settings) => `Importar na tela ${settings}`,
  },
  es: {
    importFirst:
      'Importa primero el historial: no hay plan sin atleta, y no hay atleta antes de que llegue algún dato.',
    importOn: (settings) => `Importar en la pantalla ${settings}`,
  },
})
