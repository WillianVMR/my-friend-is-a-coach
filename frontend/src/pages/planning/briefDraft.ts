import type {
  BrickKind,
  BriefSent,
  KeySent,
  PlannedSport,
  WeekBriefOptions,
  WeekBriefSet,
  Weekday,
} from '../../api/types'

/**
 * The week's brief as it stands in the form on Planning (the week brief,
 * stage 3): each group on or off, and what is set in it.
 *
 * Nothing here works out a number or checks one. Every value a group starts
 * from is the server's (`GET /plan/brief`, or the brief the planned week was
 * made with), and what is sent is what is set; the server says whether it can
 * be.
 */
export interface BriefDraft {
  /** What the server said a brief of the week may hold: the form's lists and starting values. */
  options: WeekBriefOptions
  /** As typed. */
  load: { on: boolean; text: string }
  /** As typed, by sport. */
  split: { on: boolean; texts: Partial<Record<PlannedSport, string>> }
  /** By brick day: a kind, or '' for no brick. */
  bricks: { on: boolean; kinds: Partial<Record<Weekday, BrickKind | ''>> }
  /** By planned day with a sport allowed: the sports ticked. */
  days: { on: boolean; ticked: Partial<Record<Weekday, PlannedSport[]>> }
  /** One row a key session; `row` only tells the rows apart on the screen. */
  keys: { on: boolean; rows: KeyRow[]; next: number }
  /** By sport with a long session this week: one of its lengths. */
  long: Partial<Record<PlannedSport, { on: boolean; seconds: number }>>
  why: string
}

export interface KeyRow {
  row: number
  template: string
  /** The index of its level; null for a template without levels. */
  level: number | null
}

/** The planned days a brief may give sports to: those with a sport allowed. */
export const daysWithSports = (options: WeekBriefOptions) =>
  options.days.filter((one) => one.allowed.length > 0)

/** The split is a group only for a plan of two sports or more. */
export const hasSplit = (options: WeekBriefOptions) =>
  options.sports.length >= 2

/** A key template's level as the server says it would be planned now. */
const levelOf = (options: WeekBriefOptions, template: string) =>
  options.keys.templates.find((one) => one.id === template)?.level ?? null

/** A new row of the key sessions: the first template, at its own level. */
export function newKeyRow(options: WeekBriefOptions, row: number): KeyRow {
  const first = options.keys.templates[0]
  return {
    row,
    template: first?.id ?? '',
    level: first?.level ?? null,
  }
}

/**
 * What the form starts from: every group off and filled as the methodology
 * fills it, or, when the week is already planned with a brief, each group that
 * brief set on with its values, so that one thing can be changed and the week
 * generated again.
 *
 * A ruling of the week brief step: a value of the planned brief the form
 * cannot hold now is not taken over, and its group starts from the
 * methodology's (a key session of a template this week's phase does not
 * have, a long session's length not among this week's lengths). A key session
 * the brief left to the engine starts at the level the server says it would
 * be planned at now.
 *
 * The reason starts as the planned brief's only when the athlete filled it.
 * A brief the coach filled starts with no reason, so the coach's reason is
 * never sent as the athlete's (step C3 of the coach).
 */
export function startingDraft(
  options: WeekBriefOptions,
  planned: WeekBriefSet | null,
): BriefDraft {
  const split = planned?.split ?? null
  const bricks = planned?.bricks ?? null
  const days = planned?.days ?? null
  const keys = (planned?.keys ?? null)?.filter((one) =>
    options.keys.templates.some((template) => template.id === one.template),
  )
  const source: { template: string; level: number | null }[] =
    keys ?? options.keys.methodology
  const rows: KeyRow[] = source.map((one, index) => ({
    row: index,
    template: one.template,
    level: one.level ?? levelOf(options, one.template),
  }))
  return {
    options,
    load: {
      on: planned?.load != null,
      text: String(planned?.load ?? options.load.methodology),
    },
    split: {
      on: split !== null && hasSplit(options),
      texts: Object.fromEntries(
        (split ?? options.split.suggested).map((one) => [
          one.sport,
          String(one.percent),
        ]),
      ),
    },
    bricks: {
      on: bricks !== null && options.bricks.length > 0,
      kinds: Object.fromEntries(
        options.bricks.map((one) => [
          one.day,
          bricks === null
            ? (one.methodology ?? '')
            : (bricks.find((asked) => asked.day === one.day)?.kind ?? ''),
        ]),
      ),
    },
    days: {
      on: days !== null && daysWithSports(options).length > 0,
      ticked: Object.fromEntries(
        daysWithSports(options).map((one) => [
          one.day,
          days?.find((asked) => asked.day === one.day)?.sports ?? one.allowed,
        ]),
      ),
    },
    // A week that takes no key session from a brief (the server's most of 0)
    // starts its group off, so a planned brief's keys are never sent unseen.
    keys: {
      on: keys !== undefined && options.keys.most > 0,
      rows,
      next: rows.length,
    },
    long: Object.fromEntries(
      options.long.map((one) => {
        const asked = planned?.long?.find((each) => each.sport === one.sport)
        const kept =
          asked !== undefined && one.lengths.includes(asked.seconds)
            ? asked.seconds
            : null
        return [
          one.sport,
          {
            on: kept !== null,
            seconds: kept ?? one.methodology ?? one.least,
          },
        ]
      }),
    ),
    why: planned?.by === 'athlete' ? (planned.why ?? '') : '',
  }
}

/** Whether any group is on: only then is a brief sent, and the reason asked. */
export function anyOn(draft: BriefDraft): boolean {
  return (
    draft.load.on ||
    draft.split.on ||
    draft.bricks.on ||
    draft.days.on ||
    draft.keys.on ||
    Object.values(draft.long).some((one) => one.on)
  )
}

/**
 * Whether Generate waits: a field of a group that is on is empty. As Settings
 * holds Save while a day or a time is empty; nothing else is checked here.
 */
export function held(draft: BriefDraft): boolean {
  return (
    (draft.load.on && draft.load.text.trim() === '') ||
    (draft.split.on &&
      draft.options.sports.some(
        (sport) => (draft.split.texts[sport] ?? '').trim() === '',
      ))
  )
}

/**
 * The brief to send, as set: a group that is off is left out, and with every
 * group off there is no brief. A number goes as typed, a day with no sport
 * ticked goes with none, and the server says what cannot be.
 */
export function briefOf(draft: BriefDraft): BriefSent | null {
  if (!anyOn(draft)) return null
  const { options } = draft
  const brief: BriefSent = {}
  if (draft.load.on) brief.load = Number(draft.load.text)
  if (draft.split.on) {
    brief.split = Object.fromEntries(
      options.sports.map((sport) => [
        sport,
        Number(draft.split.texts[sport] ?? ''),
      ]),
    )
  }
  if (draft.bricks.on) {
    brief.bricks = options.bricks.flatMap((one) => {
      const kind = draft.bricks.kinds[one.day] ?? ''
      return kind === '' ? [] : [{ day: one.day, kind }]
    })
  }
  if (draft.days.on) {
    brief.days = Object.fromEntries(
      daysWithSports(options).map((one) => {
        const ticked = draft.days.ticked[one.day] ?? []
        return [one.day, one.allowed.filter((sport) => ticked.includes(sport))]
      }),
    )
  }
  if (draft.keys.on) {
    brief.keys = draft.keys.rows.map(({ template, level }): KeySent =>
      level === null ? { template } : { template, level },
    )
  }
  const long = options.long.filter((one) => draft.long[one.sport]?.on)
  if (long.length > 0) {
    brief.long = Object.fromEntries(
      long.map((one) => [one.sport, draft.long[one.sport]!.seconds]),
    )
  }
  if (draft.why !== '') brief.why = draft.why
  return brief
}
