import { catalog } from '../../words/catalog'

/** The words of the Language section. "Save" is `settingsWords`'. */
export const languageWords = catalog({
  en: {
    lede: 'The language of the application, on every device you log in on.',
    choose: 'Choose a language',
    /** What a save does to the page, and what it costs. */
    startsAgain:
      'Saving another language starts the page again in it. Anything typed elsewhere and not saved is lost.',
  },
  pt: {
    lede: 'O idioma do aplicativo, em todos os dispositivos em que você entra na sua conta.',
    choose: 'Escolha um idioma',
    startsAgain:
      'Ao salvar outro idioma, a página recomeça nesse idioma. O que você digitou em outro lugar e não salvou se perde.',
  },
  es: {
    lede: 'El idioma de la aplicación, en todos los dispositivos en los que inicias sesión.',
    choose: 'Elige un idioma',
    startsAgain:
      'Al guardar otro idioma, la página vuelve a empezar en ese idioma. Lo que escribiste en otra parte y no guardaste se pierde.',
  },
})

/**
 * What each language calls itself, by its code: the same in every language, so
 * that whoever reads only one of them finds it.
 */
export const languageNameWords = catalog({
  en: { en: 'English', pt: 'Português', es: 'Español' },
  pt: { en: 'English', pt: 'Português', es: 'Español' },
  es: { en: 'English', pt: 'Português', es: 'Español' },
})
