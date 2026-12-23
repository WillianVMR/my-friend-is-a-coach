import { catalog } from '../words/catalog'
import { plural } from '../words/intl'

/** The words of the login page. */
export const loginWords = catalog({
  en: {
    name: 'Name',
    nameHelp: 'The owner can leave this empty.',
    password: 'Password',
    logIn: 'Log in',
    wrong: 'Wrong name or password.',
    tooMany: 'Too many attempts. Try again later.',
    tooManyFor: (minutes: number) =>
      `Too many attempts. Try again in ${minutes} ${plural(minutes, { one: 'minute', other: 'minutes' })}.`,
    unreachable:
      "Can't reach the server. It may be waking up; try again in a minute.",
    /** The password was right, and the browser did not hold on to the session's cookie. */
    notKept:
      'Your browser did not keep the login. Allow cookies for this site and try again.',
  },
  pt: {
    name: 'Nome',
    nameHelp: 'Na conta principal, este campo pode ficar vazio.',
    password: 'Senha',
    logIn: 'Entrar',
    wrong: 'Nome ou senha incorretos.',
    tooMany: 'Muitas tentativas. Tente de novo mais tarde.',
    tooManyFor: (minutes) =>
      `Muitas tentativas. Tente de novo em ${minutes} ${plural(minutes, { one: 'minuto', other: 'minutos' })}.`,
    unreachable:
      'Não foi possível conectar ao servidor. Ele pode estar iniciando; tente de novo em um minuto.',
    notKept:
      'Seu navegador não guardou o login. Permita os cookies deste site e tente de novo.',
  },
  es: {
    name: 'Nombre',
    nameHelp: 'En la cuenta principal, este campo puede quedar vacío.',
    password: 'Contraseña',
    logIn: 'Iniciar sesión',
    wrong: 'Nombre o contraseña incorrectos.',
    tooMany: 'Demasiados intentos. Inténtalo de nuevo más tarde.',
    tooManyFor: (minutes) =>
      `Demasiados intentos. Inténtalo de nuevo en ${minutes} ${plural(minutes, { one: 'minuto', other: 'minutos' })}.`,
    unreachable:
      'No se puede conectar con el servidor. Es posible que se esté iniciando; inténtalo de nuevo en un minuto.',
    notKept:
      'Tu navegador no guardó el inicio de sesión. Permite las cookies de este sitio e inténtalo de nuevo.',
  },
})
