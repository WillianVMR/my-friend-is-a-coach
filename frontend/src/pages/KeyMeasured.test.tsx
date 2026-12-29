import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type {
  PlannedSessionDetail,
  SessionCeiling,
  SessionDone,
  SessionWork,
} from '../api/types'
import { checkInRoute } from '../test/checkIn'
import { coachOffRoutes } from '../test/coach'
import { loggedIn, stubBackend } from '../test/backend'
import { planSessionExample, planSessionRunExample } from '../test/examples'
import { figures } from '../test/read'
import { renderApp } from '../test/render'
import { onAPhone } from '../test/viewport'

/**
 * A key session's work against its target range and the heart rate ceiling
 * of its work steps, on the page of the planned session (stage 4 step 3).
 * Every time, share and verdict is the server's, from the made-up example:
 * session 101, Short intervals, four times 4 min at 265 to 288 W, carried out
 * by ride 002: 792 s of its 960 s of work in range (82.5%), 120 s below and
 * 48 s above.
 */

const ME = 'GET /api/v1/auth/me'
const SESSION_ID = planSessionExample.id
const SESSION = `GET /api/v1/plan/sessions/${SESSION_ID}`
const SESSION_PAGE = `/calendar/planned/${SESSION_ID}`

const DONE = planSessionExample.done!
const WORK = DONE.work!

/** The example's session with these fields of what was done in place of its own. */
function answering(fields: Partial<SessionDone>) {
  const body: PlannedSessionDetail = {
    ...planSessionExample,
    done: { ...DONE, ...fields },
  }
  stubBackend({
    [ME]: loggedIn,
    ...coachOffRoutes,
    // The page reads what was taken during the activity that carried it out.
    ...checkInRoute(DONE.activity_id),
    [SESSION]: () => Response.json(body),
  })
}

/** The figures of "What was done", once the page shows it. */
async function shown() {
  renderApp(SESSION_PAGE)
  const done = await screen.findByRole('region', { name: 'What was done' })
  return { done, rows: figures(done) }
}

const CEILING: SessionCeiling = {
  beats: 155,
  seconds: 1440,
  above: 36,
  share_above: 0.025,
  over: false,
}

describe('the work of a key session, on its page', () => {
  it('says the time in range of the work with the share, what it was read by, and the parts below and above', async () => {
    stubBackend({
      [ME]: loggedIn,
      ...coachOffRoutes,
      ...checkInRoute(DONE.activity_id),
      [SESSION]: () => Response.json(planSessionExample),
    })

    const { rows } = await shown()

    expect(rows).toEqual({
      'Time done': '1 h of 1 h 3 min planned, 95.2%',
      'Load done': '61.5 of 72.5 planned, 84.8%',
      'Work in range':
        '13 min 12 s of 16 min, 82.5% by power, as a 30-second mean Below the range 2 min Above the range 48 s',
    })
  })

  it('says every part of a session cut short, the work not done or not read with them', async () => {
    const cut: SessionWork = {
      channel: 'power',
      seconds: 1920,
      found: 1440,
      in_range: 1302,
      below: 96,
      above: 18,
      rest: 504,
      in_share: 0.678125,
      pace_read: null,
    }
    answering({ work: cut })

    const { rows } = await shown()

    expect(rows['Work in range']).toBe(
      '21 min 42 s of 32 min, 67.8% by power, as a 30-second mean Below the range 1 min 36 s Above the range 18 s Not done or not read 8 min 24 s',
    )
  })

  it('leaves out each part that is zero', async () => {
    answering({
      work: {
        ...WORK,
        in_range: 960,
        below: 0,
        above: 0,
        rest: 0,
        in_share: 1,
      },
    })

    const { done, rows } = await shown()

    expect(rows['Work in range']).toBe(
      '16 min of 16 min, 100% by power, as a 30-second mean',
    )
    expect(within(done).queryByText(/Below the range/)).toBeNull()
    expect(within(done).queryByText(/Above the range/)).toBeNull()
    expect(within(done).queryByText(/Not done or not read/)).toBeNull()
  })

  it('keeps the seconds of a work time of an hour or more', async () => {
    answering({
      work: {
        ...WORK,
        seconds: 3725,
        in_range: 3605,
        below: 120,
        above: 0,
        in_share: 0.967785,
      },
    })

    const { rows } = await shown()

    expect(rows['Work in range']).toBe(
      '1 h 5 s of 1 h 2 min 5 s, 96.8% by power, as a 30-second mean Below the range 2 min',
    )
  })

  for (const [channel, words] of [
    ['pace', 'by pace'],
    ['heart_rate', 'by heart rate'],
  ] as const) {
    it(`says once that the work was read ${words}`, async () => {
      answering({ work: { ...WORK, channel } })

      const { done, rows } = await shown()

      expect(rows['Work in range']).toBe(
        `13 min 12 s of 16 min, 82.5% ${words} Below the range 2 min Above the range 48 s`,
      )
      expect(within(done).getAllByText(words)).toHaveLength(1)
    })
  }

  it("says by which pace a key run's work was read, in the server's sentence, in place of the channel's words", async () => {
    stubBackend({
      [ME]: loggedIn,
      ...coachOffRoutes,
      [`GET /api/v1/plan/sessions/${planSessionRunExample.id}`]: () =>
        Response.json(planSessionRunExample),
      ...checkInRoute(planSessionRunExample.done!.activity_id),
    })

    renderApp(`/calendar/planned/${planSessionRunExample.id}`)
    const done = await screen.findByRole('region', { name: 'What was done' })

    expect(figures(done)['Work in range']).toBe(
      "25 min 30 s of 30 min, 85% Read by grade-adjusted pace: each second's pace as it would be on the flat. Below the range 3 min Above the range 1 min 30 s",
    )
    expect(within(done).queryByText('by pace')).toBeNull()
  })

  it('says the sentence the server sends, whatever it is', async () => {
    answering({
      work: {
        ...WORK,
        channel: 'pace',
        pace_read: { case: 'recorded', sentence: 'Made-up words.' },
      },
    })

    const { done, rows } = await shown()

    expect(rows['Work in range']).toBe(
      '13 min 12 s of 16 min, 82.5% Made-up words. Below the range 2 min Above the range 48 s',
    )
    expect(within(done).getAllByText('Made-up words.')).toHaveLength(1)
  })

  for (const [kind, sentence] of [
    ['swim', "A swim's recording gives no pace by the second."],
    ['two_anchors', 'Work with two kinds of target is not measured.'],
    ['not_fetched', "The activity's recording is not fetched yet."],
    ['no_power', 'The activity has no measured power.'],
    ['no_speed', 'The activity has no speed recorded.'],
    ['no_heart_rate', 'The activity has no heart rate recorded.'],
  ] as const) {
    it(`says Not measured. and the server's sentence when the case is ${kind}`, async () => {
      answering({ work: null, work_unmeasured: { case: kind, sentence } })

      const { done, rows } = await shown()

      expect(rows['Work in range']).toBe(`Not measured. ${sentence}`)
      expect(within(done).getByText(sentence)).toBeInTheDocument()
    })
  }

  it('repeats the sentence as the server sent it, whatever it says', async () => {
    answering({
      work: null,
      work_unmeasured: { case: 'no_power', sentence: 'Made-up words.' },
    })

    const { rows } = await shown()

    expect(rows['Work in range']).toBe('Not measured. Made-up words.')
  })
})

describe('the heart rate ceiling of a key session, on its page', () => {
  it('says Held. with the time above the ceiling and its share of the work', async () => {
    answering({ ceiling: CEILING })

    const { rows } = await shown()

    expect(rows['Heart rate ceiling']).toBe(
      'Held. 36 s above 155 bpm, 2.5% of the work',
    )
    expect(screen.queryByText('Over.')).toBeNull()
  })

  it('says Over. in words, with the same numbers', async () => {
    answering({
      ceiling: { ...CEILING, above: 312, share_above: 0.216667, over: true },
    })

    const { done, rows } = await shown()

    expect(rows['Heart rate ceiling']).toBe(
      'Over. 5 min 12 s above 155 bpm, 21.7% of the work',
    )
    expect(within(done).getByText('Over.')).toBeVisible()
    expect(within(done).queryByText('Held.')).toBeNull()
  })

  it('takes the verdict from the server, not from the numbers', async () => {
    answering({
      ceiling: { ...CEILING, above: 0, share_above: 0, over: true },
    })

    const { rows } = await shown()

    expect(rows['Heart rate ceiling']).toBe(
      'Over. 0 s above 155 bpm, 0% of the work',
    )
  })

  it('says above the ceiling when the steps have ceilings of their own', async () => {
    answering({ ceiling: { ...CEILING, beats: null } })

    const { rows } = await shown()

    expect(rows['Heart rate ceiling']).toBe(
      'Held. 36 s above the ceiling, 2.5% of the work',
    )
  })

  for (const [kind, sentence] of [
    ['no_lthr', 'The plan held no LTHR, so the ceiling has no beats.'],
    ['work_not_found', 'The work was not measured.'],
    ['no_heart_rate', 'The activity has no heart rate recorded.'],
  ] as const) {
    it(`says Not checked. and the server's sentence when the case is ${kind}`, async () => {
      answering({ ceiling_unchecked: { case: kind, sentence } })

      const { rows } = await shown()

      expect(rows['Heart rate ceiling']).toBe(`Not checked. ${sentence}`)
    })
  }

  it('comes after the work, both after the load done', async () => {
    answering({ ceiling: CEILING })

    const { rows } = await shown()

    expect(Object.keys(rows)).toEqual([
      'Time done',
      'Load done',
      'Work in range',
      'Heart rate ceiling',
    ])
  })
})

describe('a session the server says nothing of', () => {
  it('shows neither row when all four are null', async () => {
    answering({
      work: null,
      work_unmeasured: null,
      ceiling: null,
      ceiling_unchecked: null,
    })

    const { done, rows } = await shown()

    expect(Object.keys(rows)).toEqual(['Time done', 'Load done'])
    expect(
      within(done).queryByText(/Work in range|Heart rate ceiling/),
    ).toBeNull()
  })

  it('shows nothing of what was done when nothing was', async () => {
    stubBackend({
      [ME]: loggedIn,
      ...coachOffRoutes,
      [SESSION]: () => Response.json({ ...planSessionExample, done: null }),
    })

    renderApp(SESSION_PAGE)

    await screen.findByRole('heading', { level: 1, name: 'Short intervals' })
    expect(screen.queryByRole('region', { name: 'What was done' })).toBeNull()
    expect(screen.queryByText(/Work in range|Heart rate ceiling/)).toBeNull()
  })
})

describe('on a phone', () => {
  it('says the same', async () => {
    onAPhone()
    answering({
      ceiling: { ...CEILING, over: true },
    })

    const { rows } = await shown()

    expect(rows['Work in range']).toBe(
      '13 min 12 s of 16 min, 82.5% by power, as a 30-second mean Below the range 2 min Above the range 48 s',
    )
    expect(rows['Heart rate ceiling']).toBe(
      'Over. 36 s above 155 bpm, 2.5% of the work',
    )
  })
})
