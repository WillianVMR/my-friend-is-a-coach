import { act, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { ASK_AGAIN_AFTER_MS, page } from '../api/version'
import { loggedIn, loggedOut, stubBackend } from '../test/backend'
import { itIs } from '../test/clock'
import { calendarExample } from '../test/examples'
import { accountLanguageRoutes, speaking } from '../test/language'
import { renderApp } from '../test/render'

const OURS = '/assets/index-DqTv3mXa.js'
const NEWER = '/assets/index-B7_k-0Zs.js'
const NOTICE = 'A new version is out.'
const ROUTES = {
  'GET /api/v1/auth/me': loggedIn,
  'GET /api/v1/calendar?from=2026-11-01&to=2026-11-30': () =>
    Response.json(calendarExample),
}

/** The application's page as the build writes it, naming `script`. */
const built = (script: string) => () =>
  new Response(
    `<!doctype html><html lang="en"><head><title>My Friend Is a Coach</title>
    <script type="module" crossorigin src="${script}"></script>
    <link rel="stylesheet" crossorigin href="/assets/index-C1x2y3z4.css">
    </head><body><div id="root"></div></body></html>`,
    { headers: { 'Content-Type': 'text/html; charset=utf-8' } },
  )

/** Make this page one that was loaded with `script`, as the browser holds it. */
function loadedWith(script: string) {
  const element = document.createElement('script')
  element.type = 'module'
  element.setAttribute('src', script)
  element.dataset.ofTheTest = ''
  document.head.append(element)
}

let visibility: DocumentVisibilityState = 'visible'

/** Leave the tab, or come back to it. */
function tab(state: DocumentVisibilityState) {
  visibility = state
  act(() => {
    document.dispatchEvent(new Event('visibilitychange', { bubbles: true }))
  })
}

function comeBack() {
  tab('hidden')
  tab('visible')
}

/** Long enough for an answer to be read and drawn. */
const settled = () =>
  act(() => new Promise<void>((done) => setTimeout(done, 30)))

const asked = (calls: { path: string }[]) =>
  calls.filter((call) => call.path === '/').length

async function open(front?: () => Response | Promise<Response>) {
  const calls = stubBackend({ ...ROUTES, ...(front && { 'GET /': front }) })
  const { unmount } = renderApp('/calendar')
  await screen.findByRole('navigation', { name: 'Screens' })
  return { calls, unmount }
}

beforeEach(() => {
  itIs('2026-11-26')
  visibility = 'visible'
  vi.spyOn(document, 'visibilityState', 'get').mockImplementation(
    () => visibility,
  )
})

afterEach(() => {
  vi.restoreAllMocks()
  for (const one of document.querySelectorAll('[data-of-the-test]')) {
    one.remove()
  }
})

describe('a new version of the application', () => {
  it('is said once the tab comes back and the page names another script', async () => {
    loadedWith(OURS)
    const { calls } = await open(built(NEWER))
    expect(asked(calls)).toBe(0)

    tab('hidden')
    await settled()
    expect(asked(calls)).toBe(0)

    tab('visible')
    expect(await screen.findByText(NOTICE)).toBeInTheDocument()
    expect(asked(calls)).toBe(1)
  })

  it('is looked for when the window has the focus again, for a tab that never left the view', async () => {
    loadedWith(OURS)
    await open(built(NEWER))
    act(() => {
      window.dispatchEvent(new Event('focus'))
    })
    expect(await screen.findByText(NOTICE)).toBeInTheDocument()
  })

  it('reads the page past the cache of the browser', async () => {
    loadedWith(OURS)
    await open(built(OURS))
    comeBack()
    await settled()
    expect(vi.mocked(fetch)).toHaveBeenCalledWith(
      '/',
      expect.objectContaining({ cache: 'no-cache' }),
    )
  })

  it('is not said while the page names the same script', async () => {
    loadedWith(OURS)
    const { calls } = await open(built(OURS))
    comeBack()
    await settled()
    expect(asked(calls)).toBe(1)
    expect(screen.queryByText(NOTICE)).not.toBeInTheDocument()
    expect(
      screen.queryByRole('button', { name: 'Reload' }),
    ).not.toBeInTheDocument()
  })

  it.each([
    ['no answer', () => Promise.reject(new TypeError('Failed to fetch'))],
    ['an error', () => new Response('Bad gateway', { status: 502 })],
    [
      "a page of the host's own",
      () =>
        new Response(
          '<!doctype html><script type="module" src="/loading.js"></script>',
          { headers: { 'Content-Type': 'text/html' } },
        ),
    ],
    ['something that is no page', () => Response.json({ status: 'ok' })],
  ])('is not said on %s, and nothing else is', async (_, front) => {
    loadedWith(OURS)
    const { calls } = await open(front)
    comeBack()
    await settled()
    expect(asked(calls)).toBe(1)
    expect(screen.queryByText(NOTICE)).not.toBeInTheDocument()
    expect(screen.queryByRole('alert')).not.toBeInTheDocument()
  })

  it.each([
    ['no script of a build', null],
    ['the script of the development server', '/src/main.tsx'],
  ])('is never looked for by a page with %s', async (_, script) => {
    if (script !== null) loadedWith(script)
    // No route for `/`: a request to it would fail the test.
    const { calls } = await open()
    comeBack()
    await settled()
    expect(asked(calls)).toBe(0)
  })

  it('is looked for once in a while, however often the tab comes back', async () => {
    loadedWith(OURS)
    const { calls } = await open(built(OURS))
    comeBack()
    comeBack()
    vi.setSystemTime(Date.now() + ASK_AGAIN_AFTER_MS - 1)
    comeBack()
    await settled()
    expect(asked(calls)).toBe(1)

    vi.setSystemTime(Date.now() + 1)
    await settled()
    expect(asked(calls)).toBe(1)
    comeBack()
    await settled()
    expect(asked(calls)).toBe(2)
  })

  it('is not looked for again once it was seen, and stays said', async () => {
    loadedWith(OURS)
    const { calls, unmount } = await open(built(NEWER))
    comeBack()
    await screen.findByText(NOTICE)
    vi.setSystemTime(Date.now() + 2 * ASK_AGAIN_AFTER_MS)
    comeBack()
    await settled()
    expect(asked(calls)).toBe(1)

    // As a change of the language does, which mounts everything again.
    unmount()
    renderApp('/calendar')
    expect(await screen.findByText(NOTICE)).toBeInTheDocument()
  })

  it('is announced politely, and reloads only when asked, from the keyboard too', async () => {
    const reload = vi.spyOn(page, 'reload').mockImplementation(() => {})
    const user = userEvent.setup()
    loadedWith(OURS)
    await open(built(NEWER))
    // The region is there before its words, or they are not announced.
    const main = screen.getByRole('main')
    const region = main.querySelector('[aria-live="polite"]')
    expect(region).toBeEmptyDOMElement()

    comeBack()
    const button = await within(main).findByRole('button', { name: 'Reload' })
    expect(region).toHaveTextContent(NOTICE)
    expect(reload).not.toHaveBeenCalled()

    // The first thing after the header.
    screen.getByRole('button', { name: 'Log out' }).focus()
    await user.tab()
    expect(button).toHaveFocus()
    await user.keyboard('{Enter}')
    expect(reload).toHaveBeenCalledTimes(1)
  })

  it('is neither looked for nor said before the login', async () => {
    loadedWith(OURS)
    const calls = stubBackend({ 'GET /api/v1/auth/me': loggedOut })
    renderApp('/calendar')
    await screen.findByLabelText('Password')
    comeBack()
    await settled()
    expect(asked(calls)).toBe(0)
  })

  it.each([
    ['pt', 'Telas', 'Saiu uma versão nova.', 'Recarregar'],
    ['es', 'Pantallas', 'Hay una versión nueva.', 'Recargar'],
  ] as const)('is said in %s', async (language, screens, notice, reload) => {
    speaking(language)
    loadedWith(OURS)
    stubBackend({
      ...ROUTES,
      ...accountLanguageRoutes(language),
      'GET /': built(NEWER),
    })
    renderApp('/calendar')
    await screen.findByRole('navigation', { name: screens })
    comeBack()
    expect(await screen.findByText(notice)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: reload })).toBeInTheDocument()
  })
})
