import { act, screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { stubBackend, type RecordedCall } from '../../test/backend'
import { itIs } from '../../test/clock'
import { calendarExample } from '../../test/examples'
import { accountLanguageRoutes, speaking } from '../../test/language'
import { renderApp } from '../../test/render'
import { settingsRoutes } from '../../test/settings'
import { LANGUAGE_STORAGE_KEY } from '../../words/choice'
import { currentLanguage, type Language } from '../../words/language'

/**
 * The Language section of Settings: how it reads in each language, and what a
 * save does. How a language is stored and spoken is `LanguageProvider.test.tsx`'s.
 */

const READ = 'GET /api/v1/language'
const SAVE = 'PUT /api/v1/language'
const NAMES = ['English', 'Português', 'Español']

const SAID = [
  {
    language: 'en',
    settings: 'Settings',
    name: 'Language',
    lede: 'The language of the application, on every device you log in on.',
    choose: 'Choose a language',
    startsAgain:
      'Saving another language starts the page again in it. Anything typed elsewhere and not saved is lost.',
    save: 'Save',
    own: 'English',
  },
  {
    language: 'pt',
    settings: 'Configurações',
    name: 'Idioma',
    lede: 'O idioma do aplicativo, em todos os dispositivos em que você entra na sua conta.',
    choose: 'Escolha um idioma',
    startsAgain:
      'Ao salvar outro idioma, a página recomeça nesse idioma. O que você digitou em outro lugar e não salvou se perde.',
    save: 'Salvar',
    own: 'Português',
  },
  {
    language: 'es',
    settings: 'Configuración',
    name: 'Idioma',
    lede: 'El idioma de la aplicación, en todos los dispositivos en los que inicias sesión.',
    choose: 'Elige un idioma',
    startsAgain:
      'Al guardar otro idioma, la página vuelve a empezar en ese idioma. Lo que escribiste en otra parte y no guardaste se pierde.',
    save: 'Guardar',
    own: 'Español',
  },
] as const

function open(
  language: Language,
  path = '/settings',
  routes: Parameters<typeof stubBackend>[0] = {},
): RecordedCall[] {
  speaking(language)
  const calls = stubBackend({ ...settingsRoutes(), ...routes })
  renderApp(path)
  return calls
}

const section = (name: string) => screen.findByRole('region', { name })
const radio = (inside: HTMLElement, name: string) =>
  within(inside).getByRole('radio', { name })
const asked = (calls: RecordedCall[], route: string) =>
  calls.filter((call) => `${call.method} ${call.path}` === route)

describe.each(SAID)('the Language section in $language', (said) => {
  it('offers each language by its own name, with the one spoken chosen', async () => {
    const calls = open(said.language)
    const language = await section(said.name)

    expect(within(language).getByText(said.lede)).toBeInTheDocument()
    const group = within(language).getByRole('group', { name: said.choose })
    expect(group).toHaveAccessibleDescription(said.startsAgain)
    expect(
      within(group)
        .getAllByRole('radio')
        .map((one) => one.closest('label')?.textContent),
    ).toEqual(NAMES)
    expect(radio(group, said.own)).toBeChecked()
    expect(
      within(language).getByRole('button', { name: said.save }),
    ).toBeEnabled()
    // The reader of the account's language asks, and the section does not.
    await waitFor(() => expect(asked(calls, READ)).toHaveLength(1))
  })

  it('stores the language already spoken, and nothing else happens', async () => {
    const user = userEvent.setup()
    const calls = open(said.language)
    const language = await section(said.name)
    const save = within(language).getByRole('button', { name: said.save })

    await user.click(save)

    await waitFor(() => expect(asked(calls, SAVE)).toHaveLength(1))
    expect(asked(calls, SAVE)[0]?.body).toEqual({ language: said.language })
    await waitFor(() => expect(save).toHaveFocus())
    // The same section, not one mounted again.
    expect(language).toBeInTheDocument()
    expect(radio(language, said.own)).toBeChecked()
    expect(within(language).queryByRole('alert')).not.toBeInTheDocument()
  })
})

describe('saving another language', () => {
  const scrolled = vi.fn<(this: Element) => void>()

  beforeEach(() => {
    scrolled.mockClear()
    Element.prototype.scrollIntoView = scrolled
  })

  afterEach(() => {
    // jsdom has none of its own.
    delete (Element.prototype as Partial<Element>).scrollIntoView
  })

  it.each([
    ['from the top of the page', '/settings'],
    ['with the address at the section already', '/settings#language'],
  ])('speaks it, and stands at the section again, %s', async (_, path) => {
    const user = userEvent.setup()
    const calls = open('pt', path, accountLanguageRoutes('pt'))
    const before = await section('Idioma')
    if (path !== '/settings') {
      await waitFor(() => expect(scrolled).toHaveBeenCalled())
      scrolled.mockClear()
    }

    await user.click(radio(before, 'Español'))
    // Nothing changes before Save.
    expect(asked(calls, SAVE)).toHaveLength(0)
    expect(currentLanguage()).toBe('pt')
    await user.click(within(before).getByRole('button', { name: 'Salvar' }))

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Configuración' }),
    ).toBeInTheDocument()
    expect(asked(calls, SAVE)).toEqual([
      {
        method: 'PUT',
        path: '/api/v1/language',
        body: { language: 'es' },
      },
    ])
    expect(before).not.toBeInTheDocument()
    const after = await section('Idioma')
    expect(within(after).getByText('Elige un idioma')).toBeInTheDocument()
    expect(radio(after, 'Español')).toBeChecked()
    await waitFor(() =>
      expect(
        within(after).getByRole('heading', { level: 2, name: 'Idioma' }),
      ).toHaveFocus(),
    )
    expect(scrolled.mock.contexts).toEqual([after])
  })

  it('can be pressed once while it is on its way', async () => {
    const user = userEvent.setup()
    let answer!: (saved: Response) => void
    open('pt', '/settings', {
      [SAVE]: () =>
        new Promise<Response>((resolve) => {
          answer = resolve
        }),
    })
    const language = await section('Idioma')
    await user.click(radio(language, 'English'))
    const save = within(language).getByRole('button', { name: 'Salvar' })
    await user.click(save)

    expect(save).toBeDisabled()
    for (const name of NAMES) expect(radio(language, name)).toBeDisabled()

    await act(async () => answer(Response.json({ language: 'en' })))
    expect(
      await screen.findByRole('heading', { level: 1, name: 'Settings' }),
    ).toBeInTheDocument()
  })

  it('does not bring back an athlete who went to another screen meanwhile', async () => {
    itIs('2026-11-26')
    const user = userEvent.setup()
    let answer!: (saved: Response) => void
    open('pt', '/settings', {
      [SAVE]: () =>
        new Promise<Response>((resolve) => {
          answer = resolve
        }),
      'GET /api/v1/calendar?from=2026-11-01&to=2026-11-30': () =>
        Response.json(calendarExample),
    })
    const language = await section('Idioma')
    await user.click(radio(language, 'English'))
    await user.click(within(language).getByRole('button', { name: 'Salvar' }))
    await user.click(screen.getByRole('link', { name: 'Calendário' }))
    await screen.findByRole('heading', { level: 1, name: 'Calendário' })

    await act(async () => answer(Response.json({ language: 'en' })))

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Calendar' }),
    ).toBeInTheDocument()
    expect(screen.queryByRole('region', { name: 'Language' })).toBeNull()
    expect(scrolled).not.toHaveBeenCalled()
  })

  it.each([
    ['pt', 'Salvar', 'O servidor respondeu com um erro.'],
    ['es', 'Guardar', 'El servidor respondió con un error.'],
  ] as const)(
    'says so in %s when it cannot be stored, and changes nothing',
    async (spoken, saveName, why) => {
      const user = userEvent.setup()
      const calls = open(spoken, '/settings', {
        [SAVE]: () => Response.json({ detail: 'Made up' }, { status: 500 }),
        // It is awake, so it is not waited for.
        'GET /health': () => Response.json({ status: 'ok' }),
      })
      const language = await section('Idioma')
      await user.click(radio(language, 'English'))
      const save = within(language).getByRole('button', { name: saveName })
      await user.click(save)

      expect(await within(language).findByRole('alert')).toHaveTextContent(why)
      expect(asked(calls, SAVE)).toHaveLength(1)
      expect(currentLanguage()).toBe(spoken)
      expect(localStorage.getItem(LANGUAGE_STORAGE_KEY)).toBe(spoken)
      expect(language).toBeInTheDocument()
      await waitFor(() => expect(save).toHaveFocus())
    },
  )
})
