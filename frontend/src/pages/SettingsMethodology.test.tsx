import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, describe, expect, it, vi } from 'vitest'
import type {
  Methodologies,
  MethodologyDetail,
  MethodologyPhase,
  MethodologyTemplate,
} from '../api/types'
import { timing } from '../api/wake'
import { loggedIn, stubBackend, type RecordedCall } from '../test/backend'
import { noSeriesRoutes } from '../test/benchmarks'
import {
  intervalsConnectionExample,
  availabilityExample,
  availabilityOverridesExample,
  coachExample,
  goalsExample,
  methodologiesExample,
  methodologyExample,
  planExample,
  preferencesExample,
  profileExample,
  syncStatusExample,
  thresholdProposalsExample,
  thresholdsExample,
} from '../test/examples'
import { renderApp } from '../test/render'
import { onAPhone } from '../test/viewport'

/** The Methodology section of the Settings screen (spec 3.4, 4.4 and 9). Every methodology is made up. */

const ME = 'GET /api/v1/auth/me'
const STATUS = 'GET /api/v1/sync/status'
const PROFILE = 'GET /api/v1/athlete'
const THRESHOLDS = 'GET /api/v1/athlete/thresholds'
const PROPOSALS = 'GET /api/v1/athlete/threshold-proposals'
const GOALS = 'GET /api/v1/goals'
const AVAILABILITY = 'GET /api/v1/availability'
const OVERRIDES = 'GET /api/v1/availability/overrides'
const PREFERENCES = 'GET /api/v1/preferences'
const METHODOLOGIES = 'GET /api/v1/methodologies'
const DETAIL_PATH = '/api/v1/methodologies/made_up_polarized'
const DETAIL = `GET ${DETAIL_PATH}`
const CHOOSE = 'PUT /api/v1/methodologies/chosen'
const HEALTH = 'GET /health'

const json = (body: unknown) => () => Response.json(body)
const refused = (status: number, detail: string) => () =>
  Response.json({ detail }, { status })

/** The example with some of its fields changed. */
const methodologies = (changes: Partial<Methodologies>): Methodologies => ({
  ...methodologiesExample,
  ...changes,
})

const detail = (changes: Partial<MethodologyDetail>): MethodologyDetail => ({
  ...methodologyExample,
  ...changes,
})

const POLARIZED = 'Made-up polarized'
const THRESHOLD = 'Made-up threshold'
const POLARIZED_SUMMARY =
  'An invented methodology: mostly easy training and a little hard training.'
const THRESHOLD_SUMMARY =
  'Another invented methodology, with more riding near threshold.'

/** A logged-in backend that answers what the Settings screen asks. */
function backend(routes: Record<string, () => Response | Promise<Response>>) {
  return stubBackend({
    [ME]: loggedIn,
    [STATUS]: json(syncStatusExample),
    'GET /api/v1/intervals/connection': json(intervalsConnectionExample),
    [PROFILE]: json(profileExample),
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

/** Open Settings and wait for the methodologies to be read. */
async function open(routes = {}) {
  const calls = backend(routes)
  renderApp('/settings')
  const section = await screen.findByRole('region', { name: 'Methodology' })
  await waitFor(() =>
    expect(within(section).queryByText('Loading…')).toBeNull(),
  )
  return { section, calls }
}

const writes = (calls: RecordedCall[]) =>
  calls
    .filter((call) => call.method !== 'GET')
    .map(({ method, path, body }) => ({ method, path, body }))

const asked = (calls: RecordedCall[], path: string) =>
  calls.filter((call) => call.method === 'GET' && call.path === path)

/** The cells of a table, row by row, headers included. */
const cells = (table: HTMLElement) =>
  within(table)
    .getAllByRole('row')
    .map((row) =>
      Array.from(row.querySelectorAll('th, td')).map(
        (cell) => cell.textContent,
      ),
    )

/** The disclosure of what the chosen methodology holds. */
const disclosure = (section: HTMLElement, name = POLARIZED) => {
  const summary = within(section).getByText(`What ${name} holds`)
  const details = summary.closest('details')
  if (details === null) throw new Error('The summary is not in a disclosure')
  return { summary, details }
}

const defaultTiming = { ...timing }

afterEach(() => {
  Object.assign(timing, defaultTiming)
})

describe('the methodology', () => {
  it('says what it is, and what reads it', async () => {
    const { section } = await open()

    expect(
      within(section).getByText(
        'One methodology for the plan, chosen from those installed.',
      ),
    ).toBeInTheDocument()
    expect(
      within(section).getByText(
        'The plan generated on Planning reads the methodology.',
      ),
    ).toBeInTheDocument()
    expect(within(section).queryByText(/^Nothing reads/)).toBeNull()
  })

  it('comes after the preferences, before the coach', async () => {
    await open()

    const names = screen
      .getAllByRole('region')
      .map((region) => region.getAttribute('aria-labelledby'))
      .map((id) => document.getElementById(id ?? '')?.textContent)
    expect(names).toEqual([
      // What a week still needs stands above the sections.
      'Before a week can be generated',
      'Intervals.icu',
      'Files',
      'Profile',
      'Thresholds',
      'Goal',
      'Availability',
      'Preferences',
      'Methodology',
      'Coach',
      'Destinations',
    ])
  })

  it('shows the one chosen, by its name and summary, and a way to change it', async () => {
    const { section, calls } = await open()

    expect(within(section).getByText(POLARIZED)).toBeInTheDocument()
    expect(within(section).getByText(POLARIZED_SUMMARY)).toBeInTheDocument()
    expect(within(section).queryByText(THRESHOLD)).toBeNull()
    expect(
      within(section).getByRole('button', { name: 'Change the methodology' }),
    ).toBeEnabled()
    expect(disclosure(section).details).not.toHaveAttribute('open')
    expect(asked(calls, DETAIL_PATH)).toEqual([])
  })

  it('says when none is chosen yet, and offers to choose one', async () => {
    const { section } = await open({
      [METHODOLOGIES]: json(methodologies({ chosen: null })),
    })

    expect(within(section).getByText('None chosen yet.')).toBeInTheDocument()
    expect(within(section).queryByText(POLARIZED)).toBeNull()
    expect(
      within(section).getByRole('button', { name: 'Choose a methodology' }),
    ).toBeEnabled()
    expect(within(section).queryByText(/^What .* holds$/)).toBeNull()
  })

  it('says when the one chosen before is no longer installed, and offers to choose another', async () => {
    const { section } = await open({
      [METHODOLOGIES]: json(
        methodologies({ chosen: null, gone: 'made_up_retired' }),
      ),
    })

    expect(
      within(section).getByText(
        'The methodology chosen before, made_up_retired, is no longer installed. Choose another one.',
      ),
    ).toBeInTheDocument()
    expect(within(section).queryByText('None chosen yet.')).toBeNull()
    expect(
      within(section).getByRole('button', { name: 'Choose a methodology' }),
    ).toBeEnabled()
    expect(within(section).queryByText(/^What .* holds$/)).toBeNull()
  })

  it('before anything has come in says to import the history first, and offers nothing', async () => {
    const { section } = await open({
      [METHODOLOGIES]: json(
        methodologies({ athlete: false, chosen: null, gone: null }),
      ),
    })

    expect(
      within(section).getByText(
        'Import the history first, under Intervals.icu above: the methodology belongs to an athlete, and there is none before anything has come in.',
      ),
    ).toBeInTheDocument()
    expect(within(section).queryAllByRole('button')).toEqual([])
    expect(within(section).queryByText('None chosen yet.')).toBeNull()
  })

  it('says so when it cannot be read, asks again on Try again, and the other sections stand', async () => {
    const user = userEvent.setup()
    let failing = true
    backend({
      [METHODOLOGIES]: () =>
        failing
          ? Response.json({ detail: 'Internal Server Error' }, { status: 500 })
          : Response.json(methodologiesExample),
      [HEALTH]: json({ status: 'ok' }),
    })
    renderApp('/settings')

    const section = await screen.findByRole('region', { name: 'Methodology' })
    expect(await within(section).findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
    const preferences = screen.getByRole('region', { name: 'Preferences' })
    expect(
      await within(preferences).findByRole('group', {
        name: 'Your preferences',
      }),
    ).toBeInTheDocument()

    failing = false
    await user.click(within(section).getByRole('button', { name: 'Try again' }))

    expect(await within(section).findByText(POLARIZED)).toBeInTheDocument()
    expect(within(section).queryByRole('alert')).toBeNull()
  })

  it('waits for a sleeping server, then shows the methodology', async () => {
    timing.pollMs = 5
    let up = false
    const calls = backend({
      [METHODOLOGIES]: () => {
        if (!up) throw new TypeError('Failed to fetch')
        return Response.json(methodologiesExample)
      },
      [HEALTH]: () => {
        up = true
        return Response.json({ status: 'ok' })
      },
    })
    renderApp('/settings')

    const section = await screen.findByRole('region', { name: 'Methodology' })
    expect(await within(section).findByText(POLARIZED)).toBeInTheDocument()
    expect(asked(calls, '/api/v1/methodologies')).toHaveLength(2)
  })
})

describe('the way to the methodology', () => {
  it('is linked under the title, before the coach and the destinations', async () => {
    backend({})
    renderApp('/settings')

    const links = within(
      await screen.findByRole('navigation', { name: 'On this page' }),
    ).getAllByRole('link')
    const link = links[links.length - 3]!
    expect(links[links.length - 2]).toHaveTextContent('Coach')
    expect(links[links.length - 1]).toHaveTextContent('Destinations')
    expect(link).toHaveTextContent('Methodology')
    expect(link).toHaveAttribute('href', '#methodology')
    expect(document.getElementById('methodology')).toBe(
      screen.getByRole('region', { name: 'Methodology' }),
    )
  })

  it('brings the methodology into view from its address, the heading taking focus', async () => {
    const scrolled = vi.fn()
    Element.prototype.scrollIntoView = scrolled
    try {
      backend({})
      renderApp('/settings#methodology')

      const section = await screen.findByRole('region', {
        name: 'Methodology',
      })
      await within(section).findByText(POLARIZED)
      await waitFor(() => expect(scrolled).toHaveBeenCalled())
      expect(scrolled.mock.contexts).toEqual([section])
      expect(
        within(section).getByRole('heading', { level: 2, name: 'Methodology' }),
      ).toHaveFocus()
    } finally {
      // jsdom has none of its own.
      delete (Element.prototype as Partial<Element>).scrollIntoView
    }
  })
})

describe('choosing the methodology', () => {
  async function startChoosing(routes = {}, button = 'Change the methodology') {
    const user = userEvent.setup()
    const opened = await open(routes)
    await user.click(
      within(opened.section).getByRole('button', { name: button }),
    )
    const form = within(
      within(opened.section).getByRole('form', {
        name: 'Choose the methodology',
      }),
    )
    return { ...opened, user, form }
  }

  it('opens a form with one radio for each installed methodology, its summary as its description, starting from the one chosen', async () => {
    const { section, form } = await startChoosing()

    const group = form.getByRole('group', { name: 'Methodologies installed' })
    const radios = within(group).getAllByRole('radio')
    expect(radios.map((radio) => radio.getAttribute('value'))).toEqual([
      'made_up_polarized',
      'made_up_threshold',
    ])
    const polarized = form.getByRole('radio', { name: POLARIZED })
    const threshold = form.getByRole('radio', { name: THRESHOLD })
    expect(polarized).toHaveAccessibleDescription(POLARIZED_SUMMARY)
    expect(threshold).toHaveAccessibleDescription(THRESHOLD_SUMMARY)
    expect(polarized).toBeChecked()
    expect(polarized).toHaveFocus()
    expect(threshold).not.toBeChecked()
    expect(form.getByRole('button', { name: 'Save' })).toBeEnabled()
    expect(form.getByRole('button', { name: 'Cancel' })).toBeEnabled()
    expect(
      within(section).queryByRole('button', { name: 'Change the methodology' }),
    ).toBeNull()
  })

  it('holds Save while nothing is picked, when none is chosen yet', async () => {
    const { user, form, calls } = await startChoosing(
      { [METHODOLOGIES]: json(methodologies({ chosen: null })) },
      'Choose a methodology',
    )

    expect(form.getByRole('radio', { name: POLARIZED })).not.toBeChecked()
    expect(form.getByRole('radio', { name: THRESHOLD })).not.toBeChecked()
    expect(form.getByRole('button', { name: 'Save' })).toBeDisabled()

    await user.click(form.getByRole('radio', { name: THRESHOLD }))

    expect(form.getByRole('button', { name: 'Save' })).toBeEnabled()
    expect(writes(calls)).toEqual([])
  })

  it('says it is saved right after the button that opens the form, before what the methodology holds, the line in the page throughout', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [CHOOSE]: json(methodologiesExample),
      [DETAIL]: json(methodologyExample),
    })
    const name = 'Change the methodology'
    const status = within(section).getByRole('status')
    const follows = (first: Node, second: Node) =>
      Boolean(
        first.compareDocumentPosition(second) &
        Node.DOCUMENT_POSITION_FOLLOWING,
      )
    expect(follows(within(section).getByRole('button', { name }), status)).toBe(
      true,
    )
    expect(follows(status, disclosure(section).details)).toBe(true)

    await user.click(disclosure(section).summary)
    await within(disclosure(section).details).findByRole('table', {
      name: 'Shares of the week',
    })
    await user.click(within(section).getByRole('button', { name }))
    expect(within(section).getByRole('status')).toBe(status)
    await user.click(
      within(
        within(section).getByRole('form', { name: 'Choose the methodology' }),
      ).getByRole('button', { name: 'Save' }),
    )

    expect(await within(section).findByText('Saved.')).toBe(status)
    const button = within(section).getByRole('button', { name })
    expect(button.nextElementSibling).toBe(status)
    expect(follows(status, disclosure(section).details)).toBe(true)
  })

  it('sends the id picked, then shows the answer without asking again and says it is saved', async () => {
    const { section, calls, user, form } = await startChoosing({
      [CHOOSE]: json(methodologies({ chosen: 'made_up_threshold' })),
    })

    await user.click(form.getByRole('radio', { name: THRESHOLD }))
    expect(writes(calls)).toEqual([])
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await within(section).findByText('Saved.')).toBeInTheDocument()
    expect(within(section).queryByRole('form')).toBeNull()
    expect(within(section).getByText(THRESHOLD)).toBeInTheDocument()
    expect(within(section).getByText(THRESHOLD_SUMMARY)).toBeInTheDocument()
    expect(within(section).queryByText(POLARIZED)).toBeNull()
    expect(disclosure(section, THRESHOLD).details).toBeInTheDocument()
    expect(writes(calls)).toEqual([
      {
        method: 'PUT',
        path: '/api/v1/methodologies/chosen',
        body: { id: 'made_up_threshold' },
      },
    ])
    expect(asked(calls, '/api/v1/methodologies')).toHaveLength(1)
  })

  it('shows the server’s sentence when the methodology is not installed, keeping what was picked', async () => {
    const { section, user, form } = await startChoosing({
      [CHOOSE]: refused(404, 'That methodology is not installed'),
    })

    await user.click(form.getByRole('radio', { name: THRESHOLD }))
    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await form.findByRole('alert')).toHaveTextContent(
      /^That methodology is not installed\.$/,
    )
    expect(form.getByRole('radio', { name: THRESHOLD })).toBeChecked()
    expect(within(section).queryByText('Saved.')).toBeNull()
  })

  it('shows a refusal for want of an athlete in the server’s sentence', async () => {
    const { section, user, form } = await startChoosing({
      [CHOOSE]: refused(
        409,
        'There is no athlete yet. Sync with Intervals.icu first',
      ),
    })

    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await form.findByRole('alert')).toHaveTextContent(
      /^There is no athlete yet\. Sync with Intervals\.icu first\.$/,
    )
    expect(within(section).queryByText('Saved.')).toBeNull()
  })

  it('sends nothing on Cancel, and starts again from what is stored', async () => {
    const { section, calls, user, form } = await startChoosing()

    await user.click(form.getByRole('radio', { name: THRESHOLD }))
    await user.click(form.getByRole('button', { name: 'Cancel' }))

    expect(within(section).queryByRole('form')).toBeNull()
    expect(writes(calls)).toEqual([])
    expect(within(section).getByText(POLARIZED)).toBeInTheDocument()
    await user.click(
      within(section).getByRole('button', { name: 'Change the methodology' }),
    )
    const again = within(
      within(section).getByRole('form', { name: 'Choose the methodology' }),
    )
    expect(again.getByRole('radio', { name: POLARIZED })).toBeChecked()
    expect(again.getByRole('radio', { name: THRESHOLD })).not.toBeChecked()
  })

  it('waits for a sleeping server, then saves', async () => {
    timing.pollMs = 5
    let up = false
    const { section, calls, user, form } = await startChoosing({
      [CHOOSE]: () => {
        if (!up) throw new TypeError('Failed to fetch')
        return Response.json(methodologiesExample)
      },
      [HEALTH]: () => {
        up = true
        return Response.json({ status: 'ok' })
      },
    })

    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await within(section).findByText('Saved.')).toBeInTheDocument()
    // The same choice twice writes nothing.
    expect(writes(calls)).toHaveLength(2)
  })
})

describe('where the focus goes when the form of the methodology closes', () => {
  it('goes back to the button that opens it once it is saved', async () => {
    const user = userEvent.setup()
    const { section } = await open({
      [METHODOLOGIES]: json(methodologies({ chosen: null })),
      [CHOOSE]: json(methodologiesExample),
    })
    await user.click(
      within(section).getByRole('button', { name: 'Choose a methodology' }),
    )
    const form = within(
      within(section).getByRole('form', { name: 'Choose the methodology' }),
    )
    await user.click(form.getByRole('radio', { name: POLARIZED }))

    await user.click(form.getByRole('button', { name: 'Save' }))

    expect(await within(section).findByText('Saved.')).toBeInTheDocument()
    // Now that one is chosen, the button says so.
    await waitFor(() =>
      expect(
        within(section).getByRole('button', {
          name: 'Change the methodology',
        }),
      ).toHaveFocus(),
    )
  })

  it('goes back to the button that opens it on Cancel', async () => {
    const user = userEvent.setup()
    const { section } = await open()
    const name = 'Change the methodology'
    await user.click(within(section).getByRole('button', { name }))

    await user.click(
      within(
        within(section).getByRole('form', { name: 'Choose the methodology' }),
      ).getByRole('button', { name: 'Cancel' }),
    )

    expect(within(section).getByRole('button', { name })).toHaveFocus()
  })
})

describe('what the chosen methodology holds', () => {
  async function openDisclosure(routes = {}) {
    const user = userEvent.setup()
    const opened = await open({ [DETAIL]: json(methodologyExample), ...routes })
    const { summary, details } = disclosure(opened.section)
    await user.click(summary)
    const inside = within(details)
    await waitFor(() => expect(inside.queryByText('Loading…')).toBeNull())
    return { ...opened, user, details, inside }
  }

  it('is asked for only once opened, and only once', async () => {
    const user = userEvent.setup()
    const { section, calls } = await open({
      [DETAIL]: json(methodologyExample),
    })
    const { summary, details } = disclosure(section)
    expect(asked(calls, DETAIL_PATH)).toEqual([])

    await user.click(summary)

    expect(details).toHaveAttribute('open')
    expect(
      await within(details).findByRole('table', { name: 'Shares of the week' }),
    ).toBeInTheDocument()
    await user.click(summary)
    await user.click(summary)
    expect(asked(calls, DETAIL_PATH)).toHaveLength(1)
  })

  it('shows the shares of the week, the rule of a short week, the key sessions a week and each long session’s most', async () => {
    const { inside } = await openDisclosure()

    expect(
      cells(inside.getByRole('table', { name: 'Shares of the week' })),
    ).toEqual([
      ['Zone', 'Aim', 'Least', 'Most'],
      ['Low', '85%', '75%', '95%'],
      ['Moderate', '5%', '0%', '10%'],
      ['High', '10%', '5%', '20%'],
    ])
    expect(
      inside.getByText(
        'In a week planned under 3 h, each share may miss by up to 20 min.',
      ),
    ).toBeInTheDocument()
    expect(
      inside.getAllByText('Key sessions: 1 to 2 a week.').length,
    ).toBeGreaterThan(0)
    expect(
      inside.getByText('The long ride: at most 35% of the week.'),
    ).toBeInTheDocument()
    expect(
      inside.getByText('The long run: at most 25% of the week.'),
    ).toBeInTheDocument()
  })

  it('says the key sessions a week as one number when the least and the most are the same', async () => {
    const { inside } = await openDisclosure({
      [DETAIL]: json(
        detail({
          key_sessions: {
            per_week_min: 2,
            per_week_max: 2,
            per_sport_max: [{ sport: 'bike', max: 2 }],
            double_days: null,
          },
          phases: [],
        }),
      ),
    })

    expect(inside.getByText('Key sessions: 2 a week.')).toBeInTheDocument()
  })

  it('says a file’s double threshold days in the server’s sentence, on the week and on each phase, and nothing of them for a file without', async () => {
    const block = {
      per_week_max: 2,
      hours_between_min: 6,
      sentence:
        "Double threshold days: two threshold sessions on one day, on the weekdays the athlete names, in build weeks only, each at its template's first level, the second starting at least 6 hours after the first ends; at most 2 double days a week.",
    }
    const { inside } = await openDisclosure({
      [DETAIL]: json(
        detail({
          key_sessions: {
            ...methodologyExample.key_sessions,
            double_days: block,
          },
          phases: methodologyExample.phases.map((one) => ({
            ...one,
            double_days: block,
          })),
        }),
      ),
    })

    const week = inside.getByRole('group', { name: 'The week' })
    expect(within(week).getByText(block.sentence)).toBeInTheDocument()
    const phases = inside.getByRole('group', { name: 'Phases' })
    for (const name of ['Base', 'Build', 'Taper']) {
      expect(
        within(within(phases).getByRole('group', { name })).getByText(
          block.sentence,
        ),
      ).toBeInTheDocument()
    }
  })

  it('says nothing of double threshold days for a file without them', async () => {
    const { inside } = await openDisclosure()

    expect(inside.queryByText(/double threshold/i)).toBeNull()
  })

  it('lists the templates by name with their sport and description, key sessions apart from easy ones', async () => {
    const { inside } = await openDisclosure()

    const key = inside.getByRole('list', { name: 'Key sessions' })
    const easy = inside.getByRole('list', { name: 'Easy sessions' })
    expect(
      within(key)
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual([
      'Made-up intervalsBikeInvented repeats above FTP, more of them at each level.A heart rate ceiling on every work step: 5 beats below LTHR.',
      'Made-up run intervalsRunInvented repeats faster than threshold pace, more of them at each level.',
      'Made-up swim setsSwimInvented repeats faster than CSS in the pool, more of them at each level.',
    ])
    expect(
      within(easy)
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual([
      'Made-up easy ride indoorsBikeAn invented easy ride on the trainer, by power.',
      'Made-up easy ride outdoorsBikeAn invented easy ride outside, by heart rate.',
      'Made-up easy run on the treadmillRunAn invented easy run on the treadmill, by pace.',
      'Made-up easy swim in open waterSwimAn invented easy swim in open water, by pace.',
    ])
  })

  it('says a key template’s heart rate ceiling in the server’s sentence, and nothing of one for a template without', async () => {
    const { inside } = await openDisclosure()

    const key = inside.getByRole('list', { name: 'Key sessions' })
    const [ceilinged, ...others] = within(key).getAllByRole('listitem')
    expect(
      within(ceilinged!).getByText(
        'A heart rate ceiling on every work step: 5 beats below LTHR.',
      ),
    ).toBeInTheDocument()
    for (const one of others) {
      expect(within(one).queryByText(/heart rate ceiling/)).toBeNull()
    }
    expect(
      within(inside.getByRole('list', { name: 'Easy sessions' })).queryByText(
        /heart rate ceiling/,
      ),
    ).toBeNull()
  })

  it('says the progression and each rule in the server’s sentences', async () => {
    const { inside } = await openDisclosure()

    const progression = inside.getByRole('group', { name: 'Progression' })
    expect(
      within(progression).getByText(methodologyExample.progression),
    ).toBeInTheDocument()
    expect(
      within(inside.getByRole('list', { name: 'Rules' }))
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual([
      'At most one hard day in a row.',
      'At least 36 hours between two key sessions.',
      'A recovery week at least every three weeks.',
    ])
  })

  it('shows each phase the file has: its shares, its key sessions a week and its progression', async () => {
    const { inside } = await openDisclosure()

    const phases = inside.getByRole('group', { name: 'Phases' })
    const base = within(phases).getByRole('group', { name: 'Base' })
    const taper = within(phases).getByRole('group', { name: 'Taper' })
    expect(within(phases).getByRole('group', { name: 'Build' })).toBeVisible()
    expect(within(phases).queryByRole('group', { name: 'Peak' })).toBeNull()

    expect(cells(within(base).getByRole('table'))).toEqual([
      ['Zone', 'Aim', 'Least', 'Most'],
      ['Low', '90%', '75%', '95%'],
      ['Moderate', '5%', '0%', '10%'],
      ['High', '5%', '2%', '20%'],
    ])
    expect(
      within(base).getByText('Key sessions: 1 a week.'),
    ).toBeInTheDocument()
    expect(
      within(base).getByText(methodologyExample.phases[0]!.progression),
    ).toBeInTheDocument()
    expect(
      within(taper).getByText('Key sessions: 1 to 2 a week.'),
    ).toBeInTheDocument()
    expect(
      within(taper).getByText(
        'Two weeks of tapering, at 60% then 40% of the load of the last week before the taper, keeping the intensity.',
      ),
    ).toBeInTheDocument()
  })

  it('says how many weeks a phase with a length of its own lasts, and nothing of one without', async () => {
    const { inside } = await openDisclosure()

    const phases = inside.getByRole('group', { name: 'Phases' })
    const build = within(phases).getByRole('group', { name: 'Build' })
    expect(within(build).getByText('Length: 6 weeks.')).toBeInTheDocument()
    for (const name of ['Base', 'Taper']) {
      expect(
        within(within(phases).getByRole('group', { name })).queryByText(
          /^Length/,
        ),
      ).toBeNull()
    }
  })

  it('says a phase of one week in the singular', async () => {
    const [base, build] = methodologyExample.phases as [
      MethodologyPhase,
      MethodologyPhase,
    ]
    const { inside } = await openDisclosure({
      [DETAIL]: json(
        detail({
          phases: [base, { ...build, name: 'peak', weeks: 1 }],
        }),
      ),
    })

    const peak = within(
      inside.getByRole('group', { name: 'Phases' }),
    ).getByRole('group', { name: 'Peak' })
    expect(within(peak).getByText('Length: 1 week.')).toBeInTheDocument()
  })

  it('leaves out the phases when the file has none', async () => {
    const { inside } = await openDisclosure({
      [DETAIL]: json(detail({ phases: [] })),
    })

    expect(inside.queryByRole('group', { name: 'Phases' })).toBeNull()
  })

  it('lists the sources: title, author, year when there is one, a link when there is an address, and what each backs', async () => {
    const { inside } = await openDisclosure()

    const items = within(
      inside.getByRole('list', { name: 'Sources' }),
    ).getAllByRole('listitem')
    expect(items).toHaveLength(2)
    const [book, note] = items as [HTMLElement, HTMLElement]
    expect(
      within(book).getByRole('link', {
        name: 'An invented book on easy riding',
      }),
    ).toHaveAttribute('href', 'https://example.org/invented-book')
    expect(within(book).getByText('A. Nobody, 2001')).toBeInTheDocument()
    expect(
      within(book).getByText('Backs: intensity_distribution.zones'),
    ).toBeInTheDocument()
    expect(within(note).queryByRole('link')).toBeNull()
    expect(within(note).getByText('An invented note')).toBeInTheDocument()
    expect(within(note).getByText('B. Nobody')).toBeInTheDocument()
    expect(
      within(note).getByText('Backs: progression.weekly_load'),
    ).toBeInTheDocument()
  })

  it('says so when it cannot be read, and asks again on Try again', async () => {
    const user = userEvent.setup()
    let failing = true
    const { section } = await open({
      [DETAIL]: () =>
        failing
          ? Response.json({ detail: 'Internal Server Error' }, { status: 500 })
          : Response.json(methodologyExample),
      [HEALTH]: json({ status: 'ok' }),
    })
    const { summary, details } = disclosure(section)

    await user.click(summary)

    expect(await within(details).findByRole('alert')).toHaveTextContent(
      'The server answered with an error.',
    )
    failing = false
    await user.click(within(details).getByRole('button', { name: 'Try again' }))
    expect(
      await within(details).findByRole('table', { name: 'Shares of the week' }),
    ).toBeInTheDocument()
  })

  it('repeats the server’s sentence when the methodology is not installed', async () => {
    const { inside } = await openDisclosure({
      [DETAIL]: refused(404, 'That methodology is not installed'),
    })

    expect(await inside.findByRole('alert')).toHaveTextContent(
      /^That methodology is not installed\.$/,
    )
  })
})

describe('what a methodology is meant for (long distance, stage 3)', () => {
  const MEANT_FOR = {
    discipline: 'triathlon' as const,
    formats: ['half' as const, 'full' as const],
    sentence: 'Meant for a half or a full distance triathlon.',
  }
  const WARNING =
    'Your goal is not what this methodology is meant for, so a plan takes none of its race-specific sessions.'
  const [polarized, threshold] = methodologiesExample.installed as [
    Methodologies['installed'][number],
    Methodologies['installed'][number],
  ]
  const meant = methodologies({
    installed: [{ ...polarized, meant_for: MEANT_FOR }, threshold],
  })

  /** A key template of the example, made up anew. */
  const key = (
    id: string,
    name: string,
    distance: MethodologyTemplate['distance'],
    long: boolean,
  ): MethodologyTemplate => ({
    ...methodologyExample.templates[0]!,
    id,
    name,
    description: `Made-up ${id}.`,
    hr_ceiling: null,
    distance,
    long,
  })

  it('says the server’s sentence under the summary of the one chosen', async () => {
    const { section } = await open({ [METHODOLOGIES]: json(meant) })

    const summary = within(section).getByText(POLARIZED_SUMMARY)
    const said = within(section).getByText(MEANT_FOR.sentence)
    expect(
      summary.compareDocumentPosition(said) & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy()
  })

  it('says nothing of it for a file meant for anything', async () => {
    const { section } = await open()

    expect(within(section).queryByText(/^Meant for/)).toBeNull()
  })

  it('says it in the description of each methodology in the form', async () => {
    const user = userEvent.setup()
    const { section } = await open({ [METHODOLOGIES]: json(meant) })

    await user.click(
      within(section).getByRole('button', { name: 'Change the methodology' }),
    )

    expect(
      within(section).getByRole('radio', { name: POLARIZED }),
    ).toHaveAccessibleDescription(`${POLARIZED_SUMMARY} ${MEANT_FOR.sentence}`)
    expect(
      within(section).getByRole('radio', { name: THRESHOLD }),
    ).toHaveAccessibleDescription(THRESHOLD_SUMMARY)
  })

  it('warns in the server’s sentence when the one chosen is not meant for the goal, with a link to the goal', async () => {
    const { section } = await open({
      [METHODOLOGIES]: json({ ...meant, not_meant_for_goal: WARNING }),
    })

    const warning = within(section).getByText(WARNING, { exact: false })
    expect(warning).toHaveTextContent(`${WARNING} The goal is set under Goal.`)
    expect(within(warning).getByRole('link', { name: 'Goal' })).toHaveAttribute(
      'href',
      '#goal',
    )
  })

  it('says no warning when the server gives none', async () => {
    const { section } = await open({ [METHODOLOGIES]: json(meant) })

    expect(within(section).queryByText(/is not what this/)).toBeNull()
  })

  it('says the distance a key template is for and whether it is its sport’s long session, in the server’s order', async () => {
    const user = userEvent.setup()
    const templates = [
      key('bike_any', 'Made-up any ride', null, false),
      key('bike_half_long', 'Made-up half long ride', 'half', true),
      key('run_sprint', 'Made-up sprint run', 'sprint', false),
      key('run_olympic', 'Made-up Olympic run', 'olympic', false),
      key('run_full', 'Made-up full run', 'full', false),
      key('run_long', 'Made-up long run', null, true),
    ]
    const { section } = await open({
      [DETAIL]: json(
        detail({
          templates: [
            ...templates,
            ...methodologyExample.templates.filter(
              (one) => one.kind === 'fill',
            ),
          ],
        }),
      ),
    })
    const { summary, details } = disclosure(section)
    await user.click(summary)
    const list = await within(details).findByRole('list', {
      name: 'Key sessions',
    })

    expect(
      within(list)
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual([
      'Made-up any rideBikeMade-up bike_any.',
      "Made-up half long rideBikeMade-up bike_half_long.For the half distanceThe sport's long session",
      'Made-up sprint runBikeMade-up run_sprint.For the sprint distance',
      'Made-up Olympic runBikeMade-up run_olympic.For the Olympic distance',
      'Made-up full runBikeMade-up run_full.For the full distance',
      "Made-up long runBikeMade-up run_long.The sport's long session",
    ])
    expect(
      within(
        within(details).getByRole('list', { name: 'Easy sessions' }),
      ).queryByText(/distance|long session/),
    ).toBeNull()
  })

  it('lists a phase’s own key templates under it, in the server’s order, and none under a phase that takes the file’s', async () => {
    const user = userEvent.setup()
    const [base, build, taper] = methodologyExample.phases as [
      MethodologyPhase,
      MethodologyPhase,
      MethodologyPhase,
    ]
    const own = [
      key('bike_any', 'Made-up any ride', null, false),
      key('bike_half_long', 'Made-up half long ride', 'half', true),
      key('run_half', 'Made-up half run', 'half', false),
    ]
    const { section } = await open({
      [DETAIL]: json(
        detail({
          phases: [
            base,
            build,
            { ...build, name: 'peak', weeks: 8, key_templates: own },
            taper,
          ],
        }),
      ),
    })
    const { summary, details } = disclosure(section)
    await user.click(summary)
    const phases = await within(details).findByRole('group', {
      name: 'Phases',
    })

    const peak = within(phases).getByRole('group', { name: 'Peak' })
    expect(
      within(within(peak).getByRole('list', { name: 'Key sessions in peak' }))
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual([
      'Made-up any rideBikeMade-up bike_any.',
      "Made-up half long rideBikeMade-up bike_half_long.For the half distanceThe sport's long session",
      'Made-up half runBikeMade-up run_half.For the half distance',
    ])
    for (const name of ['Base', 'Build', 'Taper']) {
      expect(
        within(within(phases).getByRole('group', { name })).queryByRole('list'),
      ).toBeNull()
    }
  })
})

describe('the methodology on a phone', () => {
  it('shows the one chosen, the form and what it holds', async () => {
    onAPhone()
    const user = userEvent.setup()
    const { section } = await open({ [DETAIL]: json(methodologyExample) })

    expect(within(section).getByText(POLARIZED)).toBeInTheDocument()
    const { summary, details } = disclosure(section)
    await user.click(summary)
    expect(
      await within(details).findByRole('table', { name: 'Shares of the week' }),
    ).toBeInTheDocument()

    await user.click(
      within(section).getByRole('button', { name: 'Change the methodology' }),
    )
    expect(
      within(section).getByRole('radio', { name: THRESHOLD }),
    ).toBeInTheDocument()
  })
})
