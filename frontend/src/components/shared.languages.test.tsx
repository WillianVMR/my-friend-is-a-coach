import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { NetworkError } from '../api/http'
import { timing, whenAwake } from '../api/wake'
import { loggedOut, stubBackend } from '../test/backend'
import { speaking } from '../test/language'
import { renderApp } from '../test/render'
import { OnThisPage } from './OnThisPage'
import { Pending } from './Pending'
import { Problem } from './Problem'

const ME = 'GET /api/v1/auth/me'
const usual = { ...timing }

afterEach(() => {
  Object.assign(timing, usual)
})

describe('an answer on its way', () => {
  it('says so in Portuguese, and that the server is waking up', async () => {
    speaking('pt')
    timing.slowMs = 1
    render(<Pending />)
    expect(screen.getByRole('status')).toHaveTextContent('Carregando…')

    let answer!: () => void
    const held = new Promise<void>((resolve) => {
      answer = resolve
    })
    const asked = whenAwake(() => held)
    expect(
      await screen.findByText(
        'Iniciando o servidor. Isso pode levar cerca de um minuto.',
      ),
    ).toBeInTheDocument()

    await act(async () => {
      answer()
      await asked
    })
    expect(screen.getByRole('status')).toHaveTextContent('Carregando…')
  })
})

describe('an answer that did not come', () => {
  it('says so in Spanish, with a way to ask again', async () => {
    speaking('es')
    const user = userEvent.setup()
    const again = vi.fn()
    render(
      <Problem error={new NetworkError()} retrying={false} onRetry={again} />,
    )

    expect(screen.getByRole('alert')).toHaveTextContent(
      'No se puede conectar con el servidor.',
    )
    await user.click(screen.getByRole('button', { name: 'Intentar de nuevo' }))
    expect(again).toHaveBeenCalledOnce()
  })
})

describe('who is logged in', () => {
  it('is being asked, then could not be, in Portuguese', async () => {
    speaking('pt')
    const user = userEvent.setup()
    let fail!: () => void
    const held = new Promise<Response>((_resolve, reject) => {
      fail = () => reject(new TypeError('Failed to fetch'))
    })
    let asked = 0
    stubBackend({ [ME]: () => (asked++ === 0 ? held : loggedOut()) })
    renderApp('/calendar')
    expect(screen.getByText('Verificando sua sessão…')).toBeInTheDocument()

    await act(async () => fail())

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Não foi possível conectar ao servidor. Ele pode estar iniciando.',
    )
    await user.click(screen.getByRole('button', { name: 'Tentar de novo' }))
    expect(await screen.findByLabelText('Senha')).toBeInTheDocument()
  })
})

describe('the sections of a page', () => {
  it('are named in Spanish, and keep the names the page gives them', () => {
    speaking('es')
    render(
      <MemoryRouter>
        <OnThisPage
          sections={[{ id: 'one', name: 'One' }]}
          className={undefined}
        />
      </MemoryRouter>,
    )

    expect(
      screen.getByRole('navigation', { name: 'En esta página' }),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'One' })).toHaveAttribute(
      'href',
      '#one',
    )
  })
})
