import { act, cleanup, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import serverWords from '../mock/words.json'
import type {
  ActivityDetail,
  ConversationDetail,
  Plan,
  PlannedSessionDetail,
  PlannedWeek,
  RaceDay,
} from './api/types'
import { frameWords } from './layout/frameWords'
import { briefWords } from './pages/planning/briefWords'
import { availabilityWords } from './pages/settings/availabilityWords'
import { setGoalWords } from './pages/settings/goalWords'
import { methodologyWords } from './pages/settings/methodologyWords'
import { preferencesWords } from './pages/settings/preferencesWords'
import { settingsWords } from './pages/settings/settingsWords'
import { singleDaysWords } from './pages/settings/singleDaysWords'
import { thresholdsSectionWords } from './pages/settings/thresholdsSectionWords'
import { sharedWords } from './components/sharedWords'
import { besideAnActivity } from './test/activityPage'
import { loggedIn, loggedOut, stubBackend, type Asked } from './test/backend'
import { checkInRoute, given, givenWithFuel } from './test/checkIn'
import { itIs } from './test/clock'
import {
  activityConditionsExample,
  activityExample,
  activityFileExample,
  activityGarminExample,
  activityRecordingExample,
  activityRunExample,
  activitySteadyExample,
  adaptationPlanningExample,
  calendarExample,
  changesExample,
  coachConversationBriefWarnedExample,
  coachConversationChangesExample,
  coachConversationExample,
  coachConversationSessionsChangeExample,
  coachConversationSessionsExample,
  coachConversationsExample,
  coachExample,
  commandsAppliedExample,
  commandsOptionsExample,
  commandsPreviewExample,
  intervalsThresholdsExample,
  methodologyExample,
  planBriefExample,
  planExample,
  planSessionExample,
  planSessionRunExample,
  planSessionWrittenExample,
  publishStatusExample,
  raceDay10kExample,
  raceDayHalfExample,
} from './test/examples'
import { accountLanguageRoutes, speaking } from './test/language'
import { renderApp } from './test/render'
import { settingsRoutes } from './test/settings'
import { statisticsRoutes } from './test/statistics'
import { steadyRead } from './test/steady'
import { onAPhone } from './test/viewport'
import { wordsNow } from './words/catalog'
import type { Language } from './words/language'

/**
 * Every screen, walked once in English and once in each other language: a text
 * that is the same in both was never translated, unless it is allowed below.
 *
 * It answers from the made-up examples, one state of each screen, with what
 * folds opened. It does not see a text that is partly English beside a word or
 * a date that did change, nor a state no example has: those are the areas' own
 * `*.languages.test.tsx`. And the stub words every string that is an entry of
 * the server's catalogs, whatever its field: that a field is worded at all is
 * the server's to hold (`Sentence`, `app/words/door.py`).
 */

/**
 * The same in every language. An item is here for the reason beside it, never
 * to make the walk pass.
 */
const EVERYWHERE = [
  // Names of products, the application's own among them.
  'My Friend Is a Coach',
  'Intervals.icu',
  'Garmin',
  // Names of measures (section 1 of the glossary).
  'FTP',
  'LTHR',
  'HRV',
  // Units.
  ...['h', 'min', 's', 'ms', 'km', 'm', 'W', 'bpm'],
  // A language's own name, in the choice of one.
  ...['English', 'Português', 'Español'],
  // The letter of an event's priority.
  ...['A', 'B', 'C'],
  // The author of the example's source, shown with its year.
  'A. Nobody',
]

/** Words the glossary has the same as in English, in that language alone. */
const SAME_WORD: Record<'pt' | 'es', string[]> = {
  pt: [
    // The phase of a plan, and Yoga and Total: one word in the three languages.
    ...['Base', 'Yoga', 'Total'],
    // "Brick" is said in English in both.
    'Bricks',
    // The sport, as triathletes say it.
    'Bike',
    'Triathlon',
    // Portuguese words that English shares.
    ...['Altitude', 'Volume'],
  ],
  es: [...['Base', 'Yoga', 'Total'], 'Bricks', 'No'],
}

/**
 * Fields of an answer whose text is not the application's: what the athlete or
 * a device wrote, what the coach's model wrote, the names of the examples. The
 * text of one is allowed where it is shown whole, or a paragraph of it.
 *
 * Titles and names are among them because the examples make theirs up; one the
 * application does have words for is worded before it gets here.
 */
const NOT_OURS = new Set([
  // An activity, an event, an account, a session; a source's title and author.
  ...['name', 'event_name', 'activity_name', 'title', 'session_title'],
  'author',
  // Why, in the words of the athlete or of the model.
  ...['why', 'brief_why', 'purpose'],
  // A message, and the workout text, which is Intervals.icu's syntax.
  'text',
  // Where the coach runs, and a time zone's own name.
  ...['provider', 'model', 'timezone'],
])

/** The example's methodology is invented, and so is every sentence of its file. */
const OF_A_MADE_UP_METHODOLOGY = new Set([
  ...NOT_OURS,
  ...['summary', 'description', 'progression', 'sentence'],
])

const oneLine = (text: string) => text.replace(/\s+/g, ' ').trim()

const escaped = (text: string) => text.replace(/[.*+?^${}()|[\]\\]/g, '\\$&')

/** Matches any of `terms` standing as a word of its own. */
const anyOf = (terms: string[]) =>
  new RegExp(
    `(?<!\\p{L})(?:${[...terms]
      .sort((one, other) => other.length - one.length)
      .map(escaped)
      .join('|')})(?!\\p{L})`,
    'gu',
  )

const ALLOWED = {
  pt: anyOf([...EVERYWHERE, ...SAME_WORD.pt]),
  es: anyOf([...EVERYWHERE, ...SAME_WORD.es]),
}

const hasALetter = (text: string) => /\p{L}/u.test(text)

/** "31.3 km" and "31,3 km" are one text here: the mark alone is no translation. */
const withoutMarks = (text: string) => text.replace(/(\d)[.,](?=\d)/g, '$1')

type Handler = (asked?: Asked) => Response | Promise<Response>
type Routes = Record<string, Handler>

const json = (body: unknown) => () => Response.json(body)

const byEnglish = new Map(serverWords.map((one) => [one.en, one]))

/** As the server's catalogs find a text: with or without its last stop, and its line breaks kept. */
function worded(text: string, language: Language): string {
  const line = text.replace(/\n+$/, '')
  const said =
    byEnglish.get(line)?.[language] ??
    byEnglish.get(`${line}.`)?.[language].replace(/\.$/, '')
  return said === undefined ? text : said + text.slice(line.length)
}

/** The routes, answering in `language`. What is not ours goes into `theirs`. */
function wordedIn(
  language: Language,
  routes: Routes,
  theirs: Set<string>,
): Routes {
  return Object.fromEntries(
    Object.entries(routes).map(([route, handler]) => {
      const notOurs = route.includes('/methodologies')
        ? OF_A_MADE_UP_METHODOLOGY
        : NOT_OURS
      return [
        route,
        async (asked?: Asked) => {
          const answer = await handler(asked)
          const body: unknown = JSON.parse(
            await answer.text(),
            (field, value: unknown) => {
              if (typeof value !== 'string') return value
              const said = worded(value, language)
              if (said === value && notOurs.has(field)) {
                theirs.add(oneLine(value))
                for (const line of value.split('\n')) theirs.add(oneLine(line))
              }
              return said
            },
          )
          return Response.json(body, { status: answer.status })
        },
      ]
    }),
  )
}

const ATTRIBUTES = [
  'aria-label',
  'aria-valuetext',
  'title',
  'placeholder',
  'alt',
]

/** Add every text the page holds now, shown or only heard, that has a letter. */
function gather(texts: Set<string>) {
  const add = (text: string | null) => {
    const one = oneLine(text ?? '')
    if (hasALetter(one)) texts.add(one)
  }
  const nodes = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT)
  while (nodes.nextNode() !== null) add(nodes.currentNode.nodeValue)
  for (const name of ATTRIBUTES)
    for (const one of document.querySelectorAll(`[${name}]`))
      add(one.getAttribute(name))
}

/** Wait until nothing loads and the page stays as it is. */
async function settled() {
  let before = ''
  for (let same = 0; same < 2;) {
    await act(() => new Promise((resolve) => setTimeout(resolve, 5)))
    const now = document.body.innerHTML
    same =
      now === before && !now.includes(wordsNow(sharedWords).loading)
        ? same + 1
        : 0
    before = now
  }
}

type User = ReturnType<typeof userEvent.setup>

interface Place {
  path: string
  /** Today, 26 November 2026 unless said. */
  day?: string
  onAPhone?: boolean
  /** Every read the screen makes, beside who is logged in and the language; each has to be asked. */
  routes: (language: Language) => Routes
  /** What to press once it has opened, one after another, beside what folds. */
  press?: (user: User) => (() => Promise<void>)[]
}

const button = (name: string) => screen.getAllByRole('button', { name })[0]!

/** What is folded, in the page or in the coach's panel. */
const FOLDED = [
  'main summary',
  ...['main', '[role="region"]', 'section'].map(
    (inside) => `${inside} [aria-expanded="false"]`,
  ),
].join(', ')

/** Open `place` in `language` and all that folds there. Gives its texts, and those that are not ours. */
async function walk(place: Place, language: Language) {
  const user = userEvent.setup()
  const texts = new Set<string>()
  const theirs = new Set<string>()
  itIs(place.day ?? '2026-11-26')
  if (place.onAPhone) onAPhone()
  speaking(language)
  const routes = {
    'GET /api/v1/auth/me': loggedIn,
    ...place.routes(language),
  }
  const calls = stubBackend(wordedIn(language, routes, theirs))
  renderApp(place.path)
  await screen.findByRole('heading', { level: 1 })

  const look = async () => {
    await settled()
    gather(texts)
  }
  await look()
  for (const press of place.press?.(user) ?? []) {
    await press()
    await look()
  }
  const pressed = new Set<Element>()
  const next = () =>
    [...document.querySelectorAll(FOLDED)].find((one) => !pressed.has(one))
  for (let one = next(); one !== undefined; one = next()) {
    // A part drawn anew at each press would never end.
    expect(pressed.size).toBeLessThan(50)
    pressed.add(one)
    await user.click(one)
    await look()
  }

  // A read that was not asked is a part of the screen that was not seen.
  await waitFor(() =>
    expect(calls.map((call) => `${call.method} ${call.path}`)).toEqual(
      expect.arrayContaining(Object.keys(routes)),
    ),
  )
  cleanup()
  return { texts, theirs }
}

const COACH = { 'GET /api/v1/coach': json(coachExample) }

/** The reads behind the login: the account's own language is among them. */
const reads = (routes: Routes) => (language: Language) => ({
  'GET /api/v1/language':
    accountLanguageRoutes(language)['GET /api/v1/language'],
  ...routes,
})

const MONTH = {
  'GET /api/v1/calendar?from=2026-11-01&to=2026-11-30': json(calendarExample),
}

const activity = (one: ActivityDetail): Place => ({
  path: `/calendar/activity/${one.id}`,
  routes: reads({
    ...COACH,
    ...besideAnActivity(one.id, activityRecordingExample, { checkIn: given }),
    [steadyRead(one.id)]: json(activitySteadyExample),
    [`GET /api/v1/activities/${one.id}`]: json({
      ...one,
      conditions: activityConditionsExample,
    } satisfies ActivityDetail),
  }),
})

const session = (one: PlannedSessionDetail): Place => ({
  path: `/calendar/planned/${one.id}`,
  routes: reads({
    ...COACH,
    [`GET /api/v1/plan/sessions/${one.id}`]: json(one),
    // Read from the activity that carried it out; with nothing taken the page says nothing.
    ...(one.done && checkInRoute(one.done.activity_id, givenWithFuel)),
  }),
})

const raceDay = (one: RaceDay): Place => ({
  path: `/calendar/event/${one.id}`,
  routes: reads({ [`GET /api/v1/goals/${one.id}/race-day`]: json(one) }),
})

/** The coach's panel over the month, with the conversation it opens on. */
const panel = (one: ConversationDetail): Place => ({
  path: '/calendar',
  routes: reads({
    ...MONTH,
    ...COACH,
    'GET /api/v1/coach/conversations': json({
      conversations: [
        { ...coachConversationsExample.conversations[0]!, id: one.id },
        coachConversationsExample.conversations[1]!,
      ],
    }),
    [`GET /api/v1/coach/conversations/${one.id}`]: json(one),
  }),
  press: (user) => [() => user.click(button(wordsNow(frameWords).coach))],
})

/** The week of the commands' examples, generated, today its Wednesday. */
const NEXT = { week_start: '2027-01-18', week_end: '2027-01-24' }
const PLAN: Plan = {
  ...planExample,
  today: '2027-01-20',
  next: { ...NEXT, planned: true, edited: false },
  plan: { ...planExample.plan!, week_start: NEXT.week_start, is_next: true },
}
const WEEK: PlannedWeek = {
  ...commandsAppliedExample.week,
  sessions: commandsPreviewExample.before.sessions.map(
    ({ changed: _changed, ...one }) => ({ ...one, id: one.id! }),
  ),
}

const PLACES: [string, Place][] = [
  [
    'the login',
    {
      path: '/login',
      routes: () => ({ 'GET /api/v1/auth/me': loggedOut }),
    },
  ],
  ['the month', { path: '/calendar', routes: reads(MONTH) }],
  [
    'the week on a phone',
    {
      path: '/calendar',
      onAPhone: true,
      routes: reads({
        'GET /api/v1/calendar?from=2026-11-26&to=2026-11-26': json({
          ...calendarExample,
          weeks: calendarExample.weeks.slice(0, 1),
        }),
      }),
    },
  ],
  ['a ride', activity(activityExample)],
  ['a run', activity(activityRunExample)],
  ['a ride from a file', activity(activityFileExample)],
  ['a ride from Garmin', activity(activityGarminExample)],
  ['a planned ride', session(planSessionExample)],
  ['a planned run', session(planSessionRunExample)],
  ['a session the coach wrote', session(planSessionWrittenExample)],
  ['the race day of a triathlon', raceDay(raceDayHalfExample)],
  ['the race day of a run', raceDay(raceDay10kExample)],
  [
    'Planning with a week',
    {
      path: '/planning',
      day: PLAN.today!,
      routes: reads({
        ...COACH,
        'GET /api/v1/plan': json(PLAN),
        'GET /api/v1/plan/weeks?from=2027-01-20&to=2027-01-24': json({
          weeks: [WEEK],
        }),
        'GET /api/v1/commands/options?week_start=2027-01-18': json(
          commandsOptionsExample,
        ),
        'GET /api/v1/changes?week_start=2027-01-18': json(changesExample),
        'GET /api/v1/publish/status': json(publishStatusExample),
        'GET /api/v1/adaptation/planning': json(adaptationPlanningExample),
      }),
    },
  ],
  [
    'Planning with a brief to fill in',
    {
      path: '/planning',
      day: PLAN.today!,
      routes: reads({
        ...COACH,
        'GET /api/v1/plan': json({
          ...PLAN,
          next: { ...NEXT, planned: false, edited: false },
          plan: null,
        } satisfies Plan),
        'GET /api/v1/adaptation/planning': json(adaptationPlanningExample),
        'GET /api/v1/plan/brief?week_start=2027-01-18': json(planBriefExample),
      }),
      press: (user) => [
        () => user.click(button(wordsNow(briefWords).fillIn)),
        // Each part turned on: its box is the first of its group.
        ...Array.from({ length: 6 }, (_, part) => () => {
          const box = document.querySelectorAll<HTMLInputElement>(
            '#generate legend + label > input[type="checkbox"]',
          )[part]!
          return box.checked ? Promise.resolve() : user.click(box)
        }),
      ],
    },
  ],
  ['Statistics', { path: '/statistics', routes: statisticsReads }],
  [
    'Settings',
    {
      path: '/settings',
      routes: () => ({
        ...settingsReads(),
        [`GET /api/v1/methodologies/${methodologyExample.id}`]:
          json(methodologyExample),
        'GET /api/v1/athlete/thresholds/intervals': json(
          intervalsThresholdsExample,
        ),
      }),
      press: (user) =>
        [
          // The list to choose from takes the place of what the one chosen holds.
          () => wordsNow(methodologyWords).change,
          () => wordsNow(settingsWords).cancel,
          () => wordsNow(thresholdsSectionWords).lookUp,
          () => wordsNow(setGoalWords).event,
          // The two forms of a goal stand in one place.
          () => wordsNow(settingsWords).cancel,
          () => wordsNow(setGoalWords).marker,
          () => wordsNow(availabilityWords).changeWeek,
          () => wordsNow(singleDaysWords).add,
          () => wordsNow(preferencesWords).change,
        ].map((name) => () => user.click(button(name()))),
    },
  ],
  ['the coach’s panel, with a brief', panel(coachConversationExample)],
  [
    'the coach’s panel, with a brief that breaks a rule',
    panel(coachConversationBriefWarnedExample),
  ],
  [
    'the coach’s panel, with a week written',
    panel(coachConversationSessionsExample),
  ],
  [
    'the coach’s panel, with a session written',
    panel(coachConversationSessionsChangeExample),
  ],
  ['the coach’s panel, with a change', panel(coachConversationChangesExample)],
]

/** The routes the shared helpers give, without the write of the language, which nothing here makes. */
function readsOf(routes: Routes): Routes {
  return Object.fromEntries(
    Object.entries(routes).filter(([route]) => route.startsWith('GET ')),
  )
}
function statisticsReads(language: Language): Routes {
  return readsOf(statisticsRoutes(language))
}
function settingsReads(): Routes {
  return readsOf(settingsRoutes())
}

describe('no text is left in English', () => {
  // Each screen is drawn three times whole, with all that folds pressed open:
  // seconds on a busy machine, over the five of any other test.
  it.each(PLACES)('on %s', { timeout: 60_000 }, async (_name, place) => {
    const english = await walk(place, 'en')
    const inEnglish = new Set([...english.texts].map(withoutMarks))
    expect(inEnglish.size).toBeGreaterThan(3)

    for (const language of ['pt', 'es'] as const) {
      const { texts, theirs } = await walk(place, language)
      const left = [...texts].filter(
        (text) =>
          inEnglish.has(withoutMarks(text)) &&
          !theirs.has(text) &&
          hasALetter(text.replace(ALLOWED[language], '')),
      )
      expect({ language, left }).toEqual({ language, left: [] })
    }
  })
})
