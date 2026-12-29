import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it } from 'vitest'
import type {
  Profile,
  ThresholdOf,
  Thresholds,
  ThresholdsConfirmed,
} from '../api/types'
import { timing } from '../api/wake'
import { besideAnActivity } from '../test/activityPage'
import { loggedIn, stubBackend, type RecordedCall } from '../test/backend'
import { noSeriesRoutes } from '../test/benchmarks'
import { itIs } from '../test/clock'
import {
  intervalsConnectionExample,
  activityExample,
  availabilityExample,
  availabilityOverridesExample,
  calendarExample,
  coachExample,
  cssFromTestExample,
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
import { weekBarsRoutes } from '../test/statistics'

/** The Thresholds section of the Settings screen (spec 3.1 and 4.4). Every value is made up. */

const ME = 'GET /api/v1/auth/me'
const STATUS = 'GET /api/v1/sync/status'
const PROFILE = 'GET /api/v1/athlete'
const THRESHOLDS = 'GET /api/v1/athlete/thresholds'
const CONFIRM = 'POST /api/v1/athlete/thresholds'
const AT_INTERVALS = 'GET /api/v1/athlete/thresholds/intervals'
const PROPOSALS = 'GET /api/v1/athlete/threshold-proposals'
const CSS_FROM_TEST = 'POST /api/v1/athlete/thresholds/css-from-test'
const SAVE_PROFILE = 'PUT /api/v1/athlete'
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

/** The profile of an athlete who practices the bike alone. */
const BIKE_ALONE: Profile = { ...profileExample, sports: ['bike'] }

/** The profile of an athlete who practices all three. */
const ALL_THREE: Profile = {
  ...profileExample,
  sports: ['bike', 'run', 'swim'],
}

/** The example with one threshold changed: the bike's, unless another sport is named. */
function withThreshold(
  changed: Partial<ThresholdOf> & Pick<ThresholdOf, 'kind'>,
) {
  const sport = changed.sport ?? 'bike'
  return {
    ...thresholdsExample,
    thresholds: thresholdsExample.thresholds.map((one) =>
      one.kind === changed.kind && one.sport === sport
        ? { ...one, ...changed }
        : one,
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
    'GET /api/v1/intervals/connection': json(intervalsConnectionExample),
    // The bike alone unless a test says otherwise: the run's and the swim's
    // thresholds show only for a sport practiced.
    [PROFILE]: json(BIKE_ALONE),
    [THRESHOLDS]: json(thresholdsExample),
    ...noSeriesRoutes,
    [PROPOSALS]: json(thresholdProposalsExample),
    [GOALS]: json(goalsExample),
    [AVAILABILITY]: json(availabilityExample),
    [OVERRIDES]: json(availabilityOverridesExample),
    [PREFERENCES]: json(preferencesExample),
    [METHODOLOGIES]: json(methodologiesExample),
    'GET /api/v1/coach': json(coachExample),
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

/** The thresholds of one sport, under its sub-heading. */
const sportOf = (section: HTMLElement, name: 'Bike' | 'Run' | 'Swim') =>
  within(section).getByRole('group', { name })

const defaultTiming = { ...timing }

afterEach(() => {
  Object.assign(timing, defaultTiming)
})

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
        'Your thresholds, for each sport you practice. The bike’s FTP is the trainer’s: power is only prescribed there. A value changes only when you confirm one here.',
      ),
    ).toBeInTheDocument()
    expect(
      within(section).getByText(
        'The load of a ride is worked out with the FTP that holds on its day, of a run with the threshold pace and of a swim with the CSS, and with the one Intervals.icu recorded on the days before your first. A run’s or a swim’s load counts towards your fitness only from the first day of yours on: before it, Intervals.icu’s own load counts. The plan generated on Planning reads the bike’s FTP and LTHR, the run’s threshold pace and the swim’s CSS, for the sports it plans. A heart-rate load reads the LTHR and maximum heart rate of its sport, the bike’s for a ride without measured power and for any other activity, and counts only once both of yours hold.',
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
    // A heart rate reaches the heart-rate loads: the bike's, those of rides
    // without measured power and of other activities.
    expect(maximum.getByRole('status')).toHaveTextContent(
      /^Confirmed\. No activity’s load changed\.$/,
    )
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

  it('says at the day of the bike’s heart rate which heart-rate loads from it on are worked out again', async () => {
    const user = userEvent.setup()
    const { section } = await open()

    await user.click(
      within(section).getByRole('button', { name: 'Change LTHR' }),
    )

    expect(
      group(section, 'LTHR').getByLabelText('Holds from'),
    ).toHaveAccessibleDescription(
      'The heart-rate load of every ride without measured power and of every activity of another sport from this day on is worked out again with this LTHR.',
    )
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

  it('after a heart rate is confirmed, says how many activities had their load worked out again', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [CONFIRM]: json({ ...newLthr, loads_changed: 5 }),
    })

    await user.click(
      within(section).getByRole('button', { name: 'Change LTHR' }),
    )
    const lthr = group(section, 'LTHR')
    await user.clear(lthr.getByLabelText('LTHR, in beats per minute'))
    await user.type(lthr.getByLabelText('LTHR, in beats per minute'), '168')
    await user.click(lthr.getByRole('button', { name: 'Confirm' }))

    expect(await lthr.findByRole('status')).toHaveTextContent(
      /^Confirmed\. The load of 5 activities was worked out again\.$/,
    )
    expect(within(section).queryByText(ZWIFT_TOO)).toBeNull()
  })

  /** Open the form of the run's threshold pace or the swim's CSS, for an athlete of all three. */
  async function openPaced(
    section: HTMLElement,
    which: 'Threshold pace' | 'CSS',
  ) {
    const user = userEvent.setup()
    const run = which === 'Threshold pace'
    await user.click(
      await within(section).findByRole('button', {
        name: run ? 'Change the run’s threshold pace' : 'Change the swim’s CSS',
      }),
    )
    const threshold = within(
      within(sportOf(section, run ? 'Run' : 'Swim')).getByRole('group', {
        name: which,
      }),
    )
    return { user, threshold }
  }

  it('says at the day of a run’s threshold pace that every run’s load from it on is worked out again', async () => {
    const { section } = await open({ [PROFILE]: json(ALL_THREE) })

    const { threshold } = await openPaced(section, 'Threshold pace')

    expect(threshold.getByLabelText('Holds from')).toHaveAccessibleDescription(
      'The load of every run from this day on is worked out again with this threshold pace.',
    )
  })

  it('says at the day of a swim’s CSS that every swim’s load from it on is worked out again', async () => {
    const { section } = await open({ [PROFILE]: json(ALL_THREE) })

    const { threshold } = await openPaced(section, 'CSS')

    expect(threshold.getByLabelText('Holds from')).toHaveAccessibleDescription(
      'The load of every swim from this day on is worked out again with this CSS.',
    )
  })

  it('says at the day of a run’s heart rate that every run’s heart-rate load from it on is worked out again', async () => {
    const user = userEvent.setup()
    const { section } = await open({ [PROFILE]: json(ALL_THREE) })

    await user.click(
      await within(section).findByRole('button', {
        name: 'Change the run’s LTHR',
      }),
    )

    const lthr = within(
      within(sportOf(section, 'Run')).getByRole('group', { name: 'LTHR' }),
    )
    expect(lthr.getByLabelText('Holds from')).toHaveAccessibleDescription(
      'The heart-rate load of every run from this day on is worked out again with this LTHR.',
    )
  })

  it('says at the day of a swim’s heart rate that every swim’s heart-rate load from it on is worked out again', async () => {
    const user = userEvent.setup()
    const { section } = await open({ [PROFILE]: json(ALL_THREE) })

    await user.click(
      await within(section).findByRole('button', {
        name: 'Set the swim’s maximum heart rate',
      }),
    )

    const maximum = within(
      within(sportOf(section, 'Swim')).getByRole('group', {
        name: 'Maximum heart rate',
      }),
    )
    expect(maximum.getByLabelText('Holds from')).toHaveAccessibleDescription(
      'The heart-rate load of every swim from this day on is worked out again with this maximum heart rate.',
    )
  })

  it('after a run’s threshold pace is confirmed, says how many runs had their load worked out again, and nothing of Zwift', async () => {
    const { section } = await open({
      [PROFILE]: json(ALL_THREE),
      [CONFIRM]: json(answer(thresholdsExample, 7)),
    })

    const { user, threshold } = await openPaced(section, 'Threshold pace')
    await user.click(threshold.getByRole('button', { name: 'Confirm' }))

    expect(await threshold.findByRole('status')).toHaveTextContent(
      /^Confirmed\. The load of 7 runs was worked out again\.$/,
    )
    expect(within(section).queryByText(ZWIFT_TOO)).toBeNull()
  })

  it('after a swim’s CSS is confirmed, says when the load of one swim was worked out again', async () => {
    const { section } = await open({
      [PROFILE]: json(ALL_THREE),
      [CONFIRM]: json(answer(thresholdsExample, 1)),
    })

    const { user, threshold } = await openPaced(section, 'CSS')
    await user.click(threshold.getByRole('button', { name: 'Confirm' }))

    expect(await threshold.findByRole('status')).toHaveTextContent(
      /^Confirmed\. The load of 1 swim was worked out again\.$/,
    )
    expect(within(section).queryByText(ZWIFT_TOO)).toBeNull()
  })

  it('after a swim’s CSS is confirmed, says when no swim’s load changed', async () => {
    const { section } = await open({
      [PROFILE]: json(ALL_THREE),
      [CONFIRM]: json(answer(thresholdsExample, 0)),
    })

    const { user, threshold } = await openPaced(section, 'CSS')
    await user.click(threshold.getByRole('button', { name: 'Confirm' }))

    expect(await threshold.findByRole('status')).toHaveTextContent(
      /^Confirmed\. No swim’s load changed\.$/,
    )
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
    ...weekBarsRoutes,
    'GET /api/v1/stats/power-curve': json(powerCurveExample),
    'GET /api/v1/stats/data-check': json(dataCheckExample),
    'GET /api/v1/stats/data-check/power-curve': json(curveCheckExample),
    [`GET ${MONTH}`]: json(calendarExample),
    [`GET ${RIDE}`]: json(activityExample),
    ...besideAnActivity(activityExample.id),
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

  /** A threshold to confirm: its sport's group, its row's name and its button's. */
  interface Target {
    sport: 'Bike' | 'Run' | 'Swim'
    name: string
    button: string
  }
  const FTP: Target = { sport: 'Bike', name: 'FTP', button: 'Change FTP' }
  const LTHR: Target = { sport: 'Bike', name: 'LTHR', button: 'Change LTHR' }
  const THRESHOLD_PACE: Target = {
    sport: 'Run',
    name: 'Threshold pace',
    button: 'Change the run’s threshold pace',
  }
  const CSS: Target = {
    sport: 'Swim',
    name: 'CSS',
    button: 'Change the swim’s CSS',
  }
  const RUN_LTHR: Target = {
    sport: 'Run',
    name: 'LTHR',
    button: 'Change the run’s LTHR',
  }
  const SWIM_LTHR: Target = {
    sport: 'Swim',
    name: 'LTHR',
    button: 'Change the swim’s LTHR',
  }

  /** What the server answers to a run's or a swim's threshold: the loads it worked out again. */
  const pacedAnswer = answer(thresholdsExample, 3)

  /** Go to Settings and confirm the value that stands in the threshold's form. */
  async function confirmIn(target: Target) {
    const user = userEvent.setup()
    const navigation = screen.getByRole('navigation', { name: 'Screens' })
    await user.click(within(navigation).getByRole('link', { name: 'Settings' }))
    const section = await screen.findByRole('region', { name: 'Thresholds' })
    await user.click(
      await within(section).findByRole('button', { name: target.button }),
    )
    const threshold = within(
      within(sportOf(section, target.sport)).getByRole('group', {
        name: target.name,
      }),
    )
    await user.click(threshold.getByRole('button', { name: 'Confirm' }))
    await threshold.findByText(/^Confirmed\./)
    return { user, navigation }
  }

  /** The backend of these tests: an athlete of all three sports. */
  const screens = (answered: unknown) =>
    backend({
      ...SCREENS,
      [PROFILE]: json(ALL_THREE),
      [CONFIRM]: json(answered),
    })

  /** Read the Statistics screen, confirm a value, and go back to it. */
  async function statisticsAfter(name: Target, answered: unknown) {
    const calls = screens(answered)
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
  async function calendarAfter(name: Target, answered: unknown) {
    itIs('2026-11-26')
    const calls = screens(answered)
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
  async function activityAfter(name: Target, answered: unknown) {
    itIs('2026-11-26')
    const calls = screens(answered)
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
    expect(await statisticsAfter(FTP, thresholdsConfirmedExample)).toBe(2)
  })

  it('has the Calendar ask for its activities again after an FTP', async () => {
    expect(await calendarAfter(FTP, thresholdsConfirmedExample)).toBe(2)
  })

  it('has the page of an activity ask for it again after an FTP', async () => {
    expect(await activityAfter(FTP, thresholdsConfirmedExample)).toBe(2)
  })

  it('has the Statistics screen ask for its numbers again after a run’s threshold pace', async () => {
    expect(await statisticsAfter(THRESHOLD_PACE, pacedAnswer)).toBe(2)
  })

  it('has the Calendar ask for its activities again after a run’s threshold pace', async () => {
    expect(await calendarAfter(THRESHOLD_PACE, pacedAnswer)).toBe(2)
  })

  it('has the page of an activity ask for it again after a run’s threshold pace', async () => {
    expect(await activityAfter(THRESHOLD_PACE, pacedAnswer)).toBe(2)
  })

  it('has the Statistics screen ask for its numbers again after a swim’s CSS', async () => {
    expect(await statisticsAfter(CSS, pacedAnswer)).toBe(2)
  })

  it('has the Calendar ask for its activities again after a swim’s CSS', async () => {
    expect(await calendarAfter(CSS, pacedAnswer)).toBe(2)
  })

  it('has the page of an activity ask for it again after a swim’s CSS', async () => {
    expect(await activityAfter(CSS, pacedAnswer)).toBe(2)
  })

  it('has the Statistics screen ask for its numbers again after a heart rate', async () => {
    expect(await statisticsAfter(LTHR, newLthr)).toBe(2)
  })

  it('has the Calendar ask for its activities again after a heart rate', async () => {
    expect(await calendarAfter(LTHR, newLthr)).toBe(2)
  })

  it('has the page of an activity ask for it again after a heart rate', async () => {
    expect(await activityAfter(LTHR, newLthr)).toBe(2)
  })

  it('has the Statistics screen ask for its numbers again after a run’s heart rate', async () => {
    expect(await statisticsAfter(RUN_LTHR, answer(thresholdsExample, 0))).toBe(
      2,
    )
  })

  it('has the Calendar ask for its activities again after a run’s heart rate', async () => {
    expect(await calendarAfter(RUN_LTHR, answer(thresholdsExample, 0))).toBe(2)
  })

  it('has the page of an activity ask for it again after a run’s heart rate', async () => {
    expect(await activityAfter(RUN_LTHR, answer(thresholdsExample, 0))).toBe(2)
  })

  it('has the Statistics screen ask for its numbers again after a swim’s heart rate', async () => {
    expect(await statisticsAfter(SWIM_LTHR, answer(thresholdsExample, 0))).toBe(
      2,
    )
  })

  it('has the Calendar ask for its activities again after a swim’s heart rate', async () => {
    expect(await calendarAfter(SWIM_LTHR, answer(thresholdsExample, 0))).toBe(2)
  })

  it('has the page of an activity ask for it again after a swim’s heart rate', async () => {
    expect(await activityAfter(SWIM_LTHR, answer(thresholdsExample, 0))).toBe(2)
  })
})

describe('the thresholds of each sport', () => {
  const ELSEWHERE_BOTH =
    'The run’s and the swim’s thresholds show here once you tick Run or Swim under Profile above.'
  const ELSEWHERE_SWIM =
    'The swim’s thresholds show here once you tick Swim under Profile above.'

  /** The names of a sport's thresholds, in the order they stand. */
  const namesIn = (sport: HTMLElement) =>
    within(sport)
      .getAllByRole('heading', { level: 4 })
      .map((heading) => heading.textContent)

  it('shows the bike’s alone for an athlete of the bike, and says where the others are', async () => {
    const { section } = await open()

    expect(
      within(section)
        .getAllByRole('heading', { level: 3 })
        .map((heading) => heading.textContent),
    ).toEqual(['Bike', 'What Intervals.icu holds', 'Benchmark series'])
    expect(namesIn(sportOf(section, 'Bike'))).toEqual([
      'FTP',
      'LTHR',
      'Maximum heart rate',
      'What your rides show',
    ])
    expect(within(section).queryByRole('group', { name: 'Run' })).toBeNull()
    expect(within(section).queryByRole('group', { name: 'Swim' })).toBeNull()
    expect(within(section).getByText(ELSEWHERE_BOTH)).toBeInTheDocument()
  })

  it('shows three groups in order, nine thresholds, for an athlete of all three', async () => {
    const { section } = await open({ [PROFILE]: json(ALL_THREE) })
    await within(section).findByRole('group', { name: 'Run' })

    expect(
      within(section)
        .getAllByRole('heading', { level: 3 })
        .map((heading) => heading.textContent),
    ).toEqual([
      'Bike',
      'Run',
      'Swim',
      'What Intervals.icu holds',
      'Benchmark series',
    ])
    // What the runs show stands under the run's thresholds, as the rides' under the bike's.
    expect(namesIn(sportOf(section, 'Run'))).toEqual([
      'Threshold pace',
      'LTHR',
      'Maximum heart rate',
      'What your runs show',
    ])
    // What the swims show stands under the swim's thresholds in the same way.
    expect(namesIn(sportOf(section, 'Swim'))).toEqual([
      'CSS',
      'LTHR',
      'Maximum heart rate',
      'What your swims show',
    ])
    // Three of each sport's.
    expect(
      within(section).getAllByRole('group', {
        name: /^(FTP|LTHR|Maximum heart rate|Threshold pace|CSS)$/,
      }),
    ).toHaveLength(9)
    expect(within(section).queryByText(/show here once you tick/)).toBeNull()
  })

  it('says where the swim’s is when the run alone is practiced besides the bike', async () => {
    const { section } = await open({ [PROFILE]: json(profileExample) })
    await within(section).findByRole('group', { name: 'Run' })

    expect(within(section).queryByRole('group', { name: 'Swim' })).toBeNull()
    expect(within(section).getByText(ELSEWHERE_SWIM)).toBeInTheDocument()
  })

  it('shows a pace as a pace: the run’s per kilometre, the swim’s per 100 m, a half second too', async () => {
    const { section } = await open({
      [PROFILE]: json(ALL_THREE),
      [THRESHOLDS]: json(
        withThreshold({
          sport: 'swim',
          kind: 'css',
          in_force: {
            value: 100.5,
            valid_from: '2026-11-20',
            source: 'manual',
            confirmed_at: '2026-11-20T07:45:00Z',
          },
        }),
      ),
    })
    const run = within(
      await within(section).findByRole('group', { name: 'Run' }),
    )
    const pace = within(run.getByRole('group', { name: 'Threshold pace' }))

    // 245 seconds a kilometre.
    expect(pace.getByText('4:05/km')).toBeInTheDocument()
    expect(
      pace.getByText('since 17 Nov 2026, typed by hand'),
    ).toBeInTheDocument()
    // 252 seconds.
    expect(
      pace.getByText('4:12/km from 15 Sept 2026, typed by hand'),
    ).toBeInTheDocument()
    expect(
      within(sportOf(section, 'Swim')).getByText('1:40.5/100 m'),
    ).toBeInTheDocument()
    // The run's heart rates are its own.
    expect(
      within(run.getByRole('group', { name: 'LTHR' })).getByText('171 bpm'),
    ).toBeInTheDocument()
    expect(
      within(run.getByRole('group', { name: 'Maximum heart rate' })).getByText(
        'Not set',
      ),
    ).toBeInTheDocument()
  })

  it('says how a pace is written, between bounds written as paces, and starts from the one that holds', async () => {
    const user = userEvent.setup()
    const { section } = await open({ [PROFILE]: json(ALL_THREE) })

    await user.click(
      await within(section).findByRole('button', {
        name: 'Change the run’s threshold pace',
      }),
    )
    const run = within(sportOf(section, 'Run'))
    const field = run.getByLabelText('Threshold pace, per kilometre')
    expect(field).toHaveValue('4:05')
    // 150 and 600 seconds.
    expect(field).toHaveAccessibleDescription(
      'Minutes and two digits of seconds, like 4:05, from 2:30 to 10:00.',
    )

    await user.click(
      within(section).getByRole('button', { name: 'Change the swim’s CSS' }),
    )
    const swim = within(sportOf(section, 'Swim'))
    const css = swim.getByLabelText('CSS, per 100 m')
    expect(css).toHaveValue('1:38.5')
    // 50 and 300 seconds.
    expect(css).toHaveAccessibleDescription(
      'Minutes and two digits of seconds, like 1:40, or with a half second, like 1:40.5, from 0:50 to 5:00.',
    )
  })

  it('sends a pace as the text typed, once, for the run’s threshold pace, and shows what the server answers', async () => {
    const user = userEvent.setup()
    const notSet = withThreshold({
      sport: 'run',
      kind: 'threshold_pace',
      in_force: null,
      earlier: [],
    })
    const { section, calls } = await open({
      [PROFILE]: json(ALL_THREE),
      [THRESHOLDS]: json(notSet),
      [CONFIRM]: json(answer(thresholdsExample, 0)),
    })

    await user.click(
      await within(section).findByRole('button', {
        name: 'Set the run’s threshold pace',
      }),
    )
    const pace = within(
      within(sportOf(section, 'Run')).getByRole('group', {
        name: 'Threshold pace',
      }),
    )
    await user.type(
      pace.getByLabelText('Threshold pace, per kilometre'),
      '4:05',
    )
    await user.click(pace.getByRole('button', { name: 'Confirm' }))

    expect(await pace.findByText('4:05/km')).toBeInTheDocument()
    expect(pace.getByRole('status')).toHaveTextContent(
      /^Confirmed\. No run’s load changed\.$/,
    )
    expect(pace.queryByRole('form')).toBeNull()
    expect(confirmations(calls)).toEqual([
      {
        sport: 'run',
        kind: 'threshold_pace',
        pace: '4:05',
        valid_from: '2026-12-01',
        source: 'manual',
      },
    ])
  })

  it('says a pace refused in the server’s own words, and keeps what was typed', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [PROFILE]: json(ALL_THREE),
      [CONFIRM]: () =>
        Response.json(
          {
            detail:
              'A pace is written as minutes and two digits of seconds, like 4:05',
          },
          { status: 422 },
        ),
    })

    await user.click(
      await within(section).findByRole('button', {
        name: 'Change the run’s threshold pace',
      }),
    )
    const run = within(sportOf(section, 'Run'))
    const field = run.getByLabelText('Threshold pace, per kilometre')
    await user.clear(field)
    await user.type(field, '4.05')
    await user.click(run.getByRole('button', { name: 'Confirm' }))

    expect(await run.findByRole('alert')).toHaveTextContent(
      'A pace is written as minutes and two digits of seconds, like 4:05.',
    )
    expect(field).toHaveValue('4.05')
    expect(run.getByText('4:05/km')).toBeInTheDocument()
  })

  it('keeps the run’s LTHR and the bike’s apart: two rows, one form, the run sent', async () => {
    const user = userEvent.setup()
    const { section, calls } = await open({
      [PROFILE]: json(ALL_THREE),
      [CONFIRM]: json(
        answer(
          withThreshold({
            sport: 'run',
            kind: 'lthr',
            in_force: {
              value: 174,
              valid_from: '2026-12-01',
              source: 'manual',
              confirmed_at: '2026-12-01T15:00:00Z',
            },
          }),
          0,
        ),
      ),
    })
    await within(section).findByRole('group', { name: 'Run' })
    const bikeLthr = within(
      within(sportOf(section, 'Bike')).getByRole('group', { name: 'LTHR' }),
    )
    const runLthr = within(
      within(sportOf(section, 'Run')).getByRole('group', { name: 'LTHR' }),
    )
    expect(bikeLthr.getByText('165 bpm')).toBeInTheDocument()
    expect(runLthr.getByText('171 bpm')).toBeInTheDocument()

    await user.click(bikeLthr.getByRole('button', { name: 'Change LTHR' }))
    await user.click(
      runLthr.getByRole('button', { name: 'Change the run’s LTHR' }),
    )

    expect(within(section).getAllByRole('form')).toHaveLength(1)
    expect(runLthr.getByRole('form')).toBeInTheDocument()

    await user.clear(runLthr.getByLabelText('LTHR, in beats per minute'))
    await user.type(runLthr.getByLabelText('LTHR, in beats per minute'), '174')
    await user.click(runLthr.getByRole('button', { name: 'Confirm' }))

    expect(await runLthr.findByText('174 bpm')).toBeInTheDocument()
    expect(runLthr.getByRole('status')).toHaveTextContent(
      /^Confirmed\. No run’s load changed\.$/,
    )
    // The bike's says nothing: the confirmation was the run's.
    expect(bikeLthr.queryByRole('status')).toBeNull()
    expect(bikeLthr.getByText('165 bpm')).toBeInTheDocument()
    expect(confirmations(calls)).toEqual([
      {
        sport: 'run',
        kind: 'lthr',
        value: 174,
        valid_from: '2026-12-01',
        source: 'manual',
      },
    ])
  })

  it('keeps the swim’s LTHR apart from the bike’s and the run’s: one form, the swim sent', async () => {
    const user = userEvent.setup()
    const { section, calls } = await open({
      [PROFILE]: json(ALL_THREE),
      [CONFIRM]: json(
        answer(
          withThreshold({
            sport: 'swim',
            kind: 'lthr',
            in_force: {
              value: 155,
              valid_from: '2026-12-01',
              source: 'manual',
              confirmed_at: '2026-12-01T15:00:00Z',
            },
          }),
          0,
        ),
      ),
    })
    await within(section).findByRole('group', { name: 'Swim' })
    const lthrOf = (sport: 'Bike' | 'Run' | 'Swim') =>
      within(
        within(sportOf(section, sport)).getByRole('group', { name: 'LTHR' }),
      )
    const swimLthr = lthrOf('Swim')
    expect(lthrOf('Bike').getByText('165 bpm')).toBeInTheDocument()
    expect(lthrOf('Run').getByText('171 bpm')).toBeInTheDocument()
    expect(swimLthr.getByText('152 bpm')).toBeInTheDocument()
    expect(
      within(
        within(sportOf(section, 'Swim')).getByRole('group', {
          name: 'Maximum heart rate',
        }),
      ).getByText('Not set'),
    ).toBeInTheDocument()

    await user.click(
      swimLthr.getByRole('button', { name: 'Change the swim’s LTHR' }),
    )
    const field = swimLthr.getByLabelText('LTHR, in beats per minute')
    // A heart rate is a number field, starting from the one that holds.
    expect(field).toHaveValue(152)
    await user.clear(field)
    await user.type(field, '155')
    await user.click(swimLthr.getByRole('button', { name: 'Confirm' }))

    expect(await swimLthr.findByText('155 bpm')).toBeInTheDocument()
    expect(swimLthr.getByRole('status')).toHaveTextContent(
      /^Confirmed\. No swim’s load changed\.$/,
    )
    expect(lthrOf('Run').queryByRole('status')).toBeNull()
    expect(lthrOf('Bike').queryByRole('status')).toBeNull()
    expect(confirmations(calls)).toEqual([
      {
        sport: 'swim',
        kind: 'lthr',
        value: 155,
        valid_from: '2026-12-01',
        source: 'manual',
      },
    ])
  })

  it('shows the run’s group once the run is ticked under Profile and saved, without a reload', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [SAVE_PROFILE]: json({ ...profileExample, sports: ['bike', 'run'] }),
    })
    expect(within(section).queryByRole('group', { name: 'Run' })).toBeNull()

    const profile = screen.getByRole('region', { name: 'Profile' })
    await user.click(within(profile).getByRole('checkbox', { name: 'Run' }))
    await user.click(within(profile).getByRole('button', { name: 'Save' }))

    expect(
      await within(section).findByRole('group', { name: 'Run' }),
    ).toBeInTheDocument()
    expect(within(section).getByText(ELSEWHERE_SWIM)).toBeInTheDocument()
  })

  it('still shows the bike’s when the profile cannot be read, and says so with a way to ask again', async () => {
    const user = userEvent.setup()
    let readable = false
    const { section } = await open({
      [PROFILE]: () =>
        readable
          ? Response.json(ALL_THREE)
          : Response.json({ detail: 'Internal Server Error' }, { status: 500 }),
      [HEALTH]: json({ status: 'ok' }),
    })

    expect(await within(section).findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
    expect(
      within(sportOf(section, 'Bike')).getByRole('group', { name: 'FTP' }),
    ).toBeInTheDocument()
    expect(within(section).queryByText(/show here once you tick/)).toBeNull()

    readable = true
    await user.click(within(section).getByRole('button', { name: 'Try again' }))

    expect(
      await within(section).findByRole('group', { name: 'Swim' }),
    ).toBeInTheDocument()
  })

  it('before anything has come in shows no group and says nothing of the profile', async () => {
    backend({
      [PROFILE]: json({ timezone: null, sports: [] }),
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
    await within(section).findByText(/^Import the history first/)
    expect(within(section).queryAllByRole('group')).toEqual([])
    expect(within(section).queryByText(/show here once you tick/)).toBeNull()
  })
})

describe('the CSS from test times', () => {
  /** Open the CSS's form and type the two test times. */
  async function typeTimes(
    routes: Record<string, () => Response | Promise<Response>>,
  ) {
    const user = userEvent.setup()
    const { section, calls } = await open({
      [PROFILE]: json(ALL_THREE),
      ...routes,
    })
    await user.click(
      await within(section).findByRole('button', {
        name: 'Change the swim’s CSS',
      }),
    )
    const swim = within(sportOf(section, 'Swim'))
    await user.type(swim.getByLabelText('400 m time'), '6:40')
    await user.type(swim.getByLabelText('200 m time'), '3:10')
    return { user, section, calls, swim }
  }

  const asked = (calls: RecordedCall[]) =>
    calls
      .filter(
        (call) =>
          call.method === 'POST' &&
          call.path === '/api/v1/athlete/thresholds/css-from-test',
      )
      .map((call) => call.body)

  it('says what the two times are', async () => {
    const { swim } = await typeTimes({})

    expect(
      swim.getByText(
        'An all-out 400 m and an all-out 200 m, timed on the same day.',
      ),
    ).toBeInTheDocument()
  })

  it('sends the times as typed and puts the answer into the CSS field as a pace, confirming nothing', async () => {
    const { user, swim, calls } = await typeTimes({
      [CSS_FROM_TEST]: json(cssFromTestExample),
      [CONFIRM]: json(answer(thresholdsExample, 0)),
    })

    await user.click(swim.getByRole('button', { name: 'Work out the CSS' }))

    // 98.5 seconds per 100 m, as the example answers.
    expect(swim.getByLabelText('CSS, per 100 m')).toHaveValue('1:38.5')
    expect(swim.getByLabelText('CSS, per 100 m')).toHaveFocus()
    expect(asked(calls)).toEqual([{ time_400m: '6:40', time_200m: '3:10' }])
    expect(confirmations(calls)).toEqual([])

    await user.click(swim.getByRole('button', { name: 'Confirm' }))

    expect(await swim.findByText('Confirmed.')).toHaveRole('status')
    expect(confirmations(calls)).toEqual([
      {
        sport: 'swim',
        kind: 'css',
        pace: '1:38.5',
        valid_from: '2026-12-01',
        source: 'manual',
      },
    ])
  })

  it('works it out on Enter in a time, and confirms nothing', async () => {
    const { user, swim, calls } = await typeTimes({
      [CSS_FROM_TEST]: json({ css: 105 }),
    })

    await user.type(swim.getByLabelText('200 m time'), '{Enter}')

    expect(await swim.findByDisplayValue('1:45')).toBe(
      swim.getByLabelText('CSS, per 100 m'),
    )
    expect(asked(calls)).toHaveLength(1)
    expect(confirmations(calls)).toEqual([])
  })

  it('says a refusal in the server’s own words, and leaves the CSS as it was', async () => {
    const { user, swim } = await typeTimes({
      [CSS_FROM_TEST]: () =>
        Response.json(
          { detail: 'The 400 m time has to be slower than the 200 m time' },
          { status: 422 },
        ),
    })

    await user.click(swim.getByRole('button', { name: 'Work out the CSS' }))

    expect(await swim.findByRole('alert')).toHaveTextContent(
      'The 400 m time has to be slower than the 200 m time.',
    )
    expect(swim.getByLabelText('CSS, per 100 m')).toHaveValue('1:38.5')
  })

  it('waits for a sleeping server, then puts the answer in', async () => {
    timing.pollMs = 5
    let up = false
    const { user, swim, calls } = await typeTimes({
      [CSS_FROM_TEST]: () => {
        if (!up) throw new TypeError('Failed to fetch')
        return Response.json({ css: 105 })
      },
      [HEALTH]: () => {
        up = true
        return Response.json({ status: 'ok' })
      },
    })

    await user.click(swim.getByRole('button', { name: 'Work out the CSS' }))

    expect(await swim.findByDisplayValue('1:45')).toBe(
      swim.getByLabelText('CSS, per 100 m'),
    )
    expect(asked(calls)).toHaveLength(2)
  })
})

describe('what Intervals.icu holds for the run and the swim', () => {
  const held = (section: HTMLElement) =>
    within(
      within(section).getByRole('group', { name: 'What Intervals.icu holds' }),
    )

  it('lists each in its unit, under its sport', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [PROFILE]: json(ALL_THREE),
      [AT_INTERVALS]: json(intervalsThresholdsExample),
    })

    await user.click(
      await within(section).findByRole('button', {
        name: 'Look it up at Intervals.icu',
      }),
    )
    await held(section).findByText('245 W, its FTP for the trainer')

    const run = within(held(section).getByRole('list', { name: 'Run' }))
    // 248 seconds a kilometre.
    expect(run.getByText('4:08/km')).toBeInTheDocument()
    expect(run.getByText('172 bpm')).toBeInTheDocument()
    expect(run.getByText('192 bpm')).toBeInTheDocument()
    // 97 seconds per 100 m, and the swim's heart rates.
    const swim = within(held(section).getByRole('list', { name: 'Swim' }))
    expect(swim.getByText('1:37/100 m')).toBeInTheDocument()
    expect(swim.getByText('150 bpm')).toBeInTheDocument()
    expect(swim.getByText('178 bpm')).toBeInTheDocument()
    expect(
      swim
        .getAllByRole('button', { name: /^Use this/ })
        .map((one) => one.textContent),
    ).toEqual([
      'Use this as the swim’s CSS',
      'Use this as the swim’s LTHR',
      'Use this as the swim’s maximum heart rate',
    ])
  })

  it('puts the swim’s heart rate into its form as a number, and confirms it as taken from there', async () => {
    const user = userEvent.setup()
    const { section, calls } = await open({
      [PROFILE]: json(ALL_THREE),
      [AT_INTERVALS]: json(intervalsThresholdsExample),
      [CONFIRM]: json(answer(thresholdsExample, 0)),
    })

    await user.click(
      await within(section).findByRole('button', {
        name: 'Look it up at Intervals.icu',
      }),
    )
    await user.click(
      await held(section).findByRole('button', {
        name: 'Use this as the swim’s maximum heart rate',
      }),
    )
    const maximum = within(
      within(sportOf(section, 'Swim')).getByRole('group', {
        name: 'Maximum heart rate',
      }),
    )
    expect(
      maximum.getByLabelText('Maximum heart rate, in beats per minute'),
    ).toHaveValue(178)
    await user.click(maximum.getByRole('button', { name: 'Confirm' }))

    await maximum.findByText('Confirmed.')
    expect(confirmations(calls)).toEqual([
      {
        sport: 'swim',
        kind: 'max_hr',
        value: 178,
        valid_from: '2026-12-01',
        source: 'imported',
      },
    ])
  })

  it('puts a pace into its threshold’s form as a pace, and sends it back as that text', async () => {
    const user = userEvent.setup()
    const { section, calls } = await open({
      [PROFILE]: json(ALL_THREE),
      [AT_INTERVALS]: json(intervalsThresholdsExample),
      [CONFIRM]: json(answer(thresholdsExample, 0)),
    })

    await user.click(
      await within(section).findByRole('button', {
        name: 'Look it up at Intervals.icu',
      }),
    )
    await user.click(
      await held(section).findByRole('button', {
        name: 'Use this as the swim’s CSS',
      }),
    )
    const swim = within(sportOf(section, 'Swim'))
    expect(swim.getByLabelText('CSS, per 100 m')).toHaveValue('1:37')

    await user.click(
      held(section).getByRole('button', {
        name: 'Use this as the run’s threshold pace',
      }),
    )
    const run = within(sportOf(section, 'Run'))
    expect(within(section).getAllByRole('form')).toHaveLength(1)
    expect(run.getByLabelText('Threshold pace, per kilometre')).toHaveValue(
      '4:08',
    )
    expect(confirmations(calls)).toEqual([])

    await user.click(run.getByRole('button', { name: 'Confirm' }))

    await run.findByText('Confirmed.')
    expect(confirmations(calls)).toEqual([
      {
        sport: 'run',
        kind: 'threshold_pace',
        pace: '4:08',
        valid_from: '2026-12-01',
        source: 'imported',
      },
    ])
  })

  it('lists nothing for a sport not practiced', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [PROFILE]: json(profileExample),
      [AT_INTERVALS]: json(intervalsThresholdsExample),
    })

    await user.click(
      await within(section).findByRole('button', {
        name: 'Look it up at Intervals.icu',
      }),
    )
    await held(section).findByText('245 W, its FTP for the trainer')

    expect(held(section).getByRole('list', { name: 'Run' })).toBeInTheDocument()
    expect(held(section).queryByRole('list', { name: 'Swim' })).toBeNull()
    expect(held(section).queryByText('1:37/100 m')).toBeNull()
  })
})
