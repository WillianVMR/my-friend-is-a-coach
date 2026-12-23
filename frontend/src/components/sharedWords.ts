import { catalog } from '../words/catalog'

/** The words that stand on more than one screen: an answer on its way, or one that did not come. */
export const sharedWords = catalog({
  en: {
    tryAgain: 'Try again',
    loading: 'Loading…',
    waking: 'Waking the server up. This can take about a minute.',
    checkingSession: 'Checking your session…',
    sessionUnreachable: "Can't reach the server. It may be waking up.",
    onThisPage: 'On this page',
  },
  pt: {
    tryAgain: 'Tentar de novo',
    loading: 'Carregando…',
    waking: 'Iniciando o servidor. Isso pode levar cerca de um minuto.',
    checkingSession: 'Verificando sua sessão…',
    sessionUnreachable:
      'Não foi possível conectar ao servidor. Ele pode estar iniciando.',
    onThisPage: 'Nesta página',
  },
  es: {
    tryAgain: 'Intentar de nuevo',
    loading: 'Cargando…',
    waking: 'Iniciando el servidor. Puede tardar alrededor de un minuto.',
    checkingSession: 'Comprobando tu sesión…',
    sessionUnreachable:
      'No se puede conectar con el servidor. Es posible que se esté iniciando.',
    onThisPage: 'En esta página',
  },
})
