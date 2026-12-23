import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it } from 'vitest'
import { loggedIn, noContent, stubBackend } from '../test/backend'
import { itIs } from '../test/clock'
import { calendarExample } from '../test/examples'
import { accountLanguageRoutes, speaking } from '../test/language'
import { renderApp } from '../test/render'

const LOGOUT = 'POST /api/v1/auth/logout'
const CALENDAR = {
  'GET /api/v1/calendar?from=2026-11-01&to=2026-11-30': () =>
    Response.json(calendarExample),
}

beforeEach(() => {
  itIs('2026-11-26')
})

describe.each([
  {
    language: 'pt',
    screens: 'Telas',
    names: ['Calendário', 'Planejamento', 'Estatísticas', 'Configurações'],
    coach: 'Treinador',
    logOut: 'Sair',
    password: 'Senha',
  },
  {
    language: 'es',
    screens: 'Pantallas',
    names: ['Calendario', 'Planificación', 'Estadísticas', 'Configuración'],
    coach: 'Entrenador',
    logOut: 'Cerrar sesión',
    password: 'Contraseña',
  },
] as const)('the frame in $language', (said) => {
  it('names the screens, which lead where they led, the coach and the way out', async () => {
    const user = userEvent.setup()
    speaking(said.language)
    stubBackend({
      'GET /api/v1/auth/me': loggedIn,
      [LOGOUT]: noContent,
      ...accountLanguageRoutes(said.language),
      ...CALENDAR,
    })
    renderApp('/calendar')

    const navigation = await screen.findByRole('navigation', {
      name: said.screens,
    })
    const links = within(navigation).getAllByRole('link')
    expect(links.map((link) => link.textContent)).toEqual(said.names)
    expect(links.map((link) => link.getAttribute('href'))).toEqual([
      '/calendar',
      '/planning',
      '/statistics',
      '/settings',
    ])
    expect(screen.getByRole('button', { name: said.coach })).toHaveAttribute(
      'aria-expanded',
      'false',
    )
    expect(screen.getByText('My Friend Is a Coach')).toBeInTheDocument()

    await user.click(screen.getByRole('button', { name: said.logOut }))
    expect(await screen.findByLabelText(said.password)).toBeInTheDocument()
  })
})
