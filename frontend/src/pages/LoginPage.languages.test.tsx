import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { loggedOut, noContent, stubBackend } from '../test/backend'
import { browserSpeaks, offerEveryLanguage, speaking } from '../test/language'
import { renderApp } from '../test/render'

const ME = 'GET /api/v1/auth/me'
const LOGIN = 'POST /api/v1/auth/login'

afterEach(() => {
  vi.restoreAllMocks()
})

const refused = (status: number, wait?: number) => () =>
  Response.json(
    { detail: 'Not shown' },
    {
      status,
      headers: wait === undefined ? {} : { 'Retry-After': String(wait) },
    },
  )

const LANGUAGES = [
  {
    language: 'en',
    name: 'Name',
    help: 'The owner can leave this empty.',
    password: 'Password',
    logIn: 'Log in',
    wrong: 'Wrong name or password.',
    later: 'Too many attempts. Try again later.',
    one: 'Too many attempts. Try again in 1 minute.',
    more: 'Too many attempts. Try again in 10 minutes.',
    unreachable:
      "Can't reach the server. It may be waking up; try again in a minute.",
    notKept:
      'Your browser did not keep the login. Allow cookies for this site and try again.',
  },
  {
    language: 'pt',
    name: 'Nome',
    help: 'Na conta principal, este campo pode ficar vazio.',
    password: 'Senha',
    logIn: 'Entrar',
    wrong: 'Nome ou senha incorretos.',
    later: 'Muitas tentativas. Tente de novo mais tarde.',
    one: 'Muitas tentativas. Tente de novo em 1 minuto.',
    more: 'Muitas tentativas. Tente de novo em 10 minutos.',
    unreachable:
      'Não foi possível conectar ao servidor. Ele pode estar iniciando; tente de novo em um minuto.',
    notKept:
      'Seu navegador não guardou o login. Permita os cookies deste site e tente de novo.',
  },
  {
    language: 'es',
    name: 'Nombre',
    help: 'En la cuenta principal, este campo puede quedar vacío.',
    password: 'Contraseña',
    logIn: 'Iniciar sesión',
    wrong: 'Nombre o contraseña incorrectos.',
    later: 'Demasiados intentos. Inténtalo de nuevo más tarde.',
    one: 'Demasiados intentos. Inténtalo de nuevo en 1 minuto.',
    more: 'Demasiados intentos. Inténtalo de nuevo en 10 minutos.',
    unreachable:
      'No se puede conectar con el servidor. Es posible que se esté iniciando; inténtalo de nuevo en un minuto.',
    notKept:
      'Tu navegador no guardó el inicio de sesión. Permite las cookies de este sitio e inténtalo de nuevo.',
  },
] as const

describe.each(LANGUAGES)('the login page in $language', (said) => {
  it('names its fields and its button, and keeps the name of the application', async () => {
    speaking(said.language)
    stubBackend({ [ME]: loggedOut })
    renderApp('/login')

    expect(await screen.findByLabelText(said.name)).toHaveAccessibleDescription(
      said.help,
    )
    expect(screen.getByLabelText(said.password)).toBeRequired()
    expect(screen.getByRole('button', { name: said.logIn })).toBeEnabled()
    expect(
      screen.getByRole('heading', { name: 'My Friend Is a Coach' }),
    ).toBeInTheDocument()
  })

  it.each([
    ['a wrong name or password', refused(401), said.wrong],
    ['too many attempts', refused(429), said.later],
    ['a wait of a minute', refused(429, 60), said.one],
    ['a longer wait', refused(429, 541), said.more],
    ['a server that does not answer', () => Response.error(), said.unreachable],
    ['a login the browser did not keep', noContent, said.notKept],
  ])('says %s', async (_case, answer, sentence) => {
    const user = userEvent.setup()
    speaking(said.language)
    stubBackend({ [ME]: loggedOut, [LOGIN]: answer })
    renderApp('/login')

    await user.type(await screen.findByLabelText(said.password), 'made up')
    await user.click(screen.getByRole('button', { name: said.logIn }))

    expect((await screen.findByRole('alert')).textContent).toBe(sentence)
  })
})

it('follows the browser of somebody who never logged in here', async () => {
  offerEveryLanguage()
  browserSpeaks('pt-BR', 'en')
  stubBackend({ [ME]: loggedOut })
  renderApp('/login')

  expect(await screen.findByRole('button', { name: 'Entrar' })).toBeEnabled()
})
