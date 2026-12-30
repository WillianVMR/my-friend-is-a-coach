import { catalog } from '../words/catalog'

/** The words of the frame around every screen. The application's name is not a word: it is one in every language. */
export const frameWords = catalog({
  en: {
    /** What a screen reader calls the navigation. */
    screens: 'Screens',
    calendar: 'Calendar',
    planning: 'Planning',
    statistics: 'Statistics',
    settings: 'Settings',
    coach: 'Coach',
    logOut: 'Log out',
    /** A newer version of the application than the one this tab runs was deployed. */
    newVersion: 'A new version is out.',
    /** Loads the page again, in the new version. */
    reload: 'Reload',
  },
  pt: {
    screens: 'Telas',
    calendar: 'Calendário',
    planning: 'Planejamento',
    statistics: 'Estatísticas',
    settings: 'Configurações',
    coach: 'Treinador',
    logOut: 'Sair',
    newVersion: 'Saiu uma versão nova.',
    reload: 'Recarregar',
  },
  es: {
    screens: 'Pantallas',
    calendar: 'Calendario',
    planning: 'Planificación',
    statistics: 'Estadísticas',
    settings: 'Configuración',
    coach: 'Entrenador',
    logOut: 'Cerrar sesión',
    newVersion: 'Hay una versión nueva.',
    reload: 'Recargar',
  },
})
