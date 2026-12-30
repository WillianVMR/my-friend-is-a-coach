// The README's screenshots, made from the mock (`vite --mode mock`) and never
// from a backend: everything the mock shows is invented, which is why these
// images may be public.
//
//   pnpm screenshots                          every shot, into docs/images
//   SHOTS=coach-draft pnpm screenshots        only the shots named, by commas
//   CHROME=/path/to/chrome pnpm screenshots   a Chrome found nowhere usual
//
// It starts the mock on port 5179 and a headless Chrome with a profile of its
// own, and stops both when it ends, also on a failure. No dependency: Node's
// own fetch and WebSocket drive the Google Chrome installed on the machine
// over the DevTools protocol. The mock follows today's date, so the images
// differ from one day to the next.

import { spawn } from 'node:child_process'
import {
  existsSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  rmSync,
} from 'node:fs'
import { writeFile } from 'node:fs/promises'
import { tmpdir } from 'node:os'
import { dirname, join, resolve } from 'node:path'
import { fileURLToPath } from 'node:url'

/**
 * The shots. `path` is the address in the mock; its scenes (`plan=`,
 * `methodology=`, ...) are described in `frontend/mock/backend.ts`. A step is
 * one of:
 *   { wait: 'expression' }      until the expression is true in the page
 *   { click: 'expression' }     clicks the element the expression gives
 *   { type: 'text' }            types into the element that has the focus
 *   { run: 'expression' }       runs the expression in the page
 *   { scrollTo: 'expression' }  scrolls the window until the element's top is
 *                               just under the header that stays in view
 * After the steps the screen is let settle (see `settle`), then captured: the
 * window, or with `clip` the part from the top of the element `from` to the
 * bottom of `to` (or of `from`), as wide as the wider of the two, with `pad`
 * CSS pixels around it and `below` (`pad` if not given) under it.
 * Expressions may use the helpers in `HELPERS`.
 */
const SHOTS = [
  {
    name: 'planning-week',
    path: '/planning?plan=triathlon',
    viewport: { width: 1280, height: 900 },
    steps: [{ wait: `days()[2]` }],
    clip: { from: `section('Week of')`, to: `days()[2]`, pad: 24, below: 0 },
  },
  {
    name: 'coach-draft',
    path: '/planning?plan=triathlon',
    viewport: { width: 1280, height: 1640 },
    steps: [
      { wait: `askAbout('Endurance run on the treadmill')` },
      { click: `askAbout('Endurance run on the treadmill')` },
      { wait: `panel()?.querySelector('[aria-label="Attached workouts"]')` },
      { click: `panel().querySelector('textarea')` },
      {
        type: 'Could you swap this easy run for something with more quality in it?',
      },
      { click: `button('Send')` },
      // The stream has ended when the card offers its button and Send is back.
      { wait: `button('Use this week') && button('Send')` },
      {
        run: `[...panel().querySelectorAll('[class*="athlete"]')].at(-1).scrollIntoView({ block: 'start' })`,
      },
      { scrollTo: `section('Week of')` },
    ],
  },
  {
    name: 'calendar-month',
    path: '/calendar?plan=under-way',
    viewport: { width: 1280, height: 900 },
    steps: [
      { wait: `document.querySelector('a[href*="/calendar/planned/"]')` },
    ],
    clip: {
      from: `document.querySelector('main h1')`,
      to: `text('Load from Intervals.icu').closest('p').parentElement`,
      pad: 24,
    },
  },
  {
    name: 'planned-session',
    path: '/planning?plan=triathlon',
    viewport: { width: 1280, height: 900 },
    steps: [
      { wait: `link('Long intervals')` },
      { click: `link('Long intervals')` },
      {
        wait: `location.pathname.startsWith('/calendar/planned/') && section('Steps')`,
      },
    ],
    clip: {
      from: `link('Back to the calendar')`,
      to: `section('Steps')`,
      pad: 24,
      below: 12,
    },
  },
  {
    name: 'activity-recording',
    path: '/calendar/activity/long-ride',
    viewport: { width: 1280, height: 900 },
    steps: [
      {
        wait: `section('Recording')?.querySelectorAll('svg').length >= 4 && text('Height gained')`,
      },
    ],
    // Less than the space between two parts of the page, so neither the one
    // above nor what follows shows.
    clip: { from: `section('Recording')`, pad: 12 },
  },
  {
    name: 'statistics-fitness',
    path: '/statistics?sports=confirmed',
    viewport: { width: 1280, height: 900 },
    steps: [
      { wait: `section('Fitness, fatigue and form')?.querySelector('svg')` },
    ],
    clip: { from: `section('Fitness, fatigue and form')`, pad: 24 },
  },
  {
    name: 'statistics-intensity',
    path: '/statistics?sports=confirmed',
    viewport: { width: 1280, height: 900 },
    steps: [{ wait: `section('Intensity')?.querySelector('svg')` }],
    clip: { from: `section('Intensity')`, pad: 24 },
  },
  {
    name: 'planning-outline',
    path: '/planning?plan=triathlon',
    viewport: { width: 1280, height: 900 },
    steps: [{ wait: `section('The outline')?.querySelector('tbody tr')` }],
    clip: { from: `section('The outline')`, pad: 24 },
  },
  {
    name: 'phone-planning',
    path: '/planning?plan=triathlon',
    viewport: { width: 375, height: 1100, mobile: true },
    steps: [{ wait: `days()[0]` }, { scrollTo: `section('Week of')` }],
  },
]

const PORT = 5179
const ORIGIN = `http://localhost:${PORT}`
const SCALE = 2
const TIMEOUT_MS = 30_000

const here = dirname(fileURLToPath(import.meta.url))
const frontend = resolve(here, '..')
const out = resolve(frontend, '..', 'docs', 'images')

/** Helpers every expression of a step may use, defined in the page. */
const HELPERS = `
  // The innermost element whose text holds the words.
  window.text = (words) => [...document.querySelectorAll('body *')].find(
    (el) => el.children.length === 0 && el.textContent.includes(words))
  // A button by its accessible name, or its words.
  window.button = (words) => [...document.querySelectorAll('button')].find(
    (el) => el.getAttribute('aria-label') === words || el.textContent.trim() === words)
  window.link = (words) => [...document.querySelectorAll('a')].find(
    (el) => el.textContent.includes(words))
  // The section whose heading starts with the words.
  window.section = (words) => [...document.querySelectorAll('section')].find(
    (el) => el.querySelector('h2')?.textContent.trim().startsWith(words))
  // The days of the first week on Planning.
  window.days = () => [...document.querySelectorAll('[aria-label="Days of the week"] > li')]
  // "Ask the coach about this" on the row of a session on Planning.
  window.askAbout = (title) => [...document.querySelectorAll('button')].find(
    (el) => el.getAttribute('aria-label')?.startsWith('Ask the coach about this:')
      && el.getAttribute('aria-label').includes(title))
  window.panel = () => document.querySelector('[aria-label="Coach panel"]')
`

const CHROMES = [
  '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',
  '/Applications/Chromium.app/Contents/MacOS/Chromium',
  '/usr/bin/google-chrome',
  '/usr/bin/google-chrome-stable',
  '/usr/bin/chromium',
  '/usr/bin/chromium-browser',
]

function chromePath() {
  const asked = process.env.CHROME
  if (asked !== undefined && asked !== '') {
    if (existsSync(asked)) return asked
    throw new Error(`CHROME names ${asked}, and there is no file there.`)
  }
  const found = CHROMES.find((one) => existsSync(one))
  if (found === undefined) {
    throw new Error(
      'Google Chrome was not found in its usual places; set CHROME to its path.',
    )
  }
  return found
}

/** Until `check` gives something other than false or undefined, or the time is up. */
async function until(what, check, timeout = TIMEOUT_MS) {
  const end = Date.now() + timeout
  for (;;) {
    const got = await check()
    if (got !== undefined && got !== false) return got
    if (Date.now() > end) {
      const said = typeof what === 'function' ? what() : what
      throw new Error(`Timed out waiting for ${said}.`)
    }
    await new Promise((done) => setTimeout(done, 100))
  }
}

function startMock() {
  const vite = join(frontend, 'node_modules', 'vite', 'bin', 'vite.js')
  const child = spawn(
    process.execPath,
    [vite, '--mode', 'mock', '--port', String(PORT), '--strictPort'],
    { cwd: frontend, stdio: ['ignore', 'ignore', 'inherit'] },
  )
  return child
}

async function mockAnswers(child) {
  await until('the mock to answer', async () => {
    if (child.exitCode !== null) {
      throw new Error(`The mock stopped (exit ${child.exitCode}).`)
    }
    try {
      return (await fetch(ORIGIN)).ok
    } catch {
      return false
    }
  })
}

function startChrome(profile) {
  return spawn(
    chromePath(),
    [
      '--headless=new',
      '--remote-debugging-port=0',
      `--user-data-dir=${profile}`,
      '--no-first-run',
      '--no-default-browser-check',
      '--hide-scrollbars',
      '--disable-extensions',
      '--disable-background-networking',
      '--disable-component-update',
      '--disable-sync',
      '--force-color-profile=srgb',
      'about:blank',
    ],
    { stdio: 'ignore' },
  )
}

/** The page's DevTools connection, by the port Chrome wrote in the profile. */
async function connect(profile, chrome) {
  const file = join(profile, 'DevToolsActivePort')
  const port = await until('Chrome to open its debugging port', () => {
    if (chrome.exitCode !== null) {
      throw new Error(`Chrome stopped (exit ${chrome.exitCode}).`)
    }
    return existsSync(file) && readFileSync(file, 'utf8').split('\n')[0]
  })
  const targets = await (
    await fetch(`http://127.0.0.1:${port}/json/list`)
  ).json()
  const page = targets.find((one) => one.type === 'page')
  if (page === undefined) throw new Error('Chrome opened no page.')
  const socket = new WebSocket(page.webSocketDebuggerUrl)
  await new Promise((done, fail) => {
    socket.addEventListener('open', done, { once: true })
    socket.addEventListener('error', fail, { once: true })
  })
  return new Page(socket)
}

class Page {
  next = 1
  waiting = new Map()
  /** Who waits for the next event of a name. */
  events = new Map()
  /** Requests sent and not yet answered, to know when the screen has settled. */
  inFlight = new Map()

  constructor(socket) {
    this.socket = socket
    socket.addEventListener('message', (message) => {
      const data = JSON.parse(String(message.data))
      const waiter = this.events.get(data.method)
      if (waiter !== undefined) {
        this.events.delete(data.method)
        waiter(data.params)
      }
      if (data.id !== undefined) {
        const call = this.waiting.get(data.id)
        this.waiting.delete(data.id)
        if (data.error) call?.fail(new Error(data.error.message))
        else call?.done(data.result)
      } else if (data.method === 'Network.requestWillBeSent') {
        this.inFlight.set(data.params.requestId, data.params.request.url)
      } else if (
        data.method === 'Network.responseReceived' &&
        data.params.response.mimeType !== 'text/event-stream'
      ) {
        // An answer that is not a stream is in once its headers are: Chrome
        // does not always tell when such a body has finished.
        this.inFlight.delete(data.params.requestId)
      } else if (
        data.method === 'Network.loadingFinished' ||
        data.method === 'Network.loadingFailed'
      ) {
        this.inFlight.delete(data.params.requestId)
      }
    })
  }

  send(method, params = {}) {
    const id = this.next++
    this.socket.send(JSON.stringify({ id, method, params }))
    return new Promise((done, fail) => this.waiting.set(id, { done, fail }))
  }

  nextEvent(method) {
    return new Promise((done) => this.events.set(method, done))
  }

  async evaluate(expression) {
    const { result, exceptionDetails } = await this.send('Runtime.evaluate', {
      expression,
      awaitPromise: true,
      returnByValue: true,
    })
    if (exceptionDetails) {
      throw new Error(`In the page: ${exceptionDetails.exception?.description}`)
    }
    return result.value
  }

  close() {
    this.socket.close()
  }
}

/**
 * Settled: the fonts loaded, no request waiting for half a second, nothing
 * saying it is loading or busy, and two frames painted after that.
 */
async function settle(page) {
  await page.evaluate('document.fonts.ready.then(() => true)')
  let quietSince = Date.now()
  const what = () =>
    `the screen to settle (${page.inFlight.size} requests waiting: ${[...page.inFlight.values()].join(', ')})`
  await until(what, async () => {
    const busy = await page.evaluate(
      `[...document.querySelectorAll('[role="status"]')].some((el) => el.textContent.includes('Loading'))
        || document.querySelector('[aria-busy="true"]') !== null`,
    )
    if (page.inFlight.size > 0 || busy) quietSince = Date.now()
    return Date.now() - quietSince >= 500
  })
  await page.evaluate(
    'new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(() => done(true))))',
  )
}

/** Puts an element's top just under the header that stays in view. */
const SCROLL_TO = (element) => `(() => {
  const el = ${element}
  const header = document.querySelector('header')
  const stays = header && ['sticky', 'fixed'].includes(getComputedStyle(header).position)
  const under = stays ? header.getBoundingClientRect().bottom : 0
  window.scrollTo(0, el.getBoundingClientRect().top + window.scrollY - under - 16)
})()`

async function shoot(page, shot) {
  const { width, height, mobile = false } = shot.viewport
  const metrics = (tall) =>
    page.send('Emulation.setDeviceMetricsOverride', {
      width,
      height: tall,
      deviceScaleFactor: SCALE,
      mobile,
    })
  await metrics(height)
  const loaded = page.nextEvent('Page.loadEventFired')
  // In English whatever language the machine's Chrome speaks: the words a step
  // looks for are the English ones, and so are the images.
  const address = new URL(shot.path, ORIGIN)
  address.searchParams.set('language', 'en')
  await page.send('Page.navigate', { url: address.href })
  await loaded
  await page.evaluate(HELPERS)
  for (const step of shot.steps) {
    if ('wait' in step) {
      await until(step.wait, () => page.evaluate(`Boolean(${step.wait})`))
    } else if ('click' in step) {
      const clicked = await page.evaluate(
        `(() => { const el = ${step.click}; if (!el) return false; el.scrollIntoView({ block: 'center' }); el.focus(); el.click(); return true })()`,
      )
      if (!clicked) throw new Error(`Nothing to click: ${step.click}`)
    } else if ('type' in step) {
      await page.send('Input.insertText', { text: step.type })
    } else if ('run' in step) {
      await page.evaluate(step.run)
    } else if ('scrollTo' in step) {
      await page.evaluate(SCROLL_TO(step.scrollTo))
    } else {
      throw new Error(`A step of ${shot.name} is not understood.`)
    }
  }
  await settle(page)

  let clip
  if (shot.clip !== undefined) {
    // The window as tall as the page, at its top, so the part is all drawn
    // and nothing that stays in view covers it.
    const { from, to = from, pad = 0, below = pad } = shot.clip
    const tall = await page.evaluate('document.documentElement.scrollHeight')
    await metrics(tall)
    await page.evaluate('window.scrollTo(0, 0)')
    await settle(page)
    const box = await page.evaluate(`(() => {
      const a = (${from}).getBoundingClientRect()
      const b = (${to}).getBoundingClientRect()
      return {
        top: a.top,
        bottom: b.bottom,
        left: Math.min(a.left, b.left),
        right: Math.max(a.right, b.right),
      }
    })()`)
    const x = Math.max(0, box.left - pad)
    const y = Math.max(0, box.top - pad)
    clip = {
      x,
      y,
      width: Math.min(width, box.right + pad) - x,
      height: box.bottom + below - y,
      scale: 1,
    }
  }
  const { data } = await page.send('Page.captureScreenshot', {
    format: 'png',
    ...(clip ? { clip } : {}),
  })
  const file = join(out, `${shot.name}.png`)
  await writeFile(file, Buffer.from(data, 'base64'))
  console.log(`${shot.name}.png`)
}

async function main() {
  const only = (process.env.SHOTS ?? '').split(',').filter((one) => one !== '')
  const shots =
    only.length > 0 ? SHOTS.filter((one) => only.includes(one.name)) : SHOTS
  if (shots.length === 0) throw new Error('SHOTS names no shot of the table.')
  mkdirSync(out, { recursive: true })

  // Whatever answers on the port already is not this script's mock.
  const taken = await fetch(ORIGIN).then(
    () => true,
    () => false,
  )
  if (taken) throw new Error(`Something already answers on port ${PORT}.`)
  const profile = mkdtempSync(join(tmpdir(), 'screenshots-chrome-'))

  const children = []
  let page
  const stopped = (one) => one.exitCode !== null || one.signalCode !== null
  const stop = () => {
    page?.close()
    for (const child of children) if (!stopped(child)) child.kill()
  }
  // Chrome may still be writing its profile until it has stopped.
  const forget = () => {
    try {
      rmSync(profile, { recursive: true, force: true })
    } catch {
      console.error(`The profile ${profile} was left behind.`)
    }
  }
  // Stopped from outside, the mock and Chrome stop too.
  for (const signal of ['SIGINT', 'SIGTERM', 'SIGHUP']) {
    process.once(signal, () => {
      stop()
      forget()
      process.exit(1)
    })
  }
  try {
    const mock = startMock()
    children.push(mock)
    await mockAnswers(mock)
    const chrome = startChrome(profile)
    children.push(chrome)
    page = await connect(profile, chrome)
    await page.send('Page.enable')
    await page.send('Network.enable')
    await page.send('Emulation.setEmulatedMedia', {
      features: [{ name: 'prefers-color-scheme', value: 'light' }],
    })
    for (const shot of shots) await shoot(page, shot)
  } finally {
    stop()
    await until(
      'the mock and Chrome to stop',
      () => children.every(stopped),
      10_000,
    ).catch(() => children.forEach((one) => one.kill('SIGKILL')))
    forget()
  }
}

main().catch((error) => {
  console.error(error instanceof Error ? error.message : error)
  process.exitCode = 1
})
