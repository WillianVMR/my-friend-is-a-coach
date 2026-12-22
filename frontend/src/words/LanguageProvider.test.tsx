import { act, render, screen, waitFor } from '@testing-library/react'
import { QueryClientProvider, useQuery } from '@tanstack/react-query'
import userEvent from '@testing-library/user-event'
import { useState } from 'react'
import { MemoryRouter, Route, Routes, useLocation } from 'react-router'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { getJson } from '../api/http'
import { createQueryClient } from '../api/queryClient'
import { useAccount } from '../auth/account'
import { RequireSession } from '../auth/RequireSession'
import { formatDay } from '../format'
import {
  loggedIn,
  loggedOut,
  noContent,
  stubBackend,
  type Asked,
  type RecordedCall,
} from '../test/backend'
import { itIs } from '../test/clock'
import { accountLanguageExample, calendarExample } from '../test/examples'
import {
  accountLanguageRoutes,
  browserSpeaks,
  offerEveryLanguage,
} from '../test/language'
import { renderApp } from '../test/render'
import { LANGUAGE_STORAGE_KEY } from './choice'
import { currentLanguage, type Language } from './language'
import { LanguageProvider } from './LanguageProvider'
import { useLanguage } from './useLanguage'

const ME = 'GET /api/v1/auth/me'
const READ = 'GET /api/v1/language'
const SAVE = 'PUT /api/v1/language'
const SENTENCE = 'GET /api/v1/sentence'

const remembered = () => localStorage.getItem(LANGUAGE_STORAGE_KEY)
const remember = (language: string) =>
  localStorage.setItem(LANGUAGE_STORAGE_KEY, language)
const times = (calls: RecordedCall[], route: string) =>
  calls.filter((call) => `${call.method} ${call.path}` === route).length

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllEnvs()
  window.history.replaceState(null, '', '/')
})

/** A made-up server sentence, worded by the header of the request. */
const sentence = {
  [SENTENCE]: (asked?: Asked) =>
    Response.json({
      said: { en: 'A rest day', pt: 'Um dia livre', es: 'Un día libre' }[
        asked?.language as Language
      ],
    }),
}

/** A made-up screen: a date, a sentence of the server, a box with a state of its own. */
function Screen() {
  const { language } = useLanguage()
  const { saveLanguage, logOut } = useAccount()
  const [typed, setTyped] = useState('')
  const [failed, setFailed] = useState(false)
  const said = useQuery({
    queryKey: ['sentence'],
    queryFn: () => getJson<{ said: string }>('/api/v1/sentence'),
  }).data?.said
  const save = (chosen: Language) => () =>
    void saveLanguage(chosen).catch(() => setFailed(true))
  return (
    <main>
      <p>In {language}</p>
      <p>{formatDay('2026-12-22')}</p>
      <p>{said}</p>
      <p>At {useLocation().pathname}</p>
      <input
        aria-label="Typed"
        value={typed}
        onChange={(event) => setTyped(event.target.value)}
      />
      <button onClick={save('es')}>Save es</button>
      <button onClick={save('en')}>Save en</button>
      <button onClick={() => void logOut()}>Leave</button>
      {failed && <p role="alert">Not saved</p>}
    </main>
  )
}

const Login = () => <p>Login in {useLanguage().language}</p>

const renderScreen = () =>
  render(
    <QueryClientProvider client={createQueryClient()}>
      <MemoryRouter initialEntries={['/one', '/two']} initialIndex={0}>
        <LanguageProvider>
          <Routes>
            <Route path="/login" element={<Login />} />
            <Route element={<RequireSession />}>
              <Route path="*" element={<Screen />} />
            </Route>
          </Routes>
        </LanguageProvider>
      </MemoryRouter>
    </QueryClientProvider>,
  )

/** What the provider starts in, with nothing read of any account. */
function startsIn(): Language {
  const { unmount } = render(
    <QueryClientProvider client={createQueryClient()}>
      <LanguageProvider>
        <p>Something</p>
      </LanguageProvider>
    </QueryClientProvider>,
  )
  unmount()
  return currentLanguage()
}

describe('the language to start in, when all three are offered', () => {
  it('is the one this browser used last, before its own', () => {
    offerEveryLanguage()
    browserSpeaks('pt-BR')
    remember('es')
    expect(startsIn()).toBe('es')
  })

  it('is the first of the browser’s languages that is offered, by its first part', () => {
    offerEveryLanguage()
    browserSpeaks('fr-FR', 'PT-pt', 'es', 'en')
    expect(startsIn()).toBe('pt')
    // Following the browser is no choice, so nothing is remembered.
    expect(remembered()).toBeNull()
  })

  it('is English where the browser puts it first', () => {
    offerEveryLanguage()
    browserSpeaks('en-US', 'pt-BR')
    expect(startsIn()).toBe('en')
  })

  it('is English when nothing the browser speaks is offered', () => {
    offerEveryLanguage()
    browserSpeaks('fr', 'de')
    expect(startsIn()).toBe('en')
  })

  it('passes over something remembered that is no language of ours', () => {
    offerEveryLanguage()
    browserSpeaks('es-MX')
    remember('fr')
    expect(startsIn()).toBe('es')
  })

  it('goes on to the browser’s languages when its storage is refused', () => {
    offerEveryLanguage()
    browserSpeaks('es')
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new DOMException('Refused', 'SecurityError')
    })
    expect(startsIn()).toBe('es')
  })

  it.each([
    ['en', 'en'],
    ['pt', 'pt-BR'],
    ['es', 'es'],
  ])('is said by the page: %s as %s', (language, said) => {
    offerEveryLanguage()
    remember(language)
    startsIn()
    expect(document.documentElement).toHaveAttribute('lang', said)
  })
})

describe('the language in the address', () => {
  it('chooses in the mock, and is remembered', () => {
    vi.stubEnv('MODE', 'mock')
    window.history.replaceState(null, '', '/planning?plan=taper&language=pt')
    offerEveryLanguage()
    remember('es')
    expect(startsIn()).toBe('pt')
    expect(remembered()).toBe('pt')
    expect(window.location.search).toBe('?plan=taper&language=pt')
  })

  it('is left alone when it is none of ours', () => {
    vi.stubEnv('MODE', 'mock')
    window.history.replaceState(null, '', '/?language=fr')
    offerEveryLanguage()
    remember('es')
    expect(startsIn()).toBe('es')
  })

  it('says nothing outside the mock', () => {
    window.history.replaceState(null, '', '/?language=pt')
    offerEveryLanguage()
    remember('es')
    expect(startsIn()).toBe('es')
  })
})

describe('the account’s language', () => {
  it('goes before the browser’s once read, and is remembered', async () => {
    offerEveryLanguage()
    remember('es')
    const calls = stubBackend({
      [ME]: loggedIn,
      ...accountLanguageRoutes(accountLanguageExample.language),
      ...sentence,
    })
    renderScreen()

    expect(await screen.findByText('In pt')).toBeInTheDocument()
    expect(await screen.findByText('Um dia livre')).toBeInTheDocument()
    expect(remembered()).toBe('pt')
    expect(document.documentElement).toHaveAttribute('lang', 'pt-BR')
    // Read again by the tree mounted again, and then no more.
    expect(times(calls, READ)).toBe(2)
    expect(times(calls, ME)).toBe(1)
  })

  it('leaves things as they were when it was never chosen', async () => {
    offerEveryLanguage()
    browserSpeaks('es-AR')
    const calls = stubBackend({
      [ME]: loggedIn,
      ...accountLanguageRoutes(null),
      ...sentence,
    })
    renderScreen()

    expect(await screen.findByText('Un día libre')).toBeInTheDocument()
    await waitFor(() => expect(times(calls, READ)).toBe(1))
    expect(screen.getByText('In es')).toBeInTheDocument()
    expect(remembered()).toBeNull()
    expect(times(calls, ME)).toBe(1)
  })

  it('leaves things as they were when it cannot be read', async () => {
    offerEveryLanguage()
    remember('pt')
    const calls = stubBackend({
      [ME]: loggedIn,
      [READ]: () => Response.json({ detail: 'No' }, { status: 404 }),
      ...sentence,
    })
    renderScreen()

    expect(await screen.findByText('Um dia livre')).toBeInTheDocument()
    await waitFor(() => expect(times(calls, READ)).toBe(1))
    expect(screen.getByText('In pt')).toBeInTheDocument()
  })

  it('is not asked for on the login page', async () => {
    offerEveryLanguage()
    remember('pt')
    // A request for the language has no route here, and would fail the test.
    stubBackend({ [ME]: loggedOut })
    renderApp('/login')

    expect(await screen.findByLabelText('Password')).toBeInTheDocument()
    expect(document.documentElement).toHaveAttribute('lang', 'pt-BR')
  })
})

describe('choosing a language', () => {
  it('stores it, speaks it, and leaves nothing of the old one on screen', async () => {
    const user = userEvent.setup()
    offerEveryLanguage()
    remember('pt')
    const calls = stubBackend({
      [ME]: loggedIn,
      ...accountLanguageRoutes('pt'),
      ...sentence,
    })
    renderScreen()
    await screen.findByText('Um dia livre')
    expect(screen.getByText('22 de dez. de 2026')).toBeInTheDocument()
    await user.type(screen.getByLabelText('Typed'), 'something')
    // Everything the screen shows from here on, change by change.
    const shown: string[] = []
    const watching = new MutationObserver(() =>
      shown.push(document.body.textContent),
    )
    watching.observe(document.body, { childList: true, subtree: true })

    await user.click(screen.getByRole('button', { name: 'Save es' }))

    expect(await screen.findByText('Un día libre')).toBeInTheDocument()
    expect(screen.getByText('22 dic 2026')).toBeInTheDocument()
    expect(document.body).not.toHaveTextContent('Um dia livre')
    expect(document.body).not.toHaveTextContent('22 de dez. de 2026')
    // Mounted again, in the same place.
    expect(screen.getByLabelText('Typed')).toHaveValue('')
    expect(screen.getByText('At /one')).toBeInTheDocument()
    expect(calls).toContainEqual({
      method: 'PUT',
      path: '/api/v1/language',
      body: { language: 'es' },
    })
    // What the server words was asked again. Who is logged in was not.
    expect(times(calls, SENTENCE)).toBe(2)
    expect(times(calls, ME)).toBe(1)
    watching.disconnect()
    expect(shown.some((text) => text.includes('Un día libre'))).toBe(true)
    expect(shown.filter((text) => text.includes('Checking'))).toEqual([])
    expect(remembered()).toBe('es')
    expect(document.documentElement).toHaveAttribute('lang', 'es')
  })

  it('shows nothing in the old language while the new answers are on their way', async () => {
    const user = userEvent.setup()
    offerEveryLanguage()
    remember('pt')
    let answer!: () => void
    const held = new Promise<void>((resolve) => {
      answer = resolve
    })
    stubBackend({
      [ME]: loggedIn,
      ...accountLanguageRoutes('pt'),
      [SENTENCE]: async (asked) => {
        if (asked?.language === 'es') await held
        return sentence[SENTENCE](asked)
      },
    })
    renderScreen()
    await screen.findByText('Um dia livre')

    await user.click(screen.getByRole('button', { name: 'Save es' }))

    expect(await screen.findByText('In es')).toBeInTheDocument()
    expect(document.body).not.toHaveTextContent('Um dia livre')
    await act(async () => answer())
    expect(await screen.findByText('Un día libre')).toBeInTheDocument()
  })

  it('stores the one already spoken without starting over', async () => {
    const user = userEvent.setup()
    offerEveryLanguage()
    remember('es')
    const calls = stubBackend({
      [ME]: loggedIn,
      ...accountLanguageRoutes(null),
      ...sentence,
    })
    renderScreen()
    await screen.findByText('Un día libre')
    await user.type(screen.getByLabelText('Typed'), 'something')

    await user.click(screen.getByRole('button', { name: 'Save es' }))

    await waitFor(() => expect(times(calls, SAVE)).toBe(1))
    expect(screen.getByLabelText('Typed')).toHaveValue('something')
    expect(times(calls, ME)).toBe(1)
  })

  it('leaves the language as it was when it cannot be stored', async () => {
    const user = userEvent.setup()
    offerEveryLanguage()
    remember('pt')
    const calls = stubBackend({
      [ME]: loggedIn,
      ...accountLanguageRoutes('pt'),
      [SAVE]: () => Response.json({ detail: 'No' }, { status: 422 }),
      ...sentence,
    })
    renderScreen()
    await screen.findByText('Um dia livre')

    await user.click(screen.getByRole('button', { name: 'Save en' }))

    expect(await screen.findByRole('alert')).toHaveTextContent('Not saved')
    expect(screen.getByText('In pt')).toBeInTheDocument()
    expect(remembered()).toBe('pt')
    expect(times(calls, ME)).toBe(1)
  })
})

describe('a choice answered after the login it was made in ended', () => {
  it('is not spoken to whoever comes next', async () => {
    const user = userEvent.setup()
    offerEveryLanguage()
    remember('pt')
    let answer!: (saved: Response) => void
    const held = new Promise<Response>((resolve) => {
      answer = resolve
    })
    stubBackend({
      [ME]: loggedIn,
      'POST /api/v1/auth/logout': noContent,
      ...accountLanguageRoutes('pt'),
      [SAVE]: () => held,
      ...sentence,
    })
    renderScreen()
    await user.click(await screen.findByRole('button', { name: 'Save es' }))
    await user.click(screen.getByRole('button', { name: 'Leave' }))
    await screen.findByText('Login in pt')

    await act(async () => answer(Response.json({ language: 'es' })))

    expect(screen.getByText('Login in pt')).toBeInTheDocument()
    expect(remembered()).toBe('pt')
  })
})

describe('while only English is offered', () => {
  it('is English whatever the browser says, touches no storage and asks nothing', async () => {
    itIs('2026-11-26')
    browserSpeaks('pt-BR', 'pt')
    remember('es')
    const touched = (
      ['getItem', 'setItem', 'removeItem', 'clear'] as const
    ).map((method) => vi.spyOn(Storage.prototype, method))
    const calls = stubBackend({
      [ME]: loggedIn,
      'GET /api/v1/calendar?from=2026-11-01&to=2026-11-30': () =>
        Response.json(calendarExample),
    })
    renderApp('/calendar')

    await screen.findByRole('heading', { level: 1, name: 'Calendar' })
    expect(document.documentElement).toHaveAttribute('lang', 'en')
    for (const method of touched) expect(method).not.toHaveBeenCalled()
    expect(calls.filter((call) => call.path.includes('language'))).toEqual([])
  })

  it('does not apply another one', async () => {
    const user = userEvent.setup()
    function Reads() {
      const { language, apply } = useLanguage()
      return <button onClick={() => apply('pt')}>In {language}</button>
    }
    render(
      <QueryClientProvider client={createQueryClient()}>
        <LanguageProvider>
          <Reads />
        </LanguageProvider>
      </QueryClientProvider>,
    )
    await user.click(screen.getByRole('button'))
    expect(screen.getByRole('button')).toHaveTextContent('In en')
    expect(currentLanguage()).toBe('en')
    expect(remembered()).toBeNull()
  })
})

describe('what is offered', () => {
  it('is all three in the mock alone', async () => {
    const { offeredLanguages, offerInATest } = await import('./offered')
    offerInATest(null)
    expect(offeredLanguages()).toEqual(['en'])
    vi.stubEnv('MODE', 'production')
    expect(offeredLanguages()).toEqual(['en'])
    vi.stubEnv('MODE', 'mock')
    expect(offeredLanguages()).toEqual(['en', 'pt', 'es'])
  })
})
