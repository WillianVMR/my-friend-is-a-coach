import { catalog } from '../../words/catalog'

/** The words around what is still missing before a week; each thing missing is the server's sentence. */
export const stillMissingWords = catalog({
  en: {
    heading: 'Before a week can be generated',
    ready: 'Everything a week needs is here.',
    /** The link after it; `planning` is the name of that screen. */
    generateOn: (planning: string) => `Generate it on the ${planning} screen`,
  },
  pt: {
    heading: 'Antes de poder gerar uma semana',
    ready: 'Tudo de que uma semana precisa está aqui.',
    generateOn: (planning) => `Gerar a semana na tela ${planning}`,
  },
  es: {
    heading: 'Antes de poder generar una semana',
    ready: 'Todo lo que una semana necesita está aquí.',
    generateOn: (planning) => `Generar la semana en la pantalla ${planning}`,
  },
})
