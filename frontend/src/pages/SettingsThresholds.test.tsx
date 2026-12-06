import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { ThresholdOf, Thresholds, ThresholdsConfirmed } from '../api/types'
import { loggedIn, stubBackend, type RecordedCall } from '../test/backend'
import { itIs } from '../test/clock'
import {
  activityExample,
  availabilityExample,
  availabilityOverridesExample,
  calendarExample,
  curveCheckExample,
  dataCheckExample,
  goalsExample,
  intervalsThresholdsExample,
  loadExample,
  methodologiesExample,
  planExample,
  powerCurveExample,
  preferencesExample,
  profileExample,
  syncStatusExample,
  thresholdProposalsExample,
  thresholdsConfirmedExample,
  thresholdsExample,
} from '../test/examples'
import { renderApp } from '../test/render'

/** The Thresholds section of the Settings screen (spec 3.1 and 4.4). Every value is made up. */

const ME = 'GET /api/v1/auth/me'
const STATUS = 'GET /api/v1/sync/status'
const PROFILE = 'GET /api/v1/athlete'
const THRESHOLDS = 'GET /api/v1/athlete/thresholds'
const CONFIRM = 'POST /api/v1/athlete/thresholds'
const AT_INTERVALS = 'GET /api/v1/athlete/thresholds/intervals'
const PROPOSALS = 'GET /api/v1/athlete/threshold-proposals'
// The Goal section asks for the goals when the screen opens.
const GOALS = 'GET /api/v1/goals'
// The Availability section asks for the week when the screen opens.
const AVAILABILITY = 'GET /api/v1/availability'
// It asks for the single days too, and the Preferences section for the preferences.
const OVERRIDES = 'GET /api/v1/availability/overrides'
const METHODOLOGIES = 'GET /api/v1/methodologies'
const PREFERENCES = 'GET /api/v1/preferences'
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

/** What the server answers to a confirmation: the thresholds, and how many loads it changed. */
function answer(
  thresholds: Thresholds,
  loadsChanged: number,
): ThresholdsConfirmed {
  return { ...thresholds, loads_changed: loadsChanged }
}

/** A logged-in backend that answers what the Settings screen asks. */
function backend(routes: Record<string, () => Response | Promise<Response>>) {
  return stubBackend({
    [ME]: loggedIn,
    [STATUS]: json(syncStatusExample),
    [PROFILE]: json(profileExample),
    [THRESHOLDS]: json(thresholdsExample),
    [PROPOSALS]: json(thresholdProposalsExample),
    [GOALS]: json(goalsExample),
    [AVAILABILITY]: json(availabilityExample),
    [OVERRIDES]: json(availabilityOverridesExample),
    [PREFERENCES]: json(preferencesExample),
    [METHODOLOGIES]: json(methodologiesExample),
    'GET /api/v1/plan': json(planExample),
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
  it('says what they are, and what reads them', async () => {
    const { section } = await open()

    expect(
      within(section).getByText(
        'The bike’s thresholds. The FTP is the trainer’s: power is only prescribed there. A value changes only when you confirm one here.',
      ),
    ).toBeInTheDocument()
    expect(
      within(section).getByText(
        'The load of a ride is worked out with the FTP that holds on its day, and with the one Intervals.icu recorded on the days before your first. The plan generated on Planning reads the FTP and the LTHR. Nothing reads the maximum heart rate yet.',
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

  it('before anything has come in says to import the history first, and offers nothing to confirm', async () => {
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
        'Import the history first, under Intervals.icu above: a threshold belongs to an athlete, and there is none before anything has come in.',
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
  const confirmed = answer(
    withThreshold({
      kind: 'max_hr',
      in_force: {
        value: 188,
        valid_from: '2026-12-01',
        source: 'manual',
        confirmed_at: '2026-12-01T15:00:00Z',
      },
    }),
    0,
  )
  /** What the server answers once 255 W holds from 20 November. */
  const earlierFtp = (loadsChanged: number) =>
    answer(
      withThreshold({
        kind: 'ftp',
        in_force: {
          value: 255,
          valid_from: '2026-11-20',
          source: 'manual',
          confirmed_at: '2026-12-01T15:00:00Z',
        },
        earlier: thresholdsConfirmedExample.thresholds[0]!.earlier,
      }),
      loadsChanged,
    )
  /** What the server answers once 168 bpm holds as the LTHR from today. */
  const newLthr = answer(
    withThreshold({
      kind: 'lthr',
      in_force: {
        value: 168,
        valid_from: '2026-12-01',
        source: 'manual',
        confirmed_at: '2026-12-01T15:00:00Z',
      },
      earlier: [thresholdsExample.thresholds[1]!.in_force!],
    }),
    0,
  )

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
    // A heart rate changes no load: the announcement is the one word.
    expect(maximum.getByRole('status')).toHaveTextContent(/^Confirmed\.$/)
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
    const { section } = await open({
      [CONFIRM]: json(thresholdsConfirmedExample),
    })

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
    const { section } = await open({ [CONFIRM]: json(newLthr) })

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

  it('says at the day of an FTP that every load from it on is worked out again', async () => {
    const user = userEvent.setup()
    const { section } = await open()

    await user.click(
      within(section).getByRole('button', { name: 'Change FTP' }),
    )

    expect(
      group(section, 'FTP').getByLabelText('Holds from'),
    ).toHaveAccessibleDescription(
      'The load of every ride from this day on is worked out again with this FTP.',
    )
  })

  it('says nothing of loads at the day of a heart rate', async () => {
    const user = userEvent.setup()
    const { section } = await open()

    await user.click(
      within(section).getByRole('button', { name: 'Change LTHR' }),
    )

    const lthr = group(section, 'LTHR')
    expect(lthr.getByLabelText('Holds from')).toHaveAccessibleDescription('')
    expect(lthr.queryByText(/worked out again/)).toBeNull()
  })

  /** Change the FTP to 255 W from 20 November, and confirm it. */
  async function confirmFtp(section: HTMLElement) {
    const user = userEvent.setup()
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
    return ftp
  }

  it('after an FTP is confirmed, says when no ride’s load changed', async () => {
    const { section } = await open({ [CONFIRM]: json(earlierFtp(0)) })

    const ftp = await confirmFtp(section)

    expect(ftp.getByText('No ride’s load changed.')).toBeInTheDocument()
    expect(ftp.getByText(ZWIFT_TOO)).toBeInTheDocument()
    // One announcement says both; the reminder is advice, not the outcome.
    expect(ftp.getByRole('status')).toHaveTextContent(
      /^Confirmed\. No ride’s load changed\.$/,
    )
    expect(ftp.getByRole('status')).not.toContainElement(
      ftp.getByText(ZWIFT_TOO),
    )
  })

  it('after an FTP is confirmed, says when the load of one ride was worked out again', async () => {
    const { section } = await open({ [CONFIRM]: json(earlierFtp(1)) })

    const ftp = await confirmFtp(section)

    expect(
      ftp.getByText('The load of 1 ride was worked out again.'),
    ).toBeInTheDocument()
    expect(ftp.getByRole('status')).toHaveTextContent(
      /^Confirmed\. The load of 1 ride was worked out again\.$/,
    )
    expect(ftp.getByRole('status')).not.toContainElement(
      ftp.getByText(ZWIFT_TOO),
    )
  })

  it('after an FTP is confirmed, says how many rides had their load worked out again', async () => {
    const { section } = await open({ [CONFIRM]: json(earlierFtp(12)) })

    const ftp = await confirmFtp(section)

    expect(
      ftp.getByText('The load of 12 rides was worked out again.'),
    ).toBeInTheDocument()
    // The count comes before the reminder.
    const count = ftp.getByText('The load of 12 rides was worked out again.')
    expect(
      count.compareDocumentPosition(ftp.getByText(ZWIFT_TOO)) &
        Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
    expect(ftp.getByRole('status')).toHaveTextContent(
      /^Confirmed\. The load of 12 rides was worked out again\.$/,
    )
    expect(ftp.getByRole('status')).not.toContainElement(
      ftp.getByText(ZWIFT_TOO),
    )
  })

  it('says nothing of loads after a heart rate is confirmed', async () => {
    const user = userEvent.setup()
    const { section } = await open({ [CONFIRM]: json(newLthr) })

    await user.click(
      within(section).getByRole('button', { name: 'Change LTHR' }),
    )
    const lthr = group(section, 'LTHR')
    await user.clear(lthr.getByLabelText('LTHR, in beats per minute'))
    await user.type(lthr.getByLabelText('LTHR, in beats per minute'), '168')
    await user.click(lthr.getByRole('button', { name: 'Confirm' }))

    await lthr.findByText('Confirmed.')
    expect(lthr.getByRole('status')).toHaveTextContent(/^Confirmed\.$/)
    expect(within(section).queryByText(/load changed/)).toBeNull()
    expect(within(section).queryByText(/worked out again/)).toBeNull()
  })

  it('sends an earlier day when one is chosen', async () => {
    const user = userEvent.setup()
    const { section, calls } = await open({ [CONFIRM]: json(earlierFtp(4)) })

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

  it('lists the bike’s alone, though the server answers the run’s and the swim’s too', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [AT_INTERVALS]: json(intervalsThresholdsExample),
    })

    await user.click(within(section).getByRole('button', { name: lookUp }))

    await held(section).findByText('245 W, its FTP for the trainer')
    expect(held(section).getAllByRole('button', { name: /^Use this/ })).toEqual(
      [
        held(section).getByRole('button', { name: 'Use this as FTP' }),
        held(section).getByRole('button', { name: 'Use this as LTHR' }),
        held(section).getByRole('button', {
          name: 'Use this as Maximum heart rate',
        }),
      ],
    )
    // The run's heart rates in the example.
    expect(held(section).queryByText('172 bpm')).toBeNull()
    expect(held(section).queryByText('192 bpm')).toBeNull()
  })

  it('says it holds none of these when Intervals.icu holds only the run’s and the swim’s', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [AT_INTERVALS]: json({
        indoor_ftp: false,
        thresholds: intervalsThresholdsExample.thresholds.filter(
          (one) => one.sport !== 'bike',
        ),
      }),
    })

    await user.click(within(section).getByRole('button', { name: lookUp }))

    expect(
      await held(section).findByText('Intervals.icu holds none of these.'),
    ).toBeInTheDocument()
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
        answer(
          withThreshold({
            kind: 'ftp',
            in_force: {
              value: 245,
              valid_from: '2026-12-01',
              source: 'imported',
              confirmed_at: '2026-12-01T15:00:00Z',
            },
            earlier: thresholdsConfirmedExample.thresholds[0]!.earlier,
          }),
          0,
        ),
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
      [CONFIRM]: json(
        answer(
          withThreshold({
            kind: 'ftp',
            in_force: {
              value: 248,
              valid_from: '2026-12-01',
              source: 'manual',
              confirmed_at: '2026-12-01T15:00:00Z',
            },
            earlier: thresholdsConfirmedExample.thresholds[0]!.earlier,
          }),
          0,
        ),
      ),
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

describe('the other screens after a confirmation', () => {
  const STATS_LOAD = '/api/v1/stats/load?sport=all'
  const MONTH = '/api/v1/calendar?from=2026-11-01&to=2026-11-30'
  const RIDE = '/api/v1/activities/019ab2c0-0000-7000-8000-000000000002'
  const SCREENS = {
    [`GET ${STATS_LOAD}`]: json(loadExample),
    'GET /api/v1/stats/power-curve': json(powerCurveExample),
    'GET /api/v1/stats/data-check': json(dataCheckExample),
    'GET /api/v1/stats/data-check/power-curve': json(curveCheckExample),
    [`GET ${MONTH}`]: json(calendarExample),
    [`GET ${RIDE}`]: json(activityExample),
  }
  /** What the server answers to an LTHR of 168 bpm from today. */
  const newLthr = answer(
    withThreshold({
      kind: 'lthr',
      in_force: {
        value: 168,
        valid_from: '2026-12-01',
        source: 'manual',
        confirmed_at: '2026-12-01T15:00:00Z',
      },
      earlier: [thresholdsExample.thresholds[1]!.in_force!],
    }),
    0,
  )

  /** Go to Settings and confirm the value that stands in the threshold's form. */
  async function confirmIn(name: 'FTP' | 'LTHR') {
    const user = userEvent.setup()
    const navigation = screen.getByRole('navigation', { name: 'Screens' })
    await user.click(within(navigation).getByRole('link', { name: 'Settings' }))
    const section = await screen.findByRole('region', { name: 'Thresholds' })
    await user.click(
      await within(section).findByRole('button', { name: `Change ${name}` }),
    )
    const threshold = group(section, name)
    await user.click(threshold.getByRole('button', { name: 'Confirm' }))
    await threshold.findByText('Confirmed.')
    return { user, navigation }
  }

  /** Read the Statistics screen, confirm a value, and go back to it. */
  async function statisticsAfter(name: 'FTP' | 'LTHR', answered: unknown) {
    const calls = backend({ ...SCREENS, [CONFIRM]: json(answered) })
    const asked = () => calls.filter((call) => call.path === STATS_LOAD).length
    renderApp('/statistics')
    await screen.findByRole('group', { name: 'Day shown' })
    expect(asked()).toBe(1)

    const { user, navigation } = await confirmIn(name)
    await user.click(
      within(navigation).getByRole('link', { name: 'Statistics' }),
    )

    await screen.findByRole('group', { name: 'Day shown' })
    return asked()
  }

  /** Read the Calendar, confirm a value, and go back to it. */
  async function calendarAfter(name: 'FTP' | 'LTHR', answered: unknown) {
    itIs('2026-11-26')
    const calls = backend({ ...SCREENS, [CONFIRM]: json(answered) })
    const asked = () => calls.filter((call) => call.path === MONTH).length
    renderApp('/calendar')
    await screen.findByRole('table', { name: 'November 2026' })
    expect(asked()).toBe(1)

    const { user, navigation } = await confirmIn(name)
    await user.click(within(navigation).getByRole('link', { name: 'Calendar' }))

    await screen.findByRole('table', { name: 'November 2026' })
    return asked()
  }

  /** Read the page of an activity, confirm a value, and go back to it. */
  async function activityAfter(name: 'FTP' | 'LTHR', answered: unknown) {
    itIs('2026-11-26')
    const calls = backend({ ...SCREENS, [CONFIRM]: json(answered) })
    const asked = () => calls.filter((call) => call.path === RIDE).length
    renderApp('/calendar/activity/019ab2c0-0000-7000-8000-000000000002')
    await screen.findByRole('group', { name: 'Numbers' })
    expect(asked()).toBe(1)

    const { user, navigation } = await confirmIn(name)
    await user.click(within(navigation).getByRole('link', { name: 'Calendar' }))
    await user.click(
      await screen.findByRole('link', { name: 'Sweet spot on the trainer' }),
    )

    await screen.findByRole('group', { name: 'Numbers' })
    return asked()
  }

  // Within a minute each would have kept what it had, had nothing changed.
  it('has the Statistics screen ask for its numbers again after an FTP', async () => {
    expect(await statisticsAfter('FTP', thresholdsConfirmedExample)).toBe(2)
  })

  it('has the Calendar ask for its activities again after an FTP', async () => {
    expect(await calendarAfter('FTP', thresholdsConfirmedExample)).toBe(2)
  })

  it('has the page of an activity ask for it again after an FTP', async () => {
    expect(await activityAfter('FTP', thresholdsConfirmedExample)).toBe(2)
  })

  it('leaves the Statistics screen as it was after a heart rate', async () => {
    expect(await statisticsAfter('LTHR', newLthr)).toBe(1)
  })

  it('leaves the Calendar as it was after a heart rate', async () => {
    expect(await calendarAfter('LTHR', newLthr)).toBe(1)
  })

  it('leaves the page of an activity as it was after a heart rate', async () => {
    expect(await activityAfter('LTHR', newLthr)).toBe(1)
  })
})
