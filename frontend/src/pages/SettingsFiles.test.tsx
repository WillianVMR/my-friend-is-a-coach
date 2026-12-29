import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it, vi } from 'vitest'
import type { FileStored } from '../api/types'
import { loggedIn, stubBackend } from '../test/backend'
import { noSeriesRoutes } from '../test/benchmarks'
import {
  availabilityExample,
  availabilityOverridesExample,
  coachExample,
  fileStoredExample,
  goalsExample,
  intervalsConnectionExample,
  loadExample,
  methodologiesExample,
  planExample,
  powerCurveExample,
  preferencesExample,
  profileExample,
  syncStatusExample,
  thresholdProposalsExample,
  thresholdsExample,
} from '../test/examples'
import { renderApp } from '../test/render'
import { weekBarsRoutes } from '../test/statistics'

const FILES = 'POST /api/v1/activities/files'
const STATUS = 'GET /api/v1/sync/status'
const PROPOSALS = 'GET /api/v1/athlete/threshold-proposals'

const json = (body: unknown) => () => Response.json(body)
const refusal = (status: number, detail: string) => () =>
  Response.json({ detail }, { status })

const [RIDE, RUN] = fileStoredExample.activities as [
  FileStored['activities'][0],
  FileStored['activities'][0],
]
const ADDED: FileStored = { activities: [RIDE], numbers_pending: 0 }

/** Open Settings on a backend that answers a file with `answer`, and give the section. */
async function open(answer: () => Response | Promise<Response> = json(ADDED)) {
  const calls = stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    [STATUS]: json(syncStatusExample),
    'GET /api/v1/intervals/connection': json(intervalsConnectionExample),
    'GET /api/v1/athlete': json(profileExample),
    'GET /api/v1/athlete/thresholds': json(thresholdsExample),
    ...noSeriesRoutes,
    [PROPOSALS]: json(thresholdProposalsExample),
    'GET /api/v1/goals': json(goalsExample),
    'GET /api/v1/availability': json(availabilityExample),
    'GET /api/v1/availability/overrides': json(availabilityOverridesExample),
    'GET /api/v1/preferences': json(preferencesExample),
    'GET /api/v1/methodologies': json(methodologiesExample),
    'GET /api/v1/coach': json(coachExample),
    'GET /api/v1/plan': json(planExample),
    'GET /health': json({ status: 'ok' }),
    // Where one test leaves Settings for.
    'GET /api/v1/stats/load?sport=all': json(loadExample),
    ...weekBarsRoutes,
    'GET /api/v1/stats/power-curve': json(powerCurveExample),
    [FILES]: answer,
  })
  renderApp('/settings')
  const section = await screen.findByRole('region', { name: 'Files' })
  await screen.findByRole('group', { name: 'Connection' })
  await screen.findByRole('group', { name: 'Your time zone' })
  return { section, calls }
}

const file = (name: string, bytes = name) => new File([bytes], name)

const chooser = (section: HTMLElement) =>
  within(section).getByLabelText<HTMLInputElement>('Choose FIT files')

const choose = (section: HTMLElement, ...files: File[]) =>
  userEvent.upload(chooser(section), files)

/** What the list says, one entry a file. */
const lines = (section: HTMLElement) =>
  within(section)
    .queryAllByRole('listitem')
    .map((item) => item.textContent)

const count = (calls: { method: string; path: string }[], route: string) =>
  calls.filter((one) => `${one.method} ${one.path}` === route).length

/** Answers the test gives one by one, in the order the files were asked. */
function oneByOne() {
  const waiting: ((response: Response) => void)[] = []
  return {
    answer: () => new Promise<Response>((resolve) => waiting.push(resolve)),
    asked: () => waiting.length,
    give: (at: number, body: unknown, status = 200) =>
      waiting[at]?.(Response.json(body, { status })),
  }
}

/** The bytes of each file sent, as text. */
const bytesSent = (calls: { path: string; body: unknown }[]) =>
  Promise.all(
    calls
      .filter((one) => one.path === '/api/v1/activities/files')
      .map((one) => (one.body as Blob).text()),
  )

describe('the files on Settings', () => {
  it('stand after Intervals.icu, with what a file is for and what is kept of it', async () => {
    const { section } = await open()

    const names = within(
      screen.getByRole('navigation', { name: 'On this page' }),
    )
      .getAllByRole('link')
      .map((link) => link.textContent)
    expect(names[names.indexOf('Files') - 1]).toBe('Intervals.icu')
    expect(section).toHaveAttribute('id', 'files')
    expect(
      within(section).getByText(
        'Add a workout from a FIT file, such as one exported from Garmin Connect. The file itself is not kept, and neither is where you were.',
      ),
    ).toBeInTheDocument()
    expect(chooser(section).multiple).toBe(true)
    // Nothing is hidden from the chooser: what a file is, the server says.
    expect(chooser(section)).not.toHaveAttribute('accept')
    expect(lines(section)).toEqual([])
  })

  it('says a file is being read, then that it was added, with its page a link away', async () => {
    const held = oneByOne()
    const { section } = await open(held.answer)

    await choose(section, file('morning.fit'))
    expect(lines(section)).toEqual(['morning.fit Reading…'])

    held.give(0, ADDED)
    await within(section).findByText('Added.')
    expect(lines(section)).toEqual(['morning.fit Added. Ride, 28 Nov 2026'])
    expect(
      within(section).getByRole('link', { name: 'Ride, 28 Nov 2026' }),
    ).toHaveAttribute('href', `/calendar/activity/${RIDE.id}`)
    // A screen reader is told, and of which file.
    expect(within(section).getByRole('status')).toHaveTextContent(
      'morning.fit Added. Ride, 28 Nov 2026',
    )
  })

  it('says each activity of a file, and which is not counted', async () => {
    const { section } = await open(json(fileStoredExample))

    await choose(section, file('race.fit'))

    expect(
      await within(section).findByText(
        'Added, not counted: another recording of this workout is.',
      ),
    ).toBeInTheDocument()
    expect(within(section).getByText('Added.')).toBeInTheDocument()
    expect(
      within(section)
        .getAllByRole('link')
        .map((link) => link.getAttribute('href')),
    ).toEqual([`/calendar/activity/${RIDE.id}`, `/calendar/activity/${RUN.id}`])
  })

  it.each([true, false])(
    'says that a file was already here, whether it counts or not: %s',
    async (counts) => {
      const { section } = await open(
        json({
          activities: [
            { ...RIDE, type: 'VirtualRide', created: false, counts },
          ],
          numbers_pending: 0,
        } satisfies FileStored),
      )

      await choose(section, file('again.fit'))

      await within(section).findByText('Already here.')
      expect(lines(section)).toEqual([
        'again.fit Already here. Virtual ride, 28 Nov 2026',
      ])
    },
  )

  it('says that numbers follow only while the server says some are waiting', async () => {
    const answers = [3, 0].map((numbers_pending) => ({
      ...ADDED,
      numbers_pending,
    }))
    const { section } = await open(() => Response.json(answers.shift()))
    const follow = 'Some numbers follow at the next sync.'

    await choose(section, file('one.fit'))
    await within(section).findByText(follow)
    await choose(section, file('two.fit'))

    await waitFor(() =>
      expect(within(section).getAllByText('Added.')).toHaveLength(2),
    )
    expect(within(section).getAllByText(follow)).toHaveLength(1)
  })

  it('sends one file at a time, in the order chosen, those chosen meanwhile last', async () => {
    const held = oneByOne()
    const { section, calls } = await open(held.answer)

    await choose(section, file('a.fit'), file('b.fit'))
    await choose(section, file('c.fit'))
    expect(lines(section)).toEqual([
      'a.fit Reading…',
      'b.fit Waiting.',
      'c.fit Waiting.',
    ])
    expect(held.asked()).toBe(1)

    held.give(0, ADDED)
    await waitFor(() => expect(held.asked()).toBe(2))
    expect(lines(section).slice(1)).toEqual([
      'b.fit Reading…',
      'c.fit Waiting.',
    ])

    held.give(1, ADDED)
    await waitFor(() => expect(held.asked()).toBe(3))
    held.give(2, ADDED)
    await waitFor(() =>
      expect(within(section).getAllByText('Added.')).toHaveLength(3),
    )
    expect(await bytesSent(calls)).toEqual(['a.fit', 'b.fit', 'c.fit'])
  })

  it('goes on after a refused file, and sends that file again when asked', async () => {
    const answers = [
      refusal(422, 'This file is damaged and could not be read'),
      json(ADDED),
      json(ADDED),
    ]
    const { section, calls } = await open(() => answers.shift()!())

    await choose(section, file('bad.fit'), file('good.fit'))

    await within(section).findByText('Added.')
    expect(within(section).getByRole('alert')).toHaveTextContent(
      'bad.fit This file is damaged and could not be read.',
    )
    const again = within(section).getByRole('button', {
      name: 'Try again: bad.fit',
    })
    await userEvent.click(again)

    // The button is gone, and the focus is on the file it was of.
    expect(again).not.toBeInTheDocument()
    expect(within(section).getAllByRole('listitem')[0]).toHaveFocus()
    await waitFor(() =>
      expect(within(section).getAllByText('Added.')).toHaveLength(2),
    )
    expect(within(section).queryByRole('alert')).not.toBeInTheDocument()
    expect(await bytesSent(calls)).toEqual(['bad.fit', 'good.fit', 'bad.fit'])
  })

  it("says nothing of a failing server's own words", async () => {
    const { section } = await open(refusal(500, 'Traceback of something'))

    await choose(section, file('one.fit'))

    expect(await within(section).findByRole('alert')).not.toHaveTextContent(
      'Traceback',
    )
  })

  it('never sends the name of a file, and says the language asked for', async () => {
    const { section } = await open()

    await choose(section, file('secret-name.fit', 'bytes'))
    await within(section).findByText('Added.')

    const sent = vi.mocked(fetch).mock.calls
    for (const [path, init] of sent) {
      const headers = JSON.stringify([...new Headers(init?.headers)])
      expect(`${String(path)} ${headers}`).not.toContain('secret-name')
      expect(init?.body ?? null).not.toBeInstanceOf(File)
      expect(init?.body ?? null).not.toBeInstanceOf(FormData)
    }
    const [, init] = sent.find(([path]) => String(path).endsWith('/files'))!
    const headers = new Headers(init?.headers)
    expect(headers.get('Accept-Language')).toBe('en')
    expect(headers.get('Content-Type')).toBe('application/octet-stream')
    expect(await (init!.body as Blob).text()).toBe('bytes')
  })

  it('empties the chooser, so the same file can be chosen again', async () => {
    const { section, calls } = await open()
    const same = file('same.fit')

    await choose(section, same)
    await within(section).findByText('Added.')
    expect(chooser(section).files).toHaveLength(0)
    await choose(section, same)

    await waitFor(() => expect(count(calls, FILES)).toBe(2))
    await waitFor(() =>
      expect(within(section).getAllByText('Added.')).toHaveLength(2),
    )
  })

  it('leaves the focus on the chooser while files are read', async () => {
    const { section } = await open()

    await choose(section, file('one.fit'))
    await within(section).findByText('Added.')

    expect(chooser(section)).toHaveFocus()
  })

  it('has the screens asked again once, after the last file', async () => {
    const held = oneByOne()
    const { section, calls } = await open(held.answer)
    expect(count(calls, STATUS)).toBe(1)

    await choose(section, file('a.fit'), file('b.fit'), file('c.fit'))
    held.give(0, { detail: 'cut' }, 500)
    // Up and failing: the health check is asked first.
    await waitFor(() => expect(held.asked()).toBe(2))
    held.give(1, ADDED)
    await waitFor(() => expect(held.asked()).toBe(3))
    expect(count(calls, STATUS)).toBe(1)
    expect(count(calls, PROPOSALS)).toBe(1)

    held.give(2, { detail: 'This is not a FIT file' }, 422)
    await waitFor(() => expect(count(calls, STATUS)).toBe(2))
    expect(count(calls, PROPOSALS)).toBe(2)
  })

  it('has the screens asked again after a cut request alone, which may have stored the file', async () => {
    const { section, calls } = await open(refusal(500, 'cut'))

    await choose(section, file('a.fit'))
    await within(section).findByRole('alert')

    await waitFor(() => expect(count(calls, STATUS)).toBe(2))
  })

  it('has nothing asked again when every file was refused', async () => {
    const { section, calls } = await open(
      refusal(422, 'This is not a FIT file'),
    )

    await choose(section, file('a.txt'))
    await within(section).findByRole('alert')

    expect(count(calls, STATUS)).toBe(1)
  })

  it('sends no further file once the screen is left, and is empty on coming back', async () => {
    const held = oneByOne()
    const { section, calls } = await open(held.answer)

    await choose(section, file('a.fit'), file('b.fit'))
    await userEvent.click(screen.getByRole('link', { name: 'Statistics' }))
    await screen.findByRole('heading', { level: 1, name: 'Statistics' })
    held.give(0, ADDED)
    await userEvent.click(screen.getByRole('link', { name: 'Settings' }))

    const back = await screen.findByRole('region', { name: 'Files' })
    // The state is asked again: the file that was on its way got through.
    await waitFor(() => expect(count(calls, STATUS)).toBe(2))
    expect(lines(back)).toEqual([])
    expect(held.asked()).toBe(1)
  })
})
