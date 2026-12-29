import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { ActivityDetail } from '../api/types'
import { besideAnActivity } from '../test/activityPage'
import { coachOffRoutes } from '../test/coach'
import { loggedIn, stubBackend } from '../test/backend'
import { noSeriesRoutes } from '../test/benchmarks'
import { itIs } from '../test/clock'
import {
  intervalsConnectionExample,
  activityExample,
  activityFileExample,
  activityRunExample,
  availabilityExample,
  availabilityOverridesExample,
  calendarExample,
  coachExample,
  goalsExample,
  methodologiesExample,
  planExample,
  preferencesExample,
  profileExample,
  syncStatusExample,
  thresholdProposalsExample,
  thresholdsExample,
} from '../test/examples'
import { figures } from '../test/read'
import { renderApp } from '../test/render'

const ME = 'GET /api/v1/auth/me'
const HEALTH = 'GET /health'
const ID = '019ab2c0-0000-7000-8000-000000000002'
const RIDE = `GET /api/v1/activities/${ID}`
const PAGE = `/calendar/activity/${ID}`

const json = (body: unknown) => () => Response.json(body)

/** A logged-in backend that answers what the page of an activity asks. */
function backend(routes: Record<string, () => Response | Promise<Response>>) {
  return stubBackend({
    [ME]: loggedIn,
    ...coachOffRoutes,
    ...besideAnActivity(ID),
    ...routes,
  })
}

/** The example with some of it changed. */
const ride = (changes: Partial<ActivityDetail>) =>
  json({ ...activityExample, ...changes })

/** An activity the device said little about. */
const LITTLE: Partial<ActivityDetail> = {
  sport: 'other',
  type: 'Yoga',
  name: null,
  indoor: null,
  device: null,
  moving_seconds: null,
  elapsed_seconds: 1800,
  distance_m: null,
  average_heartrate: null,
  average_watts: null,
  normalized_watts: null,
  intervals_normalized_watts: null,
  load: null,
  load_source: null,
  intervals_load: null,
  ftp: null,
  ftp_source: null,
  duplicate_group: null,
  copies: [],
}

async function numbers() {
  return figures(await screen.findByRole('group', { name: 'Numbers' }))
}

describe('the page of an activity', () => {
  it('is named after the activity, and says what it was, when and on what', async () => {
    backend({ [RIDE]: json(activityExample) })

    renderApp(PAGE)

    expect(
      await screen.findByRole('heading', {
        level: 1,
        name: 'Sweet spot on the trainer',
      }),
    ).toBeInTheDocument()
    // Five past nine in UTC is five past six in São Paulo.
    expect(
      screen.getByText(
        'Virtual ride · Tue 24 Nov 2026, 06:05 · Indoor · Zwift',
      ),
    ).toBeInTheDocument()
  })

  it("shows its numbers, ours with Intervals.icu's beside them", async () => {
    backend({ [RIDE]: json(activityExample) })

    renderApp(PAGE)

    expect(await numbers()).toEqual({
      'Moving time': '1 h',
      'Start to finish': '1 h 2 min',
      Distance: '31.3 km',
      'Average heart rate': '141 bpm',
      'Average power': '182 W',
      'Normalized power': '195 W (Intervals.icu 197 W)',
      Load: '61.5 (Intervals.icu 64.0)',
      'FTP used': '250 W, from Intervals.icu',
    })
  })

  it('says that the FTP its load used is yours', async () => {
    backend({ [RIDE]: ride({ load: 66.1, ftp: 240, ftp_source: 'ours' }) })

    renderApp(PAGE)

    const shown = await numbers()
    expect(shown['FTP used']).toBe('240 W, yours')
    expect(shown.Load).toBe('66.1 (Intervals.icu 64.0)')
  })

  it("says why the two loads differ when the FTP is yours and Intervals.icu's load is beside", async () => {
    backend({ [RIDE]: ride({ load: 66.1, ftp: 240, ftp_source: 'ours' }) })

    renderApp(PAGE)

    expect(
      await screen.findByText(
        'Intervals.icu worked its load out with its own FTP, so the two loads differ where the FTPs do.',
      ),
    ).toBeInTheDocument()
  })

  it("says nothing of the two loads when the FTP is Intervals.icu's", async () => {
    backend({ [RIDE]: json(activityExample) })

    renderApp(PAGE)

    await numbers()
    expect(screen.queryByText(/the two loads differ/)).toBeNull()
  })

  it('says nothing of the two loads when Intervals.icu has no load beside', async () => {
    backend({
      [RIDE]: ride({
        load: 66.1,
        ftp: 240,
        ftp_source: 'ours',
        intervals_load: null,
      }),
    })

    renderApp(PAGE)

    expect((await numbers())['FTP used']).toBe('240 W, yours')
    expect(screen.queryByText(/the two loads differ/)).toBeNull()
  })

  it("says that a load is Intervals.icu's where we have none", async () => {
    backend({
      [RIDE]: ride({
        sport: 'swim',
        type: 'Swim',
        distance_m: 2400,
        average_watts: null,
        normalized_watts: null,
        intervals_normalized_watts: null,
        load: 38,
        load_source: 'intervals',
        intervals_load: 38,
        ftp: null,
        ftp_source: null,
      }),
    })

    renderApp(PAGE)

    expect(await numbers()).toEqual({
      'Moving time': '1 h',
      'Start to finish': '1 h 2 min',
      Distance: '2,400 m',
      'Average heart rate': '141 bpm',
      Load: '38.0, from Intervals.icu',
    })
    expect(screen.queryByText(/the two loads differ/)).toBeNull()
  })

  /** A run or a swim: no power, a load of ours from pace unless a test says otherwise. */
  const paced = (changes: Partial<ActivityDetail>) =>
    ride({
      type: changes.sport === 'swim' ? 'Swim' : 'Run',
      indoor: null,
      device: 'Garmin fenix 6',
      average_watts: null,
      normalized_watts: null,
      intervals_normalized_watts: null,
      ftp: null,
      ftp_source: null,
      duplicate_group: null,
      copies: [],
      ...changes,
    })

  it("counts Intervals.icu's load for a swim on its CSS, and shows ours beside its load from pace as not counted", async () => {
    backend({
      [RIDE]: paced({
        sport: 'swim',
        distance_m: 2400,
        // What the swim brings: Intervals.icu's own.
        load: 38,
        load_source: 'intervals',
        intervals_load: 38,
        intervals_pace_load: 29,
        pace_load: 28.9,
        // Intervals.icu's 1.05 m/s, as seconds per 100 m: 100 / 1.05.
        threshold_pace: 100 / 1.05,
        threshold_pace_source: 'intervals',
      }),
    })

    renderApp(PAGE)

    expect(await numbers()).toEqual({
      'Moving time': '1 h',
      'Start to finish': '1 h 2 min',
      Distance: '2,400 m',
      'Average heart rate': '141 bpm',
      Load: '38.0, from Intervals.icu',
      'Our load from pace': '28.9 (Intervals.icu’s load from pace 29.0)',
      'CSS used': '1:35/100 m, from Intervals.icu',
    })
    expect(
      screen.getByText(
        'Our load from pace is not counted until your own CSS holds on this day. Set it under Settings.',
      ),
    ).toBeInTheDocument()
    expect(screen.queryByText(/the two loads differ/)).toBeNull()
  })

  it("says a run's load of ours on Intervals.icu's threshold pace is not counted", async () => {
    backend({
      [RIDE]: paced({
        sport: 'run',
        distance_m: 12000,
        load: 55,
        load_source: 'intervals',
        intervals_load: 55,
        intervals_pace_load: null,
        pace_load: 74,
        threshold_pace: 250,
        threshold_pace_source: 'intervals',
      }),
    })

    renderApp(PAGE)

    const shown = await numbers()
    expect(shown.Load).toBe('55.0, from Intervals.icu')
    expect(shown['Our load from pace']).toBe('74.0')
    expect(shown['Threshold pace used']).toBe('4:10/km, from Intervals.icu')
    expect(
      screen.getByText(
        'Our load from pace is not counted until your own threshold pace holds on this day. Set it under Settings.',
      ),
    ).toBeInTheDocument()
  })

  it("shows a run's threshold pace as yours, and says why the two loads differ", async () => {
    backend({
      [RIDE]: paced({
        sport: 'run',
        distance_m: 12000,
        load: 79,
        load_source: 'ours',
        pace_load: 79,
        intervals_load: 55,
        intervals_pace_load: 74.5,
        threshold_pace: 300,
        threshold_pace_source: 'ours',
      }),
    })

    renderApp(PAGE)

    const shown = await numbers()
    expect(shown.Load).toBe('79.0 (Intervals.icu’s load from pace 74.5)')
    expect(shown['Threshold pace used']).toBe('5:00/km, yours')
    expect(shown).not.toHaveProperty('FTP used')
    expect(
      screen.getByText(
        'Intervals.icu worked its load from pace out with its own threshold pace, so the two loads differ where the threshold paces do.',
      ),
    ).toBeInTheDocument()
  })

  it("sets nothing beside a run's load when Intervals.icu has no load from pace, never its load from heart rate", async () => {
    backend({
      [RIDE]: paced({
        sport: 'run',
        distance_m: 12000,
        load: 79,
        load_source: 'ours',
        pace_load: 79,
        intervals_load: 55,
        intervals_pace_load: null,
        threshold_pace: 300,
        threshold_pace_source: 'ours',
      }),
    })

    renderApp(PAGE)

    const shown = await numbers()
    expect(shown.Load).toBe('79.0')
    expect(shown['Threshold pace used']).toBe('5:00/km, yours')
    expect(screen.queryByText(/the two loads differ/)).toBeNull()
  })

  it("says a swim's two loads differ where the CSS values do when the CSS is yours", async () => {
    backend({
      [RIDE]: paced({
        sport: 'swim',
        distance_m: 2400,
        load: 31.2,
        load_source: 'ours',
        pace_load: 31.2,
        intervals_load: 38,
        intervals_pace_load: 29,
        threshold_pace: 98.5,
        threshold_pace_source: 'ours',
      }),
    })

    renderApp(PAGE)

    expect((await numbers())['CSS used']).toBe('1:38.5/100 m, yours')
    expect(
      screen.getByText(
        'Intervals.icu worked its load from pace out with its own CSS, so the two loads differ where the two CSS values do.',
      ),
    ).toBeInTheDocument()
  })

  it("shows no threshold pace and nothing beside a run's load that is Intervals.icu's", async () => {
    backend({
      [RIDE]: paced({
        sport: 'run',
        distance_m: 12000,
        load: 55,
        load_source: 'intervals',
        intervals_load: 55,
        intervals_pace_load: 74.5,
        pace_load: null,
        threshold_pace: null,
        threshold_pace_source: null,
      }),
    })

    renderApp(PAGE)

    const shown = await numbers()
    expect(shown.Load).toBe('55.0, from Intervals.icu')
    expect(shown).not.toHaveProperty('Our load from pace')
    expect(shown).not.toHaveProperty('Threshold pace used')
    expect(screen.queryByText(/load from pace/)).toBeNull()
    expect(screen.queryByText(/the two loads differ/)).toBeNull()
  })

  it("sets a ride's load beside Intervals.icu's training load, as before", async () => {
    backend({ [RIDE]: ride({ intervals_pace_load: null }) })

    renderApp(PAGE)

    const shown = await numbers()
    expect(shown.Load).toBe('61.5 (Intervals.icu 64.0)')
    expect(shown).not.toHaveProperty('Threshold pace used')
    expect(shown).not.toHaveProperty('CSS used')
    expect(shown).not.toHaveProperty('Our load from pace')
    expect(shown['FTP used']).toBe('250 W, from Intervals.icu')
    expect(screen.queryByText(/not counted until/)).toBeNull()
  })

  /** An activity with no measured power: its load of ours, if any, from heart rate. */
  const byHeartRate = (changes: Partial<ActivityDetail>) =>
    ride({
      indoor: null,
      device: 'Garmin fenix 6',
      average_watts: null,
      normalized_watts: null,
      intervals_normalized_watts: null,
      ftp: null,
      ftp_source: null,
      duplicate_group: null,
      copies: [],
      ...changes,
    })

  const HR_NOT_COUNTED =
    'Our load from heart rate is not counted until your own LTHR and maximum heart rate hold on this day. Set them under Settings.'

  it('counts an outdoor ride’s load from heart rate on your own heart rates, with the heart rates behind it', async () => {
    backend({
      [RIDE]: byHeartRate({
        sport: 'bike',
        type: 'Ride',
        indoor: false,
        load: 72.4,
        load_source: 'ours',
        intervals_load: 71,
        hr_load: 72.4,
        load_lthr: 162,
        load_max_hr: 186,
        load_rest_hr: 48,
        hr_source: 'ours',
        hr_load_counts: true,
        intervals_hr_load: 71,
      }),
    })

    renderApp(PAGE)

    expect(await numbers()).toEqual({
      'Moving time': '1 h',
      'Start to finish': '1 h 2 min',
      Distance: '31.3 km',
      'Average heart rate': '141 bpm',
      // Counted: one row, Intervals.icu's load from heart rate beside it.
      Load: '72.4 (Intervals.icu’s load from heart rate 71.0)',
      'LTHR used': '162 bpm, yours',
      'Maximum heart rate used': '186 bpm, yours',
      'Resting heart rate used': '48 bpm, from the day’s wellness',
    })
    expect(screen.queryByText(HR_NOT_COUNTED)).toBeNull()
    expect(screen.queryByText(/the two loads differ/)).toBeNull()
  })

  it('sets nothing beside a counted load from heart rate when Intervals.icu has none', async () => {
    backend({
      [RIDE]: byHeartRate({
        sport: 'bike',
        type: 'Ride',
        indoor: false,
        load: 72.4,
        load_source: 'ours',
        intervals_load: null,
        hr_load: 72.4,
        load_lthr: 162,
        load_max_hr: 186,
        load_rest_hr: 48,
        hr_source: 'ours',
        hr_load_counts: true,
        intervals_hr_load: null,
      }),
    })

    renderApp(PAGE)

    const shown = await numbers()
    expect(shown.Load).toBe('72.4')
    expect(shown).not.toHaveProperty('Our load from heart rate')
    expect(screen.queryByText(/load from heart rate/)).toBeNull()
  })

  it('shows a Pilates session’s load from heart rate on Intervals.icu’s heart rates as not counted', async () => {
    backend({
      [RIDE]: byHeartRate({
        sport: 'other',
        type: 'Pilates',
        name: 'Pilates',
        distance_m: null,
        // What the session brings: Intervals.icu's own.
        load: 15,
        load_source: 'intervals',
        intervals_load: 15,
        hr_load: 18.6,
        load_lthr: 158,
        load_max_hr: 183,
        load_rest_hr: 51,
        hr_source: 'intervals',
        hr_load_counts: false,
        intervals_hr_load: 15,
      }),
    })

    renderApp(PAGE)

    expect(await numbers()).toEqual({
      'Moving time': '1 h',
      'Start to finish': '1 h 2 min',
      'Average heart rate': '141 bpm',
      Load: '15.0, from Intervals.icu',
      'Our load from heart rate':
        '18.6 (Intervals.icu’s load from heart rate 15.0)',
      'LTHR used': '158 bpm, from Intervals.icu',
      'Maximum heart rate used': '183 bpm, from Intervals.icu',
      'Resting heart rate used': '51 bpm, from the day’s wellness',
    })
    expect(screen.getByText(HR_NOT_COUNTED)).toBeInTheDocument()
  })

  it('shows a swim’s load from heart rate on its own heart rates, and nothing of pace', async () => {
    backend({
      [RIDE]: byHeartRate({
        sport: 'swim',
        type: 'Swim',
        distance_m: 2400,
        load: 41.3,
        load_source: 'ours',
        intervals_load: 38,
        // Intervals.icu has a load from pace too: never beside ours from heart rate.
        intervals_pace_load: 29,
        hr_load: 41.3,
        load_lthr: 150,
        load_max_hr: 172,
        load_rest_hr: 48,
        hr_source: 'ours',
        hr_load_counts: true,
        intervals_hr_load: 39.5,
      }),
    })

    renderApp(PAGE)

    const shown = await numbers()
    expect(shown.Load).toBe('41.3 (Intervals.icu’s load from heart rate 39.5)')
    expect(shown).not.toHaveProperty('Our load from heart rate')
    expect(shown['LTHR used']).toBe('150 bpm, yours')
    expect(shown['Maximum heart rate used']).toBe('172 bpm, yours')
    expect(shown).not.toHaveProperty('CSS used')
    expect(shown).not.toHaveProperty('Our load from pace')
    expect(screen.queryByText(/load from pace/)).toBeNull()
    expect(screen.queryByText(HR_NOT_COUNTED)).toBeNull()
  })

  it('leaves a ride with power as it was, with nothing of heart rate', async () => {
    backend({ [RIDE]: json(activityExample) })

    renderApp(PAGE)

    const shown = await numbers()
    expect(shown.Load).toBe('61.5 (Intervals.icu 64.0)')
    expect(shown).not.toHaveProperty('Our load from heart rate')
    expect(shown).not.toHaveProperty('LTHR used')
    expect(shown).not.toHaveProperty('Maximum heart rate used')
    expect(shown).not.toHaveProperty('Resting heart rate used')
    expect(screen.queryByText(/load from heart rate/)).toBeNull()
  })

  it('leaves a run with a load from pace as it was, with nothing of heart rate', async () => {
    backend({
      [RIDE]: paced({
        sport: 'run',
        distance_m: 12000,
        load: 79,
        load_source: 'ours',
        pace_load: 79,
        intervals_load: 55,
        intervals_pace_load: 74.5,
        threshold_pace: 300,
        threshold_pace_source: 'ours',
      }),
    })

    renderApp(PAGE)

    const shown = await numbers()
    expect(shown.Load).toBe('79.0 (Intervals.icu’s load from pace 74.5)')
    expect(shown['Threshold pace used']).toBe('5:00/km, yours')
    expect(shown).not.toHaveProperty('Our load from heart rate')
    expect(shown).not.toHaveProperty('LTHR used')
    expect(screen.queryByText(/load from heart rate/)).toBeNull()
    expect(screen.queryByText(HR_NOT_COUNTED)).toBeNull()
  })

  it('shows no normalized power that is not ours', async () => {
    // The ride still waits for its numbers: Intervals.icu's stand alone.
    backend({
      [RIDE]: ride({
        normalized_watts: null,
        load: 64,
        load_source: 'intervals',
        ftp: null,
        ftp_source: null,
      }),
    })

    renderApp(PAGE)

    const shown = await numbers()
    expect(shown).not.toHaveProperty('Normalized power')
    expect(shown.Load).toBe('64.0, from Intervals.icu')
    expect(shown).not.toHaveProperty('FTP used')
  })

  it('leaves out what was not recorded', async () => {
    backend({ [RIDE]: ride(LITTLE) })

    renderApp(PAGE)

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Untitled' }),
    ).toBeInTheDocument()
    expect(
      screen.getByText('Yoga · Tue 24 Nov 2026, 06:05'),
    ).toBeInTheDocument()
    expect(await numbers()).toEqual({ 'Start to finish': '30 min' })
    expect(
      screen.queryByRole('heading', {
        name: 'Other recordings of this workout',
      }),
    ).toBeNull()
  })

  it('says outdoors when Intervals.icu says so', async () => {
    backend({ [RIDE]: ride({ type: 'Ride', indoor: false, device: null }) })

    renderApp(PAGE)

    expect(
      await screen.findByText('Ride · Tue 24 Nov 2026, 06:05 · Outdoor'),
    ).toBeInTheDocument()
  })
})

describe("a run's pace", () => {
  const RUN_ID = activityRunExample.id
  const RUN = `GET /api/v1/activities/${RUN_ID}`
  const RUN_PAGE = `/calendar/activity/${RUN_ID}`

  it('shows a hilly run outdoors with its pace and its grade-adjusted pace, per km', async () => {
    backend({ [RUN]: json(activityRunExample), ...besideAnActivity(RUN_ID) })

    renderApp(RUN_PAGE)

    const shown = await numbers()
    expect(shown.Pace).toBe('5:00/km')
    expect(shown['Grade-adjusted pace']).toBe('4:48.5/km')
    // Read in order: distance, then the two paces, then heart rate.
    expect(Object.keys(shown).slice(2, 6)).toEqual([
      'Distance',
      'Pace',
      'Grade-adjusted pace',
      'Average heart rate',
    ])
  })

  it('shows a run indoors with its pace and no grade-adjusted pace', async () => {
    backend({
      [RUN]: json({
        ...activityRunExample,
        indoor: true,
        grade_adjusted_pace: null,
      }),
      ...besideAnActivity(RUN_ID),
    })

    renderApp(RUN_PAGE)

    const shown = await numbers()
    expect(shown.Pace).toBe('5:00/km')
    expect(shown).not.toHaveProperty('Grade-adjusted pace')
  })

  it('shows no pace on a ride, where the server gives none', async () => {
    backend({ [RIDE]: json(activityExample) })

    renderApp(PAGE)

    const shown = await numbers()
    expect(shown).not.toHaveProperty('Pace')
    expect(shown).not.toHaveProperty('Grade-adjusted pace')
  })
})

describe('the other recordings of a workout', () => {
  it('names them, says which is counted, and leads to each', async () => {
    backend({ [RIDE]: json(activityExample) })

    renderApp(PAGE)

    const others = await screen.findByRole('region', {
      name: 'Other recordings of this workout',
    })
    const [copy, ...rest] = within(others).getAllByRole('listitem')
    expect(rest).toEqual([])
    expect(copy).toHaveTextContent(
      'Indoor Cycling Ride · 06:04 · Garmin fenix 6 · Not counted',
    )
    expect(
      within(others).getByRole('link', { name: 'Indoor Cycling' }),
    ).toHaveAttribute(
      'href',
      '/calendar/activity/019ab2c0-0000-7000-8000-000000000003',
    )
    // This one counts: nothing says otherwise.
    expect(screen.queryByRole('note')).toBeNull()
  })

  it('says on a copy that it is not counted, and which recording is', async () => {
    backend({
      [RIDE]: ride({
        name: 'Indoor Cycling',
        counts: false,
        copies: [
          {
            id: '019ab2c0-0000-7000-8000-000000000009',
            start_time: '2026-11-24T09:05:12Z',
            type: 'VirtualRide',
            name: 'Sweet spot on the trainer',
            device: 'Zwift',
            counts: true,
          },
        ],
      }),
    })

    renderApp(PAGE)

    expect(await screen.findByRole('note')).toHaveTextContent(
      'Not counted: another recording of this workout is.',
    )
    const others = screen.getByRole('region', {
      name: 'Other recordings of this workout',
    })
    expect(within(others).getByRole('listitem')).toHaveTextContent(
      'Sweet spot on the trainer Virtual ride · 06:05 · Zwift · Counted',
    )
  })

  it('opens the page of another recording when its name is followed', async () => {
    const user = userEvent.setup()
    backend({
      [RIDE]: json(activityExample),
      'GET /api/v1/activities/019ab2c0-0000-7000-8000-000000000003': ride({
        id: '019ab2c0-0000-7000-8000-000000000003',
        name: 'Indoor Cycling',
        counts: false,
        copies: [],
      }),
      ...besideAnActivity('019ab2c0-0000-7000-8000-000000000003'),
    })
    renderApp(PAGE)

    await user.click(
      await screen.findByRole('link', { name: 'Indoor Cycling' }),
    )

    expect(
      await screen.findByRole('heading', { level: 1, name: 'Indoor Cycling' }),
    ).toBeInTheDocument()
  })
})

describe('the ways out of the page of an activity', () => {
  it('leads back to the calendar at the day of the activity', async () => {
    backend({ [RIDE]: json(activityExample) })

    renderApp(PAGE)

    await screen.findByRole('heading', {
      level: 1,
      name: 'Sweet spot on the trainer',
    })
    expect(
      screen.getByRole('link', { name: 'Back to the calendar' }),
    ).toHaveAttribute('href', '/calendar?day=2026-11-24')
  })

  it('leads to the same activity at Intervals.icu', async () => {
    backend({ [RIDE]: json(activityExample) })

    renderApp(PAGE)

    expect(
      await screen.findByRole('link', { name: 'Open at Intervals.icu' }),
    ).toHaveAttribute('href', 'https://intervals.icu/activities/i9100002')
  })

  it('leads nowhere at Intervals.icu from an upload, which it has not', async () => {
    backend({
      [`GET /api/v1/activities/${activityFileExample.id}`]:
        json(activityFileExample),
      ...besideAnActivity(activityFileExample.id),
    })

    renderApp(`/calendar/activity/${activityFileExample.id}`)

    await numbers()
    expect(
      screen.queryByRole('link', { name: 'Open at Intervals.icu' }),
    ).toBeNull()
  })

  it('keeps the Calendar marked in the navigation', async () => {
    backend({ [RIDE]: json(activityExample) })

    renderApp(PAGE)

    const navigation = await screen.findByRole('navigation', {
      name: 'Screens',
    })
    expect(
      within(navigation).getByRole('link', { name: 'Calendar' }),
    ).toHaveAttribute('aria-current', 'page')
  })
})

describe('when the page of an activity cannot be shown', () => {
  it('says that there is no such activity, and still leads back', async () => {
    backend({
      [RIDE]: () =>
        Response.json(
          { detail: 'No such activity. It may be gone from Intervals.icu' },
          { status: 404 },
        ),
    })

    renderApp(PAGE)

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'No such activity. It may be gone from Intervals.icu.',
    )
    expect(
      screen.getByRole('link', { name: 'Back to the calendar' }),
    ).toHaveAttribute('href', '/calendar')
  })

  it('says so when the server fails, and asks again on request', async () => {
    const user = userEvent.setup()
    let failing = true
    backend({
      [HEALTH]: json({ status: 'ok' }),
      [RIDE]: () =>
        failing
          ? Response.json({ detail: 'Internal Server Error' }, { status: 500 })
          : Response.json(activityExample),
    })
    renderApp(PAGE)

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )

    failing = false
    await user.click(screen.getByRole('button', { name: 'Try again' }))

    expect(
      await screen.findByRole('heading', {
        level: 1,
        name: 'Sweet spot on the trainer',
      }),
    ).toBeInTheDocument()
  })
})

describe('saying which recording counts', () => {
  const SAY = `POST /api/v1/activities/${ID}/dedup`

  /** The watch's recording of the example's ride: the copy the rules set aside. */
  const COPY: Partial<ActivityDetail> = {
    name: 'Indoor Cycling',
    type: 'Ride',
    counts: false,
    choice: null,
    copies: [
      {
        id: '019ab2c0-0000-7000-8000-000000000009',
        start_time: '2026-11-24T09:05:12Z',
        type: 'VirtualRide',
        name: 'Sweet spot on the trainer',
        device: 'Zwift',
        counts: true,
      },
    ],
  }

  async function choices() {
    return screen.findByRole('region', { name: 'Which recording counts' })
  }

  const buttons = (region: HTMLElement) =>
    within(region)
      .getAllByRole('button')
      .map((button) => button.textContent)

  it('offers nothing on a recording that counts by the rules', async () => {
    backend({ [RIDE]: json(activityExample) })

    renderApp(PAGE)

    await screen.findByRole('group', { name: 'Numbers' })
    expect(
      screen.queryByRole('region', { name: 'Which recording counts' }),
    ).toBeNull()
  })

  it('offers to count a copy that is set aside, or to call it no copy', async () => {
    backend({ [RIDE]: ride(COPY) })

    renderApp(PAGE)

    const region = await choices()
    expect(region).toHaveTextContent(
      'The rules count another recording of this workout. You can overrule them.',
    )
    expect(buttons(region)).toEqual([
      'Count this one instead',
      'It is not a copy',
    ])
  })

  it('sends the choice, and shows the recording as the server then gives it', async () => {
    const user = userEvent.setup()
    const calls = backend({
      [RIDE]: ride(COPY),
      [SAY]: ride({
        ...COPY,
        counts: true,
        choice: 'counts',
        copies: [{ ...COPY.copies![0]!, counts: false }],
      }),
    })
    renderApp(PAGE)

    await user.click(
      within(await choices()).getByRole('button', {
        name: 'Count this one instead',
      }),
    )

    const region = await choices()
    expect(
      await within(region).findByText(
        'You chose this recording as the one that counts.',
      ),
    ).toBeInTheDocument()
    expect(buttons(region)).toEqual(['Let the rules decide'])
    expect(screen.queryByRole('note')).toBeNull()
    expect(calls).toContainEqual({
      method: 'POST',
      path: `/api/v1/activities/${ID}/dedup`,
      body: { choice: 'counts' },
    })
  })

  it('says that a recording is no copy, and then shows it on its own', async () => {
    const user = userEvent.setup()
    const calls = backend({
      [RIDE]: ride(COPY),
      [SAY]: ride({
        ...COPY,
        counts: true,
        choice: 'alone',
        duplicate_group: null,
        copies: [],
      }),
    })
    renderApp(PAGE)

    await user.click(
      within(await choices()).getByRole('button', { name: 'It is not a copy' }),
    )

    const region = await choices()
    expect(
      await within(region).findByText(
        'You said this recording is no copy of anything, so it counts on its own.',
      ),
    ).toBeInTheDocument()
    expect(buttons(region)).toEqual(['Let the rules decide'])
    expect(
      screen.queryByRole('region', {
        name: 'Other recordings of this workout',
      }),
    ).toBeNull()
    expect(calls).toContainEqual({
      method: 'POST',
      path: `/api/v1/activities/${ID}/dedup`,
      body: { choice: 'alone' },
    })
  })

  it('takes a choice back', async () => {
    const user = userEvent.setup()
    const calls = backend({
      [RIDE]: ride({ ...COPY, counts: true, choice: 'counts' }),
      [SAY]: ride(COPY),
    })
    renderApp(PAGE)

    await user.click(
      within(await choices()).getByRole('button', {
        name: 'Let the rules decide',
      }),
    )

    expect(await screen.findByRole('note')).toHaveTextContent('Not counted')
    expect(buttons(await choices())).toEqual([
      'Count this one instead',
      'It is not a copy',
    ])
    expect(calls).toContainEqual({
      method: 'POST',
      path: `/api/v1/activities/${ID}/dedup`,
      body: { choice: 'rules' },
    })
  })

  it('says so on a recording that was chosen before another one was', async () => {
    backend({ [RIDE]: ride({ ...COPY, choice: 'counts' }) })

    renderApp(PAGE)

    const region = await choices()
    expect(region).toHaveTextContent(
      'You chose this recording, and after it another one, which counts.',
    )
    expect(buttons(region)).toEqual([
      'Count this one instead',
      'It is not a copy',
      'Let the rules decide',
    ])
  })

  it('says so when a sync is running, and takes the choice afterwards', async () => {
    const user = userEvent.setup()
    let syncing = true
    backend({
      [RIDE]: ride(COPY),
      [SAY]: () =>
        syncing
          ? Response.json(
              { detail: 'A sync is already running' },
              { status: 409 },
            )
          : Response.json({
              ...activityExample,
              ...COPY,
              counts: true,
              choice: 'counts',
            }),
    })
    renderApp(PAGE)
    const count = () =>
      within(
        screen.getByRole('region', { name: 'Which recording counts' }),
      ).getByRole('button', { name: 'Count this one instead' })
    await choices()

    await user.click(count())

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'A sync is already running.',
    )
    expect(count()).toBeEnabled()

    syncing = false
    await user.click(count())

    expect(
      await screen.findByText(
        'You chose this recording as the one that counts.',
      ),
    ).toBeInTheDocument()
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('has the Calendar ask for its activities again after a choice', async () => {
    const user = userEvent.setup()
    itIs('2026-11-26')
    const month = '/api/v1/calendar?from=2026-11-01&to=2026-11-30'
    const calls = backend({
      [`GET ${month}`]: json(calendarExample),
      [RIDE]: ride(COPY),
      [SAY]: ride({ ...COPY, counts: true, choice: 'counts' }),
    })
    const asked = () => calls.filter((call) => call.path === month).length
    renderApp('/calendar')
    await user.click(
      await screen.findByRole('link', { name: 'Sweet spot on the trainer' }),
    )
    expect(asked()).toBe(1)

    await user.click(
      within(await choices()).getByRole('button', {
        name: 'Count this one instead',
      }),
    )
    await screen.findByText('You chose this recording as the one that counts.')
    await user.click(screen.getByRole('link', { name: 'Back to the calendar' }))

    await screen.findByRole('table', { name: 'November 2026' })
    // Within a minute it would have kept what it had, had nothing been chosen.
    expect(asked()).toBe(2)
  })

  it('has Settings ask what the rides show again after a choice', async () => {
    const user = userEvent.setup()
    itIs('2026-11-26')
    const proposals = '/api/v1/athlete/threshold-proposals'
    const calls = backend({
      'GET /api/v1/sync/status': json(syncStatusExample),
      'GET /api/v1/intervals/connection': json(intervalsConnectionExample),
      'GET /api/v1/athlete': json(profileExample),
      'GET /api/v1/athlete/thresholds': json(thresholdsExample),
      ...noSeriesRoutes,
      [`GET ${proposals}`]: json(thresholdProposalsExample),
      'GET /api/v1/goals': json(goalsExample),
      'GET /api/v1/availability': json(availabilityExample),
      'GET /api/v1/availability/overrides': json(availabilityOverridesExample),
      'GET /api/v1/preferences': json(preferencesExample),
      'GET /api/v1/methodologies': json(methodologiesExample),
      'GET /api/v1/coach': json(coachExample),
      'GET /api/v1/plan': json(planExample),
      'GET /api/v1/calendar?from=2026-11-01&to=2026-11-30':
        json(calendarExample),
      [RIDE]: ride(COPY),
      [SAY]: ride({ ...COPY, counts: true, choice: 'counts' }),
    })
    const asked = () => calls.filter((call) => call.path === proposals).length
    const shown = async () =>
      within(
        await screen.findByRole('group', { name: 'What your rides show' }),
      ).findByText(/^Best 20 minutes/)
    renderApp('/settings')
    const navigation = await screen.findByRole('navigation', {
      name: 'Screens',
    })
    await shown()
    expect(asked()).toBe(1)

    await user.click(within(navigation).getByRole('link', { name: 'Calendar' }))
    await user.click(
      await screen.findByRole('link', { name: 'Sweet spot on the trainer' }),
    )
    await user.click(
      within(await choices()).getByRole('button', {
        name: 'Count this one instead',
      }),
    )
    await screen.findByText('You chose this recording as the one that counts.')
    await user.click(within(navigation).getByRole('link', { name: 'Settings' }))

    await shown()
    // Within a minute it would have kept what it had, had nothing been chosen.
    await waitFor(() => expect(asked()).toBe(2))
  })
})

describe('what a check flagged in the recording', () => {
  const flaggedList = async () =>
    within(
      await screen.findByRole('region', { name: 'Flagged in the recording' }),
    )
      .getAllByRole('listitem')
      .map((item) => item.textContent)

  it('names each stretch, from when to when, and what it was left out of', async () => {
    backend({
      [RIDE]: ride({
        flags: [
          {
            kind: 'hr_dropout',
            start_seconds: 615,
            end_seconds: 662,
            left_out_of: [],
          },
          {
            kind: 'gap',
            start_seconds: 1204,
            end_seconds: 1291,
            left_out_of: [],
          },
          {
            kind: 'power_spike',
            start_seconds: 1867,
            end_seconds: 1867,
            left_out_of: ['power_curve'],
          },
        ],
      }),
    })

    renderApp(PAGE)

    expect(await flaggedList()).toEqual([
      'No heart rate was read from 0:10:15 to 0:11:02. Only marked: no number of ours depends on it yet.',
      'Nothing was recorded from 0:20:04 to 0:21:31, while the distance went on. Only marked: no number of ours depends on it yet.',
      'Power too high to be real at 0:31:07. Left out of the power curve, where it counts as no power.',
    ])
    expect(
      screen.getByText(/Times are counted from the start of the recording\./),
    ).toBeInTheDocument()
  })

  it('writes a stretch of over an hour into the recording with its hours', async () => {
    backend({
      [RIDE]: ride({
        flags: [
          {
            kind: 'power_spike',
            start_seconds: 3725,
            end_seconds: 3731,
            left_out_of: ['power_curve'],
          },
        ],
      }),
    })

    renderApp(PAGE)

    expect(await flaggedList()).toEqual([
      'Power too high to be real from 1:02:05 to 1:02:11. Left out of the power curve, where it counts as no power.',
    ])
  })

  it('says nothing of flags on a recording with none', async () => {
    backend({ [RIDE]: json(activityExample) })

    renderApp(PAGE)

    await numbers()
    expect(
      screen.queryByRole('region', { name: 'Flagged in the recording' }),
    ).toBeNull()
  })
})
