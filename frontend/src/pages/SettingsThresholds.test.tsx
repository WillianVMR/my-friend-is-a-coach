import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { ThresholdOf, Thresholds } from '../api/types'
import { loggedIn, stubBackend, type RecordedCall } from '../test/backend'
import {
  intervalsThresholdsExample,
  syncStatusExample,
  thresholdProposalsExample,
  thresholdsExample,
} from '../test/examples'
import { renderApp } from '../test/render'

/** The Thresholds section of the Settings screen (spec 3.1 and 4.4). Every value is made up. */

const ME = 'GET /api/v1/auth/me'
const STATUS = 'GET /api/v1/sync/status'
const THRESHOLDS = 'GET /api/v1/athlete/thresholds'
const CONFIRM = 'POST /api/v1/athlete/thresholds'
const AT_INTERVALS = 'GET /api/v1/athlete/thresholds/intervals'
const PROPOSALS = 'GET /api/v1/athlete/threshold-proposals'
const HEALTH = 'GET /health'

const json = (body: unknown) => () => Response.json(body)

/** The example with one threshold changed. */
function withThreshold(
  changed: Partial<ThresholdOf> & Pick<ThresholdOf, 'kind'>,
) {
  return {
    ...thresholdsExample,
    thresholds: thresholdsExample.thresholds.map((one) =>
      one.kind === changed.kind ? { ...one, ...changed } : one,
    ),
  } satisfies Thresholds
}

/** A logged-in backend that answers what the Settings screen asks. */
function backend(routes: Record<string, () => Response | Promise<Response>>) {
  return stubBackend({
    [ME]: loggedIn,
    [STATUS]: json(syncStatusExample),
    [THRESHOLDS]: json(thresholdsExample),
    [PROPOSALS]: json(thresholdProposalsExample),
    ...routes,
  })
}

async function open(routes = {}) {
  const calls = backend(routes)
  renderApp('/settings')
  const section = await screen.findByRole('region', { name: 'Thresholds' })
  await within(section).findByRole('group', { name: 'FTP' })
  return { section, calls }
}

const group = (section: HTMLElement, name: string) =>
  within(within(section).getByRole('group', { name }))

const confirmations = (calls: RecordedCall[]) =>
  calls
    .filter(
      (call) =>
        call.method === 'POST' && call.path === '/api/v1/athlete/thresholds',
    )
    .map((call) => call.body)

describe('the thresholds', () => {
  it('says what they are, and that nothing reads them yet', async () => {
    const { section } = await open()

    expect(
      within(section).getByText(
        'The bike’s thresholds. The FTP is the trainer’s: power is only prescribed there. A value changes only when you confirm one here.',
      ),
    ).toBeInTheDocument()
    expect(
      within(section).getByText(
        'Nothing reads them yet: the load of a ride still uses the FTP that Intervals.icu recorded on it. Confirming a value here changes no number for now.',
      ),
    ).toBeInTheDocument()
  })

  it('says what holds, since when and where it came from', async () => {
    const { section } = await open()

    const ftp = group(section, 'FTP')
    expect(ftp.getByText('250 W')).toBeInTheDocument()
    expect(
      ftp.getByText('since 10 Nov 2026, from Intervals.icu'),
    ).toBeInTheDocument()

    const lthr = group(section, 'LTHR')
    expect(lthr.getByText('165 bpm')).toBeInTheDocument()
    expect(
      lthr.getByText('since 10 Nov 2026, typed by hand'),
    ).toBeInTheDocument()
  })

  it('says of one that was never confirmed that it is not set', async () => {
    const { section } = await open()

    expect(
      group(section, 'Maximum heart rate').getByText('Not set'),
    ).toBeInTheDocument()
  })

  it('lists what held before, where something did', async () => {
    const { section } = await open()

    const ftp = group(section, 'FTP')
    expect(ftp.getByText('What held before')).toBeInTheDocument()
    expect(
      ftp.getByText('240 W from 1 Sept 2026, typed by hand'),
    ).toBeInTheDocument()
    expect(group(section, 'LTHR').queryByText('What held before')).toBeNull()
  })

  it('says of a value proposed by the athlete model where it came from', async () => {
    const { section } = await open({
      [THRESHOLDS]: json(
        withThreshold({
          kind: 'ftp',
          in_force: {
            value: 252,
            valid_from: '2026-11-28',
            source: 'estimated',
            confirmed_at: '2026-11-28T09:00:00Z',
          },
        }),
      ),
    })

    expect(
      group(section, 'FTP').getByText('since 28 Nov 2026, from our estimate'),
    ).toBeInTheDocument()
  })

  it('offers to change a value that is set, and to set one that is not', async () => {
    const { section } = await open()

    expect(
      within(section).getByRole('button', { name: 'Change FTP' }),
    ).toBeEnabled()
    expect(
      within(section).getByRole('button', { name: 'Change LTHR' }),
    ).toBeEnabled()
    expect(
      within(section).getByRole('button', { name: 'Set Maximum heart rate' }),
    ).toBeEnabled()
  })

  it('before the first sync says to sync first, and offers nothing to confirm', async () => {
    backend({
      [THRESHOLDS]: json({
        today: null,
        thresholds: thresholdsExample.thresholds.map((one) => ({
          ...one,
          in_force: null,
          earlier: [],
        })),
      }),
    })

    renderApp('/settings')

    const section = await screen.findByRole('region', { name: 'Thresholds' })
    expect(
      await within(section).findByText(
        'Sync with Intervals.icu first: a threshold belongs to an athlete, and there is none before the first sync.',
      ),
    ).toBeInTheDocument()
    expect(within(section).queryAllByRole('button')).toEqual([])
  })

  it('says so when they cannot be read', async () => {
    backend({
      [THRESHOLDS]: () =>
        Response.json({ detail: 'Internal Server Error' }, { status: 500 }),
      [HEALTH]: json({ status: 'ok' }),
    })

    renderApp('/settings')

    const section = await screen.findByRole('region', { name: 'Thresholds' })
    expect(await within(section).findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
  })
})

describe('confirming a threshold', () => {
  const ZWIFT_TOO =
    'Zwift and Intervals.icu each keep an FTP of their own, and this application changes neither: set the same value there.'
  const confirmed = withThreshold({
    kind: 'max_hr',
    in_force: {
      value: 188,
      valid_from: '2026-12-01',
      source: 'manual',
      confirmed_at: '2026-12-01T15:00:00Z',
    },
  })

  it('sends the value from today on, and shows what the server answers', async () => {
    const user = userEvent.setup()
    const { section, calls } = await open({ [CONFIRM]: json(confirmed) })

    await user.click(
      within(section).getByRole('button', { name: 'Set Maximum heart rate' }),
    )
    const form = within(
      within(section).getByRole('form', {
        name: 'Maximum heart rate, a new value',
      }),
    )
    await user.type(
      form.getByLabelText('Maximum heart rate, in beats per minute'),
      '188',
    )
    // Today is the server's: today where the athlete lives.
    expect(form.getByLabelText('Holds from')).toHaveValue('2026-12-01')
    await user.click(form.getByRole('button', { name: 'Confirm' }))

    const maximum = group(section, 'Maximum heart rate')
    expect(await maximum.findByText('188 bpm')).toBeInTheDocument()
    expect(
      maximum.getByText('since 1 Dec 2026, typed by hand'),
    ).toBeInTheDocument()
    expect(maximum.getByText('Confirmed.')).toHaveRole('status')
    expect(maximum.queryByRole('form')).toBeNull()
    expect(confirmations(calls)).toEqual([
      {
        sport: 'bike',
        kind: 'max_hr',
        value: 188,
        valid_from: '2026-12-01',
        source: 'manual',
      },
    ])
  })

  it('after an FTP is confirmed, says to set the same value in Zwift and Intervals.icu', async () => {
    const user = userEvent.setup()
    const { section } = await open({ [CONFIRM]: json(thresholdsExample) })

    await user.click(
      within(section).getByRole('button', { name: 'Change FTP' }),
    )
    const ftp = group(section, 'FTP')
    await user.clear(ftp.getByLabelText('FTP, in watts'))
    await user.type(ftp.getByLabelText('FTP, in watts'), '255')
    await user.click(ftp.getByRole('button', { name: 'Confirm' }))

    await ftp.findByText('Confirmed.')
    expect(ftp.getByText(ZWIFT_TOO)).toBeInTheDocument()
  })

  it('says nothing of Zwift after a heart rate is confirmed', async () => {
    const user = userEvent.setup()
    const { section } = await open({ [CONFIRM]: json(thresholdsExample) })

    await user.click(
      within(section).getByRole('button', { name: 'Change LTHR' }),
    )
    const lthr = group(section, 'LTHR')
    await user.clear(lthr.getByLabelText('LTHR, in beats per minute'))
    await user.type(lthr.getByLabelText('LTHR, in beats per minute'), '168')
    await user.click(lthr.getByRole('button', { name: 'Confirm' }))

    await lthr.findByText('Confirmed.')
    expect(within(section).queryByText(ZWIFT_TOO)).toBeNull()
  })

  it('starts from the value that holds when one is changed', async () => {
    const user = userEvent.setup()
    const { section } = await open()

    await user.click(
      within(section).getByRole('button', { name: 'Change FTP' }),
    )

    expect(group(section, 'FTP').getByLabelText('FTP, in watts')).toHaveValue(
      250,
    )
  })

  it('says what a value can be, and takes no day after today', async () => {
    const user = userEvent.setup()
    const { section } = await open()

    await user.click(
      within(section).getByRole('button', { name: 'Change FTP' }),
    )

    const ftp = group(section, 'FTP')
    expect(ftp.getByLabelText('FTP, in watts')).toHaveAccessibleDescription(
      'A whole number from 50 to 600.',
    )
    expect(ftp.getByLabelText('Holds from')).toHaveAttribute(
      'max',
      '2026-12-01',
    )
  })

  it('sends an earlier day when one is chosen', async () => {
    const user = userEvent.setup()
    const { section, calls } = await open({ [CONFIRM]: json(confirmed) })

    await user.click(
      within(section).getByRole('button', { name: 'Change FTP' }),
    )
    const ftp = group(section, 'FTP')
    await user.clear(ftp.getByLabelText('FTP, in watts'))
    await user.type(ftp.getByLabelText('FTP, in watts'), '255')
    await user.clear(ftp.getByLabelText('Holds from'))
    await user.type(ftp.getByLabelText('Holds from'), '2026-11-20')
    await user.click(ftp.getByRole('button', { name: 'Confirm' }))

    await ftp.findByText('Confirmed.')
    expect(confirmations(calls)).toEqual([
      {
        sport: 'bike',
        kind: 'ftp',
        value: 255,
        valid_from: '2026-11-20',
        source: 'manual',
      },
    ])
  })

  it('cannot be confirmed while no value is typed', async () => {
    const user = userEvent.setup()
    const { section } = await open()

    await user.click(
      within(section).getByRole('button', { name: 'Set Maximum heart rate' }),
    )

    const maximum = group(section, 'Maximum heart rate')
    expect(maximum.getByRole('button', { name: 'Confirm' })).toBeDisabled()
    await user.type(
      maximum.getByLabelText('Maximum heart rate, in beats per minute'),
      '188',
    )
    expect(maximum.getByRole('button', { name: 'Confirm' })).toBeEnabled()
  })

  it('says a refusal in the server’s own words, and keeps what was typed', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [CONFIRM]: () =>
        Response.json(
          { detail: 'An FTP is between 50 and 600 watts' },
          { status: 422 },
        ),
    })

    await user.click(
      within(section).getByRole('button', { name: 'Change FTP' }),
    )
    const ftp = group(section, 'FTP')
    await user.clear(ftp.getByLabelText('FTP, in watts'))
    await user.type(ftp.getByLabelText('FTP, in watts'), '2500')
    await user.click(ftp.getByRole('button', { name: 'Confirm' }))

    expect(await ftp.findByRole('alert')).toHaveTextContent(
      'An FTP is between 50 and 600 watts.',
    )
    expect(ftp.getByLabelText('FTP, in watts')).toHaveValue(2500)
    // What held before the attempt still does.
    expect(ftp.getByText('250 W')).toBeInTheDocument()
  })

  it('says nothing the server did not put into a sentence of its own', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      // What the framework says of a body it cannot read is not a sentence.
      [CONFIRM]: () =>
        Response.json(
          { detail: [{ loc: ['body', 'value'], msg: 'Input should be...' }] },
          { status: 422 },
        ),
    })

    await user.click(
      within(section).getByRole('button', { name: 'Change FTP' }),
    )
    const ftp = group(section, 'FTP')
    await user.click(ftp.getByRole('button', { name: 'Confirm' }))

    expect(await ftp.findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
  })

  it('closes without sending anything when it is cancelled', async () => {
    const user = userEvent.setup()
    const { section, calls } = await open()

    await user.click(
      within(section).getByRole('button', { name: 'Change FTP' }),
    )
    const ftp = group(section, 'FTP')
    await user.clear(ftp.getByLabelText('FTP, in watts'))
    await user.type(ftp.getByLabelText('FTP, in watts'), '300')
    await user.click(ftp.getByRole('button', { name: 'Cancel' }))

    expect(ftp.queryByRole('form')).toBeNull()
    expect(ftp.getByText('250 W')).toBeInTheDocument()
    expect(confirmations(calls)).toEqual([])
  })

  it('has one form open at a time', async () => {
    const user = userEvent.setup()
    const { section } = await open()

    await user.click(
      within(section).getByRole('button', { name: 'Change FTP' }),
    )
    await user.click(
      within(section).getByRole('button', { name: 'Change LTHR' }),
    )

    expect(within(section).getAllByRole('form')).toHaveLength(1)
    expect(group(section, 'LTHR').getByRole('form')).toBeInTheDocument()
  })
})

describe('what Intervals.icu holds', () => {
  const lookUp = 'Look it up at Intervals.icu'
  const held = (section: HTMLElement) =>
    within(
      within(section).getByRole('group', { name: 'What Intervals.icu holds' }),
    )

  it('is asked only when it is looked up', async () => {
    const user = userEvent.setup()
    const { section, calls } = await open({
      [AT_INTERVALS]: json(intervalsThresholdsExample),
    })
    const asked = () =>
      calls.filter(
        (call) => call.path === '/api/v1/athlete/thresholds/intervals',
      ).length

    expect(asked()).toBe(0)

    await user.click(within(section).getByRole('button', { name: lookUp }))

    expect(
      await held(section).findByText('245 W, its FTP for the trainer'),
    ).toBeInTheDocument()
    expect(held(section).getByText('165 bpm')).toBeInTheDocument()
    expect(held(section).getByText('188 bpm')).toBeInTheDocument()
    expect(asked()).toBe(1)
  })

  it('does not call an FTP the trainer’s when Intervals.icu keeps none apart', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [AT_INTERVALS]: json({
        ...intervalsThresholdsExample,
        indoor_ftp: false,
      }),
    })

    await user.click(within(section).getByRole('button', { name: lookUp }))

    expect(await held(section).findByText('245 W')).toBeInTheDocument()
  })

  it('confirms a value taken from there like any other, and says where it came from', async () => {
    const user = userEvent.setup()
    const { section, calls } = await open({
      [AT_INTERVALS]: json(intervalsThresholdsExample),
      [CONFIRM]: json(
        withThreshold({
          kind: 'ftp',
          in_force: {
            value: 245,
            valid_from: '2026-12-01',
            source: 'imported',
            confirmed_at: '2026-12-01T15:00:00Z',
          },
        }),
      ),
    })

    await user.click(within(section).getByRole('button', { name: lookUp }))
    await user.click(
      await held(section).findByRole('button', { name: 'Use this as FTP' }),
    )

    // Nothing was confirmed yet: the value stands in the form, to be confirmed.
    const ftp = group(section, 'FTP')
    expect(ftp.getByLabelText('FTP, in watts')).toHaveValue(245)
    expect(confirmations(calls)).toEqual([])

    await user.click(ftp.getByRole('button', { name: 'Confirm' }))

    expect(await ftp.findByText('245 W')).toBeInTheDocument()
    expect(
      ftp.getByText('since 1 Dec 2026, from Intervals.icu'),
    ).toBeInTheDocument()
    expect(confirmations(calls)).toEqual([
      {
        sport: 'bike',
        kind: 'ftp',
        value: 245,
        valid_from: '2026-12-01',
        source: 'imported',
      },
    ])
  })

  it('takes a value that was changed afterwards for the athlete’s own', async () => {
    const user = userEvent.setup()
    const { section, calls } = await open({
      [AT_INTERVALS]: json(intervalsThresholdsExample),
      [CONFIRM]: json(thresholdsExample),
    })

    await user.click(within(section).getByRole('button', { name: lookUp }))
    await user.click(
      await held(section).findByRole('button', { name: 'Use this as FTP' }),
    )
    const ftp = group(section, 'FTP')
    await user.clear(ftp.getByLabelText('FTP, in watts'))
    await user.type(ftp.getByLabelText('FTP, in watts'), '248')
    await user.click(ftp.getByRole('button', { name: 'Confirm' }))

    await ftp.findByText('Confirmed.')
    expect(confirmations(calls)).toMatchObject([
      { value: 248, source: 'manual' },
    ])
  })

  it('says so when Intervals.icu holds none of them', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [AT_INTERVALS]: json({ indoor_ftp: false, thresholds: [] }),
    })

    await user.click(within(section).getByRole('button', { name: lookUp }))

    expect(
      await held(section).findByText('Intervals.icu holds none of these.'),
    ).toBeInTheDocument()
  })

  it('says why when Intervals.icu cannot be asked, and asks again on request', async () => {
    const user = userEvent.setup()
    let reachable = false
    const { section } = await open({
      [AT_INTERVALS]: () =>
        reachable
          ? Response.json(intervalsThresholdsExample)
          : Response.json(
              { detail: 'Intervals.icu could not be reached' },
              { status: 502 },
            ),
      [HEALTH]: json({ status: 'ok' }),
    })

    await user.click(within(section).getByRole('button', { name: lookUp }))

    expect(await held(section).findByRole('alert')).toHaveTextContent(
      'Intervals.icu could not be reached.',
    )

    reachable = true
    await user.click(held(section).getByRole('button', { name: 'Try again' }))

    expect(
      await held(section).findByText('245 W, its FTP for the trainer'),
    ).toBeInTheDocument()
  })
})
