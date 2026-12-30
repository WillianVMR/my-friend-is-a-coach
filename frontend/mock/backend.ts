import type { ServerResponse } from 'node:http'
import type { Plugin } from 'vite'
import { climbsOf, GRADIENT_WINDOW_M, gradientsOf } from './climbs.ts'
import { DRAFT_IT } from './draftIt.ts'
import { readWords, wordedJson } from './words.ts'
import type {
  AccountLanguage,
  ActivityConditions,
  ActivityCopy,
  ApplySent,
  ChangedSession,
  ChangeEntry,
  CoachAbout,
  CommandsApplied,
  CommandSent,
  CommandsPreview,
  EditOptions,
  EditTemplate,
  HistorySession,
  PlanHistory,
  WeekHistory,
  PreviewSent,
  PreviewSide,
  SessionCommand,
  SessionStatus,
  ActivityDetail,
  ActivityOrigin,
  ActivityRoute,
  Recording,
  RecordingState,
  RecordingWork,
  RepeatRow,
  SteadyWork,
  WorkChannel,
  Availability,
  AvailabilityDay,
  AvailabilityOverride,
  AvailabilityOverrides,
  AvailabilitySent,
  Backfill,
  BenchmarkPoint,
  BenchmarkPoints,
  BenchmarkSeries,
  BenchmarkSeriesState,
  Calendar,
  CalendarActivity,
  CalendarEvent,
  CalendarMatch,
  CoachEvent,
  CoachSaid,
  CoachStatus,
  CoachTokens,
  ConversationDetail,
  Conversations,
  CalendarDay,
  CalendarWeek,
  CheckIn,
  CheckInReason,
  CheckInSent,
  ConditionMark,
  ConditionsLog,
  CopyChoice,
  CurvePoint,
  DataCheck,
  DayCheck,
  Deletions,
  Distribution,
  DistributionAim,
  DistributionScope,
  DistributionShares,
  DistributionView,
  DistributionWeek,
  EditViolation,
  EventChanged,
  Feel,
  FileStored,
  FlaggedStretch,
  GoalDiscipline,
  GoalMarker,
  TriathlonFormat,
  TriathlonLegs,
  FlagKind,
  GarminDoor,
  GarminFetchShown,
  GarminTryShown,
  Goal,
  LoadSource,
  MatchKind,
  GoalPriority,
  Goals,
  GoalState,
  HeartRateActivityCheck,
  HeartRateGroup,
  HrWeighting,
  IntervalsConnection,
  IntervalsThresholds,
  LastBackfill,
  LoadDay,
  LoadSeries,
  MarkedSession,
  MarkedSessions,
  Methodologies,
  MethodologyChoice,
  MethodologyDetail,
  MethodologySummary,
  MethodologyTemplate,
  GenerateSent,
  BriefSent,
  PlannedSport,
  NamedTriathlonFormat,
  RaceDay,
  RatingAnswer,
  SaidConditions,
  RaceLeg,
  RaceLegPublished,
  RaceLegToPublish,
  RaceTarget,
  RaceThreshold,
  RaceWarmup,
  WeekBriefOptions,
  WeekBriefSet,
  MissingCase,
  NoTarget,
  Plan,
  FuelAnswer,
  FuelSaid,
  PlannedSessionDetail,
  PlannedZone,
  PlannedWeek,
  PlanSession,
  PlanWeek,
  PlanWeeks,
  StoredPlan,
  PaceCurve,
  PacePoint,
  PowerCurve,
  PowerCurveCheck,
  PacedActivityCheck,
  PracticedSport,
  Preferences,
  PreferencesSent,
  SplitShare,
  BrickKind,
  Bricks,
  Profile,
  PublishChecked,
  PublishRun,
  PublishStatus,
  DriftAnswer,
  DriftField,
  DriftKind,
  OutsideSession,
  SessionOutside,
  RideCheck,
  SeriesName,
  SessionSnapshot,
  SessionCeilingUnchecked,
  SessionDone,
  SessionStep,
  SessionWorkUnmeasured,
  PaceRead,
  ShownDraft,
  ShownAbout,
  ShownMessage,
  ShownSessionsDraft,
  ShownChangesDraft,
  ChangesDraftCommand,
  SessionsDraftSession,
  Sport,
  StreamsBatch,
  SyncCounts,
  SyncRun,
  SyncStatus,
  ProposalCrossCheck,
  ProposalVerdict,
  RunProposalEffort,
  RunProposalVerdict,
  RunThresholdProposal,
  SwimProposalLap,
  SwimProposalVerdict,
  SwimThresholdProposal,
  ThresholdKind,
  ThresholdOf,
  ThresholdProposal,
  ThresholdProposals,
  Thresholds,
  ThresholdsConfirmed,
  ThresholdValue,
  TurnEnded,
  Weekday,
  WeekPlanned,
  SportAmount,
  Compliance,
  ComplianceWeek,
  SessionCounts,
  BandedSignalDay,
  SleepSignalDay,
  Volume,
  WellnessRules,
  WellnessTrend,
  VolumeWeek,
  WindowSport,
  Zone,
} from '../src/api/types.ts'
import type {
  AdaptChange,
  AdaptNote,
  AdaptRule,
  Readiness,
  ReadinessSignal,
  WeekAdaptation,
  WeekFound,
} from '../src/api/types.ts'
import type {
  AdaptationPlanning,
  AdaptationReport,
  AdaptationRun,
  MadeFromAdaptation,
  PlanningNextCase,
  PlanningNothingCase,
} from '../src/api/types.ts'

/**
 * A stand-in backend for looking at the screens: `pnpm dev:mock`.
 *
 * It answers the routes the frontend reads with a year of invented training,
 * so a screen can be looked at, on a phone too, without a database, a login
 * or anybody's real data. Every number below is made up, and none of it
 * follows the formulas of the athlete model: the shapes only have to look
 * like training.
 *
 * It lives outside `src`, is only loaded in Vite's `mock` mode, and never
 * reaches a build.
 */

const DAYS = 400
const WARM_UP_DAYS = 90
const TOLERANCE = 1

/** How much of the combined series each sport stands for, roughly. */
const SHARE: Record<SeriesName, number> = {
  all: 1,
  bike: 0.55,
  run: 0.2,
  swim: 0.2,
  other: 0.05,
}

const round = (value: number) => Math.round(value * 100) / 100

/** The calendar day `back` days before today, as YYYY-MM-DD. */
function dayBefore(back: number): string {
  return new Date(Date.now() - back * 86_400_000).toISOString().slice(0, 10)
}

/** Day `index` of the invented year for one series. */
function loadDay(index: number, sport: SeriesName): LoadDay {
  const share = SHARE[sport]
  // A slow rise with a wave of a few months on it, and a weekly rhythm on top.
  const fitness = share * (22 + index * 0.06 + 6 * Math.sin(index / 38))
  const week = index % 7
  const trained = week !== 0 && week !== 4
  const load = trained ? share * (45 + 30 * Math.abs(Math.sin(index * 1.7))) : 0
  const fatigue =
    fitness + share * (9 * Math.sin(index / 3.4) + (trained ? 4 : -6))
  return {
    day: dayBefore(DAYS - 1 - index),
    load: round(load),
    fitness: round(fitness),
    fatigue: round(fatigue),
    form: round(fitness - fatigue),
    ramp: round(share * (0.42 + 1.1 * Math.cos(index / 38))),
  }
}

function loadSeries(sport: SeriesName): LoadSeries {
  return {
    sport,
    sports: ['all', 'bike', 'other', 'run', 'swim'],
    first_day: dayBefore(DAYS - 1),
    last_day: dayBefore(0),
    days: Array.from({ length: DAYS }, (_, index) => loadDay(index, sport)),
  }
}

function dayCheck(index: number): DayCheck {
  const ours = loadDay(index, 'all')
  const inWarmUp = index < WARM_UP_DAYS
  // Far apart at first, then close. Three days in a row drift out on fatigue.
  const start = inWarmUp ? -18 * Math.exp(-index / 20) : 0
  const fitnessDifference = round(start + 0.12 * Math.sin(index / 11))
  const drift = index >= 300 && index < 303 ? 1.6 : 0
  const fatigueDifference = round(start + 0.25 * Math.sin(index / 5) + drift)
  return {
    day: ours.day,
    in_warm_up: inWarmUp,
    fitness: ours.fitness,
    intervals_fitness: round(ours.fitness - fitnessDifference),
    fitness_difference: fitnessDifference,
    fitness_agrees: Math.abs(fitnessDifference) <= TOLERANCE,
    fatigue: ours.fatigue,
    intervals_fatigue: round(ours.fatigue - fatigueDifference),
    fatigue_difference: fatigueDifference,
    fatigue_agrees: Math.abs(fatigueDifference) <= TOLERANCE,
  }
}

const RIDE_NAMES = [
  'Sweet spot on the trainer',
  'Easy spin',
  'Threshold intervals',
  'Long ride indoors',
  'Short and hard',
]

/** Invented ride number `index`: one every third day, newest first. */
function rideCheck(index: number): RideCheck {
  const watts = 150 + ((index * 37) % 90)
  const load = 35 + ((index * 23) % 70)
  // Close on nearly every ride. Two are off, on purpose.
  const off = index === 7 || index === 40
  const wattsDifference = off ? 3 : index % 9 === 0 ? 1 : 0
  const loadDifference = round(off ? 3.4 : 0.6 * Math.cos(index))
  return {
    day: dayBefore(index * 3 + 1),
    name: RIDE_NAMES[index % RIDE_NAMES.length] ?? null,
    intervals_id: `i${9000000 + index}`,
    normalized_watts: round(watts + wattsDifference + 0.3 * Math.sin(index)),
    intervals_normalized_watts: watts,
    normalized_watts_difference: wattsDifference,
    normalized_watts_agrees: !off,
    load: round(load + loadDifference),
    intervals_load: load,
    load_difference: loadDifference,
    load_agrees: !off,
  }
}

/**
 * Invented run or swim number `index` of the data check, newest first: a run
 * every week from the third day back, a swim every week from the fifth. One
 * of each is off, on purpose; a swim has no name.
 */
function pacedCheck(index: number, sport: 'run' | 'swim'): PacedActivityCheck {
  const run = sport === 'run'
  const theirs = run ? 40 + ((index * 17) % 50) : 25 + ((index * 11) % 20)
  const off = index === (run ? 2 : 4)
  const difference = round(off ? (run ? -4.8 : 3.6) : 0.4 * Math.sin(index))
  return {
    day: dayBefore(index * 7 + (run ? 3 : 5)),
    name: run
      ? index % 2 === 0
        ? 'Easy run'
        : 'Long run'
      : index === 6
        ? null
        : 'Squad swim',
    intervals_id: `i${(run ? 8_800_000 : 8_900_000) + index}`,
    sport,
    load: round(theirs + difference),
    intervals_pace_load: theirs,
    load_difference: difference,
    load_agrees: !off,
  }
}

/**
 * The runs of the grade-adjusted check, newest first. Every one is invented:
 * a factor, our pace on the flat, Intervals.icu's where it sent one, and the
 * loads where it sent a load from pace. Which agree is said here as the
 * server would say it, within 2% for a pace and 3% or 2 points for a load.
 */
const GRADE_ADJUSTED_RUNS: {
  back: number
  name: string | null
  factor: number
  ours: number
  theirs: number | null
  loads: { theirs: number; recorded: number; graded: number } | null
}[] = [
  {
    back: 4,
    name: 'Easy run',
    factor: 1.04,
    ours: 320.51,
    theirs: 318,
    loads: { theirs: 44.2, recorded: 40.1, graded: 43.6 },
  },
  {
    back: 9,
    name: 'Hill repeats',
    factor: 1.11,
    ours: 281.98,
    theirs: 296,
    loads: { theirs: 71.5, recorded: 62.3, graded: 70.9 },
  },
  {
    back: 11,
    name: 'Easy run',
    factor: 1.03,
    ours: 325.24,
    theirs: null,
    loads: { theirs: 39.8, recorded: 37.0, graded: 39.4 },
  },
  {
    back: 18,
    name: null,
    factor: 1.06,
    ours: 309.43,
    theirs: 306.5,
    loads: null,
  },
  {
    back: 25,
    name: 'Trail run on the ridge',
    factor: 1.15,
    ours: 335.65,
    theirs: 331,
    loads: { theirs: 88.0, recorded: 76.2, graded: 84.1 },
  },
]

function gradeAdjustedChecks(scene: Scene): DataCheck['grade_adjusted_pace'] {
  const paceAgrees = (ours: number, theirs: number) =>
    Math.abs(ours - theirs) <= theirs * 0.02
  const loadAgrees = (ours: number, theirs: number) =>
    Math.abs(ours - theirs) <= Math.max(theirs * 0.03, 2)
  // Under `?rides=none` no run was compared, so the empty state can be seen.
  const runs =
    scene === 'none'
      ? []
      : GRADE_ADJUSTED_RUNS.map((run, index) => ({
          day: dayBefore(run.back),
          name: run.name,
          intervals_id: `i${8_700_000 + index}`,
          grade_factor: run.factor,
          grade_adjusted_pace: run.ours,
          intervals_grade_adjusted_pace: run.theirs,
          pace_difference: mapNull(run.theirs, (theirs) =>
            round(run.ours - theirs),
          ),
          pace_agrees: mapNull(run.theirs, (theirs) =>
            paceAgrees(run.ours, theirs),
          ),
          intervals_pace_load: run.loads?.theirs ?? null,
          load_on_recorded_distance: run.loads?.recorded ?? null,
          load_on_recorded_distance_agrees: mapNull(run.loads, (loads) =>
            loadAgrees(loads.recorded, loads.theirs),
          ),
          load_on_graded_distance: run.loads?.graded ?? null,
          load_on_graded_distance_agrees: mapNull(run.loads, (loads) =>
            loadAgrees(loads.graded, loads.theirs),
          ),
        }))
  const countOf = (verdicts: (boolean | null)[]) => {
    const compared = verdicts.filter((one) => one !== null)
    return {
      compared: compared.length,
      agreeing: compared.filter(Boolean).length,
    }
  }
  return {
    pace_tolerance_share: 0.02,
    load_tolerance_share: 0.03,
    load_tolerance_points: 2,
    paces: countOf(runs.map((run) => run.pace_agrees)),
    loads_on_recorded_distance: countOf(
      runs.map((run) => run.load_on_recorded_distance_agrees),
    ),
    loads_on_graded_distance: countOf(
      runs.map((run) => run.load_on_graded_distance_agrees),
    ),
    runs,
  }
}

/** Each group of the heart-rate check: its names, its day of the week, its loads. */
const HEART_RATE_GROUPS: Record<
  HeartRateGroup,
  { names: string[]; back: number; base: number; spread: number }
> = {
  ride_with_power: {
    names: ['Sweet spot on the trainer', 'Threshold intervals'],
    back: 1,
    base: 50,
    spread: 30,
  },
  outdoor_ride: {
    names: ['Long ride with the Saturday group', 'Coffee ride'],
    back: 2,
    base: 90,
    spread: 70,
  },
  run: { names: ['Easy run', 'Long run'], back: 3, base: 40, spread: 50 },
  swim: { names: ['Squad swim'], back: 5, base: 25, spread: 20 },
  other: { names: ['Pilates', 'Strength'], back: 4, base: 10, spread: 8 },
}

/**
 * Invented activity number `index` of one group in the heart-rate check,
 * newest first, one a week. One outdoor ride is off, on purpose, and has no
 * name.
 */
function heartRateCheck(
  index: number,
  group: HeartRateGroup,
): HeartRateActivityCheck {
  const { names, back, base, spread } = HEART_RATE_GROUPS[group]
  const theirs = base + ((index * 13) % spread)
  const off = group === 'outdoor_ride' && index === 1
  const difference = round(off ? -6.2 : 0.5 * Math.sin(index + back))
  return {
    day: dayBefore(index * 7 + back),
    name: off ? null : (names[index % names.length] ?? null),
    intervals_id: `i${8_700_000 + back * 1000 + index}`,
    group,
    load: round(theirs + difference),
    intervals_hr_load: theirs,
    load_difference: difference,
    load_agrees: !off,
  }
}

/**
 * The heart-rate check: nothing is compared until a weighting is chosen, as
 * on the server. With one, invented activities of every group.
 */
function heartRateChecks(weighted: boolean): DataCheck['heart_rate'] {
  const none = { compared: 0, agreeing: 0 }
  const tolerance = { load_tolerance_share: 0.03, load_tolerance_points: 2 }
  if (!weighted) {
    return {
      weighting_set: false,
      ...tolerance,
      rides_with_power: none,
      outdoor_rides: none,
      runs: none,
      swims: none,
      others: none,
      on_other_heart_rates: 0,
      activities: [],
    }
  }
  const of = (group: HeartRateGroup, many: number) =>
    Array.from({ length: many }, (_, index) => heartRateCheck(index, group))
  const groups = {
    rides_with_power: of('ride_with_power', 4),
    outdoor_rides: of('outdoor_ride', 5),
    runs: of('run', 4),
    swims: of('swim', 3),
    others: of('other', 3),
  }
  const countOf = (compared: HeartRateActivityCheck[]) => ({
    compared: compared.length,
    agreeing: compared.filter((one) => one.load_agrees).length,
  })
  return {
    weighting_set: true,
    ...tolerance,
    rides_with_power: countOf(groups.rides_with_power),
    outdoor_rides: countOf(groups.outdoor_rides),
    runs: countOf(groups.runs),
    swims: countOf(groups.swims),
    others: countOf(groups.others),
    // The outdoor rides are on the athlete's own heart rates on the other screens.
    on_other_heart_rates: groups.outdoor_rides.length,
    activities: Object.values(groups)
      .flat()
      .sort((a, b) => b.day.localeCompare(a.day)),
  }
}

function dataCheck(scene: Scene, weighted: boolean): DataCheck {
  const days = Array.from({ length: DAYS }, (_, index) => dayCheck(index))
  const counted = days.filter((day) => !day.in_warm_up)
  const rides = Array.from({ length: 120 }, (_, index) => rideCheck(index))
  // Once an FTP other than the 250 W the invented athlete starts with holds,
  // the rides compared from its first day on carry a load worked out with it.
  const ftp = ftpInForce(scene)
  const onAnotherFtp =
    ftp === null || ftp.value === 250
      ? 0
      : Math.max(1, rides.filter((ride) => ride.day >= ftp.valid_from).length)
  // Under `?rides=none` no run was compared, so the empty state can be seen.
  const runs =
    scene === 'none'
      ? []
      : Array.from({ length: 6 }, (_, index) => pacedCheck(index, 'run'))
  const swims = Array.from({ length: 9 }, (_, index) =>
    pacedCheck(index, 'swim'),
  )
  const countOf = (compared: PacedActivityCheck[]) => ({
    compared: compared.length,
    agreeing: compared.filter((one) => one.load_agrees).length,
  })
  const agreement = (agreeing: number) => ({
    compared: counted.length,
    agreeing,
    met: counted.length > 0 && agreeing === counted.length,
  })
  return {
    model_version: 1,
    load_sources: { ours: 134, total: 269 },
    daily: {
      tolerance: TOLERANCE,
      warm_up_days: WARM_UP_DAYS,
      fitness: agreement(counted.filter((day) => day.fitness_agrees).length),
      fatigue: agreement(counted.filter((day) => day.fatigue_agrees).length),
      days,
    },
    rides: {
      normalized_power_tolerance_watts: 1,
      load_tolerance_share: 0.03,
      load_tolerance_points: 2,
      load_required_share: 0.95,
      normalized_power: {
        compared: rides.length,
        agreeing: rides.filter((ride) => ride.normalized_watts_agrees).length,
      },
      load: {
        compared: rides.length,
        agreeing: rides.filter((ride) => ride.load_agrees).length,
        met: true,
      },
      rides_on_another_ftp: onAnotherFtp,
      rides,
    },
    runs_and_swims: {
      load_tolerance_share: 0.03,
      load_tolerance_points: 2,
      runs: countOf(runs),
      swims: countOf(swims),
      // The runs are worked out with the athlete's own threshold pace on the
      // other screens, and the swims with Intervals.icu's CSS.
      on_another_threshold: runs.length,
      activities: [...runs, ...swims].sort((a, b) =>
        b.day.localeCompare(a.day),
      ),
    },
    grade_adjusted_pace: gradeAdjustedChecks(scene),
    heart_rate: heartRateChecks(weighted),
  }
}

/** The durations a ride's curve is kept at, up to three hours. */
const DURATIONS = [
  5, 6, 8, 10, 12, 15, 20, 25, 30, 40, 50, 60, 75, 90, 120, 150, 180, 240, 300,
  360, 420, 480, 600, 720, 900, 1200, 1500, 1800, 2400, 3000, 3600, 4500, 5400,
  7200, 9000, 10800,
]

/**
 * An invented power at a length of time: high for seconds, through the efforts
 * Settings shows (`EFFORTS`) from 3 to 15 minutes, through the best 20
 * minutes, and flattening over the hours.
 */
function wattsHeld(seconds: number, criticalPower: number, best: number) {
  if (seconds >= 1200) return best * (seconds / 1200) ** -0.07
  const effort = effortsOf(criticalPower).find((one) => one.seconds === seconds)
  if (effort !== undefined) return effort.watts
  const later = seconds + 28 * (1 - seconds / 180)
  return (criticalPower / 258) * (258 + W_PRIME / later)
}

/** An invented curve, as a share of the default scene's. */
function curvePoints(
  scale: number,
  longest: number,
  back: number,
  criticalPower = 258,
  best = 276,
): CurvePoint[] {
  return DURATIONS.filter((seconds) => seconds <= longest).map(
    (seconds, index) => ({
      seconds,
      // A little more for short efforts on the earlier period, so the lines cross.
      watts: round(
        scale *
          wattsHeld(seconds, criticalPower, best) *
          (scale < 1 && seconds < 30 ? 1.07 : 1),
      ),
      day: dayBefore(back + ((index * 7) % 80)),
    }),
  )
}

/**
 * The best power by length of time, with the critical power of the efforts
 * Settings shows in the same scene of the rides: `/statistics?rides=below` has
 * too few of them for one, and `/statistics?rides=none` has no ride at all in
 * the last 90 days (the list is above `SCENES`).
 */
function powerCurve(scene: Scene): PowerCurve {
  const { best, criticalPower } = RIDES[scene]
  const lastDays = { first_day: dayBefore(89), last_day: dayBefore(0) }
  return {
    today: dayBefore(0),
    curves: [
      {
        window: 'last_90_days',
        ...lastDays,
        rides: scene === 'none' ? 0 : 35,
        points:
          scene === 'none'
            ? []
            : curvePoints(
                1,
                best === null ? 900 : 5400,
                2,
                criticalPower ?? undefined,
                best ?? undefined,
              ),
      },
      {
        window: 'previous_90_days',
        first_day: dayBefore(179),
        last_day: dayBefore(90),
        rides: 26,
        points: curvePoints(0.9, 3600, 92),
      },
      {
        window: 'all_time',
        first_day: null,
        last_day: null,
        rides: 134,
        points: curvePoints(1.08, 10800, 200),
      },
    ],
    critical_power: {
      ...lastDays,
      fit: mapNull(criticalPower, (watts) => {
        const work = (W_PRIME * watts) / 258
        const efforts = effortsOf(watts)
        return {
          watts,
          w_prime_joules: Math.round(work),
          efforts,
          fitted: efforts.map(({ seconds }) => ({
            seconds,
            watts: Math.round(watts + work / seconds),
          })),
        }
      }),
      no_fit:
        criticalPower === null
          ? 'Your rides with power of the last 90 days do not reach 3 of the durations from 3 to 15 minutes, one of them 5 minutes or less and one 12 minutes or more, so there is no critical power to show'
          : null,
    },
  }
}

/** A distance in a time, with the pace the server works out from it. */
const pacePoint = (
  seconds: number,
  metres: number,
  back: number,
): PacePoint => ({
  seconds,
  metres: round(metres),
  pace: Math.floor((seconds * 1000) / metres + 0.5),
  day: dayBefore(back),
})

/**
 * The runs' pace curve, with the critical speed of the efforts Settings shows
 * in the same scene of the runs (the list is above `RUN_SCENES`):
 *
 *   /statistics               both forms and the fitted curve
 *   /statistics?runs=none     too few efforts for a fit, and one run waits
 *   /statistics?runs=unread   no run read yet at all, and two wait
 */
function paceCurve(scene: RunScene): PaceCurve {
  const { runs, waiting } = RUNS_READ[scene]
  const lastDays = { first_day: dayBefore(89), last_day: dayBefore(0) }
  const last = runEffortsOf(scene).map((one) => ({
    seconds: one.duration_seconds,
    metres: one.distance_m,
    day: one.day,
  }))
  const older = (
    start: number,
    speed: number,
    longest: number,
    back: number,
  ) =>
    scene === 'unread'
      ? []
      : RUN_EFFORTS.filter(([seconds]) => seconds <= longest).map(
          ([seconds], index) =>
            pacePoint(seconds, start + speed * seconds, back + index * 3),
        )
  const lastFlat = last.map(({ seconds, metres, day }) => ({
    ...pacePoint(seconds, metres, 0),
    day,
  }))
  const before = older(180, 3.82, 1500, 100)
  // The best of everything: an older best at the short end, the last 90 days' after it.
  const all = older(236, 3.93, 1800, 210).map((one) => {
    const newer = lastFlat.find((each) => each.seconds === one.seconds)
    return newer !== undefined && newer.metres > one.metres ? newer : one
  })
  // A hill costs some of it, a little more in the longer efforts.
  const recorded = (points: PacePoint[]) =>
    points.map((one, index) => ({
      ...pacePoint(one.seconds, one.metres * (0.99 - index * 0.0015), 0),
      day: one.day,
    }))
  return {
    today: dayBefore(0),
    curves: [
      {
        window: 'last_90_days',
        ...lastDays,
        runs,
        flat: lastFlat,
        recorded: recorded(lastFlat),
      },
      {
        window: 'previous_90_days',
        first_day: dayBefore(179),
        last_day: dayBefore(90),
        runs: before.length === 0 ? 0 : 9,
        flat: before,
        recorded: recorded(before),
      },
      {
        window: 'all_time',
        first_day: null,
        last_day: null,
        runs: all.length === 0 ? 0 : 41,
        flat: all,
        recorded: recorded(all),
      },
    ],
    critical_speed: {
      ...lastDays,
      fit: mapNull(RUN_PACES[scene], (pace) => {
        const over = (RUN_D_PRIME * 250) / pace
        return {
          pace,
          d_prime_metres: Math.round(over),
          efforts: lastFlat,
          fitted: lastFlat.map(({ seconds }) => {
            const { day: _day, ...point } = pacePoint(
              seconds,
              over + (seconds * 1000) / pace,
              0,
            )
            return point
          }),
        }
      }),
      no_fit: RUN_NO_FIT[scene]?.no_fit ?? null,
      why: RUN_NO_FIT[scene]?.why ?? null,
    },
    waiting,
  }
}

// --- the volume by week (Statistics) ----------------------------------------------------------

/** Of each sport, in the server's order: its minutes and activities a week, and its load an hour. */
const VOLUME_SPORTS = [
  { sport: 'bike', minutes: 280, each: 3, anHour: 52 },
  { sport: 'run', minutes: 135, each: 3, anHour: 61 },
  { sport: 'swim', minutes: 90, each: 2, anHour: 44 },
  { sport: 'other', minutes: 45, each: 1, anHour: 24 },
] as const

/** How many weeks a plan generated, the one under way included. */
const PLANNED_WEEKS = 10
/** A holiday: nothing trained, so a week of zeros is seen too. */
const NOTHING_TRAINED = 19

/** How many weeks ago strength was taken up: none before. */
const STRENGTH_WEEKS = 14
/** Of strength: the minutes of a session, and its load an hour. */
const STRENGTH_SESSION = { minutes: 40, anHour: 22 }

/** One or two strength sessions in a recent week, one of the weeks missed. */
function strengthOf(back: number): SportAmount {
  const none = back >= STRENGTH_WEEKS || back === 6
  const activities = none ? 0 : back === 0 || back % 4 === 1 ? 1 : 2
  const minutes = activities * (STRENGTH_SESSION.minutes + (back % 3) * 5)
  return {
    sport: 'strength',
    activities,
    seconds: minutes * 60,
    load: round((minutes / 60) * STRENGTH_SESSION.anHour),
  }
}

/**
 * What each sport adds up to in the invented week `back` weeks before the one under way, in the
 * server's order: strength before the other sports.
 */
function volumeOf(back: number): SportAmount[] {
  // A year that grows, a lighter week every fourth, and the first half of this one.
  const size =
    (1.1 - back * 0.008) *
    (back % 4 === 1 ? 0.65 : 1) *
    (back === 0 ? 0.5 : back === NOTHING_TRAINED ? 0 : 1)
  const amounts = VOLUME_SPORTS.map(
    ({ sport, minutes, each, anHour }, index) => {
      const wave = 1 + 0.18 * Math.sin(back * 1.7 + index * 2.1)
      // A little of another sport, and only now and then.
      const now = sport === 'other' && back % 3 !== 0 ? 0 : 1
      const whole = Math.round(minutes * size * wave * now)
      return {
        sport,
        activities: whole === 0 ? 0 : back === 0 ? 1 : each,
        seconds: whole * 60,
        load: round((whole / 60) * anHour),
      }
    },
  )
  return [...amounts.slice(0, -1), strengthOf(back), ...amounts.slice(-1)]
}

const addedUp = (amounts: { seconds: number; load: number }[]) => ({
  seconds: amounts.reduce((sum, one) => sum + one.seconds, 0),
  load: round(amounts.reduce((sum, one) => sum + one.load, 0)),
})

/** How many workouts of the log are marked in the `weeks` weeks that end with the one `back` ago. */
function markedIn(
  log: MarkedSession[],
  back: number,
  weeks: number,
): MarkedSessions {
  const last = daysAfter(mondayOf(dayBefore(0)), 6 - 7 * back)
  const first = daysAfter(last, 1 - 7 * weeks)
  const held = log.filter((one) => one.day >= first && one.day <= last)
  return {
    hot: held.filter((one) => one.hot.marked).length,
    at_altitude: held.filter((one) => one.at_altitude.marked).length,
  }
}

/** The invented week `back` weeks before the one under way. */
function volumeWeek(back: number, log: MarkedSession[] = []): VolumeWeek {
  const monday = daysAfter(mondayOf(dayBefore(0)), -7 * back)
  const bySport = volumeOf(back)
  const four = [0, 1, 2, 3].map((before) => volumeOf(back + before))
  const averages = bySport.map(({ sport }, index) => {
    const sums = addedUp(four.map((week) => week[index]!))
    return {
      sport,
      seconds: Math.round(sums.seconds / 4),
      load: round(sums.load / 4),
    }
  })
  const plannedMinutes = back % 4 === 1 ? 390 : 570 - back * 5
  return {
    first_day: monday,
    last_day: daysAfter(monday, 6),
    under_way: back === 0,
    activities: bySport.reduce((sum, one) => sum + one.activities, 0),
    ...addedUp(bySport),
    by_sport: bySport,
    planned:
      back < PLANNED_WEEKS
        ? {
            sessions: 8,
            seconds: plannedMinutes * 60,
            load: round((plannedMinutes / 60) * 51),
          }
        : null,
    marked: markedIn(log, back, 1),
    four_weeks: {
      ...addedUp(averages),
      by_sport: averages,
      marked: markedIn(log, back, 4),
    },
  }
}

function volume(weeks: number, log: MarkedSession[]): Volume {
  return {
    today: dayBefore(0),
    // Every period holds the recent weeks, and so strength.
    sports: volumeOf(0).map((one) => one.sport),
    weeks: Array.from({ length: weeks }, (_, index) =>
      volumeWeek(weeks - 1 - index, log),
    ),
  }
}

// --- the sessions done as planned (Statistics) ------------------------------------------------

/** How many sessions of a week have each class, those done as planned first. */
type Classes = Pick<
  SessionCounts,
  'done_as_planned' | 'partial' | 'exceeded' | 'missed' | 'open'
>

const classes = (
  done_as_planned: number,
  others: Partial<Omit<Classes, 'done_as_planned'>> = {},
): Classes => ({
  done_as_planned,
  partial: 0,
  exceeded: 0,
  missed: 0,
  open: 0,
  ...others,
})

/**
 * The generated weeks, the one under way first, one for each of `PLANNED_WEEKS`:
 * the classes of their eight sessions, those of the three key ones among them,
 * and the activities of no session.
 */
const COMPLIANCE_WEEKS: [all: Classes, key: Classes, unplanned: number][] = [
  [classes(3, { open: 5 }), classes(1, { open: 2 }), 0],
  [classes(7, { partial: 1 }), classes(3), 1],
  [classes(6, { exceeded: 1, missed: 1 }), classes(2, { exceeded: 1 }), 0],
  [classes(8), classes(3), 0],
  [classes(5, { partial: 1, missed: 2 }), classes(2, { missed: 1 }), 2],
  // One done with nothing to judge it by, so still open in a week gone by.
  [classes(6, { partial: 1, open: 1 }), classes(3), 0],
  [classes(7, { exceeded: 1 }), classes(2, { exceeded: 1 }), 1],
  [classes(6, { partial: 2 }), classes(2, { partial: 1 }), 0],
  [classes(7, { missed: 1 }), classes(3), 0],
  [
    classes(4, { partial: 1, exceeded: 1, missed: 2 }),
    classes(1, { partial: 1, missed: 1 }),
    1,
  ],
]

/** The counts of one week or of several, added up; null with none. */
function sessionCounts(weeks: Classes[]): SessionCounts | null {
  if (weeks.length === 0) return null
  const sum = (one: keyof Classes) =>
    weeks.reduce((total, week) => total + week[one], 0)
  const added = classes(sum('done_as_planned'), {
    partial: sum('partial'),
    exceeded: sum('exceeded'),
    missed: sum('missed'),
    open: sum('open'),
  })
  const judged =
    added.done_as_planned + added.partial + added.exceeded + added.missed
  return {
    planned: judged + added.open,
    ...added,
    judged,
    share: judged === 0 ? null : added.done_as_planned / judged,
  }
}

/** The invented week `back` weeks before the one under way. */
function complianceWeek(back: number, log: MarkedSession[]): ComplianceWeek {
  const monday = daysAfter(mondayOf(dayBefore(0)), -7 * back)
  const counted = (weeks: typeof COMPLIANCE_WEEKS, bars: number) => ({
    sessions: sessionCounts(weeks.map(([all]) => all)),
    key: sessionCounts(weeks.map(([, key]) => key)),
    unplanned: weeks.reduce((sum, [, , unplanned]) => sum + unplanned, 0),
    marked: markedIn(log, back, bars),
  })
  return {
    first_day: monday,
    last_day: daysAfter(monday, 6),
    under_way: back === 0,
    ...counted(COMPLIANCE_WEEKS.slice(back, back + 1), 1),
    four_weeks: counted(COMPLIANCE_WEEKS.slice(back, back + 4), 4),
  }
}

function compliance(weeks: number, log: MarkedSession[]): Compliance {
  return {
    today: dayBefore(0),
    weeks: Array.from({ length: weeks }, (_, index) =>
      complianceWeek(weeks - 1 - index, log),
    ),
  }
}

// --- the time in the three zones (Statistics) ------------------------------------------------

type InZones = DistributionShares
type LeftOutHere = DistributionScope['left_out'][number]['reason']

const ZONED = ['bike', 'run', 'swim'] as const

/** In the server's order. */
const LEFT_OUT_REASONS: LeftOutHere[] = [
  'no_recording',
  'no_power',
  'no_pace',
  'no_laps',
  'no_heart_rate',
  'no_threshold',
  'not_worked_out',
  'nothing_counted',
]

/** How each sport's time is spread, by the way it is counted, and how much of it is counted. */
const SPREAD: Record<
  DistributionWay,
  Record<(typeof ZONED)[number], InZones & { counted: number }>
> = {
  power_pace: {
    bike: { low: 0.84, moderate: 0.1, high: 0.06, counted: 0.97 },
    run: { low: 0.86, moderate: 0.09, high: 0.05, counted: 0.96 },
    swim: { low: 0.62, moderate: 0.27, high: 0.11, counted: 0.84 },
  },
  heart_rate: {
    bike: { low: 0.89, moderate: 0.09, high: 0.02, counted: 0.97 },
    run: { low: 0.81, moderate: 0.16, high: 0.03, counted: 0.98 },
    swim: { low: 0.76, moderate: 0.21, high: 0.03, counted: 0.95 },
  },
}

type DistributionWay = 'power_pace' | 'heart_rate'

/**
 * The activities left out, by how many weeks back: so many of a sport's, and why.
 * Every reason is there. By power and pace the weeks 2 and 6 back are thin and the
 * week 13 back has nothing counted; by heart rate the week 5 back is thin. A swim
 * with no laps to read is one in open water; a pool swim whose laps a sync will
 * still fetch is not worked out yet, as in the week under way.
 */
const LEFT_OUT_WEEKS: Record<
  DistributionWay,
  Record<number, [(typeof ZONED)[number], LeftOutHere, number][]>
> = {
  power_pace: {
    0: [['swim', 'not_worked_out', 1]],
    1: [['run', 'no_pace', 1]],
    2: [
      ['bike', 'no_power', 2],
      ['swim', 'no_laps', 1],
    ],
    4: [['run', 'no_threshold', 1]],
    6: [['bike', 'no_recording', 1]],
    8: [['swim', 'nothing_counted', 1]],
    13: [
      ['bike', 'no_power', 3],
      ['run', 'no_pace', 3],
      ['swim', 'no_laps', 2],
    ],
  },
  heart_rate: {
    3: [['swim', 'no_heart_rate', 2]],
    5: [
      ['bike', 'no_heart_rate', 1],
      ['swim', 'no_heart_rate', 2],
    ],
    6: [['bike', 'no_recording', 1]],
  },
}

/** From this many weeks back on, the thresholds are those of Intervals.icu. */
const THRESHOLDS_CONFIRMED = 7

const aimOf = (zones: [target: number, min: number, max: number][]) =>
  ({
    zones: (['low', 'moderate', 'high'] as const).map((zone, index) => {
      const [target, min, max] = zones[index]!
      return { zone, target, min, max }
    }),
    marks: [zones[0]![0], round(zones[0]![0] + zones[1]![0])],
  }) satisfies DistributionAim

const BUILD_AIM = aimOf([
  [0.82, 0.72, 0.92],
  [0.12, 0.04, 0.2],
  [0.06, 0.02, 0.12],
])
const BASE_AIM = aimOf([
  [0.93, 0.85, 0.97],
  [0, 0, 0.05],
  [0.07, 0.03, 0.15],
])

const NO_PLAN_NO_AIM = 'No plan was generated for this week, so it has no aim.'
const NOT_ONE_AIM = 'These four weeks do not share one aim.'
const HEART_RATE_NO_AIM =
  'A plan counts time by the targets of its steps, which may be power, pace or heart rate, so the plan and its aim are shown only beside the view by power and pace.'

/**
 * A week's aim: five weeks of one phase, four of the phase before, the first
 * planned week with a file that has changed since, and none before it. So the
 * four weeks ending this week, last week and five weeks ago share one aim.
 */
function aimIn(back: number): Pick<DistributionWeek, 'aim' | 'no_aim'> {
  if (back >= PLANNED_WEEKS) {
    return { aim: null, no_aim: { case: 'no_plan', sentence: NO_PLAN_NO_AIM } }
  }
  if (back === PLANNED_WEEKS - 1) {
    return {
      aim: null,
      no_aim: {
        case: 'changed',
        sentence:
          'The methodology file has changed since this week was planned, so its target is not shown.',
      },
    }
  }
  return { aim: back < 5 ? BUILD_AIM : BASE_AIM, no_aim: null }
}

/** So many seconds spread over the zones, whole and adding up. */
function spreadOver(seconds: number, shares: InZones): InZones {
  const moderate = Math.round(seconds * shares.moderate)
  const high = Math.round(seconds * shares.high)
  return { low: seconds - moderate - high, moderate, high }
}

const inAll = ({ low, moderate, high }: InZones) => low + moderate + high

function sharesOf(zones: InZones): InZones | null {
  const total = inAll(zones)
  if (total === 0) return null
  const share = (seconds: number) =>
    Math.round((seconds / total) * 1_000_000) / 1_000_000
  return {
    low: share(zones.low),
    moderate: share(zones.moderate),
    high: share(zones.high),
  }
}

const addedZones = (each: InZones[]): InZones => ({
  low: each.reduce((sum, one) => sum + one.low, 0),
  moderate: each.reduce((sum, one) => sum + one.moderate, 0),
  high: each.reduce((sum, one) => sum + one.high, 0),
})

/** What one way counts of one sport in one week. */
function scopeOf(
  back: number,
  way: DistributionWay,
  sport: (typeof ZONED)[number],
): DistributionScope {
  const { seconds, activities } = volumeOf(back).find(
    (one) => one.sport === sport,
  )!
  const left = (LEFT_OUT_WEEKS[way][back] ?? []).filter(
    ([of]) => of === sport && activities > 0,
  )
  const out = left.reduce((sum, [, , count]) => sum + count, 0)
  const outSeconds = Math.round((seconds * out) / Math.max(1, activities))
  const { counted, ...usual } = SPREAD[way][sport]
  // The weeks differ a little, and an easy week is easier.
  const harder =
    (back % 4 === 1 ? 0.6 : 1) *
    (1 + 0.35 * Math.sin(back * 2.3 + sport.length))
  const zones = spreadOver(Math.round((seconds - outSeconds) * counted), {
    low: 0,
    moderate: usual.moderate * harder,
    high: usual.high * harder,
  })
  return {
    scope: sport,
    ...zones,
    counted_seconds: inAll(zones),
    of_seconds: seconds,
    shares: sharesOf(zones),
    activities: activities - out,
    on_intervals: back >= THRESHOLDS_CONFIRMED ? activities - out : 0,
    left_out: left.map(([, reason, count]) => ({
      reason,
      activities: count,
      seconds: outSeconds,
    })),
    thin: inAll(zones) < 0.8 * seconds,
  }
}

/** Scopes of several sports, or of several weeks, added up as one. */
function addedScopes(
  scope: DistributionScope['scope'],
  each: DistributionScope[],
): DistributionScope {
  const zones = addedZones(each)
  const sum = (of: (one: DistributionScope) => number) =>
    each.reduce((total, one) => total + of(one), 0)
  const of_seconds = sum((one) => one.of_seconds)
  return {
    scope,
    ...zones,
    counted_seconds: inAll(zones),
    of_seconds,
    shares: sharesOf(zones),
    activities: sum((one) => one.activities),
    on_intervals: sum((one) => one.on_intervals),
    left_out: LEFT_OUT_REASONS.flatMap((reason) => {
      const why = each
        .flatMap((one) => one.left_out)
        .filter((one) => one.reason === reason)
      return why.length === 0
        ? []
        : [
            {
              reason,
              activities: why.reduce((total, one) => total + one.activities, 0),
              seconds: why.reduce((total, one) => total + one.seconds, 0),
            },
          ]
    }),
    thin: inAll(zones) < 0.8 * of_seconds,
  }
}

/** One way of counting the weeks given, added up. */
function wayOf(backs: number[], way: DistributionWay): DistributionView {
  const sports = ZONED.map((sport) =>
    addedScopes(
      sport,
      backs.map((back) => scopeOf(back, way, sport)),
    ),
  )
  return { scopes: [addedScopes('all', sports), ...sports] }
}

/** What the generated weeks among these planned: the hours Volume gives, by sport. */
function plannedIn(backs: number[]): DistributionWeek['planned'] {
  const weeks = backs.filter((back) => back < PLANNED_WEEKS)
  if (weeks.length === 0) return []
  const parts = { bike: 0.55, run: 0.27, swim: 0.18 }
  const sports = ZONED.map((sport) => ({
    scope: sport,
    ...addedZones(
      weeks.map((back) =>
        spreadOver(
          Math.round((volumeWeek(back).planned!.seconds * parts[sport]) / 60) *
            60,
          back < 5
            ? { low: 0.83, moderate: 0.11, high: 0.06 }
            : { low: 0.92, moderate: 0, high: 0.08 },
        ),
      ),
    ),
  }))
  return [{ scope: 'all' as const, ...addedZones(sports) }, ...sports].map(
    (one) => ({ ...one, seconds: inAll(one), shares: sharesOf(one)! }),
  )
}

/** The server's sentence of a week or of four, once a workout in them is marked. */
const heartRateNote = ({ hot, at_altitude }: MarkedSessions) =>
  hot + at_altitude === 0
    ? null
    : 'Heart rate reads higher in heat and at altitude, so this view counts the work as harder than it was.'

/** The invented week `back` weeks before the one under way. */
function distributionWeek(
  back: number,
  log: MarkedSession[],
): DistributionWeek {
  const marked = markedIn(log, back, 1)
  const markedInFour = markedIn(log, back, 4)
  const monday = daysAfter(mondayOf(dayBefore(0)), -7 * back)
  const four = [back, back + 1, back + 2, back + 3]
  // Strength is one of the other sports here: only Volume tells it apart.
  const others = volumeOf(back).filter(
    (one) => one.sport === 'other' || one.sport === 'strength',
  )
  const { aim } = aimIn(back)
  const shared = four.every((one) => aimIn(one).aim === aim) ? aim : null
  return {
    first_day: monday,
    last_day: daysAfter(monday, 6),
    under_way: back === 0,
    other: {
      activities: others.reduce((sum, one) => sum + one.activities, 0),
      seconds: others.reduce((sum, one) => sum + one.seconds, 0),
    },
    power_pace: wayOf([back], 'power_pace'),
    heart_rate: wayOf([back], 'heart_rate'),
    planned: plannedIn([back]),
    ...aimIn(back),
    marked,
    heart_rate_note: heartRateNote(marked),
    four_weeks: {
      power_pace: wayOf(four, 'power_pace'),
      heart_rate: wayOf(four, 'heart_rate'),
      planned: plannedIn(four),
      aim: shared,
      no_aim:
        shared === null ? { case: 'not_one_aim', sentence: NOT_ONE_AIM } : null,
      marked: markedInFour,
      heart_rate_note: heartRateNote(markedInFour),
    },
  }
}

function distribution(weeks: number, log: MarkedSession[]): Distribution {
  return {
    today: dayBefore(0),
    sports: [...ZONED],
    boundaries: {
      ftp_low_up_to: 0.75,
      ftp_moderate_up_to: 1,
      pace_low_up_to: 0.88,
      pace_moderate_up_to: 1,
      lthr_low_under: 0.9,
      lthr_moderate_under: 1,
      css_low_above_seconds: 6,
      css_high_under_seconds: 0,
    },
    heart_rate_no_aim: HEART_RATE_NO_AIM,
    weeks: Array.from({ length: weeks }, (_, index) =>
      distributionWeek(weeks - 1 - index, log),
    ),
  }
}

// --- the recovery signals (Statistics) -------------------------------------------------------

/*
 * An invented year of nights, counted back from today, 0 being today:
 *   350         the first night recorded; before it there is none, and up to about 330
 *               no usual range and no average of sleep (choose 1 year)
 *   116 to 121  six nights not recorded, so the 7-day average breaks (6 months)
 *   26 to 38    HRV low: flagged on some of those days
 *   24 to 33    resting heart rate high: flagged on some of those days
 *   9, 47, 71   a short night, flagged for sleep
 *   and one night in 23, from the 13th back, not recorded
 * The day after a workout marked at altitude says so (see the log below, by
 * `?conditions-log=`).
 */
const FIRST_NIGHT = 350
const SHORT_NIGHTS = [9, 47, 71]
const WELLNESS_RULES: WellnessRules = {
  baseline_days: 60,
  sleep_baseline_days: 30,
  baseline_least: 21,
  recent_days: 7,
  recent_least: 4,
  band_deviations: 1,
  sleep_shortfall_minutes: 90,
}

interface Night {
  hrv: number
  resting_hr: number
  sleep: number
}

const toOneDecimal = (value: number) => Math.round(value * 10) / 10
const between = (back: number, from: number, to: number) =>
  back >= from && back <= to

/** What the watch recorded of the night `back` days before today, if it did. */
function nightOf(back: number): Night | null {
  if (
    back < 0 ||
    back > FIRST_NIGHT ||
    back % 23 === 13 ||
    between(back, 116, 121)
  ) {
    return null
  }
  // Two waves that do not repeat together, for a night unlike the one before.
  const uneven = (by: number) =>
    0.6 * Math.sin(back * 2.4 + by) + 0.4 * Math.sin(back * 5.3 + 2 * by)
  return {
    // With the decimals some watches send.
    hrv:
      61 +
      3 * Math.sin(back / 40) +
      7 * uneven(1) -
      (between(back, 26, 38) ? 11 : 0),
    resting_hr: Math.round(
      49 -
        Math.sin(back / 45) +
        2 * uneven(3) +
        (between(back, 24, 33) ? 4 : 0),
    ),
    sleep:
      60 *
      Math.round(
        SHORT_NIGHTS.includes(back) ? 318 : 455 + 38 * uneven(5) + (back % 7),
      ),
  }
}

/** The values recorded of the nights from `newest` to `oldest` days back. */
const nightsOf = (
  signal: keyof Night,
  newest: number,
  oldest: number,
): number[] =>
  Array.from(
    { length: oldest - newest + 1 },
    (_, index) => nightOf(newest + index)?.[signal],
  ).filter((value) => value !== undefined)

const meanOf = (values: number[]) =>
  values.reduce((sum, one) => sum + one, 0) / values.length

/** One of the two signals held against a range, HRV on its logarithm. */
function bandedOn(back: number, signal: 'hrv' | 'resting_hr'): BandedSignalDay {
  const inward = signal === 'hrv' ? Math.log : (value: number) => value
  const outward = signal === 'hrv' ? Math.exp : (value: number) => value
  const rules = WELLNESS_RULES
  const recent = nightsOf(signal, back, back + rules.recent_days - 1).map(
    inward,
  )
  const before = nightsOf(signal, back + 1, back + rules.baseline_days).map(
    inward,
  )
  const average = recent.length < rules.recent_least ? null : meanOf(recent)
  let range: { low: number; high: number } | null = null
  if (before.length >= rules.baseline_least) {
    const middle = meanOf(before)
    const deviation = Math.sqrt(
      before.reduce((sum, one) => sum + (one - middle) ** 2, 0) /
        (before.length - 1),
    )
    range = { low: middle - deviation, high: middle + deviation }
  }
  return {
    value: nightOf(back)?.[signal] ?? null,
    recent: average === null ? null : toOneDecimal(outward(average)),
    low: range && toOneDecimal(outward(range.low)),
    high: range && toOneDecimal(outward(range.high)),
    state:
      average === null || range === null
        ? 'not_enough_data'
        : (signal === 'hrv' ? average < range.low : average > range.high)
          ? 'flagged'
          : 'fine',
  }
}

function sleepOn(back: number): SleepSignalDay {
  const { sleep_baseline_days, baseline_least, sleep_shortfall_minutes } =
    WELLNESS_RULES
  const seconds = nightOf(back)?.sleep ?? null
  const before = nightsOf('sleep', back + 1, back + sleep_baseline_days)
  const usual =
    before.length < baseline_least ? null : Math.round(meanOf(before))
  const under = usual === null ? null : usual - sleep_shortfall_minutes * 60
  return {
    seconds,
    usual,
    short_under: under,
    state:
      seconds === null || under === null
        ? 'not_enough_data'
        : seconds < under
          ? 'flagged'
          : 'fine',
  }
}

function wellnessTrend(days: number, log: MarkedSession[]): WellnessTrend {
  const atAltitude = new Set(
    log.filter((one) => one.at_altitude.marked).map((one) => one.day),
  )
  return {
    today: dayBefore(0),
    label: 'Decision support, not a medical judgment.',
    flagged: {
      hrv: 'HRV below your usual range.',
      resting_hr: 'Resting heart rate above your usual range.',
      sleep: 'Sleep more than 90 minutes below your usual.',
    },
    not_enough: {
      baseline: 'Not enough data yet: a signal needs 21 days.',
      recent:
        'Not enough nights for an average: it needs 4 of the 7 that end with this one.',
    },
    rules: WELLNESS_RULES,
    after_altitude: 'The day before held a session marked at altitude.',
    days: Array.from({ length: days }, (_, index) => {
      const back = days - 1 - index
      return {
        day: dayBefore(back),
        hrv: bandedOn(back, 'hrv'),
        resting_hr: bandedOn(back, 'resting_hr'),
        sleep: sleepOn(back),
        after_altitude: atAltitude.has(dayBefore(back + 1)),
      }
    }),
  }
}

/** The check of the curve: close everywhere, and one ride a little off at an hour. */
function powerCurveCheck(): PowerCurveCheck {
  const checked = [5, 60, 300, 1200, 3600]
  const best = curvePoints(1.08, 10800, 200).filter((point) =>
    checked.includes(point.seconds),
  )
  return {
    tolerance_share: 0.01,
    met: true,
    durations: best.map((point, index) => ({
      seconds: point.seconds,
      ours: point.watts,
      intervals: Math.round(point.watts),
      difference: round(point.watts - Math.round(point.watts)),
      agrees: true,
      rides_compared: [134, 134, 133, 131, 50][index] ?? 0,
      rides_agreeing: [134, 134, 133, 131, 49][index] ?? 0,
    })),
    rides_outside: [
      {
        day: dayBefore(64),
        name: 'Long ride indoors',
        intervals_id: 'i9000021',
        values: [
          {
            seconds: 5,
            ours: 512.4,
            intervals: 512,
            difference: 0.4,
            agrees: true,
          },
          {
            seconds: 60,
            ours: 301.2,
            intervals: 301,
            difference: 0.2,
            agrees: true,
          },
          {
            seconds: 300,
            ours: 228.7,
            intervals: 229,
            difference: -0.3,
            agrees: true,
          },
          {
            seconds: 1200,
            ours: 201.5,
            intervals: 201,
            difference: 0.5,
            agrees: true,
          },
          {
            seconds: 3600,
            ours: 176.2,
            intervals: 180,
            difference: -3.8,
            agrees: false,
          },
        ],
      },
    ],
    // One ride with a spike in its power: ours counts it as no power.
    rides_set_aside: [
      {
        day: dayBefore(118),
        name: 'Sprints with a faulty reading',
        intervals_id: 'i9000013',
        values: [
          {
            seconds: 5,
            ours: 584.0,
            intervals: 2940,
            difference: -2356.0,
            agrees: false,
          },
          {
            seconds: 60,
            ours: 322.5,
            intervals: 361,
            difference: -38.5,
            agrees: false,
          },
        ],
      },
    ],
  }
}

// --- sync: the one part of the stand-in that remembers anything -----------------------------

const FOUND: SyncCounts = {
  activities_created: 2,
  activities_updated: 1,
  activities_unchanged: 31,
  activities_deleted: 0,
  stubs_skipped: 0,
  garmin_stubs: 0,
  wellness_created: 1,
  wellness_updated: 0,
  wellness_unchanged: 14,
}

/** How many activities a batch gets through, as on the real server. */
const BATCH = 50

/**
 * Scenes of the history, so that a first run and an import can be looked at
 * without a restart. Open Settings with one in the address,
 * `/settings?history=first`; it is read like `rides=` and goes with any of
 * those scenes, as in `/settings?history=first&rides=below`.
 *
 *   (none)   the history was imported two days ago. An import finds late
 *            history: 120 new activities, then three batches of what waits.
 *            A second one finds nothing new and leaves nothing waiting.
 *   first    nothing has come in: never synced, never imported, no daily
 *            series and no athlete, so no thresholds. An import brings 269
 *            activities and 367 wellness days, then six batches of what
 *            waits; afterwards it all stands as in the usual scenes.
 *   cut      an import like the one with no value, after which every batch
 *            of streams answers that Intervals.icu could not be reached.
 *   gone     as with no value, but 12 of the 269 stored activities are
 *            missing from Intervals.icu: an import changes nothing and asks.
 *            Sent with confirm_deletions=12 or more it goes through (12 no
 *            longer there, 257 unchanged); with fewer, or none, it asks again.
 *            After that, an import finds nothing missing.
 *   sync-refused
 *            the last sync succeeded three weeks ago, and the last attempt,
 *            two hours ago, was refused: 11 of the 12 activities of the last
 *            five weeks are missing. Sync now is refused the same way. An
 *            import finds 11 of 269 missing and asks; accepted with 11 or
 *            more it goes through, and from then on Sync now works as with no
 *            value.
 *
 * Each scene keeps a state of its own while this server runs.
 */
const HISTORIES = ['imported', 'first', 'cut', 'gone', 'sync-refused'] as const
type History = (typeof HISTORIES)[number]

function historyOf(referer: string | undefined): History {
  if (referer === undefined) return 'imported'
  let asked: string | null = null
  try {
    asked = new URL(referer).searchParams.get('history')
  } catch {
    // Not an address: the default scene.
  }
  return HISTORIES.find((history) => history === asked) ?? 'imported'
}

/** What one scene of the history has been through while this server runs. */
interface SyncState {
  lastSucceededAt: string | null
  /** The first day the last sync asked about: two weeks before the one before it. */
  oldest: string | null
  backfill: LastBackfill | null
  /** How many imports this scene has had since the server started. */
  imports: number
  streamsPending: number
  /** Pool swims waiting for their laps: one in ten of what comes in, invented. */
  lapsPending: number
  modelPending: number
  /** Activities stored here. */
  stored: number
  /** Of those, how many are missing from Intervals.icu. */
  missing: number
  /** When the last attempt failed, as an instant. */
  failedAt: string | null
  /** What the last sync, refused over deletions, found. */
  refused: Deletions | null
}

/** The first day a history import of 24 months asks about. */
const HISTORY_OLDEST_BACK = 730

/** The activities stored once the history is in. */
const STORED = 269

function freshSync(history: History): SyncState {
  if (history === 'first') {
    return {
      lastSucceededAt: null,
      oldest: null,
      backfill: null,
      imports: 0,
      streamsPending: 0,
      lapsPending: 0,
      modelPending: 0,
      stored: 0,
      missing: 0,
      failedAt: null,
      refused: null,
    }
  }
  if (history === 'sync-refused') {
    return {
      ...freshSync('imported'),
      lastSucceededAt: new Date(Date.now() - 21 * 86_400_000).toISOString(),
      oldest: dayBefore(35),
      missing: 11,
      failedAt: new Date(Date.now() - 2 * 3_600_000).toISOString(),
      // From two weeks before the last sync that succeeded, to today.
      refused: {
        gone: 11,
        stored: 12,
        oldest: dayBefore(35),
        newest: dayBefore(0),
        first_gone: dayBefore(12),
        last_gone: dayBefore(3),
      },
    }
  }
  return {
    lastSucceededAt: new Date(Date.now() - 3 * 3_600_000).toISOString(),
    oldest: dayBefore(14),
    backfill: {
      ...FOUND,
      activities_created: 250,
      activities_unchanged: 19,
      wellness_created: 352,
      wellness_unchanged: 15,
      at: new Date(Date.now() - 2 * 86_400_000).toISOString(),
      oldest: dayBefore(HISTORY_OLDEST_BACK),
    },
    imports: 0,
    streamsPending: 0,
    lapsPending: 0,
    modelPending: 0,
    stored: STORED,
    missing: history === 'gone' ? 12 : 0,
    failedAt: null,
    refused: null,
  }
}

const syncs = new Map<History, SyncState>()

function syncOf(history: History): SyncState {
  let found = syncs.get(history)
  if (found === undefined) {
    found = freshSync(history)
    syncs.set(history, found)
  }
  return found
}

/** Whether anything has come in yet: before that there is no athlete. */
const anythingIn = (sync: SyncState) =>
  sync.lastSucceededAt !== null || sync.backfill !== null

/**
 * Scenes of Garmin's door and of the last fetch, the last block of the Intervals.icu
 * section. Open Settings with one in the address, `/settings?garmin=tries`; it
 * is read like `rides=` and goes with any of the other scenes.
 *
 *   (none)         no key is set: nothing of Garmin is shown
 *   waiting        a key is set and nothing has been tried yet
 *   tries          14 tries, one a day: 10 of the 13 that count were let in, two
 *                  were refused, one got an unexpected answer (404), and one
 *                  was cut before its answer; nothing was fetched yet
 *   wrong-key      two tries, both with a key Garmin does not accept, so none
 *                  counts
 *   fetched        the last fetch went well: 9 workouts listed, 7 here already,
 *                  1 from Garmin and 1 waiting
 *   fetch-stopped  the last fetch was refused at its list, for too many
 *                  requests, so its counts say nothing
 *   key-ends       as fetched, with a key that ends in 10 days
 */
const GARMIN_SCENES = [
  'none',
  'waiting',
  'tries',
  'wrong-key',
  'fetched',
  'fetch-stopped',
  'key-ends',
] as const
type GarminScene = (typeof GARMIN_SCENES)[number]

function garminSceneOf(referer: string | undefined): GarminScene {
  if (referer === undefined) return 'none'
  let asked: string | null = null
  try {
    asked = new URL(referer).searchParams.get('garmin')
  } catch {
    // Not an address: the default scene.
  }
  return GARMIN_SCENES.find((one) => one === asked) ?? 'none'
}

type GarminAnswer = Pick<GarminTryShown, 'outcome' | 'status_code'>

const LET_IN: GarminAnswer = { outcome: 'granted', status_code: 200 }
const REFUSED_THERE: GarminAnswer = { outcome: 'refused', status_code: 500 }
const WRONG_KEY: GarminAnswer = { outcome: 'wrong_key', status_code: 401 }

/** What came of each try, newest first. */
const GARMIN_ANSWERS: Record<Exclude<GarminScene, 'none'>, GarminAnswer[]> = {
  waiting: [],
  tries: [
    LET_IN,
    LET_IN,
    LET_IN,
    REFUSED_THERE,
    LET_IN,
    { outcome: null, status_code: null },
    LET_IN,
    LET_IN,
    { outcome: 'other', status_code: 404 },
    LET_IN,
    LET_IN,
    REFUSED_THERE,
    LET_IN,
    LET_IN,
  ],
  'wrong-key': [WRONG_KEY, WRONG_KEY],
  fetched: [LET_IN],
  'fetch-stopped': [LET_IN],
  'key-ends': [LET_IN],
}

const WENT_WELL: Omit<GarminFetchShown, 'at'> = {
  ended: 'done',
  counts_known: true,
  listed: 9,
  here_already: 7,
  from_garmin: 1,
  unread: 0,
  waiting: 1,
  added: 1,
  days_filled: 2,
}

/** The last fetch of the scenes that have one. */
const GARMIN_FETCHES: Partial<
  Record<GarminScene, Omit<GarminFetchShown, 'at'>>
> = {
  fetched: WENT_WELL,
  'fetch-stopped': {
    ended: 'rate_limited',
    counts_known: false,
    listed: 0,
    here_already: 0,
    from_garmin: 0,
    unread: 0,
    waiting: 0,
    added: 0,
    days_filled: 0,
  },
  'key-ends': WENT_WELL,
}

/**
 * One try a day, the last three hours ago, counted as the server counts, and
 * the last fetch two hours ago.
 */
function garminDoor(scene: GarminScene): GarminDoor | null {
  if (scene === 'none') return null
  const tries = GARMIN_ANSWERS[scene].map((one, back) => ({
    at: new Date(Date.now() - 3 * 3_600_000 - back * 86_400_000).toISOString(),
    ...one,
  }))
  const fetch = GARMIN_FETCHES[scene]
  const endsSoon = scene === 'key-ends'
  return {
    granted: tries.filter((one) => one.outcome === 'granted').length,
    // Neither a wrong key nor a cut try says whether the server is let in.
    counted: tries.filter(
      (one) => one.outcome !== null && one.outcome !== 'wrong_key',
    ).length,
    tries,
    fetch:
      fetch === undefined
        ? null
        : {
            at: new Date(Date.now() - 2 * 3_600_000).toISOString(),
            ...fetch,
          },
    key_ends: endsSoon
      ? new Date(Date.now() + 10 * 86_400_000).toISOString().slice(0, 10)
      : null,
    key_warning: endsSoon ? 'soon' : null,
  }
}

function syncStatus(
  history: History,
  connected: boolean,
  garminScene: GarminScene,
): SyncStatus {
  const sync = syncOf(history)
  const any = anythingIn(sync)
  return {
    configured: connected,
    last_succeeded_at: sync.lastSucceededAt,
    last_failed_at: sync.failedAt,
    last_error:
      sync.refused === null
        ? null
        : `${missingFrom(sync.refused.gone, sync.refused.stored)}.`,
    last_result:
      sync.lastSucceededAt === null ? null : { ...FOUND, oldest: sync.oldest },
    last_backfill: sync.backfill,
    streams_pending: sync.streamsPending,
    streams_failed: any ? 1 : 0,
    laps_pending: sync.lapsPending,
    laps_failed: 0,
    model_pending: sync.modelPending,
    daily_load_days: any ? DAYS : 0,
    duplicates: any ? 2 : 0,
    strava_stubs: null,
    garmin_stubs: null,
    refused: sync.refused,
    garmin: garminDoor(garminScene),
  }
}

/** The server's sentence for a refusal over deletions, with no full stop. */
const missingFrom = (gone: number, stored: number) =>
  `${gone} of the ${stored} activities stored for this period are missing from Intervals.icu. Nothing was changed`

/** The 409 of a sync or an import that would mark activities deleted. */
function refusal(detail: string, deletions: Deletions) {
  return { status: 409, body: { detail, code: 'deletions', deletions } }
}

/**
 * A sync that leaves more waiting than one batch gets through, to show the
 * batches; or, while a refused sync stands, the same refusal again.
 */
function syncRun(history: History): { status: number; body: unknown } {
  const sync = syncOf(history)
  if (sync.refused !== null) {
    sync.failedAt = new Date().toISOString()
    return refusal(
      `${missingFrom(sync.refused.gone, sync.refused.stored)}. If they really are gone, import the history and confirm the deletions`,
      sync.refused,
    )
  }
  // As on the real server: from two weeks before the sync before this one.
  const sinceTheLast =
    sync.lastSucceededAt === null
      ? 0
      : Date.now() - Date.parse(sync.lastSucceededAt)
  sync.oldest = dayBefore(14 + Math.floor(sinceTheLast / 86_400_000))
  sync.lastSucceededAt = new Date().toISOString()
  sync.streamsPending = 120
  sync.lapsPending = 12
  sync.modelPending = 120
  const run: SyncRun = {
    ...FOUND,
    streams: { fetched: BATCH, failed: 0, pending: sync.streamsPending },
    laps: { fetched: 0, failed: 0, pending: sync.lapsPending },
    model: { computed: BATCH, pending: sync.modelPending },
    duplicates: 2,
  }
  return { status: 200, body: run }
}

/**
 * An import of the last 24 months: the first brings everything, a later one
 * the history that came in late, and the one after that nothing new.
 *
 * While stored activities are missing from Intervals.icu it changes nothing
 * and is refused, unless `confirm` accepts at least as many as are missing:
 * then they are marked as deleted, and nothing else changes.
 */
function syncBackfill(
  history: History,
  confirm: number,
): { status: number; body: unknown } {
  const sync = syncOf(history)
  if (sync.missing > 0) {
    if (confirm < sync.missing) {
      return refusal(missingFrom(sync.missing, sync.stored), {
        gone: sync.missing,
        stored: sync.stored,
        oldest: dayBefore(HISTORY_OLDEST_BACK),
        newest: dayBefore(0),
        first_gone: sync.refused?.first_gone ?? dayBefore(600),
        last_gone: sync.refused?.last_gone ?? dayBefore(480),
      })
    }
    return { status: 200, body: acceptGone(sync) }
  }
  const first = sync.backfill === null && sync.lastSucceededAt === null
  const late = !first && sync.imports === 0
  if (first) sync.stored = STORED
  const counts: SyncCounts = {
    activities_created: first ? STORED : late ? 120 : 0,
    activities_updated: 0,
    activities_unchanged: first ? 0 : late ? sync.stored - 120 : sync.stored,
    activities_deleted: 0,
    stubs_skipped: 0,
    garmin_stubs: 0,
    wellness_created: first ? 367 : 0,
    wellness_updated: 0,
    wellness_unchanged: first ? 0 : 367,
  }
  sync.imports += 1
  sync.backfill = {
    ...counts,
    at: new Date().toISOString(),
    oldest: dayBefore(HISTORY_OLDEST_BACK),
  }
  // An import fetches no streams: what it brought in waits for a batch.
  sync.streamsPending += counts.activities_created
  sync.lapsPending += Math.floor(counts.activities_created / 10)
  sync.modelPending += counts.activities_created
  const found: Backfill = {
    ...counts,
    streams_pending: sync.streamsPending,
    duplicates: 2,
  }
  return { status: 200, body: found }
}

/** An import that accepted the deletions: they are marked, and the refusal goes. */
function acceptGone(sync: SyncState): Backfill {
  const gone = sync.missing
  sync.stored -= gone
  sync.missing = 0
  sync.refused = null
  sync.imports += 1
  const counts: SyncCounts = {
    activities_created: 0,
    activities_updated: 0,
    activities_unchanged: sync.stored,
    activities_deleted: gone,
    stubs_skipped: 0,
    garmin_stubs: 0,
    wellness_created: 0,
    wellness_updated: 0,
    wellness_unchanged: 367,
  }
  sync.backfill = {
    ...counts,
    at: new Date().toISOString(),
    oldest: dayBefore(HISTORY_OLDEST_BACK),
  }
  return { ...counts, streams_pending: sync.streamsPending, duplicates: 2 }
}

const UNREACHABLE = {
  status: 502,
  body: { detail: 'Intervals.icu could not be reached' },
}

function syncStreams(history: History): { status: number; body: unknown } {
  const sync = syncOf(history)
  if (history === 'cut' && sync.imports > 0) return UNREACHABLE
  const fetched = Math.min(BATCH, sync.streamsPending)
  // The laps have what the streams left of the batch's time: none while a
  // whole batch of streams is fetched, as on the real server.
  const laps = fetched < BATCH ? Math.min(BATCH, sync.lapsPending) : 0
  const computed = Math.min(BATCH, sync.modelPending)
  sync.streamsPending -= fetched
  sync.lapsPending -= laps
  sync.modelPending -= computed
  const batch: StreamsBatch = {
    fetched,
    failed: 0,
    pending: sync.streamsPending,
    laps: { fetched: laps, failed: 0, pending: sync.lapsPending },
    model: { computed, pending: sync.modelPending },
  }
  return { status: 200, body: batch }
}

// --- the calendar: a year of invented weeks that all look alike -----------------------------

const DAY_MS = 86_400_000
const startOf = (day: string) => Date.parse(`${day}T00:00:00Z`)
const dayAt = (ms: number) => new Date(ms).toISOString().slice(0, 10)

interface Invented {
  /** When it started, in UTC: three hours later than in São Paulo. */
  at: string
  sport: Sport
  type: string
  name: string | null
  /** Null for one with no time recorded at all, as an entry typed by hand. */
  minutes: number | null
  km: number | null
  load: number | null
  /** A load of ours worked out from power: the rides on the trainer. */
  ours?: boolean
  /**
   * A run's or a swim's load of ours, worked out from its pace with this
   * threshold pace (seconds per km for a run, per 100 m for a swim) and whose
   * it was. Intervals.icu's load from pace stands beside it, `theirs` points
   * from ours.
   */
  paced?: { pace: number; whose: LoadSource; theirs: number }
  /**
   * A heart-rate load of ours, worked out once a weighting is chosen, `share`
   * of Intervals.icu's load from heart rate. It is on the athlete's own LTHR
   * and maximum heart rate where the mock's Settings holds both for the sport
   * on the day, and brought; elsewhere on these, the heart rates Intervals.icu
   * recorded, and not counted.
   */
  heart?: {
    lthr: number
    maxHr: number
    rest: number
    share: number
  }
  /** A run's place, where Intervals.icu says it: indoors or out. */
  indoor?: boolean
  /**
   * A run outdoors with altitude: its grade factor of the current formulas,
   * which gives its grade-adjusted pace (spec 8.3). A run without one has none.
   */
  grade?: number
}

/** What is done on each day of a week, Monday first. */
const WEEKLY: Invented[][] = [
  [
    {
      at: '09:30',
      sport: 'swim',
      type: 'Swim',
      name: 'Squad swim',
      minutes: 55,
      km: 2.6,
      load: 38,
      // On the CSS Intervals.icu recorded, 1.05 m/s: 100 / 1.05 s per 100 m.
      paced: { pace: 100 / 1.05, whose: 'intervals', theirs: -0.6 },
    },
  ],
  [
    {
      at: '09:05',
      sport: 'bike',
      type: 'VirtualRide',
      name: 'Threshold intervals',
      minutes: 70,
      km: 36.2,
      load: 78.4,
      ours: true,
    },
  ],
  [
    {
      at: '09:40',
      sport: 'run',
      type: 'Run',
      name: 'Easy run',
      minutes: 45,
      km: 8.1,
      load: 41,
      // On the athlete's own threshold pace, which Intervals.icu does not use.
      paced: { pace: 258, whose: 'ours', theirs: -4.5 },
      // Outdoors over hills: a grade-adjusted pace faster than the recorded one.
      indoor: false,
      grade: 1.04,
    },
    {
      at: '21:30',
      sport: 'other',
      type: 'Pilates',
      name: 'Pilates',
      minutes: 45,
      km: null,
      load: 11,
      // No sport of Settings: on the heart rates Intervals.icu recorded,
      // shown and not counted.
      heart: {
        lthr: 158,
        maxHr: 183,
        rest: 51,
        share: 1.2,
      },
    },
  ],
  [
    {
      at: '09:05',
      sport: 'bike',
      type: 'VirtualRide',
      name: 'Sweet spot on the trainer',
      minutes: 60,
      km: 31.3,
      load: 61.5,
      ours: true,
    },
  ],
  [],
  [
    {
      at: '10:15',
      sport: 'bike',
      type: 'Ride',
      name: 'Long ride with the Saturday group',
      minutes: 185,
      km: 84.5,
      load: 152,
      // On the bike's heart rates of Settings from their first day, brought;
      // before it on the ones Intervals.icu recorded, not counted.
      heart: { lthr: 163, maxHr: 188, rest: 48, share: 0.97 },
    },
  ],
  [
    {
      at: '10:00',
      sport: 'run',
      type: 'Run',
      name: 'Long run',
      minutes: 95,
      km: 17.2,
      load: 96,
      // On the treadmill: a pace as recorded and no grade-adjusted pace.
      indoor: true,
    },
  ],
]

const STRENGTH: Invented = {
  at: '22:00',
  sport: 'other',
  type: 'WeightTraining',
  name: 'Strength',
  minutes: 40,
  km: null,
  load: 14,
}

/** No title and no load from anybody: a card has to cope with both. */
const YOGA: Invented = {
  at: '10:30',
  sport: 'other',
  type: 'Yoga',
  name: null,
  minutes: 30,
  km: null,
  load: null,
}

const OPEN_WATER: Invented = {
  at: '13:00',
  sport: 'swim',
  type: 'OpenWaterSwim',
  name: 'Open water',
  minutes: 40,
  km: 1.9,
  load: 30,
}

/**
 * A ride typed in by hand with no time and no load: on the Wednesday two
 * weeks before this one, where the `planned` scene's earlier week has a ride
 * planned, so that a pair has no ratio to judge by (spec 13.1).
 */
const COMMUTE: Invented = {
  at: '10:45',
  sport: 'bike',
  type: 'Ride',
  name: 'Ride to work',
  minutes: null,
  km: null,
  load: null,
}

/**
 * A ride on the Monday two weeks before this one, in the evening, shorter
 * than the key ride the `planned` scene's earlier week has that evening: it
 * was cut short (spec 13.1, stage 4 step 3).
 */
const CUT_SHORT: Invented = {
  at: '21:10',
  sport: 'bike',
  type: 'VirtualRide',
  name: 'Threshold repeats, cut short',
  minutes: 50,
  km: 25.3,
  load: 58,
  ours: true,
}

/** A ride on the Saturday of that week, in the evening, for the key ride planned then. */
const EVENING_REPEATS: Invented = {
  at: '20:05',
  sport: 'bike',
  type: 'VirtualRide',
  name: 'Evening threshold repeats',
  minutes: 75,
  km: 38.9,
  load: 80,
  ours: true,
}

/**
 * A run added from its own file, which Intervals.icu has not: on the Friday
 * three weeks before this one, where no scene plans anything. A file holds no
 * name, and nothing of Intervals.icu's stands beside its load.
 */
const UPLOADED: Invented = {
  at: '09:50',
  sport: 'run',
  type: 'Run',
  name: null,
  minutes: 50,
  km: 9.2,
  load: 46,
  paced: { pace: 258, whose: 'ours', theirs: 0 },
  indoor: false,
  grade: 1.02,
}

/**
 * A ride added from its own file in the evening of the same day, with no load:
 * its page says what one needs.
 */
const UPLOADED_NO_LOAD: Invented = {
  at: '20:40',
  sport: 'bike',
  type: 'GravelRide',
  name: null,
  minutes: 65,
  km: 22.4,
  load: null,
}

/**
 * A run fetched from Garmin, which Intervals.icu has not: on the Thursday three
 * weeks before this one, the day before the uploads, where no scene plans
 * anything either. Nothing of Intervals.icu's stands beside its load.
 */
const FROM_GARMIN: Invented = {
  at: '11:20',
  sport: 'run',
  type: 'Run',
  name: null,
  minutes: 45,
  km: 8.1,
  load: 41,
  paced: { pace: 258, whose: 'ours', theirs: 0 },
  indoor: false,
  grade: 1.01,
}

/** A ride fetched from Garmin in the evening of the same day, with no load. */
const FROM_GARMIN_NO_LOAD: Invented = {
  at: '20:10',
  sport: 'bike',
  type: 'GravelRide',
  name: null,
  minutes: 55,
  km: 19.6,
  load: null,
}

/** The same ride as the watch recorded it: the copy that is set aside. */
const WATCH_COPY: Invented = {
  at: '09:04',
  sport: 'bike',
  type: 'Ride',
  name: 'Indoor Cycling',
  minutes: 60,
  km: 0,
  load: 58,
}

/** That copy as an upload, with nothing of Intervals.icu's. */
const WATCH_COPY_UPLOADED: Invented = { ...WATCH_COPY, name: null, load: null }

/** The one it is now: an upload once a file was added under `files=aside`. */
let watchCopy = WATCH_COPY

const UPLOADS = new Set([UPLOADED, UPLOADED_NO_LOAD, WATCH_COPY_UPLOADED])
const GARMINS = new Set([FROM_GARMIN, FROM_GARMIN_NO_LOAD])

const originOf = (one: Invented): ActivityOrigin =>
  UPLOADS.has(one) ? 'file' : GARMINS.has(one) ? 'garmin' : 'intervals'

/** The uploads removed, by id, until a file is added or the stand-in restarts. */
const removedUploads = new Set<string>()

/** The workouts from Garmin that were hidden, by id, until the stand-in restarts. */
const hiddenGarmins = new Set<string>()

/** What was said about a recording, by its id. Forgotten when the stand-in restarts. */
const said = new Map<string, { choice: CopyChoice; at: number }>()

/**
 * The day's activities after the athlete's word, the way the real rules take it:
 * a recording called no copy leaves its group, and among those left the one
 * chosen last counts, or the one the rules had picked.
 */
function afterChoices(done: Done[]): Done[] {
  const result: Done[] = []
  const placed = new Set<string>()
  for (const one of done) {
    if (placed.has(one.card.id)) continue
    const group = one.card.duplicate_group
    const members =
      group === null
        ? [one]
        : done.filter((other) => other.card.duplicate_group === group)
    const alone = members.filter(
      (member) => said.get(member.card.id)?.choice === 'alone',
    )
    const together = members.filter((member) => !alone.includes(member))
    const chosen = together
      .filter((member) => said.get(member.card.id)?.choice === 'counts')
      .sort((a, b) => said.get(b.card.id)!.at - said.get(a.card.id)!.at)[0]
    const counted = chosen ?? together.find((member) => member.card.counts)
    const grouped = together.length > 1
    const settled = [
      ...together.map((member) => ({
        ...member,
        card: {
          ...member.card,
          counts: !grouped || member === counted,
          duplicate_group: grouped ? group : null,
        },
      })),
      ...alone.map((member) => ({
        ...member,
        card: { ...member.card, counts: true, duplicate_group: null },
      })),
    ]
    // The one that counts first, then its copies, as the real server lists them.
    settled.sort((a, b) => Number(b.card.counts) - Number(a.card.counts))
    for (const member of settled) {
      result.push(member)
      placed.add(member.card.id)
    }
  }
  return result
}

/** An invented activity as the Calendar lists it, and what it was invented from. */
interface Done {
  card: CalendarActivity
  one: Invented
  /** A run's or a swim's loads, when it has one of ours. */
  paced?: PacedLoads
  /** A heart-rate load of ours, once a weighting is chosen. */
  heart?: HeartLoads
}

/** A heart-rate load of ours, the heart rates behind it and whose, and Intervals.icu's. */
interface HeartLoads {
  ours: number
  whose: LoadSource
  lthr: number
  maxHr: number
  rest: number
  intervalsHrLoad: number
}

/**
 * The heart-rate loads of an invented activity whose listed load, Intervals.icu's
 * own and its load from heart rate, is `base`; none until a weighting is chosen,
 * which the athlete has under `?sports=confirmed` or once one is saved under
 * Settings. Then ours is on the athlete's own LTHR and maximum heart rate, and
 * brought, only where Settings holds both for the sport on that day, as the
 * server decides; elsewhere it is on Intervals.icu's and not counted. The
 * Saturday ride outdoors brings ours from the first day of the bike's heart
 * rates and not before it, and Wednesday's Pilates, of no sport of Settings,
 * never does: `/calendar?sports=confirmed`, and their pages with
 * `?sports=confirmed` in the address.
 */
function heartLoads(
  one: Invented,
  day: string,
  base: number | null,
  weighted: boolean,
  scene: Scene,
  sports: SportScene,
): HeartLoads | undefined {
  if (one.heart === undefined || base === null || !weighted) return undefined
  const { lthr, maxHr, rest, share } = one.heart
  const all = allThresholdsOf(scene, sports)
  const holding = (kind: ThresholdOf['kind']) =>
    holdingOn(
      all.find((each) => each.sport === one.sport && each.kind === kind),
      day,
    )
  const yourLthr = holding('lthr')
  const yourMaxHr = holding('max_hr')
  const yours = yourLthr !== null && yourMaxHr !== null
  return {
    ours: round(base * share),
    whose: yours ? 'ours' : 'intervals',
    lthr: yours ? yourLthr : lthr,
    maxHr: yours ? yourMaxHr : maxHr,
    rest,
    intervalsHrLoad: base,
  }
}

/**
 * A run's or a swim's load of ours, the threshold it was worked out with and
 * whose, and Intervals.icu's two loads beside it. Ours is brought only on the
 * athlete's own threshold, as the server decides (`load_brought`).
 */
interface PacedLoads {
  ours: number
  pace: number
  whose: LoadSource
  intervalsLoad: number
  intervalsPaceLoad: number
}

/**
 * The loads of an invented run or swim whose listed load is `base`. The run
 * is on the athlete's own threshold pace whatever the scene. The swim is on
 * the CSS Intervals.icu recorded, where `base` is Intervals.icu's own load
 * and ours is well above it, until a CSS of the athlete's holds on its day in
 * the scene of the sports (`?sports=confirmed`, or one confirmed under
 * Settings): then ours, worked out again with it, is brought.
 */
function pacedLoads(
  one: Invented,
  day: string,
  base: number | null,
  sports: SportScene,
): PacedLoads | undefined {
  if (one.paced === undefined || base === null) return undefined
  const { pace, whose, theirs } = one.paced
  if (whose === 'ours') {
    return {
      ours: base,
      pace,
      whose,
      // Intervals.icu's training load for a run is its load from heart rate.
      intervalsLoad: Math.round(base + 6),
      intervalsPaceLoad: round(base + theirs),
    }
  }
  const onTheirs = round(base * 1.9)
  const kind = one.sport === 'swim' ? 'css' : 'threshold_pace'
  const yours = holdingOn(
    otherThresholdsOf(sports).find(
      (each) => each.sport === one.sport && each.kind === kind,
    ),
    day,
  )
  return {
    // Speed goes as one over pace: squared for a run, cubed for a swim.
    ours:
      yours === null
        ? onTheirs
        : round(onTheirs * (pace / yours) ** (kind === 'css' ? 3 : 2)),
    pace: yours ?? pace,
    whose: yours === null ? 'intervals' : 'ours',
    intervalsLoad: base,
    intervalsPaceLoad: round(onTheirs + theirs),
  }
}

/** The invented activities of one day; none on a day to come or before the history. */
function doneOn(
  day: string,
  sports: SportScene = 'bike',
  weighted = false,
  scene: Scene = 'proposed',
): Done[] {
  const number = startOf(day) / DAY_MS
  const ago = startOf(dayBefore(0)) / DAY_MS - number
  if (ago < 0 || ago >= DAYS) return []
  // This week's Monday swim was skipped, so a day that has passed (but on a
  // Monday) has a session planned and nothing done.
  if (day === mondayOf(dayBefore(0))) return []
  // 1 January 1970 was a Thursday.
  const weekday = (number + 3) % 7
  const week = Math.floor((number + 3) / 7)

  const done = [...(WEEKLY[weekday] ?? [])]
  if (weekday === 1 && week % 2 === 0) done.push(STRENGTH)
  if (weekday === 4 && week % 3 === 0) done.push(YOGA)
  if (weekday === 6 && week % 2 === 1) done.push(OPEN_WATER)
  if (day === daysAfter(mondayOf(dayBefore(0)), -12)) done.push(COMMUTE)
  if (day === daysAfter(mondayOf(dayBefore(0)), -14)) done.push(CUT_SHORT)
  if (day === daysAfter(mondayOf(dayBefore(0)), -9)) done.push(EVENING_REPEATS)
  if (day === daysAfter(mondayOf(dayBefore(0)), -17)) {
    done.push(UPLOADED, UPLOADED_NO_LOAD)
  }
  if (day === daysAfter(mondayOf(dayBefore(0)), -18)) {
    done.push(FROM_GARMIN, FROM_GARMIN_NO_LOAD)
  }
  // The last Thursday that is at least two days old was recorded twice.
  const twice = weekday === 3 && ago >= 2 && ago < 9

  const cards = done.map((one, slot): Done => {
    const listed = card(day, number * 10 + slot, week + slot, one, {
      counts: true,
      group: twice && slot === 0 ? number * 10 : null,
    })
    const paced = pacedLoads(one, day, listed.load, sports)
    const heart = heartLoads(one, day, listed.load, weighted, scene, sports)
    return {
      one,
      paced,
      heart,
      card: paced
        ? {
            ...listed,
            load: paced.whose === 'ours' ? paced.ours : paced.intervalsLoad,
            load_source: paced.whose,
          }
        : heart?.whose === 'ours'
          ? { ...listed, load: heart.ours, load_source: 'ours' }
          : listed,
    }
  })
  if (twice) {
    cards.push({
      one: watchCopy,
      card: card(day, number * 10 + 9, week, watchCopy, {
        counts: false,
        group: number * 10,
      }),
    })
  }
  // In the order they started, as the server lists a day; `afterChoices` then
  // puts a copy set aside right after the one that counts. The ids keep the
  // slot each was invented in.
  cards.sort((a, b) => a.card.start_time.localeCompare(b.card.start_time))
  return afterChoices(
    cards.filter(
      ({ card: { id } }) => !removedUploads.has(id) && !hiddenGarmins.has(id),
    ),
  )
}

const activitiesOn = (
  day: string,
  sports: SportScene,
  weighted: boolean,
  scene: Scene,
) => doneOn(day, sports, weighted, scene).map((done) => done.card)

const inventedId = (serial: number) =>
  `019ab2c0-0000-7000-8000-${String(serial).padStart(12, '0')}`

function card(
  day: string,
  serial: number,
  turn: number,
  one: Invented,
  { counts, group }: { counts: boolean; group: number | null },
): CalendarActivity {
  // A little different from week to week, so the weeks do not add up alike.
  const vary = 0.9 + ((turn * 3) % 5) * 0.05
  return {
    id: inventedId(serial),
    intervals_id:
      originOf(one) === 'intervals'
        ? `i${9_200_000 + (serial % 100_000)}`
        : null,
    start_time: `${day}T${one.at}:00Z`,
    sport: one.sport,
    type: one.type,
    name: one.name,
    seconds: one.minutes === null ? null : Math.round(one.minutes * vary) * 60,
    distance_m: one.km === null ? null : Math.round(one.km * vary * 1000),
    load: one.load === null ? null : round(one.load * vary),
    // A run's or a swim's is settled by `pacedLoads`.
    load_source: one.load === null ? null : one.ours ? 'ours' : 'intervals',
    counts,
    duplicate_group: group === null ? null : inventedId(group),
    flags: FLAG_KINDS.filter((kind) =>
      flagged(serial, one).some((flag) => flag.kind === kind),
    ),
    // Only the Calendar's answer says it; see `checkInOnCalendar`.
    check_in: null,
  }
}

const FLAG_KINDS: FlagKind[] = ['power_spike', 'hr_dropout', 'gap']

/**
 * What the stream checks flagged in an invented recording, in its own order.
 * Far more often than in real training, so that there is something to look at.
 */
function flagged(serial: number, one: Invented): FlaggedStretch[] {
  const flags: FlaggedStretch[] = []
  if (serial % 40 === 1) {
    flags.push({
      kind: 'hr_dropout',
      start_seconds: 615,
      end_seconds: 662,
      left_out_of: [],
    })
  }
  if (one.km !== null && serial % 130 === 0) {
    flags.push({
      kind: 'gap',
      start_seconds: 1204,
      end_seconds: 1291,
      left_out_of: [],
    })
  }
  if (one.ours && serial % 70 === 0) {
    flags.push({
      kind: 'power_spike',
      start_seconds: 1867,
      end_seconds: 1867,
      left_out_of: ['power_curve'],
    })
  }
  return flags
}

/** The week that starts on `monday`, added up the way the real server does. */
function calendarWeek(
  monday: number,
  planScene: PlanScene,
  sports: SportScene,
  weighted: boolean,
  scene: Scene,
  inputs: Inputs,
): CalendarWeek {
  const plan = plannedOnCalendar(planScene).get(dayAt(monday)) ?? null
  const days = Array.from({ length: 7 }, (_, offset): CalendarDay => {
    const day = dayAt(monday + offset * DAY_MS)
    const passed = startOf(day) - startOf(dayBefore(0))
    return {
      day,
      when: passed === 0 ? 'today' : passed < 0 ? 'past' : 'to_come',
      events: eventsOnCalendar(inputs, day),
      planned: (plan?.sessions ?? []).filter((one) => one.day === day),
      activities: activitiesOn(day, sports, weighted, scene).map((one) => ({
        ...one,
        check_in: checkInOnCalendar(one, day),
      })),
    }
  })
  const counted = days
    .flatMap((day) => day.activities)
    .filter((activity) => activity.counts)
  const loads = counted.filter((activity) => activity.load !== null)
  // The series stops today: a week that is not over stands where today stands.
  const today = startOf(dayBefore(0))
  const asOf = Math.min(monday + 6 * DAY_MS, today)
  const index = DAYS - 1 - (today - asOf) / DAY_MS
  const standing = asOf >= monday && index >= 0 ? loadDay(index, 'all') : null
  return {
    first_day: dayAt(monday),
    last_day: dayAt(monday + 6 * DAY_MS),
    summary: {
      activities: counted.length,
      seconds: counted.reduce((sum, one) => sum + (one.seconds ?? 0), 0),
      load: round(loads.reduce((sum, one) => sum + (one.load ?? 0), 0)),
      load_sources: {
        ours: loads.filter((one) => one.load_source === 'ours').length,
        total: loads.length,
      },
      fitness: standing?.fitness ?? null,
      fatigue: standing?.fatigue ?? null,
      form: standing?.form ?? null,
      as_of: standing ? dayAt(asOf) : null,
    },
    planned: plan === null ? null : weekPlanned(plan),
    days,
  }
}

/** Every week that shares a day with the period, Monday to Sunday, as the real server answers. */
function calendar(
  from: string,
  to: string,
  planScene: PlanScene,
  sports: SportScene,
  weighted: boolean,
  scene: Scene,
  readinessScene: ReadinessScene,
  inputs: Inputs,
): Calendar {
  const mondayOf = (day: string) => {
    const number = startOf(day) / DAY_MS
    return (number - ((number + 3) % 7)) * DAY_MS
  }
  const weeks: CalendarWeek[] = []
  for (
    let monday = mondayOf(from);
    monday <= startOf(to);
    monday += 7 * DAY_MS
  ) {
    weeks.push(calendarWeek(monday, planScene, sports, weighted, scene, inputs))
  }
  const first = weeks[0]?.first_day ?? from
  const last = weeks.at(-1)?.last_day ?? to
  const { pairs, missed, unplanned } = matching(
    first,
    last,
    planScene,
    sports,
    weighted,
    scene,
  )
  const within = (day: string) => day >= first && day <= last
  return {
    timezone: 'America/Sao_Paulo',
    today: dayBefore(0),
    series_last_day: dayBefore(0),
    weeks,
    matches: pairs
      .filter(
        ({ session, activity }) => within(session.day) || within(activity.day),
      )
      .map(calendarMatch),
    missed: missed.filter((one) => within(one.day)).map((one) => one.id),
    unplanned: unplanned
      .filter((one) => within(one.day))
      .map((one) => one.card.id),
    readiness: within(dayBefore(0)) ? readinessOf(readinessScene) : null,
  }
}

// --- readiness for today (stage 4 step 4) ----------------------------------------------------

/**
 * Scenes of the athlete's readiness for today, the one line above the
 * Calendar. Open the Calendar with one in the address,
 * `/calendar?readiness=red`; it goes with any other scene.
 *
 *   (none)        green: no signal outside the usual range
 *   amber         resting heart rate flagged
 *   red           HRV and resting heart rate flagged: two flags' sentence
 *   not-enough    not enough data yet: no signal can be judged
 *   no-recent     no wellness data for today or yesterday
 *   yesterday     amber, judged on yesterday: sleep flagged
 *
 * The Calendar answers it when the weeks answered hold today, null
 * otherwise, as the real server does. Every value is invented.
 */
const READINESS_SCENES = [
  'green',
  'amber',
  'red',
  'not-enough',
  'no-recent',
  'yesterday',
] as const
type ReadinessScene = (typeof READINESS_SCENES)[number]

function readinessSceneOf(referer: string | undefined): ReadinessScene {
  if (referer === undefined) return 'green'
  let asked: string | null = null
  try {
    asked = new URL(referer).searchParams.get('readiness')
  } catch {
    // Not an address: the default scene.
  }
  return READINESS_SCENES.find((one) => one === asked) ?? 'green'
}

/** The three signals, in the server's order, from the state of each. */
const signalsOf = (
  hrv: ReadinessSignal['state'],
  restingHr: ReadinessSignal['state'],
  sleep: ReadinessSignal['state'],
): ReadinessSignal[] => [
  { signal: 'hrv', state: hrv },
  { signal: 'resting_hr', state: restingHr },
  { signal: 'sleep', state: sleep },
]

const READINESS_LABEL = 'Decision support, not a medical judgment.'

/** The stand-in's readiness in one scene, with the server's sentences as text. */
function readinessOf(scene: ReadinessScene): Readiness {
  const today = { day: dayBefore(0), of_today: true, label: READINESS_LABEL }
  switch (scene) {
    case 'green':
      return {
        ...today,
        state: 'green',
        signals: signalsOf('fine', 'fine', 'fine'),
        sentence: 'No signal outside your usual range.',
      }
    case 'amber':
      return {
        ...today,
        state: 'amber',
        signals: signalsOf('fine', 'flagged', 'fine'),
        sentence: 'Resting heart rate above your usual range.',
      }
    case 'red':
      return {
        ...today,
        state: 'red',
        signals: signalsOf('flagged', 'flagged', 'fine'),
        sentence:
          'HRV below your usual range. Resting heart rate above your usual range.',
      }
    case 'not-enough':
      return {
        ...today,
        state: 'not_enough_data',
        signals: signalsOf(
          'not_enough_data',
          'not_enough_data',
          'not_enough_data',
        ),
        sentence: 'Not enough data yet: a signal needs 21 days.',
      }
    case 'no-recent':
      return {
        state: 'no_recent_data',
        day: null,
        of_today: false,
        signals: signalsOf(
          'not_enough_data',
          'not_enough_data',
          'not_enough_data',
        ),
        sentence: 'No wellness data for today or yesterday.',
        label: READINESS_LABEL,
      }
    case 'yesterday':
      return {
        state: 'amber',
        day: dayBefore(1),
        of_today: false,
        signals: signalsOf('fine', 'fine', 'flagged'),
        sentence: "Last night's sleep more than 90 minutes below your usual.",
        label: READINESS_LABEL,
      }
  }
}

// --- matching planned with done (spec 13.1) ------------------------------------------------------

/**
 * The stand-in's pairs of a planned session and the activity that carried it
 * out, by the rules of spec 13.1 as built: the same sport, the same day and
 * the nearest starts first; then a session whose day is over and that held
 * nothing of its sport names the nearest of the day before or after that is
 * still free, the nearest such session winning it; the class by both ratios
 * against 80% and 120%, partial first. A session with no pair is missed once
 * the day after its day is over; an activity with no pair is unplanned on a
 * day of a generated week. Rides, runs and swims that count are read, never
 * one of sport `other`, nor a skipped session.
 *
 * Under `planned` (the default), with this week's Monday as M, the week of
 * M - 14 holds one of each: Tuesday's Long intervals done as planned,
 * Wednesday's ride typed in by hand with no time and no load (a pair with no
 * ratio, "Done"), Friday's ride paired with Thursday's (adjacent, exceeded),
 * Saturday's long ride partial, Sunday's ride missed, and Sunday's run
 * unplanned. Its key sessions are paired too, each with what the server
 * measured of it (see MEASURED_EARLIER): Monday's swim and the evening ride
 * cut short, Tuesday's Long intervals, Wednesday's run, and Saturday's
 * evening ride. This week, Saturday's ride is exceeded once it is done.
 */
interface Read {
  card: CalendarActivity
  day: string
  /** "HH:MM" on the athlete's clock: three hours before the invented UTC. */
  start: string
  /** Its day and start together, in minutes, to measure how far apart. */
  at: number
}

interface MockPair {
  session: PlanSession
  activity: Read
  adjacent: boolean
  kind: MatchKind | null
  time_ratio: number | null
  load_ratio: number | null
}

const LOW = 0.8
const HIGH = 1.2
/** How many days past the period the matching reads, as the server's `REACH_DAYS`. */
const REACH_DAYS = 3

const minutesOfDay = (start: string) =>
  Number(start.slice(0, 2)) * 60 + Number(start.slice(3, 5))
const atOf = (day: string, start: string) =>
  (startOf(day) / DAY_MS) * 1440 + minutesOfDay(start)
const sixDecimals = (value: number) => Math.round(value * 1e6) / 1e6

function matching(
  first: string,
  last: string,
  planScene: PlanScene,
  sports: SportScene,
  weighted: boolean,
  scene: Scene,
): { pairs: MockPair[]; missed: PlanSession[]; unplanned: Read[] } {
  const from = daysAfter(first, -REACH_DAYS)
  const to = daysAfter(last, REACH_DAYS)
  const today = dayBefore(0)
  const generated = new Set<string>()
  const sessions: PlanSession[] = []
  for (const [monday, week] of plannedOnCalendar(planScene)) {
    for (let offset = 0; offset < 7; offset += 1) {
      generated.add(daysAfter(monday, offset))
    }
    for (const one of week.sessions) {
      if (!one.skipped && one.day >= from && one.day <= to) sessions.push(one)
    }
  }
  const read: Read[] = []
  for (let day = from; day <= to; day = daysAfter(day, 1)) {
    for (const card of activitiesOn(day, sports, weighted, scene)) {
      if (!card.counts || card.sport === 'other') continue
      const local = new Date(Date.parse(card.start_time) - 3 * 3_600_000)
      const start = local.toISOString().slice(11, 16)
      read.push({ card, day, start, at: atOf(day, start) })
    }
  }
  const sessionAt = (one: PlanSession) => atOf(one.day, one.start)
  const paired = new Map<string, { activity: Read; adjacent: boolean }>()
  const taken = new Set<string>()

  // The same day: the nearest starts first.
  const sameDay = sessions.flatMap((one) =>
    read
      .filter((each) => each.day === one.day && each.card.sport === one.sport)
      .map((each) => ({ one, each })),
  )
  sameDay.sort(
    (a, b) =>
      Math.abs(sessionAt(a.one) - a.each.at) -
        Math.abs(sessionAt(b.one) - b.each.at) ||
      sessionAt(a.one) - sessionAt(b.one) ||
      a.each.at - b.each.at ||
      a.one.id.localeCompare(b.one.id) ||
      a.each.card.id.localeCompare(b.each.card.id),
  )
  for (const { one, each } of sameDay) {
    if (paired.has(one.id) || taken.has(each.card.id)) continue
    paired.set(one.id, { activity: each, adjacent: false })
    taken.add(each.card.id)
  }

  // An adjacent day: once the session's day is over and it held nothing of its sport.
  const claims = sessions.flatMap((one) => {
    if (paired.has(one.id) || today <= one.day) return []
    const held = read.some(
      (each) => each.day === one.day && each.card.sport === one.sport,
    )
    if (held) return []
    const near = [daysAfter(one.day, -1), daysAfter(one.day, 1)]
    const named = read
      .filter(
        (each) =>
          near.includes(each.day) &&
          each.card.sport === one.sport &&
          !taken.has(each.card.id),
      )
      .sort(
        (a, b) =>
          Math.abs(sessionAt(one) - a.at) - Math.abs(sessionAt(one) - b.at) ||
          a.at - b.at,
      )[0]
    return named === undefined
      ? []
      : [{ one, each: named, gap: Math.abs(sessionAt(one) - named.at) }]
  })
  claims.sort(
    (a, b) =>
      a.gap - b.gap ||
      sessionAt(a.one) - sessionAt(b.one) ||
      a.one.id.localeCompare(b.one.id),
  )
  for (const { one, each } of claims) {
    if (taken.has(each.card.id)) continue
    paired.set(one.id, { activity: each, adjacent: true })
    taken.add(each.card.id)
  }

  const pairs = sessions
    .filter((one) => paired.has(one.id))
    .map((one): MockPair => {
      const { activity: each, adjacent } = paired.get(one.id)!
      const time =
        each.card.seconds === null ? null : each.card.seconds / one.seconds
      const load =
        each.card.load === null || one.load === 0
          ? null
          : each.card.load / one.load
      const ratios = [time, load].filter((ratio) => ratio !== null)
      const kind: MatchKind | null =
        ratios.length === 0
          ? null
          : ratios.some((ratio) => ratio < LOW)
            ? 'partial'
            : ratios.some((ratio) => ratio > HIGH)
              ? 'exceeded'
              : 'done_as_planned'
      return {
        session: one,
        activity: each,
        adjacent,
        kind,
        time_ratio: time === null ? null : sixDecimals(time),
        load_ratio: load === null ? null : sixDecimals(load),
      }
    })
    .sort(
      (a, b) =>
        sessionAt(a.session) - sessionAt(b.session) ||
        a.session.id.localeCompare(b.session.id),
    )
  return {
    pairs,
    missed: sessions.filter(
      (one) => !paired.has(one.id) && today > daysAfter(one.day, 1),
    ),
    unplanned: read.filter(
      (each) => !taken.has(each.card.id) && generated.has(each.day),
    ),
  }
}

/** A pair as the Calendar's answer lists it. */
const calendarMatch = ({
  session,
  activity: each,
  ...judged
}: MockPair): CalendarMatch => ({
  session_id: session.id,
  session_day: session.day,
  session_title: session.title,
  activity_id: each.card.id,
  activity_day: each.day,
  activity_name: each.card.name,
  ...judged,
})

const A_DAY = /^\d{4}-\d{2}-\d{2}$/

// --- the page of one activity ----------------------------------------------------------------

const AN_INVENTED_ID = /^019ab2c0-0000-7000-8000-(\d{12})$/

/** What recorded it: the trainer rides come from Zwift, everything else from the watch. */
const deviceOf = (one: Invented) => (one.ours ? 'Zwift' : 'Garmin fenix 6')

/** The detail of the invented activity with this id, if there is one. */
function activity(
  id: string,
  scene: Scene,
  sports: SportScene = 'bike',
  weighted = false,
  planScene: PlanScene = 'planned',
  recordingScene: RecordingScene = 'drawn',
): ActivityDetail | undefined {
  const serial = Number(AN_INVENTED_ID.exec(id)?.[1] ?? Number.NaN)
  if (Number.isNaN(serial)) return undefined
  // The id holds the day it was invented for.
  const day = dayAt(Math.floor(serial / 10) * DAY_MS)
  const all = doneOn(day, sports, weighted, scene)
  const found = all.find((done) => done.card.id === id)
  if (!found) return undefined
  const { card: listed, one, paced, heart } = found
  const seconds = listed.seconds
  const elapsed = seconds === null ? null : seconds + Math.round(seconds * 0.04)
  const watts = one.ours ? 150 + (serial % 60) : null
  // The Saturday ride has a power meter too, and its numbers of ours are still
  // to be worked out. With a heart-rate load of ours it has none: a ride with
  // measured power never has that load.
  const metered =
    one.type === 'Ride' && one !== watchCopy && heart === undefined
  // The athlete's FTP from the first day of the one in force, and before it
  // the one Intervals.icu recorded on the ride.
  const held = ftpInForce(scene)
  const yours = held !== null && day >= held.valid_from
  const copies: ActivityCopy[] = all
    .filter(
      (other) =>
        other.card.id !== id &&
        listed.duplicate_group !== null &&
        other.card.duplicate_group === listed.duplicate_group,
    )
    .map((other) => ({
      id: other.card.id,
      start_time: other.card.start_time,
      type: other.card.type,
      name: other.card.name,
      device: deviceOf(other.one),
      counts: other.card.counts,
    }))
  return {
    id,
    origin: originOf(one),
    intervals_id: listed.intervals_id,
    timezone: 'America/Sao_Paulo',
    start_time: listed.start_time,
    day,
    sport: listed.sport,
    type: listed.type,
    name: listed.name,
    // Intervals.icu says indoor or not for rides, and for little else.
    indoor:
      one.sport === 'bike'
        ? one.type === 'VirtualRide' || one === watchCopy
        : (one.indoor ?? null),
    device: deviceOf(one),
    moving_seconds: listed.seconds,
    elapsed_seconds: elapsed,
    distance_m: listed.distance_m,
    // The server's work, done here as the stand-in for it: a run's moving time
    // over its distance, and that over its grade factor outdoors.
    pace: paceOf(one, listed.seconds, listed.distance_m),
    grade_adjusted_pace:
      one.grade === undefined
        ? null
        : mapNull(paceOf(one, listed.seconds, listed.distance_m), (pace) =>
            round(pace / (one.grade ?? 1)),
          ),
    // Nothing recorded of an entry typed in by hand.
    average_heartrate: seconds === null ? null : 118 + (serial % 30),
    average_watts: metered ? 172 : watts,
    normalized_watts: watts === null ? null : watts + 12.4,
    intervals_normalized_watts: watts === null ? null : watts + 13,
    load: listed.load,
    load_source: listed.load_source,
    // For a run or a swim, Intervals.icu's training load is its load from heart rate.
    intervals_load: paced
      ? paced.intervalsLoad
      : heart
        ? heart.intervalsHrLoad
        : listed.load === null
          ? null
          : Math.round(listed.load + (one.ours ? 2 : 0)),
    intervals_pace_load: paced?.intervalsPaceLoad ?? null,
    ftp: one.ours ? (yours ? held.value : 250) : null,
    ftp_source: one.ours ? (yours ? 'ours' : 'intervals') : null,
    // Ours whether it counts or not, with the threshold it used.
    pace_load: paced?.ours ?? null,
    threshold_pace: paced?.pace ?? null,
    threshold_pace_source: paced?.whose ?? null,
    // Ours whether it counts or not, with the heart rates it used.
    hr_load: heart?.ours ?? null,
    load_lthr: heart?.lthr ?? null,
    load_max_hr: heart?.maxHr ?? null,
    load_rest_hr: heart?.rest ?? null,
    hr_source: heart?.whose ?? null,
    hr_load_counts: heart ? heart.whose === 'ours' : null,
    intervals_hr_load: heart?.intervalsHrLoad ?? null,
    counts: listed.counts,
    duplicate_group: listed.duplicate_group,
    choice: said.get(id)?.choice ?? null,
    copies,
    // What was said of it, and a scene, are laid over this by `withConditions`.
    conditions: conditionsOf(recordedOf(one, serial), NOTHING_SAID, false),
    flags: [
      ...flagged(serial, one),
      ...(recordingScene !== 'flagged' || seconds === null || elapsed === null
        ? []
        : [
            ...flaggedInWork(
              keyWorkOf(
                id,
                one,
                day,
                recordedSeconds(one, seconds, elapsed),
                planScene,
                sports,
                weighted,
                scene,
                recordingScene,
              ),
              recordingScene,
            ),
            ...flaggedOnTheClimb(
              one,
              recordedSeconds(one, seconds, elapsed),
              recordingScene,
            ),
          ]),
    ],
    ...plannedOf(id, day, planScene, sports, weighted, scene),
    // An upload and a workout from Garmin have nothing of Intervals.icu's.
    ...(originOf(one) !== 'intervals' && {
      intervals_load: null,
      intervals_pace_load: null,
    }),
  }
}

/** A run's pace in seconds per km, as the server gives it; none on anything else. */
function paceOf(
  one: Invented,
  seconds: number | null,
  metres: number | null,
): number | null {
  if (one.sport !== 'run' || seconds === null || !metres) return null
  return round((seconds / metres) * 1000)
}

/** The value worked out from one that may be missing. */
const mapNull = <T, U>(value: T | null, then: (value: T) => U): U | null =>
  value === null ? null : then(value)

// --- how a workout went ----------------------------------------------------------------------

/**
 * Scenes of the check-in on the page of an activity. Open one with a scene in
 * the address, `/calendar/activity/<id>?check-in=badly`; it is read like
 * `recording=`, holds for every activity and goes with any other scene.
 *
 *   (none)   a ride, a run or a swim of the last 7 days that counts is asked
 *            about, anything else that counts has no answer and is not, and a
 *            copy set aside takes none
 *   asked    it is asked about: the form stands open
 *   given    an effort of 7 that felt good
 *   badly    an effort of 9 that felt weak, with two reasons
 *   hard     an effort of 9 that felt good, so the key session it carried out
 *            does not count towards the next level
 *   aside    a copy set aside, which takes no answer
 *   none     no answer, and not asked
 *   fuel     `given`, with what was taken: 90 g of carbohydrate and a gut of 3
 *   fuel-alone   the same taken and no word of how it went, so the form stands
 *                open, whatever the day, with the two fields filled
 *
 * What was taken stands beside the target of the planned session the activity
 * carried out, and alone where it carried out none:
 *
 *   /calendar/activity/cut-short?check-in=fuel        a planned range
 *   /calendar/activity/cut-short?check-in=fuel-alone  the same, the form open
 *   /calendar/activity/key-swim?check-in=fuel         a swim, with no target
 *   /calendar/activity/long-ride?check-in=fuel&plan=triathlon
 *                                                     no planned session
 *
 * The page of the session an activity carried out says it too, under the same
 * scene: "See the session" from `cut-short`, then `?check-in=fuel` after its
 * address.
 *
 * The form asks why at once under any of them for an activity that did its
 * planned session in part: `/calendar/activity/cut-short?check-in=asked`.
 *
 * What is saved or removed is kept, by scene, until the stand-in restarts. The
 * Calendar's cards read what was said with no scene, so a card's link goes
 * once its activity is answered.
 */
const CHECK_IN_SCENES = [
  'asked',
  'given',
  'badly',
  'hard',
  'aside',
  'none',
  'fuel',
  'fuel-alone',
] as const
type CheckInScene = (typeof CHECK_IN_SCENES)[number] | 'as-it-is'

function checkInSceneOf(referer: string | undefined): CheckInScene {
  if (referer === undefined) return 'as-it-is'
  let asked: string | null = null
  try {
    asked = new URL(referer).searchParams.get('check-in')
  } catch {
    // Not an address: the default scene.
  }
  return CHECK_IN_SCENES.find((one) => one === asked) ?? 'as-it-is'
}

/** What a check-in holds, each part null where the athlete did not say it. */
interface CheckedIn {
  answer: RatingAnswer | null
  fuel: FuelAnswer | null
  at: string
}

/** What was said of a workout, by scene and id; null once it was removed. */
const checkedIn = new Map<string, CheckedIn | null>()
const checkInKept = (id: string, scene: CheckInScene) => `${scene} ${id}`

const EFFORT_MIN = 1
const EFFORT_MAX = 10
const CARBS_MIN = 0
const CARBS_MAX = 2000
const GUT_MIN = 0
const GUT_MAX = 10
const FEELS: Feel[] = ['strong', 'good', 'normal', 'poor', 'weak']
const CHECK_IN_REASONS: CheckInReason[] = [
  'too_hard',
  'tired',
  'slept_badly',
  'ill',
  'short_of_food',
  'heat',
  'no_time',
  'pain',
  'equipment',
]
const ASK_DAYS = 7

/** The server's sentences, in English, as `words.json` has them. */
const CHECK_IN_ASIDE =
  'This recording is set aside. Answer on the one that counts.'
const EFFORT_OUT_OF_RANGE = 'The effort is a whole number from 1 to 10'
const CARBS_OUT_OF_RANGE =
  'The carbohydrate taken is a whole number of grams from 0 to 2000'
const GUT_OUT_OF_RANGE = 'How your gut felt is a whole number from 0 to 10'
const NOTHING_ANSWERED =
  'Answer the effort or how it felt, or log what you took'
const CHECK_IN_KEPT = 'Kept with this workout. It changes nothing in your plan.'
const CHECK_IN_HOLDS =
  'Rated 9 or 10 for effort, so this session does not count towards the next level.'
/** The effort from which the server's rule holds a level. */
const EFFORT_HOLDS = 9

/** Whether a workout with no answer is asked about, as the server decides. */
const isAskedAbout = (sport: Sport, day: string) =>
  sport !== 'other' && day > dayBefore(ASK_DAYS)

/** What the Calendar says of an activity's check-in. */
function checkInOnCalendar(
  one: CalendarActivity,
  day: string,
): CalendarActivity['check_in'] {
  if (!one.counts) return null
  if (checkedIn.get(checkInKept(one.id, 'as-it-is'))?.answer) return 'given'
  return isAskedAbout(one.sport, day) ? 'asked' : null
}

/** What a scene has said of every workout before anything is saved. */
function saidUnder(scene: CheckInScene, day: string): CheckedIn | null {
  const at = `${day}T21:20:00Z`
  const taken: FuelAnswer = { carbs_g: 90, gut: 3 }
  if (scene === 'fuel-alone') return { answer: null, fuel: taken, at }
  if (scene === 'given' || scene === 'fuel') {
    return {
      answer: { effort: 7, feel: 'good', reasons: [] },
      fuel: scene === 'fuel' ? taken : null,
      at,
    }
  }
  if (scene === 'hard') {
    return { answer: { effort: 9, feel: 'good', reasons: [] }, fuel: null, at }
  }
  if (scene === 'badly') {
    return {
      answer: { effort: 9, feel: 'weak', reasons: ['tired', 'slept_badly'] },
      fuel: null,
      at,
    }
  }
  return null
}

/** What a planned session takes, as its page says it: from the scene asked, else the first that has it. */
function fuelPlanned(id: string, asking: PlanScene): FuelSaid | null {
  for (const scene of [asking, ...PLAN_SCENES]) {
    for (const { sessions } of plannedOnCalendar(scene).values()) {
      const one = sessions.find((each) => each.id === id)
      if (one !== undefined) return fuelOf(one, sessions)
    }
  }
  return null
}

/** The server's division: grams an hour of the moving time, a half going up. */
const takenAnHour = (grams: number | null, moving: number | null) =>
  grams === null || moving === null || moving <= 0
    ? null
    : Math.floor((grams * 3600) / moving + 0.5)

/** The check-in of an activity as it stands. */
function checkInOf(
  found: ActivityDetail,
  scene: CheckInScene,
  planScene: PlanScene,
): CheckIn {
  const kept = checkedIn.get(checkInKept(found.id, scene))
  const aside = scene === 'aside' || !found.counts
  const said = aside
    ? null
    : kept === undefined
      ? saidUnder(scene, found.day)
      : kept
  // What was taken alone is no answer to how it went.
  const answer = said?.answer ?? null
  const state = aside
    ? 'set_aside'
    : answer
      ? 'given'
      : scene === 'asked' ||
          (scene !== 'none' && isAskedAbout(found.sport, found.day))
        ? 'asked'
        : 'none'
  return {
    state,
    not_asked: aside ? CHECK_IN_ASIDE : null,
    groups: ['rating', 'fuel'],
    rating: {
      effort_min: EFFORT_MIN,
      effort_max: EFFORT_MAX,
      feels: FEELS,
      reasons: CHECK_IN_REASONS,
      reason_after: ['poor', 'weak'],
      reason_at_once: found.planned?.kind === 'partial',
      answer,
    },
    fuel: {
      carbs_min: CARBS_MIN,
      carbs_max: CARBS_MAX,
      gut_min: GUT_MIN,
      gut_max: GUT_MAX,
      answer: said?.fuel ?? null,
      taken_g_per_hour: takenAnHour(
        said?.fuel?.carbs_g ?? null,
        found.moving_seconds,
      ),
      target: found.planned
        ? fuelPlanned(found.planned.session_id, planScene)
        : null,
    },
    answered_at: answer ? (said?.at ?? null) : null,
    // Only under `hard` is the workout one that the rule reads.
    changes: !answer
      ? null
      : scene === 'hard' && (answer.effort ?? 0) >= EFFORT_HOLDS
        ? CHECK_IN_HOLDS
        : CHECK_IN_KEPT,
  }
}

/** Read, keep or remove how a workout went, refusing in the server's order. */
function checkIn(
  method: string,
  found: ActivityDetail | undefined,
  sent: unknown,
  scene: CheckInScene,
  planScene: PlanScene,
): { status: number; body: unknown } {
  if (found === undefined) return NO_SUCH_ACTIVITY
  const now = () => ({ status: 200, body: checkInOf(found, scene, planScene) })
  if (method === 'GET') return now()
  const refuse = (status: number, detail: string) => ({
    status,
    body: { detail },
  })
  if (checkInOf(found, scene, planScene).state === 'set_aside') {
    return refuse(409, CHECK_IN_ASIDE.slice(0, -1))
  }
  const kept = checkInKept(found.id, scene)
  if (method === 'DELETE') {
    checkedIn.set(kept, null)
    return now()
  }
  const { rating, fuel } = (sent ?? {}) as Partial<CheckInSent>
  const carbs = fuel?.carbs_g ?? null
  const gut = fuel?.gut ?? null
  const effort = rating?.effort ?? null
  const feel = rating?.feel ?? null
  if (effort !== null && (effort < EFFORT_MIN || effort > EFFORT_MAX)) {
    return refuse(422, EFFORT_OUT_OF_RANGE)
  }
  if (
    carbs !== null &&
    (!Number.isInteger(carbs) || carbs < CARBS_MIN || carbs > CARBS_MAX)
  ) {
    return refuse(422, CARBS_OUT_OF_RANGE)
  }
  if (gut !== null && (gut < GUT_MIN || gut > GUT_MAX)) {
    return refuse(422, GUT_OUT_OF_RANGE)
  }
  const rated = effort !== null || feel !== null
  const took = carbs !== null || gut !== null
  if (!rated && !took) return refuse(422, NOTHING_ANSWERED)
  checkedIn.set(kept, {
    answer: rated
      ? {
          effort,
          feel,
          reasons: CHECK_IN_REASONS.filter((one) =>
            rating?.reasons.includes(one),
          ),
        }
      : null,
    fuel: took ? { carbs_g: carbs, gut } : null,
    at: new Date().toISOString(),
  })
  return now()
}

// --- the conditions of a workout -------------------------------------------------------------

/**
 * Scenes of the conditions on the page of an activity. Open one with a scene in
 * the address, `/calendar/activity/<id>?conditions=marked`; it is read like
 * `recording=`, holds for every activity and goes with any other scene.
 *
 *   (none)    a ride or a run outdoors has a device's temperature and a mean
 *             altitude, anything else has neither, and nothing is said; it is
 *             marked hot once heat is a reason saved in its check-in, and by
 *             the profile's two numbers. The workouts of `MARKED_HERE` have
 *             more: they are the log's on Statistics, and open from there
 *   weather   a temperature by the weather record, and a mean altitude
 *   typed     a temperature the athlete typed over the device's, and marked hot
 *             by hand
 *   marked    marked hot by heat in the check-in, which the check-in's own part
 *             of the page does not show, and at altitude by hand
 *   number    marked hot and at altitude by the profile's two numbers, 30 °C and
 *             1,800 m until Settings changes them; hot only a ride or a run
 *             outdoors, as `/calendar/activity/long-ride?conditions=number`
 *   indoors   a device's temperature alone, with no altitude
 *   none      nothing recorded and nothing said
 *
 * A copy set aside keeps what was recorded and has no mark, under any of them.
 * What is saved is kept, by scene, until the stand-in restarts.
 */
const CONDITIONS_SCENES = [
  'weather',
  'typed',
  'marked',
  'number',
  'indoors',
  'none',
] as const
type ConditionsScene = (typeof CONDITIONS_SCENES)[number] | 'as-it-is'

function conditionsSceneOf(referer: string | undefined): ConditionsScene {
  if (referer === undefined) return 'as-it-is'
  let asked: string | null = null
  try {
    asked = new URL(referer).searchParams.get('conditions')
  } catch {
    // Not an address: the default scene.
  }
  return CONDITIONS_SCENES.find((one) => one === asked) ?? 'as-it-is'
}

/** What a workout's record holds, each null without one. */
interface Recorded {
  weather: number | null
  device: number | null
  altitude: number | null
}

const NOTHING_RECORDED: Recorded = {
  weather: null,
  device: null,
  altitude: null,
}
const NOTHING_SAID: SaidConditions = {
  hot: null,
  at_altitude: null,
  temperature_c: null,
}

/** What each scene starts from, before anything is saved. */
const UNDER_CONDITIONS: Record<
  (typeof CONDITIONS_SCENES)[number],
  { recorded: Recorded; said: SaidConditions; heat: boolean }
> = {
  weather: {
    recorded: { weather: 24, device: 28, altitude: 812 },
    said: NOTHING_SAID,
    heat: false,
  },
  typed: {
    recorded: { weather: null, device: 35, altitude: 812 },
    said: { ...NOTHING_SAID, hot: true, temperature_c: 31 },
    heat: false,
  },
  marked: {
    recorded: { weather: null, device: 29, altitude: 2350 },
    said: { ...NOTHING_SAID, at_altitude: true },
    heat: true,
  },
  number: {
    recorded: { weather: 33, device: 36, altitude: 2140 },
    said: NOTHING_SAID,
    heat: false,
  },
  indoors: {
    recorded: { weather: null, device: 26, altitude: null },
    said: NOTHING_SAID,
    heat: false,
  },
  none: { recorded: NOTHING_RECORDED, said: NOTHING_SAID, heat: false },
}

/** What was recorded of an invented activity: outdoors, on a bike or on foot. */
function recordedOf(one: Invented, serial: number): Recorded {
  const outdoors =
    isARideOutdoors(one) || (one.sport === 'run' && one.indoor !== true)
  return outdoors && one.minutes !== null
    ? {
        weather: null,
        device: 17 + (serial % 9),
        altitude: 740 + (serial % 60),
      }
    : NOTHING_RECORDED
}

/** The two numbers of the profile that mark a workout. */
type ConditionNumbers = Pick<Profile, 'hot_from_c' | 'altitude_from_m'>
const NO_NUMBERS: ConditionNumbers = { hot_from_c: null, altitude_from_m: null }

/** Whether heat may be marked by the number: a ride or a run not known to be indoors. */
const isInTheAir = ({
  sport,
  indoor,
}: {
  sport: Sport
  indoor: boolean | null
}) => (sport === 'bike' || sport === 'run') && indoor !== true

/** What is shown of a workout's conditions, as the server decides it. */
function conditionsOf(
  recorded: Recorded,
  said: SaidConditions,
  heat: boolean,
  numbers: ConditionNumbers = NO_NUMBERS,
  inTheAir = false,
): ActivityConditions {
  const mark = (
    hand: boolean | null,
    otherwise: 'check_in' | 'number' | null,
  ): ConditionMark =>
    hand === null
      ? { marked: otherwise !== null, by: otherwise, removed: false }
      : hand
        ? { marked: true, by: 'hand', removed: false }
        : { marked: false, by: null, removed: otherwise !== null }
  const source =
    said.temperature_c !== null
      ? 'typed'
      : recorded.weather !== null
        ? 'weather'
        : recorded.device !== null
          ? 'device'
          : null
  const celsius = said.temperature_c ?? recorded.weather ?? recorded.device
  const reaches = (value: number | null, from: number | null) =>
    value !== null && from !== null && value >= from
  const hotByNumber = inTheAir && reaches(celsius, numbers.hot_from_c)
  return {
    temperature_c: celsius,
    temperature_source: source,
    altitude_m: recorded.altitude,
    hot: mark(said.hot, heat ? 'check_in' : hotByNumber ? 'number' : null),
    at_altitude: mark(
      said.at_altitude,
      reaches(recorded.altitude, numbers.altitude_from_m) ? 'number' : null,
    ),
    said,
  }
}

/** What a workout of the log has with no scene. */
interface Here {
  recorded: Recorded
  said?: SaidConditions
  /** Heat is a reason in its check-in, which that part of its page does not show. */
  heat?: boolean
}

/**
 * The workouts that are marked with no scene, by days from this week's Monday
 * and by name: by hand, by the check-in and by each of the profile's numbers,
 * with a temperature of each source, and some with both marks. None is one of
 * `KEY_ACTIVITIES`, whose conditions the scenes above show.
 */
const MARKED_HERE: (Here & { after: number; name: string })[] = [
  {
    after: -2,
    name: 'Long ride with the Saturday group',
    recorded: { weather: 33, device: 36, altitude: 2080 },
  },
  {
    after: -5,
    name: 'Easy run',
    recorded: { weather: null, device: 32, altitude: 760 },
  },
  {
    after: -16,
    name: 'Long ride with the Saturday group',
    recorded: { weather: 27, device: 31, altitude: 1240 },
    heat: true,
  },
  {
    after: -18,
    name: 'Sweet spot on the trainer',
    recorded: NOTHING_RECORDED,
    said: { hot: true, at_altitude: null, temperature_c: 29 },
  },
  {
    after: -23,
    name: 'Long ride with the Saturday group',
    recorded: { weather: 19, device: 22, altitude: 1650 },
    said: { hot: null, at_altitude: true, temperature_c: null },
  },
  {
    after: -40,
    name: 'Easy run',
    recorded: { weather: null, device: 21, altitude: 2310 },
  },
  {
    after: -117,
    name: 'Easy run',
    recorded: { weather: 34, device: null, altitude: 620 },
  },
  {
    after: -247,
    name: 'Long ride with the Saturday group',
    recorded: { weather: 12, device: 15, altitude: 1910 },
  },
]

/** What the workouts of `MARKED_HERE` have, by id: an id changes with the week. */
const markedHere = (): Map<string, Here> =>
  new Map(
    MARKED_HERE.flatMap(({ after, name, ...here }) => {
      const day = daysAfter(mondayOf(dayBefore(0)), after)
      const done = doneOn(day).find(({ one }) => one.name === name)
      return done === undefined ? [] : [[done.card.id, here] as const]
    }),
  )

/** What was said of a workout's conditions, by scene and id. */
const conditionsSaid = new Map<string, SaidConditions>()
const conditionsKept = (id: string, scene: ConditionsScene) => `${scene} ${id}`

/** The detail of an activity with its conditions as they stand under the scenes. */
function withConditions(
  found: ActivityDetail,
  scene: ConditionsScene,
  checkInScene: CheckInScene,
  planScene: PlanScene,
  numbers: ConditionNumbers,
): ActivityDetail {
  const under: Here | undefined =
    scene === 'as-it-is' ? markedHere().get(found.id) : UNDER_CONDITIONS[scene]
  // Of any other, nothing was said yet, so the detail holds what was recorded.
  const recorded = under?.recorded ?? {
    ...NOTHING_RECORDED,
    device: found.conditions.temperature_c,
    altitude: found.conditions.altitude_m,
  }
  if (!found.counts) {
    return { ...found, conditions: conditionsOf(recorded, NOTHING_SAID, false) }
  }
  const said =
    conditionsSaid.get(conditionsKept(found.id, scene)) ??
    under?.said ??
    NOTHING_SAID
  const heat =
    under?.heat === true ||
    checkInOf(found, checkInScene, planScene).rating.answer?.reasons.includes(
      'heat',
    ) === true
  return {
    ...found,
    conditions: conditionsOf(recorded, said, heat, numbers, isInTheAir(found)),
  }
}

/** The server's sentences, in English, as `words.json` has them. */
const CONDITIONS_ASIDE =
  'This recording is set aside. Mark the one that counts.'
const TEMPERATURE_OUT_OF_RANGE =
  'A temperature is a whole number from -40 to 60'
const TEMPERATURE_MIN = -40
const TEMPERATURE_MAX = 60

/** Keep what is said of a workout's conditions, refusing in the server's order. */
function sayConditions(
  found: ActivityDetail | undefined,
  sent: unknown,
  scene: ConditionsScene,
  checkInScene: CheckInScene,
  planScene: PlanScene,
  numbers: ConditionNumbers,
): { status: number; body: unknown } {
  if (found === undefined) return NO_SUCH_ACTIVITY
  if (!found.counts) {
    return { status: 409, body: { detail: CONDITIONS_ASIDE.slice(0, -1) } }
  }
  const said = {
    ...NOTHING_SAID,
    ...(sent as Partial<SaidConditions> | undefined),
  }
  const typed = said.temperature_c
  if (
    typed !== null &&
    !(
      Number.isInteger(typed) &&
      typed >= TEMPERATURE_MIN &&
      typed <= TEMPERATURE_MAX
    )
  ) {
    return { status: 422, body: { detail: TEMPERATURE_OUT_OF_RANGE } }
  }
  conditionsSaid.set(conditionsKept(found.id, scene), said)
  return {
    status: 200,
    body: withConditions(found, scene, checkInScene, planScene, numbers)
      .conditions,
  }
}

// --- the log of heat and altitude (Statistics) -----------------------------------------------

/**
 * Scenes of the log of heat and altitude on Statistics. Open one with a scene
 * in the address, `/statistics?conditions-log=none`; it goes with any other.
 *
 *   (none)   the workouts of `MARKED_HERE`, with the profile's two numbers, and
 *            any other marked since: by hand or by the check-in on its page with
 *            no scene, or by a number changed in Settings. Volume, Intensity,
 *            Sessions done as planned and Recovery signals count the same ones
 *   none     no workout is marked and neither number is set, so none of those
 *            sections says anything of it
 *
 * With one number alone, or a year with none marked and the numbers set, clear
 * or raise them on `/settings#profile` first.
 */
function conditionsLogIsEmpty(referer: string | undefined): boolean {
  if (referer === undefined) return false
  try {
    return new URL(referer).searchParams.get('conditions-log') === 'none'
  } catch {
    // Not an address: the default scene.
    return false
  }
}

/** Every workout marked in the invented history, newest first, as its page says it with no scene. */
function markedLog(numbers: ConditionNumbers): MarkedSession[] {
  const marked = markedHere()
  return Array.from({ length: DAYS }, (_, back) => dayBefore(back))
    .flatMap((day) => doneOn(day).map((done) => ({ day, ...done })))
    .filter(({ card: listed }) => listed.counts)
    .map(({ day, card: listed, one }): MarkedSession => {
      const { id } = listed
      const here = marked.get(id)
      const serial = Number(AN_INVENTED_ID.exec(id)![1])
      const conditions = conditionsOf(
        here?.recorded ?? recordedOf(one, serial),
        conditionsSaid.get(conditionsKept(id, 'as-it-is')) ??
          here?.said ??
          NOTHING_SAID,
        here?.heat === true ||
          checkedIn
            .get(checkInKept(id, 'as-it-is'))
            ?.answer?.reasons.includes('heat') === true,
        numbers,
        isInTheAir({
          sport: one.sport,
          indoor: isOnTheTrainer(one) || one.indoor === true,
        }),
      )
      const logged = ({ marked: is, by }: ConditionMark) => ({ marked: is, by })
      return {
        activity_id: id,
        day,
        start: listed.start_time,
        sport: listed.sport,
        type: listed.type,
        name: listed.name,
        hot: logged(conditions.hot),
        at_altitude: logged(conditions.at_altitude),
        temperature_c: conditions.temperature_c,
        temperature_source: conditions.temperature_source,
        altitude_m: conditions.altitude_m,
      }
    })
    .filter((one) => one.hot.marked || one.at_altitude.marked)
    .sort((a, b) => b.start.localeCompare(a.start))
}

/** The log of the last `weeks` weeks; its counts are of the last days, whatever the weeks. */
function conditionsLog(
  weeks: number,
  log: MarkedSession[],
  numbers: ConditionNumbers,
): ConditionsLog {
  const first = daysAfter(mondayOf(dayBefore(0)), -7 * (weeks - 1))
  const countsOf = (kind: 'hot' | 'at_altitude') => {
    const since = (days: number) =>
      log.filter((one) => one[kind].marked && one.day > dayBefore(days)).length
    return { days_14: since(14), days_28: since(28) }
  }
  return {
    today: dayBefore(0),
    hot_from_c: numbers.hot_from_c,
    altitude_from_m: numbers.altitude_from_m,
    note: 'A record of the conditions you trained in. It is not advice on training in heat or at altitude.',
    hot: countsOf('hot'),
    at_altitude: countsOf('at_altitude'),
    sessions: log.filter((one) => one.day >= first),
  }
}

// --- the recording of one activity -----------------------------------------------------------

/**
 * Scenes of the recording on the page of an activity. Open one with a scene
 * in the address, `/calendar/activity/<id>?recording=refused`; it is read like
 * `rides=`, holds for every activity and goes with any of the other scenes.
 *
 *   (none)        what was recorded of it is drawn; of an entry typed in by
 *                 hand, "Ride to work", there is nothing
 *   not-fetched   it is still to be fetched
 *   refused       Intervals.icu did not give it
 *   none          there is no recording
 *   short         a key session was one of six repeats of three minutes, too
 *                 short for a rise of heart rate
 *   flagged       no heart rate was read in part of a key session's second
 *                 repeat, or of the Saturday ride's climb; the page lists it
 *                 among what a check flagged
 *   flat          a ride outdoors had no long climb, so its road has none
 *
 * The planned work stands on the recording of an activity that carried out a
 * key session. An activity's id changes with the week, so the four of the week
 * two weeks before this one, and that week's Saturday ride, have an address of
 * their own that does not (`KEY_ACTIVITIES`), and every look at the repeats is
 * one of these:
 *
 *   /calendar/activity/key-ride                     four times 8 minutes by
 *                                                   power, with rises
 *   /calendar/activity/key-run                      four times 6 minutes, read
 *                                                   by grade-adjusted pace
 *   /calendar/activity/key-ride?recording=short     short repeats, no rise
 *   /calendar/activity/cut-short                    the fourth not found
 *   /calendar/activity/key-ride?recording=flagged   the second one flagged
 *   /calendar/activity/key-swim                     not measured
 *
 * And every look at the climbs is one of these:
 *
 *   /calendar/activity/long-ride                    a ride's long climb, with power
 *   /calendar/activity/long-ride?sports=confirmed   the same with no power
 *   /calendar/activity/long-ride?recording=flagged  the climb flagged
 *   /calendar/activity/long-ride?recording=flat     no climb on the road
 *   /calendar/activity/key-run                      a run's one or two short climbs
 *   /calendar/activity/key-ride                     indoors: nothing of climbs
 *   /calendar/activity/key-swim                     a swim: nothing of them
 *
 * And every look at the route, whose scenes (`ROUTE_SCENES`) go with these, is
 * one of these, after a press of "Show the route":
 *
 *   /calendar/activity/long-ride                    a loop with a hole and a climb
 *   /calendar/activity/key-run                      out and back, with its climbs
 *   /calendar/activity/long-ride?recording=flat     the loop with no climb
 *   /calendar/activity/long-ride?route=apart        the loop with no dot and no climb
 *   /calendar/activity/long-ride?route=no-tiles     the map with none of its pictures
 *   /calendar/activity/long-ride?route=none         no positions: the server's sentence
 *   /calendar/activity/long-ride?route=away         Intervals.icu could not be reached
 *   /calendar/activity/key-ride                     a virtual road: a figure of eight
 *                                                   with no map, and the sentence that
 *                                                   says so
 *   /calendar/activity/key-swim                     in a pool: no button
 */
const RECORDING_SCENES = [
  'drawn',
  'not-fetched',
  'refused',
  'none',
  'short',
  'flagged',
  'flat',
] as const
type RecordingScene = (typeof RECORDING_SCENES)[number]

function recordingSceneOf(referer: string | undefined): RecordingScene {
  if (referer === undefined) return 'drawn'
  let asked: string | null = null
  try {
    asked = new URL(referer).searchParams.get('recording')
  } catch {
    // Not an address: the default scene.
  }
  return RECORDING_SCENES.find((one) => one === asked) ?? 'drawn'
}

/** The activities that have an address of their own, those of key sessions, a ride outdoors and a steady ride: days from this week's Monday, and what was done. */
const KEY_ACTIVITIES: Record<string, { after: number; name: string }> = {
  'key-ride': { after: -9, name: 'Evening threshold repeats' },
  'key-run': { after: -12, name: 'Easy run' },
  'cut-short': { after: -14, name: 'Threshold repeats, cut short' },
  'key-swim': { after: -14, name: 'Squad swim' },
  'long-ride': { after: -9, name: 'Long ride with the Saturday group' },
  'steady-ride': { after: -11, name: 'Sweet spot on the trainer' },
}

/** The id an address names: that of a key activity, or the address's own. */
function activityIdOf(named: string): string {
  const key = Object.hasOwn(KEY_ACTIVITIES, named)
    ? KEY_ACTIVITIES[named]
    : undefined
  if (key === undefined) return named
  const day = daysAfter(mondayOf(dayBefore(0)), key.after)
  return doneOn(day).find(({ one }) => one.name === key.name)?.card.id ?? named
}

/** What the server answers when there is nothing to draw, in its own sentences. */
function notDrawn(
  state: Exclude<RecordingState, 'drawn'>,
  sentence: string,
): Recording {
  return {
    state,
    sentence,
    flags: [],
    point_seconds: 1,
    seconds: [],
    distance_m: null,
    power: null,
    heart_rate: null,
    pace: null,
    altitude: null,
    gradient_percent: null,
    gradient_window_m: null,
    work: null,
    climbs: null,
    route_offered: false,
  }
}

const NOT_FETCHED = notDrawn(
  'not_fetched',
  "The activity's recording is not fetched yet.",
)
const RECORDING_REFUSED = notDrawn(
  'refused',
  "Intervals.icu did not give this activity's recording.",
)
const NOT_RECORDED = notDrawn('none', 'This activity has no recording.')

/** The most points a recording is drawn with, and the most watts that are no spike, as on the server. */
const MOST_POINTS = 600
const REAL_WATTS = 2_000

/** One reading a second, null where there is none. */
type Samples = (number | null)[]

/** From -1 to 1 and back once in `period` seconds. */
const swing = (second: number, period: number) =>
  Math.sin((second / period) * 2 * Math.PI)

/** From -0.5 to 0.5, jumping about from one second to the next, the same every time. */
const jitter = (second: number) => ((second * 7_919) % 101) / 100 - 0.5

/** How hard a second of the workout is, 1 being its average or near it. */
function effortAt(
  one: Invented,
  second: number,
  total: number,
  flat: boolean,
): number {
  if (one.sport === 'swim') return second % 270 < 240 ? 1.1 : 0.7
  if (one.sport === 'bike' && isOnTheTrainer(one)) {
    // Ten minutes easy, four times eight minutes hard and three easy, then easy.
    const into = second - 600
    if (into < 0) return 0.65 + second / 6_000
    if (into >= 4 * 660) return 0.6
    return into % 660 < 480 ? 1.35 : 0.65
  }
  if (one.sport === 'bike') {
    const climb = flat ? null : onTheClimb(second / total)
    return (
      (climb === 'up' ? 1.35 : climb === 'down' ? 0.45 : 0.95) +
      0.2 * swing(second, 840) +
      0.12 * swing(second, 130)
    )
  }
  return 1 + 0.06 * swing(second, 1_260) + 0.04 * swing(second, 170)
}

/**
 * The ride of the steady work's scenes: ten minutes to warm up, then one power
 * to the end, with a heart rate that rises eight beats meanwhile.
 */
const steadyEffortAt = (second: number) =>
  second < 600 ? 0.7 + second / 2_400 : 1
const steadyDriftAt = (second: number, total: number) =>
  -4 + (8 * Math.max(0, second - 600)) / (total - 900)

const isOnTheTrainer = (one: Invented) =>
  one.type === 'VirtualRide' || one === watchCopy

const isARideOutdoors = (one: Invented) =>
  one.sport === 'bike' && !isOnTheTrainer(one)

/** A ride outdoors has one long climb, and stops at its top. */
function onTheClimb(share: number): 'up' | 'down' | null {
  if (share >= 0.35 && share < 0.55) return 'up'
  return share >= 0.6 && share < 0.75 ? 'down' : null
}

/** How fast a ride outdoors goes on its climb, 1 being its average or near it: slowly up, whatever the effort. */
const ON_THE_CLIMB = { up: 0.5, down: 1.7 }

/** The height of that climb, by the kilometres of the ride: 410 m on the Saturday's. */
const CLIMB_M_PER_KM = 4.85

/**
 * Metres above the sea, on a ride with the climb or a run over low hills.
 * `moved` is the second without what was stood still: a road does not rise
 * under somebody who stops.
 */
function altitudeAt(
  one: Invented,
  second: number,
  moved: number,
  total: number,
  flat: boolean,
): number {
  if (one.sport === 'run') {
    return 740 + 9 * swing(moved, 900) + 14 * swing(moved, 1_500)
  }
  // The low hills are at their highest at the climb's top, so that the road
  // goes on rising no further than where the rider stops.
  const low = 740 + 9 * swing(moved - 0.55 * total + 900 / 4, 900)
  if (flat) return low
  const share = second / total
  const climbed =
    share < 0.35 || share >= 0.75
      ? 0
      : share < 0.55
        ? (share - 0.35) / 0.2
        : share < 0.6
          ? 1
          : (0.75 - share) / 0.15
  return low + CLIMB_M_PER_KM * (one.km ?? 0) * climbed
}

/** One step of a key session as it was done, and where: whole seconds from the start of the recording. */
interface StepDone {
  kind: SessionStep['kind']
  seconds: number
  target: [number, number]
  /** Its place in a repeat, as the server counts it; null outside one. */
  place: Pick<RepeatRow, 'block' | 'number' | 'of'>
  /** Null for a step the ride or the run was over before. */
  from: number | null
}

/** The key session an activity carried out, and how it was done. */
interface KeyWorkDone {
  session: PlanSession
  /** Null when the work is not measured, `unmeasured` then saying why. */
  channel: WorkChannel | null
  unmeasured: SessionWorkUnmeasured | null
  steps: StepDone[]
}

const CHANNELS: Partial<Record<SessionStep['anchor'], WorkChannel>> = {
  ftp: 'power',
  threshold_pace: 'pace',
  lthr: 'heart_rate',
}

/** The `short` scene's work: six times 3 minutes at the session's own target, with 1 minute easy. */
function shortRepeats(
  steps: PlannedSessionDetail['steps'],
): PlannedSessionDetail['steps'] {
  const work = workSteps(steps)[0]
  return work === undefined
    ? steps
    : [
        {
          count: 6,
          steps: [
            { ...work, seconds: 180 },
            { ...work, kind: 'recovery', seconds: 60 },
          ],
        },
      ]
}

/**
 * The key session an activity of `total` seconds carried out, its steps laid
 * on it one after another; null when it carried out none. What comes before
 * the work is as long as planned where there is room for it, and shorter in an
 * activity shorter than its session. The ride cut short had time for three
 * repeats.
 */
function keyWorkOf(
  id: string,
  one: Invented,
  day: string,
  total: number,
  planScene: PlanScene,
  sports: SportScene,
  weighted: boolean,
  scene: Scene,
  recordingScene: RecordingScene,
): KeyWorkDone | null {
  const session = matching(
    day,
    day,
    planScene,
    sports,
    weighted,
    scene,
  ).pairs.find((pair) => pair.activity.card.id === id)?.session
  if (session === undefined || !session.key) return null
  const twoKinds = twoKindsOf(planScene, mondayOf(session.day), session)
  const planned = stepsOf(session, twoKinds).steps
  const anchor = workSteps(planned)[0]?.anchor
  if (anchor === undefined) return null
  const channel = CHANNELS[anchor] ?? null
  if (channel === null || twoKinds) {
    return {
      session,
      channel: null,
      unmeasured: twoKinds ? WORK_UNMEASURED.two_anchors : WORK_UNMEASURED.swim,
      steps: [],
    }
  }

  const nowhere = { block: null, number: null, of: null }
  let block = 0
  const unrolled = (
    recordingScene === 'short' ? shortRepeats(planned) : planned
  ).flatMap((item): Omit<StepDone, 'from'>[] => {
    if (!('count' in item)) return [{ ...item, place: nowhere }]
    const of =
      item.count * item.steps.filter((step) => step.kind === 'work').length
    if (of > 0) block += 1
    let number = 0
    return Array.from({ length: item.count }, () => item.steps)
      .flat()
      .map((step) => ({
        ...step,
        place: step.kind === 'work' ? { block, number: ++number, of } : nowhere,
      }))
  })
  const first = unrolled.findIndex((step) => step.kind === 'work')
  const last = unrolled.findLastIndex((step) => step.kind === 'work')
  let left = one === CUT_SHORT ? 3 : Infinity
  const doing = unrolled.slice(first, last + 1).map((step) => ({
    step,
    done: step.kind === 'work' ? left-- > 0 : left > 0,
  }))
  const lengthOf = (steps: { seconds: number }[]) =>
    steps.reduce((sum, step) => sum + step.seconds, 0)
  const room =
    total - lengthOf(doing.flatMap(({ step, done }) => (done ? [step] : [])))
  let at = Math.max(
    0,
    Math.min(lengthOf(unrolled.slice(0, first)) || 600, Math.round(0.6 * room)),
  )
  return {
    session,
    channel,
    unmeasured: null,
    steps: doing.map(({ step, done }): StepDone => {
      const from = at
      if (!done || from + step.seconds > total) return { ...step, from: null }
      at += step.seconds
      return { ...step, from }
    }),
  }
}

/**
 * Where in its range each repeat of a session of the earlier week was held, 0
 * at the easy end and 1 at the hard one, by the session's serial past the
 * week's first: near what `MEASURED_EARLIER` says of the same session.
 */
const HELD_AT: Record<number, number[]> = {
  2: [0.3, 0.6, 0.4],
  3: [1.5, 1.3, 1.7, 0.6],
  4: [0.4, 0.5, 0.7, 1.4],
  6: [0.6, 0.4, 0.7, -0.4],
}

/** What a work step was held at, in its target's unit: the `turn`th of its session. */
function heldAt({ target }: StepDone, turn: number, work: KeyWorkDone): number {
  const early = (startOf(daysAfter(mondayOf(dayBefore(0)), -14)) / DAY_MS) * 10
  const serial = Number(AN_INVENTED_SESSION.exec(work.session.id)?.[1]) - early
  const places = HELD_AT[serial] ?? [0.4, 0.6, 0.5, 0.7]
  const share = places[turn % places.length]!
  const [low, high] = target
  return work.channel === 'pace'
    ? high - share * (high - low)
    : low + share * (high - low)
}

/** What the server says beside a repeat's numbers (`app/adaptation/repeats.py`). */
const HR_END_SECONDS = 30
const HR_RISE_MIN_SECONDS = 240

/**
 * The work found on the recording, a row a repeat, from the samples the charts
 * are thinned from: `effort` in watts, metres a second or beats. The server
 * works all of this out (`app/adaptation/repeats.py`), never the app; the
 * stand-in does it in the server's place, so that the table and the charts
 * agree.
 */
function recordingWork(
  work: KeyWorkDone,
  effort: Samples | null,
  heart: Samples,
  flags: FlaggedStretch[],
  paceRead: PaceRead | null,
): RecordingWork {
  const { channel } = work
  const meanOf = (samples: Samples, from: number, to: number) => {
    const readings = samples.slice(from, to).filter((one) => one !== null)
    return readings.length === 0
      ? null
      : readings.reduce((sum, one) => sum + one, 0) / readings.length
  }
  const firstOfBlock = new Map<number, number | null>()
  const row = (step: StepDone): RepeatRow => {
    const [low, high] = step.target
    const planned = { ...step.place, seconds: step.seconds, low, high }
    if (step.from === null || effort === null) {
      return {
        ...planned,
        found: false,
        starts_at: null,
        ends_at: null,
        held: null,
        verdict: null,
        hr_end: null,
        hr_rise: null,
        flagged: false,
      }
    }
    const { from } = step
    const to = from + step.seconds
    const mean = meanOf(effort, from, to)
    const held = mapNull(mean, (value) =>
      Math.round(channel === 'pace' ? 1_000 / value : value),
    )
    const hrEnd = mapNull(meanOf(heart, to - HR_END_SECONDS, to), Math.round)
    const { block } = step.place
    const firstOne = block === null ? undefined : firstOfBlock.get(block)
    if (block !== null && firstOne === undefined) {
      firstOfBlock.set(block, hrEnd)
    }
    return {
      ...planned,
      found: true,
      starts_at: from,
      ends_at: to,
      held,
      verdict: mapNull(held, (value) =>
        value >= low && value <= high
          ? 'in'
          : value > high !== (channel === 'pace')
            ? 'above'
            : 'below',
      ),
      hr_end: hrEnd,
      hr_rise:
        firstOne === undefined ||
        firstOne === null ||
        hrEnd === null ||
        step.seconds < HR_RISE_MIN_SECONDS
          ? null
          : hrEnd - firstOne,
      flagged: flags.some(
        (flag) => from <= flag.end_seconds && flag.start_seconds < to,
      ),
    }
  }
  return {
    session_id: work.session.id,
    channel,
    unmeasured: work.unmeasured,
    pace_read: paceRead,
    repeats: work.steps.filter((step) => step.kind === 'work').map(row),
    hr_end_seconds: HR_END_SECONDS,
    hr_rise_min_seconds: HR_RISE_MIN_SECONDS,
  }
}

/** Under `flagged`, the heart rate that dropped out inside the second repeat; else nothing. */
function flaggedInWork(
  work: KeyWorkDone | null,
  recordingScene: RecordingScene,
): FlaggedStretch[] {
  const second = work?.steps.filter((step) => step.kind === 'work')[1]
  if (recordingScene !== 'flagged' || !second || second.from === null) return []
  return [
    {
      kind: 'hr_dropout',
      start_seconds: second.from + 120,
      end_seconds: second.from + 210,
      left_out_of: [],
    },
  ]
}

/** Under `flagged`, the heart rate that dropped out on a ride's climb; else nothing. */
function flaggedOnTheClimb(
  one: Invented,
  total: number,
  recordingScene: RecordingScene,
): FlaggedStretch[] {
  if (recordingScene !== 'flagged' || !isARideOutdoors(one)) return []
  const start = Math.round(0.4 * total)
  return [
    {
      kind: 'hr_dropout',
      start_seconds: start,
      end_seconds: start + 180,
      left_out_of: [],
    },
  ]
}

/** The length of the recording: a ride outdoors and a run hold their pauses. */
const recordedSeconds = (one: Invented, moving: number, elapsed: number) =>
  isARideOutdoors(one) || one.sport === 'run' ? elapsed : moving

/**
 * What was recorded of the invented activity with this id, second by second
 * and then thinned the way the server does it; undefined when there is no such
 * activity. No draw of it differs from another: nothing here is random.
 *
 *   on the trainer        power in blocks, a heart rate that follows it, a distance
 *   the Saturday ride     power, heart rate, distance and altitude over a climb,
 *                         with a pause in which nothing was recorded; no power
 *                         once a weighting gives it a heart-rate load of ours
 *   a gravel ride         the same without power
 *   a run                 pace, heart rate, distance, altitude outdoors, with a stop
 *   anything else         the heart rate alone
 *
 * One that carried out a key session is laid out as that session: its work
 * where the steps have it, near its targets, with a heart rate that drifts up,
 * and the rest as easy as the activity's own averages ask.
 */
function recording(
  id: string,
  scene: Scene,
  sports: SportScene,
  weighted: boolean,
  recordingScene: RecordingScene,
  planScene: PlanScene,
): Recording | undefined {
  const detail = activity(
    id,
    scene,
    sports,
    weighted,
    planScene,
    recordingScene,
  )
  if (detail === undefined) return undefined
  if (recordingScene === 'not-fetched') return NOT_FETCHED
  if (recordingScene === 'refused') return RECORDING_REFUSED
  if (recordingScene === 'none') return NOT_RECORDED
  const one = doneOn(detail.day).find((done) => done.card.id === id)?.one
  const { moving_seconds: moving, elapsed_seconds: elapsed } = detail
  if (one === undefined || moving === null || elapsed === null) {
    return NOT_RECORDED
  }

  const outdoors = isARideOutdoors(one)
  const flat = recordingScene === 'flat'
  const run = one.sport === 'run'
  // What is not moving time is one stop, at the top of the ride's climb.
  const total = recordedSeconds(one, moving, elapsed)
  const work = keyWorkOf(
    id,
    one,
    detail.day,
    total,
    planScene,
    sports,
    weighted,
    scene,
    recordingScene,
  )
  const done = (work?.steps ?? []).flatMap((step) =>
    step.from === null ? [] : [{ ...step, from: step.from }],
  )
  // Or once the work of a key session is done, so that no repeat holds it.
  const lastDone = done.at(-1)
  const stopFrom = lastDone
    ? Math.min(lastDone.from + lastDone.seconds + 60, moving)
    : // Two seconds over the top, so that the climb's last metres are recorded.
      Math.round(total * 0.55) + 2
  const stopped = (second: number) =>
    second >= stopFrom && second < stopFrom + total - moving
  const moved = (second: number) =>
    Math.min(second, Math.max(stopFrom, second - (total - moving)))
  const inFlag = (second: number, ...kinds: FlagKind[]) =>
    detail.flags.some(
      (flag) =>
        kinds.includes(flag.kind) &&
        second >= flag.start_seconds &&
        second <= flag.end_seconds,
    )

  const clock = Array.from({ length: total }, (_, second) => second)
  const averageSpeed = (detail.distance_m ?? 0) / moving
  const grade = one.grade ?? 1
  // The work of a key session against the activity's average, by its second.
  const worked: (number | undefined)[] = []
  let turn = 0
  for (const step of done) {
    if (work === null || step.kind !== 'work') continue
    const held = heldAt(step, turn, work)
    turn += 1
    const effort =
      work.channel === 'power'
        ? held / (detail.average_watts ?? held)
        : work.channel === 'pace'
          ? 1_000 / (held * grade) / averageSpeed
          : 1.1
    for (let at = step.from; at < step.from + step.seconds; at += 1) {
      worked[at] = effort
    }
  }
  const workedFor = worked.filter((effort) => effort !== undefined)
  const steady = id === activityIdOf('steady-ride')
  // What is left for the rest of the moving time, and no less than very easy.
  const easy = Math.max(
    0.45,
    (moving - workedFor.reduce((sum, effort) => sum + effort, 0)) /
      Math.max(1, moving - workedFor.length),
  )
  const efforts = clock.map((second) =>
    stopped(second)
      ? 0
      : workedFor.length > 0
        ? (worked[second] ?? easy)
        : steady
          ? steadyEffortAt(second)
          : effortAt(one, second, total, flat),
  )
  const wayTotal = efforts.reduce((sum, effort) => sum + effort, 0)
  // As a share of the whole way, then in metres: it ends where the activity does.
  // A climb is ridden slowly up and fast down, whatever the effort.
  const rates = efforts.map((effort, second) => {
    const climb =
      outdoors && !flat && workedFor.length === 0
        ? onTheClimb(second / total)
        : null
    return climb === null || effort === 0 ? effort : ON_THE_CLIMB[climb]
  })
  const ratesTotal = rates.reduce((sum, rate) => sum + rate, 0)
  const speeds = rates.map(
    (rate) => (rate / ratesTotal) * (detail.distance_m ?? 0),
  )
  let gone = 0
  const metres = speeds.map((speed) => (gone += speed))
  let beats = 92
  const heartRates = efforts.map((effort, second) => {
    const aim =
      workedFor.length > 0
        ? // A beat more every five minutes, as a heart rate drifts at one effort.
          (worked[second] === undefined ? 122 : 149) + second / 300
        : (detail.average_heartrate ?? 130) +
          45 * (effort - 1) +
          (steady ? steadyDriftAt(second, total) : 0)
    beats += (Math.max(88, aim) - beats) / 50
    return beats
  })
  // Nothing at all is recorded in a ride's pause, nor in a flagged gap.
  const silent = (second: number) =>
    (outdoors && stopped(second)) || inFlag(second, 'gap')
  const kept = (read: (second: number) => number): Samples =>
    clock.map((second) => (silent(second) ? null : read(second)))

  // Per unit of effort, so that the moving time averages what the activity says.
  const watts =
    detail.average_watts === null
      ? null
      : workedFor.length > 0
        ? detail.average_watts
        : (detail.average_watts * moving) / wayTotal
  const power =
    watts === null
      ? null
      : kept((second) =>
          inFlag(second, 'power_spike')
            ? 2_400
            : Math.max(
                0,
                watts *
                  (efforts[second]! + jitter(second) * (outdoors ? 0.5 : 0.12)),
              ),
        )
  const pointSeconds = Math.ceil(total / MOST_POINTS)
  const mean = (samples: number[]) =>
    samples.reduce((sum, sample) => sum + sample, 0) / samples.length
  /** One number of each point, from the readings it has; null where it has none. */
  const pointsOf = (
    samples: Samples,
    of: (readings: number[]) => number | null,
  ): Samples => {
    const points: Samples = []
    for (let from = 0; from < total; from += pointSeconds) {
      const readings = samples
        .slice(from, from + pointSeconds)
        .filter((sample) => sample !== null)
      points.push(readings.length === 0 ? null : of(readings))
    }
    return points
  }
  const thinned = (...asked: Parameters<typeof pointsOf>): Samples =>
    pointsOf(...asked).map((number) => mapNull(number, Math.round))
  const highest = (samples: number[]) => Math.max(...samples)
  const aPace = (speed: number) => (speed <= 0 ? null : 1_000 / speed)
  const heart = clock.map((second) =>
    silent(second) || inFlag(second, 'hr_dropout')
      ? null
      : heartRates[second]! + 3 * jitter(second),
  )
  const ran = kept((second) => speeds[second]! * (1 + 0.12 * jitter(second)))
  const hilly = outdoors || (run && detail.indoor !== true)
  const altitude = hilly
    ? kept((second) => altitudeAt(one, second, moved(second), total, flat))
    : null
  const way =
    (one.sport === 'bike' || run) && detail.distance_m
      ? kept((second) => metres[second]!)
      : null
  /** Where each point got to, before it is rounded. */
  const reached = way && pointsOf(way, (readings) => readings.at(-1) ?? null)
  const gradients =
    altitude && way && reached && gradientsOf(way, altitude, reached)
  return {
    state: 'drawn',
    sentence: null,
    flags: detail.flags,
    point_seconds: pointSeconds,
    seconds: clock.filter((second) => second % pointSeconds === 0),
    distance_m: reached && reached.map((at) => mapNull(at, Math.round)),
    power: power && {
      mean: thinned(power, mean),
      highest: thinned(power, highest),
      axis_highest: Math.round(
        power.reduce<number>(
          (most, sample) =>
            sample !== null && sample <= REAL_WATTS
              ? Math.max(most, sample)
              : most,
          0,
        ),
      ),
    },
    heart_rate: {
      mean: thinned(heart, mean),
      highest: thinned(heart, highest),
    },
    pace: run
      ? {
          mean: thinned(ran, (readings) => aPace(mean(readings))),
          fastest: thinned(ran, (readings) => aPace(highest(readings))),
          axis_slowest: Math.round(
            (1_500 * moving) / (detail.distance_m ?? moving),
          ),
        }
      : null,
    altitude: altitude && thinned(altitude, mean),
    gradient_percent: gradients,
    gradient_window_m: gradients && GRADIENT_WINDOW_M,
    work:
      work &&
      recordingWork(
        work,
        work.channel === 'power'
          ? power
          : work.channel === 'heart_rate'
            ? heart
            : ran.map((speed) => mapNull(speed, (value) => value * grade)),
        heart,
        detail.flags,
        work.channel !== 'pace'
          ? null
          : one.grade === undefined
            ? PACE_READ.recorded
            : PACE_READ.grade_adjusted,
      ),
    climbs:
      altitude &&
      way &&
      climbsOf(
        way,
        altitude,
        { heart, power, speed: run ? ran : null },
        detail.flags,
      ),
    route_offered:
      (hilly || onAVirtualRoad(detail)) &&
      way !== null &&
      detail.origin === 'intervals',
  }
}

// --- the route of one activity ----------------------------------------------------------------

/**
 * Scenes of the route on the page of an activity, seen once "Show the route" is
 * pressed. Open one with a scene in the address,
 * `/calendar/activity/long-ride?route=none`; it is read like `rides=` and goes
 * with any of the other scenes. The addresses are listed above `RECORDING_SCENES`.
 *
 *   (none)   the line, on the points of the charts; of a virtual road on a
 *            virtual ride, as `/calendar/activity/key-ride`
 *   none     the recording holds no positions
 *   away     Intervals.icu could not be reached
 *   apart    the line on points of its own: no dot and no climbs
 *   no-tiles the map's pictures do not come: the line on the empty frame
 */
const ROUTE_SCENES = ['drawn', 'none', 'away', 'apart', 'no-tiles'] as const
type RouteScene = (typeof ROUTE_SCENES)[number]

function routeSceneOf(referer: string | undefined): RouteScene {
  if (referer === undefined) return 'drawn'
  let asked: string | null = null
  try {
    asked = new URL(referer).searchParams.get('route')
  } catch {
    // Not an address: the default scene.
  }
  return ROUTE_SCENES.find((one) => one === asked) ?? 'drawn'
}

/** Why there is no route, in the server's own sentences. */
const NO_ROUTE = {
  none: 'This recording holds no positions, so there is no route to draw.',
  not_from_intervals:
    'This recording did not come from Intervals.icu, so it has no route.',
  indoors: 'This workout was indoors, so it has no route.',
}

const routeNotDrawn = (state: keyof typeof NO_ROUTE): ActivityRoute => ({
  state,
  sentence: NO_ROUTE[state],
  point_seconds: 1,
  east_m: [],
  north_m: [],
  latitude_deg: null,
  longitude_deg: null,
  width_m: null,
  height_m: null,
  first_point: null,
  last_point: null,
  shares_the_points: false,
  climbs: null,
  virtual: false,
})

/** As the server tells it, by the type alone. */
const onAVirtualRoad = (detail: ActivityDetail) =>
  detail.type?.startsWith('Virtual') === true

type Road = 'loop' | 'out and back' | 'virtual'

/**
 * An invented shape `share` of the way along: a lopsided loop for a ride, a
 * bending way out and the same way back for a run, and a figure of eight on a
 * virtual road. Of no place, in no unit.
 */
function placeAt(share: number, road: Road): { east: number; north: number } {
  if (road === 'virtual') {
    const angle = share * 2 * Math.PI
    return { east: 1.7 * Math.sin(angle), north: 0.8 * Math.sin(2 * angle) }
  }
  if (road === 'out and back') {
    const out = 1 - Math.abs(1 - 2 * share)
    return {
      east: out + 0.03 * Math.sin(out * 9),
      north: 0.3 * out + 0.06 * Math.sin(out * 7),
    }
  }
  const angle = share * 2 * Math.PI
  const away = 1 + 0.25 * Math.sin(2 * angle) + 0.12 * Math.cos(5 * angle)
  return {
    east: -1.5 * away * Math.cos(angle),
    north: away * Math.sin(angle),
  }
}

/** The corner of every invented route on a road: a made-up place in the open sea. */
const AT_SEA = { latitude: 30, longitude: -40 }
const METRES_A_DEGREE = 111_195

/** So many metres from there, a degree being `share` as long as on the equator. */
const degrees = (metres: number | null, from: number, share: number) =>
  mapNull(metres, (one) =>
    Number((from + one / (METRES_A_DEGREE * share)).toFixed(5)),
  )

/**
 * A tile of the map: a plain grid with its place written on it, so that no look
 * at the mock asks OpenStreetMap for anything (`src/pages/calendar/tiles.ts`).
 */
const A_TILE = /^\/mock-tiles\/(\d+)\/(-?\d+)\/(-?\d+)\.svg$/
const tile = (zoom: string, x: string, y: string) =>
  `<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256">` +
  `<rect width="256" height="256" fill="#dbe7ec"/>` +
  `<path d="M0 .5H256M.5 0V256" stroke="#9fb0b7"/>` +
  `<path d="M0 128H256M128 0V256" stroke="#c3d2d8"/>` +
  `<text x="8" y="20" font-family="sans-serif" font-size="12" fill="#4a5f67">${zoom}/${x}/${y}</text>` +
  `</svg>`

/** The part of a ride's points that hold no position, as shares of them all. */
const ROUTE_HOLE = { from: 0.8, to: 0.83 }

/** The route of an invented recording: a place for each point that has a distance. */
function routeOf(
  detail: ActivityDetail,
  recorded: Recording,
  scene: RouteScene,
): ActivityRoute {
  if (detail.origin !== 'intervals') return routeNotDrawn('not_from_intervals')
  const virtual = onAVirtualRoad(detail)
  if (!virtual && (detail.indoor === true || detail.type === 'Swim'))
    return routeNotDrawn('indoors')
  const { distance_m: reached } = recorded
  if (scene === 'none' || reached === null) return routeNotDrawn('none')
  const road: Road = virtual
    ? 'virtual'
    : detail.sport === 'run'
      ? 'out and back'
      : 'loop'
  const whole = reached.findLast((at) => at !== null) || 1
  const places = reached.map((at, index) => {
    const share = index / reached.length
    const hole =
      road === 'loop' && share >= ROUTE_HOLE.from && share < ROUTE_HOLE.to
    return at === null || hole ? null : placeAt(at / whole, road)
  })
  const found = places.filter((one) => one !== null)
  // As long as the way recorded, roughly: a loop is some ten of these units
  // round, as is the figure of eight, and a way out and back two.
  const metres = whole / (road === 'out and back' ? 2 : 10)
  const west = Math.min(...found.map(({ east }) => east))
  const south = Math.min(...found.map(({ north }) => north))
  const east = places.map((one) =>
    mapNull(one, (at) => Math.round((at.east - west) * metres)),
  )
  const north = places.map((one) =>
    mapNull(one, (at) => Math.round((at.north - south) * metres)),
  )
  const furthest = (values: (number | null)[]) =>
    Math.max(...values.map((value) => value ?? 0))
  const shared = scene !== 'apart'
  const pointOf = (second: number) =>
    Math.min(Math.floor(second / recorded.point_seconds), places.length - 1)
  return {
    state: 'drawn',
    sentence: null,
    point_seconds: recorded.point_seconds,
    east_m: east,
    north_m: north,
    latitude_deg: virtual
      ? null
      : north.map((one) => degrees(one, AT_SEA.latitude, 1)),
    longitude_deg: virtual
      ? null
      : east.map((one) =>
          degrees(
            one,
            AT_SEA.longitude,
            Math.cos((AT_SEA.latitude * Math.PI) / 180),
          ),
        ),
    width_m: furthest(east),
    height_m: furthest(north),
    first_point: places.findIndex((one) => one !== null),
    last_point: places.findLastIndex((one) => one !== null),
    shares_the_points: shared,
    climbs:
      shared && recorded.climbs !== null
        ? recorded.climbs.climbs.map((climb) => ({
            first_point: pointOf(climb.starts_at),
            last_point: pointOf(climb.ends_at),
          }))
        : null,
    virtual,
  }
}

/** The planned session an invented activity carried out, or whether it is unplanned. */
function plannedOf(
  id: string,
  day: string,
  planScene: PlanScene,
  sports: SportScene,
  weighted: boolean,
  scene: Scene,
): Pick<ActivityDetail, 'planned' | 'unplanned'> {
  const { pairs, unplanned } = matching(
    day,
    day,
    planScene,
    sports,
    weighted,
    scene,
  )
  const pair = pairs.find((one) => one.activity.card.id === id)
  return {
    planned:
      pair === undefined
        ? null
        : {
            session_id: pair.session.id,
            session_day: pair.session.day,
            session_title: pair.session.title,
            start: pair.session.start,
            seconds: pair.session.seconds,
            load: pair.session.load,
            kind: pair.kind,
            adjacent: pair.adjacent,
            time_ratio: pair.time_ratio,
            load_ratio: pair.load_ratio,
          },
    unplanned: unplanned.some((one) => one.card.id === id),
  }
}

// --- the steady work of one activity ----------------------------------------------------------

/**
 * Scenes of the steady work on the page of an activity. Open one with a scene
 * in the address, `/calendar/activity/<id>?steady=too-short`; it is read like
 * `rides=` and goes with any of the other scenes. It holds for every ride on
 * the trainer: anything else has no steady work and its page says nothing.
 *
 *   (none)          measured where power was, and not where `recording=` says
 *                   that there is no recording; a benchmark ride of Statistics
 *                   (`?benchmark=`) says that point's own numbers
 *   measured        power over heart rate fell
 *   rose            it rose: a number below zero
 *   too-short       the steady part is too short
 *   not-steady      the power was not steady enough
 *   holes           too much is missing or flagged
 *   no-heart-rate   there is no heart rate
 *   no-power        the power was not measured
 *   not-fetched     its recording is still to be fetched
 *
 * An activity's id changes with the week, so a ride on the trainer has an
 * address that does not (`KEY_ACTIVITIES`): `/calendar/activity/steady-ride`,
 * as in `/calendar/activity/steady-ride?steady=rose`. Its recording is drawn as
 * a steady ride whatever the scene; the other rides on the trainer are repeats.
 */
const STEADY_SCENES = [
  'measured',
  'rose',
  'too-short',
  'not-steady',
  'holes',
  'no-heart-rate',
  'no-power',
  'not-fetched',
] as const
type SteadyScene = (typeof STEADY_SCENES)[number]

/** The scene the address names; none leaves the answer to the activity. */
function steadySceneOf(referer: string | undefined): SteadyScene | null {
  if (referer === undefined) return null
  let asked: string | null = null
  try {
    asked = new URL(referer).searchParams.get('steady')
  } catch {
    // Not an address: no scene.
  }
  return STEADY_SCENES.find((one) => one === asked) ?? null
}

/** What the server answers when there is nothing measured, in its own sentences. */
const withoutSteadyWork = (sentence: string | null): SteadyWork => ({
  state: sentence === null ? 'none' : 'not_measured',
  sentence,
  decoupling_percent: null,
  direction: null,
  change_percent: null,
  starts_seconds: null,
  ends_seconds: null,
  first: null,
  second: null,
})

const STEADY_UNMEASURED: Record<
  Exclude<SteadyScene, 'measured' | 'rose'>,
  string | null
> = {
  'too-short': 'The steady part of this ride is too short to measure.',
  'not-steady': 'The power of this ride was not steady enough to measure.',
  holes:
    "Too much of this ride's recording is missing or flagged to measure its steady work.",
  'no-heart-rate':
    'This ride has no heart rate, so its steady work is not measured.',
  'no-power':
    'This ride has no measured power, so its steady work is not measured.',
  'not-fetched': NOT_FETCHED.sentence,
}

/** What the scene of the recording alone says, where nothing was read. */
const STEADY_UNREAD: Partial<Record<RecordingScene, string | null>> = {
  'not-fetched': NOT_FETCHED.sentence,
  refused: RECORDING_REFUSED.sentence,
  none: NOT_RECORDED.sentence,
}

/** The steady work of an invented activity, around its own averages. */
function steadyWork(
  detail: ActivityDetail,
  steadyScene: SteadyScene | null,
  recordingScene: RecordingScene,
): SteadyWork {
  const { average_watts: watts, average_heartrate: beats } = detail
  const { moving_seconds: moving } = detail
  if (detail.sport !== 'bike' || detail.indoor !== true) {
    return withoutSteadyWork(null)
  }
  if (steadyScene === null) {
    const unread = STEADY_UNREAD[recordingScene]
    if (unread !== undefined) return withoutSteadyWork(unread)
    const ofABenchmark = benchmarkSteadyWork(detail)
    if (ofABenchmark !== null) return ofABenchmark
  } else if (steadyScene !== 'measured' && steadyScene !== 'rose') {
    return withoutSteadyWork(STEADY_UNMEASURED[steadyScene])
  }
  if (watts === null) return withoutSteadyWork(STEADY_UNMEASURED['no-power'])
  if (beats === null || moving === null) {
    return withoutSteadyWork(NOT_RECORDED.sentence)
  }
  const drift = steadyScene === 'rose' ? -1 : 2
  const [before, after] = [beats - drift, beats + drift]
  // The same power in both halves, so the heart rates alone make the fall.
  const percent = Math.round((1 - before / after) * 1_000) / 10
  return {
    state: 'measured',
    sentence: null,
    decoupling_percent: percent,
    direction: percent < 0 ? 'rose' : 'fell',
    change_percent: Math.abs(percent),
    starts_seconds: 600,
    ends_seconds: moving - 300,
    first: { power_watts: watts, heart_rate_bpm: before },
    second: { power_watts: watts, heart_rate_bpm: after },
  }
}

const A_STEADY_WORK = /^GET \/api\/v1\/activities\/([^/]+)\/steady$/
const A_CHECK_IN =
  /^(?:GET|PUT|DELETE) \/api\/v1\/activities\/([^/]+)\/check-in$/
const A_CONDITIONS = /^PUT \/api\/v1\/activities\/([^/]+)\/conditions$/
const A_RECORDING = /^GET \/api\/v1\/activities\/([^/]+)\/recording$/
const A_ROUTE = /^GET \/api\/v1\/activities\/([^/]+)\/route$/
const AN_ACTIVITY = /^GET \/api\/v1\/activities\/([^/]+)$/
const A_CHOICE = /^POST \/api\/v1\/activities\/([^/]+)\/dedup$/
const A_REMOVAL = /^DELETE \/api\/v1\/activities\/([^/]+)$/
const A_GOAL = /^PUT \/api\/v1\/goals\/([^/]+)$/

const NO_SUCH_ACTIVITY = {
  status: 404,
  body: { detail: 'No such activity. It may be gone from Intervals.icu' },
}

const A_PLANNED_SESSION = /^GET \/api\/v1\/plan\/sessions\/([^/]+)$/

/** What the server answers for a planned session it does not have; see `plannedSession`. */
const NO_SUCH_PLANNED_SESSION = {
  status: 404,
  body: { detail: 'There is no such planned session' },
}

/** Remember what was said about a recording, and answer with it as it is now. */
function choose(
  id: string,
  body: unknown,
  scene: Scene,
  asItStands: (found: ActivityDetail) => ActivityDetail,
): { status: number; body: unknown } {
  if (activity(id, scene) === undefined) return NO_SUCH_ACTIVITY
  const choice = (body as { choice?: unknown } | null)?.choice
  if (choice === 'rules') {
    said.delete(id)
  } else if (choice === 'counts' || choice === 'alone') {
    said.set(id, { choice, at: Date.now() })
  } else {
    return { status: 422, body: { detail: 'No such choice' } }
  }
  const now = activity(id, scene)
  return now ? { status: 200, body: asItStands(now) } : NO_SUCH_ACTIVITY
}

/**
 * Remove an upload, or hide a workout from Garmin; an activity of
 * Intervals.icu's is only deleted there.
 */
function removeUpload(
  id: string,
  files: FilesScene,
): { status: number; body?: unknown } {
  const found = activity(id, 'proposed')
  if (found === undefined) return NO_SUCH_ACTIVITY
  const refuse = (detail: string) => ({ status: 409, body: { detail } })
  if (found.origin === 'intervals') {
    return refuse('This activity comes from Intervals.icu. Delete it there')
  }
  if (files === 'refused') return refuse('A sync is already running')
  if (found.origin === 'garmin') hiddenGarmins.add(id)
  else removedUploads.add(id)
  said.delete(id)
  return { status: 204 }
}

// --- thresholds ------------------------------------------------------------------------------

/**
 * Scenes of what the rides show, so that each state can be looked at without
 * a restart. Open Settings with one in the address, `/settings?rides=below`;
 * the stand-in reads the page's address from each request's Referer header.
 *
 *   (none)        a new FTP proposed against 250 W; confirmed, it is in line
 *   unsupported   an estimate above the FTP that the shorter efforts do not support
 *   below         an estimate more than 2% under the FTP, and too few shorter efforts
 *   in-line       an estimate within 2% of the FTP
 *   none          no ride reaches 20 minutes, and one ride still waits
 *   first         no FTP confirmed yet: the estimate is a candidate for the first
 *   unnamed       the ride of the best 20 minutes has no name, and two rides wait
 *   shorter       the best 20 minutes in line with the FTP, the shorter
 *                 efforts above it: the proposal rests on them
 *   shorter-only  no ride reaches 20 minutes; the shorter efforts alone
 *                 propose a new FTP
 *
 * Wherever the shorter efforts reach from 5 minutes or less to 12 minutes or
 * more, they give an estimate of their own too (95% of their critical power).
 *
 * The critical power on Statistics follows them, `/statistics?rides=below`:
 * its fit is of the same shorter efforts.
 *
 * Each scene keeps thresholds of its own while this server runs. With no
 * `rides=` and `benchmark=no-ftp` it is `first`, which has no FTP.
 */
const SCENES = [
  'proposed',
  'unsupported',
  'below',
  'in-line',
  'none',
  'first',
  'unnamed',
  'shorter',
  'shorter-only',
] as const
type Scene = (typeof SCENES)[number]

function sceneOf(referer: string | undefined): Scene {
  if (referer === undefined) return 'proposed'
  let asked: string | null = null
  let noFtp = false
  try {
    const { searchParams } = new URL(referer)
    asked = searchParams.get('rides')
    noFtp = searchParams.get('benchmark') === 'no-ftp'
  } catch {
    // Not an address: the default scene.
  }
  return (
    SCENES.find((scene) => scene === asked) ?? (noFtp ? 'first' : 'proposed')
  )
}

// --- the benchmark ride's series ---------------------------------------------------------------

/**
 * Scenes of the benchmark ride's series, at the end of Settings' Thresholds.
 * Open Settings with one in the address, `/settings?benchmark=running`; it is
 * read like `rides=` and goes with every other scene. Planning reads it too,
 * `/planning?plan=triathlon&benchmark=running`: "Add a session" and Replace
 * offer the ride while the scene's open series takes one, so at first under
 * `running` and `moved` alone. So does Statistics, whose Benchmarks are the
 * rides done of the same series, `/statistics?benchmark=running`.
 *
 *   (none), none   no series, and one can start
 *   running        a series open for six weeks on today's FTP, 250 W, so 175 W
 *   moved          a series open on 230 W, so 161 W, the FTP having moved
 *                  since, and one ended before it
 *   changed        a series whose ride is no longer the one it was started
 *                  with: it takes no ride until a new one is started
 *   no-ftp         no FTP is confirmed, so none can start (`rides=first`,
 *                  unless the address names another `rides=`); confirming one
 *                  on the screen lets it
 *
 * With no `benchmark=`, `?plan=benchmark` reads `moved`, and
 * `?plan=benchmark-planned` and `?plan=benchmark-left-out` read `running`, the
 * series whose ride their recovery week was asked for. Each scene keeps its
 * series while this server runs. The FTP a series is held against is the
 * `rides=` scene's, as confirmed on the screen.
 *
 * On Statistics: `none` and `no-ftp` have no series; `running` has five rides,
 * one of them off the line for its watts; `moved` has two series to choose
 * from and a ride of no series; `changed` has two rides, both off the line. A
 * series started on Settings in any of them has no ride yet.
 */
const BENCHMARK_SCENES = [
  'none',
  'running',
  'moved',
  'changed',
  'no-ftp',
] as const
type BenchmarkScene = (typeof BENCHMARK_SCENES)[number]

function benchmarkSceneOf(referer: string | undefined): BenchmarkScene {
  if (referer === undefined) return 'none'
  let asked: string | null = null
  let plan: string | null = null
  try {
    const { searchParams } = new URL(referer)
    asked = searchParams.get('benchmark')
    plan = searchParams.get('plan')
  } catch {
    // Not an address: the default scene.
  }
  // A plan scene with a benchmark ride has the series the ride is of: the one
  // added by hand `moved`, the two of a recovery week asked for it `running`.
  const ofThePlan: BenchmarkScene =
    plan === 'benchmark'
      ? 'moved'
      : plan === 'benchmark-planned' || plan === 'benchmark-left-out'
        ? 'running'
        : 'none'
  return BENCHMARK_SCENES.find((one) => one === asked) ?? ofThePlan
}

/** The benchmark ride, as the server names it. */
const BENCHMARK = { id: 'benchmark_ride', name: 'Benchmark ride' }
/** The FTP of the `moved` scene's series, and so of the ride of `?plan=benchmark`. */
const MOVED_FTP = 230
/** The FTP of the `running` scene's series, and so of the ride of `?plan=benchmark-planned`. */
const RUNNING_FTP = 250

/** The server's sentences, copied from `app/athlete/benchmark_series.py`. */
const NO_FTP_FOR_A_SERIES = 'Confirm your FTP before you start a series.'
const NO_SERIES = {
  status: 409,
  body: { detail: 'No series is running' },
}
const RIDE_CHANGED_NOTE =
  "The benchmark ride's numbers changed since this series was started. Start a new series to add one."
const FTP_MOVED_NOTE =
  "Your FTP has changed since this series was started. The series keeps its watts; start a new one only if you want to compare from today's FTP."

/** A series as this stand-in keeps it. */
interface StoredSeries {
  serial: number
  startedOn: string
  endedOn: string | null
  ftp: number
  rideChanged: boolean
}

function freshSeries(scene: BenchmarkScene): StoredSeries[] {
  const open = (back: number, ftp: number, rideChanged = false) => ({
    serial: 2,
    startedOn: dayBefore(back),
    endedOn: null,
    ftp,
    rideChanged,
  })
  switch (scene) {
    case 'running':
      return [open(42, RUNNING_FTP)]
    case 'moved':
      return [
        open(64, MOVED_FTP),
        {
          serial: 1,
          startedOn: dayBefore(190),
          endedOn: dayBefore(64),
          ftp: 220,
          rideChanged: false,
        },
      ]
    case 'changed':
      return [open(120, 250, true)]
    default:
      return []
  }
}

/** Each scene's series, newest first, kept while this server runs. */
const storedSeries = new Map<BenchmarkScene, StoredSeries[]>()

function seriesOf(scene: BenchmarkScene): StoredSeries[] {
  let found = storedSeries.get(scene)
  if (found === undefined) {
    found = freshSeries(scene)
    storedSeries.set(scene, found)
  }
  return found
}

const openSeries = (scene: BenchmarkScene) =>
  seriesOf(scene).find((one) => one.endedOn === null)

/** The FTP of the open series when a ride of it may be added, else null. */
const benchmarkFtpOf = (scene: BenchmarkScene): number | null => {
  const open = openSeries(scene)
  return open === undefined || open.rideChanged ? null : open.ftp
}

/** The server's sentences of a benchmark ride off the line, copied from its modules. */
const NOT_AT_ITS_WATTS =
  'This benchmark was not ridden at the watts of its series, so it is not on the line.'
const HOUR_CUT_SHORT =
  'The steady part of this benchmark was cut short, so it is not on the line.'
const NO_HEART_RATE =
  'This ride has no heart rate, so its steady work is not measured.'
const OF_NO_SERIES = 'This benchmark belongs to no series, so it is on no line.'

/** What an invented benchmark ride gives; the rest is `benchmarkPoint`'s. */
type RiddenBenchmark = Pick<
  BenchmarkPoint,
  | 'steady_heart_rate_bpm'
  | 'steady_decoupling_percent'
  | 'held_w'
  | 'left_off'
  | 'temperature_c'
  | 'effort_given'
> & { weeksBack: number }

const ridden = (
  weeksBack: number,
  [beats, decoupling, watts]: [number, number, number] | [null, null, null],
  temperature: number | null,
  effort: number | null,
  leftOff: string | null = null,
): RiddenBenchmark => ({
  weeksBack,
  steady_heart_rate_bpm: beats,
  steady_decoupling_percent: decoupling,
  held_w: watts,
  temperature_c: temperature,
  effort_given: effort,
  left_off: leftOff,
})
const UNMEASURED: [null, null, null] = [null, null, null]

/**
 * The rides done of each scene's series, by the series' serial, oldest first. No
 * two of all the scenes share a week, since an activity's page does not know the
 * scene of Statistics and says one thing of its steady work.
 */
const RIDDEN: Partial<
  Record<BenchmarkScene, Record<number, RiddenBenchmark[]>>
> = {
  running: {
    2: [
      ridden(5, [139, 4.2, 174], 20, 5),
      ridden(4, [138, 3.1, 176], 21, 5),
      ridden(3, [145, 4.8, 186], 19, 7, NOT_AT_ITS_WATTS),
      ridden(1, [135, 1.9, 175], null, 4),
      ridden(0, [134, -0.3, 174], 22, null),
    ],
  },
  moved: {
    2: [
      ridden(8, [137, 3.4, 161], 18, 4),
      ridden(6, UNMEASURED, 19, 3, HOUR_CUT_SHORT),
      ridden(2, [132, 2.2, 160], 20, 4),
    ],
    1: [
      ridden(26, [142, 6.1, 155], 25, 6),
      ridden(21, [140, 5.0, 153], 24, 5),
      ridden(16, [138, 3.8, 154], null, null),
      ridden(11, [138, 3.9, 154], 19, 4),
    ],
  },
  changed: {
    2: [
      ridden(15, UNMEASURED, 20, null, NO_HEART_RATE),
      ridden(10, [148, 5.6, 188], 23, 7, NOT_AT_ITS_WATTS),
    ],
  },
}

/** The ride of the `moved` scene that belongs to no series. */
const OF_NONE = ridden(29, [143, 5.8, 150], null, null, OF_NO_SERIES)

/** The Tuesday ride on the trainer of the seven days that end so many weeks ago: always over an hour. */
function benchmarkRideOf(weeksBack: number): CalendarActivity {
  for (let ago = weeksBack * 7; ago < weeksBack * 7 + 7; ago += 1) {
    const found = doneOn(dayBefore(ago)).find(
      ({ one }) => one.name === 'Threshold intervals',
    )
    if (found !== undefined) return found.card
  }
  throw new Error('No ride on the trainer in that week')
}

/** An invented benchmark ride, on an activity whose page says the same of it (`benchmarkSteadyWork`). */
function benchmarkPoint(
  { weeksBack, ...given }: RiddenBenchmark,
  serial: number,
): BenchmarkPoint {
  const { id, start_time: start } = benchmarkRideOf(weeksBack)
  return {
    activity_id: id,
    session_id: `019b0c10-0000-7000-8000-${String(serial * 1_000 + weeksBack).padStart(12, '0')}`,
    ridden_on: start.slice(0, 10),
    on_the_line: given.left_off === null,
    ...given,
  }
}

/**
 * The steady work of an activity Statistics has as a benchmark ride in any scene,
 * from the same numbers: the hour's two halves lie around the point's watts and
 * heart rate, as far apart as its decoupling says. One with no numbers says the
 * sentence that kept it off the line, but for an hour cut short: the server's
 * steady work knows nothing of it, so the page answers as for any other ride. Null
 * there and for any other activity.
 */
function benchmarkSteadyWork(detail: ActivityDetail): SteadyWork | null {
  const found = [
    ...Object.values(RIDDEN).flatMap((series) => Object.values(series).flat()),
    OF_NONE,
  ].find(({ weeksBack }) => benchmarkRideOf(weeksBack).id === detail.id)
  if (found === undefined || found.left_off === HOUR_CUT_SHORT) return null
  const {
    steady_heart_rate_bpm: beats,
    steady_decoupling_percent: percent,
    held_w: watts,
  } = found
  if (beats === null || percent === null || watts === null) {
    return withoutSteadyWork(found.left_off)
  }
  const starts = Math.min(600, detail.moving_seconds! - 3_600)
  // The same power in both halves, so the heart rates alone make the change.
  const second = (2 * beats) / (2 - percent / 100)
  return {
    state: 'measured',
    sentence: null,
    decoupling_percent: percent,
    direction: percent < 0 ? 'rose' : 'fell',
    change_percent: Math.abs(percent),
    starts_seconds: starts,
    ends_seconds: starts + 3_600,
    first: {
      power_watts: watts,
      heart_rate_bpm: Math.round(2 * beats - second),
    },
    second: { power_watts: watts, heart_rate_bpm: Math.round(second) },
  }
}

/** GET /stats/benchmarks: the rides done of the scene's series, as the screen may have changed them. */
function benchmarkPoints(scene: BenchmarkScene): BenchmarkPoints {
  return {
    benchmark: BENCHMARK,
    held_within_percent: 3,
    series: seriesOf(scene).map((one) => ({
      id: seriesIdOf(one),
      started_on: one.startedOn,
      ended_on: one.endedOn,
      ftp_w: one.ftp,
      steady_w: wattsAt(one.ftp, 70),
      points: (RIDDEN[scene]?.[one.serial] ?? []).map((ride) =>
        benchmarkPoint(ride, one.serial),
      ),
    })),
    no_series: scene === 'moved' ? [benchmarkPoint(OF_NONE, 0)] : [],
  }
}

const seriesIdOf = ({ serial }: StoredSeries) =>
  `019b0c00-0000-7000-8000-b${String(serial).padStart(11, '0')}`

/** A share of an FTP in whole watts, a half going up. */
const wattsAt = (ftp: number, percent: number) =>
  Math.floor((ftp * percent) / 100 + 0.5)

function benchmarkSeries(
  scene: BenchmarkScene,
  rides: Scene,
): BenchmarkSeriesState {
  const today = ftpInForce(rides)?.value ?? null
  const said = (one: StoredSeries): BenchmarkSeries => {
    const isOpen = one.endedOn === null
    const moved = one.ftp !== today
    return {
      id: seriesIdOf(one),
      started_on: one.startedOn,
      ended_on: one.endedOn,
      ftp_w: one.ftp,
      steady_w: wattsAt(one.ftp, 70),
      ftp_moved: moved,
      ride_changed: one.rideChanged,
      takes_a_ride: isOpen && !one.rideChanged,
      note: !isOpen
        ? null
        : one.rideChanged
          ? RIDE_CHANGED_NOTE
          : moved
            ? FTP_MOVED_NOTE
            : null,
    }
  }
  const stored = seriesOf(scene)
  const open = openSeries(scene)
  return {
    benchmark: BENCHMARK,
    open: open === undefined ? null : said(open),
    earlier: stored.filter((one) => one.endedOn !== null).map(said),
    can_start: today !== null,
    no_ftp: today === null ? NO_FTP_FOR_A_SERIES : null,
  }
}

/** POST /benchmarks/series: a new one on today's FTP, unless the open one is that already. */
function startSeries(
  scene: BenchmarkScene,
  rides: Scene,
): { status: number; body: unknown } {
  const ftp = ftpInForce(rides)?.value
  if (ftp === undefined) {
    return {
      status: 409,
      body: { detail: NO_FTP_FOR_A_SERIES.replace(/\.$/, '') },
    }
  }
  const open = openSeries(scene)
  if (open === undefined || open.rideChanged || open.ftp !== ftp) {
    if (open !== undefined) open.endedOn = dayBefore(0)
    const stored = seriesOf(scene)
    stored.unshift({
      serial: stored.length + 10,
      startedOn: dayBefore(0),
      endedOn: null,
      ftp,
      rideChanged: false,
    })
  }
  return { status: 200, body: benchmarkSeries(scene, rides) }
}

/** POST /benchmarks/series/end: refused when none is open. */
function endSeries(
  scene: BenchmarkScene,
  rides: Scene,
): { status: number; body: unknown } {
  const open = openSeries(scene)
  if (open === undefined) return NO_SERIES
  open.endedOn = dayBefore(0)
  return { status: 200, body: benchmarkSeries(scene, rides) }
}

/**
 * Scenes of the run's and the swim's thresholds, so that their groups can be
 * looked at without ticking a sport first. Open Settings with one in the
 * address, `/settings?sports=all`; it is read like `rides=` and goes with any
 * scene of `rides=`, `history=` and `inputs=`.
 *
 *   (none)      the athlete practices the bike alone; the run's and the
 *               swim's thresholds are kept, and not set
 *   all         the athlete practices the bike, the run and the swim; the
 *               run's and the swim's thresholds are not set
 *   confirmed   as with all, and the run's threshold pace, LTHR and maximum
 *               heart rate and the swim's CSS (on a half second) and LTHR
 *               are confirmed, the threshold pace, the run's LTHR and the CSS
 *               with what held before, for the chart on Statistics
 *
 * Each scene keeps the sports saved under Profile, and the run's and the
 * swim's thresholds, while this server runs. The bike's go by `rides=`.
 */
const SPORT_SCENES = ['bike', 'all', 'confirmed'] as const
type SportScene = (typeof SPORT_SCENES)[number]

function sportSceneOf(referer: string | undefined): SportScene {
  if (referer === undefined) return 'bike'
  let asked: string | null = null
  try {
    asked = new URL(referer).searchParams.get('sports')
  } catch {
    // Not an address: the default scene.
  }
  return SPORT_SCENES.find((one) => one === asked) ?? 'bike'
}

/** The invented athlete's thresholds before anything is confirmed on the screen. */
const freshThresholds = (scene: Scene): ThresholdOf[] => [
  {
    sport: 'bike',
    kind: 'ftp',
    lowest: 50,
    highest: 600,
    ...(scene === 'first'
      ? { in_force: null, earlier: [] }
      : {
          in_force: {
            value: 250,
            valid_from: dayBefore(21),
            source: 'imported',
            confirmed_at: `${dayBefore(21)}T21:14:00Z`,
          },
          // A year worth a chart on Statistics, the latest first: one from
          // our estimate, one from Intervals.icu, some typed, and one that
          // repeats the number before it on a later day.
          earlier: [
            {
              value: 240,
              valid_from: dayBefore(92),
              source: 'manual',
              confirmed_at: `${dayBefore(91)}T10:30:00Z`,
            },
            confirmedBefore(240, 150, 'estimated'),
            confirmedBefore(232, 230),
            confirmedBefore(225, 330, 'imported'),
          ],
        }),
  },
  {
    sport: 'bike',
    kind: 'lthr',
    lowest: 80,
    highest: 220,
    in_force: {
      value: 165,
      valid_from: dayBefore(21),
      source: 'manual',
      confirmed_at: `${dayBefore(21)}T21:15:00Z`,
    },
    earlier: [],
  },
  {
    sport: 'bike',
    kind: 'max_hr',
    lowest: 100,
    highest: 240,
    // With the LTHR, from the same day: the Saturday rides outdoors from then
    // on are on the athlete's own heart rates once a weighting is chosen.
    in_force: {
      value: 186,
      valid_from: dayBefore(21),
      source: 'manual',
      confirmed_at: `${dayBefore(21)}T21:15:00Z`,
    },
    earlier: [],
  },
]

/** One value confirmed some days ago, by hand unless said otherwise. */
const confirmedBefore = (
  value: number,
  daysBack: number,
  source: ThresholdValue['source'] = 'manual',
): ThresholdValue => ({
  value,
  valid_from: dayBefore(daysBack),
  source,
  confirmed_at: `${dayBefore(daysBack)}T19:02:00Z`,
})

/**
 * The run's and the swim's thresholds before anything is confirmed on the
 * screen, with the server's bounds: a threshold pace in whole seconds per
 * kilometre from 2:30 to 10:00, a CSS in seconds per 100 m from 0:50 to 5:00,
 * and the run's and the swim's heart rates as the bike's.
 */
function freshOtherThresholds(sports: SportScene): ThresholdOf[] {
  const set = sports === 'confirmed'
  return [
    {
      sport: 'run',
      kind: 'threshold_pace',
      lowest: 150,
      highest: 600,
      // 4:22/km, and 4:30/km and 4:38/km before it.
      in_force: set ? confirmedBefore(262, 14) : null,
      earlier: set
        ? [confirmedBefore(270, 80, 'imported'), confirmedBefore(278, 200)]
        : [],
    },
    {
      sport: 'run',
      kind: 'lthr',
      lowest: 80,
      highest: 220,
      in_force: set ? confirmedBefore(172, 14, 'imported') : null,
      earlier: set ? [confirmedBefore(168, 120)] : [],
    },
    {
      sport: 'run',
      kind: 'max_hr',
      lowest: 100,
      highest: 240,
      in_force: set ? confirmedBefore(193, 60) : null,
      earlier: [],
    },
    {
      sport: 'swim',
      kind: 'css',
      lowest: 50,
      highest: 300,
      // 1:44.5/100 m, from test times, and 1:48/100 m and 1:51/100 m before it.
      in_force: set ? confirmedBefore(104.5, 10) : null,
      earlier: set
        ? [confirmedBefore(108, 70), confirmedBefore(111, 180, 'imported')]
        : [],
    },
    {
      sport: 'swim',
      kind: 'lthr',
      lowest: 80,
      highest: 220,
      in_force: set ? confirmedBefore(154, 10) : null,
      earlier: [],
    },
    {
      sport: 'swim',
      kind: 'max_hr',
      lowest: 100,
      highest: 240,
      in_force: null,
      earlier: [],
    },
  ]
}

/**
 * The thresholds of one scene, as they stand while this server runs: a
 * confirmation on the screen changes them, and a restart forgets it.
 */
const held = new Map<Scene, ThresholdOf[]>()
const heldOther = new Map<SportScene, ThresholdOf[]>()

/** The run's and the swim's thresholds of one scene of the sports. */
function otherThresholdsOf(sports: SportScene): ThresholdOf[] {
  let found = heldOther.get(sports)
  if (found === undefined) {
    found = freshOtherThresholds(sports)
    heldOther.set(sports, found)
  }
  return found
}

function thresholdsOf(scene: Scene): ThresholdOf[] {
  let found = held.get(scene)
  if (found === undefined) {
    found = freshThresholds(scene)
    held.set(scene, found)
  }
  return found
}

/** The FTP in force in a scene at this moment, if one is. */
const ftpInForce = (scene: Scene): ThresholdValue | null =>
  thresholdsOf(scene).find((one) => one.kind === 'ftp')?.in_force ?? null

/**
 * How many loads a confirmed FTP, run's threshold pace or swim's CSS works
 * out again, roughly as the server counts them: the trainer rides, or the
 * runs or swims with a load of ours, from its first day to today. None when
 * the same value already held from the same day.
 */
function loadsChangedFrom(validFrom: string, sport: Sport): number {
  let reached = 0
  for (let back = 0; back < DAYS; back += 1) {
    const day = dayBefore(back)
    if (day < validFrom) break
    reached += doneOn(day).filter(({ one }) =>
      sport === 'bike' ? one.ours : one.sport === sport && one.paced,
    ).length
  }
  return reached
}

/** All nine, in the server's order: the bike's, the run's, the swim's. */
const allThresholdsOf = (scene: Scene, sports: SportScene): ThresholdOf[] => [
  ...thresholdsOf(scene),
  ...otherThresholdsOf(sports),
]

const athleteThresholds = (scene: Scene, sports: SportScene): Thresholds => ({
  today: dayBefore(0),
  thresholds: allThresholdsOf(scene, sports),
})

/** The thresholds as the server answers before anything has come in: no athlete, no day. */
function thresholdsBefore(
  scene: Scene,
  sports: SportScene,
  history: History,
): Thresholds {
  if (anythingIn(syncOf(history))) return athleteThresholds(scene, sports)
  return {
    today: null,
    thresholds: allThresholdsOf(scene, sports).map((one) => ({
      ...one,
      in_force: null,
      earlier: [],
    })),
  }
}

/**
 * What the invented account holds at Intervals.icu: not quite what holds
 * here. A threshold pace as the server answers it, in whole seconds per
 * kilometre or per 100 m.
 */
const thresholdsAtIntervals: IntervalsThresholds = {
  indoor_ftp: true,
  thresholds: [
    { sport: 'bike', kind: 'ftp', value: 255 },
    { sport: 'bike', kind: 'lthr', value: 165 },
    { sport: 'bike', kind: 'max_hr', value: 186 },
    // 4:18/km.
    { sport: 'run', kind: 'threshold_pace', value: 258 },
    { sport: 'run', kind: 'lthr', value: 170 },
    { sport: 'run', kind: 'max_hr', value: 191 },
    // 1:42/100 m.
    { sport: 'swim', kind: 'css', value: 102 },
    { sport: 'swim', kind: 'lthr', value: 151 },
    { sport: 'swim', kind: 'max_hr', value: 177 },
  ],
}

/**
 * How the server's sentences name each kind and its unit (`_WORDS` in the
 * backend's thresholds.py): a pace is read from text, and only a CSS may
 * stand on a half second.
 */
const THRESHOLD_WORDS: Record<
  ThresholdKind,
  { name: string; unit: string; pace?: boolean; half?: boolean }
> = {
  ftp: { name: 'An FTP', unit: 'watts' },
  lthr: { name: 'An LTHR', unit: 'beats per minute' },
  max_hr: { name: 'A maximum heart rate', unit: 'beats per minute' },
  threshold_pace: {
    name: 'A threshold pace',
    unit: 'per kilometre',
    pace: true,
  },
  css: { name: 'A CSS', unit: 'per 100 m', pace: true, half: true },
}

// The server's fixed sentences, word for word (the backend's pace.py and
// thresholds.py).
const PACE_FORM =
  'A pace is written as minutes and two digits of seconds, like 4:05'
const CSS_FORM =
  'A CSS is written as minutes and two digits of seconds, like 1:40, or with a half second, like 1:40.5'
const TIME_FORM =
  'A test time is written as minutes and two digits of seconds, like 6:40'
const TIME_ABOVE_ZERO = 'A test time has to be above zero'
const SLOWER_400 = 'The 400 m time has to be slower than the 200 m time'
const CSS_OUT_OF_BOUNDS =
  'Those test times give a CSS outside 0:50 to 5:00 per 100 m'
const ONLY_THE_ESTIMATED =
  "Only the FTP, the run's threshold pace and the swim's CSS have an estimate of ours"
const NOT_OUR_ESTIMATE =
  'That is not our estimate any more. Look at what your rides show again'
const NOT_OUR_PACE =
  'That is not a pace your runs propose now. Look at what your runs show again'
const NOT_OUR_CSS =
  'That is not a CSS your swims propose now. Look at what your swims show again'

/** Minutes, a colon, two digits of seconds, and `.5` where a half is taken. */
const WRITTEN_PACE = /^([0-9]{1,2}):([0-5][0-9])(\.5)?$/

/**
 * The seconds a text stands for, read as the server reads a pace or a test
 * time (`read_pace` and `read_time`): spaces around it are left out, a half
 * second only with `half`. Null for a text the server refuses.
 */
function readPace(text: string, half: boolean): number | null {
  const written = WRITTEN_PACE.exec(text.replace(/^ +| +$/g, ''))
  if (written === null || (written[3] !== undefined && !half)) return null
  return (
    Number(written[1]) * 60 +
    Number(written[2]) +
    (written[3] === undefined ? 0 : 0.5)
  )
}

/** A pace written back as the server writes one (`write_pace`): 245 as 4:05. */
function writePace(seconds: number): string {
  const minutes = Math.floor(seconds / 60)
  const rest = seconds - minutes * 60
  const written = `${minutes}:${String(Math.floor(rest)).padStart(2, '0')}`
  return rest === Math.floor(rest) ? written : `${written}.5`
}

/** The value of a threshold that holds on a day, or null when none did yet. */
function holdingOn(one: ThresholdOf | undefined, day: string): number | null {
  let found: ThresholdValue | null = null
  for (const value of [one?.in_force ?? null, ...(one?.earlier ?? [])]) {
    if (
      value !== null &&
      value.valid_from <= day &&
      (found === null || value.valid_from > found.valid_from)
    ) {
      found = value
    }
  }
  return found?.value ?? null
}

/**
 * Confirm a value, roughly as the server would: enough to see the screen
 * take a value, refuse one, and move what held before out of the way. A
 * threshold is found by its sport and its kind; a pace comes as text in
 * `pace` and a number in `value`, never both, and anything else is refused
 * as the framework refuses a body it cannot read. Then the server's checks,
 * in its order and in its sentences.
 */
function confirmThreshold(
  body: unknown,
  scene: Scene,
  sports: SportScene,
  runs: RunScene,
  swims: SwimScene,
): { status: number; body: unknown } {
  const said = body as {
    sport?: unknown
    kind?: unknown
    value?: unknown
    pace?: unknown
    valid_from?: string
    source?: ThresholdValue['source']
  } | null
  const all = allThresholdsOf(scene, sports)
  const one = all.find(
    (each) => each.sport === said?.sport && each.kind === said?.kind,
  )
  // The framework's own answer to a body it cannot read: a list, no sentence.
  const unreadable = {
    status: 422,
    body: { detail: [{ msg: 'Not a confirmation' }] },
  }
  if (!one || said === null) return unreadable
  const words = THRESHOLD_WORDS[one.kind]
  const absent = (field: unknown) => field === undefined || field === null
  if (
    words.pace
      ? typeof said.pace !== 'string' || !absent(said.value)
      : typeof said.value !== 'number' || !absent(said.pace)
  ) {
    return unreadable
  }
  const refuse = (detail: string) => ({ status: 422, body: { detail } })
  let value: number
  if (typeof said.pace === 'string') {
    const read = readPace(said.pace, words.half === true)
    if (read === null) return refuse(words.half ? CSS_FORM : PACE_FORM)
    value = read
  } else {
    value = said.value as number
  }
  const today = dayBefore(0)
  const validFrom = said.valid_from ?? today
  if (words.half && value * 2 !== Math.trunc(value * 2)) {
    return refuse(
      `${words.name} is a whole or a half number of seconds ${words.unit}`,
    )
  }
  if (!words.half && !Number.isInteger(value)) {
    const unit = words.pace ? `seconds ${words.unit}` : words.unit
    return refuse(`${words.name} is a whole number of ${unit}`)
  }
  if (value < one.lowest || value > one.highest) {
    return refuse(
      words.pace
        ? `${words.name} is between ${writePace(one.lowest)} and ${writePace(one.highest)} ${words.unit}`
        : `${words.name} is between ${one.lowest} and ${one.highest} ${words.unit}`,
    )
  }
  if (validFrom > today) {
    return refuse('A threshold cannot hold from a day that is still to come')
  }
  // The sport's own heart rates alone, as they hold on the first day.
  const ofTheSport = (kind: ThresholdKind) =>
    holdingOn(
      all.find((each) => each.sport === one.sport && each.kind === kind),
      validFrom,
    )
  const lthr = ofTheSport('lthr')
  const maxHr = ofTheSport('max_hr')
  if (one.kind === 'lthr' && maxHr !== null && value >= maxHr) {
    return refuse(
      'The LTHR has to be below the maximum heart rate that holds on that day',
    )
  }
  if (one.kind === 'max_hr' && lthr !== null && value <= lthr) {
    return refuse(
      'The maximum heart rate has to be above the LTHR that holds on that day',
    )
  }
  const ftp = one.sport === 'bike' && one.kind === 'ftp'
  const runPace = one.sport === 'run' && one.kind === 'threshold_pace'
  const swimCss = one.sport === 'swim' && one.kind === 'css'
  if (said.source === 'estimated' && swimCss) {
    // Held to the CSS proposed now, and only where it may be taken.
    const swim = swimProposalOf(swims, sports)
    if (
      (swim.verdict !== 'candidate' && swim.verdict !== 'faster') ||
      swim.css_s_per_100m !== value
    ) {
      return { status: 409, body: { detail: NOT_OUR_CSS } }
    }
  } else if (said.source === 'estimated' && runPace) {
    // Held to the pace proposed now, and only where it may be taken.
    const run = runProposalOf(runs, sports)
    if (
      (run.verdict !== 'candidate' && run.verdict !== 'faster') ||
      run.pace_s_per_km !== value
    ) {
      return { status: 409, body: { detail: NOT_OUR_PACE } }
    }
  } else if (said.source === 'estimated' && !ftp) {
    return refuse(ONLY_THE_ESTIMATED)
  } else if (said.source === 'estimated' && value !== restingValue(scene)) {
    // Held to the estimate the verdict rests on, as the server holds it.
    return { status: 409, body: { detail: NOT_OUR_ESTIMATE } }
  }
  const confirmed: ThresholdValue = {
    value,
    valid_from: validFrom,
    source: said.source ?? 'manual',
    confirmed_at: new Date().toISOString(),
  }
  const before = one.in_force
  const again = before?.value === value && before.valid_from === validFrom
  if (before === null || validFrom >= before.valid_from) {
    if (before?.value !== value) {
      // A later day: what held moves among the earlier ones. The same day: it is corrected.
      if (before && validFrom > before.valid_from) one.earlier.unshift(before)
      one.in_force = confirmed
    }
  } else {
    one.earlier = [
      ...one.earlier.filter((each) => each.valid_from !== validFrom),
      confirmed,
    ].sort((a, b) => b.valid_from.localeCompare(a.valid_from))
  }
  // The bike's FTP, the run's threshold pace and the swim's CSS bring loads;
  // no load is worked out with a heart rate.
  const bringsLoads = ftp || one.kind === 'threshold_pace' || one.kind === 'css'
  const answered: ThresholdsConfirmed = {
    ...athleteThresholds(scene, sports),
    loads_changed:
      !bringsLoads || again ? 0 : loadsChangedFrom(validFrom, one.sport),
  }
  return { status: 200, body: answered }
}

/**
 * The CSS from a 400 m and a 200 m test time, as the server works it out
 * (spec 8.4): (T400 − T200) / 2 seconds per 100 m, whole or on a half second.
 * It needs no athlete, writes nothing and keeps no time. The checks are the
 * server's, in its order and in its sentences.
 */
function cssFromTest(body: unknown): { status: number; body: unknown } {
  const sent = body as Record<string, unknown> | null
  if (
    sent === null ||
    typeof sent !== 'object' ||
    Object.keys(sent).some(
      (key) => key !== 'time_400m' && key !== 'time_200m',
    ) ||
    typeof sent.time_400m !== 'string' ||
    typeof sent.time_200m !== 'string'
  ) {
    // The framework's own answer to a body it cannot read: a list, no sentence.
    return { status: 422, body: { detail: [{ msg: 'Not test times' }] } }
  }
  const refuse = (detail: string) => ({ status: 422, body: { detail } })
  const long = readPace(sent.time_400m, false)
  if (long === null) return refuse(TIME_FORM)
  const short = readPace(sent.time_200m, false)
  if (short === null) return refuse(TIME_FORM)
  if (long <= 0 || short <= 0) return refuse(TIME_ABOVE_ZERO)
  if (long <= short) return refuse(SLOWER_400)
  const css = (long - short) / 2
  if (css < 50 || css > 300) return refuse(CSS_OUT_OF_BOUNDS)
  return { status: 200, body: { css } }
}

// --- what the rides show -----------------------------------------------------------------------

/** What each scene's rides hold: the best 20 minutes and the critical power, in watts. */
const RIDES: Record<
  Scene,
  {
    best: number | null
    criticalPower: number | null
    named: boolean
    rides: number
    waiting: number
  }
> = {
  proposed: {
    best: 276,
    criticalPower: 258,
    named: true,
    rides: 11,
    waiting: 1,
  },
  unsupported: {
    best: 280,
    criticalPower: 240,
    named: true,
    rides: 9,
    waiting: 0,
  },
  below: { best: 240, criticalPower: null, named: true, rides: 4, waiting: 0 },
  'in-line': {
    best: 266,
    criticalPower: 255,
    named: true,
    rides: 12,
    waiting: 0,
  },
  none: { best: null, criticalPower: null, named: true, rides: 0, waiting: 1 },
  first: { best: 276, criticalPower: 258, named: true, rides: 11, waiting: 1 },
  unnamed: {
    best: 276,
    criticalPower: 258,
    named: false,
    rides: 11,
    waiting: 2,
  },
  shorter: {
    best: 266,
    criticalPower: 280,
    named: true,
    rides: 10,
    waiting: 0,
  },
  'shorter-only': {
    best: null,
    criticalPower: 280,
    named: true,
    rides: 6,
    waiting: 1,
  },
}

/** The efforts from 3 to 15 minutes of the default scene, and how many days back each was. */
const EFFORTS = [
  [180, 348, 56],
  [240, 333, 56],
  [300, 322, 41],
  [360, 311, 41],
  [420, 303, 28],
  [480, 296, 28],
  [600, 286, 11],
  [720, 281, 11],
  [900, 279, 5],
] as const

/** The work above critical power of a fit to them, in joules; the critical power is 258 W. */
const W_PRIME = 17_958

/** The latest trainer ride at least ten days old, which the activity route answers for. */
function rideOfTheBest(): { day: string; id: string; name: string | null } {
  for (let back = 10; ; back += 1) {
    const day = dayBefore(back)
    const ride = doneOn(day).find((done) => done.one.type === 'VirtualRide')
    if (ride) return { day, id: ride.card.id, name: ride.card.name }
  }
}

/** The estimate of a scene, before it is held against any FTP. */
function estimateOf(scene: Scene) {
  const { best, criticalPower } = RIDES[scene]
  if (best === null) return null
  const watts = best * 0.95
  const crossCheck: ProposalCrossCheck | null =
    criticalPower === null
      ? null
      : {
          critical_power: criticalPower,
          difference: (criticalPower - watts) / watts,
          tolerance: 0.03,
          supports: (criticalPower - watts) / watts >= -0.03,
          efforts: effortsOf(criticalPower),
        }
  return { best, watts, value: Math.round(watts), crossCheck }
}

/** The efforts of a fit of this critical power, as the default scene's are scaled. */
const effortsOf = (criticalPower: number) =>
  EFFORTS.map(([seconds, power, back]) => ({
    seconds,
    watts: round((power * criticalPower) / 258),
    day: dayBefore(back),
  }))

/**
 * The estimate from shorter efforts of a scene: 95% of the critical power,
 * where the efforts reach far enough to stand alone (all the scenes that have
 * a critical power do).
 */
function shorterOf(scene: Scene, inForce: number | null) {
  const { criticalPower } = RIDES[scene]
  if (criticalPower === null) return null
  const watts = criticalPower * 0.95
  const value = Math.round(watts)
  return {
    value,
    watts,
    share: 0.95,
    critical_power: criticalPower,
    difference: inForce === null ? null : (value - inForce) / inForce,
    margin: 0.02,
    efforts: effortsOf(criticalPower),
    assumes:
      'This FTP comes from your best 3- to 15-minute efforts of the last 90 days, read as 95% of the power they point to. It assumes each was ridden as hard as you could hold for that long; if some were not, it can be too high or too low.',
  }
}

/** The whole watts of the estimate a scene's verdict rests on, if any. */
function restingValue(scene: Scene): number | null {
  const proposal = ftpProposalOf(scene)
  if (proposal.basis === 'twenty_minutes') return proposal.estimate!.value
  if (proposal.basis === 'shorter_efforts') return proposal.shorter!.value
  return null
}

/** Where a difference stands against the margin, roughly as the server decides it. */
const standingOf = (difference: number, margin: number) =>
  difference > margin ? 'above' : difference < -margin ? 'below' : 'in_line'

/**
 * What the rides show, held against the FTP in force in the scene at this
 * moment: roughly as the server works out the difference and the verdict.
 */
function thresholdProposals(
  scene: Scene,
  sports: SportScene,
  runs: RunScene,
  swims: SwimScene,
): ThresholdProposals {
  return {
    today: dayBefore(0),
    proposals: [
      ftpProposalOf(scene),
      runProposalOf(runs, sports),
      swimProposalOf(swims, sports),
    ],
  }
}

/** The bike's FTP the rides of a scene show. */
function ftpProposalOf(scene: Scene): ThresholdProposal {
  const rides = RIDES[scene]
  const ftp = thresholdsOf(scene).find((one) => one.kind === 'ftp')
  const inForce = ftp?.in_force?.value ?? null
  const proposal: ThresholdProposal = {
    sport: 'bike',
    kind: 'ftp',
    verdict: 'no_estimate',
    basis: null,
    in_force: inForce,
    first_day: dayBefore(89),
    last_day: dayBefore(0),
    rides: rides.rides,
    waiting: rides.waiting,
    estimate: null,
    shorter: shorterOf(scene, inForce),
  }
  const { shorter } = proposal
  const shorterAbove =
    shorter?.difference != null &&
    standingOf(shorter.difference, shorter.margin) === 'above'
  const estimate = estimateOf(scene)
  if (estimate === null && shorter !== null) {
    // The shorter efforts alone: they speak where no ride reaches 20 minutes.
    proposal.basis = 'shorter_efforts'
    proposal.verdict =
      shorter.difference === null
        ? 'candidate'
        : shorterAbove
          ? 'proposed'
          : standingOf(shorter.difference, shorter.margin) === 'below'
            ? 'below'
            : 'in_line'
  }
  if (estimate !== null) {
    const margin = 0.02
    const difference =
      inForce === null ? null : (estimate.value - inForce) / inForce
    const verdict: ProposalVerdict =
      difference === null
        ? 'candidate'
        : difference > margin
          ? estimate.crossCheck?.supports
            ? 'proposed'
            : 'unsupported'
          : difference < -margin
            ? 'below'
            : 'in_line'
    const ride = rideOfTheBest()
    // The 20 minutes lead, unless they are not above the FTP and the
    // shorter efforts are.
    const shorterLeads =
      shorterAbove && (verdict === 'in_line' || verdict === 'below')
    proposal.verdict = shorterLeads ? 'proposed' : verdict
    proposal.basis = shorterLeads ? 'shorter_efforts' : 'twenty_minutes'
    proposal.estimate = {
      value: estimate.value,
      watts: estimate.watts,
      share: 0.95,
      best: {
        watts: estimate.best,
        day: ride.day,
        activity_id: ride.id,
        name: rides.named ? ride.name : null,
      },
      difference,
      margin,
      cross_check: estimate.crossCheck,
    }
  }
  return proposal
}

// --- what the runs show ------------------------------------------------------------------------

/**
 * Scenes of what the runs show about the run's threshold pace. Open Settings
 * with one in the address, beside a scene of the sports that ticks Run:
 * `/settings?sports=confirmed&runs=in-line`. It is read like `rides=` and goes
 * with any of their scenes.
 *
 *   (none), faster  the best efforts point to 4:10/km: faster than the 4:22/km
 *                   of `sports=confirmed`, so proposed; under `sports=all`,
 *                   with no pace set, a candidate for the first
 *   in-line         they point to 4:18/km, within 2% of 4:22/km
 *   slower          they point to 4:40/km, slower than 4:22/km
 *   none            no fit stands: the runs reach too few durations, and one
 *                   run still waits
 *   unread          no outdoor run was read yet, and two still wait
 *
 * The pace curve on Statistics follows them, `/statistics?runs=none`, with
 * the same efforts and the same critical speed.
 *
 * Taking the pace moves the run's threshold pace of the scene of the sports,
 * after which the runs show it in line.
 */
const RUN_SCENES = ['faster', 'in-line', 'slower', 'none', 'unread'] as const
type RunScene = (typeof RUN_SCENES)[number]

function runSceneOf(referer: string | undefined): RunScene {
  if (referer === undefined) return 'faster'
  let asked: string | null = null
  try {
    asked = new URL(referer).searchParams.get('runs')
  } catch {
    // Not an address: the default scene.
  }
  return RUN_SCENES.find((one) => one === asked) ?? 'faster'
}

/** The pace each scene's efforts point to, in seconds per kilometre; null where none stands. */
const RUN_PACES: Record<RunScene, number | null> = {
  faster: 250,
  'in-line': 258,
  slower: 280,
  none: null,
  unread: null,
}

/** The default scene's best efforts: seconds, metres, and how many days back. */
const RUN_EFFORTS = [
  [180, 906, 56],
  [240, 1160, 56],
  [300, 1408, 41],
  [360, 1646, 41],
  [420, 1889, 28],
  [480, 2124, 28],
  [600, 2598, 28],
  [720, 3076, 11],
  [900, 3792, 11],
  [1200, 4998, 11],
  [1500, 6206, 5],
  [1800, 7397, 5],
] as const

/** The distance above the critical speed of a fit to them, in metres; the critical speed is 4:10/km. */
const RUN_D_PRIME = 200.6

/** How many outdoor runs of the last 90 days each scene has read, and how many wait. */
const RUNS_READ: Record<RunScene, { runs: number; waiting: number }> = {
  faster: { runs: 14, waiting: 0 },
  'in-line': { runs: 14, waiting: 0 },
  slower: { runs: 14, waiting: 0 },
  none: { runs: 3, waiting: 1 },
  unread: { runs: 0, waiting: 2 },
}

/** Why a scene's efforts give no fit, in the server's words. */
const RUN_NO_FIT: Partial<
  Record<RunScene, { no_fit: RunThresholdProposal['no_fit']; why: string }>
> = {
  none: {
    no_fit: 'too_few_durations',
    why: 'Your outdoor runs of the last 90 days reach fewer than 3 of the durations from 3 to 30 minutes, so there is no pace to propose',
  },
  unread: {
    no_fit: 'no_efforts',
    why: 'No outdoor run of the last 90 days with an altitude profile lasts 3 minutes, so there is no pace to propose',
  },
}

/** The efforts of a scene: the default scene's, as far as the pace says. */
function runEffortsOf(scene: RunScene): RunProposalEffort[] {
  const pace = RUN_PACES[scene]
  const efforts =
    scene === 'unread'
      ? []
      : scene === 'none'
        ? RUN_EFFORTS.slice(0, 2)
        : RUN_EFFORTS.slice()
  return efforts.map(([seconds, metres, back]) => ({
    duration_seconds: seconds,
    distance_m: pace === null ? metres : Math.round((metres * 250) / pace),
    day: dayBefore(back),
  }))
}

/**
 * What the runs show, held against the run's threshold pace in force in the
 * scene of the sports at this moment: roughly as the server decides it.
 */
function runProposalOf(
  scene: RunScene,
  sports: SportScene,
): RunThresholdProposal {
  const held =
    otherThresholdsOf(sports).find(
      (one) => one.sport === 'run' && one.kind === 'threshold_pace',
    )?.in_force?.value ?? null
  const pace = RUN_PACES[scene]
  const margin = 0.02
  const difference =
    pace === null || held === null ? null : (pace - held) / held
  const verdict: RunProposalVerdict =
    pace === null
      ? 'no_fit'
      : difference === null
        ? 'candidate'
        : difference < -margin
          ? 'faster'
          : difference > margin
            ? 'slower'
            : 'in_line'
  return {
    sport: 'run',
    kind: 'threshold_pace',
    verdict,
    pace_s_per_km: pace,
    in_force_s_per_km: held,
    difference,
    margin,
    first_day: dayBefore(89),
    last_day: dayBefore(0),
    ...RUNS_READ[scene],
    efforts: runEffortsOf(scene),
    no_fit: RUN_NO_FIT[scene]?.no_fit ?? null,
    why: RUN_NO_FIT[scene]?.why ?? null,
    assumes:
      'This pace comes from your best 3- to 30-minute efforts on outdoor runs of the last 90 days, each corrected for hills by grade-adjusted pace. It assumes each was run as hard as you could hold for that long; if some were not, it can be too slow or too fast.',
  }
}

// --- what the swims show -----------------------------------------------------------------------

/**
 * Scenes of what the pool swims show about the swim's CSS. Open Settings with
 * one in the address, beside a scene of the sports that ticks Swim:
 * `/settings?sports=confirmed&swims=in-line`. It is read like `runs=` and goes
 * with any of their scenes.
 *
 *   (none), faster  the fastest laps give 1:39.5/100 m: faster than the
 *                   1:44.5/100 m of `sports=confirmed`, so proposed; under
 *                   `sports=all`, with no CSS set, a candidate for the first
 *   in-line         they give 1:43.5/100 m, within 2% of 1:44.5/100 m
 *   slower          they give 1:50/100 m, slower than 1:44.5/100 m
 *   none            no CSS stands: no pool swim has a lap of exactly 200 m,
 *                   and one pool swim still waits for its laps
 *
 * Taking the CSS moves the swim's CSS of the scene of the sports, after which
 * the swims show it in line.
 */
const SWIM_SCENES = ['faster', 'in-line', 'slower', 'none'] as const
type SwimScene = (typeof SWIM_SCENES)[number]

function swimSceneOf(referer: string | undefined): SwimScene {
  if (referer === undefined) return 'faster'
  let asked: string | null = null
  try {
    asked = new URL(referer).searchParams.get('swims')
  } catch {
    // Not an address: the default scene.
  }
  return SWIM_SCENES.find((one) => one === asked) ?? 'faster'
}

/**
 * Each scene's CSS in seconds per 100 m, null where none stands, and its two
 * laps' moving seconds (400 m, then 200 m; null for none) with how many days
 * back each was swum. Invented so that the CSS is half their difference.
 */
const SWIM_LAPS: Record<
  SwimScene,
  { css: number | null; laps: [number, number | null, number, number] }
> = {
  faster: { css: 99.5, laps: [380, 181, 17, 6] },
  'in-line': { css: 103.5, laps: [395, 188, 17, 6] },
  slower: { css: 110, laps: [420, 200, 17, 6] },
  none: { css: null, laps: [402, null, 23, 0] },
}

function swimLapsOf(scene: SwimScene): SwimProposalLap[] {
  const [long, short, longBack, shortBack] = SWIM_LAPS[scene].laps
  const laps: SwimProposalLap[] = [
    { distance_m: 400, moving_seconds: long, day: dayBefore(longBack) },
  ]
  if (short !== null) {
    laps.push({
      distance_m: 200,
      moving_seconds: short,
      day: dayBefore(shortBack),
    })
  }
  return laps
}

/**
 * What the pool swims show, held against the swim's CSS in force in the scene
 * of the sports at this moment: roughly as the server decides it.
 */
function swimProposalOf(
  scene: SwimScene,
  sports: SportScene,
): SwimThresholdProposal {
  const held =
    otherThresholdsOf(sports).find(
      (one) => one.sport === 'swim' && one.kind === 'css',
    )?.in_force?.value ?? null
  const { css } = SWIM_LAPS[scene]
  const margin = 0.02
  const difference = css === null || held === null ? null : (css - held) / held
  const verdict: SwimProposalVerdict =
    css === null
      ? 'no_fit'
      : difference === null
        ? 'candidate'
        : difference < -margin
          ? 'faster'
          : difference > margin
            ? 'slower'
            : 'in_line'
  return {
    sport: 'swim',
    kind: 'css',
    verdict,
    css_s_per_100m: css,
    in_force_s_per_100m: held,
    difference,
    margin,
    first_day: dayBefore(89),
    last_day: dayBefore(0),
    swims: scene === 'none' ? 6 : 21,
    waiting: scene === 'none' ? 1 : 0,
    laps: swimLapsOf(scene),
    no_fit: css === null ? 'no_200' : null,
    why:
      css === null
        ? 'No pool swim of the last 90 days has a lap of exactly 200 m, so there is no CSS to propose'
        : null,
    assumes:
      "This CSS comes from your fastest 400 m and 200 m laps in the pool of the last 90 days, by the CSS test's formula. It assumes both were swum as hard as you could hold for that distance. Sets in training rarely are, so it is more often too slow than too fast, and a slower CSS is never proposed.",
  }
}

// --- goals -------------------------------------------------------------------------------------

/**
 * Scenes of the athlete's inputs, so that each state of the Goal section, and
 * of the Profile, Availability and Preferences sections, can be looked at
 * without a restart. Open
 * Settings with one in the address, `/settings?inputs=earlier`; it is read
 * like `rides=` and `history=` and goes with any of their scenes.
 *
 *   (none), set   a cycling event in force, one past and one set aside under it
 *   first         an athlete and no event: the base
 *   earlier       no event in force; one past, and one set aside that may be
 *                 taken back
 *   none          no athlete yet (as before anything has come in with
 *                 `history=first`)
 *   triathlon     an Olympic triathlon in force, a custom triathlon set aside
 *                 and a past running event under it. Under the bike alone the
 *                 triathlon's `not_practiced` names the run and the swim, so
 *                 the Goal section says the profile does not name them; under
 *                 `sports=all` it names nothing (`/settings?inputs=triathlon`
 *                 and `/settings?inputs=triathlon&sports=all`). Its week, its
 *                 single days and its preferences are the set scene's
 *   b-event       a B event in force with 4 lighter days, so the form and the
 *                 lists show its lighter days, and an A event that has passed
 *                 under it. Its week, its single days and its preferences
 *                 are the set scene's
 *   marker        a marker goal for the FTP in force, its target not reached
 *                 against a made-up FTP now; under it a marker goal for the
 *                 CSS that has passed and reached its target, and an event
 *                 set aside (`/settings?inputs=marker#goal`). Its week, its
 *                 single days and its preferences are the first scene's
 *   season        a season of several goals in force (step 17 of stage 3): a
 *                 B event, an A event after it, a later A event and a marker
 *                 goal for the CSS; under them an event set aside on the day
 *                 of the first A event, which cannot be taken back while that
 *                 one is in force, and a past event
 *                 (`/settings?inputs=season#goal`). Its week, its single days
 *                 and its preferences are the first scene's. The later A
 *                 event says the server's sentence that the plan aims at the
 *                 one before it first. The marker goal's test week comes
 *                 before the first A event's week, so under `sports=all`
 *                 (`/settings?inputs=season&sports=all#goal`) the plan reads
 *                 it beside that event: it says nothing of the plan, and the
 *                 server's note that its test week is not a recovery week of
 *                 the plan towards the A event
 *   marker-event  a marker goal beside an A event (step 17 of stage 3, part
 *                 2): an A event in force some ten weeks ahead; beside it a
 *                 marker goal for the FTP whose test week is before the
 *                 event's week, read by the plan, which says the server's
 *                 note that its test week is in the last weeks before the A
 *                 event; and a marker goal for the CSS whose test week comes
 *                 after the event's week, which under `sports=all` says the
 *                 server's sentence that the plan aims at the A event first
 *                 (`/settings?inputs=marker-event#goal` and
 *                 `/settings?inputs=marker-event&sports=all#goal`). Its week,
 *                 its single days and its preferences are the first scene's
 *   under-way     the week of the plan scene `under-way` (step 8 of stage
 *                 4), and its default: a window for any sport from 06:00 to
 *                 21:00 on every day, so that what "Adapt the rest of this
 *                 week" moves, adds or replaces lies inside one, and no
 *                 single day, preference or goal of its own
 *                 (`/planning?plan=under-way`)
 *   race-day      events to look at a race day by (step B2 of stage 5): an
 *                 Olympic triathlon, B, nine days ahead, inside the window a
 *                 publish sends, whose swim is sent, ride changed since and
 *                 run not sent yet (`/planning?inputs=race-day` lists them in
 *                 Publish, which sends them); a
 *                 half triathlon, A, in force two and a half weeks ahead with
 *                 every threshold; a 10K run, C, in force some three weeks
 *                 ahead, answered as if the run's threshold pace were not
 *                 set; and a gran fondo, A, past, which has no race day. The
 *                 Calendar lists them on their days
 *                 (`/calendar?inputs=race-day`, and on a phone the week of
 *                 one, `/calendar?inputs=race-day&day=<its day>`). Its week,
 *                 its single days and its preferences are the first scene's
 *   closed-day    as under-way, but today's weekday has no window, so that
 *                 the week's session of today stands on a day with no
 *                 window, as the adapt scene `closed-day` says; the default
 *                 under `plan=under-way&adapt=closed-day`
 *                 (`/settings?plan=under-way&adapt=closed-day`)
 *
 * Each scene keeps its events and marker goals while this server runs, so
 * setting, changing, setting aside and taking back can be played through, for
 * every discipline and format and for each threshold. Several goals may be in
 * force at once, as on the server: the one refusal is an event on a day an
 * event in force already holds, with the server's sentence, and the same goal
 * sent again writes nothing; a marker goal's day, block and target are checked
 * in the server's order and sentences (the backend's goals.py, thresholds.py
 * and pace.py). The rules are roughly the server's, with its sentences in its
 * order, so that each refusal can be looked at: the name, the day, then a
 * triathlon's format and legs (no format, a custom one missing a leg, a swim,
 * a ride or a run out of bounds) or another discipline's distance (none and
 * no duration, a swim's or another's out of bounds), then the duration.
 *
 * The week, the single days that differ from it, the preferences and the
 * sports practiced go by the same scenes; what each scene holds of them is
 * said where they are made.
 */
const INPUTS = [
  'set',
  'first',
  'earlier',
  'none',
  'triathlon',
  'b-event',
  'marker',
  'season',
  'marker-event',
  'under-way',
  'closed-day',
  'race-day',
] as const
type Inputs = (typeof INPUTS)[number]

function inputsOf(referer: string | undefined): Inputs {
  if (referer === undefined) return 'set'
  let asked: string | null = null
  try {
    asked = new URL(referer).searchParams.get('inputs')
  } catch {
    // Not an address: the default scene.
  }
  // The plan scenes of a marker goal read one: Settings has it in force.
  if (asked === null) {
    const scene = planSceneOf(referer)
    if (scene === 'focus' || scene === 'test-week') return 'marker'
    if (scene === 'test-last-weeks') return 'marker-event'
    if (scene === 'under-way') {
      return adaptSceneOf(referer) === 'closed-day' ? 'closed-day' : 'under-way'
    }
  }
  return INPUTS.find((inputs) => inputs === asked) ?? 'set'
}

/** An event as this stand-in keeps it. */
interface StoredEvent {
  id: string
  name: string
  discipline: GoalDiscipline
  /** A triathlon's format and legs; null for any other discipline. */
  format: TriathlonFormat | null
  legs: TriathlonLegs | null
  date: string
  /** A triathlon's legs added up, as the server keeps it. */
  distance_km: number | null
  /** Minutes. */
  duration: number | null
  priority: GoalPriority
  /** A B event's lighter days, as sent or the server's default; null for any other. */
  light_days: number | null
  status: 'active' | 'set_aside'
  /** In the order the events were made. */
  made: number
}

let eventsMade = 0

function invented(
  name: string,
  daysAhead: number,
  distanceKm: number | null,
  duration: number | null,
  priority: GoalPriority,
  status: StoredEvent['status'],
  discipline: GoalDiscipline = 'cycling',
  format: TriathlonFormat | null = null,
  legs: TriathlonLegs | null = null,
  lightDays: number | null = priority === 'B'
    ? GOAL_BOUNDS.light_days.default
    : null,
): StoredEvent {
  eventsMade += 1
  return {
    id: `019a8f2e-0000-7000-8000-${String(eventsMade).padStart(12, '0')}`,
    name,
    discipline,
    format,
    legs,
    date: dayBefore(-daysAhead),
    distance_km: distanceKm,
    duration,
    priority,
    light_days: lightDays,
    status,
    made: eventsMade,
  }
}

function freshEvents(inputs: Inputs): StoredEvent[] {
  switch (inputs) {
    case 'set':
      return [
        invented('Made-up Autumn Century', -50, 160, null, 'B', 'active'),
        invented('Made-up Hill Climb', 95, 42.195, null, 'C', 'set_aside'),
        invented('Made-up Gran Fondo', 160, 120.5, 330, 'A', 'active'),
      ]
    case 'earlier':
      return [
        invented('Made-up Autumn Century', -50, 160, null, 'B', 'active'),
        invented('Made-up Coast Ride', 120, null, 285, 'A', 'set_aside'),
      ]
    case 'triathlon': {
      const custom = { swim_km: 1, bike_km: 30, run_km: 7.5 }
      return [
        invented(
          'Made-up Harbour 10K',
          -30,
          10,
          null,
          'C',
          'active',
          'running',
        ),
        invented(
          'Made-up Quarry Triathlon',
          60,
          legsAddedUp(custom),
          null,
          'B',
          'set_aside',
          'triathlon',
          'custom',
          custom,
        ),
        invented(
          'Made-up Lake Triathlon',
          140,
          legsAddedUp(OLYMPIC),
          165,
          'A',
          'active',
          'triathlon',
          'olympic',
          OLYMPIC,
        ),
      ]
    }
    case 'marker':
      return [invented('Made-up Coast Ride', 120, null, 285, 'A', 'set_aside')]
    case 'b-event':
      return [
        invented('Made-up Spring Gran Fondo', -40, 130, null, 'A', 'active'),
        invented(
          'Made-up Club Time Trial',
          45,
          40,
          null,
          'B',
          'active',
          'cycling',
          null,
          null,
          4,
        ),
      ]
    case 'season':
      return [
        invented('Made-up Harvest Ride', -60, 110, null, 'A', 'active'),
        invented(
          'Made-up Club Hill Climb',
          140,
          18,
          null,
          'B',
          'set_aside',
          'cycling',
          null,
          null,
          3,
        ),
        invented('Made-up Spring Gran Fondo', 140, 160, null, 'A', 'active'),
        invented(
          'Made-up Club Time Trial',
          98,
          40,
          null,
          'B',
          'active',
          'cycling',
          null,
          null,
          4,
        ),
        invented('Made-up Summer Classic', 238, null, 420, 'A', 'active'),
      ]
    case 'race-day':
      return [
        invented(
          'Made-up Lakeside Olympic',
          9,
          legsAddedUp(OLYMPIC),
          null,
          'B',
          'active',
          'triathlon',
          'olympic',
          OLYMPIC,
        ),
        invented(
          'Made-up Bay Half',
          17,
          legsAddedUp(HALF),
          null,
          'A',
          'active',
          'triathlon',
          'half',
          HALF,
        ),
        invented(
          'Made-up Riverside 10K',
          24,
          10,
          null,
          'C',
          'active',
          'running',
        ),
        invented('Made-up Autumn Gran Fondo', -26, 120, 300, 'A', 'active'),
      ]
    case 'marker-event':
      // In the tenth or eleventh week after this one, whatever today is.
      return [
        invented('Made-up Spring Gran Fondo', 76, 160, null, 'A', 'active'),
      ]
    default:
      return []
  }
}

const OLYMPIC: TriathlonLegs = { swim_km: 1.5, bike_km: 40, run_km: 10 }
const HALF: TriathlonLegs = { swim_km: 1.9, bike_km: 90, run_km: 21.1 }

/** A triathlon's legs added up, to the metre, as the server adds them. */
const legsAddedUp = (legs: TriathlonLegs) =>
  Math.round((legs.swim_km + legs.bike_km + legs.run_km) * 1000) / 1000

const storedEvents = new Map<Inputs, StoredEvent[]>()

function eventsOf(inputs: Inputs): StoredEvent[] {
  let found = storedEvents.get(inputs)
  if (!found) {
    found = freshEvents(inputs)
    storedEvents.set(inputs, found)
  }
  return found
}

const GOAL_LAST_DAY_AHEAD = 730

const stateOf = (one: Pick<StoredEvent, 'status' | 'date'>): GoalState =>
  one.status === 'set_aside'
    ? 'set_aside'
    : one.date < dayBefore(0)
      ? 'past'
      : 'in_force'

/** Whether an event in force among `events`, `but` aside, is on `day`. A marker goal holds no day. */
const holdsTheDay = (events: StoredEvent[], day: string, but?: StoredEvent) =>
  events.some(
    (one) => one !== but && one.date === day && stateOf(one) === 'in_force',
  )

/** A marker goal as this stand-in keeps it (step 16 of stage 3). */
interface StoredMarker {
  id: string
  marker: GoalMarker
  /** The day that names its test week. */
  date: string
  focus_weeks: number
  /** In the threshold's own unit; null for none. */
  target: number | null
  status: 'active' | 'set_aside'
  /** In the order the goals were made, events included. */
  made: number
  /**
   * What its test week is in the plan towards the A event, as the server would
   * say it (`test_week_note`). The mock has no outline, so a scene's goal
   * carries it; answered only while the plan reads the goal beside an A event.
   * None (null or absent) for a goal saved here.
   */
  test_week_note?: string | null
}

function inventedMarker(
  marker: GoalMarker,
  date: string,
  focusWeeks: number,
  target: number | null,
  status: StoredMarker['status'],
  testWeekNote: string | null = null,
): StoredMarker {
  eventsMade += 1
  return {
    id: `019a8f2e-0000-7000-8000-${String(eventsMade).padStart(12, '0')}`,
    marker,
    date,
    focus_weeks: focusWeeks,
    target,
    status,
    made: eventsMade,
    test_week_note: testWeekNote,
  }
}

function freshMarkers(inputs: Inputs): StoredMarker[] {
  if (inputs === 'season') {
    // A made-up CSS of 1:38 now, not yet at its 1:36. Read beside the first
    // A event under `sports=all`, its test week a build week of that plan.
    return [
      inventedMarker(
        'css',
        goalTestDays()[1]!.date,
        7,
        96,
        'active',
        TEST_WEEK_NOT_RECOVERY,
      ),
    ]
  }
  if (inputs === 'marker-event') {
    return [
      // Its test week the ninth after this one, before the A event's week.
      inventedMarker(
        'ftp',
        goalTestDays()[2]!.date,
        8,
        265,
        'active',
        TEST_WEEK_IN_LAST_WEEKS,
      ),
      // Its test week after the A event's week.
      inventedMarker('css', dayBefore(-120), 6, 96, 'active'),
    ]
  }
  if (inputs !== 'marker') return []
  return [
    // Reached: a made-up CSS of 1:38 now, at or below its 1:40.
    inventedMarker('css', dayBefore(20), 6, 100, 'active'),
    // Not reached: a made-up FTP of 248 W now, below its 265 W.
    inventedMarker('ftp', goalTestDays()[2]!.date, 8, 265, 'active'),
  ]
}

const storedMarkers = new Map<Inputs, StoredMarker[]>()

function markersOf(inputs: Inputs): StoredMarker[] {
  let found = storedMarkers.get(inputs)
  if (!found) {
    found = freshMarkers(inputs)
    storedMarkers.set(inputs, found)
  }
  return found
}

// --- an event's race day (step B2 of stage 5) --------------------------------------------------

/**
 * The events of a day as the Calendar lists them: those not set aside, in
 * force or past, by priority, A first, then name, as the server orders them.
 */
function eventsOnCalendar(inputs: Inputs, day: string): CalendarEvent[] {
  return eventsOf(inputs)
    .filter((one) => one.date === day && one.status === 'active')
    .sort(
      (a, b) =>
        a.priority.localeCompare(b.priority) || a.name.localeCompare(b.name),
    )
    .map((one) => ({
      id: one.id,
      name: one.name,
      priority: one.priority,
      discipline: one.discipline,
      state: stateOf(one) === 'in_force' ? 'in_force' : 'past',
    }))
}

const A_RACE_DAY = /^GET \/api\/v1\/goals\/([^/]+)\/race-day$/

/** The server's sentence, copied from `app/api/race_day.py`. */
const NO_RACE_DAY = {
  status: 404,
  body: { detail: 'There is no race day for that goal' },
}

/** The server's fixed sentence of what the numbers rest on (`BASIS`). */
const RACE_BASIS =
  "The ranges are those of the methodology's race-day file, proposed from the sources it names; the numbers are worked out from the thresholds in force today."

/** The server's fixed sentences, copied from `app/planner/race.py`. */
const HEART_RATE_LAGS =
  'Heart rate lags in the first minutes of an effort: the range of power says the effort.'
const RIDE_NEEDS_A_DURATION =
  "The ride's range needs the event's duration: no speed is assumed from its distance."
const SWIM_NEEDS_A_DISTANCE =
  "The swim's range needs the event's distance: no speed is assumed from its duration."
const RACE_MISSING: Record<RaceThreshold, string> = {
  ftp: "The FTP is not set, so the ride's range of power is not worked out.",
  lthr: "The bike's LTHR is not set, so the ride's heart rates are not worked out.",
  threshold_pace:
    "The run's threshold pace is not set, so the run's paces are not worked out.",
  run_lthr:
    "The run's LTHR is not set, so the run's heart rate ceiling is not worked out.",
  css: "The CSS is not set, so the swim's paces are not worked out.",
}

/** The thresholds a race day is worked out against, made up; null for one not set. */
type RaceThresholds = Record<RaceThreshold, number | null>

const RACE_THRESHOLDS: RaceThresholds = {
  ftp: 240,
  lthr: 158,
  threshold_pace: 270,
  run_lthr: 166,
  css: 100,
}

/**
 * The thresholds of an event's race day. The stand-in answers the 10K of the
 * `race-day` scene as if the run's threshold pace were not set, so that a race
 * day with a threshold missing and one with every threshold stand on one
 * Calendar; the server has one set of thresholds for the athlete.
 */
const raceThresholdsOf = (event: StoredEvent): RaceThresholds =>
  event.name === 'Made-up Riverside 10K'
    ? { ...RACE_THRESHOLDS, threshold_pace: null }
    : RACE_THRESHOLDS

/** A row's range, made up: shares of the bike's LTHR (and of FTP), of the threshold speed, or seconds added to the CSS. */
type RaceRange =
  | { anchor: 'lthr'; range: [number, number]; power: [number, number] }
  | { anchor: 'threshold_pace'; range: [number, number] }
  | { anchor: 'css'; range: [number, number] }

const whole = (value: number) => Math.round(value)

function raceTarget(range: RaceRange, at: RaceThresholds): RaceTarget {
  const [low, high] = range.range
  const none = {
    share_of_anchor: null,
    css_offset_s_per_100m: null,
    target_bpm: null,
    target_s_per_km: null,
    target_s_per_100m: null,
    power_share_of_ftp: null,
    power_watts: null,
  }
  switch (range.anchor) {
    case 'lthr': {
      const { lthr, ftp } = at
      return {
        ...none,
        anchor: 'lthr',
        share_of_anchor: range.range,
        target_bpm:
          lthr === null ? null : [whole(lthr * low), whole(lthr * high)],
        power_share_of_ftp: range.power,
        power_watts:
          ftp === null
            ? null
            : [whole(ftp * range.power[0]), whole(ftp * range.power[1])],
      }
    }
    case 'threshold_pace': {
      const pace = at.threshold_pace
      return {
        ...none,
        anchor: 'threshold_pace',
        share_of_anchor: range.range,
        // A share of the speed: the faster end is the larger share.
        target_s_per_km:
          pace === null ? null : [whole(pace / high), whole(pace / low)],
      }
    }
    case 'css': {
      const { css } = at
      return {
        ...none,
        anchor: 'css',
        css_offset_s_per_100m: range.range,
        target_s_per_100m:
          css === null ? null : [whole(css + low), whole(css + high)],
      }
    }
  }
}

/** A triathlon's rows by format, made up; a custom one takes the half's. */
const TRIATHLON_ROWS: Record<
  NamedTriathlonFormat,
  {
    swim: [number, number]
    bike: [number, number]
    power: [number, number]
    run: [number, number]
    ceiling: number | null
  }
> = {
  sprint: {
    swim: [-1, 2],
    bike: [0.9, 0.95],
    power: [0.88, 0.95],
    run: [0.95, 1],
    ceiling: null,
  },
  olympic: {
    swim: [0, 4],
    bike: [0.87, 0.92],
    power: [0.83, 0.9],
    run: [0.92, 0.97],
    ceiling: null,
  },
  half: {
    swim: [2, 6],
    bike: [0.81, 0.88],
    power: [0.77, 0.83],
    run: [0.86, 0.91],
    ceiling: 0.92,
  },
  full: {
    swim: [4, 8],
    bike: [0.75, 0.82],
    power: [0.7, 0.76],
    run: [0.8, 0.85],
    ceiling: 0.88,
  },
}

/** What a leg needs and is not set, in the server's order. */
function raceMissing(
  sport: PlannedSport,
  at: RaceThresholds,
  ceiling: boolean,
): RaceThreshold[] {
  const needed: RaceThreshold[] =
    sport === 'bike'
      ? ['ftp', 'lthr']
      : sport === 'run'
        ? ['threshold_pace', ...(ceiling ? (['run_lthr'] as const) : [])]
        : ['css']
  return needed.filter((name) => at[name] === null)
}

/** A leg as the race day works it out, before whether it is sent is said. */
type UnpublishedLeg = Omit<
  RaceLeg,
  'published' | 'published_at' | 'published_sentence'
>

function raceLeg(
  sport: PlannedSport,
  row: string,
  range: RaceRange,
  ceiling: number | null,
  at: RaceThresholds,
  metres: number | null,
  seconds: number | null,
): UnpublishedLeg {
  const target = raceTarget(range, at)
  const missing = raceMissing(sport, at, ceiling !== null)
  const paces = target.target_s_per_km ?? target.target_s_per_100m
  const per = sport === 'swim' ? 100 : 1000
  return {
    sport,
    row,
    distance_m: metres,
    duration_seconds: seconds,
    target,
    hr_ceiling:
      ceiling === null
        ? null
        : {
            share_of_run_lthr: ceiling,
            ceiling_bpm:
              at.run_lthr === null ? null : whole(at.run_lthr * ceiling),
          },
    time_seconds:
      sport === 'bike' || metres === null || paces === null
        ? null
        : [whole((paces[0] * metres) / per), whole((paces[1] * metres) / per)],
    missing,
    sentences: missing.map((name) => RACE_MISSING[name]),
  }
}

function noRaceLeg(
  sport: PlannedSport,
  metres: number | null,
  seconds: number | null,
  sentence: string,
): UnpublishedLeg {
  return {
    sport,
    row: null,
    distance_m: metres,
    duration_seconds: seconds,
    target: null,
    hr_ceiling: null,
    time_seconds: null,
    missing: [],
    sentences: [sentence],
  }
}

/** A warm-up in one sport, made up: an easy stretch, then a few short efforts at the race's range. */
function raceWarmup(
  sport: PlannedSport,
  race: RaceRange,
  at: RaceThresholds,
): RaceWarmup {
  const easy: RaceRange =
    race.anchor === 'lthr'
      ? { anchor: 'lthr', range: [0.7, 0.8], power: [0.6, 0.7] }
      : race.anchor === 'css'
        ? { anchor: 'css', range: [8, 14] }
        : { anchor: 'threshold_pace', range: [0.78, 0.88] }
  const easier: RaceRange =
    race.anchor === 'threshold_pace'
      ? { anchor: 'threshold_pace', range: [0.65, 0.78] }
      : easy
  const shape: Record<PlannedSport, [number, number, number, number]> = {
    // The easy stretch, the count, the effort and the rest after it, in seconds.
    bike: [900, 3, 30, 90],
    run: [600, 4, 20, 40],
    swim: [360, 2, 15, 45],
  }
  const [first, count, work, rest] = shape[sport]
  return {
    sport,
    seconds: first + count * (work + rest),
    steps: [
      { kind: 'warmup', seconds: first, target: raceTarget(easy, at) },
      {
        count,
        steps: [
          { kind: 'work', seconds: work, target: raceTarget(race, at) },
          { kind: 'recovery', seconds: rest, target: raceTarget(easier, at) },
        ],
      },
    ],
    // An effort by heart rate this short is one the heart does not follow.
    sentences: sport === 'bike' ? [HEART_RATE_LAGS] : [],
  }
}

/** The race day of an event in force, made up the way the server shapes one. */
function raceDayOf(event: StoredEvent): RaceDay {
  const at = raceThresholdsOf(event)
  const metres =
    event.distance_km === null ? null : whole(event.distance_km * 1000)
  const seconds = event.duration === null ? null : event.duration * 60
  let legs: UnpublishedLeg[]
  let warmups: RaceWarmup[]
  switch (event.discipline) {
    case 'triathlon': {
      const format = event.format ?? 'custom'
      const named = format === 'custom' ? 'half' : format
      const row = TRIATHLON_ROWS[named]
      const lengths = event.legs ?? HALF
      const swim: RaceRange = { anchor: 'css', range: row.swim }
      const bike: RaceRange = {
        anchor: 'lthr',
        range: row.bike,
        power: row.power,
      }
      const run: RaceRange = { anchor: 'threshold_pace', range: row.run }
      legs = [
        raceLeg(
          'swim',
          named,
          swim,
          null,
          at,
          whole(lengths.swim_km * 1000),
          null,
        ),
        raceLeg(
          'bike',
          named,
          bike,
          null,
          at,
          whole(lengths.bike_km * 1000),
          null,
        ),
        raceLeg(
          'run',
          named,
          run,
          row.ceiling,
          at,
          whole(lengths.run_km * 1000),
          null,
        ),
      ]
      // A triathlon's warm-up is a swim of 8 minutes alone, as the accepted
      // numbers give it (the example `race-day-half.json`): strides before a
      // start belong to the short single-sport races.
      warmups = [raceWarmup('swim', swim, at)]
      break
    }
    case 'running': {
      const km = event.distance_km
      const [row, range, ceiling]: [string, [number, number], number | null] =
        km === null
          ? ['by_duration', [0.9, 0.95], null]
          : km <= 5.5
            ? ['five_k', [1, 1.05], null]
            : km <= 11
              ? ['ten_k', [0.97, 1.02], null]
              : km <= 22
                ? ['half_marathon', [0.92, 0.96], null]
                : ['marathon', [0.85, 0.89], 0.92]
      const run: RaceRange = { anchor: 'threshold_pace', range }
      legs = [raceLeg('run', row, run, ceiling, at, metres, seconds)]
      warmups = [raceWarmup('run', run, at)]
      break
    }
    case 'cycling': {
      if (seconds === null) {
        legs = [noRaceLeg('bike', metres, null, RIDE_NEEDS_A_DURATION)]
        warmups = []
        break
      }
      const [row, range, power]: [string, [number, number], [number, number]] =
        seconds <= 3600
          ? ['up_to_1h', [0.93, 0.98], [0.9, 0.97]]
          : seconds <= 3 * 3600
            ? ['up_to_3h', [0.85, 0.9], [0.8, 0.87]]
            : ['over_3h', [0.78, 0.84], [0.7, 0.77]]
      const bike: RaceRange = { anchor: 'lthr', range, power }
      legs = [raceLeg('bike', row, bike, null, at, metres, seconds)]
      warmups = [raceWarmup('bike', bike, at)]
      break
    }
    case 'swimming': {
      if (metres === null) {
        legs = [noRaceLeg('swim', null, seconds, SWIM_NEEDS_A_DISTANCE)]
        warmups = []
        break
      }
      const swim: RaceRange = {
        anchor: 'css',
        range: metres <= 1500 ? [0, 4] : [3, 7],
      }
      legs = [
        raceLeg(
          'swim',
          metres <= 1500 ? 'short' : 'long',
          swim,
          null,
          at,
          metres,
          seconds,
        ),
      ]
      warmups = [raceWarmup('swim', swim, at)]
      break
    }
  }
  return {
    id: event.id,
    name: event.name,
    date: event.date,
    priority: event.priority,
    discipline: event.discipline,
    format: event.format,
    legs: legs.map((leg, index) => ({
      ...leg,
      ...legPublished(event, index + 1, leg),
    })),
    warmups,
    basis: RACE_BASIS,
  }
}

// --- a race day's legs, published (step B2 of stage 5) ------------------------------------

/**
 * What was sent of the legs of race days, by event and leg, whatever the
 * scenes: an event's id is its own across them. The race days of the
 * `race-day` scene inside the window are the only ones a publish sends, so
 * that every other screen stays as it was. The Olympic of that scene starts
 * with its swim sent yesterday evening and its ride sent and changed since;
 * its run is not sent yet. Kept while this server runs.
 */
interface LegSent {
  at: string
  changed: boolean
  /** What was sent, kept to be named once the event is gone. */
  name: string
  day: string
  sport: PlannedSport
  eventName: string
}

let raceLegsSent: Map<string, LegSent> | null = null

const legKey = (goalId: string, leg: number) => `${goalId} ${leg}`

/** The server's fixed sentences for a leg, made up as `app/api/race_day.py` would hold them. */
const LEG_PUBLISHED: Record<RaceLegPublished, string> = {
  sent: 'Sent to Intervals.icu as this page shows it.',
  changed:
    'Sent to Intervals.icu, and changed since: the next publish sends it again.',
  not_sent: 'Not sent to Intervals.icu yet: the next publish sends it.',
  cannot:
    'A threshold it needs is not set, so it cannot be sent to Intervals.icu.',
  too_far: 'Not sent: the race is not inside the two weeks a publish sends.',
}

/** The server's sentence of a leg that cannot be sent, made up as above. */
const LEG_CANNOT =
  'A threshold this leg needs is not set, so it cannot be sent.'

/** A leg's workout name as sent: "<event> · <Swim|Ride|Run>". */
const LEG_SPORT_NAMES: Record<PlannedSport, string> = {
  swim: 'Swim',
  bike: 'Ride',
  run: 'Run',
}

const legNameOf = (event: StoredEvent, sport: PlannedSport) =>
  `${event.name} · ${LEG_SPORT_NAMES[sport]}`

const legCannot = (leg: UnpublishedLeg) =>
  leg.target === null || leg.missing.length > 0

/** Whether an event's day is inside the window a publish sends. */
const insideTheWindow = (event: StoredEvent) =>
  event.date >= dayBefore(0) &&
  event.date <= daysAfter(dayBefore(0), WINDOW_DAYS)

/** The race days a publish sends: those of the `race-day` scene, in force and inside the window. */
const racesToPublish = (): StoredEvent[] =>
  eventsOf('race-day')
    .filter((one) => stateOf(one) === 'in_force' && insideTheWindow(one))
    .sort(
      (a, b) => a.date.localeCompare(b.date) || a.name.localeCompare(b.name),
    )

function legsSent(): Map<string, LegSent> {
  if (raceLegsSent !== null) return raceLegsSent
  raceLegsSent = new Map()
  const at = `${dayBefore(1)}T21:15:00Z`
  for (const event of racesToPublish()) {
    raceDayOf(event)
      .legs.slice(0, 2)
      .forEach((leg, index) => {
        raceLegsSent!.set(legKey(event.id, index + 1), {
          at,
          changed: index === 1,
          name: legNameOf(event, leg.sport),
          day: event.date,
          sport: leg.sport,
          eventName: event.name,
        })
      })
  }
  return raceLegsSent
}

/** Whether a leg is sent, as the race day's page says it. */
function legPublished(
  event: StoredEvent,
  place: number,
  leg: UnpublishedLeg,
): Pick<RaceLeg, 'published' | 'published_at' | 'published_sentence'> {
  const sent = legsSent().get(legKey(event.id, place))
  const published: RaceLegPublished = !racesToPublish().some(
    (one) => one.id === event.id,
  )
    ? 'too_far'
    : legCannot(leg)
      ? 'cannot'
      : sent === undefined
        ? 'not_sent'
        : sent.changed
          ? 'changed'
          : 'sent'
  return {
    published,
    published_at: sent?.at ?? null,
    published_sentence: LEG_PUBLISHED[published],
  }
}

/** What a publish would do with each leg now, in the server's order, and the leg's key. */
function raceLegWork(): { key: string; leg: RaceLegToPublish }[] {
  const sent = legsSent()
  const work: { key: string; leg: RaceLegToPublish }[] = []
  const standing = new Set<string>()
  for (const event of racesToPublish()) {
    raceDayOf(event).legs.forEach((one, index) => {
      const key = legKey(event.id, index + 1)
      standing.add(key)
      const was = sent.get(key)
      const cannot = legCannot(one)
      work.push({
        key,
        leg: {
          goal_id: event.id,
          event_name: event.name,
          day: event.date,
          leg: index + 1,
          sport: one.sport,
          name: legNameOf(event, one.sport),
          action: cannot
            ? 'cannot'
            : was === undefined
              ? 'create'
              : was.changed
                ? 'update'
                : 'unchanged',
          cannot_sentence: cannot ? LEG_CANNOT : null,
        },
      })
    })
  }
  // A leg sent whose race was moved, set aside or deleted since: removed,
  // as it was sent.
  for (const [key, was] of sent) {
    if (standing.has(key)) continue
    const [goalId = '', place = '0'] = key.split(' ')
    work.push({
      key,
      leg: {
        goal_id: goalId,
        event_name: was.eventName,
        day: was.day,
        leg: Number(place),
        sport: was.sport,
        name: was.name,
        action: 'remove',
        cannot_sentence: null,
      },
    })
  }
  return work.sort(
    (a, b) =>
      a.leg.day.localeCompare(b.leg.day) ||
      a.leg.event_name.localeCompare(b.leg.event_name) ||
      a.leg.leg - b.leg.leg,
  )
}

/** A publish of the race legs: removes, sends what is new or changed, and counts. */
function publishRaceLegs(): Pick<
  PublishRun,
  | 'race_legs_created'
  | 'race_legs_updated'
  | 'race_legs_removed'
  | 'race_legs_unchanged'
  | 'race_legs_cannot'
> {
  const sent = legsSent()
  const at = new Date().toISOString()
  const counted = {
    race_legs_created: 0,
    race_legs_updated: 0,
    race_legs_removed: 0,
    race_legs_unchanged: 0,
    race_legs_cannot: 0,
  }
  for (const { key, leg } of raceLegWork()) {
    switch (leg.action) {
      case 'remove':
        sent.delete(key)
        counted.race_legs_removed += 1
        break
      case 'create':
      case 'update':
        sent.set(key, {
          at,
          changed: false,
          name: leg.name,
          day: leg.day,
          sport: leg.sport,
          eventName: leg.event_name,
        })
        if (leg.action === 'create') counted.race_legs_created += 1
        else counted.race_legs_updated += 1
        break
      case 'unchanged':
        counted.race_legs_unchanged += 1
        break
      case 'cannot':
        counted.race_legs_cannot += 1
        break
    }
  }
  return counted
}

/**
 * GET /goals/{id}/race-day. An event in force of any scene answers, so the
 * page opened from the Calendar or from Settings finds it whatever its
 * address says; a past or set-aside event, a marker goal and an id of no
 * goal are not found, with the server's sentence.
 */
function raceDay(id: string): { status: number; body: unknown } {
  for (const inputs of INPUTS) {
    const found = eventsOf(inputs).find((one) => one.id === id)
    if (found !== undefined) {
      return stateOf(found) === 'in_force'
        ? { status: 200, body: raceDayOf(found) }
        : NO_RACE_DAY
    }
  }
  return NO_RACE_DAY
}

/** Every goal in force, of both kinds, earliest day first, then in the order made. */
const goalsInForce = (inputs: Inputs): (StoredEvent | StoredMarker)[] =>
  [...eventsOf(inputs), ...markersOf(inputs)]
    .filter((one) => stateOf(one) === 'in_force')
    .sort((a, b) => a.date.localeCompare(b.date) || a.made - b.made)

/**
 * The athlete's own value in force today for each threshold a marker goal may
 * raise, made up: the server reads it from the thresholds confirmed.
 */
const MARKER_NOW: Record<GoalMarker, number | null> = {
  ftp: 248,
  threshold_pace: null,
  css: 98,
}

/** Each threshold a marker goal may raise and its sport, as the server's table pairs them. */
const MARKER_SPORTS: Record<GoalMarker, PracticedSport> = {
  ftp: 'bike',
  threshold_pace: 'run',
  css: 'swim',
}

const durationText = (minutes: number) =>
  `${Math.floor(minutes / 60)}:${String(minutes % 60).padStart(2, '0')}`

/** What an event and the base answer in a marker goal's fields: nothing. */
const NO_MARKER = {
  marker: null,
  target: null,
  focus_weeks: null,
  block_first_day: null,
  test_week_first_day: null,
  test_week_last_day: null,
  threshold_now: null,
  reached: null,
} satisfies Partial<Goal>

const BASE_GOAL: Goal = {
  id: null,
  type: 'base',
  state: 'in_force',
  name: null,
  discipline: null,
  sports: ['bike'],
  format: null,
  legs: null,
  date: null,
  distance_km: null,
  duration: null,
  priority: null,
  light_days: null,
  can_take_back: false,
  not_practiced: [],
  ...NO_MARKER,
  not_planned_yet: null,
  test_week_note: null,
}

const GOAL_BOUNDS: Goals['bounds'] = {
  distance_km: { min: 1, max: 1000 },
  swim_km: { min: 0.1, max: 100 },
  duration: { min: '0:10', max: '48:00' },
  name_length: { min: 1, max: 80 },
  light_days: { min: 3, max: 5, default: 3 },
  focus_weeks: { min: 6, max: 8, default: 8 },
  markers: [
    { marker: 'ftp', sport: 'bike', lowest: 50, highest: 600 },
    { marker: 'threshold_pace', sport: 'run', lowest: 150, highest: 600 },
    { marker: 'css', sport: 'swim', lowest: 50, highest: 300 },
  ],
}

/**
 * The days a marker goal's form starts from, as the server works them out: for
 * each length of block, the last day of a block of that many weeks counted from
 * next week.
 */
const goalTestDays = (): Goals['test_days'] =>
  [6, 7, 8].map((weeks) => ({
    focus_weeks: weeks,
    date: daysAfter(mondayOf(dayBefore(0)), 7 + 7 * weeks - 1),
  }))

/** The named formats of a triathlon, as the server's table gives them. */
const GOAL_FORMATS: Goals['formats'] = [
  { id: 'sprint', swim_km: 0.75, bike_km: 20, run_km: 5 },
  { id: 'olympic', swim_km: 1.5, bike_km: 40, run_km: 10 },
  { id: 'half', swim_km: 1.9, bike_km: 90, run_km: 21.1 },
  { id: 'full', swim_km: 3.8, bike_km: 180, run_km: 42.2 },
]

/** The sports of each discipline, as the server sets them, in the order bike, run, swim. */
const DISCIPLINE_SPORTS: Record<GoalDiscipline, PracticedSport[]> = {
  cycling: ['bike'],
  running: ['run'],
  swimming: ['swim'],
  triathlon: ['bike', 'run', 'swim'],
}

function markerOf(one: StoredMarker, practiced: PracticedSport[]): Goal {
  const state = stateOf(one)
  const sport = MARKER_SPORTS[one.marker]
  const now = MARKER_NOW[one.marker]
  const monday = mondayOf(one.date)
  const pace = one.marker !== 'ftp'
  return {
    ...BASE_GOAL,
    id: one.id,
    type: 'marker',
    state,
    sports: [sport],
    date: one.date,
    // No goal in force stands in a marker goal's way.
    can_take_back: state === 'set_aside' && one.date >= dayBefore(0),
    not_practiced: practiced.includes(sport) ? [] : [sport],
    marker: one.marker,
    target: one.target,
    focus_weeks: one.focus_weeks,
    // Worked out when read, as the server works them out.
    block_first_day: daysAfter(monday, -7 * (one.focus_weeks - 1)),
    test_week_first_day: monday,
    test_week_last_day: daysAfter(monday, 6),
    threshold_now: now,
    reached:
      one.target === null || now === null
        ? null
        : pace
          ? now <= one.target
          : now >= one.target,
  }
}

function goalOf(
  one: StoredEvent,
  inputs: Inputs,
  practiced: PracticedSport[],
): Goal {
  const state = stateOf(one)
  const sports = DISCIPLINE_SPORTS[one.discipline]
  return {
    id: one.id,
    type: 'event',
    state,
    name: one.name,
    discipline: one.discipline,
    sports,
    format: one.format,
    legs: one.legs,
    date: one.date,
    distance_km: one.distance_km,
    duration: one.duration === null ? null : durationText(one.duration),
    priority: one.priority,
    // As kept: what was sent for a B event, or the server's default.
    light_days: one.light_days,
    can_take_back:
      state === 'set_aside' &&
      one.date >= dayBefore(0) &&
      !holdsTheDay(eventsOf(inputs), one.date),
    // Worked out when read, from the profile of the scene.
    not_practiced: sports.filter((sport) => !practiced.includes(sport)),
    ...NO_MARKER,
    not_planned_yet: null,
    test_week_note: null,
  }
}

/**
 * The server's sentences for a goal in force the plan does not plan yet (the
 * backend's store.py, `not_planned_yet`).
 */
const WAITS_FOR_AN_A_EVENT =
  'The plan aims at the A event before this one first.'
const WAITS_FOR_A_MARKER_GOAL =
  'The plan reads the marker goal with the earlier test week first.'

/**
 * The server's sentences of what a marker goal's test week is in the plan
 * towards the A event (the backend's store.py, `test_week_note`).
 */
const TEST_WEEK_IN_LAST_WEEKS =
  'Its test week is in the last weeks before your A event: the plan holds no test there.'
const TEST_WEEK_NOT_RECOVERY =
  'Its test week is not a recovery week of the plan towards your A event.'

/**
 * Why the plan does not plan each goal in force yet, by its id, and the marker
 * goal it reads, roughly as the server works them out: an A event after the
 * first A event in force waits for it; with an A event in force, a marker goal
 * of a sport practiced whose test week is after the first A event's week waits
 * for it too; of the other marker goals of a sport practiced the plan reads
 * the one with the earliest test week (of one test week, the latest made), and
 * the rest wait for it. The server asks the week Generate makes now; the mock
 * asks the goals in force.
 */
function notPlannedYet(
  current: (StoredEvent | StoredMarker)[],
  practiced: PracticedSport[],
): { said: Map<string, string>; read: StoredMarker | null; beside: boolean } {
  const said = new Map<string, string>()
  const aEvents = current.filter(
    (one): one is StoredEvent => !('marker' in one) && one.priority === 'A',
  )
  for (const later of aEvents.slice(1)) said.set(later.id, WAITS_FOR_AN_A_EVENT)
  const first = aEvents[0]
  const markers = current.filter(
    (one): one is StoredMarker =>
      'marker' in one && practiced.includes(MARKER_SPORTS[one.marker]),
  )
  const waiting = markers.filter(
    (one) => first !== undefined && mondayOf(one.date) > mondayOf(first.date),
  )
  for (const one of waiting) said.set(one.id, WAITS_FOR_AN_A_EVENT)
  const candidates = markers.filter((one) => !waiting.includes(one))
  const read = candidates.reduce<StoredMarker | null>(
    (best, one) =>
      best === null ||
      mondayOf(one.date) < mondayOf(best.date) ||
      (mondayOf(one.date) === mondayOf(best.date) && one.made > best.made)
        ? one
        : best,
    null,
  )
  for (const one of candidates) {
    if (one !== read) said.set(one.id, WAITS_FOR_A_MARKER_GOAL)
  }
  return { said, read, beside: first !== undefined }
}

const hasAthlete = (inputs: Inputs, history: History) =>
  inputs !== 'none' && anythingIn(syncOf(history))

function goals(
  inputs: Inputs,
  sportScene: SportScene,
  history: History,
): Goals {
  if (!hasAthlete(inputs, history)) {
    return {
      today: null,
      last_day: null,
      bounds: GOAL_BOUNDS,
      formats: GOAL_FORMATS,
      in_force: [],
      base: null,
      earlier: [],
      test_days: [],
    }
  }
  const events = eventsOf(inputs)
  const markers = markersOf(inputs)
  const current = goalsInForce(inputs)
  const practiced = profile(inputs, sportScene, history).sports
  const answered = (one: StoredEvent | StoredMarker) =>
    'marker' in one ? markerOf(one, practiced) : goalOf(one, inputs, practiced)
  const { said, read, beside } = notPlannedYet(current, practiced)
  return {
    today: dayBefore(0),
    last_day: dayBefore(-GOAL_LAST_DAY_AHEAD),
    bounds: GOAL_BOUNDS,
    formats: GOAL_FORMATS,
    in_force: current.map((one) => ({
      ...answered(one),
      not_planned_yet: said.get(one.id) ?? null,
      // Only the marker goal the plan reads beside an A event.
      test_week_note:
        beside && one === read ? (read.test_week_note ?? null) : null,
    })),
    base: current.length > 0 ? null : { ...BASE_GOAL, sports: practiced },
    earlier: [...events, ...markers]
      .filter((one) => !current.includes(one))
      .sort((a, b) => b.date.localeCompare(a.date) || b.made - a.made)
      .map(answered),
    test_days: goalTestDays(),
  }
}

const NO_ATHLETE = {
  status: 409,
  body: { detail: 'There is no athlete yet. Sync with Intervals.icu first' },
}
/** The one refusal of a goal for another in force: an event on a day an event holds. */
const ALREADY_AN_EVENT_THAT_DAY = {
  status: 409,
  body: { detail: 'There is already an event on that day' },
}

/** What was sent, checked as the server checks it: the first fault's sentence, or the event. */
function checkedEvent(
  body: unknown,
):
  | { refused: { status: number; body: unknown } }
  | { event: Omit<StoredEvent, 'id' | 'status' | 'made'> } {
  const said = body as Partial<EventChanged> | null
  const refuse = (detail: string) => ({
    refused: { status: 422, body: { detail } },
  })
  if (
    said === null ||
    said.type !== 'event' ||
    !(said.discipline !== undefined && said.discipline in DISCIPLINE_SPORTS) ||
    typeof said.name !== 'string' ||
    typeof said.date !== 'string' ||
    !A_DAY.test(said.date)
  ) {
    // The framework's own answer to a body it cannot read: a list, no sentence.
    return {
      refused: { status: 422, body: { detail: [{ msg: 'Not an event' }] } },
    }
  }
  const name = said.name.trim()
  if (name === '') return refuse('An event needs a name')
  if (name.length > 80) {
    return refuse("An event's name can have at most 80 characters")
  }
  if (said.date < dayBefore(0)) {
    return refuse('An event cannot be on a day that has passed')
  }
  if (said.date > dayBefore(-GOAL_LAST_DAY_AHEAD)) {
    return refuse('An event can be at most two years ahead')
  }
  const within = (km: number, min: number, max: number) =>
    Number.isFinite(km) && km >= min && km <= max
  const durationSaid = said.duration?.trim() ?? null
  let format: TriathlonFormat | null = null
  let legs: TriathlonLegs | null = null
  let distance: number | null
  if (said.discipline === 'triathlon') {
    // A triathlon's distance is not read: it is its legs added up.
    format = said.format ?? null
    if (format === null) return refuse('A triathlon needs a format')
    if (format === 'custom') {
      const sent = said.legs ?? null
      if (
        sent === null ||
        sent.swim_km == null ||
        sent.bike_km == null ||
        sent.run_km == null
      ) {
        return refuse('A custom triathlon needs the distance of each leg')
      }
      if (!within(sent.swim_km, 0.1, 100)) {
        return refuse('The swim has to be between 0.1 and 100 km')
      }
      if (!within(sent.bike_km, 1, 1000)) {
        return refuse('The ride has to be between 1 and 1,000 km')
      }
      if (!within(sent.run_km, 1, 1000)) {
        return refuse('The run has to be between 1 and 1,000 km')
      }
      // Kept to the metre, as the server keeps them.
      const metre = (km: number) => Math.round(km * 1000) / 1000
      legs = {
        swim_km: metre(sent.swim_km),
        bike_km: metre(sent.bike_km),
        run_km: metre(sent.run_km),
      }
    } else {
      const named = GOAL_FORMATS.find((one) => one.id === format)!
      legs = {
        swim_km: named.swim_km,
        bike_km: named.bike_km,
        run_km: named.run_km,
      }
    }
    distance = legsAddedUp(legs)
  } else {
    // Another discipline's format and legs are not read.
    distance = said.distance_km ?? null
    if (distance === null && durationSaid === null) {
      return refuse('An event needs a distance or a duration')
    }
    if (said.discipline === 'swimming') {
      if (distance !== null && !within(distance, 0.1, 100)) {
        return refuse('The distance of a swim has to be between 0.1 and 100 km')
      }
    } else if (distance !== null && !within(distance, 1, 1000)) {
      return refuse('The distance has to be between 1 and 1,000 km')
    }
    // Kept to the metre, as the server keeps it.
    distance = distance === null ? null : Math.round(distance * 1000) / 1000
  }
  let duration: number | null = null
  if (durationSaid !== null) {
    const written = /^(\d{1,2}):([0-5]\d)$/.exec(durationSaid)
    if (!written) {
      return refuse('A duration is written as hours and minutes, like 5:30')
    }
    duration = Number(written[1]) * 60 + Number(written[2])
    if (duration < 10 || duration > 48 * 60) {
      return refuse('The duration has to be between 0:10 and 48:00')
    }
  }
  // The lighter days, the last rule: read for a B event alone, none sent
  // being the server's default.
  const priority = said.priority ?? 'A'
  let lightDays: number | null = null
  if (priority === 'B') {
    const { min, max, default: none } = GOAL_BOUNDS.light_days
    lightDays = said.light_days ?? none
    if (!Number.isInteger(lightDays) || lightDays < min || lightDays > max) {
      return refuse('A B event has 3, 4 or 5 lighter days before it')
    }
  }
  return {
    event: {
      name,
      discipline: said.discipline,
      format,
      legs,
      date: said.date,
      distance_km: distance,
      duration,
      priority,
      light_days: lightDays,
    },
  }
}

const sameEvent = (
  one: StoredEvent,
  event: Omit<StoredEvent, 'id' | 'status' | 'made'>,
) =>
  one.name === event.name &&
  one.discipline === event.discipline &&
  one.format === event.format &&
  JSON.stringify(one.legs) === JSON.stringify(event.legs) &&
  one.date === event.date &&
  one.distance_km === event.distance_km &&
  one.duration === event.duration &&
  one.priority === event.priority &&
  one.light_days === event.light_days

function setGoal(
  body: unknown,
  inputs: Inputs,
  sportScene: SportScene,
  history: History,
): { status: number; body: unknown } {
  if (!hasAthlete(inputs, history)) return NO_ATHLETE
  if ((body as { type?: unknown } | null)?.type === 'marker') {
    return setMarkerGoal(body, inputs, sportScene, history)
  }
  const checked = checkedEvent(body)
  if ('refused' in checked) return checked.refused
  const events = eventsOf(inputs)
  // The same event as one in force writes nothing: safe to send twice.
  if (
    events.some(
      (one) => stateOf(one) === 'in_force' && sameEvent(one, checked.event),
    )
  ) {
    return { status: 200, body: goals(inputs, sportScene, history) }
  }
  if (holdsTheDay(events, checked.event.date)) return ALREADY_AN_EVENT_THAT_DAY
  eventsMade += 1
  events.push({
    ...checked.event,
    id: `019a8f2e-0000-7000-8000-${String(eventsMade).padStart(12, '0')}`,
    status: 'active',
    made: eventsMade,
  })
  return { status: 200, body: goals(inputs, sportScene, history) }
}

function changeGoal(
  id: string,
  body: unknown,
  inputs: Inputs,
  sportScene: SportScene,
  history: History,
): { status: number; body: unknown } {
  if (!hasAthlete(inputs, history)) return NO_ATHLETE
  // A goal never changes its kind: a change sent as the other kind is no such goal.
  if ((body as { type?: unknown } | null)?.type === 'marker') {
    return changeMarkerGoal(id, body, inputs, sportScene, history)
  }
  const events = eventsOf(inputs)
  const one = events.find((each) => each.id === id)
  if (!one) return { status: 404, body: { detail: 'There is no such goal' } }
  const status = (body as Partial<EventChanged> | null)?.status
  if (status !== 'active' && status !== 'set_aside') {
    return {
      status: 422,
      body: { detail: [{ msg: 'Not an event as changed' }] },
    }
  }
  // On record once its day has passed: it stays as it was.
  if (one.date < dayBefore(0)) {
    return { status: 409, body: { detail: "This event's day has passed" } }
  }
  const checked = checkedEvent(body)
  if ('refused' in checked) return checked.refused
  // Kept or put in force, it may not share its day with another event in force.
  if (status === 'active' && holdsTheDay(events, checked.event.date, one)) {
    return ALREADY_AN_EVENT_THAT_DAY
  }
  Object.assign(one, checked.event, { status })
  return { status: 200, body: goals(inputs, sportScene, history) }
}

/**
 * A marker goal's target, checked by its threshold's own rule as the server
 * checks it: the form of the number, then the bounds, in the server's
 * sentences. Null when it can be.
 */
function targetRefusal(marker: GoalMarker, value: number): string | null {
  const words = THRESHOLD_WORDS[marker]
  const bounds = GOAL_BOUNDS.markers.find((one) => one.marker === marker)!
  const form = words.half
    ? `${words.name} is a whole or a half number of seconds ${words.unit}`
    : `${words.name} is a whole number of ${words.pace ? `seconds ${words.unit}` : words.unit}`
  if (!Number.isFinite(value)) return form
  if (
    words.half ? value * 2 !== Math.trunc(value * 2) : !Number.isInteger(value)
  ) {
    return form
  }
  if (value < bounds.lowest || value > bounds.highest) {
    return words.pace
      ? `${words.name} is between ${writePace(bounds.lowest)} and ${writePace(bounds.highest)} ${words.unit}`
      : `${words.name} is between ${bounds.lowest} and ${bounds.highest} ${words.unit}`
  }
  return null
}

/** What was sent for a marker goal, checked as the server checks it: the first fault's sentence, or the goal. */
function checkedMarker(
  body: unknown,
):
  | { refused: { status: number; body: unknown } }
  | { marker: Omit<StoredMarker, 'id' | 'status' | 'made'> } {
  const said = body as {
    type?: unknown
    marker?: unknown
    date?: unknown
    focus_weeks?: unknown
    target?: unknown
    target_pace?: unknown
  } | null
  // The framework's own answer to a body it cannot read: a list, no sentence.
  const unreadable = {
    refused: { status: 422, body: { detail: [{ msg: 'Not a marker goal' }] } },
  }
  const absent = (field: unknown) => field === undefined || field === null
  if (
    said === null ||
    said.type !== 'marker' ||
    typeof said.marker !== 'string' ||
    !(said.marker in MARKER_SPORTS) ||
    typeof said.date !== 'string' ||
    !A_DAY.test(said.date) ||
    !(absent(said.focus_weeks) || Number.isInteger(said.focus_weeks)) ||
    !(absent(said.target) || typeof said.target === 'number') ||
    !(absent(said.target_pace) || typeof said.target_pace === 'string')
  ) {
    return unreadable
  }
  const marker = said.marker as GoalMarker
  const pace = marker !== 'ftp'
  // A target in the other field than its own.
  if (pace ? !absent(said.target) : !absent(said.target_pace)) {
    return unreadable
  }
  const refuse = (detail: string) => ({
    refused: { status: 422, body: { detail } },
  })
  if (said.date < dayBefore(0)) {
    return refuse("A marker goal's test cannot be on a day that has passed")
  }
  if (said.date > dayBefore(-GOAL_LAST_DAY_AHEAD)) {
    return refuse("A marker goal's test can be at most two years ahead")
  }
  const { min, max, default: none } = GOAL_BOUNDS.focus_weeks
  const weeks = absent(said.focus_weeks) ? none : (said.focus_weeks as number)
  if (weeks < min || weeks > max) {
    return refuse('A focus block lasts 6, 7 or 8 weeks')
  }
  let target: number | null = null
  if (typeof said.target_pace === 'string') {
    const half = marker === 'css'
    target = readPace(said.target_pace, half)
    if (target === null) return refuse(half ? CSS_FORM : PACE_FORM)
  } else if (typeof said.target === 'number') {
    target = said.target
  }
  if (target !== null) {
    const refusal = targetRefusal(marker, target)
    if (refusal !== null) return refuse(refusal)
  }
  return {
    marker: { marker, date: said.date, focus_weeks: weeks, target },
  }
}

const sameMarker = (
  one: StoredMarker,
  said: Omit<StoredMarker, 'id' | 'status' | 'made'>,
) =>
  one.marker === said.marker &&
  one.date === said.date &&
  one.focus_weeks === said.focus_weeks &&
  one.target === said.target

function setMarkerGoal(
  body: unknown,
  inputs: Inputs,
  sportScene: SportScene,
  history: History,
): { status: number; body: unknown } {
  const checked = checkedMarker(body)
  if ('refused' in checked) return checked.refused
  // The same marker goal as one in force writes nothing: safe to send twice.
  // Nothing else stands in its way.
  if (
    markersOf(inputs).some(
      (one) => stateOf(one) === 'in_force' && sameMarker(one, checked.marker),
    )
  ) {
    return { status: 200, body: goals(inputs, sportScene, history) }
  }
  eventsMade += 1
  markersOf(inputs).push({
    ...checked.marker,
    id: `019a8f2e-0000-7000-8000-${String(eventsMade).padStart(12, '0')}`,
    status: 'active',
    made: eventsMade,
  })
  return { status: 200, body: goals(inputs, sportScene, history) }
}

function changeMarkerGoal(
  id: string,
  body: unknown,
  inputs: Inputs,
  sportScene: SportScene,
  history: History,
): { status: number; body: unknown } {
  const one = markersOf(inputs).find((each) => each.id === id)
  if (!one) return { status: 404, body: { detail: 'There is no such goal' } }
  const status = (body as { status?: unknown } | null)?.status
  if (status !== 'active' && status !== 'set_aside') {
    return {
      status: 422,
      body: { detail: [{ msg: 'Not a marker goal as changed' }] },
    }
  }
  // On record once its day has passed: it stays as it was.
  if (one.date < dayBefore(0)) {
    return { status: 409, body: { detail: "This goal's test day has passed" } }
  }
  const checked = checkedMarker(body)
  if ('refused' in checked) return checked.refused
  // No goal in force stands in its way, taken back or not. A scene's note
  // stands for its test week as made: another day or block has none here.
  const moved =
    one.date !== checked.marker.date ||
    one.focus_weeks !== checked.marker.focus_weeks
  Object.assign(one, checked.marker, { status })
  if (moved) one.test_week_note = null
  return { status: 200, body: goals(inputs, sportScene, history) }
}

// --- availability ------------------------------------------------------------------------------

/**
 * The weekly template and its limits, under the same scenes as the goals:
 *
 *   (none), set   an invented week: a day with two windows, one for the swim
 *                 only, others for any sport, days with none; at most 2
 *                 sessions a day and 9 hours a week
 *   earlier       the same week, at most 1 session a day and no weekly hours
 *   first         an athlete with an empty week and the defaults
 *   none          no athlete yet
 *
 * Each scene keeps its week while this server runs. The rules are roughly the
 * server's, with its sentences, so that a refusal can be looked at. Standing in
 * for the server, it adds up the windows and orders them itself.
 */

const WEEKDAYS: Weekday[] = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']

const WEEKDAY_NAMES: Record<Weekday, string> = {
  mon: 'Monday',
  tue: 'Tuesday',
  wed: 'Wednesday',
  thu: 'Thursday',
  fri: 'Friday',
  sat: 'Saturday',
  sun: 'Sunday',
}

const WINDOW_SPORTS: WindowSport[] = ['bike', 'run', 'swim']

/** The week and its limits as this stand-in keeps them. */
interface StoredWeek {
  week: AvailabilityDay[]
  max_sessions_per_day: 1 | 2
  /** Minutes, as the server keeps them. */
  weekly_minutes_max: number | null
}

const emptyWeek = (): AvailabilityDay[] =>
  WEEKDAYS.map((day) => ({ day, windows: [] }))

/** A window for any sport all day long on every day (`under-way`). */
const openWeek = (): AvailabilityDay[] =>
  WEEKDAYS.map((day) => ({
    day,
    windows: [{ start: '06:00', end: '21:00', sports: null }],
  }))

const inventedWeek = (): AvailabilityDay[] => [
  {
    day: 'mon',
    windows: [
      { start: '06:15', end: '07:15', sports: null },
      { start: '18:00', end: '19:30', sports: ['bike'] },
    ],
  },
  {
    day: 'tue',
    windows: [{ start: '12:30', end: '13:15', sports: ['swim'] }],
  },
  { day: 'wed', windows: [] },
  {
    day: 'thu',
    windows: [{ start: '06:00', end: '07:30', sports: ['bike', 'run'] }],
  },
  { day: 'fri', windows: [] },
  {
    day: 'sat',
    windows: [{ start: '07:30', end: '11:30', sports: null }],
  },
  {
    day: 'sun',
    windows: [{ start: '09:00', end: '10:30', sports: ['run'] }],
  },
]

function freshWeek(inputs: Inputs): StoredWeek {
  switch (inputs) {
    case 'set':
    case 'triathlon':
      return {
        week: inventedWeek(),
        max_sessions_per_day: 2,
        weekly_minutes_max: 540,
      }
    case 'under-way':
      return {
        week: openWeek(),
        max_sessions_per_day: 2,
        weekly_minutes_max: null,
      }
    case 'closed-day': {
      // Today's weekday closed: the window of every other day stays.
      const closed = WEEKDAYS[(startOf(dayBefore(0)) / DAY_MS + 3) % 7]
      return {
        week: openWeek().map((one) =>
          one.day === closed ? { day: one.day, windows: [] } : one,
        ),
        max_sessions_per_day: 2,
        weekly_minutes_max: null,
      }
    }
    case 'earlier':
      return {
        week: inventedWeek(),
        max_sessions_per_day: 1,
        weekly_minutes_max: null,
      }
    default:
      return {
        week: emptyWeek(),
        max_sessions_per_day: 2,
        weekly_minutes_max: null,
      }
  }
}

const storedWeeks = new Map<Inputs, StoredWeek>()

function weekOf(inputs: Inputs): StoredWeek {
  let found = storedWeeks.get(inputs)
  if (!found) {
    found = freshWeek(inputs)
    storedWeeks.set(inputs, found)
  }
  return found
}

const AVAILABILITY_BOUNDS: Availability['bounds'] = {
  weekly_hours_max: { min: 1, max: 40 },
  window_minutes_min: 15,
  windows_per_day_max: 4,
}

/** "06:15" as minutes from midnight. */
const minutesOf = (time: string) =>
  Number(time.slice(0, 2)) * 60 + Number(time.slice(3, 5))

function availability(inputs: Inputs, history: History): Availability {
  if (!hasAthlete(inputs, history)) {
    return {
      timezone: null,
      week: emptyWeek(),
      max_sessions_per_day: 2,
      weekly_hours_max: null,
      windows_seconds: 0,
      bounds: AVAILABILITY_BOUNDS,
    }
  }
  const stored = weekOf(inputs)
  const minutes = stored.week
    .flatMap((day) => day.windows)
    .reduce((sum, one) => sum + minutesOf(one.end) - minutesOf(one.start), 0)
  return {
    timezone: 'Europe/Lisbon',
    week: stored.week,
    max_sessions_per_day: stored.max_sessions_per_day,
    weekly_hours_max:
      stored.weekly_minutes_max === null
        ? null
        : stored.weekly_minutes_max / 60,
    windows_seconds: minutes * 60,
    bounds: AVAILABILITY_BOUNDS,
  }
}

const A_CLOCK_TIME = /^([01]\d|2[0-3]):[0-5]\d$/

/** Whether a body is a week at all, as the framework would read it; it says no sentence otherwise. */
function isWeek(said: unknown): said is AvailabilitySent {
  const sent = said as Partial<AvailabilitySent> | null
  if (sent === null || typeof sent !== 'object') return false
  if (sent.max_sessions_per_day !== 1 && sent.max_sessions_per_day !== 2) {
    return false
  }
  if (
    sent.weekly_hours_max !== null &&
    typeof sent.weekly_hours_max !== 'number'
  ) {
    return false
  }
  if (!Array.isArray(sent.week) || sent.week.length !== WEEKDAYS.length) {
    return false
  }
  if (!WEEKDAYS.every((day) => sent.week?.some((one) => one.day === day))) {
    return false
  }
  return sent.week.every(
    (one) =>
      Array.isArray(one.windows) &&
      one.windows.every(
        (window) =>
          A_CLOCK_TIME.test(window.start) &&
          A_CLOCK_TIME.test(window.end) &&
          (window.sports === null ||
            (Array.isArray(window.sports) &&
              window.sports.every((sport) => WINDOW_SPORTS.includes(sport)) &&
              new Set(window.sports).size === window.sports.length)),
      ),
  )
}

/** The first fault of one day's windows, as the tail of the server's sentence. */
function dayFault(windows: AvailabilityDay['windows']): string | null {
  if (windows.length > AVAILABILITY_BOUNDS.windows_per_day_max) {
    return 'a day can have at most 4 windows'
  }
  for (const one of windows) {
    const length = minutesOf(one.end) - minutesOf(one.start)
    if (length <= 0) return 'a window has to end after it starts'
    if (length < AVAILABILITY_BOUNDS.window_minutes_min) {
      return 'a window has to be at least 15 minutes long'
    }
    if (one.sports !== null && one.sports.length === 0) {
      return 'a window that names sports has to name at least one'
    }
  }
  const byStart = [...windows].sort((a, b) => a.start.localeCompare(b.start))
  for (let index = 1; index < byStart.length; index += 1) {
    if (byStart[index]!.start < byStart[index - 1]!.end) {
      return 'two windows overlap'
    }
  }
  return null
}

function saveWeek(
  body: unknown,
  inputs: Inputs,
  history: History,
): { status: number; body: unknown } {
  if (!hasAthlete(inputs, history)) return NO_ATHLETE
  if (!isWeek(body)) {
    // The framework's own answer to a body it cannot read: a list, no sentence.
    return { status: 422, body: { detail: [{ msg: 'Not a week' }] } }
  }
  const refuse = (detail: string) => ({ status: 422, body: { detail } })
  const windowsOn = (day: Weekday) =>
    body.week.find((one) => one.day === day)?.windows ?? []
  for (const day of WEEKDAYS) {
    const fault = dayFault(windowsOn(day))
    if (fault !== null) return refuse(`On ${WEEKDAY_NAMES[day]}, ${fault}`)
  }
  const hours = body.weekly_hours_max
  if (
    hours !== null &&
    !(hours >= 1 && hours <= 40 && Number.isInteger(hours * 2))
  ) {
    return refuse('The weekly hours have to be between 1 and 40, in half hours')
  }
  const stored = weekOf(inputs)
  stored.week = WEEKDAYS.map((day) => ({
    day,
    windows: [...windowsOn(day)]
      .sort((a, b) => a.start.localeCompare(b.start))
      .map((one) => ({
        start: one.start,
        end: one.end,
        sports:
          one.sports === null
            ? null
            : WINDOW_SPORTS.filter((sport) => one.sports?.includes(sport)),
      })),
  }))
  stored.max_sessions_per_day = body.max_sessions_per_day
  stored.weekly_minutes_max = hours === null ? null : Math.round(hours * 60)
  return { status: 200, body: availability(inputs, history) }
}

// --- single days -------------------------------------------------------------------------------

/**
 * The single days that differ from the week, under the same scenes, from the
 * same today as the goals:
 *
 *   (none), set   three invented days from today on: one not available, one
 *                 with two windows, one with a window for the bike only
 *   earlier       one day, with one window
 *   first         no day
 *   none          no athlete yet: no today, no last day, no day, and both
 *                 writes refused
 *
 * Each scene keeps its days while this server runs. The rules are roughly the
 * server's, with its sentences in its order, so that each refusal can be
 * looked at: a day that has passed, a day more than 365 days ahead, then the
 * window faults of the week, said on their own.
 */

const OVERRIDE_DAYS_AHEAD = 365

function freshOverrides(inputs: Inputs): AvailabilityOverride[] {
  switch (inputs) {
    case 'set':
    case 'triathlon':
      return [
        { date: dayBefore(-3), windows: [] },
        {
          date: dayBefore(-10),
          windows: [
            { start: '06:30', end: '07:30', sports: ['run'] },
            { start: '17:00', end: '19:00', sports: null },
          ],
        },
        {
          date: dayBefore(-24),
          windows: [{ start: '08:00', end: '12:30', sports: ['bike'] }],
        },
      ]
    case 'earlier':
      return [
        {
          date: dayBefore(-6),
          windows: [{ start: '12:00', end: '13:00', sports: ['swim'] }],
        },
      ]
    default:
      return []
  }
}

const storedOverrides = new Map<Inputs, AvailabilityOverride[]>()

function overridesOf(inputs: Inputs): AvailabilityOverride[] {
  let found = storedOverrides.get(inputs)
  if (!found) {
    found = freshOverrides(inputs)
    storedOverrides.set(inputs, found)
  }
  return found
}

function overrides(inputs: Inputs, history: History): AvailabilityOverrides {
  if (!hasAthlete(inputs, history)) {
    return { today: null, last_day: null, overrides: [] }
  }
  const today = dayBefore(0)
  return {
    today,
    last_day: dayBefore(-OVERRIDE_DAYS_AHEAD),
    // From today on, oldest first; the days before stay kept and are not listed.
    overrides: overridesOf(inputs)
      .filter((one) => one.date >= today)
      .sort((a, b) => a.date.localeCompare(b.date)),
  }
}

const AN_OVERRIDE = /^(PUT|DELETE) \/api\/v1\/availability\/overrides\/([^/]+)$/

/** Whether a body is a day's windows at all, as the framework would read it; it says no sentence otherwise. */
function isDayWindows(
  said: unknown,
): said is { windows: AvailabilityDay['windows'] } {
  const sent = said as { windows?: unknown } | null
  if (sent === null || typeof sent !== 'object') return false
  return isWeek({
    week: WEEKDAYS.map((day) => ({
      day,
      windows: day === 'mon' ? sent.windows : [],
    })),
    max_sessions_per_day: 2,
    weekly_hours_max: null,
  })
}

/** "a window has to end after it starts" said on its own: "A window has to end after it starts". */
const onItsOwn = (tail: string) =>
  tail.slice(0, 1).toUpperCase() + tail.slice(1)

function changeOverride(
  method: string,
  date: string,
  body: unknown,
  inputs: Inputs,
  history: History,
): { status: number; body: unknown } {
  if (!hasAthlete(inputs, history)) return NO_ATHLETE
  const notADay = { status: 422, body: { detail: [{ msg: 'Not a day' }] } }
  if (!A_DAY.test(date) || Number.isNaN(Date.parse(date))) return notADay
  if (method === 'PUT' && !isDayWindows(body)) {
    return { status: 422, body: { detail: [{ msg: 'Not a list of windows' }] } }
  }
  const refuse = (detail: string) => ({ status: 422, body: { detail } })
  if (date < dayBefore(0)) {
    return refuse('A day that has passed cannot be changed')
  }
  const stored = overridesOf(inputs)
  const kept = stored.filter((one) => one.date !== date)
  if (method === 'DELETE') {
    // A day with nothing of its own changes nothing, and still answers.
    stored.splice(0, stored.length, ...kept)
    return { status: 200, body: overrides(inputs, history) }
  }
  if (date > dayBefore(-OVERRIDE_DAYS_AHEAD)) {
    return refuse('A day can be set at most 365 days ahead')
  }
  const { windows } = body as { windows: AvailabilityDay['windows'] }
  const fault = dayFault(windows)
  if (fault !== null) return refuse(onItsOwn(fault))
  stored.splice(0, stored.length, ...kept, {
    date,
    windows: [...windows]
      .sort((a, b) => a.start.localeCompare(b.start))
      .map((one) => ({
        start: one.start,
        end: one.end,
        sports:
          one.sports === null
            ? null
            : WINDOW_SPORTS.filter((sport) => one.sports?.includes(sport)),
      })),
  })
  return { status: 200, body: overrides(inputs, history) }
}

// --- preferences -------------------------------------------------------------------------------

/**
 * The athlete's preferences, under the same scenes:
 *
 *   (none), set   the long ride on Saturday, rest on Monday, the long run on
 *                 Thursday, easy rides on the trainer, a brick on
 *                 Saturday: bike, then run, and a split of 45, 35 and 20
 *                 percent for the bike, the run and the swim
 *   earlier       the long ride on Sunday, rest on Friday, no day for the long
 *                 run, easy rides outdoors, a split of 60 and 40 percent for
 *                 the bike and the run: under `sports=all`, which names three
 *                 sports, it is shown and said not to be read
 *                 (`/settings?inputs=earlier&sports=all`)
 *   first         the defaults: no day for any, easy rides on the trainer,
 *                 no brick, no split
 *   none          no athlete yet: the defaults, and the write refused
 *
 * Settings shows the long run's day only when the profile names the run: with
 * `sports=all` or `sports=confirmed` in the address. Under the bike alone it is
 * kept, and sent back unchanged. The bricks are shown only when the profile
 * names two sports or more, as under `sports=all` (`/settings?sports=all`
 * shows the three sports and the stored brick); otherwise they too are kept.
 *
 * Each scene keeps its preferences while this server runs, and refuses what
 * the server refuses, in its sentences and in its order: the long ride and the
 * rest day on one day, then the long run on the rest day, on the long ride's
 * day and on the day after the long ride (Sunday's being Monday), then a brick
 * on the rest day, one on the long ride's day with no ride, and one on the long
 * run's day that is not a swim and then a run, then a double threshold day on
 * the rest day, on the long ride's day, on the long run's day and on a brick's
 * day, then a split off the steps of
 * 5 (or not whole), with a share below 10, or not adding up to 100. As on the
 * server, a body without the long run's day, the bricks, the split or the
 * double threshold days means none. No scene stores a double threshold day and
 * none offers them yet: the screen does not show them, and sends them back. The split is read when it names exactly the profile's sports (all
 * three under `sports=all`), and the form starts from the server's shares of
 * the profile's sports on the steps. The split's part is shown, like the
 * bricks, only when the profile names two sports or more; otherwise the form
 * sends the split back as stored. The triathlon scene's preferences are the
 * set scene's.
 */

const DEFAULT_PREFERENCES: PreferencesSent = {
  long_ride_day: null,
  rest_day: null,
  easy_rides: 'trainer',
  long_run_day: null,
  bricks: {},
  split: null,
  doubles: [],
}

function freshPreferences(inputs: Inputs): PreferencesSent {
  switch (inputs) {
    case 'set':
    case 'triathlon':
      return {
        long_ride_day: 'sat',
        rest_day: 'mon',
        easy_rides: 'trainer',
        long_run_day: 'thu',
        bricks: { sat: 'bike_run' },
        split: { bike: 45, run: 35, swim: 20 },
        doubles: [],
      }
    case 'earlier':
      return {
        long_ride_day: 'sun',
        rest_day: 'fri',
        easy_rides: 'outdoor',
        long_run_day: null,
        bricks: {},
        split: { bike: 60, run: 40 },
        doubles: [],
      }
    default:
      return { ...DEFAULT_PREFERENCES }
  }
}

const storedPreferences = new Map<string, PreferencesSent>()

/**
 * The preferences stored under an inputs scene, kept apart under the `double`
 * plan scene, where Tuesday and Thursday are double threshold days.
 */
function preferencesOf(inputs: Inputs, planScene: PlanScene): PreferencesSent {
  const key = planScene === 'double' ? `${inputs} double` : inputs
  let found = storedPreferences.get(key)
  if (!found) {
    found = freshPreferences(inputs)
    if (planScene === 'double') found = { ...found, doubles: ['tue', 'thu'] }
    storedPreferences.set(key, found)
  }
  return found
}

/**
 * What the form starts from with no split, by the profile's sports: what the
 * server answers, the planner's 50, 30 and 20 rescaled and put on the steps.
 */
const SPLIT_STARTS: Record<string, SplitShare[]> = {
  bike: [{ sport: 'bike', percent: 100 }],
  run: [{ sport: 'run', percent: 100 }],
  swim: [{ sport: 'swim', percent: 100 }],
  'bike run': [
    { sport: 'bike', percent: 65 },
    { sport: 'run', percent: 35 },
  ],
  'bike swim': [
    { sport: 'bike', percent: 70 },
    { sport: 'swim', percent: 30 },
  ],
  'run swim': [
    { sport: 'run', percent: 60 },
    { sport: 'swim', percent: 40 },
  ],
  'bike run swim': [
    { sport: 'bike', percent: 50 },
    { sport: 'run', percent: 30 },
    { sport: 'swim', percent: 20 },
  ],
}

function preferences(
  inputs: Inputs,
  sportScene: SportScene,
  history: History,
  planScene: PlanScene,
): Preferences {
  const rules = { split_rules: { step: 5, least: 10 } }
  if (!hasAthlete(inputs, history)) {
    return {
      athlete: false,
      ...DEFAULT_PREFERENCES,
      split: null,
      split_read: false,
      ...rules,
      split_start: [],
      doubles_offered: false,
    }
  }
  const stored = preferencesOf(inputs, planScene)
  const sports = profile(inputs, sportScene, history).sports
  // The stored split in the order bike, run, swim, as the server answers it.
  const split =
    stored.split === null
      ? null
      : WINDOW_SPORTS.flatMap((sport) => {
          const percent = stored.split?.[sport]
          return percent === undefined ? [] : [{ sport, percent }]
        })
  return {
    athlete: true,
    ...stored,
    split,
    split_read:
      split !== null &&
      split.map(({ sport }) => sport).join(' ') === sports.join(' '),
    ...rules,
    split_start: SPLIT_STARTS[sports.join(' ')] ?? [],
    // Offered under the `double` plan scene alone, as if the methodology
    // chosen planned them; under every other scene, as before.
    doubles_offered: planScene === 'double',
  }
}

const isDayOrNone = (day: unknown) =>
  day === null || WEEKDAYS.includes(day as Weekday)

/** The day after a weekday; Sunday's is Monday. */
const dayAfter = (day: Weekday): Weekday =>
  WEEKDAYS[(WEEKDAYS.indexOf(day) + 1) % WEEKDAYS.length]!

const BRICK_KINDS: BrickKind[] = [
  'bike_run',
  'swim_bike',
  'swim_run',
  'swim_bike_run',
]

/** Whether a body's bricks are an object of weekday to kind, as the server takes. */
const areBricks = (bricks: unknown) =>
  bricks !== null &&
  typeof bricks === 'object' &&
  !Array.isArray(bricks) &&
  Object.entries(bricks).every(
    ([day, kind]) =>
      WEEKDAYS.includes(day as Weekday) &&
      BRICK_KINDS.includes(kind as BrickKind),
  )

/** The bricks Monday first, as the server stores and answers them. */
const bricksInOrder = (bricks: Bricks): Bricks =>
  Object.fromEntries(
    WEEKDAYS.flatMap((day) => {
      const kind = bricks[day]
      return kind === undefined ? [] : [[day, kind]]
    }),
  )

/** Whether a body's double threshold days are a list of weekdays, as the server takes. */
const areDays = (days: unknown) =>
  Array.isArray(days) && days.every((day) => WEEKDAYS.includes(day as Weekday))

/** The double threshold days Monday first and each once, as the server stores them. */
const daysInOrder = (days: Weekday[]): Weekday[] =>
  WEEKDAYS.filter((day) => days.includes(day))

/** Whether a body's split is null or an object of sport to number, as the server takes. */
const isSplitOrNone = (split: unknown) =>
  split === null ||
  (typeof split === 'object' &&
    !Array.isArray(split) &&
    Object.entries(split).every(
      ([sport, share]) =>
        WINDOW_SPORTS.includes(sport as WindowSport) &&
        typeof share === 'number',
    ))

/** The server's refusal of a split, the first that applies, or null. */
function refusalOfSplit(split: PreferencesSent['split']): string | null {
  if (split === null) return null
  const shares = Object.values(split)
  if (!shares.every((share) => Number.isInteger(share) && share % 5 === 0)) {
    return "A sport's share is not on the split's steps"
  }
  if (shares.some((share) => share < 10)) {
    return "A sport's share is below the least a sport keeps"
  }
  if (shares.reduce((sum, share) => sum + share, 0) !== 100) {
    return 'The shares of the split do not add up to the whole week'
  }
  return null
}

/** The server's refusal of the days, the first that applies, or null. */
function refusalOfDays(said: PreferencesSent): string | null {
  const { long_ride_day, rest_day, long_run_day } = said
  if (long_ride_day !== null && long_ride_day === rest_day) {
    return 'The long ride and the rest day cannot be the same day'
  }
  if (long_run_day !== null) {
    if (long_run_day === rest_day) {
      return 'The long run and the rest day cannot be the same day'
    }
    if (long_run_day === long_ride_day) {
      return 'The long run and the long ride cannot be the same day'
    }
    if (long_ride_day !== null && long_run_day === dayAfter(long_ride_day)) {
      return 'The long run cannot be the day after the long ride'
    }
  }
  // Each rule on every brick before the next rule, as on the server.
  const bricks = Object.entries(said.bricks) as [Weekday, BrickKind][]
  if (bricks.some(([day]) => day === rest_day)) {
    return 'A brick cannot be on the rest day'
  }
  if (
    bricks.some(
      ([day, kind]) => day === long_ride_day && !kind.includes('bike'),
    )
  ) {
    return "A brick on the long ride's day must have a ride in it"
  }
  if (
    bricks.some(([day, kind]) => day === long_run_day && kind !== 'swim_run')
  ) {
    return "A brick on the long run's day must be a swim and then a run"
  }
  // Each rule on every double threshold day before the next, as on the server.
  const doubles = said.doubles
  if (rest_day !== null && doubles.includes(rest_day)) {
    return 'A double threshold day cannot be on the rest day'
  }
  if (long_ride_day !== null && doubles.includes(long_ride_day)) {
    return "A double threshold day cannot be on the long ride's day"
  }
  if (long_run_day !== null && doubles.includes(long_run_day)) {
    return "A double threshold day cannot be on the long run's day"
  }
  if (bricks.some(([day]) => doubles.includes(day))) {
    return "A double threshold day cannot be on a brick's day"
  }
  return null
}

function savePreferences(
  body: unknown,
  inputs: Inputs,
  sportScene: SportScene,
  history: History,
  planScene: PlanScene,
): { status: number; body: unknown } {
  if (!hasAthlete(inputs, history)) return NO_ATHLETE
  const sent = body as Partial<PreferencesSent> | null
  if (
    sent === null ||
    typeof sent !== 'object' ||
    !isDayOrNone(sent.long_ride_day) ||
    !isDayOrNone(sent.rest_day) ||
    (sent.easy_rides !== 'trainer' && sent.easy_rides !== 'outdoor') ||
    !(sent.long_run_day === undefined || isDayOrNone(sent.long_run_day)) ||
    !(sent.bricks === undefined || areBricks(sent.bricks)) ||
    !(sent.split === undefined || isSplitOrNone(sent.split)) ||
    !(sent.doubles === undefined || areDays(sent.doubles))
  ) {
    // The framework's own answer to a body it cannot read: a list, no sentence.
    return { status: 422, body: { detail: [{ msg: 'Not preferences' }] } }
  }
  const said: PreferencesSent = {
    long_ride_day: sent.long_ride_day ?? null,
    rest_day: sent.rest_day ?? null,
    easy_rides: sent.easy_rides,
    // Absent is none, as on the server.
    long_run_day: sent.long_run_day ?? null,
    bricks: bricksInOrder(sent.bricks ?? {}),
    split: sent.split ?? null,
    doubles: daysInOrder(sent.doubles ?? []),
  }
  // The split after the days, the bricks and the double threshold days, as
  // on the server.
  const refusal = refusalOfDays(said) ?? refusalOfSplit(said.split)
  if (refusal !== null) {
    return { status: 422, body: { detail: refusal } }
  }
  storedPreferences.set(
    planScene === 'double' ? `${inputs} double` : inputs,
    said,
  )
  return {
    status: 200,
    body: preferences(inputs, sportScene, history, planScene),
  }
}

// --- profile -----------------------------------------------------------------------------------

/**
 * The athlete's profile, under the same scenes: the invented athlete
 * practices the bike, or all three under `sports=all` and `sports=confirmed`
 * (see the thresholds), in the time zone of the week's windows; with no athlete
 * (`inputs=none`, or `history=first` before an import) there is no time zone,
 * no sport, and a save is refused in the server's sentence. The invented
 * athlete's heart-rate weighting is 1.67 under `sports=confirmed` and none
 * otherwise, and the two numbers that mark a workout are 30 °C and 1,800 m.
 *
 * Each scene keeps the sports, the weighting and the two numbers saved while
 * this server runs. A save is held to what the server takes: exactly `sports`,
 * one to three of bike, run and swim, each once, `hr_weighting`, 1.67, 1.92 or
 * null, and the two numbers, each null or a whole number in its bounds, refused
 * in the server's sentences; the sports are stored, and answered, in the order bike, run, swim. As on
 * the server, a body it cannot take is refused first, and only a body it could
 * take is refused for want of an athlete.
 */

// By the scene of the inputs and that of the sports (`sports=`), whose
// athlete practices all three with `all` and `confirmed`.
const storedSports = new Map<string, PracticedSport[]>()
const storedWeightings = new Map<string, HrWeighting | null>()
const storedNumbers = new Map<string, ConditionNumbers>()
const HR_WEIGHTINGS: (HrWeighting | null)[] = [1.67, 1.92, null]
const NUMBERS_SET: ConditionNumbers = { hot_from_c: 30, altitude_from_m: 1800 }

/** The two numbers with their bounds and the server's sentences, in the order it checks them. */
const NUMBER_BOUNDS = [
  {
    of: 'hot_from_c',
    least: -40,
    most: 60,
    sentence:
      'The temperature a session counts as hot from is a whole number from -40 to 60',
  },
  {
    of: 'altitude_from_m',
    least: 1,
    most: 9000,
    sentence:
      'The altitude a session counts as at altitude from is a whole number from 1 to 9000',
  },
] as const

function profile(
  inputs: Inputs,
  sportScene: SportScene,
  history: History,
): Profile {
  if (!hasAthlete(inputs, history)) {
    return {
      timezone: null,
      sports: [],
      hr_weighting: null,
      hot_from_c: null,
      altitude_from_m: null,
    }
  }
  const key = `${inputs} ${sportScene}`
  return {
    timezone: 'Europe/Lisbon',
    sports:
      storedSports.get(key) ??
      (sportScene === 'bike' ? ['bike'] : ['bike', 'run', 'swim']),
    hr_weighting: storedWeightings.has(key)
      ? (storedWeightings.get(key) ?? null)
      : sportScene === 'confirmed'
        ? 1.67
        : null,
    ...(storedNumbers.get(key) ?? NUMBERS_SET),
  }
}

/** Whether the athlete of these scenes chose a heart-rate weighting. */
const weightingSet = (
  inputs: Inputs,
  sportScene: SportScene,
  history: History,
) => profile(inputs, sportScene, history).hr_weighting !== null

function saveProfile(
  body: unknown,
  inputs: Inputs,
  sportScene: SportScene,
  history: History,
): { status: number; body: unknown } {
  const sent = body as { sports?: unknown; hr_weighting?: unknown } | null
  const sports = sent?.sports
  const weighting = sent?.hr_weighting
  const numbers = sent as ConditionNumbers | null
  const isNumber = (value: unknown) =>
    value === null || typeof value === 'number'
  if (
    sent === null ||
    typeof sent !== 'object' ||
    Object.keys(sent).length !== 4 ||
    !isNumber(numbers?.hot_from_c) ||
    !isNumber(numbers?.altitude_from_m) ||
    !HR_WEIGHTINGS.includes(weighting as HrWeighting | null) ||
    !Array.isArray(sports) ||
    sports.length === 0 ||
    !sports.every((one) => WINDOW_SPORTS.includes(one as WindowSport)) ||
    new Set(sports).size !== sports.length
  ) {
    // The framework's own answer to a body it cannot take: a list, no sentence.
    return { status: 422, body: { detail: [{ msg: 'Not sports' }] } }
  }
  // As the server does: no athlete is said before a number that cannot be.
  if (!hasAthlete(inputs, history)) return NO_ATHLETE
  const { hot_from_c, altitude_from_m } = sent as ConditionNumbers
  const said = { hot_from_c, altitude_from_m }
  const refused = NUMBER_BOUNDS.find(({ of, least, most }) => {
    const value = said[of]
    return (
      value !== null &&
      !(Number.isInteger(value) && value >= least && value <= most)
    )
  })
  if (refused) return { status: 422, body: { detail: refused.sentence } }
  storedNumbers.set(`${inputs} ${sportScene}`, said)
  storedSports.set(
    `${inputs} ${sportScene}`,
    WINDOW_SPORTS.filter((one) => sports.includes(one)),
  )
  storedWeightings.set(
    `${inputs} ${sportScene}`,
    weighting as HrWeighting | null,
  )
  return { status: 200, body: profile(inputs, sportScene, history) }
}

// --- methodologies -----------------------------------------------------------------------------

/**
 * Scenes of the athlete's methodology, so that each state of the Methodology
 * section can be looked at without a restart. Open Settings with one in the
 * address, `/settings?methodology=chosen#methodology`; it is read like
 * `inputs=` and goes with any of the other scenes. Under a scene with no
 * athlete (`inputs=none`, or `history=first` before an import) there is none
 * chosen and a choice is refused in the server's sentence.
 *
 *   (none), none  nothing chosen yet
 *   chosen        Polarized 80/20 chosen
 *   gone          a methodology chosen before that is no longer installed
 *   not-meant     Long distance chosen, meant for a half or a
 *                 full distance triathlon, with a goal it is not meant for:
 *                 Settings' Methodology and Planning's Generate say the
 *                 server's warning (`not_meant_for_goal`), and nothing is
 *                 refused (best as `/settings?methodology=not-meant` and
 *                 `/planning?methodology=not-meant`)
 *
 * With no `methodology=` in the address, the `double` plan scene has
 * Norwegian chosen, since it offers the double threshold days on
 * Settings (a scene of its own, `norwegian`, not named in an address), and
 * the `long-distance` plan scene Long distance, whose goal is a
 * half distance triathlon, so no warning (`long-distance`, not named either).
 * Under every other scene the goal is not a half or a full distance
 * triathlon: whichever scene chooses Long distance on Settings
 * then has the warning, on Settings and on Planning.
 *
 * Five methodologies are installed. Three stand for files of the server and
 * say what those say, word for word, so that `words.json` words them:
 * Polarized 80/20, Norwegian and Long distance. Their sources are a few of
 * those files' own, and their numbers and their shapes are invented. Made-up
 * hills and Made-up sweet spot are invented whole, and stay in English but
 * for a rule they share with those.
 * Each scene keeps its choice while this server runs; an id that is not
 * installed is refused as on the server.
 */
const METHODOLOGY_SCENES = ['none', 'chosen', 'gone', 'not-meant'] as const
type MethodologyScene =
  (typeof METHODOLOGY_SCENES)[number] | 'norwegian' | 'long-distance'

function methodologySceneOf(referer: string | undefined): MethodologyScene {
  if (referer === undefined) return 'none'
  let asked: string | null = null
  try {
    asked = new URL(referer).searchParams.get('methodology')
  } catch {
    // Not an address: the default scene.
  }
  if (asked === null && planSceneOf(referer) === 'double') return 'norwegian'
  if (asked === null && planSceneOf(referer) === 'long-distance') {
    return 'long-distance'
  }
  return METHODOLOGY_SCENES.find((scene) => scene === asked) ?? 'none'
}

const NOT_INSTALLED = {
  status: 404,
  body: { detail: 'That methodology is not installed' },
}

const zone = (target: number, min: number, max: number) => ({
  target,
  min,
  max,
})

/** The id of the mock's Long distance (step 20 of stage 3). */
const LONG_DISTANCE_ID = 'made_up_long_distance'

/** A key template of Long distance: the file's words, the rest invented. */
const ldKey = (
  id: string,
  name: string,
  description: string,
  sport: MethodologyTemplate['sport'],
  environment: MethodologyTemplate['environment'],
  category: MethodologyTemplate['category'],
  distance: MethodologyTemplate['distance'] = null,
  long = false,
): MethodologyTemplate => ({
  id,
  name,
  description,
  kind: 'key',
  sport,
  environment,
  category,
  hr_ceiling: null,
  distance,
  long,
})

/** Long distance's key templates of every distance. */
const LONG_DISTANCE_GENERAL: MethodologyTemplate[] = [
  ldKey(
    'bike_threshold_intervals',
    'Threshold intervals',
    'Repeats of six to eight minutes just below FTP with two easy minutes between, after a long warm-up. More or longer repeats at each level.\n',
    'bike',
    'trainer',
    'moderate',
  ),
  ldKey(
    'run_tempo_intervals',
    'Tempo intervals',
    'Repeats of ten minutes at a steady pace below threshold with two easy minutes between, after a long warm-up. One more repeat at each level.\n',
    'run',
    'outdoor',
    'moderate',
  ),
  ldKey(
    'swim_css_100s',
    'CSS hundreds',
    'Repeats of one hundred metres at CSS pace with a short easy rest between, after a long warm-up. More repeats at each level.\n',
    'swim',
    'pool',
    'moderate',
  ),
]

/** Long distance's family for the half distance, in the file's order. */
const LONG_DISTANCE_HALF: MethodologyTemplate[] = [
  ldKey(
    'bike_half_durability',
    'Long ride with a late race block',
    'A long easy ride outdoors by heart rate that ends with a block at half distance race effort, then ten easy minutes. Longer at each level.\n',
    'bike',
    'outdoor',
    'moderate',
    'half',
    true,
  ),
  ldKey(
    'run_half_race_pace',
    'Half distance race-pace run',
    'Repeats of ten to fifteen minutes at half distance race pace with two easy minutes between, after a long warm-up. More or longer repeats at each level.\n',
    'run',
    'outdoor',
    'moderate',
    'half',
  ),
  ldKey(
    'swim_half_race_pace',
    'Half distance race-pace swim',
    'Repeats of four hundred metres at half distance race pace with thirty easy seconds between, after a long warm-up. One more repeat at each level.\n',
    'swim',
    'pool',
    'moderate',
    'half',
  ),
  ldKey(
    'bike_half_race_pace',
    'Half distance race-pace ride',
    'Repeats of twelve to twenty minutes at half distance race power with three easy minutes between, after a long warm-up. More or longer repeats at each level.\n',
    'bike',
    'trainer',
    'moderate',
    'half',
  ),
  ldKey(
    'run_half_durability',
    'Long run with a late race block',
    'A long easy run that ends with a block at half distance race pace, then five easy minutes. Longer at each level.\n',
    'run',
    'outdoor',
    'moderate',
    'half',
    true,
  ),
]

/** Long distance's family for the full distance, in the file's order. */
const LONG_DISTANCE_FULL: MethodologyTemplate[] = [
  ldKey(
    'bike_full_durability',
    'Long ride with a late Ironman block',
    'A long easy ride outdoors by heart rate that ends with a block at full distance race effort, then ten easy minutes. Longer at each level.\n',
    'bike',
    'outdoor',
    'moderate',
    'full',
    true,
  ),
  ldKey(
    'run_full_tempo_intervals',
    'Tempo intervals',
    'Repeats of ten minutes at a steady pace below threshold with two easy minutes between, after a long warm-up. One more repeat at each level.\n',
    'run',
    'outdoor',
    'moderate',
    'full',
  ),
]

/**
 * The methodologies this stand-in has installed. Every number of a week is
 * invented. The words of the three that stand for the server's files are those
 * files' own, with the line break their longer texts end in there. So are their
 * sources, a few of each file's: its longest note on what a source backs, one
 * that is only field paths and one with a decimal are among them.
 */
const INSTALLED_METHODOLOGIES: MethodologyDetail[] = [
  {
    id: 'made_up_hills',
    name: 'Made-up hills',
    version: 1,
    summary:
      'An invented methodology built on long climbs at a steady effort, with one hard day a week.',
    sports: ['bike'],
    meant_for: null,
    sha256: 'a1'.repeat(32),
    sources: [
      {
        title: 'An invented guide to climbing',
        author: 'C. Nobody',
        year: 2012,
        url: 'https://example.org/invented-climbing',
        supports: 'intensity_distribution.zones',
      },
    ],
    distribution: {
      basis: 'time_in_zone',
      low: zone(0.7, 0.6, 0.8),
      moderate: zone(0.2, 0.1, 0.3),
      high: zone(0.1, 0.05, 0.15),
      short_week_under_seconds: 12_600,
      short_week_tolerance_seconds: 900,
    },
    key_sessions: {
      per_week_min: 1,
      per_week_max: 1,
      per_sport_max: [{ sport: 'bike', max: 1 }],
      double_days: null,
    },
    templates: [
      {
        id: 'bike_made_up_climbs',
        name: 'Made-up climbs',
        description:
          'Invented long efforts uphill, a little longer at each level.',
        kind: 'key',
        sport: 'bike',
        environment: 'trainer',
        category: 'moderate',
        hr_ceiling: null,
        distance: null,
        long: false,
      },
      {
        id: 'bike_made_up_spin',
        name: 'Made-up easy spin',
        description: 'An invented easy ride on the trainer, by power.',
        kind: 'fill',
        sport: 'bike',
        environment: 'trainer',
        category: 'low',
        hr_ceiling: null,
        distance: null,
        long: false,
      },
    ],
    long_session: [{ sport: 'bike', max_share_of_week: 0.4 }],
    progression:
      'Two weeks of building, each 4% above the build week before it, then one lighter week at 75% of the last build week.',
    rules: [
      {
        rule: 'max_hard_days_in_row',
        invariant: 'W-HARDROW',
        sentence: 'At most one hard day in a row.',
      },
    ],
    phases: [],
  },
  {
    id: 'made_up_polarized',
    name: 'Polarized 80/20',
    version: 3,
    summary:
      'Most training time at low intensity, a small share at high intensity, and as little as possible in between. For the bike, the run and the swim.\n',
    sports: ['bike', 'run', 'swim'],
    meant_for: null,
    sha256: 'b2'.repeat(32),
    sources: [
      {
        title:
          'The road to gold: training and peaking characteristics in the year prior to a gold medal endurance performance',
        author: 'Tønnessen E, Sylta Ø, Haugen TA, Hem E, Svendsen IS, Seiler S',
        year: 2014,
        url: 'https://doi.org/10.1371/journal.pone.0101796',
        supports:
          'intensity_distribution.zones.low; the direction of phases.base.intensity_distribution',
      },
      {
        title:
          'Six weeks of a polarized training-intensity distribution leads to greater physiological and performance adaptations than a threshold model in trained cyclists',
        author:
          "Neal CM, Hunter AM, Brennan L, O'Sullivan A, Hamilton DL, De Vito G, Galloway SDR",
        year: 2013,
        url: 'https://doi.org/10.1152/japplphysiol.00652.2012',
        supports: 'intensity_distribution.zones.moderate; phases.build.weeks',
      },
      {
        title:
          'Adaptations to aerobic interval training: interactive effects of exercise intensity and total work duration',
        author: 'Seiler S, Jøranson K, Olesen BV, Hetlelid KJ',
        year: 2013,
        url: 'https://doi.org/10.1111/j.1600-0838.2011.01351.x',
        supports:
          "key_sessions.per_week; the long intervals' work and levels; phases.build.weeks; run_long_intervals (its 8-minute bouts)",
      },
      {
        title: "Joe Friel's Quick Guide to Setting Zones",
        author: 'Friel J',
        year: 2012,
        url: 'https://www.trainingpeaks.com/learn/articles/joe-friel-s-quick-guide-to-setting-zones/',
        supports:
          'every run range (zone 2, 0.78 to 0.88 of threshold speed, for the warm-ups, the cool-downs and the fills; zone 1, below 0.78, for the recoveries; zone 5a, 1.00 to 1.03, for the long intervals; zone 5b, 1.04 to 1.11, for the short intervals)',
      },
    ],
    distribution: {
      basis: 'time_in_zone',
      low: zone(0.8, 0.75, 0.9),
      moderate: zone(0.05, 0, 0.1),
      high: zone(0.15, 0.1, 0.2),
      short_week_under_seconds: 14_400,
      short_week_tolerance_seconds: 1_200,
    },
    key_sessions: {
      per_week_min: 1,
      per_week_max: 2,
      per_sport_max: [
        { sport: 'bike', max: 2 },
        { sport: 'run', max: 1 },
        { sport: 'swim', max: 1 },
      ],
      double_days: null,
    },
    templates: [
      {
        id: 'bike_made_up_short_intervals',
        name: 'Short intervals',
        description:
          'Repeats of four to five minutes above FTP with easy spinning between, after a long warm-up. More or longer repeats at each level.\n',
        kind: 'key',
        sport: 'bike',
        environment: 'trainer',
        category: 'high',
        hr_ceiling: null,
        distance: null,
        long: false,
      },
      {
        id: 'bike_made_up_long_intervals',
        name: 'Long intervals',
        description:
          'Repeats of eight minutes just above FTP with two easy minutes between, after a long warm-up. One more repeat at each level.\n',
        kind: 'key',
        sport: 'bike',
        environment: 'trainer',
        category: 'high',
        hr_ceiling: null,
        distance: null,
        long: false,
      },
      {
        id: 'run_made_up_intervals',
        name: 'Short run intervals',
        description:
          'Repeats of four minutes faster than threshold pace with easy running between, after a long warm-up. One more repeat at each level.\n',
        kind: 'key',
        sport: 'run',
        environment: 'outdoor',
        category: 'high',
        hr_ceiling: null,
        distance: null,
        long: false,
      },
      {
        id: 'swim_made_up_sets',
        name: 'Short swim intervals',
        description:
          'Repeats of one hundred metres faster than CSS pace with easy swimming between, after a long warm-up. Two more repeats at each level.\n',
        kind: 'key',
        sport: 'swim',
        environment: 'pool',
        category: 'high',
        hr_ceiling: null,
        distance: null,
        long: false,
      },
      {
        id: 'bike_made_up_easy_trainer',
        name: 'Endurance ride indoors',
        description: 'A steady easy ride on the trainer, by power.',
        kind: 'fill',
        sport: 'bike',
        environment: 'trainer',
        category: 'low',
        hr_ceiling: null,
        distance: null,
        long: false,
      },
      {
        id: 'bike_made_up_easy_outdoor',
        name: 'Endurance ride outdoors',
        description: 'A steady easy ride outside, by heart rate.',
        kind: 'fill',
        sport: 'bike',
        environment: 'outdoor',
        category: 'low',
        hr_ceiling: null,
        distance: null,
        long: false,
      },
      {
        id: 'run_made_up_easy_outdoor',
        name: 'Endurance run outdoors',
        description: 'A steady easy run outside, by pace.',
        kind: 'fill',
        sport: 'run',
        environment: 'outdoor',
        category: 'low',
        hr_ceiling: null,
        distance: null,
        long: false,
      },
      {
        id: 'swim_made_up_easy_pool',
        name: 'Endurance swim in the pool',
        description: 'A steady easy swim in the pool, by pace.',
        kind: 'fill',
        sport: 'swim',
        environment: 'pool',
        category: 'low',
        hr_ceiling: null,
        distance: null,
        long: false,
      },
    ],
    long_session: [
      { sport: 'bike', max_share_of_week: 0.35 },
      { sport: 'run', max_share_of_week: 0.25 },
    ],
    progression:
      'Three weeks of building, each 6% above the build week before it, then one lighter week at 65% of the last build week.',
    rules: [
      {
        rule: 'max_hard_days_in_row',
        invariant: 'W-HARDROW',
        sentence: 'At most one hard day in a row.',
      },
      {
        rule: 'min_hours_between_key_sessions',
        invariant: 'W-SPACING',
        sentence: 'At least 48 hours between two key sessions.',
      },
      {
        rule: 'key_bike_power_sessions_on_trainer',
        invariant: 'S-ENV',
        sentence:
          'Key bike sessions above low intensity are ridden on the trainer, by power.',
      },
      {
        rule: 'recovery_week_every',
        invariant: 'B-RECOVERY',
        sentence: 'A recovery week at least every four weeks.',
      },
    ],
    phases: [
      {
        name: 'base',
        low: zone(0.85, 0.8, 0.95),
        moderate: zone(0.05, 0, 0.1),
        high: zone(0.1, 0.05, 0.15),
        per_week_min: 1,
        per_week_max: 1,
        progression:
          'Three weeks of building, each 6% above the build week before it, then one lighter week at 65% of the last build week.',
        double_days: null,
        weeks: null,
        key_templates: null,
      },
      {
        name: 'build',
        low: zone(0.8, 0.75, 0.9),
        moderate: zone(0.05, 0, 0.1),
        high: zone(0.15, 0.1, 0.2),
        per_week_min: 2,
        per_week_max: 2,
        progression:
          'Three weeks of building, each 6% above the build week before it, then one lighter week at 65% of the last build week.',
        double_days: null,
        weeks: 6,
        key_templates: null,
      },
      {
        name: 'taper',
        low: zone(0.8, 0.75, 0.9),
        moderate: zone(0.05, 0, 0.1),
        high: zone(0.15, 0.1, 0.2),
        per_week_min: 1,
        per_week_max: 2,
        progression:
          'Two weeks of tapering, at 65% then 45% of the load of the last week before the taper, keeping the intensity.',
        double_days: null,
        weeks: null,
        key_templates: null,
      },
    ],
  },
  {
    id: 'made_up_sweet_spot',
    name: 'Made-up sweet spot',
    version: 2,
    summary:
      'Another invented methodology, with more riding just under threshold.',
    sports: ['bike'],
    meant_for: null,
    sha256: 'c3'.repeat(32),
    sources: [
      {
        title: 'An invented article on riding under threshold',
        author: 'H. Nobody',
        year: 2015,
        url: 'https://example.org/invented-article',
        supports: 'intensity_distribution.zones, key_sessions',
      },
    ],
    distribution: {
      basis: 'time_in_zone',
      low: zone(0.65, 0.55, 0.75),
      moderate: zone(0.3, 0.2, 0.4),
      high: zone(0.05, 0, 0.1),
      short_week_under_seconds: 10_800,
      short_week_tolerance_seconds: 600,
    },
    key_sessions: {
      per_week_min: 2,
      per_week_max: 3,
      per_sport_max: [{ sport: 'bike', max: 3 }],
      double_days: null,
    },
    templates: [
      {
        id: 'bike_made_up_sweet_spot',
        name: 'Made-up sweet spot blocks',
        description:
          'Invented long blocks just under threshold, one more block at each level.',
        kind: 'key',
        sport: 'bike',
        environment: 'trainer',
        category: 'moderate',
        hr_ceiling: null,
        distance: null,
        long: false,
      },
      {
        id: 'bike_made_up_endurance',
        name: 'Made-up endurance ride',
        description: 'An invented steady ride outside, by heart rate.',
        kind: 'fill',
        sport: 'bike',
        environment: 'outdoor',
        category: 'low',
        hr_ceiling: null,
        distance: null,
        long: false,
      },
    ],
    long_session: [{ sport: 'bike', max_share_of_week: 0.3 }],
    progression:
      'Three weeks of building, each 6% above the build week before it, then one lighter week at 60% of the last build week.',
    rules: [
      {
        rule: 'min_hours_between_key_sessions',
        invariant: 'W-SPACING',
        sentence: 'At least 24 hours between two key sessions.',
      },
      {
        rule: 'max_sessions_per_day',
        invariant: 'S-DAYMAX',
        sentence: 'At most one session a day.',
      },
    ],
    phases: [
      {
        name: 'peak',
        low: zone(0.7, 0.6, 0.8),
        moderate: zone(0.2, 0.1, 0.3),
        high: zone(0.1, 0.05, 0.15),
        per_week_min: 2,
        per_week_max: 2,
        progression:
          'Three weeks of building, each 3% above the build week before it, then one lighter week at 60% of the last build week.',
        double_days: null,
        weeks: 1,
        key_templates: null,
      },
    ],
  },
  {
    id: 'made_up_norwegian',
    name: 'Norwegian',
    version: 1,
    summary:
      'Most training time at low intensity, with frequent threshold work held just below threshold by power, pace and a heart rate ceiling, and a small share at high intensity. Single threshold sessions, and double-threshold days, two short threshold sessions on one day, on the weekdays the athlete names. An approximation of the Norwegian method without lactate control. For the bike, the run and the swim.\n',
    sports: ['bike', 'run', 'swim'],
    meant_for: null,
    sha256: 'd4'.repeat(32),
    sources: [
      {
        title:
          'Does Lactate-Guided Threshold Interval Training within a High-Volume Low-Intensity Approach Represent the "Next Step" in the Evolution of Distance Running Training?',
        author: 'Casado A, Foster C, Bakken M, Tjelta LI',
        year: 2023,
        url: 'https://doi.org/10.3390/ijerph20053782',
        supports:
          'intensity_distribution.zones (low\'s lower bound, moderate\'s upper bound); key_sessions.per_week (threshold days and one harder session); run_threshold_6min (5 x 6 min, 1 min); run_threshold_3min (10 x 1000 m, 1 min, and short repeats run faster than long ones); max_hard_days_in_row; the direction of phases.taper.intensity_distribution; no number of its own claims the model is proven ("no controlled studies have tested the efficacy of this training model"); key_sessions.double_days.per_week_max (two double sessions and one harder session a week); the longer repeats in the morning; two threshold sessions removed in the competitive period, behind double days in build weeks only',
      },
      {
        title:
          'Comparison of acute physiological responses between one long and two short sessions of moderate-intensity training in endurance athletes',
        author: 'Talsnes RK, Torvik PØ, Skovereng K, Sandbakk Ø',
        year: 2024,
        url: 'https://doi.org/10.3389/fphys.2024.1428536',
        supports:
          'the work ranges of the bike and run threshold templates (90% of the speed at 4 mmol/L held 2.6 to 3.0 mmol/L); heart rate rising within a session at constant speed, behind hr_ceiling; key_sessions.double_days.hours_between_min (6.5 hours between two short sessions); each of the two half the long session, behind the first level',
      },
      {
        title:
          'Double Threshold Training in Depth - Why it Works & How to Use it',
        author: 'Bakken M',
        year: 2026,
        url: 'https://www.mariusbakken.com/double-threshold-training.html',
        supports:
          'max_hard_days_in_row ("at least one full easy day between sessions is not optional"); run_threshold_3min\'s work held at or under threshold pace ("the more inaccurate method you use for control, the larger the margins you must have"); heart rate as the practical substitute for lactate, behind hr_ceiling ("Heart rate is the most practical substitute, but it should not be used alone"); key_sessions.double_days.hours_between_min (six to eight hours between sessions); longer repeats in the morning; two double-threshold days a week',
      },
      {
        title:
          'Physiological responses during interval training at relative to critical velocity intensity in young swimmers',
        author: 'Toubekis AG, Vasilaki A, Douda H, Gourgoulis V, Tokmakidis S',
        year: 2011,
        url: 'https://doi.org/10.1016/j.jsams.2011.03.002',
        supports:
          'swim_threshold_100s (20 x 100 m; rest to swim about 1:8, behind the 15 s rest); swim_threshold_200s (10 x 200 m)',
      },
      {
        title:
          'Adaptations to aerobic interval training: interactive effects of exercise intensity and total work duration',
        author: 'Seiler S, Jøranson K, Olesen BV, Hetlelid KJ',
        year: 2013,
        url: 'https://doi.org/10.1111/j.1600-0838.2011.01351.x',
        supports: 'phases.build.weeks',
      },
    ],
    distribution: {
      basis: 'time_in_zone',
      low: zone(0.8, 0.75, 0.9),
      moderate: zone(0.15, 0.1, 0.2),
      high: zone(0.05, 0, 0.1),
      short_week_under_seconds: 14_400,
      short_week_tolerance_seconds: 1_200,
    },
    key_sessions: {
      per_week_min: 1,
      per_week_max: 3,
      per_sport_max: [
        { sport: 'bike', max: 3 },
        { sport: 'run', max: 2 },
        { sport: 'swim', max: 2 },
      ],
      // The server's sentence of the block, copied from
      // `DoubleDays.describe` in `app/methodology/schema.py`.
      double_days: {
        per_week_max: 2,
        hours_between_min: 6,
        sentence:
          "Double threshold days: two threshold sessions on one day, on the weekdays the athlete names, in build weeks only, each at its template's first level, the second starting at least 6 hours after the first ends; at most 2 double days a week.",
      },
    },
    templates: [
      {
        id: 'bike_threshold_8min',
        name: 'Threshold 8-minute repeats',
        description:
          'Repeats of eight minutes just under FTP with two easy minutes between, after a long warm-up. Hold the effort controlled and under threshold, and heart rate at or below the ceiling; if easing off does not bring it back under, end the session there. One more repeat at each level.\n',
        kind: 'key',
        sport: 'bike',
        environment: 'trainer',
        category: 'moderate',
        hr_ceiling:
          'A heart rate ceiling on every work step: 5 beats below LTHR.',
        distance: null,
        long: false,
      },
      {
        id: 'bike_vo2_intervals',
        name: 'VO2max intervals',
        description:
          'Repeats of four to five minutes above FTP with easy spinning between, after a long warm-up. More or longer repeats at each level.\n',
        kind: 'key',
        sport: 'bike',
        environment: 'trainer',
        category: 'high',
        hr_ceiling: null,
        distance: null,
        long: false,
      },
      {
        id: 'run_threshold_6min',
        name: 'Threshold 6-minute run repeats',
        description:
          'Repeats of six minutes a little slower than threshold pace with one easy minute between, after a long warm-up. Hold the effort controlled and under threshold, and heart rate at or below the ceiling; if easing off does not bring it back under, end the session there. One more repeat at each level.\n',
        kind: 'key',
        sport: 'run',
        environment: 'outdoor',
        category: 'moderate',
        hr_ceiling:
          'A heart rate ceiling on every work step: 5 beats below LTHR.',
        distance: null,
        long: false,
      },
      {
        id: 'swim_threshold_100s',
        name: 'Threshold 100 m swim repeats',
        description:
          'Repeats of one hundred metres a little slower than CSS pace with a short easy rest between, after a long warm-up. Hold the effort controlled and under threshold, never faster than the pace given. More repeats at each level.\n',
        kind: 'key',
        sport: 'swim',
        environment: 'pool',
        category: 'moderate',
        hr_ceiling: null,
        distance: null,
        long: false,
      },
      {
        id: 'bike_endurance_trainer',
        name: 'Endurance ride indoors',
        description: 'A steady easy ride on the trainer, by power.',
        kind: 'fill',
        sport: 'bike',
        environment: 'trainer',
        category: 'low',
        hr_ceiling: null,
        distance: null,
        long: false,
      },
      {
        id: 'run_endurance_outdoor',
        name: 'Endurance run outdoors',
        description: 'A steady easy run outside, by pace.',
        kind: 'fill',
        sport: 'run',
        environment: 'outdoor',
        category: 'low',
        hr_ceiling: null,
        distance: null,
        long: false,
      },
      {
        id: 'swim_endurance_pool',
        name: 'Endurance swim in the pool',
        description: 'A steady easy swim in the pool, by pace.',
        kind: 'fill',
        sport: 'swim',
        environment: 'pool',
        category: 'low',
        hr_ceiling: null,
        distance: null,
        long: false,
      },
    ],
    long_session: [
      { sport: 'bike', max_share_of_week: 0.35 },
      { sport: 'run', max_share_of_week: 0.3 },
    ],
    progression:
      'Three weeks of building, each 6% above the build week before it, then one lighter week at 65% of the last build week.',
    rules: [
      {
        rule: 'min_hours_between_key_sessions',
        invariant: 'W-SPACING',
        sentence: 'At least 44 hours between two key sessions.',
      },
    ],
    phases: [],
  },
  {
    id: LONG_DISTANCE_ID,
    name: 'Long distance',
    version: 1,
    summary:
      "Pyramidal's general training, then eight race-specific weeks of race-pace sessions and long sessions that end with a block at race effort, and a two-week taper. For a half or a full distance triathlon.\n",
    sports: ['bike', 'run', 'swim'],
    // The server's sentence, copied from `MeantFor.describe` in
    // `app/methodology/schema.py`.
    meant_for: {
      discipline: 'triathlon',
      formats: ['half', 'full'],
      sentence: 'Meant for a half or a full distance triathlon.',
    },
    sha256: '4c'.repeat(32),
    sources: [
      {
        title:
          'Polarized and pyramidal training intensity distribution: relationship with a half-Ironman distance triathlon competition',
        author: 'Selles-Perez S, Fernández-Sáez J, Cejuela R',
        year: 2019,
        url: 'https://pmc.ncbi.nlm.nih.gov/articles/PMC6873141/',
        supports:
          "the direction of phases.base.intensity_distribution; no number of this file's, the training of amateur half distance triathletes as done (77.9/18.8/3.3% of the time in zones 1, 2 and 3 for its pyramidal group), against which intensity_distribution's moderate share is low, and training time in zone 2 related to a better half distance race",
      },
      {
        title: 'How to train with critical swim speed intervals',
        author: 'Botyarov M',
        year: 2021,
        url: null,
        supports: 'swim_css_100s (its 10 repeats)',
      },
      {
        title:
          'The training intensity distribution among well-trained and elite endurance athletes',
        author: 'Stöggl TL, Sperlich B',
        year: 2015,
        url: 'https://doi.org/10.3389/fphys.2015.00295',
        supports: 'key_sessions.per_week',
      },
      {
        title: 'How To Pace an IRONMAN Triathlon',
        author: 'Mosley P',
        year: 2019,
        url: 'https://www.myprocoach.net/?p=17108',
        supports:
          "the power equivalent of bike_full_durability's late block (68 to 74% of FTP for a race of 11 to 14 hours); bike_full_durability's late block (78 to 83% of bike threshold heart rate for a race of 11 to 13 hours); run_full_durability's late block (78 to 82% of threshold run pace for a race of 11 to 14 hours, 82 to 85% for 8 to 11); beside swim_full_race_pace, its swim pace at the fastest 100 m training pace and 10 seconds",
      },
    ],
    distribution: {
      basis: 'time_in_zone',
      low: zone(0.78, 0.7, 0.85),
      moderate: zone(0.15, 0.08, 0.22),
      high: zone(0.07, 0, 0.12),
      short_week_under_seconds: 14400,
      short_week_tolerance_seconds: 900,
    },
    key_sessions: {
      per_week_min: 2,
      per_week_max: 4,
      per_sport_max: [
        { sport: 'bike', max: 2 },
        { sport: 'run', max: 2 },
        { sport: 'swim', max: 1 },
      ],
      double_days: null,
    },
    templates: [
      ...LONG_DISTANCE_GENERAL,
      {
        id: 'bike_endurance_outdoor',
        name: 'Endurance ride outdoors',
        description: 'A steady easy ride outside, by heart rate.',
        kind: 'fill',
        sport: 'bike',
        environment: 'outdoor',
        category: 'low',
        hr_ceiling: null,
        distance: null,
        long: false,
      },
      {
        id: 'run_endurance_outdoor',
        name: 'Endurance run outdoors',
        description: 'A steady easy run outside, by pace.',
        kind: 'fill',
        sport: 'run',
        environment: 'outdoor',
        category: 'low',
        hr_ceiling: null,
        distance: null,
        long: false,
      },
      {
        id: 'swim_endurance_pool',
        name: 'Endurance swim in the pool',
        description: 'A steady easy swim in the pool, by pace.',
        kind: 'fill',
        sport: 'swim',
        environment: 'pool',
        category: 'low',
        hr_ceiling: null,
        distance: null,
        long: false,
      },
    ],
    long_session: [
      { sport: 'bike', max_share_of_week: 0.4 },
      { sport: 'run', max_share_of_week: 0.35 },
    ],
    progression:
      'Three weeks of building, each 6% above the build week before it, then one lighter week at 65% of the last build week.',
    rules: [
      {
        rule: 'min_hours_between_key_sessions',
        invariant: 'W-SPACING',
        sentence: 'At least 44 hours between two key sessions.',
      },
    ],
    phases: [
      {
        name: 'base',
        low: zone(0.8, 0.72, 0.88),
        moderate: zone(0.14, 0.06, 0.2),
        high: zone(0.06, 0, 0.1),
        per_week_min: 2,
        per_week_max: 3,
        progression:
          'Three weeks of building, each 6% above the build week before it, then one lighter week at 65% of the last build week.',
        double_days: null,
        weeks: null,
        key_templates: null,
      },
      {
        name: 'build',
        low: zone(0.78, 0.7, 0.85),
        moderate: zone(0.15, 0.08, 0.22),
        high: zone(0.07, 0, 0.12),
        per_week_min: 2,
        per_week_max: 3,
        progression:
          'Three weeks of building, each 6% above the build week before it, then one lighter week at 65% of the last build week.',
        double_days: null,
        weeks: 4,
        key_templates: null,
      },
      {
        name: 'peak',
        low: zone(0.75, 0.68, 0.82),
        moderate: zone(0.22, 0.14, 0.3),
        high: zone(0.03, 0, 0.06),
        per_week_min: 3,
        per_week_max: 4,
        progression:
          'Three weeks of building, each 6% above the build week before it, then one lighter week at 65% of the last build week.',
        double_days: null,
        weeks: 8,
        // The general templates, then the half's family and the full's, as
        // in the file.
        key_templates: [
          ...LONG_DISTANCE_GENERAL,
          ...LONG_DISTANCE_HALF,
          ...LONG_DISTANCE_FULL,
        ],
      },
      {
        name: 'taper',
        low: zone(0.78, 0.7, 0.85),
        moderate: zone(0.2, 0.12, 0.28),
        high: zone(0.02, 0, 0.05),
        per_week_min: 1,
        per_week_max: 3,
        progression:
          'Two weeks of tapering, at 65% then 45% of the load of the last week before the taper, keeping the intensity.',
        double_days: null,
        weeks: null,
        key_templates: [
          ...LONG_DISTANCE_GENERAL,
          ...LONG_DISTANCE_HALF.filter((one) => !one.long),
          ...LONG_DISTANCE_FULL.filter((one) => !one.long),
        ],
      },
    ],
  },
]

const summaryOf = (one: MethodologyDetail): MethodologySummary => ({
  id: one.id,
  name: one.name,
  version: one.version,
  summary: one.summary,
  sports: one.sports,
  meant_for: one.meant_for,
})

const installedMethodology = (id: string) =>
  INSTALLED_METHODOLOGIES.find((one) => one.id === id)

function freshChoice(scene: MethodologyScene): string | null {
  switch (scene) {
    case 'chosen':
      return 'made_up_polarized'
    case 'norwegian':
      return 'made_up_norwegian'
    case 'not-meant':
    case 'long-distance':
      return LONG_DISTANCE_ID
    case 'gone':
      // Our own file's id, from a file no longer installed.
      return 'made_up_retired'
    default:
      return null
  }
}

/** The id each scene has stored, installed or not, while this server runs. */
const storedChoices = new Map<MethodologyScene, string | null>()

function choiceOf(scene: MethodologyScene): string | null {
  if (!storedChoices.has(scene)) storedChoices.set(scene, freshChoice(scene))
  return storedChoices.get(scene) ?? null
}

function methodologies(
  scene: MethodologyScene,
  inputs: Inputs,
  history: History,
): Methodologies {
  // By their English names, as the server lists them.
  const installed = INSTALLED_METHODOLOGIES.map(summaryOf).sort((a, b) =>
    a.name < b.name ? -1 : 1,
  )
  if (!hasAthlete(inputs, history)) {
    return {
      athlete: false,
      chosen: null,
      gone: null,
      installed,
      not_meant_for_goal: null,
    }
  }
  const stored = choiceOf(scene)
  const isInstalled =
    stored !== null && installedMethodology(stored) !== undefined
  return {
    athlete: true,
    chosen: isInstalled ? stored : null,
    gone: stored !== null && !isInstalled ? stored : null,
    installed,
    not_meant_for_goal: notMeantForGoal(scene),
  }
}

/** The server's warning, copied from `app/planner/store.py`. */
const NOT_MEANT_FOR_GOAL =
  'Your goal is not what this methodology is meant for, so a plan takes none of its race-specific sessions.'

/**
 * The warning when the methodology chosen is not meant for the goal, as the
 * server works it out: Long distance alone says what it is meant
 * for, and only the `long-distance` scene's goal is a half distance
 * triathlon.
 */
const notMeantForGoal = (scene: MethodologyScene): string | null =>
  choiceOf(scene) === LONG_DISTANCE_ID && scene !== 'long-distance'
    ? NOT_MEANT_FOR_GOAL
    : null

function methodologyDetail(id: string): { status: number; body: unknown } {
  const found = installedMethodology(id)
  return found ? { status: 200, body: found } : NOT_INSTALLED
}

function chooseMethodology(
  body: unknown,
  scene: MethodologyScene,
  inputs: Inputs,
  history: History,
): { status: number; body: unknown } {
  if (!hasAthlete(inputs, history)) return NO_ATHLETE
  const sent = body as Partial<MethodologyChoice> | null
  if (
    sent === null ||
    typeof sent !== 'object' ||
    typeof sent.id !== 'string'
  ) {
    // The framework's own answer to a body it cannot read: a list, no sentence.
    return { status: 422, body: { detail: [{ msg: 'Not a choice' }] } }
  }
  if (installedMethodology(sent.id) === undefined) return NOT_INSTALLED
  storedChoices.set(scene, sent.id)
  return { status: 200, body: methodologies(scene, inputs, history) }
}

const A_METHODOLOGY = /^GET \/api\/v1\/methodologies\/([^/]+)$/

// --- the plan ----------------------------------------------------------------------------------

/**
 * Scenes of the plan, so that each state of the Planning screen can be looked
 * at without a restart. Open Planning with one in the address,
 * `/planning?plan=marked`; it is read like `inputs=` and goes with the other
 * scenes. Settings reads the plan too, for what is still missing:
 * `/settings?plan=missing`. Under a scene with no athlete (`inputs=none`, or `history=first`
 * before an import) there is no athlete here either.
 *
 *   (none), planned  a plan whose week is next week: Generate again asks,
 *                    and replacing it answers a plan made today; its outline
 *                    names a later A event it does not plan yet
 *                    (`later_events`), which every other scene has none of
 *   ready            nothing missing and no plan: Generate makes one
 *   missing          things missing, and no plan: a sync too old and no FTP
 *                    always, and no methodology while the methodology scene
 *                    has none chosen (`methodology=chosen` has one; choosing
 *                    one on Settings takes it off)
 *   refused          nothing missing and no plan; Generate is refused with
 *                    the server's sentence of a week no attempt passes
 *   marked           a plan whose week is above its target, with a phase in
 *                    which no week can be built, thresholds changed since,
 *                    the event changed since (`event_changed`) and the
 *                    methodology's file changed
 *   begun            the plan's week is the running one, with no event;
 *                    next week is not planned
 *   no-athlete       nothing has come in yet
 *   triathlon        a plan of the bike, the run and the swim whose week is
 *                    next week: rides, runs outdoors and on the treadmill and
 *                    swims in the pool, its by-sport sums and the threshold
 *                    pace and CSS it was made with; Generate again makes it
 *                    anew. Its sessions' pages show paces, and one swim step
 *                    by distance (`/calendar/planned/<id>?plan=triathlon`).
 *                    It was made with the athlete's own split of 45, 35 and 20
 *                    percent (`own_split`, on the plan and on its week), and
 *                    its brief's split starts from that split (`source` is
 *                    `athlete`); made again, it keeps it
 *   brick            the triathlon scene's plan whose week has a brick of a
 *                    ride then a run on Saturday, the long ride and a 30
 *                    minute run that starts the minute it ends, the long run
 *                    on Friday, and a swim then run brick on Wednesday that
 *                    the week left out; the legs' pages say they are legs
 *                    (`/calendar/planned/<id>?plan=brick`)
 *   brief            the brick scene's plan, its week generated with a brief
 *                    of the athlete's that sets every field, with a reason:
 *                    the week says what it set, and its target is set by it
 *   brief-refused    the triathlon scene, its next week one that aims at
 *                    nothing: its brief's most is 0 and `above_most` is
 *                    `refused`, so Generate with a load above 0 is refused
 *                    with the sentence of a load above the most
 *   brief-typed      the triathlon scene's plan, its week generated from a
 *                    brief of the athlete's whose load, 600, is above the
 *                    most, 540 (`set_by` brief): taken as typed, the week
 *                    holds the ramp rule's warning (W-RAMP, above_max) that
 *                    Generate stored with it, and no change. Its brief
 *                    answers `above_most` `warned`, so the hint says a higher
 *                    load is planned as typed. The Calendar's week says it
 *                    breaks a rule (`/calendar?plan=brief-typed`). In every
 *                    scene whose brief warns, a load typed above the most is
 *                    generated as typed and the week gets the same warning
 *   edited           the triathlon scene's week changed by hand: Thursday's
 *                    run on the treadmill moved to 20:30, so changed by hand
 *                    and locked, Wednesday's run intervals skipped, and the
 *                    two rules its newest change left broken, one at the
 *                    moved run (S-WINDOW, outside_window) and one of the whole
 *                    week (W-KEYS, below_min). Generate again asks with the
 *                    paragraph of a week changed by hand, and is then refused
 *                    with the server's sentence of a week holding a locked
 *                    session. The Calendar's week says it breaks a rule
 *                    (`/calendar?plan=edited`)
 *   two-weeks        this week, generated by an earlier plan and under way,
 *                    beside next week, the newest plan's: Planning shows both.
 *                    This week holds a ride on its Monday, so on any other
 *                    day a session of a day that has passed stays when the
 *                    week is removed, and the question says so
 *   file-changed     the edited scene, its week made with a methodology file
 *                    no longer installed: its options answer `refused` with
 *                    the server's sentence, so the week offers no change
 *   removed          the triathlon scene's next week after "Remove this
 *                    week": no listed session, changed by hand, and the rule
 *                    of too few key sessions broken. It says how to plan it
 *                    again; Generate again asks with the paragraph of a week
 *                    changed by hand, and then makes the week anew
 *   history          the triathlon scene's next week changed by hand four
 *                    times, with an earlier plan of the week that was changed
 *                    once: its History (step 13 of stage 3) holds, newest
 *                    first, a revert of the move (Undo), a skip the server
 *                    refuses to revert because its day has passed, the move
 *                    of the session added, reverted, and the add, whose
 *                    session that later move also changed (Revert, with the
 *                    sentence of a later change)
 *   thresholds       the triathlon scene's next week, its long ride locked,
 *                    made with thresholds that no longer hold: the notice
 *                    says so, with "Apply thresholds" (step 14 of stage 3),
 *                    and "Make again" is offered, since the lock is a change
 *                    of the week. After the apply the notice is gone, the
 *                    swims' loads and the targets on the sessions' pages are
 *                    those of the thresholds in force, and the History says
 *                    "Thresholds applied"; its revert brings the notice back.
 *                    Generate again is refused with the sentence of a week
 *                    holding a locked session
 *   norwegian        the triathlon scene's plan made with the
 *                    Norwegian file, its week's key ride Threshold 8-minute
 *                    repeats, whose work steps have a heart rate ceiling of
 *                    160 bpm (5 beats below the bike's LTHR of 165), and its
 *                    key run Threshold 6-minute run repeats, whose ceiling
 *                    has no beats: the run's LTHR was not confirmed, so the
 *                    plan read none (`/calendar/planned/<id>?plan=norwegian`)
 *   double           the norwegian scene's plan whose week holds a double
 *                    threshold day on Tuesday, Threshold 8-minute repeats in
 *                    the morning and Threshold 100 m swim repeats in the
 *                    evening, each saying its place, and the double day
 *                    wished on Thursday left out with the server's sentence.
 *                    Settings offers the double threshold days under it, with
 *                    Tuesday and Thursday stored (`/settings?plan=double`); a
 *                    change of the week that leaves the day without both
 *                    sessions standing makes it no double day, and an edited
 *                    week says none left out, as on the server
 *   b-event          a plan of the triathlon scene's sports with no A event,
 *                    eight weeks of base, that read a B event on its week's
 *                    Saturday with three lighter days: no session on the
 *                    Saturday, short easy sessions Wednesday to Friday, one
 *                    key session early in the week, the week's events, and
 *                    a brick asked on the Thursday left out with the
 *                    sentence of an event
 *   c-event          the same with a C event on the week's Wednesday in place
 *                    of the B event: no session that day, two key sessions,
 *                    and a brick asked on the Wednesday left out
 *   long-distance    the triathlon scene's sports with a plan made with
 *                    Long distance for a half distance triathlon, its
 *                    week the peak's first: the Half distance race-pace ride
 *                    on Tuesday, run on Wednesday and swim on Thursday, and
 *                    the Long ride with a late race block, the bike's long key
 *                    session, on Saturday. Its Made from says the half
 *                    distance (`distance`), and its brief's key templates
 *                    say which is its sport's long session. Settings has
 *                    Long distance chosen under it when the address
 *                    names no methodology, with no warning, since the goal
 *                    is a half distance triathlon
 *   focus            a plan of the triathlon scene's sports with no event that
 *                    read a marker goal for the FTP, its focus block the 8
 *                    weeks from the scene's next week, its test week the
 *                    eighth: the outline names the goal, its one base phase
 *                    says its focus on the bike, and the week generated is a
 *                    focus week of two key sessions, a ride and a run
 *   test-week        the same goal read in its test week, the scene's next
 *                    week, the last of a block that began seven weeks before:
 *                    a recovery week whose one key session is the FTP test, 20
 *                    minutes, on the trainer on Sunday, whose page says what
 *                    to do after the test (step 16 of stage 3, part 2). Under
 *                    either, Settings' goal is the `marker` inputs scene's
 *                    when the address names no `inputs`; its FTP goal is the
 *                    `focus` scene's own, and not the test week's
 *   test-last-weeks  the `test-week` scene's goal read beside an A event of the
 *                    plan's own on the Saturday of the week after (step 17 of
 *                    stage 3, part 2): its test week is a taper week, which
 *                    holds no focus and no test session, and says the
 *                    server's sentence that the test was left out because
 *                    its week is in the last weeks before the event. Under
 *                    it Settings' goals are the `marker-event` inputs scene's
 *                    when the address names no `inputs`
 *   written          the triathlon scene's plan whose next week holds two
 *                    sessions the coach wrote, whose draft the athlete used
 *                    (step C4 of the coach): Over-unders on Tuesday in place
 *                    of Long intervals, and Hill repeats on Thursday evening
 *                    in place of the run on the treadmill. Each says "Written
 *                    by the coach" on Planning and the Calendar, its page
 *                    says its purpose and steps, the editor offers neither
 *                    Change length nor Change level on it, and the History
 *                    says "Used the coach's sessions"
 *                    (`/calendar/planned/<id>?plan=written`)
 *   under-way        this week, under way, a plan of the bike alone with a
 *                    key session yesterday and today (step 8 of stage 4; see
 *                    `underWayWeek`): it offers "Adapt the rest of this
 *                    week", whose answers are the scenes of `adapt=` (see
 *                    `ADAPT_SCENES`), and its History holds a change drafted
 *                    by the coach and one proposed by the rules, each with
 *                    its reason
 *   benchmark        the triathlon scene's plan whose next week holds a
 *                    benchmark ride the athlete added on its Saturday: changed
 *                    by hand and locked, it takes no change of length and no
 *                    change of level, "Make again" keeps it, and its page says
 *                    its watts and the FTP they come from, 230 W, which is not
 *                    the plan's 250. Settings' series is the `moved` scene's
 *                    under it (see `BENCHMARK_SCENES`)
 *   benchmark-planned  the triathlon scene's sports in a recovery week that
 *                    Generate was asked the benchmark ride for, the series
 *                    running (step B4, part 2), and that holds it: on its
 *                    Sunday at 07:00, alone on its day, the engine's and not
 *                    locked, beside a key ride on Tuesday, the long run on
 *                    Wednesday, a swim on Thursday and a run on the treadmill
 *                    on Friday. The week is not changed by hand and says
 *                    nothing of the ride but the session itself; its page
 *                    says its watts on the series' FTP, 250 W, which is the
 *                    plan's
 *   benchmark-left-out  the same plan at a smaller load, whose recovery week
 *                    was asked for the ride and has no room for it under its
 *                    target: a key ride on Tuesday, a run on Wednesday and a
 *                    swim on Thursday, and the server's sentence of the
 *                    benchmark ride left out (`benchmark_left_out`), which no
 *                    other scene answers. Once the week is changed by hand it
 *                    says the sentence no more, as on the server
 *
 * The three scenes of the benchmark ride differ so: under `benchmark` the
 * athlete added the ride by hand, so it is changed by hand and locked, on
 * the `moved` series' 230 W; under `benchmark-planned` Generate planned it in
 * a recovery week, the engine's, on the `running` series' 250 W; under
 * `benchmark-left-out` Generate was asked for it and left it out, and the
 * week says so. Settings' series is the `running` scene's under the last two
 * when the address names no `benchmark=` (see `BENCHMARK_SCENES`).
 *
 * Every week these scenes generated can be edited on Planning (step 12 of
 * stage 3; see `editOptions`, `previewCommands` and `applyCommands`):
 * `GET /commands/options` answers its days open from today, the windows of
 * the availability scene, each session's commands by the fixed rules of
 * `takesOf` and the scene's invented templates; `POST /commands/preview`
 * applies the commands well enough to show, with invented loads and
 * projections, both sides marking the sessions changed, and a session moved
 * or added outside its day's windows (a day with none, say) breaks S-WINDOW
 * as a new rule; a move to the session's own day and start (its start is
 * where the form starts), or its own length or level, is refused with the
 * server's 422 sentence. `POST
 * /commands/apply` keeps the week changed per scene while this server runs
 * and refuses a token that is not the scene's last preview's with the
 * sentence of `NOT_AS_PREVIEWED`: preview one week of `two-weeks`, then the
 * other, and apply the first to see it and "Preview again". "Remove this
 * week" is a preview of many deletes like any other: once applied, the week
 * stays empty, its figures zero and no planned time in the zones, and what
 * was published of the sessions deleted or skipped is to be removed at the
 * next Publish.
 *
 * "Make again" (`regenerate_week`, step 14 of stage 3) is offered on a week
 * that takes an edit, holds a day from today on, and was changed since it was
 * generated or last made again: at first under `edited`, `removed`, `history`
 * and `thresholds`, and under any other scene once one of its weeks is
 * changed; never under `file-changed`, whose options refuse. It keeps every
 * session of a day that has passed, every locked and every skipped session
 * and the legs of a brick with a locked leg, and makes the rest as the
 * scene's Generate would, an easy session one length shorter (see
 * `madeAgain`); a session made as one that stands is that session. "Apply
 * thresholds" (`apply_threshold`) is offered under `thresholds` alone, until
 * it is applied; it marks every session from today on that stands as
 * changed, and gives the swims a higher load (see `THRESHOLDS_IN_FORCE`).
 * Both are listed in the History, and a revert sets them back.
 *
 * Every week these scenes generated answers its History (`GET /changes`, see
 * `weekHistory`): one current plan and no change for a week nobody changed;
 * the changes that made the week of `edited`, `file-changed` (where no change
 * takes a revert, the week's own sentence said once), `removed` and
 * `history`. An apply adds its change, newest, to the current plan's; a
 * revert (`revert_change`) sets the sessions of its change back to how they
 * were before it, and the change it reverts says "Reverted". A Generate that
 * replaces a week keeps its plans as earlier ones under the new current plan.
 * Of a revert's refusals only an unknown change is modelled.
 *
 * Wherever Generate can run, the week's brief answers with invented figures
 * in the scene's own terms (`GET /plan/brief`, see `weekBrief`): a plan of
 * the bike alone has no split, no brick day and no long run; the triathlon,
 * brick and brief scenes have all of them, and `refused` says that the week
 * with no brief is refused. A Generate sent with a brief keeps it with the
 * scene's plan, and the week generated says what it set; a brief the server
 * would refuse is not modelled.
 *
 * Each scene keeps its plan while this server runs. The numbers are invented,
 * and a week's load and time are the sums of its sessions', as on the server.
 * The Calendar reads the same scenes for what is planned on it
 * (`/calendar?plan=ready` has nothing generated); see `plannedOnCalendar`.
 * The page of each session they show answers too; see `plannedSession`.
 */
const PLAN_SCENES = [
  'planned',
  'ready',
  'missing',
  'refused',
  'marked',
  'begun',
  'no-athlete',
  'triathlon',
  'brick',
  'brief',
  'brief-refused',
  'brief-typed',
  'edited',
  'two-weeks',
  'file-changed',
  'removed',
  'history',
  'thresholds',
  'norwegian',
  'double',
  'b-event',
  'c-event',
  'long-distance',
  'focus',
  'test-week',
  'test-last-weeks',
  'written',
  'under-way',
  'benchmark',
  'benchmark-planned',
  'benchmark-left-out',
] as const
type PlanScene = (typeof PLAN_SCENES)[number]

/** The scenes whose plan is of the bike, the run and the swim. */
const ofSeveralSports = (scene: PlanScene) =>
  scene === 'triathlon' ||
  scene === 'brick' ||
  scene === 'brief' ||
  scene === 'brief-refused' ||
  scene === 'brief-typed' ||
  scene === 'edited' ||
  scene === 'file-changed' ||
  scene === 'removed' ||
  scene === 'history' ||
  scene === 'thresholds' ||
  scene === 'norwegian' ||
  scene === 'double' ||
  scene === 'b-event' ||
  scene === 'c-event' ||
  scene === 'long-distance' ||
  scene === 'focus' ||
  scene === 'test-week' ||
  scene === 'test-last-weeks' ||
  scene === 'written' ||
  scene === 'benchmark' ||
  scene === 'benchmark-planned' ||
  scene === 'benchmark-left-out'

/** The scenes of a plan that read a marker goal. */
type MarkerGoalScene = 'focus' | 'test-week' | 'test-last-weeks'
const withMarkerGoal = (scene: PlanScene): scene is MarkerGoalScene =>
  scene === 'focus' || scene === 'test-week' || scene === 'test-last-weeks'

/** The scenes of a recovery week that Generate was asked the benchmark ride for. */
type BenchmarkAskedScene = 'benchmark-planned' | 'benchmark-left-out'
const withBenchmarkAsked = (scene: PlanScene): scene is BenchmarkAskedScene =>
  scene === 'benchmark-planned' || scene === 'benchmark-left-out'

/** The scenes whose week has the brick scene's bricks. */
const withBricks = (scene: PlanScene) => scene === 'brick' || scene === 'brief'

function planSceneOf(referer: string | undefined): PlanScene {
  if (referer === undefined) return 'planned'
  let asked: string | null = null
  try {
    asked = new URL(referer).searchParams.get('plan')
  } catch {
    // Not an address: the default scene.
  }
  return PLAN_SCENES.find((scene) => scene === asked) ?? 'planned'
}

/** The server's sentences, copied from `app/planner`. */
const MISSING_SENTENCES: Record<MissingCase, string> = {
  stale_sync:
    'The last sync with Intervals.icu is too old to plan from. Sync first.',
  no_ftp: 'A week cannot be planned without an FTP.',
  no_lthr:
    'Easy rides outdoors and sessions by heart rate cannot be planned without an LTHR.',
  no_threshold_pace:
    'A week with runs cannot be planned without a threshold pace.',
  no_css: 'A week with swims cannot be planned without a CSS.',
  no_window: 'No window of the weekly template allows the bike.',
  no_run_window: 'No window of the weekly template allows the run.',
  no_swim_window: 'No window of the weekly template allows the swim.',
  no_methodology: 'No methodology is chosen.',
}
const NOTHING_FITS =
  'No session of this phase fits the windows of the weekly template.'
const LIMITED_BY_WINDOWS =
  'No more easy riding fits in your availability windows.'
const LIMITED_BY_TARGET =
  'More easy riding would take the week over its target load.'
const REASONS = {
  key: "One of the week's key sessions.",
  long: "The week's long ride.",
  fill: 'Easy riding that brings the week to its load.',
} as const

/** A refusal goes without its last full stop: the frontend adds it. */
const NO_WEEK_PASSES = {
  status: 409,
  body: {
    detail:
      "No week that the windows can hold passes the methodology's rules. In the way: Hours between key sessions at least the minimum; Consecutive hard days at most the maximum",
  },
}
const ALREADY_PLANNED = {
  status: 409,
  body: {
    detail: 'That week is already planned. Generating it again replaces it',
  },
}
const NOT_THE_WEEK = {
  status: 409,
  body: { detail: 'Generate does not make that week now' },
}
/** Copied from `app/planner/store.py`, without its last full stop. */
const HOLDS_LOCKED = {
  status: 409,
  body: {
    detail:
      'That week holds a locked session. Make it again around what is locked, or unlock it first',
  },
}

/** The Monday of the week a day is in, as the server decides it. */
function mondayOf(day: string): string {
  const number = startOf(day) / DAY_MS
  return dayAt((number - ((number + 3) % 7)) * DAY_MS)
}

const daysAfter = (day: string, by: number) => dayAt(startOf(day) + by * DAY_MS)

/** One invented session on the day `offset` days after the Monday. */
function session(
  monday: string,
  serial: number,
  offset: number,
  start: string,
  minutes: number,
  title: string,
  reason: keyof typeof REASONS,
  load: number,
): PlanSession {
  return {
    id: `019b0c00-0000-7000-8000-${String(serial).padStart(12, '0')}`,
    day: daysAfter(monday, offset),
    start,
    seconds: minutes * 60,
    title,
    sport: 'bike',
    environment: title.includes('outdoors') ? 'outdoor' : 'trainer',
    key: reason === 'key',
    // Every key template stands at its first level until stage 3.
    level: reason === 'key' ? 0 : null,
    load,
    reason: { case: reason, sentence: REASONS[reason] },
    brick: null,
    double: null,
    origin: 'engine',
    locked: false,
    skipped: false,
    warned: false,
    edited_outside: null,
    written: false,
  }
}

/**
 * The week with an easy ride on its Monday too (`two-weeks`), its sums those
 * of its sessions: on any day but a Monday, a session of a day that has
 * passed.
 */
function withAMondayRide(week: PlannedWeek): PlannedWeek {
  const monday = week.week_start
  const serial = (startOf(monday) / DAY_MS) * 10
  const sessions = [
    session(
      monday,
      serial + 6,
      0,
      '18:00',
      60,
      'Endurance ride indoors',
      'fill',
      43,
    ),
    ...week.sessions,
  ]
  const load = round(sessions.reduce((sum, one) => sum + one.load, 0))
  const seconds = sessions.reduce((sum, one) => sum + one.seconds, 0)
  return {
    ...week,
    load,
    seconds,
    by_sport: [{ sport: 'bike', seconds, load, share: 1 }],
    sessions,
  }
}

/** The week generated from `monday`; a heavier one for a week above its target. */
function plannedWeek(
  monday: string,
  madeOn: string,
  above: boolean,
): PlannedWeek {
  const serial = (startOf(monday) / DAY_MS) * 10
  const sessions = [
    session(monday, serial + 1, 1, '18:00', 75, 'Long intervals', 'key', 82.5),
    session(
      monday,
      serial + 2,
      3,
      '06:00',
      60,
      'Endurance ride outdoors',
      'fill',
      45.5,
    ),
    ...(above
      ? [session(monday, serial + 3, 4, '18:30', 60, 'Over-unders', 'key', 71)]
      : []),
    session(
      monday,
      serial + 4,
      5,
      '07:00',
      180,
      'Endurance ride outdoors',
      'long',
      150,
    ),
    session(
      monday,
      serial + 5,
      6,
      '08:00',
      90,
      'Endurance ride indoors',
      'fill',
      64.5,
    ),
  ]
  const load = round(sessions.reduce((sum, one) => sum + one.load, 0))
  const seconds = sessions.reduce((sum, one) => sum + one.seconds, 0)
  return {
    week_start: monday,
    week_end: daysAfter(monday, 6),
    made_on: madeOn,
    phase: 'base',
    kind: 'build',
    planned_days: 7,
    target_load: above ? 360 : 380,
    set_by: 'progression',
    load,
    seconds,
    // A plan of the bike alone: the bike holds the whole week.
    by_sport: [{ sport: 'bike', seconds, load, share: 1 }],
    limited_by: {
      case: above ? 'target' : 'windows',
      sentence: above ? LIMITED_BY_TARGET : LIMITED_BY_WINDOWS,
    },
    above_target: above,
    sessions,
    left_out: [],
    doubles_left_out: [],
    benchmark_left_out: null,
    brief: null,
    own_split: null,
    events: [],
    focus: null,
    test: null,
    edited: false,
    warnings: [],
  }
}

/** The server's sentences of a run and a swim, copied from `app/planner/model.py`. */
const REASONS_BY_SPORT = {
  bike: REASONS,
  run: {
    key: "One of the week's key sessions.",
    long: "The week's long run.",
    fill: 'Easy running that brings the week to its load.',
  },
  swim: {
    key: "One of the week's key sessions.",
    long: "The week's long swim.",
    fill: 'Easy swimming that brings the week to its load.',
  },
} as const

/**
 * The server's sentence of why a benchmark ride is in its week, copied from
 * `app/planner/benchmarks.py`: the ride's own, in place of the easy rides'
 * (follow-up to step B4).
 */
const BENCHMARK_REASON =
  'The benchmark ride of your series: the same watts each time.'

/**
 * Why a session is in its week, as the server's one function says it
 * (`session_reason_sentence`): a benchmark ride says its own sentence, its
 * case still `fill`, and any other session its reason's, said of its sport.
 */
const reasonOf = (
  sport: PlanSession['sport'],
  reason: keyof typeof REASONS,
  benchmark: boolean,
): PlanSession['reason'] => ({
  case: reason,
  sentence: benchmark ? BENCHMARK_REASON : REASONS_BY_SPORT[sport][reason],
})

/** The server's sentences for a week of several sports, copied from `app/planner/week.py`. */
const LIMITED_BY_WINDOWS_OF_SEVERAL =
  'No more easy training fits in your availability windows.'
const LIMITED_BY_TARGET_OF_SEVERAL =
  'More easy training would take the week over its target load.'

/** One invented session of any sport on the day `offset` days after the Monday. */
function sportSession(
  monday: string,
  serial: number,
  offset: number,
  start: string,
  seconds: number,
  title: string,
  sport: PlanSession['sport'],
  environment: PlanSession['environment'],
  reason: keyof typeof REASONS,
  load: number,
  brick: PlanSession['brick'] = null,
  double: PlanSession['double'] = null,
): PlanSession {
  return {
    id: `019b0c00-0000-7000-8000-${String(serial).padStart(12, '0')}`,
    day: daysAfter(monday, offset),
    start,
    seconds,
    title,
    sport,
    environment,
    key: reason === 'key',
    level: reason === 'key' ? 0 : null,
    load,
    // The ride is known by its title here, as `isBenchmark` knows it.
    reason: reasonOf(sport, reason, title === BENCHMARK.name),
    brick,
    double,
    origin: 'engine',
    locked: false,
    skipped: false,
    warned: false,
    edited_outside: null,
    written: false,
  }
}

/**
 * The triathlete's week from `monday`, invented, with the lengths the
 * thresholds of TRIATHLON_SNAPSHOT give:
 *
 *   bike  Long intervals 75 min + Endurance ride outdoors 180 min = 15,300 s,
 *         load 82.5 + 150 = 232.5
 *   run   Short run intervals 53 min + Endurance run on the treadmill 45 min
 *         + Endurance run outdoors 75 min = 10,380 s, load 70 + 38 + 72.5 = 180.5
 *   swim  Endurance swim in the pool 50 min + Short swim intervals 1,590 s
 *         = 4,590 s, load 40 + 35.5 = 75.5
 *
 * 30,270 s and a load of 488.5 in all; shares 15,300/30,270, 10,380/30,270
 * and 4,590/30,270, which add up to 1. No ride and run share a day, and the long ride is on Friday: no long run the day after a long ride (W-CROSS).
 */
function triathlonWeek(monday: string, madeOn: string): PlannedWeek {
  const serial = (startOf(monday) / DAY_MS) * 10 + 100
  const sessions = [
    sportSession(
      monday,
      serial + 1,
      0,
      '06:30',
      3000,
      'Endurance swim in the pool',
      'swim',
      'pool',
      'fill',
      40,
    ),
    sportSession(
      monday,
      serial + 2,
      1,
      '18:00',
      4500,
      'Long intervals',
      'bike',
      'trainer',
      'key',
      82.5,
    ),
    sportSession(
      monday,
      serial + 3,
      2,
      '07:00',
      3180,
      'Short run intervals',
      'run',
      'outdoor',
      'key',
      70,
    ),
    sportSession(
      monday,
      serial + 4,
      3,
      '06:30',
      1590,
      'Short swim intervals',
      'swim',
      'pool',
      'key',
      35.5,
    ),
    sportSession(
      monday,
      serial + 5,
      3,
      '18:30',
      2700,
      'Endurance run on the treadmill',
      'run',
      'treadmill',
      'fill',
      38,
    ),
    sportSession(
      monday,
      serial + 6,
      4,
      '07:00',
      10800,
      'Endurance ride outdoors',
      'bike',
      'outdoor',
      'long',
      150,
    ),
    sportSession(
      monday,
      serial + 7,
      6,
      '08:00',
      4500,
      'Endurance run outdoors',
      'run',
      'outdoor',
      'long',
      72.5,
    ),
  ]
  return severalSportsWeek(monday, madeOn, sessions, [])
}

/**
 * The `norwegian` scene's week from `monday`, invented: the triathlon scene's
 * week whose key ride is Threshold 8-minute repeats and whose key run is
 * Threshold 6-minute run repeats, each as long as the session it stands in
 * for (75 and 53 min) and with the same load, so the sums are the triathlon
 * week's.
 */
function norwegianWeek(monday: string, madeOn: string): PlannedWeek {
  const week = triathlonWeek(monday, madeOn)
  const sessions = week.sessions.map((one): PlanSession => {
    if (one.title === 'Long intervals') {
      return { ...one, title: 'Threshold 8-minute repeats' }
    }
    if (one.title === 'Short run intervals') {
      return { ...one, title: 'Threshold 6-minute run repeats' }
    }
    return one
  })
  return severalSportsWeek(monday, madeOn, sessions, [])
}

/**
 * The `long-distance` scene's week from `monday`, invented: the peak's first
 * week for a half distance triathlon. The triathlon scene's easy sessions
 * stay, the long run moved to Friday; its key sessions are the half's
 * family: Half distance race-pace ride (Tuesday, 75 min, load 82.5),
 * Half distance race-pace run (Wednesday, 53 min, load 70), Half distance
 * race-pace swim (Thursday, 1,461 s, load 32.5) and the Long ride with a
 * late race block, the bike's long key session, on Saturday (3 h, load 165).
 * Its sums are its sessions', as on the server.
 */
function longDistanceWeek(monday: string, madeOn: string): PlannedWeek {
  const serial = (startOf(monday) / DAY_MS) * 10 + 100
  const day = (
    offset: number,
    start: string,
    seconds: number,
    title: string,
    sport: PlanSession['sport'],
    environment: PlanSession['environment'],
    reason: keyof typeof REASONS,
    load: number,
  ) =>
    sportSession(
      monday,
      serial + offset * 2 + (start < '12:00' ? 1 : 2),
      offset,
      start,
      seconds,
      title,
      sport,
      environment,
      reason,
      load,
    )
  const sessions = [
    day(
      0,
      '06:30',
      3000,
      'Endurance swim in the pool',
      'swim',
      'pool',
      'fill',
      40,
    ),
    day(
      1,
      '18:00',
      4500,
      'Half distance race-pace ride',
      'bike',
      'trainer',
      'key',
      82.5,
    ),
    day(
      2,
      '07:00',
      3180,
      'Half distance race-pace run',
      'run',
      'outdoor',
      'key',
      70,
    ),
    day(
      3,
      '06:30',
      1461,
      'Half distance race-pace swim',
      'swim',
      'pool',
      'key',
      32.5,
    ),
    day(
      3,
      '18:30',
      2700,
      'Endurance run on the treadmill',
      'run',
      'treadmill',
      'fill',
      38,
    ),
    day(
      4,
      '08:00',
      4500,
      'Endurance run outdoors',
      'run',
      'outdoor',
      'long',
      72.5,
    ),
    day(
      5,
      '07:00',
      10800,
      'Long ride with a late race block',
      'bike',
      'outdoor',
      'key',
      165,
    ),
  ]
  return {
    ...severalSportsWeek(monday, madeOn, sessions, []),
    phase: 'peak',
    target_load: 520,
  }
}

/** The server's sentence of a double threshold day left out, copied from `app/planner/doubles.py`. */
const DOUBLE_LEFT_OUT =
  'This double threshold day was left out: the week had no room for two threshold sessions on that day, so it holds single sessions instead.'

/**
 * The `double` scene's week from `monday`, invented: the norwegian scene's
 * week whose Tuesday is a double threshold day, Threshold 8-minute repeats at
 * 06:30 (75 min, to 07:45) and Threshold 100 m swim repeats at 18:30 (1,938
 * s, load 45), more than 6 hours after the ride ends; each says its place, as
 * the server works it out. Thursday was wished too, and is left out: it holds
 * a single key swim. The sums are its sessions', as on the server.
 */
function doubleWeek(monday: string, madeOn: string): PlannedWeek {
  const week = norwegianWeek(monday, madeOn)
  const serial = (startOf(monday) / DAY_MS) * 10 + 100
  const sessions = week.sessions.flatMap((one): PlanSession[] =>
    one.title === 'Threshold 8-minute repeats'
      ? [
          { ...one, start: '06:30', double: { session: 1, sessions: 2 } },
          sportSession(
            monday,
            serial + 8,
            1,
            '18:30',
            1938,
            'Threshold 100 m swim repeats',
            'swim',
            'pool',
            'key',
            45,
            null,
            { session: 2, sessions: 2 },
          ),
        ]
      : [one],
  )
  return severalSportsWeek(
    monday,
    madeOn,
    sessions,
    [],
    [{ day: 'thu', sentence: DOUBLE_LEFT_OUT }],
  )
}

/**
 * The `focus` scene's week from `monday`, invented: the triathlon scene's week
 * in the focus block of a marker goal for the FTP, whose places of key
 * sessions alternate from the bike, so it holds two, the key ride on Tuesday
 * and the key run on Wednesday; Thursday's swim is easy, 50 min, load 40.
 * The sums are its sessions', as on the server.
 */
function focusWeek(monday: string, madeOn: string): PlannedWeek {
  const week = triathlonWeek(monday, madeOn)
  const sessions = week.sessions.map((one): PlanSession =>
    one.title === 'Short swim intervals'
      ? {
          ...one,
          title: 'Endurance swim in the pool',
          seconds: 3000,
          key: false,
          level: null,
          load: 40,
          reason: { case: 'fill', sentence: REASONS_BY_SPORT.swim.fill },
        }
      : one,
  )
  return { ...severalSportsWeek(monday, madeOn, sessions, []), focus: 'bike' }
}

/**
 * The `test-week` scene's week from `monday`, invented: the test week of a
 * marker goal for the FTP, a recovery week whose one key session is the FTP
 * test, 20 minutes, on the trainer on Sunday at 07:00, 81 min (4,860 s), load
 * 68.5, as late in the week as it stands; the rest easy: a swim on Monday and
 * Thursday (50 min, load 40 each), a ride on the trainer on Tuesday (1 h, load
 * 45), a run on the treadmill on Wednesday (45 min, load 38), the long ride
 * outdoors on Friday (2 h 30 min, load 125) and a run outdoors on Saturday
 * (45 min, load 38). 28,860 s and a load of 394.5 in all.
 */
function testWeek(monday: string, madeOn: string): PlannedWeek {
  const serial = (startOf(monday) / DAY_MS) * 10 + 100
  const sessions = [
    sportSession(
      monday,
      serial + 1,
      0,
      '06:30',
      3000,
      'Endurance swim in the pool',
      'swim',
      'pool',
      'fill',
      40,
    ),
    sportSession(
      monday,
      serial + 2,
      1,
      '18:00',
      3600,
      'Endurance ride indoors',
      'bike',
      'trainer',
      'fill',
      45,
    ),
    sportSession(
      monday,
      serial + 3,
      2,
      '18:30',
      2700,
      'Endurance run on the treadmill',
      'run',
      'treadmill',
      'fill',
      38,
    ),
    sportSession(
      monday,
      serial + 4,
      3,
      '06:30',
      3000,
      'Endurance swim in the pool',
      'swim',
      'pool',
      'fill',
      40,
    ),
    sportSession(
      monday,
      serial + 5,
      4,
      '07:00',
      9000,
      'Endurance ride outdoors',
      'bike',
      'outdoor',
      'long',
      125,
    ),
    sportSession(
      monday,
      serial + 6,
      5,
      '08:00',
      2700,
      'Endurance run outdoors',
      'run',
      'outdoor',
      'fill',
      38,
    ),
    // A test has no levels.
    {
      ...sportSession(
        monday,
        serial + 7,
        6,
        '07:00',
        4860,
        FTP_TEST_TITLE,
        'bike',
        'trainer',
        'key',
        68.5,
      ),
      level: null,
    },
  ]
  return {
    ...severalSportsWeek(monday, madeOn, sessions, []),
    kind: 'recovery',
    target_load: 400,
    focus: 'bike',
    test: { marker: 'ftp', planned: true, sentence: null },
  }
}

/**
 * The `test-last-weeks` scene's week from `monday`: the `test-week` scene's
 * with no test session, a taper week before the plan's A event, with no focus
 * and the server's sentence of a test left out in the last weeks.
 */
function lastWeeksTestWeek(monday: string, madeOn: string): PlannedWeek {
  const sessions = testWeek(monday, madeOn).sessions.filter(
    (one) => one.title !== FTP_TEST_TITLE,
  )
  return {
    ...severalSportsWeek(monday, madeOn, sessions, []),
    phase: 'taper',
    kind: 'taper',
    target_load: 330,
    focus: null,
    test: {
      marker: 'ftp',
      planned: false,
      sentence:
        'The test was left out: its week is in the last weeks before your event.',
    },
  }
}

/** The week of the `focus`, the `test-week` or the `test-last-weeks` scene. */
const markerGoalWeek = (
  scene: MarkerGoalScene,
  monday: string,
  madeOn: string,
) =>
  scene === 'focus'
    ? focusWeek(monday, madeOn)
    : scene === 'test-week'
      ? testWeek(monday, madeOn)
      : lastWeeksTestWeek(monday, madeOn)

/**
 * A week of the bike, the run and the swim from its sessions, with the sums,
 * the by-sport shares and the bricks left out as the server works them out.
 */
function severalSportsWeek(
  monday: string,
  madeOn: string,
  sessions: PlanSession[],
  leftOut: PlannedWeek['left_out'],
  doublesLeftOut: PlannedWeek['doubles_left_out'] = [],
): PlannedWeek {
  // A skipped session is listed and adds nothing, as on the server.
  const standing = sessions.filter((one) => !one.skipped)
  const load = round(standing.reduce((sum, one) => sum + one.load, 0))
  const seconds = standing.reduce((sum, one) => sum + one.seconds, 0)
  const sports = ['bike', 'run', 'swim'] as const
  return {
    week_start: monday,
    week_end: daysAfter(monday, 6),
    made_on: madeOn,
    phase: 'base',
    kind: 'build',
    planned_days: 7,
    target_load: 500,
    set_by: 'progression',
    load,
    seconds,
    // As the server works it out from the stored sessions.
    by_sport: sports.map((sport) => {
      const own = standing.filter((one) => one.sport === sport)
      const sportSeconds = own.reduce((sum, one) => sum + one.seconds, 0)
      return {
        sport,
        seconds: sportSeconds,
        load: round(own.reduce((sum, one) => sum + one.load, 0)),
        // A week with nothing standing has no share, as on the server.
        share: seconds === 0 ? 0 : sportSeconds / seconds,
      }
    }),
    limited_by: { case: 'windows', sentence: LIMITED_BY_WINDOWS_OF_SEVERAL },
    above_target: false,
    sessions,
    left_out: leftOut,
    doubles_left_out: doublesLeftOut,
    benchmark_left_out: null,
    brief: null,
    own_split: null,
    events: [],
    focus: null,
    test: null,
    edited: false,
    warnings: [],
  }
}

/** The server's sentence of a brick left out, copied from `app/planner`. */
const BRICK_LEFT_OUT =
  'This brick was left out: no window of its day allows all its sports with room for them, a key session took the day, or the week had no room for it.'

/**
 * The `brick` scene's week from `monday`, invented: the triathlete's week
 * with the long ride on Saturday as the first leg of a brick of a ride then a
 * run, from 07:00 to 10:00, and its second leg an easy run outdoors from
 * 10:00 for 30 minutes; the long run moves to Friday, so that no long run
 * follows a long ride (W-CROSS). Wednesday's brick, a swim then a run, is
 * left out: a key session took the day.
 *
 *   bike  Long intervals 75 min + Endurance ride outdoors 180 min = 15,300 s,
 *         load 82.5 + 150 = 232.5
 *   run   Short run intervals 53 min + Endurance run on the treadmill 45 min
 *         + Endurance run outdoors 75 min + Endurance run outdoors 30 min
 *         = 12,180 s, load 70 + 38 + 72.5 + 25 = 205.5
 *   swim  as the triathlete's week, 4,590 s, load 75.5
 *
 * 32,070 s and a load of 513.5 in all.
 */
function brickWeek(monday: string, madeOn: string): PlannedWeek {
  const serial = (startOf(monday) / DAY_MS) * 10 + 200
  const sessions = [
    sportSession(
      monday,
      serial + 1,
      0,
      '06:30',
      3000,
      'Endurance swim in the pool',
      'swim',
      'pool',
      'fill',
      40,
    ),
    sportSession(
      monday,
      serial + 2,
      1,
      '18:00',
      4500,
      'Long intervals',
      'bike',
      'trainer',
      'key',
      82.5,
    ),
    sportSession(
      monday,
      serial + 3,
      2,
      '07:00',
      3180,
      'Short run intervals',
      'run',
      'outdoor',
      'key',
      70,
    ),
    sportSession(
      monday,
      serial + 4,
      3,
      '06:30',
      1590,
      'Short swim intervals',
      'swim',
      'pool',
      'key',
      35.5,
    ),
    sportSession(
      monday,
      serial + 5,
      3,
      '18:30',
      2700,
      'Endurance run on the treadmill',
      'run',
      'treadmill',
      'fill',
      38,
    ),
    sportSession(
      monday,
      serial + 6,
      4,
      '07:00',
      4500,
      'Endurance run outdoors',
      'run',
      'outdoor',
      'long',
      72.5,
    ),
    sportSession(
      monday,
      serial + 7,
      5,
      '07:00',
      10800,
      'Endurance ride outdoors',
      'bike',
      'outdoor',
      'long',
      150,
      { kind: 'bike_run', leg: 1, legs: 2 },
    ),
    sportSession(
      monday,
      serial + 8,
      5,
      '10:00',
      1800,
      'Endurance run outdoors',
      'run',
      'outdoor',
      'fill',
      25,
      { kind: 'bike_run', leg: 2, legs: 2 },
    ),
  ]
  return severalSportsWeek(monday, madeOn, sessions, [
    { day: daysAfter(monday, 2), kind: 'swim_run', sentence: BRICK_LEFT_OUT },
  ])
}

/** The server's sentences of two cases, copied from `app/validation/violation.py`. */
const OUTSIDE_WINDOW =
  "This session does not lie inside one of the day's windows."
const FEWER_KEYS =
  'The week has fewer key sessions than the methodology asks for.'

/**
 * The `edited` scene's week from `monday`, invented: the triathlete's week
 * after two changes by hand. Thursday's run on the treadmill was moved from
 * 18:30 to 20:30, out of its window, so it is changed by hand and locked, and
 * the rule it breaks names it; Wednesday's run intervals were skipped, so the
 * week has one key session fewer than the methodology asks for. The week's
 * sums leave the skipped session out: 30,270 − 3,180 = 27,090 s and a load of
 * 488.5 − 70 = 418.5.
 */
function editedWeek(monday: string, madeOn: string): PlannedWeek {
  const week = triathlonWeek(monday, madeOn)
  const thursday = daysAfter(monday, 3)
  const sessions = week.sessions.map((one): PlanSession => {
    if (one.title === 'Short run intervals') return { ...one, skipped: true }
    if (one.title === 'Endurance run on the treadmill') {
      return {
        ...one,
        start: '20:30',
        origin: 'manual',
        locked: true,
        warned: true,
      }
    }
    return one
  })
  const warnings: EditViolation[] = [
    {
      invariant: 'W-KEYS',
      case: 'below_min',
      sentence: FEWER_KEYS,
      day: null,
      start: null,
      new: false,
    },
    {
      invariant: 'S-WINDOW',
      case: 'outside_window',
      sentence: OUTSIDE_WINDOW,
      day: thursday,
      start: '20:30',
      new: false,
    },
  ]
  return {
    ...severalSportsWeek(monday, madeOn, sessions, []),
    edited: true,
    warnings,
  }
}

/**
 * The triathlon scene's week after "Remove this week" (`removed`): no listed
 * session, changed by hand, and the rule its newest change left broken, too
 * few key sessions (W-KEYS, below_min). Its sums are zero, as on the server.
 */
function removedWeek(monday: string, madeOn: string): PlannedWeek {
  return {
    ...severalSportsWeek(monday, madeOn, [], []),
    edited: true,
    warnings: [
      {
        invariant: 'W-KEYS',
        case: 'below_min',
        sentence: FEWER_KEYS,
        day: null,
        start: null,
        new: false,
      },
    ],
  }
}

/** The athlete's own split of the triathlon scene, as the plan's copy holds it. */
const OWN_SPLIT: SplitShare[] = [
  { sport: 'bike', percent: 45 },
  { sport: 'run', percent: 35 },
  { sport: 'swim', percent: 20 },
]

/** The triathlon scene's plan and week as made with the athlete's own split. */
function withOwnSplit(
  plan: StoredPlan,
  week: PlannedWeek,
): [StoredPlan, PlannedWeek] {
  return [
    { ...plan, made_from: { ...plan.made_from, own_split: OWN_SPLIT } },
    { ...week, own_split: OWN_SPLIT },
  ]
}

/** The session the `history` scene's week had added, on its Friday at 18:00. */
function addedSwim(monday: string): PlanSession {
  const serial = (startOf(monday) / DAY_MS) * 10 + 100
  return {
    ...sportSession(
      monday,
      serial + 9,
      4,
      '18:00',
      2700,
      'Endurance swim in the pool',
      'swim',
      'pool',
      'fill',
      36,
    ),
    origin: 'manual',
    locked: true,
  }
}

/** The benchmark ride the `benchmark` scene's week had added, on its Saturday at 09:00. */
function addedBenchmark(monday: string): PlanSession {
  const one: PlanSession = {
    ...sportSession(
      monday,
      (startOf(monday) / DAY_MS) * 10 + 109,
      5,
      '09:00',
      BENCHMARK_SECONDS,
      BENCHMARK.name,
      'bike',
      'trainer',
      'fill',
      BENCHMARK_LOAD,
    ),
    origin: 'manual',
    locked: true,
  }
  benchmarkFtps.set(one.id, MOVED_FTP)
  return one
}

/**
 * The `benchmark` scene's week from `monday`, invented: the triathlete's week
 * with a benchmark ride added on the Saturday, 1 h 15 min and a load of 57.2,
 * so 34,770 s and 545.7 in all. No rule is broken.
 */
function benchmarkWeek(monday: string, madeOn: string): PlannedWeek {
  const sessions = [
    ...triathlonWeek(monday, madeOn).sessions,
    addedBenchmark(monday),
  ].sort((a, b) => a.day.localeCompare(b.day) || a.start.localeCompare(b.start))
  return { ...severalSportsWeek(monday, madeOn, sessions, []), edited: true }
}

/** The server's sentence of the benchmark ride left out, copied from `app/planner/benchmarks.py`. */
const BENCHMARK_LEFT_OUT =
  'This recovery week has no room for the benchmark ride, so it is planned without it.'

/** The target load of each scene's recovery week, invented. */
const BENCHMARK_WEEK_TARGET: Record<BenchmarkAskedScene, number> = {
  'benchmark-planned': 310,
  'benchmark-left-out': 190,
}

/**
 * The sessions both scenes' recovery weeks hold from `monday`, invented: the
 * key ride, Long intervals on the trainer on Tuesday at 18:00, 75 min, load
 * 82.5, and an easy swim in the pool on Thursday at 06:30, 50 min, load 40.
 */
function recoverySessions(monday: string): PlanSession[] {
  const serial = (startOf(monday) / DAY_MS) * 10 + 100
  return [
    sportSession(
      monday,
      serial + 1,
      1,
      '18:00',
      4500,
      'Long intervals',
      'bike',
      'trainer',
      'key',
      82.5,
    ),
    sportSession(
      monday,
      serial + 3,
      3,
      '06:30',
      3000,
      'Endurance swim in the pool',
      'swim',
      'pool',
      'fill',
      40,
    ),
  ]
}

/**
 * The benchmark ride Generate planned in the `benchmark-planned` scene's
 * week, on its Sunday at 07:00: the engine's, not key and not locked, on the
 * `running` series' FTP.
 */
function plannedBenchmark(monday: string): PlanSession {
  const one = sportSession(
    monday,
    (startOf(monday) / DAY_MS) * 10 + 105,
    6,
    '07:00',
    BENCHMARK_SECONDS,
    BENCHMARK.name,
    'bike',
    'trainer',
    'fill',
    BENCHMARK_LOAD,
  )
  benchmarkFtps.set(one.id, RUNNING_FTP)
  return one
}

/**
 * The `benchmark-planned` scene's week from `monday`, invented: a recovery
 * week that holds the benchmark ride on Sunday, alone on its day.
 *
 *   bike  Long intervals 75 min + Benchmark ride 75 min = 9,000 s,
 *         load 82.5 + 57.2 = 139.7
 *   run   Endurance run outdoors 75 min, the long run, on Wednesday at 07:00
 *         + Endurance run on the treadmill 45 min on Friday at 18:30
 *         = 7,200 s, load 72.5 + 38 = 110.5
 *   swim  Endurance swim in the pool 50 min = 3,000 s, load 40
 *
 * 19,200 s and a load of 290.2 in all, under its target of 310, where one
 * more easy session would go over. The ride is never called the long ride,
 * and the week says nothing of it left out.
 */
function benchmarkPlannedWeek(monday: string, madeOn: string): PlannedWeek {
  const serial = (startOf(monday) / DAY_MS) * 10 + 100
  const [ride, swim] = recoverySessions(monday)
  const sessions = [
    ride!,
    sportSession(
      monday,
      serial + 2,
      2,
      '07:00',
      4500,
      'Endurance run outdoors',
      'run',
      'outdoor',
      'long',
      72.5,
    ),
    swim!,
    sportSession(
      monday,
      serial + 4,
      4,
      '18:30',
      2700,
      'Endurance run on the treadmill',
      'run',
      'treadmill',
      'fill',
      38,
    ),
    plannedBenchmark(monday),
  ]
  return {
    ...severalSportsWeek(monday, madeOn, sessions, []),
    kind: 'recovery',
    target_load: BENCHMARK_WEEK_TARGET['benchmark-planned'],
    limited_by: { case: 'target', sentence: LIMITED_BY_TARGET_OF_SEVERAL },
  }
}

/**
 * The `benchmark-left-out` scene's week from `monday`, invented: a small
 * recovery week that was asked for the benchmark ride and holds none. Its
 * key ride, 75 min, load 82.5, an easy run outdoors on Wednesday at 07:00,
 * 45 min, load 38, and its swim, 50 min, load 40, are 10,200 s and a load of
 * 160.5 under a target of 190: the ride's 57.2 would take it over, so the
 * week says the server's sentence.
 */
function benchmarkLeftOutWeek(monday: string, madeOn: string): PlannedWeek {
  const serial = (startOf(monday) / DAY_MS) * 10 + 100
  const [ride, swim] = recoverySessions(monday)
  const sessions = [
    ride!,
    sportSession(
      monday,
      serial + 2,
      2,
      '07:00',
      2700,
      'Endurance run outdoors',
      'run',
      'outdoor',
      'fill',
      38,
    ),
    swim!,
  ]
  return {
    ...severalSportsWeek(monday, madeOn, sessions, []),
    kind: 'recovery',
    target_load: BENCHMARK_WEEK_TARGET['benchmark-left-out'],
    limited_by: { case: 'target', sentence: LIMITED_BY_TARGET_OF_SEVERAL },
    benchmark_left_out: BENCHMARK_LEFT_OUT,
  }
}

/** The week of the `benchmark-planned` or the `benchmark-left-out` scene. */
const benchmarkAskedWeek = (
  scene: BenchmarkAskedScene,
  monday: string,
  madeOn: string,
) =>
  scene === 'benchmark-planned'
    ? benchmarkPlannedWeek(monday, madeOn)
    : benchmarkLeftOutWeek(monday, madeOn)

/**
 * The plan of the `benchmark-planned` or the `benchmark-left-out` scene: the
 * triathlete's, its first week a recovery week of the base. The plan that
 * leaves the ride out is of a smaller athlete, whose weeks have less room.
 */
function benchmarkAskedPlan(
  scene: BenchmarkAskedScene,
  monday: string,
  madeOn: string,
): StoredPlan {
  const plan = triathlonPlan(monday, madeOn)
  const target = BENCHMARK_WEEK_TARGET[scene]
  if (scene === 'benchmark-planned') {
    return {
      ...plan,
      weeks: outlineWeeks(
        monday,
        [
          ['base', 'recovery', target, 'progression'],
          ['base', 'build', 500, 'progression'],
          ['build', 'build', 540, 'ramp'],
          ['taper', 'taper', 340, 'ceiling'],
          ['taper', 'taper', 200, 'ceiling'],
        ],
        5,
      ),
    }
  }
  return {
    ...plan,
    weeks: outlineWeeks(
      monday,
      [
        ['base', 'recovery', target, 'progression'],
        ['base', 'build', 285, 'progression'],
        ['build', 'build', 300, 'ramp'],
        ['taper', 'taper', 195, 'ceiling'],
        ['taper', 'taper', 115, 'ceiling'],
      ],
      5,
    ),
    made_from: { ...plan.made_from, reference_load: 262.5, fitness: 31.5 },
  }
}

/**
 * The `history` scene's week from `monday`, invented: the triathlete's week
 * with Monday's swim skipped and an easy swim added on the Friday, where the
 * add put it (the later move of it was reverted). No rule is broken.
 */
function historyWeek(monday: string, madeOn: string): PlannedWeek {
  const week = triathlonWeek(monday, madeOn)
  const sessions = [
    ...week.sessions.map((one): PlanSession =>
      one.day === monday && one.sport === 'swim'
        ? { ...one, skipped: true }
        : one,
    ),
    addedSwim(monday),
  ].sort((a, b) => a.day.localeCompare(b.day) || a.start.localeCompare(b.start))
  return {
    ...severalSportsWeek(monday, madeOn, sessions, []),
    edited: true,
  }
}

/** The server's sentence of a brick left out for an event, copied from `app/planner`. */
const BRICK_LEFT_OUT_FOR_AN_EVENT =
  "This brick was left out: its day is an event's day or one of the lighter days before a B event."

/**
 * The `b-event` scene's week from `monday`, invented: a B event on its
 * Saturday with three lighter days, Wednesday to Friday, each holding one easy
 * session at its template's least; one key session, Tuesday's, which with the
 * event makes the week's two; nothing on the Saturday, and nothing on the
 * Sunday, which has no window. Thursday's brick of a ride then a run is left
 * out: the day is a lighter day.
 *
 *   swim  Endurance swim in the pool 50 min, load 40
 *   bike  Long intervals 75 min + Endurance ride outdoors 45 min, load 82.5 + 30
 *   run   Endurance run outdoors 30 min + Endurance run on the treadmill
 *         30 min, load 22 + 22
 *
 * Its target: the plain week's 500 x (4 days + 3 lighter days x 0.45) / 7.
 */
function bEventWeek(monday: string, madeOn: string): PlannedWeek {
  const serial = (startOf(monday) / DAY_MS) * 10 + 300
  const sessions = [
    sportSession(
      monday,
      serial + 1,
      0,
      '06:30',
      3000,
      'Endurance swim in the pool',
      'swim',
      'pool',
      'fill',
      40,
    ),
    sportSession(
      monday,
      serial + 2,
      1,
      '18:00',
      4500,
      'Long intervals',
      'bike',
      'trainer',
      'key',
      82.5,
    ),
    sportSession(
      monday,
      serial + 3,
      2,
      '07:00',
      1800,
      'Endurance run outdoors',
      'run',
      'outdoor',
      'fill',
      22,
    ),
    sportSession(
      monday,
      serial + 4,
      3,
      '18:30',
      1800,
      'Endurance run on the treadmill',
      'run',
      'treadmill',
      'fill',
      22,
    ),
    sportSession(
      monday,
      serial + 5,
      4,
      '17:00',
      2700,
      'Endurance ride outdoors',
      'bike',
      'outdoor',
      'fill',
      30,
    ),
  ]
  return {
    ...severalSportsWeek(monday, madeOn, sessions, [
      {
        day: daysAfter(monday, 3),
        kind: 'bike_run',
        sentence: BRICK_LEFT_OUT_FOR_AN_EVENT,
      },
    ]),
    target_load: 382.1,
    events: [
      {
        day: daysAfter(monday, 5),
        priority: 'B',
        in_week: true,
        light_days: [2, 3, 4].map((offset) => daysAfter(monday, offset)),
      },
    ],
  }
}

/**
 * The `c-event` scene's week from `monday`, invented: a C event on its
 * Wednesday, which stands for one of the week's key sessions, so two are
 * planned, Monday's swim and Friday's ride; nothing on the Wednesday, whose
 * brick of a ride then a run is left out, and nothing on the Sunday, which
 * has no window.
 *
 *   swim  Short swim intervals 1,590 s + Endurance swim in the pool 50 min,
 *         load 35.5 + 40
 *   bike  Long intervals 75 min + Endurance ride outdoors 180 min, load 82.5 + 150
 *   run   Endurance run on the treadmill 45 min, load 38
 *
 * Its target: the plain week's 500 x 6 days / 7.
 */
function cEventWeek(monday: string, madeOn: string): PlannedWeek {
  const serial = (startOf(monday) / DAY_MS) * 10 + 400
  const sessions = [
    sportSession(
      monday,
      serial + 1,
      0,
      '06:30',
      1590,
      'Short swim intervals',
      'swim',
      'pool',
      'key',
      35.5,
    ),
    sportSession(
      monday,
      serial + 2,
      1,
      '06:30',
      3000,
      'Endurance swim in the pool',
      'swim',
      'pool',
      'fill',
      40,
    ),
    sportSession(
      monday,
      serial + 3,
      3,
      '18:30',
      2700,
      'Endurance run on the treadmill',
      'run',
      'treadmill',
      'fill',
      38,
    ),
    sportSession(
      monday,
      serial + 4,
      4,
      '18:00',
      4500,
      'Long intervals',
      'bike',
      'trainer',
      'key',
      82.5,
    ),
    sportSession(
      monday,
      serial + 5,
      5,
      '07:00',
      10800,
      'Endurance ride outdoors',
      'bike',
      'outdoor',
      'long',
      150,
    ),
  ]
  return {
    ...severalSportsWeek(monday, madeOn, sessions, [
      {
        day: daysAfter(monday, 2),
        kind: 'bike_run',
        sentence: BRICK_LEFT_OUT_FOR_AN_EVENT,
      },
    ]),
    target_load: 428.6,
    events: [
      {
        day: daysAfter(monday, 2),
        priority: 'C',
        in_week: true,
        light_days: [],
      },
    ],
  }
}

/**
 * The plan of the `b-event` or the `c-event` scene: the triathlete's, with no
 * A event to count back from, so eight weeks of base, and the one event it
 * read besides, on its week's Saturday (B, three lighter days) or Wednesday
 * (C). One event is in force at a time, so a B or a C event stands alone.
 */
function eventBasePlan(
  scene: 'b-event' | 'c-event',
  monday: string,
  madeOn: string,
): StoredPlan {
  const plan = triathlonPlan(monday, madeOn)
  const week = scene === 'b-event' ? bEventWeek : cEventWeek
  return {
    ...plan,
    event: null,
    events:
      scene === 'b-event'
        ? [{ day: daysAfter(monday, 5), priority: 'B', light_days: 3 }]
        : [{ day: daysAfter(monday, 2), priority: 'C', light_days: 0 }],
    phases: [
      {
        name: 'base',
        first_day: monday,
        last_day: daysAfter(monday, 55),
        no_week: null,
        focus: null,
      },
    ],
    weeks: outlineWeeks(monday, [
      ['base', 'build', week(monday, madeOn).target_load, 'progression'],
      ['base', 'build', 515, 'ramp'],
      ['base', 'build', 530, 'ramp'],
      ['base', 'recovery', 390, 'progression'],
      ['base', 'build', 540, 'ramp'],
      ['base', 'build', 555, 'ramp'],
      ['base', 'build', 570, 'ramp'],
      ['base', 'recovery', 420, 'progression'],
    ]),
  }
}

/** The week of the `b-event` or the `c-event` scene. */
const eventWeek = (
  scene: 'b-event' | 'c-event',
  monday: string,
  madeOn: string,
) =>
  scene === 'b-event' ? bEventWeek(monday, madeOn) : cEventWeek(monday, madeOn)

/**
 * The `thresholds` scene's week from `monday`, invented: the triathlete's
 * week with its long ride on Friday locked. A lock alone is no edit, so the
 * week is not changed by hand.
 */
function thresholdsWeek(monday: string, madeOn: string): PlannedWeek {
  const week = triathlonWeek(monday, madeOn)
  return {
    ...week,
    sessions: week.sessions.map((one) =>
      one.title === 'Endurance ride outdoors' ? { ...one, locked: true } : one,
    ),
  }
}

/** The triathlete's plan: the plan towards an event, made with every threshold. */
function triathlonPlan(monday: string, madeOn: string): StoredPlan {
  const plan = planTowardsEvent(monday, madeOn, false)
  return {
    ...plan,
    event: { name: 'Made-up Fondo of the Lakes', day: daysAfter(monday, 33) },
    weeks: outlineWeeks(
      monday,
      [
        ['base', 'build', 500, 'progression'],
        ['base', 'recovery', 375, 'progression'],
        ['build', 'build', 540, 'ramp'],
        ['taper', 'taper', 340, 'ceiling'],
        ['taper', 'taper', 200, 'ceiling'],
      ],
      5,
    ),
    made_from: {
      ...plan.made_from,
      threshold_pace: TRIATHLON_SNAPSHOT.threshold_pace,
      css: TRIATHLON_SNAPSHOT.css,
      reference_load: 462.5,
      fitness: 55.5,
    },
  }
}

/**
 * The `norwegian` scene's plan: the triathlete's, made with the
 * Norwegian file. It read the run's LTHR for the ceiling of its key runs, and
 * found none confirmed, so `run_lthr` is null.
 */
function norwegianPlan(monday: string, madeOn: string): StoredPlan {
  return {
    ...triathlonPlan(monday, madeOn),
    methodology: {
      id: 'made_up_norwegian',
      name: 'Norwegian',
      installed: true,
      changed: false,
    },
  }
}

/**
 * The `long-distance` scene's plan: the triathlete's, made with Long
 * distance for an invented half distance triathlon on the Sunday of its
 * sixth week, so its first week is the peak's and it took the half's family
 * (`distance`).
 */
function longDistancePlan(monday: string, madeOn: string): StoredPlan {
  const plan = triathlonPlan(monday, madeOn)
  return {
    ...plan,
    methodology: {
      id: LONG_DISTANCE_ID,
      name: 'Long distance',
      installed: true,
      changed: false,
    },
    event: { name: 'Made-up Half of the Hills', day: daysAfter(monday, 41) },
    phases: [
      {
        name: 'peak',
        first_day: monday,
        last_day: daysAfter(monday, 27),
        no_week: null,
        focus: null,
      },
      {
        name: 'taper',
        first_day: daysAfter(monday, 28),
        last_day: daysAfter(monday, 41),
        no_week: null,
        focus: null,
      },
    ],
    weeks: outlineWeeks(monday, [
      ['peak', 'build', 520, 'progression'],
      ['peak', 'build', 540, 'ramp'],
      ['peak', 'build', 560, 'ramp'],
      ['peak', 'recovery', 390, 'progression'],
      ['taper', 'taper', 360, 'ceiling'],
      ['taper', 'taper', 210, 'ceiling'],
    ]),
    made_from: { ...plan.made_from, distance: 'half' },
  }
}

/**
 * The plan of the `focus` or the `test-week` scene: the triathlete's, with no
 * event, that read a marker goal for the FTP with a block of 8 weeks. Under
 * `focus` the block starts on the plan's week and its test week is the eighth
 * from it: the outline is those eight weeks, one base phase with its focus on
 * the bike, the build and recovery weeks counted back so that the test week
 * is a recovery week. Under `test-week` the plan's week is the test week, the
 * last of a block that began seven weeks before: the outline is that one
 * week, a recovery week, and its one phase a base with the focus. Under
 * `test-last-weeks` the plan has an A event of its own on the Saturday of the
 * week after the test week: the outline is those two weeks, one taper phase
 * with no focus.
 */
function markerGoalPlan(
  scene: MarkerGoalScene,
  monday: string,
  madeOn: string,
): StoredPlan {
  const plan = triathlonPlan(monday, madeOn)
  const testMonday = scene === 'focus' ? daysAfter(monday, 49) : monday
  const week = markerGoalWeek(scene, monday, madeOn)
  const marker = {
    marker: 'ftp' as const,
    sport: 'bike' as const,
    block_first_day: daysAfter(testMonday, -49),
    test_week_first_day: testMonday,
    test_week_last_day: daysAfter(testMonday, 6),
  }
  if (scene === 'test-last-weeks') {
    return {
      ...plan,
      event: { name: 'Made-up Spring Gran Fondo', day: daysAfter(monday, 12) },
      events: [],
      marker,
      phases: [
        {
          name: 'taper',
          first_day: monday,
          last_day: daysAfter(monday, 12),
          no_week: null,
          focus: null,
        },
      ],
      weeks: outlineWeeks(
        monday,
        [
          ['taper', 'taper', week.target_load, 'progression'],
          ['taper', 'taper', 180, 'progression'],
        ],
        5,
      ),
    }
  }
  return {
    ...plan,
    event: null,
    events: [],
    marker,
    phases: [
      {
        name: 'base',
        first_day: monday,
        last_day: daysAfter(testMonday, 6),
        no_week: null,
        focus: 'bike',
      },
    ],
    weeks: outlineWeeks(
      monday,
      scene === 'focus'
        ? [
            ['base', 'build', week.target_load, 'progression'],
            ['base', 'build', 515, 'ramp'],
            ['base', 'build', 530, 'ramp'],
            ['base', 'recovery', 390, 'progression'],
            ['base', 'build', 540, 'ramp'],
            ['base', 'build', 555, 'ramp'],
            ['base', 'build', 570, 'ramp'],
            ['base', 'recovery', 420, 'progression'],
          ]
        : [['base', 'recovery', week.target_load, 'progression']],
    ),
  }
}

/** The outline's weeks from the Monday, the first generated. */
function outlineWeeks(
  monday: string,
  plan: [PlanWeek['phase'], PlanWeek['kind'], number, PlanWeek['set_by']][],
  lastDays = 7,
): PlanWeek[] {
  return plan.map(([phase, kind, target, setBy], index) => ({
    week_start: daysAfter(monday, index * 7),
    week_end: daysAfter(monday, index * 7 + 6),
    phase,
    kind,
    planned_days: index === plan.length - 1 ? lastDays : 7,
    target_load: target,
    set_by: setBy,
    generated: index === 0,
  }))
}

/** What one scene keeps of its plans while this server runs. */
interface PlanState {
  plan: StoredPlan | null
  /** The weeks generated, by their Monday, each from the newest plan of it. */
  weeks: Map<string, PlannedWeek>
}

/** A plan towards an invented event five weeks on, its week from `monday`. */
function planTowardsEvent(
  monday: string,
  madeOn: string,
  marked: boolean,
): StoredPlan {
  return {
    made_on: madeOn,
    week_start: monday,
    is_next: true,
    methodology: {
      id: 'made_up_polarized',
      name: 'Polarized 80/20',
      installed: true,
      changed: marked,
    },
    // On the Saturday of the fifth week: its last day is not planned.
    event: { name: 'Made-up Gran Fondo', day: daysAfter(monday, 33) },
    events: [],
    marker: null,
    later_events: [],
    phases: [
      {
        name: 'base',
        first_day: monday,
        last_day: daysAfter(monday, 13),
        no_week: null,
        focus: null,
      },
      {
        name: 'build',
        first_day: daysAfter(monday, 14),
        last_day: daysAfter(monday, 20),
        no_week: null,
        focus: null,
      },
      {
        name: 'taper',
        first_day: daysAfter(monday, 21),
        last_day: daysAfter(monday, 33),
        no_week: marked ? NOTHING_FITS : null,
        focus: null,
      },
    ],
    weeks: outlineWeeks(
      monday,
      [
        ['base', 'build', marked ? 360 : 380, 'progression'],
        ['base', 'recovery', 285.5, 'progression'],
        ['build', 'build', 412.5, 'ramp'],
        // A phase in which no week can be built has a ceiling of 0, as on the server.
        ['taper', 'taper', marked ? 0 : 260, 'ceiling'],
        ['taper', 'taper', marked ? 0 : 150, 'ceiling'],
      ],
      5,
    ),
    made_from: {
      ftp: 250,
      lthr: 165,
      threshold_pace: null,
      css: null,
      run_lthr: null,
      thresholds_applied: false,
      reference_load: 352.5,
      fitness: 41.5,
      series_last_day: madeOn,
      own_split: null,
      thresholds_changed: marked,
      event_changed: marked,
      goal_changed: false,
      distance: null,
      // Made before the weekly rules acted on a plan (stage 4 step 7).
      adaptation: null,
    },
  }
}

/** A plan of eight weeks of base, no event, its week from `monday`. */
function planOfBase(monday: string, madeOn: string): StoredPlan {
  return {
    ...planTowardsEvent(monday, madeOn, false),
    event: null,
    phases: [
      {
        name: 'base',
        first_day: monday,
        last_day: daysAfter(monday, 55),
        no_week: null,
        focus: null,
      },
    ],
    weeks: outlineWeeks(monday, [
      ['base', 'build', 380, 'progression'],
      ['base', 'build', 395, 'ramp'],
      ['base', 'build', 410, 'ramp'],
      ['base', 'recovery', 290, 'progression'],
      ['base', 'build', 415, 'ramp'],
      ['base', 'build', 430, 'ramp'],
      ['base', 'build', 445, 'ramp'],
      ['base', 'recovery', 315, 'progression'],
    ]),
  }
}

function freshPlan(scene: PlanScene): PlanState {
  const thisMonday = mondayOf(dayBefore(0))
  const nextMonday = daysAfter(thisMonday, 7)
  const weeks = new Map<string, PlannedWeek>()
  const keep = (plan: StoredPlan, above: boolean): PlanState => {
    weeks.set(
      plan.week_start,
      plannedWeek(plan.week_start, plan.made_on, above),
    )
    return { plan, weeks }
  }
  switch (scene) {
    case 'planned': {
      // A later A event, ten weeks after the plan's own, which the plan does
      // not plan yet: the outline names it.
      const plan = planTowardsEvent(nextMonday, dayBefore(2), false)
      return keep(
        {
          ...plan,
          later_events: [
            { name: 'Made-up Autumn Classic', day: daysAfter(nextMonday, 103) },
          ],
        },
        false,
      )
    }
    case 'marked':
      return keep(planTowardsEvent(nextMonday, dayBefore(3), true), true)
    case 'under-way': {
      // The week under way, made on the Friday before it (step 8 of stage 4).
      const plan = planOfBase(thisMonday, daysAfter(thisMonday, -3))
      weeks.set(thisMonday, underWayWeek(thisMonday, plan.made_on))
      return { plan, weeks }
    }
    case 'begun':
      // Made on the Friday before its week.
      return keep(planOfBase(thisMonday, daysAfter(thisMonday, -3)), false)
    case 'triathlon': {
      const made = triathlonPlan(nextMonday, dayBefore(1))
      const [plan, week] = withOwnSplit(
        made,
        triathlonWeek(nextMonday, made.made_on),
      )
      weeks.set(nextMonday, week)
      return { plan, weeks }
    }
    case 'brick': {
      const plan = triathlonPlan(nextMonday, dayBefore(1))
      weeks.set(nextMonday, brickWeek(nextMonday, plan.made_on))
      return { plan, weeks }
    }
    case 'brief-refused': {
      const plan = triathlonPlan(nextMonday, dayBefore(1))
      weeks.set(nextMonday, triathlonWeek(nextMonday, plan.made_on))
      return { plan, weeks }
    }
    case 'edited':
    case 'file-changed': {
      const plan = triathlonPlan(nextMonday, dayBefore(1))
      weeks.set(nextMonday, editedWeek(nextMonday, plan.made_on))
      return { plan, weeks }
    }
    case 'two-weeks': {
      // This week, made on the Friday before it by an earlier plan.
      weeks.set(
        thisMonday,
        withAMondayRide(
          plannedWeek(thisMonday, daysAfter(thisMonday, -3), false),
        ),
      )
      return keep(planTowardsEvent(nextMonday, dayBefore(1), false), false)
    }
    case 'norwegian': {
      const plan = norwegianPlan(nextMonday, dayBefore(1))
      weeks.set(nextMonday, norwegianWeek(nextMonday, plan.made_on))
      return { plan, weeks }
    }
    case 'double': {
      const plan = norwegianPlan(nextMonday, dayBefore(1))
      weeks.set(nextMonday, doubleWeek(nextMonday, plan.made_on))
      return { plan, weeks }
    }
    case 'long-distance': {
      const plan = longDistancePlan(nextMonday, dayBefore(1))
      weeks.set(nextMonday, longDistanceWeek(nextMonday, plan.made_on))
      return { plan, weeks }
    }
    case 'b-event':
    case 'c-event': {
      const plan = eventBasePlan(scene, nextMonday, dayBefore(1))
      weeks.set(nextMonday, eventWeek(scene, nextMonday, plan.made_on))
      return { plan, weeks }
    }
    case 'focus':
    case 'test-week':
    case 'test-last-weeks': {
      const plan = markerGoalPlan(scene, nextMonday, dayBefore(1))
      weeks.set(nextMonday, markerGoalWeek(scene, nextMonday, plan.made_on))
      return { plan, weeks }
    }
    case 'removed': {
      const plan = triathlonPlan(nextMonday, dayBefore(1))
      weeks.set(nextMonday, removedWeek(nextMonday, plan.made_on))
      return { plan, weeks }
    }
    case 'history': {
      const plan = triathlonPlan(nextMonday, dayBefore(1))
      weeks.set(nextMonday, historyWeek(nextMonday, plan.made_on))
      return { plan, weeks }
    }
    case 'benchmark': {
      const plan = triathlonPlan(nextMonday, dayBefore(1))
      weeks.set(nextMonday, benchmarkWeek(nextMonday, plan.made_on))
      return { plan, weeks }
    }
    case 'benchmark-planned':
    case 'benchmark-left-out': {
      const plan = benchmarkAskedPlan(scene, nextMonday, dayBefore(1))
      weeks.set(nextMonday, benchmarkAskedWeek(scene, nextMonday, plan.made_on))
      return { plan, weeks }
    }
    case 'thresholds': {
      const plan = triathlonPlan(nextMonday, dayBefore(1))
      weeks.set(nextMonday, thresholdsWeek(nextMonday, plan.made_on))
      return {
        plan: {
          ...plan,
          made_from: { ...plan.made_from, thresholds_changed: true },
        },
        weeks,
      }
    }
    case 'brief': {
      const plan = triathlonPlan(nextMonday, dayBefore(1))
      const week = withBrief(
        brickWeek(nextMonday, plan.made_on),
        A_BRIEF,
        scene,
      )
      weeks.set(nextMonday, week)
      return { plan: withTargetOf(plan, week), weeks }
    }
    case 'written': {
      const plan = triathlonPlan(nextMonday, dayBefore(1))
      weeks.set(nextMonday, writtenWeek(nextMonday, plan.made_on))
      return { plan, weeks }
    }
    case 'brief-typed': {
      const plan = triathlonPlan(nextMonday, dayBefore(1))
      const week = withBrief(
        triathlonWeek(nextMonday, plan.made_on),
        { load: 600, why: 'Made-up: a bigger week while there is time for it' },
        scene,
      )
      weeks.set(nextMonday, week)
      return { plan: withTargetOf(plan, week), weeks }
    }
    default:
      return { plan: null, weeks }
  }
}

const storedPlans = new Map<PlanScene, PlanState>()

function planStateOf(scene: PlanScene): PlanState {
  let found = storedPlans.get(scene)
  if (found === undefined) {
    found = freshPlan(scene)
    storedPlans.set(scene, found)
  }
  return found
}

const planHasAthlete = (scene: PlanScene, inputs: Inputs, history: History) =>
  scene !== 'no-athlete' && hasAthlete(inputs, history)

/**
 * What the `missing` scene says is missing. A sync too old and no FTP are
 * fixed by the scene, whatever is synced or confirmed here. No methodology
 * follows the methodology of the address's scene, as it stands while this
 * server runs: choosing one on Settings takes it off the list.
 */
function missingIn(
  methodology: MethodologyScene,
  inputs: Inputs,
  history: History,
): MissingCase[] {
  const chosen = methodologies(methodology, inputs, history).chosen
  return chosen === null
    ? ['stale_sync', 'no_ftp', 'no_methodology']
    : ['stale_sync', 'no_ftp']
}

function planAnswer(
  scene: PlanScene,
  methodology: MethodologyScene,
  inputs: Inputs,
  history: History,
): Plan {
  if (!planHasAthlete(scene, inputs, history)) {
    return {
      athlete: false,
      today: null,
      next: null,
      missing: [],
      not_meant_for_goal: null,
      plan: null,
    }
  }
  const nextMonday = daysAfter(mondayOf(dayBefore(0)), 7)
  const state = planStateOf(scene)
  const missing: MissingCase[] =
    scene === 'missing' ? missingIn(methodology, inputs, history) : []
  return {
    athlete: true,
    today: dayBefore(0),
    next: {
      week_start: nextMonday,
      week_end: daysAfter(nextMonday, 6),
      planned: state.weeks.has(nextMonday),
      edited: state.weeks.get(nextMonday)?.edited ?? false,
    },
    missing: missing.map((one) => ({
      case: one,
      sentence: MISSING_SENTENCES[one],
    })),
    not_meant_for_goal: notMeantForGoal(methodology),
    plan:
      state.plan === null
        ? null
        : {
            ...state.plan,
            is_next: state.plan.week_start === nextMonday,
            made_from: {
              ...state.plan.made_from,
              // The week's thresholds: those applied, while an apply stands.
              ...(thresholdsApplied(scene, state) ? THRESHOLDS_IN_FORCE : {}),
              thresholds_applied: thresholdsApplied(scene, state),
              thresholds_changed: thresholdsOutdated(scene, state),
            },
          },
  }
}

/** The week Generate makes today in a scene, from its Monday, before a brief. */
function madeWeekOf(scene: PlanScene, monday: string): PlannedWeek {
  return withBricks(scene)
    ? brickWeek(monday, dayBefore(0))
    : scene === 'norwegian'
      ? norwegianWeek(monday, dayBefore(0))
      : scene === 'double'
        ? doubleWeek(monday, dayBefore(0))
        : scene === 'b-event' || scene === 'c-event'
          ? eventWeek(scene, monday, dayBefore(0))
          : scene === 'long-distance'
            ? longDistanceWeek(monday, dayBefore(0))
            : withMarkerGoal(scene)
              ? markerGoalWeek(scene, monday, dayBefore(0))
              : withBenchmarkAsked(scene)
                ? benchmarkAskedWeek(scene, monday, dayBefore(0))
                : ofSeveralSports(scene)
                  ? triathlonWeek(monday, dayBefore(0))
                  : plannedWeek(monday, dayBefore(0), false)
}

/** Generate, roughly as the server does: what it refuses, and the plan it stores. */
function generate(
  sent: unknown,
  scene: PlanScene,
  methodology: MethodologyScene,
  inputs: Inputs,
  history: History,
): { status: number; body: unknown } {
  if (!planHasAthlete(scene, inputs, history)) return NO_ATHLETE
  const now = planAnswer(scene, methodology, inputs, history)
  // The request names its week; any but the scene's next week is refused.
  const asked = (sent as Partial<GenerateSent> | null)?.week_start
  if (asked !== now.next!.week_start) return NOT_THE_WEEK
  if (now.missing.length > 0) {
    // Every sentence, in order, joined by a space, without the last full stop.
    const said = now.missing.map((one) => one.sentence).join(' ')
    return { status: 409, body: { detail: said.replace(/\.$/, '') } }
  }
  if (scene === 'refused') return NO_WEEK_PASSES
  const brief = (sent as Partial<GenerateSent> | null)?.brief ?? null
  // A load above the most is refused only in a week that aims at nothing; in
  // any other it is taken as typed and the week warns (decided by the athlete
  // on 2026-12-11), as withBrief makes it.
  const { most, above_most } = briefOptions(scene, now.next!.week_start).load
  if (
    brief?.load != null &&
    most !== null &&
    brief.load > most &&
    above_most === 'refused'
  ) {
    return LOAD_ABOVE_MOST
  }
  const replace = (sent as Partial<GenerateSent> | null)?.replace === true
  const state = planStateOf(scene)
  const monday = now.next!.week_start
  // A week holding a locked session that is listed is refused before
  // ALREADY_PLANNED, as on the server, whatever replace says.
  const held = state.weeks.get(monday)?.sessions ?? []
  if (held.some((one) => one.locked)) return HOLDS_LOCKED
  if (now.next!.planned && !replace) return ALREADY_PLANNED
  // The events of the week it replaces are to be removed at the next Publish.
  const replaced = state.weeks.get(monday)
  if (replaced !== undefined) publishedWeekReplaced(scene, replaced)
  // Made today: a plan made again shows another day than the one it replaces.
  const plan =
    scene === 'begun'
      ? planOfBase(monday, dayBefore(0))
      : scene === 'norwegian' || scene === 'double'
        ? norwegianPlan(monday, dayBefore(0))
        : scene === 'b-event' || scene === 'c-event'
          ? eventBasePlan(scene, monday, dayBefore(0))
          : scene === 'long-distance'
            ? longDistancePlan(monday, dayBefore(0))
            : withMarkerGoal(scene)
              ? markerGoalPlan(scene, monday, dayBefore(0))
              : withBenchmarkAsked(scene)
                ? benchmarkAskedPlan(scene, monday, dayBefore(0))
                : ofSeveralSports(scene)
                  ? triathlonPlan(monday, dayBefore(0))
                  : planTowardsEvent(monday, dayBefore(0), false)
  const made = madeWeekOf(scene, monday)
  // The brief sent is kept with the plan, and the week says what it set.
  const briefed = brief === null ? made : withBrief(made, brief, scene)
  // The triathlon scene's plan is made with the athlete's own split.
  const [ownPlan, week] =
    scene === 'triathlon' ? withOwnSplit(plan, briefed) : [plan, briefed]
  state.plan = withTargetOf(ownPlan, week)
  historyGenerated(scene, replaced, week)
  state.weeks.set(monday, week)
  return { status: 200, body: planAnswer(scene, methodology, inputs, history) }
}

// --- the week's brief -------------------------------------------------------------------------

/** The server's sentence of a brief whose load is above the most, copied from `app/planner/brief.py`. */
const LOAD_ABOVE_MOST = {
  status: 422,
  body: { detail: 'The load asked is more than this week may carry' },
}

/** Every length from the least to the most, one step apart, in seconds. */
function lengthsOf(least: number, most: number, step: number): number[] {
  const lengths: number[] = []
  for (let seconds = least; seconds <= most; seconds += step) {
    lengths.push(seconds)
  }
  return lengths
}

/** The key templates a brief of the bike alone may ask, invented. */
const BIKE_TEMPLATES: WeekBriefOptions['keys']['templates'] = [
  {
    id: 'bike_short_intervals',
    name: 'Short intervals',
    sport: 'bike',
    long: false,
    levels: 5,
    level: 1,
  },
  {
    id: 'bike_long_intervals',
    name: 'Long intervals',
    sport: 'bike',
    long: false,
    levels: 3,
    level: 0,
  },
  {
    id: 'bike_over_unders',
    name: 'Over-unders',
    sport: 'bike',
    long: false,
    levels: 4,
    level: 0,
  },
]

/** The key templates of a plan of the three sports, invented. */
const SEVERAL_TEMPLATES: WeekBriefOptions['keys']['templates'] = [
  ...BIKE_TEMPLATES.slice(0, 2),
  {
    id: 'run_short_intervals',
    name: 'Short run intervals',
    sport: 'run',
    long: false,
    levels: 3,
    level: 0,
  },
  {
    id: 'run_long_intervals',
    name: 'Long run intervals',
    sport: 'run',
    long: false,
    levels: 3,
    level: 1,
  },
  {
    id: 'swim_short_intervals',
    name: 'Short swim intervals',
    sport: 'swim',
    long: false,
    levels: 4,
    level: 0,
  },
  {
    id: 'swim_css_set',
    name: 'CSS hundreds',
    sport: 'swim',
    long: false,
    levels: null,
    level: null,
  },
]

/**
 * The key templates of the `long-distance` scene's week, the peak's of the
 * Long distance for a half distance triathlon: its general ones, then
 * its half's family, each saying whether it is its sport's long session.
 */
// A plan towards a half is offered the half's own group alone in a peak week,
// as the server offers it: the general templates are not among them.
const LONG_DISTANCE_BRIEF_TEMPLATES: WeekBriefOptions['keys']['templates'] =
  LONG_DISTANCE_HALF.map((one) => ({
    id: one.id,
    name: one.name,
    // Every template of Long distance is of a planned sport.
    sport: one.sport as PlannedSport,
    long: one.long,
    levels: 3,
    level: 0,
  }))

/**
 * What a brief of the scene's week from `monday` may hold, invented in the
 * scene's own terms: the bike alone has no split, no brick day and no long
 * run; the scenes of three sports have them all, the brick and brief scenes
 * the brick scene's two brick days, and the long-distance scene the peak's
 * templates of Long distance.
 */
function briefOptions(scene: PlanScene, monday: string): WeekBriefOptions {
  const date = (day: Weekday) => daysAfter(monday, WEEKDAYS.indexOf(day))
  const base = {
    week_start: monday,
    week_end: daysAfter(monday, 6),
    phase: 'base' as const,
    kind: 'build' as const,
    planned_days: 7,
  }
  if (!ofSeveralSports(scene)) {
    return {
      ...base,
      sports: ['bike'],
      refused:
        scene === 'refused' ? (NO_WEEK_PASSES.body.detail as string) : null,
      load: {
        methodology: 380,
        set_by: 'progression',
        most: 412.5,
        above_most: 'warned',
      },
      split: {
        step: 5,
        least: 10,
        methodology: [{ sport: 'bike', share: 1 }],
        suggested: [{ sport: 'bike', percent: 100 }],
        source: 'default',
      },
      bricks: [],
      days: WEEKDAYS.map((day) => ({
        day,
        date: date(day),
        allowed: day === 'mon' ? [] : ['bike'],
      })),
      keys: {
        least: 1,
        most: 2,
        per_sport: [{ sport: 'bike', most: 2 }],
        templates: BIKE_TEMPLATES,
        methodology: [
          { template: 'bike_long_intervals', level: 0 },
          { template: 'bike_over_unders', level: 0 },
        ],
      },
      long: [
        {
          sport: 'bike',
          least: 3600,
          most: 10800,
          lengths: lengthsOf(3600, 10800, 900),
          methodology: 9000,
        },
      ],
    }
  }
  const allowed: Record<Weekday, PlannedSport[]> = {
    mon: ['swim'],
    tue: ['bike', 'swim'],
    wed: ['bike', 'run', 'swim'],
    thu: ['run'],
    fri: ['bike', 'run'],
    sat: ['bike', 'run'],
    sun: [],
  }
  const longDistance = scene === 'long-distance'
  // A recovery week asked for the benchmark ride: its target is the most, its
  // one key session the ride of Long intervals, and no ride of it is called
  // long (step B4, part 2).
  const recovery = withBenchmarkAsked(scene)
  return {
    ...base,
    ...(longDistance ? { phase: 'peak' as const } : {}),
    ...(recovery ? { kind: 'recovery' as const } : {}),
    sports: ['bike', 'run', 'swim'],
    refused: null,
    load:
      scene === 'brief-refused'
        ? // A week that aims at nothing: no load above 0 is taken.
          {
            methodology: 0,
            set_by: 'progression',
            most: 0,
            above_most: 'refused',
          }
        : scene === 'test-week'
          ? {
              methodology: 400,
              set_by: 'progression',
              most: 400,
              above_most: 'warned',
            }
          : recovery
            ? {
                methodology: BENCHMARK_WEEK_TARGET[scene],
                set_by: 'progression',
                most: BENCHMARK_WEEK_TARGET[scene],
                above_most: 'warned',
              }
            : {
                methodology: 500,
                set_by: 'progression',
                most: 540,
                above_most: 'warned',
              },
    // The triathlon scene's week aims at the athlete's own split.
    split:
      scene === 'triathlon'
        ? {
            step: 5,
            least: 10,
            methodology: OWN_SPLIT.map(({ sport, percent }) => ({
              sport,
              share: percent / 100,
            })),
            suggested: OWN_SPLIT,
            source: 'athlete',
          }
        : {
            step: 5,
            least: 10,
            methodology: [
              { sport: 'bike', share: 0.5 },
              { sport: 'run', share: 0.35 },
              { sport: 'swim', share: 0.15 },
            ],
            suggested: [
              { sport: 'bike', percent: 50 },
              { sport: 'run', percent: 35 },
              { sport: 'swim', percent: 15 },
            ],
            source: 'default',
          },
    bricks: withBricks(scene)
      ? [
          {
            day: 'wed',
            date: date('wed'),
            kinds: ['bike_run', 'swim_bike', 'swim_run', 'swim_bike_run'],
            preferred: 'swim_run',
            methodology: 'swim_run',
          },
          {
            day: 'sat',
            date: date('sat'),
            kinds: ['bike_run'],
            preferred: 'bike_run',
            methodology: 'bike_run',
          },
        ]
      : [
          {
            day: 'sat',
            date: date('sat'),
            kinds: ['bike_run'],
            preferred: 'bike_run',
            // Every second week: this one holds none.
            methodology: null,
          },
        ],
    days: WEEKDAYS.map((day) => ({
      day,
      date: date(day),
      allowed: allowed[day],
    })),
    keys: {
      // A marker goal's test week takes no key session from a brief: its one
      // key session is the test, which is no template (step 16 of stage 3).
      least: scene === 'test-week' ? 0 : longDistance ? 3 : recovery ? 1 : 2,
      most: scene === 'test-week' ? 0 : longDistance ? 4 : recovery ? 2 : 3,
      per_sport: [
        { sport: 'bike', most: 2 },
        { sport: 'run', most: longDistance ? 2 : 1 },
        { sport: 'swim', most: 1 },
      ],
      templates: longDistance
        ? LONG_DISTANCE_BRIEF_TEMPLATES
        : SEVERAL_TEMPLATES,
      methodology: longDistance
        ? [
            { template: 'bike_half_race_pace', level: 0 },
            { template: 'run_half_race_pace', level: 0 },
            { template: 'swim_half_race_pace', level: 0 },
            { template: 'bike_half_durability', level: 0 },
          ]
        : scene === 'test-week'
          ? [{ template: 'bike_ftp_test_20', level: null }]
          : recovery
            ? [{ template: 'bike_long_intervals', level: 0 }]
            : scene === 'focus'
              ? [
                  { template: 'bike_long_intervals', level: 0 },
                  { template: 'run_short_intervals', level: 0 },
                ]
              : [
                  { template: 'bike_long_intervals', level: 0 },
                  { template: 'run_short_intervals', level: 0 },
                  { template: 'swim_short_intervals', level: 0 },
                ],
    },
    long: [
      {
        sport: 'bike',
        least: 3600,
        most: 10800,
        lengths: lengthsOf(3600, 10800, 900),
        // A recovery week with the benchmark ride asked has no long ride.
        methodology: scene === 'test-week' ? 9000 : recovery ? null : 10800,
      },
      {
        sport: 'run',
        least: 1800,
        most: 5400,
        lengths: lengthsOf(1800, 5400, 300),
        // The test week has no long run, nor has the week the ride is left out of.
        methodology:
          scene === 'test-week' || scene === 'benchmark-left-out' ? null : 4500,
      },
    ],
  }
}

/** `GET /plan/brief`: refused as Generate refuses, in its order; else the scene's options. */
function weekBrief(
  weekStart: string,
  scene: PlanScene,
  methodology: MethodologyScene,
  inputs: Inputs,
  history: History,
): { status: number; body: unknown } {
  if (!planHasAthlete(scene, inputs, history)) return NO_ATHLETE
  const now = planAnswer(scene, methodology, inputs, history)
  if (weekStart !== now.next!.week_start) return NOT_THE_WEEK
  if (now.missing.length > 0) {
    const said = now.missing.map((one) => one.sentence).join(' ')
    return { status: 409, body: { detail: said.replace(/\.$/, '') } }
  }
  return { status: 200, body: briefOptions(scene, weekStart) }
}

/** The brief of the `brief` scene's week: every field set, with a reason. */
const A_BRIEF: BriefSent = {
  load: 480,
  split: { bike: 50, run: 35, swim: 15 },
  bricks: [{ day: 'sat', kind: 'bike_run' }],
  days: {
    mon: ['swim'],
    tue: ['bike', 'swim'],
    wed: ['run', 'swim'],
    thu: ['run'],
    fri: ['bike', 'run'],
    sat: ['bike', 'run'],
  },
  keys: [
    { template: 'bike_long_intervals', level: 1 },
    { template: 'run_short_intervals' },
    { template: 'swim_short_intervals', level: 0 },
  ],
  long: { bike: 10800, run: 4500 },
  why: 'Made-up: a race rehearsal on Saturday, so no swim and run brick midweek',
}

const SPORT_ORDER: PlannedSport[] = ['bike', 'run', 'swim']

/**
 * The week as made with a brief, roughly as the server answers it: the brief
 * as its plan's copy holds it, in the server's orders, its target set by the
 * brief when the brief sets the load, and no brick left out when the brief
 * says which bricks the week has. The sessions stay the scene's own.
 */
function withBrief(
  week: PlannedWeek,
  brief: BriefSent,
  scene: PlanScene,
): PlannedWeek {
  const templates = briefOptions(scene, week.week_start).keys.templates
  const set: WeekBriefSet = {
    by: 'athlete',
    why: brief.why?.trim() ? brief.why : null,
    load: brief.load ?? null,
    split:
      brief.split == null
        ? null
        : SPORT_ORDER.flatMap((sport) => {
            const percent = brief.split?.[sport]
            return percent === undefined ? [] : [{ sport, percent }]
          }),
    bricks:
      brief.bricks == null
        ? null
        : [...brief.bricks].sort(
            (a, b) => WEEKDAYS.indexOf(a.day) - WEEKDAYS.indexOf(b.day),
          ),
    days:
      brief.days == null
        ? null
        : WEEKDAYS.flatMap((day) => {
            const sports = brief.days?.[day]
            return sports === undefined
              ? []
              : [
                  {
                    day,
                    sports: SPORT_ORDER.filter((one) => sports.includes(one)),
                  },
                ]
          }),
    keys:
      brief.keys == null
        ? null
        : brief.keys.map((one) => ({
            template: one.template,
            name:
              templates.find((each) => each.id === one.template)?.name ??
              one.template,
            level: one.level ?? null,
          })),
    long:
      brief.long == null
        ? null
        : SPORT_ORDER.flatMap((sport) => {
            const seconds = brief.long?.[sport]
            return seconds === undefined ? [] : [{ sport, seconds }]
          }),
  }
  // A load typed above the most is taken as typed, and Generate stores the
  // ramp rule's warning with the week (decided by the athlete on 2026-12-11).
  const { most } = briefOptions(scene, week.week_start).load
  const typed = set.load !== null && most !== null && set.load > most
  return {
    ...week,
    ...(set.load === null
      ? {}
      : { target_load: set.load, set_by: 'brief' as const }),
    left_out: set.bricks === null ? week.left_out : [],
    brief: set,
    ...(typed ? { warnings: [...week.warnings, RAMP_WARNING] } : {}),
  }
}

/** The ramp rule's warning, the server's sentence copied from `app/validation/violation.py`. */
const RAMP_WARNING: EditViolation = {
  invariant: 'W-RAMP',
  case: 'above_max',
  sentence:
    "The week's planned load raises fitness by more than the methodology allows.",
  day: null,
  start: null,
  new: true,
}

/** The plan with its generated week's target and what set it, as its week has them. */
function withTargetOf(plan: StoredPlan, week: PlannedWeek): StoredPlan {
  return {
    ...plan,
    weeks: plan.weeks.map((one) =>
      one.generated
        ? { ...one, target_load: week.target_load, set_by: week.set_by }
        : one,
    ),
  }
}

/** The weeks generated in the whole weeks that share a day with the period. */
function planWeeks(
  from: string,
  to: string,
  scene: PlanScene,
  inputs: Inputs,
  history: History,
): { status: number; body: unknown } {
  if (!A_DAY.test(from) || !A_DAY.test(to) || from > to) {
    return { status: 422, body: { detail: 'The period is not one' } }
  }
  if (!planHasAthlete(scene, inputs, history)) {
    return { status: 200, body: { weeks: [] } satisfies PlanWeeks }
  }
  const first = mondayOf(from)
  const last = mondayOf(to)
  const weeks = [...planStateOf(scene).weeks.values()]
    .filter((one) => one.week_start >= first && one.week_start <= last)
    .sort((a, b) => a.week_start.localeCompare(b.week_start))
  return { status: 200, body: { weeks } satisfies PlanWeeks }
}

// --- editing a generated week (step 12 of stage 3) ---------------------------------------------

/** The server's sentences, copied from `app/editing/store.py` and `app/editing/commands.py`. */
const NOT_GENERATED = {
  status: 409,
  body: { detail: 'That week has not been generated' },
}
const EDIT_FILE_CHANGED =
  'This week was made with a methodology file that is no longer installed. It cannot be edited'
const NOT_AS_PREVIEWED = {
  status: 409,
  body: {
    detail:
      'The week is no longer as it was previewed. Preview the change again',
  },
}
const COMMAND_SENTENCES = {
  no_such_session: 'There is no such session in this week',
  past_day: 'A session is not moved to a day that has passed',
  no_such_template: "This week's methodology has no such template",
  changes_nothing: 'This change leaves the week as it was',
  no_such_change: 'There is no such change of this week',
  already_as_before:
    'The sessions of that change are already as they were before it',
  past_change: 'A change that reaches a day that has passed is not reverted',
  regenerate_not_alone: 'A week is made again in a change of its own',
  no_day_left: 'That week has no day left to plan',
  apply_not_alone: 'Thresholds are applied in a change of their own',
  thresholds_already: 'This week is already on the thresholds in force',
} as const

const refusedCommand = (refusal: keyof typeof COMMAND_SENTENCES) => ({
  status: 422,
  body: { detail: COMMAND_SENTENCES[refusal] },
})

/** An invented template a replace or an add may name. */
interface MockTemplate extends EditTemplate {
  /** The length of a key session at its first level; each level up adds ten minutes. */
  base: number
  environment: PlanSession['environment']
}

const EASY_LENGTHS = {
  bike: lengthsOf(2700, 7200, 300),
  run: lengthsOf(1800, 5400, 300),
  swim: lengthsOf(1200, 3600, 300),
}

const easyTemplate = (
  id: string,
  name: string,
  sport: PlannedSport,
  environment: PlanSession['environment'],
): MockTemplate => ({
  id,
  name,
  sport,
  key: false,
  levels: null,
  lengths: EASY_LENGTHS[sport],
  base: 0,
  environment,
})

const keyTemplate = (
  id: string,
  name: string,
  sport: PlannedSport,
  levels: number | null,
  base: number,
  environment: PlanSession['environment'],
): MockTemplate => ({
  id,
  name,
  sport,
  key: true,
  levels,
  lengths: null,
  base,
  environment,
})

/** The templates of a week of the bike alone, invented: keys first, as the server lists them. */
const BIKE_EDIT_TEMPLATES: MockTemplate[] = [
  keyTemplate(
    'bike_short_intervals',
    'Short intervals',
    'bike',
    5,
    3600,
    'trainer',
  ),
  keyTemplate(
    'bike_long_intervals',
    'Long intervals',
    'bike',
    3,
    4500,
    'trainer',
  ),
  easyTemplate(
    'bike_endurance_trainer',
    'Endurance ride indoors',
    'bike',
    'trainer',
  ),
  easyTemplate(
    'bike_endurance_outdoor',
    'Endurance ride outdoors',
    'bike',
    'outdoor',
  ),
]

/** The templates of a week of the three sports, invented. */
const SEVERAL_EDIT_TEMPLATES: MockTemplate[] = [
  ...BIKE_EDIT_TEMPLATES.slice(0, 2),
  keyTemplate(
    'run_short_intervals',
    'Short run intervals',
    'run',
    3,
    3180,
    'outdoor',
  ),
  keyTemplate('swim_css_set', 'CSS hundreds', 'swim', null, 2700, 'pool'),
  BIKE_EDIT_TEMPLATES[2]!,
  BIKE_EDIT_TEMPLATES[3]!,
  easyTemplate(
    'run_endurance_treadmill',
    'Endurance run on the treadmill',
    'run',
    'treadmill',
  ),
  easyTemplate(
    'run_endurance_outdoor',
    'Endurance run outdoors',
    'run',
    'outdoor',
  ),
  easyTemplate(
    'swim_endurance_pool',
    'Endurance swim in the pool',
    'swim',
    'pool',
  ),
]

/** The benchmark ride: 10 min easy, 60 min steady, 5 min easy; its load is invented. */
const BENCHMARK_SECONDS = 4500
const BENCHMARK_LOAD = 57.2

/** Not key, with neither levels nor lengths: always the same session. */
const BENCHMARK_TEMPLATE: MockTemplate = {
  ...BENCHMARK,
  sport: 'bike',
  key: false,
  levels: null,
  lengths: null,
  base: BENCHMARK_SECONDS,
  environment: 'trainer',
}

const isBenchmark = (one: { title: string }) => one.title === BENCHMARK.name

/** The FTP each benchmark ride of a stored week was made on, its series', by its id. */
const benchmarkFtps = new Map<string, number>()

/** What a replace or an add may name, the benchmark ride last while the series takes one. */
const editTemplatesOf = (scene: PlanScene, benchmark = false) => [
  ...(ofSeveralSports(scene) ? SEVERAL_EDIT_TEMPLATES : BIKE_EDIT_TEMPLATES),
  ...(benchmark ? [BENCHMARK_TEMPLATE] : []),
]

/** The template a session was made from, found by its title and sport, as this stand-in names them. */
const templateOfSession = (scene: PlanScene, one: PlanSession) =>
  editTemplatesOf(scene).find(
    (each) => each.name === one.title && each.sport === one.sport,
  )

/** The windows of the day as the scene's availability holds them now. */
function windowsOn(
  day: string,
  inputs: Inputs,
): EditOptions['days'][number]['windows'] {
  const weekday = WEEKDAYS[(startOf(day) / DAY_MS + 3) % 7]!
  return weekOf(inputs).week.find((one) => one.day === weekday)?.windows ?? []
}

/**
 * The commands a session takes, by simple fixed rules of this stand-in (the
 * real rules are the server's, `app/editing/options.py`): nothing on a day
 * that has passed; a skipped session only a delete and a lock or an unlock;
 * any other session a move, a swap, a replace, a change of length when it is
 * easy, a change of level when it is key and its template has levels, a
 * skip, a delete and a lock or an unlock.
 */
function takesOf(scene: PlanScene, one: PlanSession, today: string) {
  const lock: SessionCommand = one.locked ? 'unlock_session' : 'lock_session'
  if (one.day < today) return { takes: [], lengths: null, levels: null }
  if (one.skipped) {
    return {
      takes: ['delete_session', lock] as SessionCommand[],
      lengths: null,
      levels: null,
    }
  }
  // A session the coach wrote has no template: nothing to scale its length
  // or its level from (step C4 of the coach).
  if (one.written) {
    return {
      takes: [
        'move_session',
        'swap_sessions',
        'replace_session',
        'skip_session',
        'delete_session',
        lock,
      ] as SessionCommand[],
      lengths: null,
      levels: null,
    }
  }
  const template = templateOfSession(scene, one)
  const levels = one.key ? (template?.levels ?? null) : null
  // A benchmark ride is always the same length.
  const resizes = !one.key && !isBenchmark(one)
  const takes: SessionCommand[] = [
    'move_session',
    'swap_sessions',
    'replace_session',
    ...(resizes ? ['resize_session' as const] : []),
    ...(levels === null ? [] : ['change_level' as const]),
    'skip_session',
    'delete_session',
    lock,
  ]
  return {
    takes,
    lengths: resizes ? EASY_LENGTHS[one.sport] : null,
    levels,
  }
}

/** GET /commands/options: what an edit of the scene's week from `monday` may hold. */
function editOptions(
  monday: string,
  scene: PlanScene,
  inputs: Inputs,
  history: History,
  benchmarkFtp: number | null,
): { status: number; body: unknown } {
  if (!planHasAthlete(scene, inputs, history)) return NO_ATHLETE
  const week = planStateOf(scene).weeks.get(monday)
  if (week === undefined) return NOT_GENERATED
  if (scene === 'file-changed') {
    return {
      status: 200,
      body: {
        week_start: week.week_start,
        week_end: week.week_end,
        refused: EDIT_FILE_CHANGED,
        days: [],
        sessions: [],
        templates: [],
        adds: false,
        regenerates: false,
        applies_thresholds: false,
        adapts: false,
      } satisfies EditOptions,
    }
  }
  const today = dayBefore(0)
  const days = Array.from({ length: 7 }, (_, index) => {
    const date = daysAfter(monday, index)
    return { date, open: date >= today, windows: windowsOn(date, inputs) }
  })
  const templates = editTemplatesOf(scene, benchmarkFtp !== null).map(
    ({ base: _base, environment: _environment, ...one }) => one,
  )
  return {
    status: 200,
    body: {
      week_start: week.week_start,
      week_end: week.week_end,
      refused: null,
      days,
      sessions: week.sessions.map((one) => ({
        id: one.id,
        ...takesOf(scene, one, today),
      })),
      templates,
      adds: days.some((one) => one.open) && templates.length > 0,
      regenerates: regeneratesWeek(week, scene),
      applies_thresholds:
        scene === 'thresholds' &&
        planStateOf(scene).plan?.week_start === monday &&
        thresholdsOutdated(scene, planStateOf(scene)),
      // The week holds today: it is the week under way (step 8 of stage 4).
      adapts: week.week_start <= today && today <= week.week_end,
    } satisfies EditOptions,
  }
}

/**
 * Whether the week is offered "Make again": it holds a day from today on, it
 * was changed since it was generated or last made again (its newest change
 * is not a week made again), and making it again changes something, which
 * `madeAgain` itself says, as the server asks the command itself.
 */
function regeneratesWeek(week: PlannedWeek, scene: PlanScene): boolean {
  const newest = currentChanges(scene, week)[0]
  return (
    week.week_end >= dayBefore(0) &&
    newest !== undefined &&
    !newest.kinds.every((kind) => kind === 'regenerate_week') &&
    Array.isArray(madeAgain(week, scene))
  )
}

/**
 * Whether the scene's plan was made with thresholds that no longer hold: so
 * its plan says, until thresholds are applied to its week by a change that
 * stands (not reverted). Only `thresholds` takes an apply; `marked` says so
 * and offers none.
 */
function thresholdsOutdated(scene: PlanScene, state: PlanState): boolean {
  if (state.plan === null || !state.plan.made_from.thresholds_changed) {
    return false
  }
  return !thresholdsApplied(scene, state)
}

/**
 * Whether thresholds were applied to the plan's week by a change that stands
 * (not reverted): then "Made from" answers the thresholds applied, those in
 * force, and says so. Only `thresholds` takes an apply, so every other scene
 * answers false.
 */
function thresholdsApplied(scene: PlanScene, state: PlanState): boolean {
  if (state.plan === null) return false
  const week = state.weeks.get(state.plan.week_start)
  return (
    week !== undefined &&
    currentChanges(scene, week).some(
      (one) => one.kinds.includes('apply_threshold') && !one.reverted,
    )
  )
}

/** The week the scene's Generate makes from `monday`, as `generate` makes it. */
function generatedWeek(
  scene: PlanScene,
  monday: string,
  madeOn: string,
): PlannedWeek {
  if (withBricks(scene)) return brickWeek(monday, madeOn)
  if (withMarkerGoal(scene)) return markerGoalWeek(scene, monday, madeOn)
  if (withBenchmarkAsked(scene)) {
    return benchmarkAskedWeek(scene, monday, madeOn)
  }
  if (ofSeveralSports(scene)) return triathlonWeek(monday, madeOn)
  return plannedWeek(monday, madeOn, scene === 'marked')
}

/**
 * An easy session of a week made again, invented: one length shorter among
 * those its page has a text for, or the longest when it is the shortest; a
 * key session, a leg of a brick and a session of a single length stay as
 * they are. Its load follows its length.
 */
function madeShorter(one: PlanSession): PlanSession {
  if (one.key || one.brick !== null) return one
  const texts: Record<string, Record<number, string>> = {
    'Endurance run outdoors': EASY_RUN_TEXT,
    'Endurance run on the treadmill': EASY_RUN_TEXT,
    'Endurance swim in the pool': EASY_SWIM_TEXT,
    'Endurance ride outdoors': OUTDOORS_TEXT,
    'Endurance ride indoors': TRAINER_TEXT,
  }
  const table = texts[one.title]
  if (table === undefined) return one
  const lengths = Object.keys(table)
    .map(Number)
    .sort((a, b) => a - b)
  const shorter =
    lengths.filter((length) => length < one.seconds).pop() ?? lengths.at(-1)
  if (shorter === undefined || shorter === one.seconds) return one
  return {
    ...one,
    seconds: shorter,
    load: round((one.load * shorter) / one.seconds),
  }
}

/** A session's fields as the week shows them, its id left out. */
const asShown = (one: Edited) =>
  JSON.stringify([
    one.day,
    one.start,
    one.seconds,
    one.title,
    one.sport,
    one.environment,
    one.key,
    one.level,
    one.load,
    one.brick,
    one.origin,
    one.locked,
    one.skipped,
  ])

/**
 * The week made again, well enough to show (step 14 of stage 3): kept, every
 * session of a day that has passed, every locked and every skipped one, and
 * every leg of a brick on a day with a locked leg, and a benchmark ride,
 * locked or not; the rest as the scene's
 * Generate makes them on the days from today on, each easy one shorter
 * (`madeShorter`) and on the thresholds in force once they were applied,
 * less those on a day with a kept leg of a brick or that a kept session of
 * the same day holds by its title or its start. A session
 * made as one that stands is that session, with its id; any other is added,
 * the engine's and not locked, and the sessions it replaces are gone. A week
 * with no day left, or that would come out as it is, is refused.
 */
function madeAgain(
  week: PlannedWeek,
  scene: PlanScene,
): Edited[] | { status: number; body: unknown } {
  const today = dayBefore(0)
  if (week.week_end < today) return refusedCommand('no_day_left')
  const lockedLegs = new Set(
    week.sessions
      .filter(
        (one) =>
          one.day >= today && one.brick !== null && one.locked && !one.skipped,
      )
      .map((one) => one.day),
  )
  const kept = week.sessions.filter(
    (one) =>
      one.day < today ||
      one.skipped ||
      one.locked ||
      isBenchmark(one) ||
      (one.brick !== null && lockedLegs.has(one.day)),
  )
  const replaced = week.sessions.filter((one) => !kept.includes(one))
  // Made on the week's thresholds: those in force once they were applied.
  const state = planStateOf(scene)
  const applied =
    state.plan?.made_from.thresholds_changed === true &&
    !thresholdsOutdated(scene, state)
  const made = generatedWeek(scene, week.week_start, week.made_on)
    .sessions.filter(
      (one) =>
        one.day >= today &&
        !lockedLegs.has(one.day) &&
        !kept.some(
          (each) =>
            each.day === one.day &&
            (each.title === one.title || each.start === one.start),
        ),
    )
    .map((one) =>
      applied
        ? onThresholdsInForce(madeShorter(one), weekThresholds(scene))
        : madeShorter(one),
    )
  const after: Edited[] = [...kept]
  for (const one of made) {
    const same = replaced.find((each) => asShown(each) === asShown(one))
    after.push(same ?? { ...one, id: null })
  }
  const unchanged =
    after.length === week.sessions.length &&
    after.every((one) => week.sessions.some((each) => each === one))
  if (unchanged) return refusedCommand('changes_nothing')
  return after.sort(
    (a, b) => a.day.localeCompare(b.day) || a.start.localeCompare(b.start),
  )
}

/**
 * A session set on the thresholds in force, as Planning shows it: a swim's
 * planned load follows the CSS, so it rises with the faster one; a ride's
 * and a run's read no threshold. Its targets are its page's (see
 * `plannedSession`).
 */
function onThresholdsInForce(one: PlanSession, from: SessionSnapshot) {
  if (one.sport !== 'swim' || from.css === null) return { ...one }
  const ratio = (from.css / THRESHOLDS_IN_FORCE.css) ** 2
  return { ...one, load: round(one.load * ratio) }
}

/** The thresholds the scene's plan was made with, as its copy holds them. */
function weekThresholds(scene: PlanScene): SessionSnapshot {
  const made = planStateOf(scene).plan?.made_from
  return {
    ftp: made?.ftp ?? null,
    lthr: made?.lthr ?? null,
    threshold_pace: made?.threshold_pace ?? null,
    css: made?.css ?? null,
    run_lthr: made?.run_lthr ?? null,
  }
}

/** An invented load: so much an hour, more for a key session. */
const loadOf = (seconds: number, key: boolean) =>
  round((seconds / 3600) * (key ? 80 : 50))

/** A session as a command leaves it: changed by hand, so manual (but for the coach's) and locked. */
const byHand = (
  one: PlanSession,
  changes: Partial<PlanSession>,
): PlanSession => ({
  ...one,
  ...changes,
  // A session the coach wrote stays the coach's, moved or swapped
  // (`app.editing.commands._by_hand`, step C4 of the coach).
  origin: one.written ? 'coach' : 'manual',
  locked: true,
})

/** A session of a template, on a day at a start, as this stand-in makes one. */
function madeOf(
  template: MockTemplate,
  one: Pick<PlanSession, 'id' | 'day' | 'start' | 'reason' | 'brick'>,
  level: number | null,
  seconds: number,
): PlanSession {
  const fixed = template === BENCHMARK_TEMPLATE
  const length =
    template.key || fixed ? template.base + (level ?? 0) * 600 : seconds
  // The ride is `fill` whatever it replaces, as the server makes it
  // (`benchmark_session`): never a week's long ride.
  const reason = template.key
    ? 'key'
    : fixed || one.reason.case === 'key'
      ? 'fill'
      : one.reason.case
  return {
    id: one.id,
    day: one.day,
    start: one.start,
    seconds: length,
    title: template.name,
    sport: template.sport,
    environment: template.environment,
    key: template.key,
    level: template.key && template.levels !== null ? (level ?? 0) : null,
    load: fixed ? BENCHMARK_LOAD : loadOf(length, template.key),
    reason: reasonOf(template.sport, reason, fixed),
    brick: one.brick,
    // A session made by hand is in no double day the stand-in says.
    double: null,
    origin: 'manual',
    locked: true,
    skipped: false,
    warned: false,
    edited_outside: null,
    written: false,
  }
}

/** A session of the edit: its id null until a command added it is stored. */
type Edited = Omit<PlanSession, 'id'> & { id: string | null }

/**
 * The week after the commands, applied in order well enough to show, or the
 * refusal of the first that cannot be: a session not in the week, a day that
 * has passed, a template not listed, or a move to the session's own day and
 * start, a length or a level that is its own, which leave the week as it was.
 */
function edited(
  week: PlannedWeek,
  commands: CommandSent[],
  scene: PlanScene,
  benchmark: boolean,
): Edited[] | { status: number; body: unknown } {
  const today = dayBefore(0)
  // A week made again and thresholds applied each go alone in their list.
  if (commands.some((one) => one.type === 'regenerate_week')) {
    if (commands.length > 1) return refusedCommand('regenerate_not_alone')
    return madeAgain(week, scene)
  }
  if (commands.some((one) => one.type === 'apply_threshold')) {
    if (commands.length > 1) return refusedCommand('apply_not_alone')
    if (!thresholdsOutdated(scene, planStateOf(scene))) {
      return refusedCommand('thresholds_already')
    }
    const from = weekThresholds(scene)
    return week.sessions.map((one) =>
      one.day >= today && !one.skipped
        ? onThresholdsInForce(one, from)
        : { ...one },
    )
  }
  let sessions: Edited[] = week.sessions.map((one) => ({ ...one }))
  const at = (id: string) => sessions.findIndex((one) => one.id === id)
  const templates = editTemplatesOf(scene, benchmark)
  for (const command of commands) {
    if (
      command.type === 'regenerate_week' ||
      command.type === 'apply_threshold'
    ) {
      continue
    }
    if (command.type === 'add_session') {
      const template = templates.find((one) => one.id === command.template)
      if (template === undefined) return refusedCommand('no_such_template')
      if (command.day < today) return refusedCommand('past_day')
      const made = madeOf(
        template,
        {
          id: 'added',
          day: command.day,
          start: command.start,
          reason: { case: 'fill', sentence: '' },
          brick: null,
        },
        command.level ?? null,
        command.seconds ?? 3600,
      )
      sessions.push({ ...made, id: null })
      continue
    }
    if (command.type === 'revert_change') {
      // Every session of the change as it was before it; one it added is deleted.
      const change = currentChanges(scene, week).find(
        (one) => one.id === command.change,
      )
      if (change === undefined) return refusedCommand('no_such_change')
      for (const { before, after } of change.sessions) {
        const index = at(after.id)
        if (before === null || before.deleted) {
          sessions = sessions.filter((_, each) => each !== index)
          continue
        }
        const { deleted: _deleted, ...back } = before
        if (index === -1) sessions.push(back)
        else sessions[index] = back
      }
      continue
    }
    const index = at(
      command.type === 'swap_sessions' ? command.one : command.session,
    )
    const one = sessions[index]
    if (one === undefined) return refusedCommand('no_such_session')
    switch (command.type) {
      case 'move_session':
        if (command.day < today) return refusedCommand('past_day')
        if (command.day === one.day && command.start === one.start) {
          return refusedCommand('changes_nothing')
        }
        sessions[index] = byHand(one as PlanSession, {
          day: command.day,
          start: command.start,
        })
        break
      case 'swap_sessions': {
        const otherIndex = at(command.other)
        const other = sessions[otherIndex]
        if (other === undefined) return refusedCommand('no_such_session')
        sessions[index] = byHand(one as PlanSession, {
          day: other.day,
          start: other.start,
          brick: other.brick,
        })
        sessions[otherIndex] = byHand(other as PlanSession, {
          day: one.day,
          start: one.start,
          brick: one.brick,
        })
        break
      }
      case 'replace_session': {
        const template = templates.find((each) => each.id === command.template)
        if (template === undefined) return refusedCommand('no_such_template')
        sessions[index] = madeOf(
          template,
          one as PlanSession,
          command.level ?? null,
          one.seconds,
        )
        break
      }
      case 'resize_session':
        if (command.seconds === one.seconds) {
          return refusedCommand('changes_nothing')
        }
        sessions[index] = byHand(one as PlanSession, {
          seconds: command.seconds,
          load: loadOf(command.seconds, one.key),
        })
        break
      case 'change_level': {
        if (command.level === one.level) {
          return refusedCommand('changes_nothing')
        }
        const template = templateOfSession(scene, one as PlanSession)
        if (template === undefined) return refusedCommand('no_such_template')
        sessions[index] = madeOf(template, one as PlanSession, command.level, 0)
        break
      }
      case 'skip_session':
        sessions[index] = { ...one, skipped: true }
        break
      case 'delete_session':
        sessions = sessions.filter((_, each) => each !== index)
        break
      case 'lock_session':
        sessions[index] = { ...one, locked: true }
        break
      case 'unlock_session':
        sessions[index] = { ...one, locked: false }
        break
    }
  }
  return sessions.sort(
    (a, b) => a.day.localeCompare(b.day) || a.start.localeCompare(b.start),
  )
}

/** Whether a session lies inside one of its day's windows for its sport. */
function insideAWindow(one: Edited, inputs: Inputs): boolean {
  const start = minutesOf(one.start)
  const end = start + one.seconds / 60
  return windowsOn(one.day, inputs).some(
    (window) =>
      (window.sports === null || window.sports.includes(one.sport)) &&
      minutesOf(window.start) <= start &&
      end <= minutesOf(window.end),
  )
}

/**
 * The rules a side breaks, as this stand-in judges them: the week's stored
 * warnings before the change, less those at a session the change touched,
 * and after it an S-WINDOW at each session it moved or added outside its
 * day's windows. Every other rule is the server's.
 */
function violationsAfter(
  week: PlannedWeek,
  touched: Edited[],
  inputs: Inputs,
): EditViolation[] {
  const kept = week.warnings.filter(
    (one) =>
      one.day === null ||
      !week.sessions.some(
        (each) =>
          each.day === one.day &&
          each.start === one.start &&
          touched.some((done) => done.id === each.id),
      ),
  )
  const outside = touched
    .filter((one) => !one.skipped && !insideAWindow(one, inputs))
    .map((one): EditViolation => ({
      invariant: 'S-WINDOW',
      case: 'outside_window',
      sentence: OUTSIDE_WINDOW,
      day: one.day,
      start: one.start,
      new: !week.warnings.some(
        (each) => each.day === one.day && each.start === one.start,
      ),
    }))
  return [...kept.map((one) => ({ ...one, new: false })), ...outside]
}

/** The rules broken, each once: by invariant, case, day and start. */
function eachOnce(violations: EditViolation[]): EditViolation[] {
  const seen = new Set<string>()
  return violations.filter((one) => {
    const key = JSON.stringify([one.invariant, one.case, one.day, one.start])
    if (seen.has(key)) return false
    seen.add(key)
    return true
  })
}

/**
 * The change of the current plan a list of one revert names, when it is a
 * week made again or thresholds applied; undefined otherwise.
 */
function revertOfTheTwo(
  commands: CommandSent[],
  scene: PlanScene,
  week: PlannedWeek,
): ChangeEntry | undefined {
  const [first] = commands
  if (commands.length !== 1 || first?.type !== 'revert_change') return undefined
  const change = currentChanges(scene, week).find(
    (one) => one.id === first.change,
  )
  return change?.kinds.some(
    (kind) => kind === 'regenerate_week' || kind === 'apply_threshold',
  )
    ? change
    : undefined
}

/**
 * The rules a side breaks after the commands. Thresholds applied change no
 * day and no start, so the week's rules stay exactly as they were; a week
 * made again keeps those of the sessions it keeps (and of the whole week),
 * drops those of the sessions it replaces and adds none, since it puts its
 * sessions inside the windows. A revert of either sets the rules back: of
 * thresholds applied, as they are, which the apply left alone; of a week
 * made again, as the change before it left them. Any other change is judged
 * by `violationsAfter`. Each rule is listed once, and none is new but those
 * `violationsAfter` finds.
 */
function brokenAfter(
  said: PreviewSent,
  scene: PlanScene,
  week: PlannedWeek,
  after: Edited[],
  touched: Set<Edited>,
  inputs: Inputs,
): EditViolation[] {
  const [first] = said.commands
  const unchanged = () =>
    eachOnce(week.warnings.map((one) => ({ ...one, new: false })))
  if (said.commands.length === 1 && first?.type === 'apply_threshold') {
    return unchanged()
  }
  if (said.commands.length === 1 && first?.type === 'regenerate_week') {
    return eachOnce(
      week.warnings
        .filter(
          (one) =>
            one.day === null ||
            after.some(
              (each) =>
                each.id !== null &&
                each.day === one.day &&
                each.start === one.start,
            ),
        )
        .map((one) => ({ ...one, new: false })),
    )
  }
  const reverted = revertOfTheTwo(said.commands, scene, week)
  if (reverted !== undefined) {
    if (reverted.kinds.includes('apply_threshold')) return unchanged()
    const changes = currentChanges(scene, week)
    const older = changes[changes.indexOf(reverted) + 1]
    return eachOnce(
      (older?.violations ?? []).map((one) => ({ ...one, new: false })),
    )
  }
  return eachOnce(violationsAfter(week, [...touched], inputs))
}

/** The planned time in the zones, invented: a key session a third high, the rest low. */
function intensityOf(standing: Edited[]): PreviewSide['intensity'] {
  const seconds = standing.reduce((sum, one) => sum + one.seconds, 0)
  if (seconds === 0) return null
  const high = standing
    .filter((one) => one.key)
    .reduce((sum, one) => sum + Math.round(one.seconds / 3), 0)
  const each: Record<Zone, number> = { low: seconds - high, moderate: 0, high }
  return {
    zones: (['low', 'moderate', 'high'] as const).map((zone) => {
      const share = each[zone] / seconds
      const { target, min, max } = BASE_PHASE[zone]
      return {
        zone,
        seconds: each[zone],
        share,
        target,
        min,
        max,
        verdict:
          share < min ? 'below_min' : share > max ? 'above_max' : 'within',
      }
    }),
    no_target: null,
  }
}

/** One side of a preview, its sums those of the sessions that stand, its projections invented. */
/**
 * A session's place in its day's double threshold day after a change, as this
 * stand-in models the server's rule: kept while it stands and its day still
 * holds both sessions of a double day standing, none otherwise.
 */
function doubleAfter(one: Edited, standing: Edited[]): PlanSession['double'] {
  if (one.double === null || one.skipped) return null
  const pair = standing.filter(
    (each) => each.double !== null && each.day === one.day,
  )
  return pair.length === 2 ? one.double : null
}

function sideOf(
  sessions: Edited[],
  touched: Set<Edited>,
  violations: EditViolation[],
  week: PlannedWeek,
): PreviewSide {
  const standing = sessions.filter((one) => !one.skipped)
  const load = round(standing.reduce((sum, one) => sum + one.load, 0))
  const seconds = standing.reduce((sum, one) => sum + one.seconds, 0)
  // Fitness and fatigue on the Sunday move with the week's load, invented,
  // and never below zero: a week emptied by a removal has its fatigue fall.
  const fitness = round(Math.max(0, 48 + (load - week.load) / 42))
  const fatigue = round(Math.max(0, 52 + (load - week.load) / 7))
  return {
    sessions: sessions.map((one) => ({
      ...one,
      double: doubleAfter(one, standing),
      warned: violations.some(
        (each) => each.day === one.day && each.start === one.start,
      ),
      changed: touched.has(one),
    })),
    load,
    seconds,
    by_sport: week.by_sport.map(({ sport }) => {
      const own = standing.filter((one) => one.sport === sport)
      const sportSeconds = own.reduce((sum, one) => sum + one.seconds, 0)
      return {
        sport,
        seconds: sportSeconds,
        load: round(own.reduce((sum, one) => sum + one.load, 0)),
        share: seconds === 0 ? 0 : sportSeconds / seconds,
      }
    }),
    intensity: intensityOf(standing),
    fitness,
    fatigue,
    form: round(fitness - fatigue),
    violations,
  }
}

/** A token of 64 hex characters, from the text given: eight FNV-1a hashes with different seeds. */
function tokenOf(text: string): string {
  let token = ''
  for (let seed = 0; seed < 8; seed += 1) {
    let hash = (0x811c9dc5 ^ seed) >>> 0
    for (let index = 0; index < text.length; index += 1) {
      hash ^= text.charCodeAt(index)
      hash = Math.imul(hash, 0x01000193) >>> 0
    }
    token += hash.toString(16).padStart(8, '0')
  }
  return token
}

/** The token of each scene's last preview, and the answer of its last apply by token. */
const lastPreviews = new Map<PlanScene, string>()
const lastApplied = new Map<
  PlanScene,
  { token: string; body: CommandsApplied }
>()

const isPreviewSent = (said: unknown): said is PreviewSent =>
  typeof said === 'object' &&
  said !== null &&
  typeof (said as PreviewSent).week_start === 'string' &&
  Array.isArray((said as PreviewSent).commands) &&
  (said as PreviewSent).commands.length > 0

/** Both sides of the commands on the scene's week, and the week after them, or a refusal. */
function previewOf(
  said: PreviewSent,
  scene: PlanScene,
  inputs: Inputs,
  benchmark = false,
):
  | { preview: CommandsPreview; after: Edited[]; week: PlannedWeek }
  | { status: number; body: unknown } {
  const week = planStateOf(scene).weeks.get(said.week_start)
  if (week === undefined) return NOT_GENERATED
  if (scene === 'file-changed') {
    return { status: 409, body: { detail: EDIT_FILE_CHANGED } }
  }
  const after = edited(week, said.commands, scene, benchmark)
  if (!Array.isArray(after)) return after
  // Touched: a session listed on one side alone, or different on the other.
  // Thresholds applied touch every session that stands from today on, whose
  // targets they set anew, as the server's stored form says.
  const applying =
    said.commands.length === 1 && said.commands[0]?.type === 'apply_threshold'
  const today = dayBefore(0)
  // A benchmark ride keeps its series' watts.
  const setAnew = (one: Edited) =>
    applying && one.day >= today && !one.skipped && !isBenchmark(one)
  const byId = (list: Edited[], id: string | null) =>
    list.find((one) => one.id !== null && one.id === id)
  const before: Edited[] = week.sessions
  const touchedBefore = new Set(
    before.filter((one) => {
      const later = byId(after, one.id)
      return (
        setAnew(one) ||
        later === undefined ||
        JSON.stringify(later) !== JSON.stringify(one)
      )
    }),
  )
  const touchedAfter = new Set(
    after.filter((one) => {
      const earlier = byId(before, one.id)
      return (
        setAnew(one) ||
        earlier === undefined ||
        JSON.stringify(earlier) !== JSON.stringify(one)
      )
    }),
  )
  const violations = brokenAfter(said, scene, week, after, touchedAfter, inputs)
  const token = tokenOf(JSON.stringify({ said, after }))
  return {
    preview: {
      token,
      before: sideOf(
        before,
        touchedBefore,
        week.warnings.map((one) => ({ ...one, new: false })),
        week,
      ),
      after: sideOf(after, touchedAfter, violations, week),
      thresholds: applying
        ? { before: weekThresholds(scene), after: THRESHOLDS_IN_FORCE }
        : null,
    },
    after,
    week,
  }
}

/** POST /commands/preview, for the scene's weeks. */
function previewCommands(
  said: unknown,
  scene: PlanScene,
  inputs: Inputs,
  history: History,
  benchmarkFtp: number | null = null,
): { status: number; body: unknown } {
  if (!planHasAthlete(scene, inputs, history)) return NO_ATHLETE
  if (!isPreviewSent(said)) {
    return { status: 422, body: { detail: [{ msg: 'Not a preview' }] } }
  }
  const found = previewOf(said, scene, inputs, benchmarkFtp !== null)
  if (!('preview' in found)) return found
  lastPreviews.set(scene, found.preview.token)
  return { status: 200, body: found.preview }
}

/**
 * POST /commands/apply: the week after the commands takes the place of the
 * scene's week while this server runs, each session added with an id of its
 * own, and the answer is the week as GET /plan/weeks answers it. A token that
 * is not the scene's last preview's is refused, unless it is that of the last
 * change applied, which is answered again.
 */
function applyCommands(
  said: unknown,
  scene: PlanScene,
  inputs: Inputs,
  history: History,
  benchmarkFtp: number | null = null,
): { status: number; body: unknown } {
  if (!planHasAthlete(scene, inputs, history)) return NO_ATHLETE
  if (!isPreviewSent(said) || typeof (said as ApplySent).token !== 'string') {
    return { status: 422, body: { detail: [{ msg: 'Not an apply' }] } }
  }
  const { token } = said as ApplySent
  const applied = lastApplied.get(scene)
  if (applied?.token === token) return { status: 200, body: applied.body }
  if (lastPreviews.get(scene) !== token) return NOT_AS_PREVIEWED
  const found = previewOf(said, scene, inputs, benchmarkFtp !== null)
  if (!('preview' in found)) return found
  const { week } = found
  let added = 0
  const sessions = found.preview.after.sessions.map((one): PlanSession => {
    const { changed: _changed, ...rest } = one
    if (rest.id !== null) return { ...rest, id: rest.id }
    added += 1
    const serial = (startOf(week.week_start) / DAY_MS) * 10 + 900 + added
    return {
      ...rest,
      id: `019b0c00-0000-7000-8000-${String(serial).padStart(12, '0')}`,
    }
  })
  // A benchmark ride made now is on its series' FTP from then on.
  for (const one of sessions) {
    const was = week.sessions.find((each) => each.id === one.id)
    const isNew = was === undefined || !isBenchmark(was)
    if (isBenchmark(one) && isNew && benchmarkFtp !== null) {
      benchmarkFtps.set(one.id, benchmarkFtp)
    }
  }
  const warnings = found.preview.after.violations.map((one) => ({
    ...one,
    new: false,
  }))
  // As on the server, a week made again, thresholds applied and a revert of
  // either are an edit only when a session is changed by hand or does not
  // stand: a skipped one listed, or a deleted one, which this stand-in does
  // not list and finds in the History (`stillDeleted`). Any other change
  // marks the week changed by hand, as before.
  const [first] = said.commands
  const ofTheTwo =
    (said.commands.length === 1 &&
      (first?.type === 'regenerate_week' ||
        first?.type === 'apply_threshold')) ||
    revertOfTheTwo(said.commands, scene, week) !== undefined
  const now: PlannedWeek = {
    ...week,
    load: found.preview.after.load,
    seconds: found.preview.after.seconds,
    by_sport: found.preview.after.by_sport,
    sessions,
    // As on the server: the test is planned while a session of it stands,
    // and an edited week says no test left out.
    test:
      week.test === null
        ? null
        : {
            ...week.test,
            planned: sessions.some(
              (one) => one.title === FTP_TEST_TITLE && !one.skipped,
            ),
            sentence: null,
          },
    edited: true,
    warnings,
  }
  // A session deleted or skipped no longer stands: what was published of it
  // is to be removed at the next Publish, as on the server. Before the week
  // is replaced, so that a publish state made now reads it as it was.
  const standing = new Set(
    sessions.filter((one) => !one.skipped).map((one) => one.id),
  )
  publishedSessionsGone(
    scene,
    week.sessions.filter((one) => !standing.has(one.id)),
  )
  // The History, before the week is replaced, so that it reads the week as it was.
  const change = `019b0c00-0000-7000-8000-c${String(Date.now() % 1e11).padStart(11, '0')}`
  recordChange(scene, week, now, said.commands, found.preview, change)
  if (ofTheTwo) {
    now.edited =
      sessions.some((one) => one.origin === 'manual' || one.skipped) ||
      stillDeleted(scene, week, now)
  }
  // An edited week says no double threshold day left out, as on the server.
  if (now.edited) now.doubles_left_out = []
  // Nor the benchmark ride left out; a week made again as it was generated
  // says it again while it holds none (step B4, part 2).
  now.benchmark_left_out =
    !now.edited &&
    scene === 'benchmark-left-out' &&
    !sessions.some((one) => isBenchmark(one))
      ? BENCHMARK_LEFT_OUT
      : null
  planStateOf(scene).weeks.set(week.week_start, now)
  lastPreviews.delete(scene)
  const body: CommandsApplied = {
    change,
    week: now,
    violations: warnings,
  }
  lastApplied.set(scene, { token, body })
  return { status: 200, body }
}

// --- a week's History (step 13 of stage 3) --------------------------------------------------

/** An instant of the day at the time, in UTC, as the server answers one. */
const instantOf = (day: string, time: string) => `${day}T${time}:00Z`

/** A session as the History shows it: on its own, so no brick and no warning, as on the server. */
const asHistory = (one: PlanSession, deleted = false): HistorySession => ({
  ...one,
  brick: null,
  warned: false,
  deleted,
})

/** An invented id of the History, a plan's or a change's, from the week's Monday. */
const historyId = (monday: string, offset: number) =>
  `019b0c00-0000-7000-8000-${String((startOf(monday) / DAY_MS) * 10 + 600 + offset).padStart(12, '0')}`

/** A change of the current plan, by default one that takes a revert and is not the newest. */
function changeOf(
  id: string,
  madeAt: string,
  kinds: ChangeEntry['kinds'],
  sessions: ChangedSession[],
  changes: Partial<ChangeEntry> = {},
): ChangeEntry {
  return {
    id,
    made_at: madeAt,
    actor: 'athlete',
    drafted_by: null,
    why: null,
    kinds,
    reverts: null,
    reverted: false,
    changed_later: false,
    newest: false,
    takes_revert: true,
    refused: null,
    sessions,
    violations: [],
    ...changes,
  }
}

/**
 * Whose brief made a plan and why, as the History answers them (step 8 of
 * stage 4): from the week's brief, the reason only for the coach's; both
 * null for a week made with no brief.
 */
const briefOfPlan = (
  week: PlannedWeek,
): Pick<PlanHistory, 'brief_by' | 'brief_why'> => ({
  brief_by: week.brief?.by ?? null,
  brief_why: week.brief?.by === 'coach' ? week.brief.why : null,
})

/** A change of an earlier plan: to read only, as the server answers it. */
const readOnly = (change: ChangeEntry): ChangeEntry => ({
  ...change,
  newest: false,
  takes_revert: false,
  refused: null,
  changed_later: false,
})

/**
 * The History of the scene's week as it was first generated: the changes
 * that made the week of `edited`, `file-changed`, `removed` and `history`,
 * invented to fit what each shows; none for every other week.
 */
function freshHistory(scene: PlanScene, week: PlannedWeek): WeekHistory {
  const monday = week.week_start
  const plan = (changes: ChangeEntry[]): PlanHistory => ({
    plan: historyId(monday, 90),
    made_at: instantOf(week.made_on, '18:00'),
    current: true,
    ...briefOfPlan(week),
    changes,
  })
  const history = (plans: PlanHistory[]): WeekHistory => ({
    week_start: monday,
    week_end: week.week_end,
    refused: scene === 'file-changed' ? EDIT_FILE_CHANGED : null,
    plans,
  })
  const today = dayBefore(0)
  const fresh = triathlonWeek(monday, week.made_on)
  const named = (title: string) =>
    fresh.sessions.find((one) => one.title === title)!
  switch (scene) {
    case 'edited':
    case 'file-changed': {
      const skipped = named('Short run intervals')
      const moved = named('Endurance run on the treadmill')
      const [keys, window] = editedWeek(monday, week.made_on).warnings
      const changes = [
        changeOf(
          historyId(monday, 2),
          instantOf(today, '08:25'),
          ['move_session'],
          [
            {
              before: asHistory(moved),
              after: asHistory({
                ...moved,
                start: '20:30',
                origin: 'manual',
                locked: true,
              }),
            },
          ],
          { newest: true, violations: [keys!, window!] },
        ),
        changeOf(
          historyId(monday, 1),
          instantOf(today, '08:10'),
          ['skip_session'],
          [
            {
              before: asHistory(skipped),
              after: asHistory({ ...skipped, skipped: true }),
            },
          ],
          { violations: [keys!] },
        ),
      ]
      // A file no longer installed: no change takes a revert, and none says why.
      return history([
        plan(
          scene === 'file-changed'
            ? changes.map((one) => ({ ...one, takes_revert: false }))
            : changes,
        ),
      ])
    }
    case 'removed':
      return history([
        plan([
          changeOf(
            historyId(monday, 1),
            instantOf(today, '08:40'),
            fresh.sessions.map(() => 'delete_session' as const),
            fresh.sessions.map((one) => ({
              before: asHistory(one),
              after: asHistory(one, true),
            })),
            {
              newest: true,
              violations: removedWeek(monday, week.made_on).warnings,
            },
          ),
        ]),
      ])
    case 'history': {
      const added = addedSwim(monday)
      const movedLater = { ...added, start: '20:00' }
      const swim = fresh.sessions.find(
        (one) => one.day === monday && one.sport === 'swim',
      )!
      const yesterday = dayBefore(1)
      const move = changeOf(
        historyId(monday, 3),
        instantOf(yesterday, '19:20'),
        ['move_session'],
        [{ before: asHistory(added), after: asHistory(movedLater) }],
        {
          reverted: true,
          changed_later: true,
          takes_revert: false,
          refused: COMMAND_SENTENCES.already_as_before,
          violations: [
            {
              invariant: 'S-WINDOW',
              case: 'outside_window',
              sentence: OUTSIDE_WINDOW,
              day: added.day,
              start: '20:00',
              new: true,
            },
          ],
        },
      )
      const lockedRide = named('Endurance ride outdoors')
      return history([
        plan([
          changeOf(
            historyId(monday, 5),
            instantOf(today, '07:45'),
            ['revert_change'],
            [{ before: asHistory(movedLater), after: asHistory(added) }],
            {
              reverts: { id: move.id, made_at: move.made_at },
              newest: true,
            },
          ),
          changeOf(
            historyId(monday, 4),
            instantOf(today, '07:30'),
            ['skip_session'],
            [
              {
                before: asHistory(swim),
                after: asHistory({ ...swim, skipped: true }),
              },
            ],
            { takes_revert: false, refused: COMMAND_SENTENCES.past_change },
          ),
          move,
          changeOf(
            historyId(monday, 2),
            instantOf(yesterday, '19:10'),
            ['add_session'],
            [{ before: null, after: asHistory(added) }],
            { changed_later: true },
          ),
        ]),
        {
          plan: historyId(monday, 80),
          made_at: instantOf(dayBefore(2), '18:00'),
          current: false,
          brief_by: null,
          brief_why: null,
          changes: [
            readOnly(
              changeOf(
                historyId(monday, 1),
                instantOf(dayBefore(2), '19:00'),
                ['lock_session'],
                [
                  {
                    before: asHistory(lockedRide),
                    after: asHistory({ ...lockedRide, locked: true }),
                  },
                ],
              ),
            ),
          ],
        },
      ])
    }
    case 'under-way':
      return history([plan(underWayChanges(week))])
    case 'written': {
      const now = writtenWeek(monday, week.made_on)
      const added = now.sessions.filter((one) => one.written)
      return history([
        plan([
          changeOf(
            historyId(monday, 1),
            instantOf(today, '08:05'),
            ['write_sessions'],
            [
              ...['Long intervals', 'Endurance run on the treadmill'].map(
                (title) => ({
                  before: asHistory(named(title)),
                  after: asHistory(named(title), true),
                }),
              ),
              ...added.map((one) => ({ before: null, after: asHistory(one) })),
            ],
            { newest: true },
          ),
        ]),
      ])
    }
    case 'benchmark':
      return history([
        plan([
          changeOf(
            historyId(monday, 1),
            instantOf(today, '08:20'),
            ['add_session'],
            [{ before: null, after: asHistory(addedBenchmark(monday)) }],
            { newest: true },
          ),
        ]),
      ])
    case 'thresholds': {
      const ride = named('Endurance ride outdoors')
      return history([
        plan([
          changeOf(
            historyId(monday, 1),
            instantOf(today, '08:15'),
            ['lock_session'],
            [
              {
                before: asHistory(ride),
                after: asHistory({ ...ride, locked: true }),
              },
            ],
            { newest: true },
          ),
        ]),
      ])
    }
    default:
      return history([plan([])])
  }
}

/** Each scene's History of each week, by its Monday, kept while this server runs. */
const storedHistories = new Map<PlanScene, Map<string, WeekHistory>>()

function changesOf(scene: PlanScene, week: PlannedWeek): WeekHistory {
  let weeks = storedHistories.get(scene)
  if (weeks === undefined) {
    weeks = new Map()
    storedHistories.set(scene, weeks)
  }
  let found = weeks.get(week.week_start)
  if (found === undefined) {
    found = freshHistory(scene, week)
    weeks.set(week.week_start, found)
  }
  return found
}

/** The changes of the current plan of the scene's week, newest first. */
const currentChanges = (scene: PlanScene, week: PlannedWeek) =>
  changesOf(scene, week).plans.find((one) => one.current)?.changes ?? []

/**
 * A change applied, as the History keeps it: the sessions the preview marks
 * changed before it, as they were and as they are now (deleted when gone),
 * then those it added, with the rules broken after it; it is the newest, and
 * an older change that touched one of its sessions was changed later. A
 * revert marks the change it reverts reverted, and a revert reverted gives
 * its change back its revert. Thin, as the rest of this stand-in: the
 * server's verdicts are its own.
 */
function recordChange(
  scene: PlanScene,
  week: PlannedWeek,
  now: PlannedWeek,
  commands: CommandSent[],
  preview: CommandsPreview,
  id: string,
) {
  const changes = currentChanges(scene, week)
  const sessions: ChangedSession[] = []
  for (const one of preview.before.sessions) {
    if (!one.changed || one.id === null) continue
    const { changed: _changed, ...was } = one
    const before = asHistory({ ...was, id: one.id })
    const later = now.sessions.find((each) => each.id === one.id)
    sessions.push({
      before,
      after:
        later === undefined ? { ...before, deleted: true } : asHistory(later),
    })
  }
  for (const one of now.sessions) {
    if (week.sessions.some((each) => each.id === one.id)) continue
    // A session deleted by an earlier change and brought back by a revert was there, deleted.
    const gone = changes
      .flatMap((change) => change.sessions)
      .find((each) => each.after.id === one.id && each.after.deleted)
    sessions.push({ before: gone?.after ?? null, after: asHistory(one) })
  }
  const touched = new Set(sessions.map((one) => one.after.id))
  for (const change of changes) {
    change.newest = false
    if (change.sessions.some((one) => touched.has(one.after.id))) {
      change.changed_later = true
    }
  }
  const first = commands[0]
  const target =
    first?.type === 'revert_change'
      ? changes.find((one) => one.id === first.change)
      : undefined
  if (target !== undefined) {
    target.reverted = true
    target.takes_revert = false
    target.refused = COMMAND_SENTENCES.already_as_before
    const earlier = changes.find((one) => one.id === target.reverts?.id)
    if (earlier !== undefined) {
      earlier.reverted = false
      earlier.takes_revert = true
      earlier.refused = null
    }
  }
  changes.unshift(
    changeOf(
      id,
      new Date().toISOString(),
      commands.map((one) => one.type),
      sessions,
      {
        reverts:
          target === undefined
            ? null
            : { id: target.id, made_at: target.made_at },
        newest: true,
        violations: preview.after.violations,
      },
    ),
  )
}

/**
 * Whether the week holds a deleted session: one a change of its current plan
 * left deleted that is not listed now (a revert that brought it back lists
 * it again).
 */
function stillDeleted(
  scene: PlanScene,
  week: PlannedWeek,
  now: PlannedWeek,
): boolean {
  return currentChanges(scene, week).some((change) =>
    change.sessions.some(
      (one) =>
        one.after.deleted &&
        !now.sessions.some((each) => each.id === one.after.id),
    ),
  )
}

/**
 * A Generate that stores the week anew: the plans of the week it replaces
 * become earlier ones, to read only, under the new current plan, which has
 * no change.
 */
function historyGenerated(
  scene: PlanScene,
  replaced: PlannedWeek | undefined,
  week: PlannedWeek,
) {
  const plans =
    replaced === undefined
      ? []
      : changesOf(scene, replaced).plans.map((one) => ({
          ...one,
          current: false,
          changes: one.changes.map(readOnly),
        }))
  let weeks = storedHistories.get(scene)
  if (weeks === undefined) {
    weeks = new Map()
    storedHistories.set(scene, weeks)
  }
  weeks.set(week.week_start, {
    week_start: week.week_start,
    week_end: week.week_end,
    refused: null,
    plans: [
      {
        plan: `019b0c00-0000-7000-8000-d${String(Date.now() % 1e11).padStart(11, '0')}`,
        made_at: new Date().toISOString(),
        current: true,
        ...briefOfPlan(week),
        changes: [],
      },
      ...plans,
    ],
  })
}

/** GET /changes: the History of the scene's week from `monday`. */
function weekHistory(
  monday: string,
  scene: PlanScene,
  inputs: Inputs,
  history: History,
): { status: number; body: unknown } {
  if (!planHasAthlete(scene, inputs, history)) return NO_ATHLETE
  const week = planStateOf(scene).weeks.get(monday)
  if (week === undefined) return NOT_GENERATED
  return { status: 200, body: changesOf(scene, week) }
}

// --- adapting the week under way (step 8 of stage 4) -------------------------------------------

/**
 * The week under way of `/planning?plan=under-way`, invented around today, a
 * plan of the bike alone made on the Friday before it. With today the
 * week's day `i` (Monday 0):
 *
 *   day i - 1  Short intervals, key, 17:30, 60 min, load 72.5 (none on a Monday)
 *   day i      Long intervals, key, 17:30, 75 min, load 82.5
 *   day i + 2  Endurance ride indoors, 18:00, 60 min, load 43 (when it is Saturday or before)
 *   Sunday     Endurance ride outdoors, the long ride, 07:00, 180 min, load 150 (unless today is Sunday)
 *
 * Its History holds two changes, each with its reason, invented: the long
 * ride made longer, drafted by the coach (not on a Sunday), and Long
 * intervals moved from yesterday to today, proposed by the rules (not on a
 * Monday). The week's load and time are the sums of its sessions'.
 */
function underWayWeek(monday: string, madeOn: string): PlannedWeek {
  const index = (startOf(dayBefore(0)) - startOf(monday)) / DAY_MS
  const serial = (startOf(monday) / DAY_MS) * 10
  const sessions = [
    ...(index >= 1
      ? [
          session(
            monday,
            serial + 1,
            index - 1,
            '17:30',
            60,
            'Short intervals',
            'key',
            72.5,
          ),
        ]
      : []),
    session(
      monday,
      serial + 2,
      index,
      '17:30',
      75,
      'Long intervals',
      'key',
      82.5,
    ),
    ...(index + 2 <= 5
      ? [
          session(
            monday,
            serial + 3,
            index + 2,
            '18:00',
            60,
            'Endurance ride indoors',
            'fill',
            43,
          ),
        ]
      : []),
    ...(index < 6
      ? [
          session(
            monday,
            serial + 4,
            6,
            '07:00',
            180,
            'Endurance ride outdoors',
            'long',
            150,
          ),
        ]
      : []),
  ]
  const week = plannedWeek(monday, madeOn, false)
  const load = round(sessions.reduce((sum, one) => sum + one.load, 0))
  const seconds = sessions.reduce((sum, one) => sum + one.seconds, 0)
  return {
    ...week,
    load,
    seconds,
    by_sport: [{ sport: 'bike', seconds, load, share: 1 }],
    sessions,
  }
}

/** The two changes of the week under way, newest first, each drafted by someone and with its reason. */
function underWayChanges(week: PlannedWeek): ChangeEntry[] {
  const monday = week.week_start
  const today = dayBefore(0)
  const yesterday = dayBefore(1)
  const named = (title: string) =>
    week.sessions.find((one) => one.title === title)
  const changes: ChangeEntry[] = []
  const key = named('Long intervals')
  if (key !== undefined && yesterday >= monday) {
    changes.push(
      changeOf(
        historyId(monday, 2),
        instantOf(today, '06:40'),
        ['move_session'],
        [
          {
            before: asHistory({ ...key, day: yesterday }),
            after: asHistory(key),
          },
        ],
        {
          newest: true,
          drafted_by: 'engine',
          why: ADAPT_CHANGE_SENTENCES.move_key,
        },
      ),
    )
  }
  const long = named('Endurance ride outdoors')
  if (long !== undefined) {
    changes.push(
      changeOf(
        historyId(monday, 1),
        instantOf(week.made_on, '20:15'),
        ['resize_session'],
        [
          {
            before: asHistory({
              ...long,
              seconds: 9000,
              load: round((long.load * 9000) / long.seconds),
            }),
            after: asHistory(long),
          },
        ],
        {
          newest: changes.length === 0,
          drafted_by: 'coach',
          why: 'Made-up: you have more time on Sunday, so the long ride is three hours.',
        },
      ),
    )
  }
  return changes
}

/**
 * Scenes of "Adapt the rest of this week" (`POST /adaptation/week/preview`
 * and `/apply`). Open Planning with one in the address, beside the plan's
 * scene whose week is under way: `/planning?plan=under-way&adapt=red-move`.
 *
 *   (none), nothing  nothing found, nothing to adapt
 *   closed-day       today's session stands on a day with no window (the availability of this
 *                    scene has none on today's weekday, as Settings shows under the same
 *                    address): the week made again
 *   red-move         readiness red: the next key session, today's, moves to the next free day
 *                    with a window;
 *                    the key session of yesterday, not done, waits for another press
 *   red-ease         readiness red: the next key session becomes an easy ride of the same sport
 *   made-up          yesterday's key session not done: marked skipped and, in the same change,
 *                    made up on the first day after today that takes it: an empty day with a
 *                    window, or a day whose only session is an easy ride that is not the
 *                    week's long ride, not locked and not the coach's, which it replaces. The
 *                    long ride is never replaced: on a Saturday no day is left, and it is
 *                    dropped
 *   dropped          yesterday's key session not done, and dropped: no day can take it
 *   refused          as red-move, and Apply is refused: the week is no longer as previewed
 *
 * Under red-move, red-ease and refused, readiness is red on every screen that
 * says it (the report's block, the Calendar), whatever `readiness=` says.
 *
 * The rules here are this stand-in's and thin: the next key session is a key
 * session today or tomorrow, a key session not done is any key session before
 * today, and a free day one with no session. What is moved or added is placed
 * at the start of a window of its day, and, as on the server, a change whose
 * preview breaks a rule anew is not proposed: the next of the rule's changes
 * is tried, and a rule with none left says so in a note. When a scene finds nothing to
 * speak of (on a Monday nothing was missed; on a Sunday nothing can move) it
 * answers what the server would: a note, or nothing. The week is the plan
 * scene's, kept while this server runs, so a change applied under one of
 * these scenes stays under the others. The sentences are the server's,
 * copied from `app/adaptation/inweek.py`. Every value is invented.
 */
const ADAPT_SCENES = [
  'nothing',
  'closed-day',
  'red-move',
  'red-ease',
  'made-up',
  'dropped',
  'refused',
] as const
type AdaptScene = (typeof ADAPT_SCENES)[number]

function adaptSceneOf(referer: string | undefined): AdaptScene {
  if (referer === undefined) return 'nothing'
  let asked: string | null = null
  try {
    asked = new URL(referer).searchParams.get('adapt')
  } catch {
    // Not an address: the default scene.
  }
  return ADAPT_SCENES.find((one) => one === asked) ?? 'nothing'
}

/** The server's sentences, copied from `app/adaptation/inweek.py` and `app/api/adapt_week.py`. */
const ADAPT_CHANGE_SENTENCES: Record<AdaptChange, string> = {
  make_again:
    'Sessions stand on days you have no window, so the rest of the week is made again around what you keep.',
  move_key:
    'Readiness is red, so the next key session moves later in the week.',
  ease_key:
    'Readiness is red and the next key session cannot move, so it becomes an easy session of the same sport and length.',
  add_missed:
    'A key session was not done, so it is marked skipped and made up on a free day later in the week.',
  replace_easy:
    'A key session was not done, so it is marked skipped and takes the place of an easy session later in the week.',
}
const ADAPT_CHANGE_RULE: Record<AdaptChange, AdaptRule> = {
  make_again: 'closed_day',
  move_key: 'red_readiness',
  ease_key: 'red_readiness',
  add_missed: 'key_not_done',
  replace_easy: 'key_not_done',
}
const ADAPT_NOTE_SENTENCES: Record<AdaptNote, string> = {
  on_closed_day: 'This session stands on a day you have no window.',
  locked_on_closed_day:
    'This session is locked, so it stays on a day you have no window.',
  trained_on_closed_day:
    'This session was already trained, so it stays on a day you have no window.',
  red_next_key: 'Readiness is red and this is the next key session.',
  red_key_locked: 'This key session is locked, so it is left as it is.',
  red_key_trained:
    'This key session was already trained, so it is left as it is.',
  red_key_written:
    'The coach wrote this key session and it cannot move, so it is left as it is.',
  red_key_stays:
    'This key session can neither move nor become an easy session, so it is left as it is.',
  red_no_key:
    'Readiness is red, and no key session is planned for today or tomorrow.',
  not_done: 'This key session was not done.',
  not_done_one_a_week:
    'Another key session is made up this week, so this one is dropped.',
  not_done_made_up:
    'A key session was already made up this week, so this one is dropped.',
  not_done_no_day:
    'No day left this week can take this key session, so it is dropped.',
  not_done_written:
    'The coach wrote this key session, so it is not made up and is dropped.',
}
const ADAPT_NOTE_RULE: Record<AdaptNote, AdaptRule> = {
  on_closed_day: 'closed_day',
  locked_on_closed_day: 'closed_day',
  trained_on_closed_day: 'closed_day',
  red_next_key: 'red_readiness',
  red_key_locked: 'red_readiness',
  red_key_trained: 'red_readiness',
  red_key_written: 'red_readiness',
  red_key_stays: 'red_readiness',
  red_no_key: 'red_readiness',
  not_done: 'key_not_done',
  not_done_one_a_week: 'key_not_done',
  not_done_made_up: 'key_not_done',
  not_done_no_day: 'key_not_done',
  not_done_written: 'key_not_done',
}
const ADAPT_NOTHING = 'Nothing in this week needs adapting now.'
const ADAPT_AGAIN =
  'Something else was found: apply this change, then adapt the week again.'
const ADAPT_NOT_THIS_WEEK = {
  status: 409,
  body: { detail: 'Only the week under way can be adapted' },
}

/** The change each scene's last preview proposed, with its token, kept while this server runs. */
const lastAdaptations = new Map<
  PlanScene,
  { token: string; commands: CommandSent[]; sentence: string }
>()

/** A rule's change, before its preview is worked out. */
interface AdaptCandidate {
  case: AdaptChange
  commands: CommandSent[]
}

const isAdaptSent = (said: unknown): said is { week_start: string } =>
  typeof said === 'object' &&
  said !== null &&
  typeof (said as { week_start?: unknown }).week_start === 'string'

/**
 * POST /adaptation/week/preview, roughly as the server answers it: what the
 * scene's rules find in the week under way, and the first change one
 * proposes, previewed as the editor previews it. Writes nothing but the
 * preview's token, as `POST /commands/preview` does here.
 */
function previewAdaptation(
  said: unknown,
  scene: PlanScene,
  adaptScene: AdaptScene,
  readinessScene: ReadinessScene,
  inputs: Inputs,
  history: History,
): { status: number; body: unknown } {
  if (!planHasAthlete(scene, inputs, history)) return NO_ATHLETE
  if (!isAdaptSent(said)) {
    return { status: 422, body: { detail: [{ msg: 'Not an adaptation' }] } }
  }
  const monday = said.week_start
  const week = planStateOf(scene).weeks.get(monday)
  if (week === undefined) return NOT_GENERATED
  if (scene === 'file-changed') {
    return { status: 409, body: { detail: EDIT_FILE_CHANGED } }
  }
  const today = dayBefore(0)
  if (!(monday <= today && today <= week.week_end)) return ADAPT_NOT_THIS_WEEK

  const standing = week.sessions.filter((one) => !one.skipped)
  const tomorrow = daysAfter(today, 1)
  const nextKey = standing.find(
    (one) => one.key && (one.day === today || one.day === tomorrow),
  )
  const missed = standing.find((one) => one.key && one.day < today)
  // The first day after `from` in the week with no session and a window of
  // the day that holds `seconds` of the sport, and the window's start: what
  // the rules move or add is placed inside a window.
  const placeAfter = (from: string, seconds: number, sport: PlannedSport) => {
    for (let day = daysAfter(from, 1); day <= week.week_end;) {
      if (!standing.some((one) => one.day === day)) {
        const window = windowsOn(day, inputs).find(
          (each) =>
            (each.sports === null || each.sports.includes(sport)) &&
            minutesOf(each.end) - minutesOf(each.start) >= seconds / 60,
        )
        if (window !== undefined) return { day, start: window.start }
      }
      day = daysAfter(day, 1)
    }
    return null
  }
  const note = (
    found: AdaptNote,
    one: PlanSession | null = null,
  ): WeekFound => ({
    rule: ADAPT_NOTE_RULE[found],
    case: found,
    sentence: ADAPT_NOTE_SENTENCES[found],
    session: one?.id ?? null,
    day: one?.day ?? null,
    title: one?.title ?? null,
  })
  /**
   * The first of a rule's changes whose preview breaks no rule anew, with
   * that preview: as on the server, a change whose preview lists a new
   * broken rule is never proposed.
   */
  const firstClean = (changes: AdaptCandidate[]) => {
    for (const one of changes) {
      const worked = previewOf(
        { week_start: monday, commands: one.commands },
        scene,
        inputs,
      )
      if (
        'preview' in worked &&
        !worked.preview.after.violations.some((each) => each.new)
      ) {
        return { ...one, preview: worked.preview }
      }
    }
    return null
  }
  const found: WeekFound[] = []
  // Each rule that proposes a change, in the order of the rules.
  const proposed: (AdaptCandidate & { preview: CommandsPreview })[] = []

  // The key session not done: marked skipped and made up on a free day, or in
  // an easy one's place, in one change (the skip first).
  const makeUp = () => {
    if (missed === undefined) return
    found.push(note('not_done', missed))
    const template = templateOfSession(scene, missed)
    if (template === undefined) {
      found.push(note('not_done_no_day', missed))
      return
    }
    const level = missed.level ?? 0
    const skip: CommandSent = { type: 'skip_session', session: missed.id }
    // Day by day, earliest first, as `_made_up` in `app/adaptation/inweek.py`
    // tries them: an empty day with a window the session fits takes it as a
    // new session; a day whose only session is an easy one of the same
    // sport, not the week's long session, not locked and not the coach's,
    // has that one replaced by it. The long session is never replaced.
    const changes: AdaptCandidate[] = []
    for (
      let day = daysAfter(today, 1);
      day <= week.week_end;
      day = daysAfter(day, 1)
    ) {
      const listed = week.sessions.filter((one) => one.day === day)
      const [easy, ...others] = listed
      if (easy === undefined) {
        const window = windowsOn(day, inputs).find(
          (each) =>
            (each.sports === null || each.sports.includes(missed.sport)) &&
            minutesOf(each.end) - minutesOf(each.start) >= missed.seconds / 60,
        )
        if (window === undefined) continue
        changes.push({
          case: 'add_missed',
          commands: [
            skip,
            {
              type: 'add_session',
              day,
              start: window.start,
              template: template.id,
              level,
            },
          ],
        })
      } else if (
        others.length === 0 &&
        !easy.skipped &&
        !easy.key &&
        easy.reason.case !== 'long' &&
        easy.sport === missed.sport &&
        !easy.written &&
        !easy.locked
      ) {
        changes.push({
          case: 'replace_easy',
          commands: [
            skip,
            {
              type: 'replace_session',
              session: easy.id,
              template: template.id,
              level,
            },
          ],
        })
      }
    }
    const chosen = firstClean(changes)
    if (chosen === null) found.push(note('not_done_no_day', missed))
    else proposed.push(chosen)
  }

  const red =
    adaptScene === 'red-move' ||
    adaptScene === 'red-ease' ||
    adaptScene === 'refused'
  switch (adaptScene) {
    case 'closed-day': {
      // Every session that stands from today on, on a day of the
      // availability with no window: a locked one stays and is named so.
      const closed = standing.filter(
        (one) => one.day >= today && windowsOn(one.day, inputs).length === 0,
      )
      for (const one of closed) {
        found.push(
          note(one.locked ? 'locked_on_closed_day' : 'on_closed_day', one),
        )
      }
      if (closed.some((one) => !one.locked)) {
        const chosen = firstClean([
          { case: 'make_again', commands: [{ type: 'regenerate_week' }] },
        ])
        if (chosen !== null) proposed.push(chosen)
      }
      break
    }
    case 'red-move':
    case 'red-ease':
    case 'refused': {
      if (nextKey === undefined) {
        found.push(note('red_no_key'))
      } else {
        found.push(note('red_next_key', nextKey))
        const place = placeAfter(nextKey.day, nextKey.seconds, nextKey.sport)
        const easy = editTemplatesOf(scene).find(
          (one) => !one.key && one.sport === nextKey.sport,
        )
        const changes: AdaptCandidate[] = []
        if (adaptScene !== 'red-ease' && place !== null) {
          changes.push({
            case: 'move_key',
            commands: [
              {
                type: 'move_session',
                session: nextKey.id,
                day: place.day,
                start: place.start,
              },
            ],
          })
        }
        if (easy !== undefined) {
          changes.push({
            case: 'ease_key',
            commands: [
              {
                type: 'replace_session',
                session: nextKey.id,
                template: easy.id,
              },
            ],
          })
        }
        const chosen = firstClean(changes)
        if (chosen === null) found.push(note('red_key_stays', nextKey))
        else proposed.push(chosen)
      }
      // What is left for another press: the key session not done.
      makeUp()
      break
    }
    case 'made-up':
      makeUp()
      break
    case 'dropped':
      if (missed !== undefined) found.push(note('not_done_no_day', missed))
      break
    case 'nothing':
      break
  }

  const readiness = readinessOf(red ? 'red' : readinessScene)
  const [first, ...rest] = proposed
  if (first === undefined) {
    return {
      status: 200,
      body: {
        week_start: week.week_start,
        week_end: week.week_end,
        today,
        readiness,
        found,
        proposal: null,
        nothing: ADAPT_NOTHING,
        waiting: [],
        again: null,
      } satisfies WeekAdaptation,
    }
  }
  const rule = ADAPT_CHANGE_RULE[first.case]
  const waiting = [
    ...new Set(rest.map((one) => ADAPT_CHANGE_RULE[one.case])),
  ].filter((one) => one !== rule)
  lastPreviews.set(scene, first.preview.token)
  lastAdaptations.set(scene, {
    token: first.preview.token,
    commands: first.commands,
    sentence: ADAPT_CHANGE_SENTENCES[first.case],
  })
  return {
    status: 200,
    body: {
      week_start: week.week_start,
      week_end: week.week_end,
      today,
      readiness,
      found,
      proposal: {
        rule,
        case: first.case,
        sentence: ADAPT_CHANGE_SENTENCES[first.case],
        commands: first.commands,
        preview: first.preview,
      },
      nothing: null,
      waiting,
      again: waiting.length > 0 ? ADAPT_AGAIN : null,
    } satisfies WeekAdaptation,
  }
}

/**
 * POST /adaptation/week/apply: the change the scene's last preview proposed,
 * applied as `POST /commands/apply` applies it here, and kept in the History
 * as proposed by the rules, with its sentence as its reason. A token that is
 * not that preview's is refused, as is every apply under `refused`.
 */
function applyAdaptation(
  said: unknown,
  scene: PlanScene,
  adaptScene: AdaptScene,
  inputs: Inputs,
  history: History,
): { status: number; body: unknown } {
  if (!planHasAthlete(scene, inputs, history)) return NO_ATHLETE
  if (
    !isAdaptSent(said) ||
    typeof (said as { token?: unknown }).token !== 'string'
  ) {
    return { status: 422, body: { detail: [{ msg: 'Not an apply' }] } }
  }
  if (adaptScene === 'refused') return NOT_AS_PREVIEWED
  const { token } = said as { week_start: string; token: string }
  const held = lastAdaptations.get(scene)
  const applied = lastApplied.get(scene)
  if (applied?.token === token) return { status: 200, body: applied.body }
  if (held === undefined || held.token !== token) return NOT_AS_PREVIEWED
  const answer = applyCommands(
    { week_start: said.week_start, commands: held.commands, token },
    scene,
    inputs,
    history,
  )
  if (answer.status === 200) {
    const now = planStateOf(scene).weeks.get(said.week_start)
    const newest = now === undefined ? undefined : currentChanges(scene, now)[0]
    if (newest !== undefined) {
      newest.drafted_by = 'engine'
      newest.why = held.sentence
    }
    lastAdaptations.delete(scene)
  }
  return answer
}

// --- what is planned on the Calendar -----------------------------------------------------------

/**
 * The weeks the Calendar shows planned, under the plan scenes above. Each
 * week the scene's plans generated, as the Planning screen has it, so that a
 * week generated here shows on the Calendar too; and, under `planned`,
 * `marked` and `begun`, two weeks generated by earlier plans, invented: this
 * week and the week two before it. Every other week is not generated.
 * `/calendar?plan=ready` shows nothing generated at all, until Generate.
 *
 * Under `planned` (the default) that is, with this week's Monday as M:
 *
 *   M - 14  five sessions, 75 + 45 + 60 + 260 + 60 = 500 min = 30,000 s,
 *           load 82.5 + 32 + 45.5 + 210 + 42.5 = 412.5; low
 *           51 + 45 + 60 + 260 + 60 = 476 min, moderate 0, high 24; shares
 *           476/500 = 0.952, 0, 24/500 = 0.048; its target not shown: the
 *           file has changed since. Its pairs show every class (see
 *           `matching`)
 *   M       four sessions, 45 + 75 + 60 + 90 = 270 min = 16,200 s, load
 *           32.5 + 82.5 + 71 + 75 = 261.0; low 45 + 51 + 28 + 90 = 214 min,
 *           moderate 32, high 24 (214 + 32 + 24 = 270); against the base
 *           phase: low 214/270 = 0.793, below its range from 0.80; moderate
 *           32/270 = 0.119, above its range to 0.10; high 24/270 = 0.089, within
 *           0.05 to 0.15. Monday's session has passed with nothing done, and
 *           Tuesday, Thursday and Saturday have an activity too
 *   M + 7   the scene's plan: four sessions, 75 + 60 + 180 + 90 = 405 min =
 *           24,300 s, load 82.5 + 45.5 + 150 + 64.5 = 342.5; low
 *           51 + 60 + 180 + 90 = 381 min, moderate 0, high 24; low
 *           381/405 = 0.941 within 0.80 to 0.95, moderate 0 within 0 to 0.10,
 *           high 24/405 = 0.059 within 0.05 to 0.15
 *
 * Under `marked` the plan's week has a fifth session, Over-unders, and the
 * file has changed: 465 min, load 413.5, shares 409/465, 32/465 and 24/465
 * with no target. Every week here is longer than the file's short week of
 * 14,400 s, so no tolerance widens a bound, and the verdict is the plain
 * bounds: below_min under the min, above_max over the max, within otherwise.
 */
const EARLIER_PLANS: readonly PlanScene[] = ['planned', 'marked', 'begun']

/** Minutes of a session in the moderate and the high zone, by its title; the rest is low. */
const HARDER_MINUTES: Record<string, { moderate: number; high: number }> = {
  // Four times 6 minutes above FTP (see LONG_INTERVALS).
  'Long intervals': { moderate: 0, high: 24 },
  // Four times 8 minutes up to FTP, none above it (see OVER_UNDERS).
  'Over-unders': { moderate: 32, high: 0 },
  // Four times 4 minutes faster than threshold pace (see SHORT_RUN_INTERVALS).
  'Short run intervals': { moderate: 0, high: 16 },
  // Six times 98 s faster than CSS (see SHORT_SWIM_INTERVALS).
  'Short swim intervals': { moderate: 0, high: 9.8 },
  // Four times 8 minutes just under FTP (see THRESHOLD_8MIN).
  'Threshold 8-minute repeats': { moderate: 32, high: 0 },
  // Four times 6 minutes a little slower than threshold pace (see THRESHOLD_6MIN_RUN).
  'Threshold 6-minute run repeats': { moderate: 24, high: 0 },
  // Eight times 103 s a little slower than CSS (see THRESHOLD_100_SWIM).
  'Threshold 100 m swim repeats': { moderate: 824 / 60, high: 0 },
}

/** The base phase of the mock's Polarized 80/20, which every week here is of. */
const BASE_PHASE: Record<Zone, { target: number; min: number; max: number }> = {
  low: { target: 0.85, min: 0.8, max: 0.95 },
  moderate: { target: 0.05, min: 0, max: 0.1 },
  high: { target: 0.1, min: 0.05, max: 0.15 },
}

/** The server's sentence, copied from `app/api/calendar.py`. */
const FILE_CHANGED: NoTarget = {
  case: 'changed',
  sentence:
    'The methodology file has changed since this week was planned, so its target is not shown.',
}

/** A generated week as the Calendar has it: its sessions, and why its target is not shown. */
interface CalendarPlan {
  sessions: PlanSession[]
  noTarget: NoTarget | null
  /** As its generated week says: changed by hand, and the rules it broke. */
  edited?: boolean
  warnings?: EditViolation[]
}

/** The weeks the Calendar shows planned under a scene, by their Monday. */
function plannedOnCalendar(scene: PlanScene): Map<string, CalendarPlan> {
  const thisMonday = mondayOf(dayBefore(0))
  const found = new Map<string, CalendarPlan>()
  if (EARLIER_PLANS.includes(scene)) {
    const before = daysAfter(thisMonday, -14)
    const early = (startOf(before) / DAY_MS) * 10
    found.set(before, {
      sessions: [
        // A key swim, its work not measured: a swim's never is.
        {
          ...session(
            before,
            early + 1,
            0,
            '06:30',
            26.5,
            'Short swim intervals',
            'key',
            35,
          ),
          sport: 'swim',
          environment: 'pool',
        },
        // A key ride cut short: three of its four repeats, the ceiling held.
        session(
          before,
          early + 2,
          0,
          '18:00',
          75,
          'Threshold 8-minute repeats',
          'key',
          78,
        ),
        session(
          before,
          early + 6,
          1,
          '18:00',
          75,
          'Long intervals',
          'key',
          82.5,
        ),
        // A key run mostly faster than its range, its ceiling with no beats.
        {
          ...session(
            before,
            early + 3,
            2,
            '06:30',
            53,
            'Threshold 6-minute run repeats',
            'key',
            64,
          ),
          sport: 'run',
          environment: 'outdoor',
        },
        // A ride typed in by hand with no time and no load carries it out.
        session(
          before,
          early + 5,
          2,
          '07:30',
          45,
          'Endurance ride outdoors',
          'fill',
          32,
        ),
        // Nothing on its Friday: Thursday's ride carries it out, a day early.
        session(
          before,
          early + 7,
          4,
          '06:00',
          60,
          'Endurance ride outdoors',
          'fill',
          45.5,
        ),
        // Longer than the Saturday ride: partial.
        session(
          before,
          early + 8,
          5,
          '07:00',
          260,
          'Endurance ride outdoors',
          'long',
          210,
        ),
        // A key ride in the evening, its ceiling over.
        session(
          before,
          early + 4,
          5,
          '17:00',
          75,
          'Threshold 8-minute repeats',
          'key',
          78,
        ),
        session(
          before,
          early + 9,
          6,
          '08:00',
          60,
          'Endurance ride indoors',
          'fill',
          42.5,
        ),
      ],
      noTarget: FILE_CHANGED,
    })
    const now = (startOf(thisMonday) / DAY_MS) * 10
    found.set(thisMonday, {
      sessions: [
        session(
          thisMonday,
          now + 6,
          0,
          '06:30',
          45,
          'Endurance ride indoors',
          'fill',
          32.5,
        ),
        session(
          thisMonday,
          now + 7,
          1,
          '18:00',
          75,
          'Long intervals',
          'key',
          82.5,
        ),
        session(thisMonday, now + 8, 3, '18:30', 60, 'Over-unders', 'key', 71),
        session(
          thisMonday,
          now + 9,
          5,
          '07:00',
          90,
          'Endurance ride outdoors',
          'long',
          75,
        ),
      ],
      noTarget: null,
    })
  }
  // The scene's own weeks take the place of an invented one, as the newest plan does.
  const state = planStateOf(scene)
  for (const [monday, week] of state.weeks) {
    const changed =
      state.plan?.week_start === monday && state.plan.methodology.changed
    found.set(monday, {
      sessions: week.sessions,
      noTarget: changed ? FILE_CHANGED : null,
      edited: week.edited,
      warnings: week.warnings,
    })
  }
  return found
}

/** What a generated week's sessions add up to, the way the real server works it out. */
function weekPlanned({
  sessions: listed,
  noTarget,
  edited = false,
  warnings = [],
}: CalendarPlan): WeekPlanned {
  // A skipped session is listed and adds nothing, as on the server.
  const sessions = listed.filter((one) => !one.skipped)
  const seconds = sessions.reduce((sum, one) => sum + one.seconds, 0)
  const harder = (zone: 'moderate' | 'high') =>
    sessions.reduce(
      (sum, one) => sum + (HARDER_MINUTES[one.title]?.[zone] ?? 0) * 60,
      0,
    )
  const inZone: Record<Zone, number> = {
    low: seconds - harder('moderate') - harder('high'),
    moderate: harder('moderate'),
    high: harder('high'),
  }
  const zones = (['low', 'moderate', 'high'] as const).map(
    (zone): PlannedZone => {
      const share = inZone[zone] / seconds
      const { target, min, max } = BASE_PHASE[zone]
      return noTarget === null
        ? {
            zone,
            seconds: inZone[zone],
            share,
            target,
            min,
            max,
            // The stand-in judges by the plain bounds (no tolerance, see above):
            // under its min, over its max, or within.
            verdict:
              share < min ? 'below_min' : share > max ? 'above_max' : 'within',
          }
        : {
            zone,
            seconds: inZone[zone],
            share,
            target: null,
            min: null,
            max: null,
            verdict: null,
          }
    },
  )
  return {
    sessions: sessions.length,
    seconds,
    load: round(sessions.reduce((sum, one) => sum + one.load, 0)),
    intensity: seconds === 0 ? null : { zones, no_target: noTarget },
    edited,
    warnings,
  }
}

// --- the page of a planned session -------------------------------------------------------------

/**
 * GET /plan/sessions/{id} answers every session the Calendar and Planning show
 * above, under every plan scene: the page's own address names no scene, so
 * the scene of the page that asked is tried first and then the others. An id
 * none of them holds answers the server's 404.
 *
 * Every plan here was made with an FTP of 250 W and an LTHR of 165 bpm (the
 * plans' `made_from`). A target is the threshold times the step's fraction in
 * whole watts or beats per minute, a half going up, and its percentages the
 * fraction in whole percentages, as `app.planner.targets` and
 * `app.publishing.text` work them out; the text is written by hand from spec
 * 14.3 for exactly those steps. Whether a session is published is the
 * publishing scene's (see `PUBLISH_SCENES`).
 *
 * One session has targets of two kinds, and so no text: the Over-unders of the
 * `marked` scene's own week, the Friday of next week, whose cool-down is by
 * heart rate. Reach it from `/calendar?plan=marked` or `/planning?plan=marked`.
 * The Over-unders of this week, under every scene, has one kind.
 */
const SNAPSHOT = {
  ftp: 250,
  lthr: 165,
  threshold_pace: null,
  css: null,
  run_lthr: null,
}

/**
 * The `triathlon` and `brick` scenes' plans hold every threshold: a threshold pace of
 * 4:30/km (270 s) and a CSS of 1:40/100 m (100 s) besides the bike's.
 */
const TRIATHLON_SNAPSHOT = {
  ftp: 250,
  lthr: 165,
  threshold_pace: 270,
  css: 100,
  run_lthr: null,
}

/**
 * The thresholds in force under the `thresholds` scene, invented: each
 * confirmed since its plan was made, an FTP of 260 W, an LTHR of 168, a
 * threshold pace of 4:25/km (265 s) and a CSS of 1:38/100 m (98 s); the
 * scene's file reads no run's LTHR.
 */
const THRESHOLDS_IN_FORCE = {
  ftp: 260,
  lthr: 168,
  threshold_pace: 265,
  css: 98,
  run_lthr: null,
}

const by = (
  kind: SessionStep['kind'],
  minutes: number,
  anchor: SessionStep['anchor'],
  target: [number, number],
  percent: [number, number],
): SessionStep => ({
  kind,
  seconds: minutes * 60,
  anchor,
  target,
  percent,
  metres: null,
  hr_ceiling: null,
})

/** A ride's target and its percentages. */
type ByPower = { target: [number, number]; percent: [number, number] }

/** An easy step by power: 250 × 0.56 = 140 W; 250 × 0.75 = 187.5, a half up, 188 W. */
const EASY_BY_POWER: ByPower = {
  target: [140, 188],
  percent: [56, 75],
}

/** A recovery: 250 × 0.45 = 112.5, a half up, 113 W; 250 × 0.55 = 137.5, 138 W. */
const RECOVERY: ByPower = {
  target: [113, 138],
  percent: [45, 55],
}

/** A cool-down: 113 W as above; 250 × 0.65 = 162.5, a half up, 163 W. */
const COOL_DOWN: ByPower = {
  target: [113, 163],
  percent: [45, 65],
}

/**
 * Long intervals, 75 min: a 20 min warm-up, four times 6 min of work at
 * 106–115% of FTP (250 × 1.06 = 265 W; 250 × 1.15 = 287.5, a half up,
 * 288 W) with 4 min of recovery, and a 15 min cool-down. 20 + 4 × (6 + 4) +
 * 15 = 75 min, 24 of them above FTP, as HARDER_MINUTES has it.
 */
const LONG_INTERVALS: PlannedSessionDetail['steps'] = [
  by('warmup', 20, 'ftp', EASY_BY_POWER.target, EASY_BY_POWER.percent),
  {
    count: 4,
    steps: [
      by('work', 6, 'ftp', [265, 288], [106, 115]),
      by('recovery', 4, 'ftp', RECOVERY.target, RECOVERY.percent),
    ],
  },
  by('cooldown', 15, 'ftp', COOL_DOWN.target, COOL_DOWN.percent),
]
const LONG_INTERVALS_TEXT =
  'Warm-up\n- 20m 56-75%\n\n4x\n- 6m 106-115%\n- 4m 45-55%\n\nCool-down\n- 15m 45-65%'

/**
 * Over-unders, 60 min: a 10 min warm-up, four times 8 min of work at 95–100%
 * of FTP (250 × 0.95 = 237.5, a half up, 238 W; 250 × 1.00 = 250 W) with
 * 3 min of recovery, and a 6 min cool-down. 10 + 4 × (8 + 3) + 6 = 60 min,
 * 32 of them moderate and none above FTP, as HARDER_MINUTES has it.
 */
const OVER_UNDERS_WORK = (
  cooldown: SessionStep,
): PlannedSessionDetail['steps'] => [
  by('warmup', 10, 'ftp', EASY_BY_POWER.target, EASY_BY_POWER.percent),
  {
    count: 4,
    steps: [
      by('work', 8, 'ftp', [238, 250], [95, 100]),
      by('recovery', 3, 'ftp', RECOVERY.target, RECOVERY.percent),
    ],
  },
  cooldown,
]
const OVER_UNDERS = OVER_UNDERS_WORK(
  by('cooldown', 6, 'ftp', COOL_DOWN.target, COOL_DOWN.percent),
)
const OVER_UNDERS_TEXT =
  'Warm-up\n- 10m 56-75%\n\n4x\n- 8m 95-100%\n- 3m 45-55%\n\nCool-down\n- 6m 45-65%'
/** The same with a cool-down by heart rate: 165 × 0.60 = 99 bpm; 165 × 0.70 = 115.5, a half up, 116. */
const OVER_UNDERS_TWO_KINDS = OVER_UNDERS_WORK(
  by('cooldown', 6, 'lthr', [99, 116], [60, 70]),
)

/**
 * An easy ride outdoors is one work step by heart rate at 69–83% of LTHR:
 * 165 × 0.69 = 113.85, 114 bpm; 165 × 0.83 = 136.95, 137 bpm. Its text, for
 * each length a ride here has.
 */
const OUTDOORS_TEXT: Record<number, string> = {
  2700: '- 45m 69-83% LTHR',
  3600: '- 1h 69-83% LTHR',
  5400: '- 1h30m 69-83% LTHR',
  9000: '- 2h30m 69-83% LTHR',
  10800: '- 3h 69-83% LTHR',
  15600: '- 4h20m 69-83% LTHR',
}

/** An easy ride on the trainer is one work step by power at 56–75% of FTP; its text by length. */
const TRAINER_TEXT: Record<number, string> = {
  2700: '- 45m 56-75%',
  3600: '- 1h 56-75%',
  5400: '- 1h30m 56-75%',
}

/**
 * A run's step by pace: the threshold pace over the fraction, a half up, the
 * faster end first; its percentages are the fraction's (of threshold speed).
 * Easy: 270 / 0.88 = 306.8, 307 s (5:07); 270 / 0.78 = 346.2, 346 s (5:46).
 */
const byPace = (
  kind: SessionStep['kind'],
  seconds: number,
  target: [number, number],
  percent: [number, number],
): SessionStep => ({
  kind,
  seconds,
  anchor: 'threshold_pace',
  target,
  percent,
  metres: null,
  hr_ceiling: null,
})
const EASY_RUN: [[number, number], [number, number]] = [
  [307, 346],
  [78, 88],
]

/**
 * Short run intervals, 53 min: 15 min easy, four times 4 min at 104–110%
 * (270 / 1.10 = 245.5, 245 s; 270 / 1.04 = 259.6, 260 s) with 3 min at
 * 65–78% (346 s; 270 / 0.65 = 415.4, 415 s), and 10 min easy.
 */
const SHORT_RUN_INTERVALS: PlannedSessionDetail['steps'] = [
  byPace('warmup', 900, ...EASY_RUN),
  {
    count: 4,
    steps: [
      byPace('work', 240, [245, 260], [104, 110]),
      byPace('recovery', 180, [346, 415], [65, 78]),
    ],
  },
  byPace('cooldown', 600, ...EASY_RUN),
]
const SHORT_RUN_INTERVALS_TEXT =
  'Warm-up\n- 15m 5:07/km-5:46/km Pace\n\n4x\n- 4m 4:05/km-4:20/km Pace\n- 3m 5:46/km-6:55/km Pace\n\nCool-down\n- 10m 5:07/km-5:46/km Pace'

/**
 * A swim's step against CSS: CSS plus the offsets, the faster end first, and
 * no percentage. By distance, its time is the metres at the middle of the
 * offsets, a half up: 400 m at 111 s per 100 m is 444 s.
 */
const byCss = (
  kind: SessionStep['kind'],
  seconds: number,
  target: [number, number],
  metres: number | null,
): SessionStep => ({
  kind,
  seconds,
  anchor: 'css',
  target,
  percent: null,
  metres,
  hr_ceiling: null,
})

/**
 * Short swim intervals, 1,590 s: 400 m easy at +8 to +14 s (108–114 s,
 * 444 s), six times 100 m at −4 to −1 s (96–99 s; 97.5 s, 98 s) with 50 m
 * easy (55.5 s, 56 s), and 200 m easy (222 s). 444 + 6 × (98 + 56) + 222 =
 * 1,590 s.
 */
const SHORT_SWIM_INTERVALS: PlannedSessionDetail['steps'] = [
  byCss('warmup', 444, [108, 114], 400),
  {
    count: 6,
    steps: [
      byCss('work', 98, [96, 99], 100),
      byCss('recovery', 56, [108, 114], 50),
    ],
  },
  byCss('cooldown', 222, [108, 114], 200),
]
const SHORT_SWIM_INTERVALS_TEXT =
  'Warm-up\n- 400mtr 1:48/100m-1:54/100m Pace\n\n6x\n- 100mtr 1:36/100m-1:39/100m Pace\n- 50mtr 1:48/100m-1:54/100m Pace\n\nCool-down\n- 200mtr 1:48/100m-1:54/100m Pace'

/**
 * Threshold 8-minute repeats, 75 min, of the `norwegian` scene: a 20 min
 * warm-up, four times 8 min of work at 88–94% of FTP (250 × 0.88 = 220 W;
 * 250 × 0.94 = 235 W) with 2 min of recovery, and a 15 min cool-down. 20 +
 * 4 × (8 + 2) + 15 = 75 min. Each work step stays at or below 5 beats under
 * the bike's LTHR of 165: 160 bpm.
 */
const THRESHOLD_8MIN: PlannedSessionDetail['steps'] = [
  by('warmup', 20, 'ftp', EASY_BY_POWER.target, EASY_BY_POWER.percent),
  {
    count: 4,
    steps: [
      {
        ...by('work', 8, 'ftp', [220, 235], [88, 94]),
        hr_ceiling: { below_lthr: 5, beats: 160 },
      },
      by('recovery', 2, 'ftp', RECOVERY.target, RECOVERY.percent),
    ],
  },
  by('cooldown', 15, 'ftp', COOL_DOWN.target, COOL_DOWN.percent),
]
const THRESHOLD_8MIN_TEXT =
  'Warm-up\n- 20m 56-75%\n\n4x\n- 8m 88-94%\n- 2m 45-55%\n\nCool-down\n- 15m 45-65%'

/**
 * Threshold 6-minute run repeats, 53 min, of the `norwegian` scene: 15 min
 * easy, four times 6 min at 92–97% (270 / 0.97 = 278.4, 278 s; 270 / 0.92 =
 * 293.5, 293 s) with 1 min at 65–78% (346 s; 415 s), and 10 min easy. 15 +
 * 4 × (6 + 1) + 10 = 53 min. Each work step stays at or below 5 beats under
 * the run's LTHR, which was not confirmed: no beats.
 */
const THRESHOLD_6MIN_RUN: PlannedSessionDetail['steps'] = [
  byPace('warmup', 900, ...EASY_RUN),
  {
    count: 4,
    steps: [
      {
        ...byPace('work', 360, [278, 293], [92, 97]),
        hr_ceiling: { below_lthr: 5, beats: null },
      },
      byPace('recovery', 60, [346, 415], [65, 78]),
    ],
  },
  byPace('cooldown', 600, ...EASY_RUN),
]
const THRESHOLD_6MIN_RUN_TEXT =
  'Warm-up\n- 15m 5:07/km-5:46/km Pace\n\n4x\n- 6m 4:38/km-4:53/km Pace\n- 1m 5:46/km-6:55/km Pace\n\nCool-down\n- 10m 5:07/km-5:46/km Pace'

/**
 * Threshold 100 m swim repeats, 1,938 s, of the `double` scene: 400 m easy at
 * +8 to +14 s (108–114 s, 444 s), eight times 100 m at +1 to +4 s (101–104 s;
 * 102.5 s, 103 s) with 50 m easy (55.5 s, 56 s), and 200 m easy (222 s). 444
 * + 8 × (103 + 56) + 222 = 1,938 s.
 */
const THRESHOLD_100_SWIM: PlannedSessionDetail['steps'] = [
  byCss('warmup', 444, [108, 114], 400),
  {
    count: 8,
    steps: [
      byCss('work', 103, [101, 104], 100),
      byCss('recovery', 56, [108, 114], 50),
    ],
  },
  byCss('cooldown', 222, [108, 114], 200),
]
const THRESHOLD_100_SWIM_TEXT =
  'Warm-up\n- 400mtr 1:48/100m-1:54/100m Pace\n\n8x\n- 100mtr 1:41/100m-1:44/100m Pace\n- 50mtr 1:48/100m-1:54/100m Pace\n\nCool-down\n- 200mtr 1:48/100m-1:54/100m Pace'

/**
 * Half distance race-pace ride, 75 min, of the `long-distance` scene: a 20 min
 * warm-up, three times 12 min at 80–85% of FTP (250 × 0.80 = 200 W; 250 ×
 * 0.85 = 212.5, a half up, 213 W) with 3 min of recovery, and a 10 min
 * cool-down. 20 + 3 × (12 + 3) + 10 = 75 min.
 */
const HALF_RACE_PACE_RIDE: PlannedSessionDetail['steps'] = [
  by('warmup', 20, 'ftp', EASY_BY_POWER.target, EASY_BY_POWER.percent),
  {
    count: 3,
    steps: [
      by('work', 12, 'ftp', [200, 213], [80, 85]),
      by('recovery', 3, 'ftp', RECOVERY.target, RECOVERY.percent),
    ],
  },
  by('cooldown', 10, 'ftp', COOL_DOWN.target, COOL_DOWN.percent),
]
const HALF_RACE_PACE_RIDE_TEXT =
  'Warm-up\n- 20m 56-75%\n\n3x\n- 12m 80-85%\n- 3m 45-55%\n\nCool-down\n- 10m 45-65%'

/**
 * Half distance race-pace run, 53 min, of the `long-distance` scene: 15 min
 * easy, twice 12 min at 88–92% (270 / 0.92 = 293.5, 293 s; 270 / 0.88 =
 * 306.8, 307 s) with 2 min at 65–78% (346 s; 415 s), and 10 min easy. 15 +
 * 2 × (12 + 2) + 10 = 53 min.
 */
const HALF_RACE_PACE_RUN: PlannedSessionDetail['steps'] = [
  byPace('warmup', 900, ...EASY_RUN),
  {
    count: 2,
    steps: [
      byPace('work', 720, [293, 307], [88, 92]),
      byPace('recovery', 120, [346, 415], [65, 78]),
    ],
  },
  byPace('cooldown', 600, ...EASY_RUN),
]
const HALF_RACE_PACE_RUN_TEXT =
  'Warm-up\n- 15m 5:07/km-5:46/km Pace\n\n2x\n- 12m 4:53/km-5:07/km Pace\n- 2m 5:46/km-6:55/km Pace\n\nCool-down\n- 10m 5:07/km-5:46/km Pace'

/**
 * Half distance race-pace swim, 1,461 s, of the `long-distance` scene: 400 m
 * easy at +8 to +14 s (444 s), three times 200 m at +3 to +6 s (103–106 s;
 * 104.5 s a 100 m, 209 s) with 50 m easy (56 s), and 200 m easy (222 s).
 * 444 + 3 × (209 + 56) + 222 = 1,461 s.
 */
const HALF_RACE_PACE_SWIM: PlannedSessionDetail['steps'] = [
  byCss('warmup', 444, [108, 114], 400),
  {
    count: 3,
    steps: [
      byCss('work', 209, [103, 106], 200),
      byCss('recovery', 56, [108, 114], 50),
    ],
  },
  byCss('cooldown', 222, [108, 114], 200),
]
const HALF_RACE_PACE_SWIM_TEXT =
  'Warm-up\n- 400mtr 1:48/100m-1:54/100m Pace\n\n3x\n- 200mtr 1:43/100m-1:46/100m Pace\n- 50mtr 1:48/100m-1:54/100m Pace\n\nCool-down\n- 200mtr 1:48/100m-1:54/100m Pace'

/**
 * Long ride with a late race block, 3 h, of the `long-distance` scene: 140 min
 * easy outside at 69–83% of LTHR (114–137 bpm), then 40 min at race effort,
 * 84–90% (165 × 0.84 = 138.6, 139 bpm; 165 × 0.90 = 148.5, a half up, 149
 * bpm).
 */
const HALF_DURABILITY_RIDE: PlannedSessionDetail['steps'] = [
  by('work', 140, 'lthr', [114, 137], [69, 83]),
  by('work', 40, 'lthr', [139, 149], [84, 90]),
]
const HALF_DURABILITY_RIDE_TEXT = '- 2h20m 69-83% LTHR\n- 40m 84-90% LTHR'

/** An easy run is one step at 78–88%, its text by length. */
const EASY_RUN_TEXT: Record<number, string> = {
  1800: '- 30m 5:07/km-5:46/km Pace',
  2700: '- 45m 5:07/km-5:46/km Pace',
  4500: '- 1h15m 5:07/km-5:46/km Pace',
}

/** An easy swim is one step by time at +8 to +15 s (108–115 s); its text by length. */
const EASY_SWIM_TEXT: Record<number, string> = {
  3000: '- 50m 1:48/100m-1:55/100m Pace',
}

/**
 * The FTP test, 20 minutes, as the tests' file gives it
 * (`backend/app/methodology/tests/threshold_tests.yaml`, `bike_ftp_test_20`),
 * on the triathlete's invented FTP of 250 W, a half going up: the warm-up and
 * easy riding at 56–75% (140–188 W); three times 1 min at 56–75% and 1 min
 * at 45–55% (113–138 W); 5 min easy; 5 min all out at 106–120% (250 × 1.06
 * = 265 W, 250 × 1.20 = 300 W); 10 min easy; the 20 min time trial at
 * 105–110% (250 × 1.05 = 262.5, a half up, 263 W; 250 × 1.10 = 275 W); and
 * a 15 min cool-down at 45–65% (113–163 W). 20 + 3 × 2 + 5 + 5 + 10 + 20 +
 * 15 = 81 min. Its text is the one the backend's text test writes out.
 */
const FTP_TEST_TITLE = 'FTP test, 20 minutes'
const FTP_TEST: PlannedSessionDetail['steps'] = [
  by('warmup', 20, 'ftp', EASY_BY_POWER.target, EASY_BY_POWER.percent),
  {
    count: 3,
    steps: [
      by('work', 1, 'ftp', EASY_BY_POWER.target, EASY_BY_POWER.percent),
      by('recovery', 1, 'ftp', RECOVERY.target, RECOVERY.percent),
    ],
  },
  by('recovery', 5, 'ftp', EASY_BY_POWER.target, EASY_BY_POWER.percent),
  by('work', 5, 'ftp', [265, 300], [106, 120]),
  by('recovery', 10, 'ftp', EASY_BY_POWER.target, EASY_BY_POWER.percent),
  by('work', 20, 'ftp', [263, 275], [105, 110]),
  by('cooldown', 15, 'ftp', COOL_DOWN.target, COOL_DOWN.percent),
]
const FTP_TEST_TEXT =
  'Warm-up\n- 20m 56-75%\n\n3x\n- 1m 56-75%\n- 1m 45-55%\n\n- 5m 56-75%\n\n- 5m 106-120%\n\n- 10m 56-75%\n\n- 20m 105-110%\n\nCool-down\n- 15m 45-65%'

/** What to do once a test is done, by marker: the server's sentences, copied from `app/planner/focus.py` (`AFTER_TEST`). */
const AFTER_TEST: Record<GoalMarker, string> = {
  ftp: 'After the test, sync and look at What the rides show in Settings: a threshold is only ever confirmed by you.',
  threshold_pace:
    'After the test, confirm the pace you held in its time trial as your threshold pace in Settings.',
  css: 'After the test, type your two times in Settings to work out your CSS, then confirm it.',
}

/** What the page says of a benchmark ride: the server's sentences, copied from `app/api/plan.py`. */
const BENCHMARK_ABOUT =
  'A benchmark ride: the same watts each time, so your heart rate at that power can be compared over months.'
const BENCHMARK_FTP =
  'Its watts come from the FTP its series was started with, which may not be your FTP today.'

/**
 * A benchmark ride's three steps on its series' FTP, 10 min at 50–60%, 60 min
 * at 70% and 5 min at 45–55%, and its text, in watts. On 230 W: 115–138,
 * 161 and 104–127 W (103.5 and 126.5, a half up).
 */
function benchmarkStepsOn(
  ftp: number,
): Pick<PlannedSessionDetail, 'steps' | 'text'> {
  const on = (
    kind: SessionStep['kind'],
    minutes: number,
    low: number,
    high: number,
  ) =>
    by(
      kind,
      minutes,
      'ftp',
      [wattsAt(ftp, low), wattsAt(ftp, high)],
      [low, high],
    )
  const steps = [
    on('warmup', 10, 50, 60),
    on('work', 60, 70, 70),
    on('cooldown', 5, 45, 55),
  ]
  const [easy, steady, last] = steps.map((one) => one.target)
  return {
    steps,
    text: `Warm-up\n- 10m ${easy![0]}-${easy![1]}w\n\n- 1h ${steady![0]}w\n\nCool-down\n- 5m ${last![0]}-${last![1]}w`,
  }
}

/** The steps and text of a session, by its title and length. */
function stepsOf(
  one: PlanSession,
  twoKinds: boolean,
): Pick<PlannedSessionDetail, 'steps' | 'text'> {
  // A session the coach wrote: its own steps and text, as kept when written.
  const wrote = writtenKept.get(one.id)
  if (wrote !== undefined) return { steps: wrote.steps, text: wrote.text }
  const minutes = one.seconds / 60
  const said = (texts: Record<number, string>) => {
    const text = texts[one.seconds]
    if (text === undefined) {
      throw new Error(
        `The stand-in has no text for a session of ${minutes} min`,
      )
    }
    return text
  }
  switch (one.title) {
    case BENCHMARK.name:
      return benchmarkStepsOn(benchmarkFtps.get(one.id) ?? MOVED_FTP)
    case FTP_TEST_TITLE:
      return { steps: FTP_TEST, text: FTP_TEST_TEXT }
    case 'Threshold 8-minute repeats':
      return { steps: THRESHOLD_8MIN, text: THRESHOLD_8MIN_TEXT }
    case 'Threshold 6-minute run repeats':
      return { steps: THRESHOLD_6MIN_RUN, text: THRESHOLD_6MIN_RUN_TEXT }
    case 'Short run intervals':
      return { steps: SHORT_RUN_INTERVALS, text: SHORT_RUN_INTERVALS_TEXT }
    case 'Short swim intervals':
      return { steps: SHORT_SWIM_INTERVALS, text: SHORT_SWIM_INTERVALS_TEXT }
    case 'Threshold 100 m swim repeats':
      return { steps: THRESHOLD_100_SWIM, text: THRESHOLD_100_SWIM_TEXT }
    case 'Half distance race-pace ride':
      return { steps: HALF_RACE_PACE_RIDE, text: HALF_RACE_PACE_RIDE_TEXT }
    case 'Half distance race-pace run':
      return { steps: HALF_RACE_PACE_RUN, text: HALF_RACE_PACE_RUN_TEXT }
    case 'Half distance race-pace swim':
      return { steps: HALF_RACE_PACE_SWIM, text: HALF_RACE_PACE_SWIM_TEXT }
    case 'Long ride with a late race block':
      return { steps: HALF_DURABILITY_RIDE, text: HALF_DURABILITY_RIDE_TEXT }
    case 'Endurance run outdoors':
    case 'Endurance run on the treadmill':
      return {
        steps: [byPace('work', one.seconds, ...EASY_RUN)],
        text: said(EASY_RUN_TEXT),
      }
    case 'Endurance swim in the pool':
      return {
        steps: [byCss('work', one.seconds, [108, 115], null)],
        text: said(EASY_SWIM_TEXT),
      }
    case 'Long intervals':
      return { steps: LONG_INTERVALS, text: LONG_INTERVALS_TEXT }
    case 'Over-unders':
      return twoKinds
        ? { steps: OVER_UNDERS_TWO_KINDS, text: null }
        : { steps: OVER_UNDERS, text: OVER_UNDERS_TEXT }
    case 'Endurance ride outdoors':
      return {
        steps: [by('work', minutes, 'lthr', [114, 137], [69, 83])],
        text: said(OUTDOORS_TEXT),
      }
    default:
      return {
        steps: [
          by(
            'work',
            minutes,
            'ftp',
            EASY_BY_POWER.target,
            EASY_BY_POWER.percent,
          ),
        ],
        text: said(TRAINER_TEXT),
      }
  }
}

/** Whether a session has targets of two kinds: only the `marked` scene's own Over-unders. */
const twoKindsOf = (scene: PlanScene, monday: string, one: PlanSession) =>
  scene === 'marked' &&
  one.title === 'Over-unders' &&
  planStateOf(scene).plan?.week_start === monday

/**
 * Whether a session of the `thresholds` scene was set on the thresholds in
 * force: its week's thresholds were applied by a change that stands, and it
 * stands on a day from today on.
 */
function setOnThresholdsInForce(
  scene: PlanScene,
  monday: string,
  one: PlanSession,
): boolean {
  const state = planStateOf(scene)
  return (
    scene === 'thresholds' &&
    state.plan?.week_start === monday &&
    state.plan.made_from.thresholds_changed &&
    !thresholdsOutdated(scene, state) &&
    one.day >= dayBefore(0) &&
    !one.skipped &&
    // Applying thresholds passes a benchmark ride over.
    !isBenchmark(one)
  )
}

/** Whole minutes and seconds, as a pace is written in a workout's text. */
const clockOf = (seconds: number) =>
  `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`

/**
 * A session's steps and text worked out again on the thresholds in force
 * (`THRESHOLDS_IN_FORCE`), invented as the rest: a target by power or heart
 * rate from its percentages, a half going up; a pace from the threshold pace
 * over its percentages, the faster end first; against CSS the same offsets
 * from the faster CSS. The text's percentages stay, and each pace in it is
 * written anew.
 */
function onTheThresholdsInForce(
  found: Pick<PlannedSessionDetail, 'steps' | 'text'>,
): Pick<PlannedSessionDetail, 'steps' | 'text'> {
  const halfUp = (value: number) => Math.floor(value + 0.5)
  const paces = new Map<string, string>()
  const anew = (step: SessionStep): SessionStep => {
    const [low, high] = step.percent ?? [0, 0]
    let target: [number, number]
    switch (step.anchor) {
      case 'ftp':
        target = [
          halfUp((THRESHOLDS_IN_FORCE.ftp * low) / 100),
          halfUp((THRESHOLDS_IN_FORCE.ftp * high) / 100),
        ]
        break
      case 'lthr':
        target = [
          halfUp((THRESHOLDS_IN_FORCE.lthr * low) / 100),
          halfUp((THRESHOLDS_IN_FORCE.lthr * high) / 100),
        ]
        break
      case 'threshold_pace':
        target = [
          halfUp((THRESHOLDS_IN_FORCE.threshold_pace * 100) / high),
          halfUp((THRESHOLDS_IN_FORCE.threshold_pace * 100) / low),
        ]
        break
      default: {
        const offset = THRESHOLDS_IN_FORCE.css - TRIATHLON_SNAPSHOT.css
        target = [step.target[0] + offset, step.target[1] + offset]
      }
    }
    if (step.anchor === 'threshold_pace' || step.anchor === 'css') {
      const unit = step.anchor === 'css' ? '/100m' : '/km'
      paces.set(
        `${clockOf(step.target[0])}${unit}-${clockOf(step.target[1])}${unit}`,
        `${clockOf(target[0])}${unit}-${clockOf(target[1])}${unit}`,
      )
    }
    return { ...step, target }
  }
  const steps = found.steps.map((one) =>
    'count' in one ? { ...one, steps: one.steps.map(anew) } : anew(one),
  )
  // One pass over the text, so that a pace written anew is not written again.
  const text =
    found.text === null
      ? null
      : found.text.replace(
          /\d+:\d\d(\/km|\/100m)-\d+:\d\d\1/g,
          (pace) => paces.get(pace) ?? pace,
        )
  return { steps, text }
}

/**
 * One planned session for its page, from the first scene that shows it.
 * Whether it is published is that scene's, under the publishing scene of the
 * page that asked (see `PUBLISH_SCENES`).
 */
function plannedSession(
  id: string,
  asking: PlanScene,
  publishScene: PublishScene,
  sports: SportScene = 'bike',
  weighted = false,
  rides: Scene = 'proposed',
): { status: number; body: unknown } {
  const scenes = [asking, ...PLAN_SCENES.filter((one) => one !== asking)]
  for (const scene of scenes) {
    for (const [monday, week] of plannedOnCalendar(scene)) {
      const one = week.sessions.find((each) => each.id === id)
      if (one === undefined) continue
      const sent = publishStateOf(scene, publishScene).sent.get(id)
      const inForce = setOnThresholdsInForce(scene, monday, one)
      const steps = stepsOf(one, twoKindsOf(scene, monday, one))
      // The FTP a benchmark ride was made on, in its own snapshot.
      const own = isBenchmark(one)
        ? (benchmarkFtps.get(one.id) ?? MOVED_FTP)
        : null
      const made = ofSeveralSports(scene) ? TRIATHLON_SNAPSHOT : SNAPSHOT
      return {
        status: 200,
        body: {
          ...one,
          week_start: monday,
          snapshot: inForce
            ? THRESHOLDS_IN_FORCE
            : own === null
              ? made
              : { ...made, ftp: own },
          ...(inForce ? onTheThresholdsInForce(steps) : steps),
          published: sent !== undefined,
          published_at: sent?.at ?? null,
          remote_seconds: sent?.remoteSeconds ?? null,
          // The server's verdict, as it works it out: the length it answered
          // against the session's own.
          length_agrees:
            sent === undefined ? null : sent.remoteSeconds === one.seconds,
          // The server knows a test by its template; this stand-in by its title.
          test:
            one.title === FTP_TEST_TITLE
              ? { marker: 'ftp', after: AFTER_TEST.ftp }
              : null,
          benchmark:
            own === null
              ? null
              : {
                  steady_w: wattsAt(own, 70),
                  ftp_w: own,
                  about: BENCHMARK_ABOUT,
                  why_its_ftp: BENCHMARK_FTP,
                },
          // The coach's purpose of a session it wrote (step C4 of the coach).
          purpose: writtenKept.get(one.id)?.purpose ?? null,
          ...doneOf(one, monday, steps.steps, scene, sports, weighted, rides),
          fuel: fuelOf(one, week.sessions),
        } satisfies PlannedSessionDetail,
      }
    }
  }
  return NO_SUCH_PLANNED_SESSION
}

/**
 * How much carbohydrate to take during an invented session. THIS IS NOT THE
 * RULE: that is the server's (`app/planner/fuel.py` and its file of numbers).
 * This is a lookup by length and by whether the session is key, on the same
 * four bands, so that the page has something plausible to show. The legs of a
 * brick are looked up together, and a swim has no target. The states, each in a
 * session of the scene's next week (`mock/fuel.test.ts`):
 *
 *   none               ?plan=planned, Thursday's easy ride of 1 h
 *   optional           ?plan=triathlon, Wednesday's key run of 53 min
 *   a range            ?plan=planned, Sunday's easy ride of 1 h 30 min, for
 *                      which the lower end is enough
 *   a range and a mix, and what some take with practice
 *                      ?plan=long-distance, Saturday's key ride of 3 h
 *   a leg of a brick   ?plan=brick, Saturday's run of 30 min after an easy
 *                      ride, so with a mix and nothing said of practice
 *   a swim             ?plan=triathlon, Monday's
 */
function fuelOf(one: PlanSession, sessions: PlanSession[]): FuelSaid {
  const without = (kind: FuelSaid['kind'], byBrick: boolean): FuelSaid => ({
    kind,
    low_g_per_hour: null,
    high_g_per_hour: null,
    low_g: null,
    high_g: null,
    lower_end_enough: false,
    mix_above_g_per_hour: null,
    practised_up_to_g_per_hour: null,
    by_brick: byBrick,
  })
  if (one.sport === 'swim') return without('not_in_water', false)
  const byBrick = one.brick !== null
  const whole = byBrick
    ? sessions.filter((each) => each.day === one.day && each.brick !== null)
    : [one]
  const minutes = whole.reduce((sum, each) => sum + each.seconds, 0) / 60
  const key = whole.some((each) => each.key)
  if (minutes < 45) return without('none', byBrick)
  if (minutes < 75) return without(key ? 'optional' : 'none', byBrick)
  const [low, high] = minutes < 150 ? [30, 60] : [60, 90]
  const inAll = (anHour: number) =>
    Math.floor((anHour * one.seconds) / 3600 + 0.5)
  return {
    kind: 'range',
    low_g_per_hour: low,
    high_g_per_hour: high,
    low_g: inAll(low),
    high_g: inAll(high),
    lower_end_enough: !key,
    mix_above_g_per_hour: high > 60 ? 60 : null,
    practised_up_to_g_per_hour: key && minutes >= 150 ? 120 : null,
    by_brick: byBrick,
  }
}

/** The activity that carried an invented session out, or whether it is missed. */
function doneOf(
  one: PlanSession,
  monday: string,
  steps: PlannedSessionDetail['steps'],
  scene: PlanScene,
  sports: SportScene,
  weighted: boolean,
  rides: Scene,
): Pick<PlannedSessionDetail, 'done' | 'missed'> {
  const { pairs, missed } = matching(
    one.day,
    one.day,
    scene,
    sports,
    weighted,
    rides,
  )
  const pair = pairs.find((each) => each.session.id === one.id)
  return {
    done:
      pair === undefined
        ? null
        : {
            activity_id: pair.activity.card.id,
            activity_day: pair.activity.day,
            activity_name: pair.activity.card.name,
            start: pair.activity.start,
            seconds: pair.activity.card.seconds,
            load: pair.activity.card.load,
            load_source: pair.activity.card.load_source,
            kind: pair.kind,
            adjacent: pair.adjacent,
            time_ratio: pair.time_ratio,
            load_ratio: pair.load_ratio,
            ...measuredOf(one, monday, steps, scene),
          },
    missed: missed.some((each) => each.id === one.id),
  }
}

// --- a key session's work and ceiling (stage 4 step 3) -----------------------------------------

type Measured = Pick<
  SessionDone,
  'work' | 'work_unmeasured' | 'ceiling' | 'ceiling_unchecked'
>

const NOTHING_MEASURED: Measured = {
  work: null,
  work_unmeasured: null,
  ceiling: null,
  ceiling_unchecked: null,
}

/** The server's sentences, copied from the wire of stage 4 step 3. */
const WORK_UNMEASURED = {
  swim: {
    case: 'swim',
    sentence: "A swim's recording gives no pace by the second.",
  },
  two_anchors: {
    case: 'two_anchors',
    sentence: 'Work with two kinds of target is not measured.',
  },
  not_fetched: {
    case: 'not_fetched',
    sentence: "The activity's recording is not fetched yet.",
  },
} as const satisfies Record<string, SessionWorkUnmeasured>

/** By which pace a run's work was read, the server's sentences (step A1 of stage 5). */
const PACE_READ = {
  recorded: { case: 'recorded', sentence: 'Read by the pace as recorded.' },
  grade_adjusted: {
    case: 'grade_adjusted',
    sentence:
      "Read by grade-adjusted pace: each second's pace as it would be on the flat.",
  },
} as const satisfies Record<string, PaceRead>

const CEILING_UNCHECKED = {
  no_lthr: {
    case: 'no_lthr',
    sentence: 'The plan held no LTHR, so the ceiling has no beats.',
  },
  work_not_found: {
    case: 'work_not_found',
    sentence: 'The work was not measured.',
  },
} as const satisfies Record<string, SessionCeilingUnchecked>

/**
 * What the server measured of the key sessions of the `planned` scene's
 * earlier week (the week of M - 14), by their serial past the week's first.
 * Every number is invented and worked out by hand, never here: in range,
 * below, above and the rest add up to the planned work, the share is in range
 * over the planned work to six decimals, and a ceiling is over when above is
 * more than 5% of its seconds.
 *
 *   1  Short swim intervals, Monday: a swim's work is not measured.
 *   2  Threshold 8-minute repeats, Monday, cut short: 4 × 480 = 1,920 s
 *      planned, 1,440 found (three repeats); 1,302 in range, 96 below, 18
 *      above, 504 not done; 1,302 / 1,920 = 0.678125. The ceiling of
 *      160 bpm over the 1,440 s found: 29 s above, 29 / 1,440 = 0.020139,
 *      not more than 72 s: held.
 *   3  Threshold 6-minute run repeats, Wednesday, by pace, mostly faster:
 *      4 × 360 = 1,440 s; 342 in range, 24 below, 1,074 above; 342 / 1,440
 *      = 0.2375. The run's LTHR was not confirmed: its ceiling has no beats.
 *      The run was outdoors over hills: read by grade-adjusted pace.
 *   4  Threshold 8-minute repeats, Saturday: 1,920 s, all found; 1,680 in
 *      range, 240 above; 1,680 / 1,920 = 0.875. The ceiling: 312 s above
 *      160 bpm, 312 / 1,920 = 0.1625, more than 96 s: over.
 *   6  Long intervals, Tuesday, mostly in range: 4 × 360 = 1,440 s; 1,236
 *      in range, 132 below, 72 above; 1,236 / 1,440 = 0.858333. No ceiling.
 */
const MEASURED_EARLIER: Record<number, Measured> = {
  1: { ...NOTHING_MEASURED, work_unmeasured: WORK_UNMEASURED.swim },
  2: {
    work: {
      channel: 'power',
      seconds: 1920,
      found: 1440,
      in_range: 1302,
      below: 96,
      above: 18,
      rest: 504,
      in_share: 0.678125,
      pace_read: null,
    },
    work_unmeasured: null,
    ceiling: {
      beats: 160,
      seconds: 1440,
      above: 29,
      share_above: 0.020139,
      over: false,
    },
    ceiling_unchecked: null,
  },
  3: {
    work: {
      channel: 'pace',
      seconds: 1440,
      found: 1440,
      in_range: 342,
      below: 24,
      above: 1074,
      rest: 0,
      in_share: 0.2375,
      // The Wednesday run was outdoors over hills: read by grade-adjusted pace.
      pace_read: PACE_READ.grade_adjusted,
    },
    work_unmeasured: null,
    ceiling: null,
    ceiling_unchecked: CEILING_UNCHECKED.no_lthr,
  },
  4: {
    work: {
      channel: 'power',
      seconds: 1920,
      found: 1920,
      in_range: 1680,
      below: 0,
      above: 240,
      rest: 0,
      in_share: 0.875,
      pace_read: null,
    },
    work_unmeasured: null,
    ceiling: {
      beats: 160,
      seconds: 1920,
      above: 312,
      share_above: 0.1625,
      over: true,
    },
    ceiling_unchecked: null,
  },
  6: {
    work: {
      channel: 'power',
      seconds: 1440,
      found: 1440,
      in_range: 1236,
      below: 132,
      above: 72,
      rest: 0,
      in_share: 0.858333,
      pace_read: null,
    },
    work_unmeasured: null,
    ceiling: null,
    ceiling_unchecked: null,
  },
}

/** The work steps of a session, a repeat's as written once. */
const workSteps = (steps: PlannedSessionDetail['steps']): SessionStep[] =>
  steps
    .flatMap((item) => ('count' in item ? item.steps : [item]))
    .filter((step) => step.kind === 'work')

/**
 * What the server says of a paired session's work and ceiling: nothing for one
 * that is not key or has no work step; the table above for the earlier week's
 * key sessions; and for any other key session, the reason it was not
 * measured, as the server would give it for a recording not fetched yet.
 */
function measuredOf(
  one: PlanSession,
  monday: string,
  steps: PlannedSessionDetail['steps'],
  scene: PlanScene,
): Measured {
  const work = workSteps(steps)
  if (!one.key || work.length === 0) return NOTHING_MEASURED
  const before = daysAfter(mondayOf(dayBefore(0)), -14)
  if (EARLIER_PLANS.includes(scene) && monday === before) {
    const early = (startOf(before) / DAY_MS) * 10
    const serial = Number(AN_INVENTED_SESSION.exec(one.id)?.[1]) - early
    const found = MEASURED_EARLIER[serial]
    if (found !== undefined) return found
  }
  const ceilings = work.filter((step) => step.hr_ceiling !== null)
  return {
    work: null,
    work_unmeasured:
      one.sport === 'swim'
        ? WORK_UNMEASURED.swim
        : twoKindsOf(scene, monday, one)
          ? WORK_UNMEASURED.two_anchors
          : WORK_UNMEASURED.not_fetched,
    ceiling: null,
    ceiling_unchecked:
      ceilings.length === 0
        ? null
        : ceilings.some((step) => step.hr_ceiling?.beats === null)
          ? CEILING_UNCHECKED.no_lthr
          : CEILING_UNCHECKED.work_not_found,
  }
}

const AN_INVENTED_SESSION = /^019b0c00-0000-7000-8000-(\d{12})$/

// --- publishing ------------------------------------------------------------------------------

/**
 * GET /publish/status and POST /publish/run, with the scene in the address of
 * the page that asked: `/planning?publish=off`, which combines with the plan
 * scenes (`/planning?plan=marked&publish=replaced`). The page of a planned
 * session reads it from its own address too, as in
 * `/calendar/planned/<id>?publish=other-length`: the links to it carry none,
 * and without one it is the default scene.
 *
 *   (none), on     writes on, nothing published yet: Publish sends every
 *                  session of the window, and asking again says there is
 *                  nothing to send; the pages of those sessions then say
 *                  Published
 *   off            writes off: no button, and a publish is refused with the
 *                  server's sentence
 *   replaced       this week's sessions in the window were published, the
 *                  first of them changed since; next week's, a week generated again,
 *                  are not, and the two events of the week it replaced are
 *                  to be removed
 *   other-length   every session of the window that can be sent is
 *                  published, nothing is pending, and Intervals.icu answered
 *                  5 minutes less than ours for each Long intervals
 *   outside        every session of the window that can be sent is
 *                  published, and the check for outside edits, this morning,
 *                  found three of them edited in Intervals.icu: the first
 *                  changed in its start and its workout text, the second
 *                  missing, the third changed in its title and already
 *                  acknowledged (step 21 of stage 3). Best seen as
 *                  `/planning?plan=triathlon&publish=outside`, on the
 *                  Calendar (`/calendar?plan=triathlon&publish=outside`)
 *                  and on their pages, whose address takes both scenes
 *                  (`/calendar/planned/<id>?plan=triathlon&publish=outside`).
 *                  An answer is kept; an overwrite is sent at the next
 *                  Publish, which drops its mark
 *
 * A session that cannot be sent is the `marked` plan scene's own Over-unders
 * (`/planning?plan=marked`), under any publishing scene. Generate again,
 * replacing a published week, puts its events to remove under every
 * publishing scene of its plan scene. Each pair of scenes keeps what was
 * published while this server runs. The window is today to today + 13, as on
 * the server; the times are invented.
 */
const PUBLISH_SCENES = [
  'on',
  'off',
  'replaced',
  'other-length',
  'outside',
] as const
type PublishScene = (typeof PUBLISH_SCENES)[number]

function publishSceneOf(referer: string | undefined): PublishScene {
  if (referer === undefined) return 'on'
  let asked: string | null = null
  try {
    asked = new URL(referer).searchParams.get('publish')
  } catch {
    // Not an address: the default scene.
  }
  return PUBLISH_SCENES.find((scene) => scene === asked) ?? 'on'
}

/** The server's sentences, copied from `app/api/publish.py`. */
const WRITES_OFF = {
  status: 409,
  body: { detail: 'Publishing is turned off on this service' },
}
const CANNOT_SEND =
  'Some sessions have targets of two kinds and cannot be sent.'

/** The last day of the window: today + 13, both included. */
const WINDOW_DAYS = 13

/** What was last sent for one session: when, the length Intervals.icu answered, and whether it has changed since. */
interface Sent {
  at: string
  remoteSeconds: number
  changed: boolean
}

/** What the check for outside edits found of one session's event, and the athlete's answer. */
interface Drift {
  kind: DriftKind
  fields: DriftField[]
  answer: DriftAnswer | null
}

/** What one pair of scenes keeps of what was published. */
interface PublishState {
  sent: Map<string, Sent>
  /** Events of weeks generated again, to be removed at the next Publish. */
  toRemove: number
  lastAt: string | null
  /** The sessions edited outside, by id, and when the calendar was last looked at. */
  outside: Map<string, Drift>
  checkedAt: string | null
}

/** The sessions of the generated weeks from today to today + 13, each with its Monday. */
function inTheWindow(scene: PlanScene): { monday: string; one: PlanSession }[] {
  const today = dayBefore(0)
  const last = daysAfter(today, WINDOW_DAYS)
  const found: { monday: string; one: PlanSession }[] = []
  for (const [monday, week] of plannedOnCalendar(scene)) {
    for (const one of week.sessions) {
      // A skipped session does not stand: it is not sent.
      if (one.skipped) continue
      if (one.day >= today && one.day <= last) found.push({ monday, one })
    }
  }
  return found.sort(
    (a, b) =>
      a.one.day.localeCompare(b.one.day) ||
      a.one.start.localeCompare(b.one.start),
  )
}

/** The length Intervals.icu answers for a session: ours, but under `other-length`. */
const remoteSecondsOf = (publishScene: PublishScene, one: PlanSession) =>
  publishScene === 'other-length' && one.title === 'Long intervals'
    ? one.seconds - 300
    : one.seconds

function freshPublish(
  scene: PlanScene,
  publishScene: PublishScene,
): PublishState {
  const state: PublishState = {
    sent: new Map(),
    toRemove: 0,
    lastAt: null,
    outside: new Map(),
    checkedAt: null,
  }
  if (publishScene === 'on' || publishScene === 'off') return state
  // Published yesterday evening, an invented time.
  const at = `${dayBefore(1)}T21:15:00Z`
  const nextMonday = daysAfter(mondayOf(dayBefore(0)), 7)
  for (const { monday, one } of inTheWindow(scene)) {
    if (twoKindsOf(scene, monday, one)) continue
    // Under `replaced`, next week is the week generated again: not sent yet.
    if (publishScene === 'replaced' && monday >= nextMonday) continue
    state.sent.set(one.id, {
      at,
      remoteSeconds: remoteSecondsOf(publishScene, one),
      // Under `replaced`, the first one sent has changed since.
      changed: publishScene === 'replaced' && state.sent.size === 0,
    })
    state.lastAt = at
  }
  if (publishScene === 'replaced') state.toRemove = 2
  if (publishScene === 'outside') {
    // Looked at this morning, an invented time; three of the sessions sent
    // were found edited there.
    state.checkedAt = `${dayBefore(0)}T10:30:00Z`
    const found: Drift[] = [
      { kind: 'differs', fields: ['start', 'text'], answer: null },
      { kind: 'missing', fields: [], answer: null },
      { kind: 'differs', fields: ['title'], answer: 'acknowledged' },
    ]
    for (const id of state.sent.keys()) {
      const one = found.shift()
      if (one === undefined) break
      state.outside.set(id, one)
    }
  }
  return state
}

const publishStates = new Map<string, PublishState>()

function publishStateOf(
  scene: PlanScene,
  publishScene: PublishScene,
): PublishState {
  const key = `${scene} ${publishScene}`
  let found = publishStates.get(key)
  if (found === undefined) {
    found = freshPublish(scene, publishScene)
    publishStates.set(key, found)
  }
  return found
}

/**
 * A week generated again: what was published of it is to be removed, under
 * every publishing scene of its plan scene. Its new sessions are sent at the
 * next Publish.
 */
function publishedWeekReplaced(scene: PlanScene, week: PlannedWeek): void {
  publishedSessionsGone(scene, week.sessions)
}

/**
 * Sessions that no longer stand, by a week replaced or by an edit: what was
 * published of them is to be removed, under every publishing scene of their
 * plan scene.
 */
function publishedSessionsGone(scene: PlanScene, sessions: PlanSession[]) {
  for (const publishScene of PUBLISH_SCENES) {
    const state = publishStateOf(scene, publishScene)
    for (const one of sessions) {
      if (state.sent.delete(one.id)) state.toRemove += 1
      state.outside.delete(one.id)
    }
  }
}

/** What a publish would do now, sorted as the server sorts it. */
function publishWork(scene: PlanScene, publishScene: PublishScene) {
  const state = publishStateOf(scene, publishScene)
  const work = {
    create: [] as PlanSession[],
    update: [] as PlanSession[],
    unchanged: [] as PlanSession[],
    cannot: [] as PlanSession[],
  }
  for (const { monday, one } of inTheWindow(scene)) {
    const sent = state.sent.get(one.id)
    if (twoKindsOf(scene, monday, one)) work.cannot.push(one)
    else if (sent === undefined) work.create.push(one)
    // An overwrite the athlete asked is sent again although nothing changed.
    else if (sent.changed || state.outside.get(one.id)?.answer === 'overwrite')
      work.update.push(one)
    else work.unchanged.push(one)
  }
  return { state, work }
}

function publishStatus(
  scene: PlanScene,
  publishScene: PublishScene,
  inputs: Inputs,
  history: History,
): PublishStatus {
  const writesAllowed = publishScene !== 'off'
  if (!planHasAthlete(scene, inputs, history)) {
    return {
      writes_allowed: writesAllowed,
      today: null,
      first_day: null,
      last_day: null,
      to_create: 0,
      to_update: 0,
      to_remove: 0,
      unchanged: 0,
      cannot: 0,
      pending: false,
      cannot_sentence: null,
      last_published_at: null,
      checked_at: null,
      outside: [],
      edited_outside: 0,
      warning: 0,
      race_legs: [],
    }
  }
  const { state, work } = publishWork(scene, publishScene)
  // The race days of the `race-day` scene alone, so other screens stay as they were.
  const raceLegs =
    inputs === 'race-day' ? raceLegWork().map(({ leg }) => leg) : []
  const today = dayBefore(0)
  // The sessions edited outside a publish looks at now, by day and start.
  const outside: OutsideSession[] = inTheWindow(scene).flatMap(({ one }) => {
    const drift = state.outside.get(one.id)
    return drift === undefined || !state.sent.has(one.id)
      ? []
      : [
          {
            id: one.id,
            day: one.day,
            start: one.start,
            title: one.title,
            sport: one.sport,
            ...drift,
          },
        ]
  })
  return {
    writes_allowed: writesAllowed,
    today,
    first_day: today,
    last_day: daysAfter(today, WINDOW_DAYS),
    to_create: work.create.length,
    to_update: work.update.length,
    to_remove: state.toRemove,
    unchanged: work.unchanged.length,
    cannot: work.cannot.length,
    pending:
      work.create.length + work.update.length + state.toRemove > 0 ||
      raceLegs.some((one) =>
        ['create', 'update', 'remove'].includes(one.action),
      ),
    cannot_sentence: work.cannot.length > 0 ? CANNOT_SEND : null,
    last_published_at: state.lastAt,
    checked_at: state.checkedAt,
    outside,
    edited_outside: outside.length,
    warning: outside.filter((one) => one.answer === null).length,
    race_legs: raceLegs,
  }
}

/** What a publish did with race legs when no race is inside the window. */
const NO_RACE_LEGS_RUN = {
  race_legs_created: 0,
  race_legs_updated: 0,
  race_legs_removed: 0,
  race_legs_unchanged: 0,
  race_legs_cannot: 0,
}

/** A publish, roughly as the server does it: removes, then sends what is new or changed. */
function publishRun(
  scene: PlanScene,
  publishScene: PublishScene,
  inputs: Inputs,
  history: History,
): { status: number; body: unknown } {
  if (publishScene === 'off') return WRITES_OFF
  if (!planHasAthlete(scene, inputs, history)) {
    return {
      status: 200,
      body: {
        created: 0,
        updated: 0,
        removed: 0,
        unchanged: 0,
        cannot: 0,
        looked: false,
        look_failed: false,
        ...NO_RACE_LEGS_RUN,
      } satisfies PublishRun,
    }
  }
  const { state, work } = publishWork(scene, publishScene)
  const raceLegs = inputs === 'race-day' ? publishRaceLegs() : NO_RACE_LEGS_RUN
  const at = new Date().toISOString()
  const removed = state.toRemove
  state.toRemove = 0
  for (const one of [...work.create, ...work.update]) {
    state.sent.set(one.id, {
      at,
      remoteSeconds: remoteSecondsOf(publishScene, one),
      changed: false,
    })
    // Sent as ours again: an event changed there is put back, a missing one
    // made anew, so it is no longer edited outside.
    state.outside.delete(one.id)
  }
  // The time a session was last sent: a removal alone sends none.
  if (work.create.length + work.update.length > 0) state.lastAt = at
  // Then the check for outside edits, which finds what is still marked.
  if (work.create.length + work.update.length + work.unchanged.length > 0) {
    state.checkedAt = at
  }
  return {
    status: 200,
    body: {
      created: work.create.length,
      updated: work.update.length,
      removed,
      unchanged: work.unchanged.length,
      cannot: work.cannot.length,
      // The server reads the calendar after a publish when a session is published.
      looked:
        work.create.length + work.update.length + work.unchanged.length > 0,
      // The invented Intervals.icu never fails a read.
      look_failed: false,
      ...raceLegs,
    } satisfies PublishRun,
  }
}

/**
 * A check for outside edits (step 21 of stage 3), roughly as the server does
 * it: it looks at the sessions sent and not changed since, and finds again
 * what is marked; nothing is edited in the invented Intervals.icu meanwhile.
 * Not refused where writes are off: it only reads.
 */
function publishCheck(
  scene: PlanScene,
  publishScene: PublishScene,
  inputs: Inputs,
  history: History,
): { status: number; body: unknown } {
  const none = {
    looked: false,
    sessions: 0,
    edited_outside: 0,
    warning: 0,
  } satisfies PublishChecked
  if (!planHasAthlete(scene, inputs, history))
    return { status: 200, body: none }
  const { state, work } = publishWork(scene, publishScene)
  if (work.unchanged.length === 0) return { status: 200, body: none }
  state.checkedAt = new Date().toISOString()
  const found = work.unchanged.flatMap((one) => {
    const drift = state.outside.get(one.id)
    return drift === undefined ? [] : [drift]
  })
  return {
    status: 200,
    body: {
      looked: true,
      sessions: work.unchanged.length,
      edited_outside: found.length,
      warning: found.filter((one) => one.answer === null).length,
    } satisfies PublishChecked,
  }
}

const A_PUBLISH_OUTSIDE = /^POST \/api\/v1\/publish\/outside\/([^/]+)$/

/** The server's sentences, copied from `app/publishing/answers.py`. */
const NOT_EDITED_OUTSIDE = {
  status: 409,
  body: { detail: 'That session is not marked as edited outside' },
}
const NOT_SENT_FROM_HERE = {
  status: 409,
  body: {
    detail: 'A publish no longer sends that session, so it takes no answer',
  },
}

/** Whether a publish sends the session now, which an answer needs: in the window and standing. */
const sentByAPublish = (scene: PlanScene, id: string) =>
  inTheWindow(scene).some(({ one }) => one.id === id)

/** What is stored of a session edited outside, as the server answers it. */
const outsideOf = (
  scene: PlanScene,
  id: string,
  drift: Drift,
): SessionOutside => ({
  ...drift,
  takes_answer: sentByAPublish(scene, id),
})

/**
 * The athlete's answer to a session edited outside, kept per pair of scenes
 * while this server runs, refused as the server refuses it and in its order.
 */
function answerOutside(
  id: string,
  sent: unknown,
  scene: PlanScene,
  publishScene: PublishScene,
): { status: number; body: unknown } {
  const answer = (sent as { answer?: unknown } | undefined)?.answer
  if (answer !== 'acknowledged' && answer !== 'overwrite') {
    return { status: 422, body: { detail: [] } }
  }
  const known = [...plannedOnCalendar(scene).values()].some((week) =>
    week.sessions.some((one) => one.id === id),
  )
  if (!known) return NO_SUCH_PLANNED_SESSION
  const drift = publishStateOf(scene, publishScene).outside.get(id)
  if (drift === undefined) return NOT_EDITED_OUTSIDE
  if (!sentByAPublish(scene, id)) return NOT_SENT_FROM_HERE
  drift.answer = answer
  return { status: 200, body: outsideOf(scene, id, drift) }
}

/**
 * An answer with every planned session in it carrying what the check found of
 * it, under the publishing scene of the page that asked: a session with a mark
 * gets its `edited_outside`, every other keeps the null it has.
 */
function withOutside<T>(
  body: T,
  scene: PlanScene,
  publishScene: PublishScene,
): T {
  const outside = publishStateOf(scene, publishScene).outside
  if (outside.size === 0) return body
  return JSON.parse(JSON.stringify(body), (_key, value: unknown) => {
    if (
      typeof value === 'object' &&
      value !== null &&
      'edited_outside' in value &&
      'id' in value &&
      typeof value.id === 'string'
    ) {
      const drift = outside.get(value.id)
      if (drift !== undefined) {
        return { ...value, edited_outside: outsideOf(scene, value.id, drift) }
      }
    }
    return value
  }) as T
}

// --- the coach -----------------------------------------------------------------------------------

/**
 * The coach (spec 15, 16), invented from end to end: no model is asked.
 *
 * How to ask for each state:
 *
 * - `?coach=off` in the page's address: the coach is not connected. A start
 *   and a message are then refused, as on the server.
 * - A word in the message to the coach chooses how the turn goes. The first
 *   of these the message holds, as a word and in any case, wins:
 *   - "refuse": refused before any stream (409), with the sentence of a turn
 *     still running; nothing is stored.
 *   - "ceiling": the error of the day's ceiling; nothing is stored.
 *   - "cut": some text, then the stream ends with no last event. The same
 *     message sent again (Try again) finishes it.
 *   - "busy": the provider's rate limit, with a wait of 45 seconds. The turn
 *     is left unfinished, so Try again follows.
 *   - "limit": the reply stops at the length limit, with its sentence.
 *   - "numbers": a reply with numbers nothing the application gave supports.
 *   - "long": a reply of many paragraphs and a list, in slow pieces, long
 *     enough to scroll and to stop.
 *   - "draft": the coach reads what the week's brief may set, drafts a
 *     brief of the week Generate makes now and leaves its card, offered on a
 *     week shown as not planned. Its "Generate this week" generates that week
 *     in the page's plan scene (replacing it if the scene had it planned),
 *     with the brief filled by the coach: Planning then says "Set by the
 *     coach in this week's brief", and the card says the week is planned
 *     with this brief.
 *   - "replace": a draft offered on a week shown as planned and changed by
 *     hand, so the card asks the question with all three sentences first.
 *   - "refused": a draft whose Generate is refused with the sentence of a
 *     load above what the week may carry (a 422, as the server answers it).
 *   - "above": a draft whose load is above the most: its week, as Generate
 *     takes it as typed, carries the ramp rule's warning, which the card
 *     shows under "Rules this week breaks".
 *   - "older": two drafts in one turn over two answers; the first is shown
 *     as replaced by the second.
 *   Of the coach's sessions (step C4 of the coach), looked for before the
 *   brief's words above:
 *   - "refused sessions": the coach tried to write the week and the tool
 *     refused it; the reply says so and leaves no draft.
 *   - "stale": a single change whose "Use this week" is refused with the
 *     sentence of a week changed since the draft; the card then stands as
 *     past.
 *   - "swap": a single change: the week's first easy session taken away and
 *     one the coach wrote in its place (Hill repeats for a run, Cadence drills
 *     for a ride).
 *   A draft used already, sent again, answers the plan and changes nothing.
 *   - "started": a single change of the week under way, in a scene that
 *     holds this week (`?plan=two-weeks`): the first easy session not
 *     locked from today on taken away, and one the coach wrote in its place
 *     (on Sunday at 09:00 when there is none). Its card says the week has
 *     started and the days that passed stay; "Use this week" changes this
 *     week on Planning. In a scene without this week the coach says it is
 *     not planned and leaves no draft.
 *   - "sessions": a whole week the coach wrote, of the bike, the run and the
 *     swim, with steps and repeats, every session of the week taken away and
 *     one rule broken (W-SPACING). "Use this week" stores it in the page's
 *     plan scene (generating the week first if it is not planned): Planning
 *     and the Calendar then show the coach's sessions, each with its page,
 *     and the History says "Used the coach's sessions".
 *   A newer draft of either kind replaces an older one of either kind.
 *   Of the coach's changes (step 9 of stage 4), looked for before all the
 *   words above but "refuse" and "ceiling", in a scene that holds the week
 *   Generate makes now (`?plan=planned`, say; in one without it the coach
 *   says it is not planned and leaves no draft):
 *   - "move": a draft of changes, previewed by this stand-in's editor: the
 *     week's first easy session not locked moved to the next evening at
 *     20:30 and a short easy session added before it at 17:15. "Apply this
 *     change" applies it on Planning as one change (the History lists it),
 *     and the card says the week has this change. Changing the week on
 *     Planning after the draft was made leaves it past; a later change
 *     after it was applied leaves it no longer applied, and past.
 *   - "move twice": two drafts of changes in one turn; the first is shown
 *     as replaced by the second.
 *   - "move stale": a draft whose "Apply this change" is refused with the
 *     sentence of a week changed since the draft; the card then stands as
 *     past.
 *   - "move refused": a draft whose "Apply this change" is refused with an
 *     editor's sentence (a 422), which the card shows until the next press;
 *     every press is refused.
 *   A newer draft of any of the three kinds replaces an older one.
 *   - "bold": a reply with bold runs ("**") in a line of its own, in
 *     paragraphs and in both kinds of list, and a "**" left unclosed.
 *   - "gone", with a workout attached: refused before any stream (404) with
 *     the sentence of a workout no longer there, as for an id the stand-in
 *     does not have; nothing is stored, and the text and the chips stay in
 *     the box.
 * - A message that points at workouts ("Ask the coach about this" on the
 *   page of a planned session, of an activity, or on a row of Planning): the
 *   coach reads each, then names them, before the turn its words choose.
 *   The message is stored with each workout's day and title as the
 *   stand-in's own sessions and activities hold them, under the scenes of
 *   the page that sent it.
 *   - "report": the coach reads the weekly report ("Reading the weekly
 *     report", `get_adaptation_report`) and says what it changes, in words.
 *   - anything else: a short reply after a pause, with one reading line.
 * - Stop, during any turn: the stop is stored about two seconds later, with
 *   the text sent so far, as the server stores it when it sees the closed
 *   connection.
 * - The day's ceiling is reached for real too: after 40 turns.
 * - A draft's card stands as the server would work it out at each read, in
 *   the page's plan scene (`?plan=`): generated while that week holds an
 *   equal brief, replaced by a newer draft of its conversation, offered while
 *   Generate makes its week, else past. Its brief and week are the scene's
 *   own week made with the draft's brief, of the bike alone or of three
 *   sports as the scene is; the key sessions and long sessions a brief names
 *   are that week's own, so the brief's lines and the week agree, and a
 *   load it sets is the week's target, set by the brief. Its route answers in the server's order: a body
 *   it does not take, no such conversation, no such draft, a newer draft,
 *   then Generate's own refusals.
 *
 * Three conversations are there from the start: one with a reply whose
 * numbers are not supported, one whose turn stopped at the bound on tool
 * rounds, and one with an unfinished turn (Try again). They, and whatever is
 * started, are kept in memory while the dev server runs. Every word and
 * number of them is invented.
 */

/** The server's fixed sentences (`backend/app/chat/sentences.py`, `app/api/coach.py`). */
const COACH_SAYS = {
  notConnected: 'The coach is not connected: no model provider is set',
  noSuchConversation: 'There is no such conversation',
  turnRunning: 'The coach is still answering in this conversation',
  stoppedHere: 'The coach stopped here. Ask it to go on.',
  maxTokens: 'The reply reached its length limit. Ask the coach to go on.',
  stopped: 'You stopped the coach.',
  closed: 'This answer was left unfinished when a new message was sent.',
  rateLimited: "The model provider's rate limit was reached",
  ceiling: "The coach's limit of turns for today is reached",
  refused: 'The model declined to answer this',
  noSuchDraft: 'There is no such draft',
  newerDraft: 'A newer draft replaced this one',
  workoutGone: 'A workout attached to this message is no longer there',
} as const

/** What talking to the coach sends: the server's list (`sent_to_provider`), word for word. */
const SENT_TO_PROVIDER = [
  'Your messages to the coach, its earlier replies in the same conversation, and the day the conversation started.',
  "The coach's instructions, with the coach notes of the methodology you chose, which are public text of the application and hold nothing about you.",
  "When the coach reads where you stand: today's date, the sports you practice, your thresholds in force with their first day and source, your fitness, fatigue, form and ramp, the methodology you chose, every event in force with its name, day, discipline, priority, a B event's lighter days, a triathlon's format and legs, distance and duration, and which A event the plan aims at, and every marker goal in force with its threshold and sport, its test week, focus block and target, whether you reached it, whether you practice its sport and whether the plan reads it.",
  "When it reads a week: the planned sessions with their titles, times, lengths and loads, the activities done with their names, lengths, distances and loads, the week's sums, whether a generated week was changed by hand and the rules it breaks, each planned session's place in a double threshold day, who made it as it stands and whether the coach wrote it, each planned session's class and the activity that carried it out, each activity's session or that nothing planned it, and in the week that holds today your readiness: its verdict, the day judged, its sentence and which of sleep, HRV and resting heart rate are flagged, never their values.",
  "When it reads a planned session: its title, day, steps and targets, the heart rate ceiling of a step that has one, its template and level, its place in a double threshold day, why it was planned, whether the coach wrote it and the purpose it gave, the thresholds it was made with, the run's LTHR among them when the plan read it, and what was done against it: the activity that carried it out with its name, length and load, its time and load against the session's and its class, and for a key session how much of its work was in, below and above its target range and whether your heart rate went over its ceiling, or that it was missed.",
  "When it reads your plan: its phases, each week's kind and target load, your event's name and day, the other events it read and those of its generated week with their days, priorities and lighter days, what the plan was made from, your own split if it was made with one, whether your event changed since, the brief its generated week was made with, who filled it and the reason given, the double threshold days you wished of that week that it does not hold, the sport of a marker goal's focus on a phase and on that week, whether it is the goal's test week with the test planned or left out, and whether the week Generate makes now is planned and changed by hand.",
  'When it reads an activity: its name, device, lengths, distance, average heart rate and power, its loads and the thresholds behind them, its copies, what you said of the workout in its check-in (the effort, how it felt and the reasons you ticked), and the planned session it carried out with its title, length, load and class, or that nothing planned it.',
  "When it reads a weekly adaptation report: the week judged, its load against its target, each planned session with its title, length, load and class and the activity that carried it out, the activities nothing planned, the changes for the next week each with its rule's sentence, the FTP, threshold pace and CSS proposals that stand, and the level of each key template, with whether each session of its run counted and why, a session you rated 9 or 10 for effort among them, and never the effort, how it felt or the reasons themselves.",
  'When it reads your training load: the daily load, fitness, fatigue, form and ramp of a period of at most 180 days.',
  "When it reads the methodology: the chosen methodology's file, with what it is meant for, its phases, distribution, templates with the distance each is for and whether it is its sport's long session, double threshold days, rules and sources.",
  "When it reads what a week's brief may set: the week Generate makes now with its phase, kind, planned days and sports, the load the methodology fills, the most it would ask and what becomes of a load above it, the shares the week aims at with no brief and whether they are your own split or the default, each planned day's hours you can train and the sports each allows, and the splits, bricks, sports by day, key sessions and long sessions a brief may choose from, with what the week holds in each with no brief.",
  "When it reads an event's race day: the event's name, day, priority, discipline and format, each leg's range in beats per minute, power or pace worked out from your thresholds in force today, a run's heart rate ceiling, a swim's and a run's times, the thresholds not set, and the warm-ups.",
  "When it drafts a week's brief: the parts it chose with its reason, and the week the engine builds from them, with each session's day, time, title, length and load, each session's place in a double threshold day and the double threshold days you wished that it does not hold, the rules the week breaks, and whether generating it would replace a week planned or changed by hand. Nothing is stored until you generate the week.",
  "When it writes sessions of a week: the sessions it wrote with their titles, purposes and steps, and its reason, and the week as they would leave it, with each session's day, time, title, length, load, steps and targets in watts, beats per minute or pace worked out from your thresholds, the sessions it removes, the week's sums and the rules it breaks. Nothing is stored until you use the draft.",
  "When it drafts a change of a week through the editor: the commands it chose with its reason, and the week before and after them, with each session's day, time, title, length and load, the week's sums, fitness, fatigue and form, and the rules it breaks. Nothing is stored until you apply the change.",
  "Never sent: activity streams, GPS positions, your name, Intervals.icu's ids, your password or your Intervals.icu API key.",
  'Never sent: the values of your sleep, HRV and resting heart rate; only the readiness verdict worked out from them, and which of them are flagged, is sent.',
  'Never sent: what you logged as taken during a workout and how your gut felt, and when you answered its check-in.',
  'Not read at all yet: your heart-rate weighting.',
]

const COACH_PROVIDER = 'made-up-provider'
const COACH_MODEL = 'made-up-model-1'
const COACH_TURNS_PER_DAY = 40

/** The labels of the coach's tools, as the server names them. */
const READING = {
  state: 'Reading where you stand',
  week: 'Reading your week',
  session: 'Reading a planned session',
  activity: 'Reading an activity',
  plan: 'Reading your plan',
  load: 'Reading your training load',
  methodology: 'Reading the methodology',
  briefOptions: "Reading what the week's brief may set",
  draft: "Drafting the week's brief",
  sessions: "Writing the week's sessions",
  changes: 'Proposed a change',
  report: 'Reading the weekly report',
  raceDay: 'Reading the race day',
} as const

/** How long the server takes to store a stop after the connection closed. */
const STOP_STORED_MS = 2_000

function coachSceneOf(referer: string | undefined): 'on' | 'off' {
  if (referer === undefined) return 'on'
  try {
    return new URL(referer).searchParams.get('coach') === 'off' ? 'off' : 'on'
  } catch {
    // Not an address: connected.
    return 'on'
  }
}

interface MockConversation {
  id: string
  title: string
  started_at: string
  tokens: CoachTokens
  messages: ShownMessage[]
  deleted: boolean
}

let coachSerial = 0
/** An invented id in the shape of the server's (UUIDv7). */
const coachId = () =>
  `019b0c0a-0000-7000-8000-${String(++coachSerial).padStart(12, '0')}`

const noTokens = (): CoachTokens => ({
  input_tokens: 0,
  output_tokens: 0,
  cache_read_tokens: 0,
  cache_write_tokens: 0,
})

/** The tokens of one invented turn. */
const TURN_TOKENS: CoachTokens = {
  input_tokens: 8_240,
  output_tokens: 312,
  cache_read_tokens: 7_390,
  cache_write_tokens: 0,
}

function addTokens(to: CoachTokens, more: CoachTokens): void {
  to.input_tokens += more.input_tokens
  to.output_tokens += more.output_tokens
  to.cache_read_tokens += more.cache_read_tokens
  to.cache_write_tokens += more.cache_write_tokens
}

function athleteSaid(
  text: string,
  ended: TurnEnded | null,
  clientId = coachId(),
  about: ShownAbout[] = [],
): ShownMessage {
  return {
    id: coachId(),
    role: 'athlete',
    text,
    about,
    tools: [],
    unsupported_numbers: [],
    client_id: clientId,
    ended,
    drafts: [],
    sessions_drafts: [],
    changes_drafts: [],
  }
}

function coachSaid(
  text: string,
  tools: string[] = [],
  unsupported: string[] = [],
): ShownMessage {
  return {
    id: coachId(),
    role: 'coach',
    text,
    about: [],
    tools,
    unsupported_numbers: unsupported,
    client_id: null,
    ended: null,
    drafts: [],
    sessions_drafts: [],
    changes_drafts: [],
  }
}

const FINISHED: TurnEnded = { end: 'end', sentence: null }

/** The title of a conversation: its first message's words, cut on a word to at most 60 characters. */
function titleOf(text: string): string {
  const words = text.split(/\s+/).filter((word) => word !== '')
  const whole = words.join(' ')
  if (whole.length <= 60) return whole
  const room = 60 - 1
  let kept = (words[0] ?? '').slice(0, room)
  for (const word of words.slice(1)) {
    if (kept.length + 1 + word.length > room) break
    kept = `${kept} ${word}`
  }
  return `${kept}…`
}

/** The instant `hours` hours before now. */
const hoursAgo = (hours: number) =>
  new Date(Date.now() - hours * 3_600_000).toISOString()

function seededConversations(): MockConversation[] {
  const fitness = 'How is my fitness going?'
  const move = 'Can I move the long ride to Saturday?'
  const method = 'What does the method say about intervals?'
  return [
    {
      id: coachId(),
      title: titleOf(fitness),
      started_at: hoursAgo(20),
      tokens: { ...TURN_TOKENS },
      messages: [
        athleteSaid(fitness, FINISHED),
        coachSaid('Let me read your training load.', [READING.load]),
        coachSaid(
          'Your fitness went from 41 to 48 over the last six weeks, a steady climb with no week that stands out. Your load came to about 520 a week, which is what the plan asked for.\n\nKeep the easy rides easy and the climb should go on.',
          [],
          ['520'],
        ),
        athleteSaid('And my form today?', FINISHED),
        coachSaid('Let me look at where you stand.', [READING.state]),
        coachSaid(
          'Your form is a little below zero today, which is usual in the middle of a build week. The rest day on Monday should bring it back up.',
        ),
      ],
      deleted: false,
    },
    {
      id: coachId(),
      title: titleOf(move),
      started_at: hoursAgo(3 * 24 + 5),
      tokens: { ...TURN_TOKENS },
      messages: [
        athleteSaid(move, { end: 'rounds', sentence: COACH_SAYS.stoppedHere }),
        coachSaid('Let me look at your week.', [READING.week]),
        coachSaid('', [READING.plan]),
        coachSaid('', [READING.session]),
      ],
      deleted: false,
    },
    {
      id: coachId(),
      title: titleOf(method),
      started_at: hoursAgo(6 * 24 + 2),
      tokens: { ...TURN_TOKENS },
      messages: [
        athleteSaid(method, FINISHED),
        coachSaid('Let me read the methodology.', [READING.methodology]),
        coachSaid(
          'The method keeps most of your time easy and puts the hard work into a few interval sessions. The easy rides are what let you do the intervals well.\n\n- Easy rides stay easy, even on a day you feel fresh.\n- An interval session comes after a rest day or an easy one.\n- The long ride is easy too.',
        ),
        // Its turn failed at the provider: unfinished, so Try again shows.
        athleteSaid('Should I add a third interval session?', null),
      ],
      deleted: false,
    },
  ]
}

const coachState = {
  turnsToday: 7,
  conversations: seededConversations(),
  /** The conversations a turn runs in now. */
  running: new Set<string>(),
}

const foundConversation = (id: string) =>
  coachState.conversations.find((one) => one.id === id && !one.deleted)

const detailOf = (
  one: MockConversation,
  planScene: PlanScene,
): ConversationDetail => ({
  id: one.id,
  title: one.title,
  started_at: one.started_at,
  provider: COACH_PROVIDER,
  model: COACH_MODEL,
  tokens: { ...one.tokens },
  messages: withStanding(one, planScene),
})

function coachStatus(scene: 'on' | 'off'): CoachStatus {
  const on = scene === 'on'
  return {
    connected: on,
    provider: on ? COACH_PROVIDER : null,
    model: on ? COACH_MODEL : null,
    turns_per_day: COACH_TURNS_PER_DAY,
    turns_today: coachState.turnsToday,
    sent_to_provider: SENT_TO_PROVIDER,
  }
}

function conversationsListed(): Conversations {
  return {
    conversations: coachState.conversations
      .filter((one) => !one.deleted)
      .map((one) => ({
        one,
        athlete: one.messages.filter((message) => message.role === 'athlete')
          .length,
      }))
      .filter(({ athlete }) => athlete > 0)
      .sort((a, b) => b.one.started_at.localeCompare(a.one.started_at))
      .map(({ one, athlete }) => ({
        id: one.id,
        title: one.title,
        started_at: one.started_at,
        athlete_messages: athlete,
      })),
  }
}

// --- the coach's drafts of a week's brief (step C3 of the coach) ---

/** The drafts a turn can leave, by the word that chose it. */
type DraftKind =
  'draft' | 'replace' | 'refused' | 'above' | 'older-first' | 'older-second'

/** What the stand-in keeps of a draft beside what the screen is shown. */
interface DraftKept {
  /** The brief as Generate takes it, with the coach's reason. */
  sent: BriefSent
  /** How its week is shown while the draft is offered. */
  pretend: { planned: boolean; edited: boolean }
  /** Its Generate is refused with the sentence of a load above the most. */
  refuses: boolean
}

const draftsKept = new Map<string, DraftKept>()

/** The Monday of the week Generate makes now, as `planAnswer` names it. */
const nextMondayNow = () => daysAfter(mondayOf(dayBefore(0)), 7)

/**
 * The invented brief of each draft. Its key sessions and long sessions are
 * those of the week it is shown with, so the brief's lines and the week
 * agree in every scene; Generate in the stand-in keeps the scene's sessions
 * whatever the brief asks. A key session no template of the scene's brief
 * names (the Norwegian week's) leaves the keys to the methodology.
 */
function briefOfDraft(
  kind: DraftKind,
  scene: PlanScene,
  made: PlannedWeek,
): BriefSent {
  const several = ofSeveralSports(scene)
  const templates = briefOptions(scene, made.week_start).keys.templates
  const keySessions = made.sessions.filter((one) => one.key)
  const named = keySessions.map((one) => ({
    template: templates.find((each) => each.name === one.title)?.id,
    level: one.level,
  }))
  const keys = named.every((one) => one.template !== undefined)
    ? named.map((one) => ({ template: one.template!, level: one.level }))
    : null
  const long: Partial<Record<PlannedSport, number>> = {}
  for (const one of made.sessions) {
    if (one.reason.case === 'long' && one.sport !== 'swim') {
      long[one.sport] = one.seconds
    }
  }
  const longRide = long.bike === undefined ? {} : { long: { bike: long.bike } }
  switch (kind) {
    case 'draft':
      return keys !== null
        ? {
            keys,
            why: "Made-up: the week's key sessions kept as they stand, before a trip.",
          }
        : {
            long,
            why: 'Made-up: the long sessions kept as they stand, before a trip.',
          }
    case 'replace':
      return {
        load: several ? 470 : 400,
        ...longRide,
        why: 'Made-up: a heavier week for the group ride, the long ride kept as it stands.',
      }
    case 'above':
      // Above the most (540 and 412.5), taken as typed with the ramp rule's warning.
      return {
        load: several ? 600 : 450,
        why: 'Made-up: a bigger week while there is time for it, above what the ramp allows.',
      }
    case 'refused':
      return {
        load: several ? 999 : 420,
        why: 'Made-up: a heavier week while the legs feel fresh.',
      }
    case 'older-first':
      return {
        load: several ? 460 : 400,
        why: 'Made-up: a heavier week to make up for the one missed.',
      }
    case 'older-second':
      return {
        load: several ? 420 : 360,
        ...(keys !== null ? { keys } : { long }),
        why: 'Made-up: the week as the methodology plans it, since a missed week is not made up.',
      }
  }
}

/**
 * A draft of the week Generate makes now in a scene: the scene's own week
 * made with the draft's brief, as Generate would make it, its numbers the
 * week's own sums, and the brief as the week's copy holds it.
 */
function draftOf(kind: DraftKind, scene: PlanScene): ShownDraft {
  const monday = nextMondayNow()
  const made = madeWeekOf(scene, monday)
  const sent = briefOfDraft(kind, scene, made)
  const week = withBrief(made, sent, scene)
  const set = week.brief!
  const id = coachId()
  madeNow(id)
  draftsKept.set(id, {
    sent,
    pretend:
      kind === 'replace'
        ? { planned: true, edited: true }
        : { planned: false, edited: false },
    refuses: kind === 'refused',
  })
  return {
    id,
    week_start: monday,
    week_end: daysAfter(monday, 6),
    brief: {
      why: sent.why ?? '',
      load: set.load,
      split: set.split,
      bricks: set.bricks,
      days: set.days,
      keys: set.keys,
      long:
        set.long === null
          ? null
          : set.long.map((one) => ({
              sport: one.sport,
              length_seconds: one.seconds,
            })),
    },
    week: {
      target_load: week.target_load,
      set_by: week.set_by,
      load: week.load,
      planned_seconds: week.seconds,
      by_sport: week.by_sport.map((one) => ({
        sport: one.sport,
        planned_seconds: one.seconds,
        load: one.load,
        share: one.share,
      })),
      limited_by: week.limited_by.sentence,
      left_out: week.left_out,
      sessions: week.sessions.map((one) => ({
        day: one.day,
        start: one.start,
        length_seconds: one.seconds,
        title: one.title,
        sport: one.sport,
        environment: one.environment,
        key: one.key,
        level: one.level,
        load: one.load,
        reason: one.reason.sentence,
        brick_kind: one.brick?.kind ?? null,
        brick_leg: one.brick?.leg ?? null,
        brick_legs: one.brick?.legs ?? null,
      })),
      // The rules the week breaks, left out when it breaks none, as the server sends them.
      ...(week.warnings.length > 0
        ? {
            warnings: week.warnings.map(({ day, start, sentence }) => ({
              day,
              start,
              sentence,
            })),
          }
        : {}),
    },
    standing: 'offered',
    planned: false,
    edited: false,
  }
}

/** Whether a generated week's brief is the draft's, whoever filled it: who and why are not compared. */
function sameBrief(set: WeekBriefSet, draft: ShownDraft['brief']): boolean {
  const parts = (
    one: Pick<WeekBriefSet, 'load' | 'split' | 'bricks' | 'days'>,
    keys: { template: string; level: number | null }[] | null,
    long: { sport: PlannedSport; seconds: number }[] | null,
  ) =>
    JSON.stringify([
      one.load,
      one.split,
      one.bricks,
      one.days,
      keys?.map((key) => [key.template, key.level]) ?? null,
      long,
    ])
  return (
    parts(set, set.keys, set.long) ===
    parts(
      draft,
      draft.keys,
      draft.long?.map((one) => ({
        sport: one.sport,
        seconds: one.length_seconds,
      })) ?? null,
    )
  )
}

/** The messages with each draft's standing, worked out now, as the server does at each read. */
function withStanding(
  one: MockConversation,
  planScene: PlanScene,
): ShownMessage[] {
  // The newest draft of either kind: a newer draft of sessions replaces a
  // brief's, and the other way round (step C4 of the coach).
  const newest = newestDraftOf(one)
  const state = planStateOf(planScene)
  const monday = nextMondayNow()
  const at = (
    draft: ShownDraft,
    standing: ShownDraft['standing'],
    planned = false,
    edited = false,
  ): ShownDraft => ({ ...draft, standing, planned, edited })
  return one.messages.map((message) => ({
    ...message,
    drafts: message.drafts.map((draft) => {
      const brief = state.weeks.get(draft.week_start)?.brief ?? null
      if (brief !== null && sameBrief(brief, draft.brief)) {
        return at(draft, 'generated')
      }
      if (draft.id !== newest) return at(draft, 'replaced')
      if (draft.week_start !== monday) return at(draft, 'past')
      const pretend = draftsKept.get(draft.id)?.pretend
      return at(
        draft,
        'offered',
        pretend?.planned ?? false,
        pretend?.edited ?? false,
      )
    }),
    sessions_drafts: message.sessions_drafts.map((draft) => ({
      ...draft,
      standing: sessionsStanding(draft, newest),
    })),
    changes_drafts: message.changes_drafts.map((draft) => ({
      ...draft,
      standing: changesStanding(draft, newest),
    })),
  }))
}

/** `POST /coach/conversations/{id}/drafts/{draft_id}/generate`, roughly as the server answers it. */
const A_DRAFT_GENERATE =
  /^POST \/api\/v1\/coach\/conversations\/([^/]+)\/drafts\/([^/]+)\/generate$/

function generateFromDraft(
  conversationId: string,
  draftId: string,
  sent: unknown,
  scene: PlanScene,
  methodology: MethodologyScene,
  inputs: Inputs,
  history: History,
): { status: number; body: unknown } {
  // The body is read first, as the framework does: replace alone.
  const body = sent as Record<string, unknown> | null | undefined
  if (
    typeof body !== 'object' ||
    body === null ||
    typeof body.replace !== 'boolean' ||
    Object.keys(body).some((key) => key !== 'replace')
  ) {
    return {
      status: 422,
      body: {
        detail: [{ type: 'value_error', msg: 'Not a body this route takes' }],
      },
    }
  }
  const one = foundConversation(conversationId)
  if (one === undefined) {
    return { status: 404, body: { detail: COACH_SAYS.noSuchConversation } }
  }
  const drafts = one.messages.flatMap((message) => message.drafts)
  const place = drafts.findIndex((draft) => draft.id === draftId)
  const kept = draftsKept.get(draftId)
  if (place < 0 || kept === undefined) {
    return { status: 404, body: { detail: COACH_SAYS.noSuchDraft } }
  }
  if (place !== drafts.length - 1) {
    return { status: 409, body: { detail: COACH_SAYS.newerDraft } }
  }
  if (kept.refuses) return LOAD_ABOVE_MOST
  const monday = drafts[place]!.week_start
  // A week shown as not planned is replaced if the scene has it planned.
  const answered = generate(
    {
      week_start: monday,
      replace: body.replace || !kept.pretend.planned,
      brief: kept.sent,
    },
    scene,
    methodology,
    inputs,
    history,
  )
  if (answered.status === 200) {
    // Filled by the coach: the week says so.
    const weeks = planStateOf(scene).weeks
    const week = weeks.get(monday)
    if (week?.brief)
      weeks.set(monday, { ...week, brief: { ...week.brief, by: 'coach' } })
  }
  return answered
}

// --- the coach's sessions (step C4 of the coach) ---

/** What the stand-in keeps of a session the coach wrote beside its line: the page's own. */
interface WrittenKept {
  purpose: string
  steps: PlannedSessionDetail['steps']
  text: string
}

/** Every session the coach wrote, in a week or in a draft, by its id. */
const writtenKept = new Map<string, WrittenKept>()

let writtenSerial = 0

/** The sessions the coach writes in this stand-in, each invented. */
type WrittenKind =
  | 'over-unders'
  | 'strides'
  | 'css-hundreds'
  | 'long-ride'
  | 'hill-repeats'
  | 'cadence-drills'

interface WrittenShape {
  title: string
  sport: PlannedSport
  environment: PlanSession['environment']
  seconds: number
  reason: keyof typeof REASONS
  load: number
  category: SessionsDraftSession['category']
  purpose: string
  steps: PlannedSessionDetail['steps']
  text: string
}

/**
 * The invented sessions the coach writes, on the triathlon scene's thresholds
 * (an FTP of 250 W, a threshold pace of 270 s per km, a CSS of 100 s per
 * 100 m): each length is the sum of its steps', and each load is made up.
 */
const WRITTEN: Record<WrittenKind, WrittenShape> = {
  // 15 + 3 × (8 + 4) + 10 = 61 min.
  'over-unders': {
    title: 'Over-unders',
    sport: 'bike',
    environment: 'trainer',
    seconds: 3660,
    reason: 'key',
    load: 66.9,
    category: 'moderate',
    purpose:
      'Made-up: time just under and at threshold, to raise what you can hold for an hour.',
    steps: [
      by('warmup', 15, 'ftp', [138, 188], [55, 75]),
      {
        count: 3,
        steps: [
          by('work', 8, 'ftp', [238, 250], [95, 100]),
          by('recovery', 4, 'ftp', [125, 150], [50, 60]),
        ],
      },
      by('cooldown', 10, 'ftp', [125, 163], [50, 65]),
    ],
    text: 'Warm-up\n- 15m 55-75%\n\n3x\n- 8m 95-100%\n- 4m 50-60%\n\nCool-down\n- 10m 50-65%',
  },
  // 600 + 1800 + 6 × (20 + 60) + 300 = 3,180 s.
  strides: {
    title: 'Easy run with strides',
    sport: 'run',
    environment: 'outdoor',
    seconds: 3180,
    reason: 'key',
    load: 52.8,
    category: 'high',
    purpose:
      'Made-up: easy aerobic running with short strides to keep your legs quick.',
    steps: [
      byPace('warmup', 600, [338, 386], [70, 80]),
      byPace('work', 1800, [318, 360], [75, 85]),
      {
        count: 6,
        steps: [
          byPace('work', 20, [235, 257], [105, 115]),
          byPace('recovery', 60, [386, 450], [60, 70]),
        ],
      },
      byPace('cooldown', 300, [360, 450], [60, 75]),
    ],
    text: 'Warm-up\n- 10m 5:38/km-6:26/km Pace\n\n- 30m 5:18/km-6:00/km Pace\n\n6x\n- 20s 3:55/km-4:17/km Pace\n- 1m 6:26/km-7:30/km Pace\n\nCool-down\n- 5m 6:00/km-7:30/km Pace',
  },
  // 440 + 8 × (99 + 20) + 225 = 1,617 s.
  'css-hundreds': {
    title: 'CSS hundreds',
    sport: 'swim',
    environment: 'pool',
    seconds: 1617,
    reason: 'key',
    load: 37.2,
    category: 'high',
    purpose:
      'Made-up: repeats at your CSS with short rests, to hold pace when tired.',
    steps: [
      byCss('warmup', 440, [108, 112], 400),
      {
        count: 8,
        steps: [
          byCss('work', 99, [98, 100], 100),
          byCss('recovery', 20, [130, 140], null),
        ],
      },
      byCss('cooldown', 225, [110, 115], 200),
    ],
    text: 'Warm-up\n- 400mtr 1:48/100m-1:52/100m Pace\n\n8x\n- 100mtr 1:38/100m-1:40/100m Pace\n- 20s 2:10/100m-2:20/100m Pace\n\nCool-down\n- 200mtr 1:50/100m-1:55/100m Pace',
  },
  // 15 + 165 = 180 min.
  'long-ride': {
    title: 'Long endurance ride',
    sport: 'bike',
    environment: 'outdoor',
    seconds: 10800,
    reason: 'long',
    load: 127.9,
    category: 'low',
    purpose:
      "Made-up: the week's long ride, all of it easy, for endurance before the build.",
    steps: [
      by('warmup', 15, 'ftp', [125, 150], [50, 60]),
      by('work', 165, 'ftp', [150, 180], [60, 72]),
    ],
    text: 'Warm-up\n- 15m 50-60%\n\n- 2h45m 60-72%',
  },
  // 900 + 6 × (90 + 150) + 540 = 2,880 s.
  'hill-repeats': {
    title: 'Hill repeats',
    sport: 'run',
    environment: 'outdoor',
    seconds: 2880,
    reason: 'key',
    load: 47.1,
    category: 'high',
    purpose:
      'Made-up: short climbs run hard, for strength in the legs without a long session.',
    steps: [
      byPace('warmup', 900, [338, 386], [70, 80]),
      {
        count: 6,
        steps: [
          byPace('work', 90, [240, 257], [105, 112]),
          byPace('recovery', 150, [386, 450], [60, 70]),
        ],
      },
      byPace('cooldown', 540, [360, 450], [60, 75]),
    ],
    text: 'Warm-up\n- 15m 5:38/km-6:26/km Pace\n\n6x\n- 1m30s 4:00/km-4:17/km Pace\n- 2m30s 6:26/km-7:30/km Pace\n\nCool-down\n- 9m 6:00/km-7:30/km Pace',
  },
  // 10 + 5 × (3 + 2) + 10 = 45 min.
  'cadence-drills': {
    title: 'Cadence drills',
    sport: 'bike',
    environment: 'trainer',
    seconds: 2700,
    reason: 'fill',
    load: 27.4,
    category: 'low',
    purpose:
      'Made-up: easy riding with spells of quick pedalling, for a smoother stroke.',
    steps: [
      by('warmup', 10, 'ftp', [138, 175], [55, 70]),
      {
        count: 5,
        steps: [
          by('work', 3, 'ftp', [150, 175], [60, 70]),
          by('recovery', 2, 'ftp', [125, 150], [50, 60]),
        ],
      },
      by('cooldown', 10, 'ftp', [125, 150], [50, 60]),
    ],
    text: 'Warm-up\n- 10m 55-70%\n\n5x\n- 3m 60-70%\n- 2m 50-60%\n\nCool-down\n- 10m 50-60%',
  },
}

/**
 * A session the coach wrote, on the day `offset` days after the Monday: its
 * line as a week lists it, and its purpose, steps and text kept for its page.
 * Its id is new each time, as the server's would be.
 */
function coachWrote(
  kind: WrittenKind,
  monday: string,
  offset: number,
  start: string,
): PlanSession {
  const shape = WRITTEN[kind]
  const id = `019b0c0c-0000-7000-8000-${String(++writtenSerial).padStart(12, '0')}`
  writtenKept.set(id, {
    purpose: shape.purpose,
    steps: shape.steps,
    text: shape.text,
  })
  return {
    id,
    day: daysAfter(monday, offset),
    start,
    seconds: shape.seconds,
    title: shape.title,
    sport: shape.sport,
    environment: shape.environment,
    key: shape.reason === 'key',
    level: null,
    load: shape.load,
    reason: {
      case: shape.reason,
      sentence: REASONS_BY_SPORT[shape.sport][shape.reason],
    },
    brick: null,
    double: null,
    origin: 'coach',
    locked: false,
    skipped: false,
    warned: false,
    edited_outside: null,
    written: true,
  }
}

/** The category of a session as the server works it out: a written one's by its kind. */
function categoryOf(one: PlanSession): SessionsDraftSession['category'] {
  const shape = Object.values(WRITTEN).find(
    (each) => each.title === one.title && one.written,
  )
  if (shape !== undefined) return shape.category
  return one.key ? 'high' : 'low'
}

/**
 * The `written` scene's week from `monday`: the triathlon scene's, Long
 * intervals and the run on the treadmill taken away and the coach's
 * Over-unders (Tuesday 18:00) and Hill repeats (Thursday 18:30) in their
 * place, as a change of the week, its sums its sessions'.
 */
function writtenWeek(monday: string, madeOn: string): PlannedWeek {
  const sessions = [
    ...triathlonWeek(monday, madeOn).sessions.filter(
      (one) =>
        one.title !== 'Long intervals' &&
        one.title !== 'Endurance run on the treadmill',
    ),
    coachWrote('over-unders', monday, 1, '18:00'),
    coachWrote('hill-repeats', monday, 3, '18:30'),
  ].sort((a, b) => `${a.day} ${a.start}`.localeCompare(`${b.day} ${b.start}`))
  return {
    ...severalSportsWeek(monday, madeOn, sessions, []),
    edited: true,
  }
}

/** The week with `sessions` in place of its own, its sums theirs, changed by hand. */
function withSessions(
  week: PlannedWeek,
  sessions: PlanSession[],
  warnings: EditViolation[],
): PlannedWeek {
  const sorted = [...sessions].sort((a, b) =>
    `${a.day} ${a.start}`.localeCompare(`${b.day} ${b.start}`),
  )
  const sums = draftSums(week, sorted)
  return {
    ...week,
    load: sums.load,
    seconds: sums.seconds,
    by_sport: sums.bySport.map((one) => ({
      sport: one.sport,
      seconds: one.planned_seconds,
      load: one.load,
      share: one.share,
    })),
    sessions: sorted,
    edited: true,
    warnings,
  }
}

/**
 * A week's sums from its sessions, as the server works them out: each of the
 * week's own sports and of the sessions', in the order bike, run, swim.
 */
function draftSums(week: PlannedWeek, sessions: PlanSession[]) {
  const standing = sessions.filter((one) => !one.skipped)
  const load = round(standing.reduce((sum, one) => sum + one.load, 0))
  const seconds = standing.reduce((sum, one) => sum + one.seconds, 0)
  const sports = (['bike', 'run', 'swim'] as const).filter(
    (sport) =>
      week.by_sport.some((one) => one.sport === sport) ||
      standing.some((one) => one.sport === sport),
  )
  return {
    load,
    seconds,
    bySport: sports.map((sport) => {
      const own = standing.filter((one) => one.sport === sport)
      const sportSeconds = own.reduce((sum, one) => sum + one.seconds, 0)
      return {
        sport,
        planned_seconds: sportSeconds,
        load: round(own.reduce((sum, one) => sum + one.load, 0)),
        share: seconds === 0 ? 0 : sportSeconds / seconds,
      }
    }),
  }
}

/**
 * The server's sentence of a week changed since a draft of sessions
 * (`app.editing.store.WEEK_CHANGED`), sent as every 409 is: without its last
 * full stop, which the screen adds.
 */
const SESSIONS_STALE =
  'The week changed since this draft. Ask the coach for a new one'

/** The drafts of sessions a turn can leave, by the word that chose it. */
type SessionsDraftKind = 'sessions' | 'swap' | 'stale' | 'started'

/** What the stand-in keeps of a draft of sessions beside what the screen is shown. */
interface SessionsDraftKept {
  /** The ids it takes away, and the sessions it adds, as they would be stored. */
  remove: string[]
  /**
   * It takes away every session not locked and not of a day gone by
   * (`remove_all`), the only way a draft of a week not made yet takes any away:
   * that week's sessions have no ids to name.
   */
  removeAll: boolean
  add: PlanSession[]
  warnings: EditViolation[]
  /** Its use is refused with the sentence of a week changed since it. */
  stale: boolean
  /** It is of this week, under way (`started`), not of the next. */
  thisWeek: boolean
  /** Its sessions were used; or it was refused as stale, and is past. */
  used: boolean
  past: boolean
  /** The History's change its use stored; null until it is used. */
  change: string | null
  /**
   * The scene, and its week as the draft read it (undefined for a week not
   * made yet): an edit replaces the week, so a week no longer the same object
   * is no longer as the draft read it.
   */
  scene: PlanScene
  read: PlannedWeek | undefined
}

const sessionsDraftsKept = new Map<string, SessionsDraftKept>()

/** The order drafts of either kind were made in: the newest of a conversation is the one that counts. */
const draftOrder = new Map<string, number>()
let draftsMade = 0
const madeNow = (id: string) => draftOrder.set(id, ++draftsMade)

/**
 * A draft of sessions of the week Generate makes now in a scene, read from
 * the week as the scene holds it (or as Generate would make it, when it is
 * not planned):
 *
 * - `sessions`: every session of the week taken away, and a week the coach
 *   wrote in their place: Over-unders on Tuesday, an easy run with strides
 *   on Wednesday morning, CSS hundreds on Thursday and the long ride on
 *   Saturday; the run's spacing after the Over-unders broken (W-SPACING).
 * - `swap` and `stale`: the week's first easy session taken away, and one the
 *   coach wrote of the same sport at its day and start in its place: Hill
 *   repeats for a run, Cadence drills otherwise. `stale` is refused when used.
 * - `started`: the same of the week under way, this week, from today on: the
 *   first easy session not locked of a day not gone by, or none and one
 *   added on Sunday at 09:00. The days gone by stay as they are.
 */
function sessionsDraftOf(
  kind: SessionsDraftKind,
  scene: PlanScene,
): ShownSessionsDraft {
  const today = dayBefore(0)
  const monday = kind === 'started' ? mondayOf(today) : nextMondayNow()
  const stored = planStateOf(scene).weeks.get(monday)
  const week = stored ?? madeWeekOf(scene, monday)
  let remove: PlanSession[]
  let add: PlanSession[]
  let warnings: EditViolation[] = []
  let why: string
  if (kind === 'started') {
    const out = week.sessions.find(
      (one) => !one.key && !one.locked && one.day >= today,
    )
    // A week not made yet has no ids to name: the draft only adds.
    remove = out === undefined || stored === undefined ? [] : [out]
    add = [
      out === undefined
        ? coachWrote('cadence-drills', monday, 6, '09:00')
        : coachWrote(
            out.sport === 'run' ? 'hill-repeats' : 'cadence-drills',
            monday,
            (startOf(out.day) - startOf(monday)) / DAY_MS,
            out.start,
          ),
    ]
    why =
      'Made-up: one session of the days left changed for something fresher; the days that have passed stay as they are.'
  } else if (kind === 'sessions') {
    remove = week.sessions.filter((one) => !one.locked && one.day >= today)
    add = [
      coachWrote('over-unders', monday, 1, '18:00'),
      coachWrote('strides', monday, 2, '07:00'),
      coachWrote('css-hundreds', monday, 3, '12:30'),
      coachWrote('long-ride', monday, 5, '08:00'),
    ]
    warnings = [
      {
        invariant: 'W-SPACING',
        case: 'too_close',
        sentence:
          'This key session starts too soon after the key session before it.',
        day: daysAfter(monday, 2),
        start: '07:00',
        new: true,
      },
    ]
    why =
      'Made-up: a week of three disciplines with one harder session each and an easy long ride.'
  } else {
    const out =
      week.sessions.find((one) => !one.key && one.sport === 'run') ??
      week.sessions.find((one) => !one.key) ??
      week.sessions[0]!
    // A week not made yet has no ids to name: the draft only adds.
    remove = stored === undefined ? [] : [out]
    const offset = (startOf(out.day) - startOf(monday)) / DAY_MS
    add = [
      coachWrote(
        out.sport === 'run' ? 'hill-repeats' : 'cadence-drills',
        monday,
        offset,
        out.start,
      ),
    ]
    why =
      out.sport === 'run'
        ? 'Made-up: short hill repeats in place of the easy run, for strength without a long session.'
        : 'Made-up: cadence drills in place of the easy ride, for a smoother stroke.'
  }
  const removed = new Set(remove.map((one) => one.id))
  const standing = [
    ...week.sessions.filter((one) => !removed.has(one.id)),
    ...add,
  ].sort((a, b) => `${a.day} ${a.start}`.localeCompare(`${b.day} ${b.start}`))
  const added = new Set(add.map((one) => one.id))
  const sums = draftSums(week, standing)
  const id = coachId()
  madeNow(id)
  sessionsDraftsKept.set(id, {
    remove: remove.map((one) => one.id),
    removeAll: kind === 'sessions',
    add,
    warnings,
    stale: kind === 'stale',
    thisWeek: kind === 'started',
    used: false,
    past: false,
    change: null,
    scene,
    read: stored,
  })
  return {
    id,
    week_start: monday,
    week_end: daysAfter(monday, 6),
    standing: 'offered',
    // As the server works it out: a day of the week is before today.
    under_way: monday < today,
    why,
    // A week not made yet holds no stored session to list as taken away.
    removed:
      stored === undefined
        ? []
        : remove.map((one) => ({
            id: one.id,
            day: one.day,
            title: one.title,
          })),
    sessions: standing.map((one) => {
      // An engine session's steps are not shown on the card; any it has no text for are left out.
      let steps: SessionsDraftSession['steps'] = []
      try {
        steps = stepsOf(one, false).steps
      } catch {
        // The stand-in has no steps for it.
      }
      return {
        // Nothing of a week not made yet is stored, so nothing has an id.
        id: added.has(one.id) || stored === undefined ? null : one.id,
        day: one.day,
        start: one.start,
        length_seconds: one.seconds,
        title: one.title,
        sport: one.sport,
        environment: one.environment,
        key: one.key,
        level: one.written ? null : one.level,
        load: one.load,
        reason: one.reason.sentence,
        brick_kind: one.brick?.kind ?? null,
        brick_leg: one.brick?.leg ?? null,
        brick_legs: one.brick?.legs ?? null,
        double: one.double,
        written: one.written,
        purpose: writtenKept.get(one.id)?.purpose ?? null,
        category: categoryOf(one),
        steps,
      }
    }),
    warnings: warnings.map(({ day, start, sentence }) => ({
      day,
      start,
      sentence,
    })),
    target_load: week.target_load,
    load: sums.load,
    planned_seconds: sums.seconds,
    by_sport: sums.bySport,
  }
}

/** Where a draft of sessions stands now, as the server works it out at each read. */
function sessionsStanding(
  draft: ShownSessionsDraft,
  newest: string | undefined,
): ShownSessionsDraft['standing'] {
  const kept = sessionsDraftsKept.get(draft.id)
  if (kept !== undefined && usedStill(kept, draft.week_start)) return 'used'
  if (draft.id !== newest) return 'replaced'
  if (
    kept === undefined ||
    // The week it is of: this week for one of the week under way, else the next.
    draft.week_start !==
      (kept.thisWeek ? mondayOf(dayBefore(0)) : nextMondayNow()) ||
    kept.past ||
    planStateOf(kept.scene).weeks.get(draft.week_start) !== kept.read
  ) {
    return 'past'
  }
  return 'offered'
}

/**
 * Whether a draft's sessions are used: its change is still the newest of its
 * week. A later change by hand leaves it not used, as the server reads it.
 */
function usedStill(kept: SessionsDraftKept, monday: string): boolean {
  if (!kept.used) return false
  const week = planStateOf(kept.scene).weeks.get(monday)
  const newest =
    week === undefined ? undefined : currentChanges(kept.scene, week)[0]
  return newest?.id === kept.change
}

/** `POST /coach/conversations/{id}/sessions-drafts/{draft_id}/use`, roughly as the server answers it. */
const A_SESSIONS_DRAFT_USE =
  /^POST \/api\/v1\/coach\/conversations\/([^/]+)\/sessions-drafts\/([^/]+)\/use$/

function answerSessionsDraftUse(
  conversationId: string,
  draftId: string,
  scene: PlanScene,
  methodology: MethodologyScene,
  inputs: Inputs,
  history: History,
): { status: number; body: unknown } {
  const one = foundConversation(conversationId)
  if (one === undefined) {
    return { status: 404, body: { detail: COACH_SAYS.noSuchConversation } }
  }
  const found = one.messages
    .flatMap((message) => message.sessions_drafts)
    .find((draft) => draft.id === draftId)
  const kept = sessionsDraftsKept.get(draftId)
  if (found === undefined || kept === undefined) {
    return { status: 404, body: { detail: COACH_SAYS.noSuchDraft } }
  }
  // The server asks for the newest draft first, before anything else.
  if (draftId !== newestDraftOf(one)) {
    return { status: 409, body: { detail: COACH_SAYS.newerDraft } }
  }
  // Used already: while its change is still the week's newest, the same
  // request again answers the plan and writes nothing; after another change,
  // the week is no longer as the draft read it.
  if (kept.used) {
    if (!usedStill(kept, found.week_start)) {
      return { status: 409, body: { detail: SESSIONS_STALE } }
    }
    return {
      status: 200,
      body: planAnswer(scene, methodology, inputs, history),
    }
  }
  if (
    kept.stale ||
    kept.past ||
    planStateOf(scene).weeks.get(found.week_start) !== kept.read
  ) {
    kept.past = true
    return { status: 409, body: { detail: SESSIONS_STALE } }
  }
  const monday = found.week_start
  const weeks = planStateOf(scene).weeks
  // A week not yet made is generated first, in the same transaction.
  if (!weeks.has(monday)) {
    const made = generate(
      { week_start: monday, replace: true },
      scene,
      methodology,
      inputs,
      history,
    )
    if (made.status !== 200) return made
  }
  const week = weeks.get(monday)!
  const removed = new Set(kept.remove)
  const today = dayBefore(0)
  const now = withSessions(
    week,
    [
      ...week.sessions.filter((each) =>
        kept.removeAll
          ? each.locked || each.day < today
          : !removed.has(each.id),
      ),
      ...kept.add,
    ],
    kept.warnings,
  )
  weeks.set(monday, now)
  // The History lists it as one change, newest, that takes a revert.
  const changes = currentChanges(scene, week)
  for (const change of changes) change.newest = false
  kept.change = coachId()
  changes.unshift(
    changeOf(
      kept.change,
      new Date().toISOString(),
      ['write_sessions'],
      [
        ...week.sessions
          .filter((each) => !now.sessions.includes(each))
          .map((each) => ({
            before: asHistory(each),
            after: asHistory(each, true),
          })),
        ...kept.add.map((each) => ({ before: null, after: asHistory(each) })),
      ],
      { newest: true, violations: kept.warnings },
    ),
  )
  kept.used = true
  return {
    status: 200,
    body: planAnswer(scene, methodology, inputs, history),
  }
}

/** The newest draft of any of the three kinds in a conversation, which alone may be offered. */
function newestDraftOf(one: MockConversation): string | undefined {
  let newest: string | undefined
  let at = -1
  for (const message of one.messages) {
    for (const draft of [
      ...message.drafts,
      ...message.sessions_drafts,
      ...message.changes_drafts,
    ]) {
      const order = draftOrder.get(draft.id) ?? 0
      if (order > at) {
        at = order
        newest = draft.id
      }
    }
  }
  return newest
}

// --- the coach's drafts of changes (step 9 of stage 4) ---

/** The drafts of changes a turn can leave, by the words that chose it. */
type ChangesDraftKind =
  'move' | 'move-first' | 'move-second' | 'move-stale' | 'move-refused'

/** What the stand-in keeps of a draft of changes beside what the screen is shown. */
interface ChangesDraftKept {
  /** The commands on their week, as POST /commands/preview takes them. */
  sent: PreviewSent
  /** Its use is refused with the sentence of a week changed since it. */
  stale: boolean
  /** Its use is refused with the editor's sentence of a day that has passed. */
  refused: boolean
  /** Applied; or refused as stale, and past. */
  used: boolean
  past: boolean
  /** The History's change its use stored; null until it is used. */
  change: string | null
  /**
   * The scene, and its week as the draft read it: an edit replaces the week,
   * so a week no longer the same object is no longer as the draft read it.
   */
  scene: PlanScene
  read: PlannedWeek
}

const changesDraftsKept = new Map<string, ChangesDraftKept>()

/**
 * A draft of changes to the week Generate makes now in a scene, which must
 * hold it, previewed by the stand-in's own editor (`previewOf`):
 *
 * - `move`, `move-second`, `move-stale`, `move-refused`: the week's first easy
 *   session not locked moved to the next day (the day before, from a Sunday)
 *   at 20:30, and the sport's first easy template added that day at 17:15 at
 *   its shortest length; a week with no such session has only the add.
 * - `move-first`: the move alone, the first of two drafts in one turn, which
 *   the second replaces.
 *
 * Undefined when the scene does not hold the week, or the editor refuses.
 */
function changesDraftOf(
  kind: ChangesDraftKind,
  scene: PlanScene,
  inputs: Inputs,
): ShownChangesDraft | undefined {
  const monday = nextMondayNow()
  const week = planStateOf(scene).weeks.get(monday)
  if (week === undefined) return undefined
  const out = week.sessions.find(
    (one) => !one.key && !one.locked && !one.skipped,
  )
  const offset =
    out === undefined ? 4 : (startOf(out.day) - startOf(monday)) / DAY_MS
  const day = daysAfter(monday, offset === 6 ? 5 : offset + 1)
  const sport = out?.sport ?? 'bike'
  const easy = editTemplatesOf(scene).find(
    (one) => !one.key && one.sport === sport && one.lengths !== null,
  )
  const commands: ChangesDraftCommand[] = []
  if (out !== undefined) {
    commands.push({
      type: 'move_session',
      session: out.id,
      day,
      start: '20:30',
    })
  }
  if (kind !== 'move-first' && easy !== undefined) {
    commands.push({
      type: 'add_session',
      day,
      start: '17:15',
      template: easy.id,
      level: null,
      seconds: easy.lengths![0]!,
    })
  }
  if (commands.length === 0) return undefined
  const sent: PreviewSent = { week_start: monday, commands }
  const found = previewOf(sent, scene, inputs)
  if (!('preview' in found)) return undefined
  const id = coachId()
  madeNow(id)
  changesDraftsKept.set(id, {
    sent,
    stale: kind === 'move-stale',
    refused: kind === 'move-refused',
    used: false,
    past: false,
    change: null,
    scene,
    read: week,
  })
  const today = dayBefore(0)
  const sunday = daysAfter(monday, 6)
  return {
    id,
    week_start: monday,
    week_end: sunday,
    standing: 'offered',
    // As the server works it out: the week has begun and is not over.
    under_way: monday < today && today <= sunday,
    why:
      kind === 'move-first'
        ? 'Made-up: the easy ride moves to the evening of the next day, which is free this week.'
        : 'Made-up: the next evening is free this week, so the easy session moves there and a short one goes before it.',
    commands,
    before: found.preview.before,
    after: found.preview.after,
  }
}

/** Where a draft of changes stands now, as the server works it out at each read. */
function changesStanding(
  draft: ShownChangesDraft,
  newest: string | undefined,
): ShownChangesDraft['standing'] {
  const kept = changesDraftsKept.get(draft.id)
  if (kept !== undefined && appliedStill(kept)) return 'used'
  if (draft.id !== newest) return 'replaced'
  if (
    kept === undefined ||
    draft.week_end < dayBefore(0) ||
    kept.past ||
    planStateOf(kept.scene).weeks.get(draft.week_start) !== kept.read
  ) {
    return 'past'
  }
  return 'offered'
}

/** Whether a draft of changes is applied: its change is still the newest of its week. */
function appliedStill(kept: ChangesDraftKept): boolean {
  if (!kept.used) return false
  const week = planStateOf(kept.scene).weeks.get(kept.sent.week_start)
  const newest =
    week === undefined ? undefined : currentChanges(kept.scene, week)[0]
  return newest?.id === kept.change
}

/** `POST /coach/conversations/{id}/changes-drafts/{draft_id}/use`, roughly as the server answers it. */
const A_CHANGES_DRAFT_USE =
  /^POST \/api\/v1\/coach\/conversations\/([^/]+)\/changes-drafts\/([^/]+)\/use$/

/**
 * The use of a draft of changes: refused in the server's order (no such
 * conversation, no such draft, a newer draft, a week changed since), else
 * its commands previewed and applied by the stand-in's own editor, as one
 * change of the week, and the plan answered. Used again while its change is
 * the week's newest, it answers the plan and writes nothing.
 */
function answerChangesDraftUse(
  conversationId: string,
  draftId: string,
  scene: PlanScene,
  methodology: MethodologyScene,
  inputs: Inputs,
  history: History,
): { status: number; body: unknown } {
  const one = foundConversation(conversationId)
  if (one === undefined) {
    return { status: 404, body: { detail: COACH_SAYS.noSuchConversation } }
  }
  const found = one.messages
    .flatMap((message) => message.changes_drafts)
    .find((draft) => draft.id === draftId)
  const kept = changesDraftsKept.get(draftId)
  if (found === undefined || kept === undefined) {
    return { status: 404, body: { detail: COACH_SAYS.noSuchDraft } }
  }
  if (draftId !== newestDraftOf(one)) {
    return { status: 409, body: { detail: COACH_SAYS.newerDraft } }
  }
  if (kept.used) {
    if (!appliedStill(kept)) {
      return { status: 409, body: { detail: SESSIONS_STALE } }
    }
    return {
      status: 200,
      body: planAnswer(scene, methodology, inputs, history),
    }
  }
  if (
    kept.stale ||
    kept.past ||
    scene !== kept.scene ||
    planStateOf(scene).weeks.get(found.week_start) !== kept.read
  ) {
    kept.past = true
    return { status: 409, body: { detail: SESSIONS_STALE } }
  }
  if (kept.refused) {
    return { status: 422, body: { detail: COMMAND_SENTENCES.past_day } }
  }
  const previewed = previewCommands(kept.sent, scene, inputs, history)
  if (previewed.status !== 200) return previewed
  const { token } = previewed.body as CommandsPreview
  const applied = applyCommands({ ...kept.sent, token }, scene, inputs, history)
  if (applied.status !== 200) return applied
  kept.change = (applied.body as CommandsApplied).change
  kept.used = true
  return {
    status: 200,
    body: planAnswer(scene, methodology, inputs, history),
  }
}

// --- a turn's scripts ---

/** A step of a turn: a pause, a reply written in pieces, a tool read, or the end. */
type Beat =
  | { pause: number }
  | { write: string; every: number }
  | { read: string }
  | { end: TurnClose }

/** How a turn ends, and what is stored of it. */
type TurnClose =
  | {
      how: 'done'
      unsupported: string[]
      drafts?: DraftKind[]
      sessions?: SessionsDraftKind[]
      changes?: ChangesDraftKind[]
    }
  | { how: 'max_tokens' }
  | { how: 'rate_limited' }
  | { how: 'cut' }

const SHORT_REPLY =
  'This week holds four sessions: two easy rides, one with intervals on Wednesday and the long ride on Sunday. Nothing in it is harder than the plan asked for, so keep going as it stands.'

/** The short reply: anything else, and what finishes an unfinished turn. */
const SHORT: Beat[] = [
  { pause: 1_800 },
  { write: 'Let me look at your week.', every: 90 },
  { read: READING.week },
  { pause: 1_500 },
  { write: SHORT_REPLY, every: 110 },
  { end: { how: 'done', unsupported: [] } },
]

const LONG_REPLY = [
  'Here is how the coming weeks of your plan fit together, and why each part is there.',
  'The base phase you are in now is about time, not intensity. Most of your riding stays easy, at a pace where you could talk in full sentences. That is what builds the engine the later weeks rely on: more blood vessels in the legs, a heart that pumps more with each beat, and muscles that burn fat well.',
  'Once a week there is a session with intervals. It is short on purpose. The work itself is hard, but there is little of it, so you recover in a day and the easy rides around it stay easy.',
  'The long ride on the weekend is the centre of the week. Keep it easy from the first minute to the last, even on the climbs. Eat and drink from early on, before you feel you need to.',
  'What to watch for in these weeks:',
  '- Easy rides that creep up in effort. If you finish one tired, the next one should be easier still.\n- Sleep. A short night is a reason to make the day easier, not to skip the rest day.\n- The interval session feeling flat two weeks in a row. That usually means the easy days were not easy enough.\n- Pain that stays after a ride. That is a reason to stop and ask someone who can look at it.',
  'After the base phase comes the build phase. The long ride stays, the second session with intervals comes back, and the easy rides get a little shorter so the week as a whole does not grow too fast.',
  'Then a short taper before your event: less riding, a few short efforts to stay sharp, and plenty of rest. You should arrive at the start feeling fresh and a little restless.',
  'If a week goes wrong, with an illness or a trip, do not try to make up for it. Pick the plan up where it stands, and let the next weeks do their work.',
].join('\n\n')

const LONG: Beat[] = [
  { pause: 1_200 },
  { read: READING.plan },
  { pause: 1_500 },
  { write: LONG_REPLY, every: 220 },
  { end: { how: 'done', unsupported: [] } },
]

const NUMBERS: Beat[] = [
  { pause: 1_000 },
  { read: READING.load },
  { pause: 1_200 },
  {
    write:
      'Your fitness went up by 7 over the last six weeks. Riders at your stage usually gain about 3 a month, so you are a little ahead of that, with a load of about 520 a week.',
    every: 110,
  },
  { end: { how: 'done', unsupported: ['3', '520'] } },
]

const REPORT: Beat[] = [
  { pause: 1_000 },
  { write: 'Let me read the weekly report.', every: 90 },
  { read: READING.report },
  { pause: 1_200 },
  {
    write:
      'Last week went above its target, so the next build week holds its load instead of raising it. Your short intervals move up a level, and the long intervals stay where they are until more of them count.',
    every: 110,
  },
  { end: { how: 'done', unsupported: [] } },
]

const LIMIT: Beat[] = [
  { pause: 1_000 },
  {
    write:
      'Here is how the build phase goes, week by week. The first week keeps the long ride and adds a second interval session in the middle of the week, and the',
    every: 110,
  },
  { end: { how: 'max_tokens' } },
]

const BUSY: Beat[] = [{ pause: 1_500 }, { end: { how: 'rate_limited' } }]

const CUT: Beat[] = [
  { pause: 1_000 },
  {
    write: 'Your plan has three phases. The base phase comes first and',
    every: 120,
  },
  { end: { how: 'cut' } },
]

/** What a drafting turn reads first, as the coach's instructions ask. */
const DRAFT_READS: Beat[] = [
  { pause: 1_200 },
  { write: "Let me see what this week's brief may set.", every: 90 },
  { read: READING.briefOptions },
  { pause: 900 },
  { read: READING.draft },
  { pause: 1_200 },
]

const DRAFT: Beat[] = [
  ...DRAFT_READS,
  {
    write:
      'Here is a draft that keeps what the week holds and leaves the rest to the methodology. The engine built the week from it and checked it. Generate it from the card when you are ready.',
    every: 110,
  },
  { end: { how: 'done', unsupported: [], drafts: ['draft'] } },
]

const REPLACE: Beat[] = [
  ...DRAFT_READS,
  {
    write:
      'Here is a heavier draft for the group ride. That week is already planned and you changed it by hand, so generating it from the card replaces it and drops your changes.',
    every: 110,
  },
  { end: { how: 'done', unsupported: [], drafts: ['replace'] } },
]

const REFUSED: Beat[] = [
  ...DRAFT_READS,
  {
    write:
      'Here is a heavier draft, as you asked. The load is my choice inside what the week may carry.',
    every: 110,
  },
  { end: { how: 'done', unsupported: [], drafts: ['refused'] } },
]

const ABOVE: Beat[] = [
  ...DRAFT_READS,
  {
    write:
      'Here is a bigger week, as you asked. Its load is above what the ramp allows, so the engine warns about it; generate it from the card if you accept that.',
    every: 110,
  },
  { end: { how: 'done', unsupported: [], drafts: ['above'] } },
]

const OLDER: Beat[] = [
  ...DRAFT_READS,
  {
    write: 'Here is a first draft, heavier to make up for the week you missed.',
    every: 110,
  },
  { read: READING.draft },
  { pause: 1_200 },
  {
    write:
      'On second thought, a missed week is not made up. This second draft keeps the week as the methodology plans it, and replaces the first.',
    every: 110,
  },
  {
    end: {
      how: 'done',
      unsupported: [],
      drafts: ['older-first', 'older-second'],
    },
  },
]

/** What a turn that writes sessions reads first, as the coach's instructions ask. */
const SESSIONS_READS: Beat[] = [
  { pause: 1_200 },
  { write: 'Let me read where you stand and what the week holds.', every: 90 },
  { read: READING.state },
  { pause: 600 },
  { read: READING.week },
  { pause: 900 },
  { read: READING.sessions },
  { pause: 1_200 },
]

const SESSIONS: Beat[] = [
  ...SESSIONS_READS,
  {
    write:
      'Here is the week, one harder session in each sport and an easy long ride. The run comes the morning after the over-unders, so the engine warns about the spacing; the strides are short, so I kept it. Use it from the card if it suits you.',
    every: 110,
  },
  { end: { how: 'done', unsupported: [], sessions: ['sessions'] } },
]

const SWAP: Beat[] = [
  ...SESSIONS_READS,
  {
    write:
      'Here is one change: the easy session out, and one I wrote in its place, at the same time. The rest of the week stays as it is.',
    every: 110,
  },
  { end: { how: 'done', unsupported: [], sessions: ['swap'] } },
]

const STALE: Beat[] = [
  ...SESSIONS_READS,
  {
    write:
      'Here is one change for the week. If the week changes before you use it, ask me for a new one.',
    every: 110,
  },
  { end: { how: 'done', unsupported: [], sessions: ['stale'] } },
]

const STARTED: Beat[] = [
  ...SESSIONS_READS,
  {
    write:
      'This week has started, so I changed only what is still to come: one easy session out, and one I wrote in its place. The days that have passed stay as they are.',
    every: 110,
  },
  { end: { how: 'done', unsupported: [], sessions: ['started'] } },
]

/** The same asked in a scene that does not hold this week: nothing to change. */
const STARTED_NOT_PLANNED: Beat[] = [
  ...SESSIONS_READS,
  {
    write:
      'This week is not planned, so there is nothing of it I can change. Ask me about next week instead.',
    every: 110,
  },
  { end: { how: 'done', unsupported: [] } },
]

const BOLD_REPLY = [
  '**This week**',
  'The **long ride** on Sunday is the centre of the week. Keep it **easy** from the first minute to the last.',
  'What to watch for:',
  '- **Sleep**: a short night is a reason to make the day easier.\n- The interval session feeling **flat** two weeks in a row.',
  '1. **Rest** on Monday\n2. Ride easy on Tuesday',
  'A pair left open, like **this one, stays as it is.',
].join('\n\n')

const BOLD: Beat[] = [
  { pause: 1_000 },
  { read: READING.week },
  { pause: 1_000 },
  { write: BOLD_REPLY, every: 110 },
  { end: { how: 'done', unsupported: [] } },
]

const REFUSED_SESSIONS: Beat[] = [
  ...SESSIONS_READS,
  {
    write:
      'I tried to write the week, but the engine refused it: two of the sessions I wrote overlapped in time on Thursday. I have not left a draft. Tell me which of the two matters more and I will write it again.',
    every: 110,
  },
  { end: { how: 'done', unsupported: [] } },
]

/** What a turn that proposes a change reads first (step 9 of stage 4). */
const CHANGES_READS: Beat[] = [
  { pause: 1_200 },
  { write: 'Let me read what the week holds.', every: 90 },
  { read: READING.week },
  { pause: 900 },
  { read: READING.changes },
  { pause: 1_200 },
]

const MOVE: Beat[] = [
  ...CHANGES_READS,
  {
    write:
      'Here is the change: the easy session moves to the next evening, with a short one before it. Apply it from the card if that suits you.',
    every: 110,
  },
  { end: { how: 'done', unsupported: [], changes: ['move'] } },
]

const MOVE_TWICE: Beat[] = [
  ...CHANGES_READS,
  { write: 'A first change: the easy session moves alone.', every: 110 },
  { read: READING.changes },
  { pause: 1_200 },
  {
    write:
      'On second thought, a short session before it keeps the week whole. This second change replaces the first.',
    every: 110,
  },
  {
    end: {
      how: 'done',
      unsupported: [],
      changes: ['move-first', 'move-second'],
    },
  },
]

const MOVE_STALE: Beat[] = [
  ...CHANGES_READS,
  {
    write:
      'Here is the change. If the week changes before you apply it, ask me for a new one.',
    every: 110,
  },
  { end: { how: 'done', unsupported: [], changes: ['move-stale'] } },
]

const MOVE_REFUSED: Beat[] = [
  ...CHANGES_READS,
  {
    write: 'Here is the change. Apply it from the card if that suits you.',
    every: 110,
  },
  { end: { how: 'done', unsupported: [], changes: ['move-refused'] } },
]

/** The same asked in a scene that does not hold the week Generate makes now. */
const MOVE_NOT_PLANNED: Beat[] = [
  ...CHANGES_READS,
  {
    write:
      'Next week is not planned, so there is nothing of it I can change. Generate it first, then ask me again.',
    every: 110,
  },
  { end: { how: 'done', unsupported: [] } },
]

/** The words that choose a script, in the order they are looked for. */
const SCRIPTS: [string, Beat[] | 'refuse' | 'ceiling'][] = [
  ['refuse', 'refuse'],
  ['ceiling', 'ceiling'],
  // Of the coach's changes (step 9 of stage 4), before the words of drafts.
  ['move refused', MOVE_REFUSED],
  ['move stale', MOVE_STALE],
  ['move twice', MOVE_TWICE],
  ['move', MOVE],
  // Of the coach's sessions (step C4 of the coach), before the brief's words.
  ['refused sessions', REFUSED_SESSIONS],
  ['started', STARTED],
  ['stale', STALE],
  ['swap', SWAP],
  ['sessions', SESSIONS],
  ['replace', REPLACE],
  ['refused', REFUSED],
  ['above', ABOVE],
  ['older', OLDER],
  ['draft', DRAFT],
  ['bold', BOLD],
  ['cut', CUT],
  ['busy', BUSY],
  ['limit', LIMIT],
  ['numbers', NUMBERS],
  ['report', REPORT],
  ['long', LONG],
]

function scriptOf(
  text: string,
  planScene: PlanScene,
): Beat[] | 'refuse' | 'ceiling' {
  // Planning's own message, worded: the words below are English.
  if (Object.values(DRAFT_IT).includes(text)) return DRAFT
  for (const [word, script] of SCRIPTS) {
    if (!new RegExp(`\\b${word}\\b`, 'i').test(text)) continue
    // The week under way can be changed only where the scene holds it.
    const thisWeek = mondayOf(dayBefore(0))
    if (script === STARTED && !planStateOf(planScene).weeks.has(thisWeek)) {
      return STARTED_NOT_PLANNED
    }
    // A change is proposed only of a week the scene holds.
    if (
      [MOVE, MOVE_TWICE, MOVE_STALE, MOVE_REFUSED].includes(script as Beat[]) &&
      !planStateOf(planScene).weeks.has(nextMondayNow())
    ) {
      return MOVE_NOT_PLANNED
    }
    return script
  }
  return SHORT
}

const STREAM_HEADERS = {
  'Content-Type': 'text/event-stream; charset=utf-8',
  'Cache-Control': 'no-store',
}

/**
 * An event as the server writes it (`encode` in `app/api/coach.py`). What a
 * tool reads and how a turn ended are the server's words, in the language the
 * request asked for. A piece of the reply is the model's: it is never worded.
 */
const eventOf = (event: CoachEvent, { req }: ServerResponse) => {
  const data = JSON.stringify(event.data, (field, value: unknown) =>
    field === 'label' || field === 'detail'
      ? JSON.parse(written(value, req.headers['accept-language']))
      : value,
  )
  return `event: ${event.event}\ndata: ${data}\n\n`
}

const KEEP_ALIVE = ': keep-alive\n\n'

const sleep = (ms: number) =>
  new Promise<void>((resolve) => setTimeout(resolve, ms))

/** The pieces a reply is written in: two or three words each, its spaces and line breaks kept. */
function piecesOf(text: string): string[] {
  const words = text.match(/\S+\s*/g) ?? []
  const pieces: string[] = []
  for (let at = 0; at < words.length; at += 3) {
    pieces.push(words.slice(at, at + 3).join(''))
  }
  return pieces
}

/** An answer as JSON, in the language its request asked for. The words are read when the mock starts. */
let written = wordedJson([])

function sendJson(
  response: ServerResponse,
  status: number,
  body?: unknown,
): void {
  response.statusCode = status
  response.setHeader('Cache-Control', 'no-store')
  if (body === undefined) {
    response.end()
    return
  }
  response.setHeader('Content-Type', 'application/json')
  response.end(written(body, response.req.headers['accept-language']))
}

/**
 * What the athlete sent, if it is a message: 1 to 4,000 characters once
 * trimmed, an id, and the workouts it points at, none to three and none
 * twice (left out, none).
 */
function saidOf(sent: unknown): CoachSaid | null {
  if (typeof sent !== 'object' || sent === null) return null
  const {
    text,
    client_id: clientId,
    about = [],
  } = sent as Record<string, unknown>
  if (typeof text !== 'string' || typeof clientId !== 'string') return null
  const trimmed = text.trim()
  if (trimmed.length < 1 || trimmed.length > 4_000 || clientId === '') {
    return null
  }
  const pointed = aboutOf(about)
  if (pointed === null) return null
  return { text: trimmed, client_id: clientId, about: pointed }
}

/** The workouts a message points at, as the server takes them; null for what it refuses. */
function aboutOf(about: unknown): CoachAbout[] | null {
  if (!Array.isArray(about) || about.length > 3) return null
  const taken: CoachAbout[] = []
  for (const one of about as unknown[]) {
    if (typeof one !== 'object' || one === null) return null
    const { kind, id } = one as Record<string, unknown>
    if (kind !== 'planned_session' && kind !== 'activity') return null
    if (typeof id !== 'string' || id === '') return null
    if (taken.some((had) => had.kind === kind && had.id === id)) return null
    taken.push({ kind, id })
  }
  return taken
}

/** Find a workout a message points at among the stand-in's own, as its page would. */
type FindWorkout = (about: CoachAbout) => ShownAbout | undefined

/**
 * The turn's beats with a line that names the workouts the message points
 * at, read first, as the coach reads each before it answers about it.
 */
function pointedAt(beats: Beat[], about: ShownAbout[]): Beat[] {
  if (about.length === 0) return beats
  const named = about
    .map((one) =>
      one.kind === 'planned_session'
        ? `the planned session "${one.title}" of ${one.day}`
        : `the activity "${one.title}" of ${one.day}`,
    )
    .join(', and ')
  return [
    { pause: 600 },
    ...about.map((one) => ({
      read: one.kind === 'planned_session' ? READING.session : READING.activity,
    })),
    { write: `You pointed me at ${named}.\n\n`, every: 90 },
    ...beats,
  ]
}

/**
 * Play a turn as a stream, as the server would: the athlete's message is
 * stored first, unfinished; what the coach says is stored when the turn ends.
 * A closed connection is a stop, stored after a short delay.
 */
async function playTurn(
  one: MockConversation,
  athlete: ShownMessage,
  beats: Beat[],
  response: ServerResponse,
  planScene: PlanScene,
  inputs: Inputs,
): Promise<void> {
  coachState.running.add(one.id)
  response.writeHead(200, STREAM_HEADERS)
  let closed = false
  response.on('close', () => {
    closed = !response.writableEnded
  })
  // What the coach said so far: messages ended by a tool read, and the text
  // being written now.
  const said: ShownMessage[] = []
  let writing = ''
  let tools: string[] = []
  const write = (text: string) => {
    if (!closed) response.write(text)
  }
  const keep = () => {
    if (writing !== '' || tools.length > 0) {
      said.push(coachSaid(writing, tools))
    }
    writing = ''
    tools = []
  }

  for (const beat of beats) {
    if (closed) break
    if ('pause' in beat) {
      // A keep-alive comment in the middle of a long silence, as the server writes one.
      if (beat.pause >= 1_000) {
        await sleep(beat.pause / 2)
        write(KEEP_ALIVE)
        await sleep(beat.pause / 2)
      } else {
        await sleep(beat.pause)
      }
    } else if ('write' in beat) {
      for (const piece of piecesOf(beat.write)) {
        if (closed) break
        writing += piece
        write(eventOf({ event: 'text', data: { text: piece } }, response))
        await sleep(beat.every)
      }
    } else if ('read' in beat) {
      tools.push(beat.read)
      write(eventOf({ event: 'tool', data: { label: beat.read } }, response))
      keep()
    } else {
      endTurn(
        one,
        athlete,
        beat.end,
        said,
        writing,
        response,
        planScene,
        inputs,
      )
      return
    }
  }
  // Stopped: the server notices the closed connection, then stores the stop.
  keep()
  setTimeout(() => {
    one.messages.push(...said)
    athlete.ended = { end: 'stopped', sentence: COACH_SAYS.stopped }
    coachState.running.delete(one.id)
  }, STOP_STORED_MS)
}

function endTurn(
  one: MockConversation,
  athlete: ShownMessage,
  close: TurnClose,
  said: ShownMessage[],
  writing: string,
  response: ServerResponse,
  planScene: PlanScene,
  inputs: Inputs,
): void {
  const last = coachSaid(writing)
  switch (close.how) {
    case 'done': {
      last.unsupported_numbers = close.unsupported
      // The drafts of the turn, on its last coach message, as the server stores them.
      last.drafts = (close.drafts ?? []).map((kind) => draftOf(kind, planScene))
      last.sessions_drafts = (close.sessions ?? []).map((kind) =>
        sessionsDraftOf(kind, planScene),
      )
      last.changes_drafts = (close.changes ?? [])
        .map((kind) => changesDraftOf(kind, planScene, inputs))
        .filter((draft) => draft !== undefined)
      one.messages.push(...said, last)
      athlete.ended = FINISHED
      addTokens(one.tokens, TURN_TOKENS)
      response.write(
        eventOf(
          {
            event: 'done',
            data: {
              message_id: last.id,
              unsupported_numbers: close.unsupported,
              tokens: { ...one.tokens },
            },
          },
          response,
        ),
      )
      break
    }
    case 'max_tokens':
      one.messages.push(...said, last)
      athlete.ended = { end: 'max_tokens', sentence: COACH_SAYS.maxTokens }
      addTokens(one.tokens, TURN_TOKENS)
      response.write(
        eventOf(
          {
            event: 'stopped',
            data: { reason: 'max_tokens', detail: COACH_SAYS.maxTokens },
          },
          response,
        ),
      )
      break
    case 'rate_limited':
      // A provider's failure stores nothing of the answer: the turn stays unfinished.
      response.write(
        eventOf(
          {
            event: 'error',
            data: {
              kind: 'rate_limited',
              detail: COACH_SAYS.rateLimited,
              retry_after_seconds: 45,
            },
          },
          response,
        ),
      )
      break
    case 'cut':
      // The host cut the stream: no last event, and the turn stays unfinished.
      break
  }
  coachState.running.delete(one.id)
  response.end()
}

/** A finished turn sent again: its stored text, then how it ended, asking nothing. */
function replayTurn(
  one: MockConversation,
  athlete: ShownMessage,
  response: ServerResponse,
): void {
  const at = one.messages.indexOf(athlete)
  const after = one.messages.slice(at + 1)
  const next = after.findIndex((message) => message.role === 'athlete')
  const replies = next < 0 ? after : after.slice(0, next)
  response.writeHead(200, STREAM_HEADERS)
  for (const reply of replies) {
    if (reply.text !== '') {
      response.write(
        eventOf({ event: 'text', data: { text: reply.text } }, response),
      )
    }
  }
  const ended = athlete.ended
  const last = replies.at(-1)
  if (ended?.end === 'end' && last !== undefined) {
    response.write(
      eventOf(
        {
          event: 'done',
          data: {
            message_id: last.id,
            unsupported_numbers: last.unsupported_numbers,
            tokens: { ...one.tokens },
          },
        },
        response,
      ),
    )
  } else if (ended !== null && ended !== undefined && ended.end !== 'end') {
    if (ended.end === 'refused') {
      response.write(
        eventOf(
          {
            event: 'error',
            data: {
              kind: 'refused',
              detail: COACH_SAYS.refused,
              retry_after_seconds: null,
            },
          },
          response,
        ),
      )
    } else {
      response.write(
        eventOf(
          {
            event: 'stopped',
            data: { reason: ended.end, detail: ended.sentence ?? '' },
          },
          response,
        ),
      )
    }
  }
  response.end()
}

/** A turn: what the athlete said, answered as a stream, or refused. */
function coachTurn(
  id: string,
  sent: unknown,
  scene: 'on' | 'off',
  response: ServerResponse,
  planScene: PlanScene,
  findWorkout: FindWorkout,
  inputs: Inputs,
): void {
  const one = foundConversation(id)
  if (one === undefined) {
    sendJson(response, 404, { detail: COACH_SAYS.noSuchConversation })
    return
  }
  const said = saidOf(sent)
  if (said === null) {
    sendJson(response, 422, {
      detail: [{ type: 'value_error', msg: 'Not a message' }],
    })
    return
  }
  if (scene === 'off') {
    sendJson(response, 409, { detail: COACH_SAYS.notConnected })
    return
  }
  if (coachState.running.has(one.id)) {
    sendJson(response, 409, { detail: COACH_SAYS.turnRunning })
    return
  }
  const stored = one.messages.find(
    (message) => message.client_id === said.client_id,
  )
  if (stored !== undefined) {
    if (stored.ended !== null) {
      replayTurn(one, stored, response)
    } else {
      // Unfinished: continued, and this time it finishes.
      void playTurn(one, stored, SHORT, response, planScene, inputs)
    }
    return
  }
  // Each workout as it stands now, stored with the message; one the stand-in
  // does not have refuses the message, and nothing is stored.
  const about = said.about.map(findWorkout)
  const found = about.filter((one) => one !== undefined)
  if (
    found.length < about.length ||
    (found.length > 0 && /\bgone\b/i.test(said.text))
  ) {
    sendJson(response, 404, { detail: COACH_SAYS.workoutGone })
    return
  }
  const scripted = scriptOf(said.text, planScene)
  const script = Array.isArray(scripted) ? pointedAt(scripted, found) : scripted
  if (script === 'refuse') {
    sendJson(response, 409, { detail: COACH_SAYS.turnRunning })
    return
  }
  if (script === 'ceiling' || coachState.turnsToday >= COACH_TURNS_PER_DAY) {
    // Refused by the day's ceiling: nothing is stored.
    response.writeHead(200, STREAM_HEADERS)
    setTimeout(() => {
      if (response.writableEnded || response.destroyed) return
      response.write(
        eventOf(
          {
            event: 'error',
            data: {
              kind: 'ceiling',
              detail: COACH_SAYS.ceiling,
              retry_after_seconds: null,
            },
          },
          response,
        ),
      )
      response.end()
    }, 600)
    return
  }
  // An unfinished last turn is closed first.
  const last = one.messages.findLast((message) => message.role === 'athlete')
  if (last !== undefined && last.ended === null) {
    last.ended = { end: 'closed', sentence: COACH_SAYS.closed }
  }
  if (!one.messages.some((message) => message.role === 'athlete')) {
    one.title = titleOf(said.text)
  }
  const athlete = athleteSaid(said.text, null, said.client_id, found)
  one.messages.push(athlete)
  coachState.turnsToday += 1
  void playTurn(one, athlete, script, response, planScene, inputs)
}

/**
 * How a turn finds the workouts its message points at: among the planned
 * sessions and the activities the page that sent it shows, as their pages
 * find them.
 */
function workoutFinder(referer: string | undefined): FindWorkout {
  return ({ kind, id }) => {
    if (kind === 'planned_session') {
      const found = plannedSession(
        id,
        planSceneOf(referer),
        publishSceneOf(referer),
      )
      if (found.status !== 200) return undefined
      const { day, title } = found.body as PlannedSessionDetail
      return { kind, id, day, title }
    }
    const done = activity(id, sceneOf(referer), sportSceneOf(referer))
    if (done === undefined) return undefined
    return { kind, id, day: done.day, title: done.name ?? 'Untitled' }
  }
}

const A_CONVERSATION = /^(GET|DELETE) \/api\/v1\/coach\/conversations\/([^/]+)$/
const A_TURN = /^POST \/api\/v1\/coach\/conversations\/([^/]+)\/messages$/

/** Answer a request of the coach's routes; false when it is none of them. */
function coach(
  method: string,
  url: URL,
  sent: unknown,
  referer: string | undefined,
  response: ServerResponse,
): boolean {
  const route = `${method} ${url.pathname}`
  if (!route.includes(' /api/v1/coach')) return false
  const scene = coachSceneOf(referer)
  // The plan scene of the page, for the coach's drafts.
  const planScene = planSceneOf(referer)
  const turn = A_TURN.exec(route)
  if (turn) {
    coachTurn(
      decodeURIComponent(turn[1] ?? ''),
      sent,
      scene,
      response,
      planScene,
      workoutFinder(referer),
      inputsOf(referer),
    )
    return true
  }
  const conversation = A_CONVERSATION.exec(route)
  if (conversation) {
    const one = foundConversation(decodeURIComponent(conversation[2] ?? ''))
    if (one === undefined) {
      sendJson(response, 404, { detail: COACH_SAYS.noSuchConversation })
    } else if (conversation[1] === 'GET') {
      sendJson(response, 200, detailOf(one, planScene))
    } else if (coachState.running.has(one.id)) {
      sendJson(response, 409, { detail: COACH_SAYS.turnRunning })
    } else {
      one.deleted = true
      sendJson(response, 204)
    }
    return true
  }
  switch (route) {
    case 'GET /api/v1/coach':
      sendJson(response, 200, coachStatus(scene))
      return true
    case 'GET /api/v1/coach/conversations':
      sendJson(response, 200, conversationsListed())
      return true
    case 'POST /api/v1/coach/conversations': {
      if (scene === 'off') {
        sendJson(response, 409, { detail: COACH_SAYS.notConnected })
        return true
      }
      const one: MockConversation = {
        id: coachId(),
        title: '',
        started_at: new Date().toISOString(),
        tokens: noTokens(),
        messages: [],
        deleted: false,
      }
      coachState.conversations.push(one)
      sendJson(response, 200, detailOf(one, planScene))
      return true
    }
    default:
      return false
  }
}

// --- the weekly report on Planning (stage 4 step 7) -------------------------------------------

/**
 * Scenes of the weekly report above Generate. Open Planning with one in the
 * address, `/planning?report=made`; it goes with any plan scene, and with a
 * readiness scene (`&readiness=red`).
 *
 *   (none)           generates: the report of the week before the one Generate
 *                    makes, above its target, a template advancing and an FTP
 *                    proposal standing; Generate reads "Generate from the report"
 *   made             the week after it was generated from this report; the
 *                    plan's Made from says what the rules changed
 *   begun            the week after it is planned and has begun
 *   passed           the week after it is under way and was never generated
 *   no-methodology   no report: no methodology chosen
 *   not-generated    no report: the week to judge was not generated
 *   not-written      no report yet: "Write it now" writes one, which generates
 *   changing         the report changes at the press: the run stores a newer
 *                    one, and Generate waits for a second press
 *   paces            as `generates`, with the run's threshold pace and the
 *                    swim's CSS proposals standing after the FTP's
 *
 * A Generate sent the report shown makes its week from it: the scene's read
 * says "made" afterwards. Each scene keeps its report while this server runs.
 * Every value is invented.
 */
const REPORT_SCENES = [
  'generates',
  'made',
  'begun',
  'passed',
  'no-methodology',
  'not-generated',
  'not-written',
  'changing',
  'paces',
] as const
type ReportScene = (typeof REPORT_SCENES)[number]

function reportSceneOf(referer: string | undefined): ReportScene {
  if (referer === undefined) return 'generates'
  let asked: string | null = null
  try {
    asked = new URL(referer).searchParams.get('report')
  } catch {
    // Not an address: the default scene.
  }
  return REPORT_SCENES.find((one) => one === asked) ?? 'generates'
}

/** The server's sentences, copied from `app/api/adaptation.py` and `app/planner/store.py`. */
const PLANNING_NOTHING_SENTENCES: Record<PlanningNothingCase, string> = {
  no_methodology: 'No methodology is chosen, so there is no report to write.',
  not_generated:
    'The week to judge was not generated, so there is no report to write.',
  not_written:
    'The week to judge was generated, and its report is not written yet.',
}
const PLANNING_NEXT_SENTENCES: Record<PlanningNextCase, string> = {
  generates: 'Generate makes the week after it now, and follows this report.',
  made: 'The week after it was generated from this report.',
  begun:
    'The week after it is planned and has begun, so this report changes nothing in it.',
  passed:
    'The week after it is under way and was never generated, so this report changes nothing in it.',
}
const NO_REPORT = {
  status: 404,
  body: { detail: 'There is no adaptation report for that week' },
}
const NOT_THE_REPORT = {
  status: 409,
  body: {
    detail:
      'That report is not the newest for the week Generate makes. Look at it again first.',
  },
}
/** The sentences of a run with nothing to write, without their full stop, as the server sends them. */
const NOTHING_TO_WRITE: Partial<
  Record<ReportScene, { status: number; body: { detail: string } }>
> = {
  'no-methodology': {
    status: 409,
    body: {
      detail: 'No methodology is chosen, so there is no report to write',
    },
  },
  'not-generated': {
    status: 409,
    body: {
      detail:
        'The week to judge was not generated, so there is no report to write',
    },
  },
}

/** The rules' sentences, copied from `app/adaptation/weekly.py`. */
const RAISE_HELD =
  'The week before was above 115% of its target, so a build week right after it aims at the load already done, with no raise for that one week.'
const ADVANCES =
  'Enough sessions at this level count, so the level goes up by one.'
const HOLDS = 'The level stays the same until enough sessions count.'
const WHAT_COUNTS =
  'A session counts when it was done as planned or exceeded, unless most of its work was below target, it went over its heart rate ceiling or you rated its effort 9 or 10.'

/** A made-up id of the report part, numbered. */
const reportId = (serial: number) =>
  `0192b0c4-7a30-7000-8000-${String(serial).padStart(12, '0')}`
const reportSessionId = (serial: number) =>
  `0192b0c4-7a10-7000-8000-${String(serial).padStart(12, '0')}`
const reportActivityId = (serial: number) =>
  `0192b0c4-7a20-7000-8000-${String(serial).padStart(12, '0')}`

/** The proposals of the run and the swim that stand, copied from `app/api/adaptation.py`. */
const PACE_PROPOSALS: AdaptationReport['changes'] = [
  {
    part: 'run_proposal',
    rule: 'pace_proposal_stands',
    sentence:
      'A threshold pace proposal stands, from your best run efforts. Only you confirm a threshold.',
    value: 271,
    in_force: 280,
  },
  {
    part: 'swim_proposal',
    rule: 'css_proposal_stands',
    sentence:
      'A CSS proposal stands, from your fastest 400 m and 200 m laps. Only you confirm a threshold.',
    value: 96.5,
    in_force: 101,
  },
]

/**
 * An invented report of the week from `monday`, written at `madeAt`; `later`
 * is the same week once the missed session's ride has come in, as a report
 * written again after a late sync; with `paces` the run's and the swim's
 * proposals stand too.
 */
function inventedReport(
  monday: string,
  serial: number,
  madeAt: string,
  later = false,
  paces = false,
): AdaptationReport {
  const doneLoad = later ? 490 : 450
  // The week's days up to today: in a scene that judges the week under way,
  // what was planned and done lies on its days from Monday to today, so that
  // nothing trained is after today (the server judges a week once it is
  // over; a scene shows its state on any day).
  const last = Math.min(6, (startOf(dayBefore(0)) - startOf(monday)) / DAY_MS)
  const on = (offset: number) => daysAfter(monday, Math.min(offset, last))
  // The long ride done the day after it was planned, when a day before
  // today is left for it; on a Monday, on its own day.
  const longPlanned = daysAfter(monday, Math.max(0, Math.min(5, last - 1)))
  const longDone = on(6)
  // A session with no activity is called missed only once today is later
  // than the day after its day; before that it has no class (the matching,
  // 13.1).
  const unpaired = (day: string) =>
    dayBefore(0) > daysAfter(day, 1) ? ('missed' as const) : null
  return {
    id: reportId(serial),
    made_at: madeAt,
    methodology_id: 'polarized_80_20',
    methodology_hash: '3f'.repeat(32),
    week_start: monday,
    week_end: daysAfter(monday, 6),
    next_week: daysAfter(monday, 7),
    load: {
      target: 380,
      done: doneLoad,
      ratio: doneLoad / 380,
      verdict: 'above',
      unjudged: null,
    },
    sessions: [
      {
        id: reportSessionId(1),
        day: on(1),
        start: '06:30',
        sport: 'bike',
        title: 'Short intervals',
        template_id: 'bike_short_intervals',
        key: true,
        seconds: 3600,
        load: 70,
        kind: 'done_as_planned',
        done: {
          id: reportActivityId(1),
          day: on(1),
          seconds: 3660,
          load: 72,
          time_ratio: 3660 / 3600,
          load_ratio: 72 / 70,
          adjacent: false,
        },
      },
      {
        id: reportSessionId(2),
        day: on(3),
        start: '06:30',
        sport: 'bike',
        title: 'Long intervals',
        template_id: 'bike_long_intervals',
        key: true,
        seconds: 4500,
        load: 85,
        kind: 'partial',
        done: {
          id: reportActivityId(2),
          day: on(3),
          seconds: 2700,
          load: 50,
          time_ratio: 0.6,
          load_ratio: 50 / 85,
          adjacent: false,
        },
      },
      {
        id: reportSessionId(3),
        day: longPlanned,
        start: '09:00',
        sport: 'bike',
        title: 'Endurance ride outdoors',
        template_id: 'bike_endurance_outdoor',
        key: false,
        seconds: 10800,
        load: 135,
        kind: 'exceeded',
        done: {
          id: reportActivityId(3),
          day: longDone,
          seconds: 16200,
          load: 216,
          time_ratio: 1.5,
          load_ratio: 1.6,
          adjacent: longDone !== longPlanned,
        },
      },
      later
        ? {
            id: reportSessionId(4),
            day: on(6),
            start: '17:00',
            sport: 'bike',
            title: 'Endurance ride indoors',
            template_id: 'bike_endurance_trainer',
            key: false,
            seconds: 2700,
            load: 40,
            kind: 'done_as_planned',
            done: {
              id: reportActivityId(4),
              day: on(6),
              seconds: 2760,
              load: 40,
              time_ratio: 2760 / 2700,
              load_ratio: 1,
              adjacent: false,
            },
          }
        : {
            id: reportSessionId(4),
            day: on(6),
            start: '17:00',
            sport: 'bike',
            title: 'Endurance ride indoors',
            template_id: 'bike_endurance_trainer',
            key: false,
            seconds: 2700,
            load: 40,
            kind: unpaired(on(6)),
            done: null,
          },
    ],
    unplanned: [
      {
        id: reportActivityId(6),
        day: on(4),
        sport: 'bike',
        seconds: 4200,
        load: 60,
      },
    ],
    changes: [
      {
        part: 'basis',
        rule: 'raise_held',
        sentence: RAISE_HELD,
        reference_load: doneLoad,
        reference_monday: monday,
        raise_held: true,
      },
      {
        part: 'template',
        rule: 'holds',
        sentence: HOLDS,
        template_id: 'bike_long_intervals',
        name: 'Long intervals',
        level: 0,
        after: 0,
        counted: 0,
        needed: 2,
        run: [
          {
            id: reportSessionId(98),
            day: daysAfter(monday, -4),
            outcome: 'rated_hard',
          },
          {
            id: reportSessionId(2),
            day: on(3),
            outcome: 'partial',
          },
        ],
      },
      {
        part: 'template',
        rule: 'advances',
        sentence: ADVANCES,
        template_id: 'bike_short_intervals',
        name: 'Short intervals',
        level: 1,
        after: 2,
        counted: 2,
        needed: 2,
        run: [
          {
            id: reportSessionId(99),
            day: daysAfter(monday, -6),
            outcome: 'done',
          },
          {
            id: reportSessionId(1),
            day: on(1),
            outcome: 'done',
          },
        ],
      },
      {
        part: 'proposal',
        rule: 'proposal_stands',
        sentence:
          'An FTP proposal stands, from your best twenty minutes. Only you confirm a threshold.',
        value: 262,
        in_force: 250,
      },
      ...(paces ? PACE_PROPOSALS : []),
    ],
    what_counts: WHAT_COUNTS,
    levels: { bike_short_intervals: 2 },
  }
}

/** What the rules changed in a plan made from a report, as Made from holds it. */
const RULES_CHANGED: MadeFromAdaptation['changes'] = [
  { part: 'basis', rule: 'raise_held', sentence: RAISE_HELD },
  {
    part: 'template',
    rule: 'advances',
    sentence: ADVANCES,
    template_id: 'bike_short_intervals',
    name: 'Short intervals',
    level: 1,
    after: 2,
  },
]

interface ReportState {
  /** The week's newest report; null while none is written. */
  report: AdaptationReport | null
  /** The week after it was generated from that report. */
  made: boolean
  /** The changing scene's newer report, which its first run stores. */
  newer: AdaptationReport | null
}

const reportStates = new Map<ReportScene, ReportState>()

/** The Monday of the week the report of a scene judges: the week before its next week. */
function judgedMonday(scene: ReportScene): string {
  // The week after the report's is the one Generate makes, except where it
  // is the week under way, as in `begun` and `passed`.
  const thisMonday = mondayOf(dayBefore(0))
  return scene === 'begun' || scene === 'passed'
    ? daysAfter(thisMonday, -7)
    : thisMonday
}

/**
 * Written on the Sunday night after the week judged, as the job does, or
 * early today when that night is still to come.
 */
function writtenAt(monday: string): string {
  const night = daysAfter(monday, 7)
  const today = dayBefore(0)
  return `${night < today ? night : today}T00:27:00Z`
}

function reportStateOf(scene: ReportScene): ReportState {
  let found = reportStates.get(scene)
  if (found === undefined) {
    const monday = judgedMonday(scene)
    const withNone =
      scene === 'no-methodology' ||
      scene === 'not-generated' ||
      scene === 'not-written'
    found = {
      report: withNone
        ? null
        : inventedReport(
            monday,
            1,
            writtenAt(monday),
            false,
            scene === 'paces',
          ),
      made: scene === 'made',
      newer:
        scene === 'changing'
          ? inventedReport(monday, 2, `${dayBefore(0)}T09:37:00Z`, true)
          : null,
    }
    reportStates.set(scene, found)
  }
  return found
}

/** What the report's next week is to Generate now, in a scene. */
function nextCaseOf(scene: ReportScene, state: ReportState): PlanningNextCase {
  if (state.made) return 'made'
  if (scene === 'begun' || scene === 'passed') return scene
  return 'generates'
}

/** `GET /adaptation/planning` in a scene. */
function adaptationPlanning(
  scene: ReportScene,
  planScene: PlanScene,
  inputs: Inputs,
  history: History,
  readinessScene: ReadinessScene,
): { status: number; body: unknown } {
  if (!planHasAthlete(planScene, inputs, history)) return NO_ATHLETE
  const state = reportStateOf(scene)
  const nothingCase: PlanningNothingCase | null =
    state.report !== null
      ? null
      : scene === 'no-methodology'
        ? 'no_methodology'
        : scene === 'not-generated'
          ? 'not_generated'
          : 'not_written'
  const nextCase = state.report === null ? null : nextCaseOf(scene, state)
  const body: AdaptationPlanning = {
    today: dayBefore(0),
    report: state.report,
    nothing:
      nothingCase === null
        ? null
        : {
            case: nothingCase,
            sentence: PLANNING_NOTHING_SENTENCES[nothingCase],
          },
    next:
      nextCase === null
        ? null
        : { case: nextCase, sentence: PLANNING_NEXT_SENTENCES[nextCase] },
    readiness: readinessOf(readinessScene),
  }
  return { status: 200, body }
}

/** `GET /adaptation/report`: the scene's newest report, or none. */
function adaptationReport(
  scene: ReportScene,
  planScene: PlanScene,
  inputs: Inputs,
  history: History,
): { status: number; body: unknown } {
  if (!planHasAthlete(planScene, inputs, history)) return NO_REPORT
  const { report } = reportStateOf(scene)
  return report === null ? NO_REPORT : { status: 200, body: report }
}

/** `POST /adaptation/run`: the week's newest report, and whether this run stored it. */
function adaptationRun(
  scene: ReportScene,
  planScene: PlanScene,
  inputs: Inputs,
  history: History,
): { status: number; body: unknown } {
  if (!planHasAthlete(planScene, inputs, history)) return NO_ATHLETE
  const refused = NOTHING_TO_WRITE[scene]
  if (refused !== undefined) return refused
  const state = reportStateOf(scene)
  let stored = false
  if (state.report === null) {
    const monday = judgedMonday(scene)
    state.report = inventedReport(monday, 1, `${dayBefore(0)}T09:37:00Z`)
    stored = true
  } else if (state.newer !== null) {
    state.report = state.newer
    state.newer = null
    stored = true
  }
  const body: AdaptationRun = { stored, report: state.report }
  return { status: 200, body }
}

/**
 * The report part of a Generate: a report sent that is not the scene's newest
 * is refused with the server's sentence; null lets Generate go on.
 */
function reportRefusal(
  sent: unknown,
  scene: ReportScene,
): { status: number; body: unknown } | null {
  const report = (sent as Partial<GenerateSent> | null)?.report ?? null
  if (report === null) return null
  return reportStateOf(scene).report?.id === report ? null : NOT_THE_REPORT
}

/**
 * After a Generate the scene's plan says what the rules changed, and the
 * report it was sent, when one; the report's week is then made from it.
 */
function afterGenerate(
  sent: unknown,
  scene: ReportScene,
  planScene: PlanScene,
) {
  const plan = planStateOf(planScene).plan
  if (plan === null) return
  const report = (sent as Partial<GenerateSent> | null)?.report ?? null
  const state = reportStateOf(scene)
  const confirmed = report === null ? null : state.report
  if (confirmed !== null) state.made = true
  plan.made_from = {
    ...plan.made_from,
    adaptation: {
      report:
        confirmed === null
          ? null
          : {
              id: confirmed.id,
              week_start: confirmed.week_start,
              made_at: confirmed.made_at,
            },
      changes: RULES_CHANGED,
    },
  }
}

/**
 * The plan as a scene of the report shows it: in `made` the newest plan was
 * generated from the report, and its Made from says so until a Generate
 * stores another.
 */
function withReportMade(plan: Plan, scene: ReportScene): Plan {
  if (scene !== 'made' || plan.plan === null) return plan
  if (plan.plan.made_from.adaptation !== null) return plan
  const { report } = reportStateOf(scene)
  return {
    ...plan,
    plan: {
      ...plan.plan,
      made_from: {
        ...plan.plan.made_from,
        adaptation: {
          report:
            report === null
              ? null
              : {
                  id: report.id,
                  week_start: report.week_start,
                  made_at: report.made_at,
                },
          changes: RULES_CHANGED,
        },
      },
    },
  }
}

/**
 * Scenes of the connection to Intervals.icu, so that each state of the API key
 * can be looked at. Open Settings with one in the address, `/settings?connection=none`;
 * it is read like `rides=` and goes with any of the other scenes.
 *
 *   (none)     the key set on the server is in use, and one can be saved
 *   none       no key, and one can be saved: `&history=first` too shows an
 *              account that has just been made
 *   no-store   no key, and the server cannot store one
 *
 * A key saved stays saved in its scene while this server runs, until it is
 * removed. The key typed is not kept. `refuse`, typed as the key, is refused.
 */
const KEY_SCENES = ['server', 'none', 'no-store'] as const
type KeyScene = (typeof KEY_SCENES)[number]

function keySceneOf(referer: string | undefined): KeyScene {
  if (referer === undefined) return 'server'
  let asked: string | null = null
  try {
    asked = new URL(referer).searchParams.get('connection')
  } catch {
    // Not an address: the default scene.
  }
  return KEY_SCENES.find((one) => one === asked) ?? 'server'
}

/** When the key of each scene was saved, for those that have one. */
const keysSavedAt = new Map<KeyScene, string>()

function connection(scene: KeyScene): IntervalsConnection {
  const savedAt = keysSavedAt.get(scene) ?? null
  const source =
    savedAt !== null ? 'typed' : scene === 'server' ? 'server' : null
  return {
    connected: source !== null,
    source,
    set_at: savedAt,
    can_store: scene !== 'no-store',
  }
}

/** Save a key, or refuse it as the server does. */
function keepKey(
  sent: unknown,
  scene: KeyScene,
): { status: number; body: unknown } {
  const refuse = (status: number, detail: string) => ({
    status,
    body: { detail },
  })
  const key = (sent as { api_key?: unknown } | null | undefined)?.api_key
  if (typeof key !== 'string' || key === '') {
    return refuse(422, 'The API key is empty or too long.')
  }
  if (scene === 'no-store') {
    return refuse(
      409,
      'This server cannot store keys: CREDENTIALS_KEY is not set.',
    )
  }
  if (key === 'refuse') {
    return refuse(
      409,
      'Intervals.icu did not accept this API key. Nothing was stored.',
    )
  }
  keysSavedAt.set(scene, new Date().toISOString())
  return { status: 200, body: connection(scene) }
}

/**
 * Scenes of the Files section. Open Settings with one in the address,
 * `/settings?files=slow`; it is read like `rides=` and goes with any of the
 * other scenes. The file itself is never looked at. Adding one also brings
 * back the uploads that were removed.
 *
 *   (none)    every file is the Calendar's uploaded run: added and counted
 *   slow      the same after 3 seconds a file, with numbers left for the next
 *             sync: choose several to see them wait
 *   refused   the server's sentence for what is not a FIT file; on the page of
 *             an upload or of a workout from Garmin, a removal refused while a
 *             sync runs
 *   aside     added and not counted: the watch's copy of a ride recorded twice,
 *             which is an upload from then on
 *
 * The workouts from Garmin need no scene: two stand on the Calendar on the
 * Thursday before the uploads' Friday, 18 days before this week's Monday, a run
 * with a load and an evening ride with none (`/calendar?day=<that Thursday>`).
 * One that is hidden stays so until the stand-in restarts.
 */
const FILES_SCENES = ['added', 'slow', 'refused', 'aside'] as const
type FilesScene = (typeof FILES_SCENES)[number]
const FILES_ROUTE = 'POST /api/v1/activities/files'
const SLOW_FILE_MS = 3_000

function filesSceneOf(referer: string | undefined): FilesScene {
  if (referer === undefined) return 'added'
  let asked: string | null = null
  try {
    asked = new URL(referer).searchParams.get('files')
  } catch {
    // Not an address: the default scene.
  }
  return FILES_SCENES.find((one) => one === asked) ?? 'added'
}

function addFile(scene: FilesScene): { status: number; body: unknown } {
  if (scene === 'refused') {
    return { status: 422, body: { detail: 'This is not a FIT file' } }
  }
  removedUploads.clear()
  if (scene === 'aside') watchCopy = WATCH_COPY_UPLOADED
  const which = scene === 'aside' ? watchCopy : UPLOADED
  for (let ago = 0; ago < DAYS; ago += 1) {
    const day = dayBefore(ago)
    const found = doneOn(day).find((done) => done.one === which)
    if (found === undefined) continue
    const body: FileStored = {
      activities: [
        {
          id: found.card.id,
          day,
          type: which.type,
          created: true,
          counts: scene !== 'aside',
        },
      ],
      numbers_pending: scene === 'slow' ? 2 : 0,
    }
    return { status: 200, body }
  }
  return NO_SUCH_ACTIVITY
}

/** The calls that take a while on the real server take a moment here. */
const SLOW = new Set([
  'POST /api/v1/sync/run',
  'POST /api/v1/sync/backfill',
  'POST /api/v1/sync/streams',
  'PUT /api/v1/intervals/key',
  'GET /api/v1/athlete/thresholds/intervals',
  'POST /api/v1/plan/generate',
  'POST /api/v1/adaptation/run',
  'POST /api/v1/publish/run',
  'POST /api/v1/publish/check',
  FILES_ROUTE,
])
const SLOW_MS = 900

/**
 * How the server itself fares, chosen with `server=` in the address of any
 * page, as in `/settings?server=slow`:
 *
 *   slow      every read takes 8 seconds: a page loads, and after 4 of them
 *             says that the server is waking up
 *   failing   every read but who is logged in fails: the page is there, and
 *             each part of it says so and offers to try again
 *   away      who is logged in cannot be read either
 *
 * Without one it answers at once. It reads the address of the page that asks,
 * so a link to another screen ends it.
 */
const SERVER_SCENES = ['slow', 'failing', 'away'] as const
const SLOW_SERVER_MS = 8_000

function serverSceneOf(
  referer: string | undefined,
): (typeof SERVER_SCENES)[number] | undefined {
  if (referer === undefined) return undefined
  let asked: string | null = null
  try {
    asked = new URL(referer).searchParams.get('server')
  } catch {
    // Not an address: a server that answers.
  }
  return SERVER_SCENES.find((one) => one === asked)
}

/** The one password the stand-in refuses. */
const WRONG_PASSWORD = 'wrong'

const SPORTS = Object.keys(SHARE) as SeriesName[]

/** The name a login without one opens, as the server's own default. */
const OWNER = 'owner'

/** Whose account is open: the name last logged in with. Any name will do here. */
let accountName = OWNER

/** The language the account chose, null while it never did. */
let accountLanguage: AccountLanguage['language'] = null

function chooseLanguage(sent: unknown): { status: number; body?: unknown } {
  const said = (sent as { language?: unknown } | null | undefined)?.language
  if (said !== 'en' && said !== 'pt' && said !== 'es') return { status: 422 }
  accountLanguage = said
  return { status: 200, body: { language: accountLanguage } }
}

function nameIn(sent: unknown): string {
  const name = (sent as { name?: unknown } | null | undefined)?.name
  return typeof name === 'string' ? name : OWNER
}

/** What the stand-in answers to one request; undefined leaves it to Vite. */
function answer(
  method: string,
  url: URL,
  sent: unknown,
  scene: Scene,
  history: History,
  inputs: Inputs,
  methodology: MethodologyScene,
  planScene: PlanScene,
  publishScene: PublishScene,
  sportScene: SportScene,
  readinessScene: ReadinessScene,
  reportScene: ReportScene,
  adaptScene: AdaptScene,
  runScene: RunScene,
  swimScene: SwimScene,
  keyScene: KeyScene,
  garminScene: GarminScene,
  filesScene: FilesScene,
  recordingScene: RecordingScene,
  routeScene: RouteScene,
  steadyScene: SteadyScene | null,
  checkInScene: CheckInScene,
  conditionsScene: ConditionsScene,
  logIsEmpty: boolean,
  benchmarkScene: BenchmarkScene,
): { status: number; body?: unknown } | undefined {
  const route = `${method} ${url.pathname}`
  if (route === 'GET /health') return { status: 200, body: { status: 'ok' } }
  if (!url.pathname.startsWith('/api/')) return undefined
  const { hot_from_c, altitude_from_m } = profile(inputs, sportScene, history)
  const numbers = logIsEmpty ? NO_NUMBERS : { hot_from_c, altitude_from_m }
  const marked = () => (logIsEmpty ? [] : markedLog(numbers))
  const asked = AN_ACTIVITY.exec(route)
  if (asked) {
    const found = activity(
      activityIdOf(asked[1] ?? ''),
      scene,
      sportScene,
      weightingSet(inputs, sportScene, history),
      planScene,
      recordingScene,
    )
    return found
      ? {
          status: 200,
          body: withConditions(
            found,
            conditionsScene,
            checkInScene,
            planScene,
            numbers,
          ),
        }
      : NO_SUCH_ACTIVITY
  }
  const conditioned = A_CONDITIONS.exec(route)
  if (conditioned) {
    return sayConditions(
      activity(
        activityIdOf(conditioned[1] ?? ''),
        scene,
        sportScene,
        weightingSet(inputs, sportScene, history),
        planScene,
      ),
      sent,
      conditionsScene,
      checkInScene,
      planScene,
      numbers,
    )
  }
  const wentHow = A_CHECK_IN.exec(route)
  if (wentHow) {
    return checkIn(
      method,
      activity(
        activityIdOf(wentHow[1] ?? ''),
        scene,
        sportScene,
        weightingSet(inputs, sportScene, history),
        planScene,
      ),
      sent,
      checkInScene,
      planScene,
    )
  }
  const recorded = A_RECORDING.exec(route)
  if (recorded) {
    const found = recording(
      activityIdOf(recorded[1] ?? ''),
      scene,
      sportScene,
      weightingSet(inputs, sportScene, history),
      recordingScene,
      planScene,
    )
    return found ? { status: 200, body: found } : NO_SUCH_ACTIVITY
  }
  const routed = A_ROUTE.exec(route)
  if (routed) {
    const id = activityIdOf(routed[1] ?? '')
    const weighted = weightingSet(inputs, sportScene, history)
    const found = activity(
      id,
      scene,
      sportScene,
      weighted,
      planScene,
      recordingScene,
    )
    const read = recording(
      id,
      scene,
      sportScene,
      weighted,
      recordingScene,
      planScene,
    )
    if (!found || !read) return NO_SUCH_ACTIVITY
    if (routeScene === 'away') return UNREACHABLE
    return { status: 200, body: routeOf(found, read, routeScene) }
  }
  const steady = A_STEADY_WORK.exec(route)
  if (steady) {
    const found = activity(
      activityIdOf(steady[1] ?? ''),
      scene,
      sportScene,
      weightingSet(inputs, sportScene, history),
      planScene,
      recordingScene,
    )
    return found
      ? { status: 200, body: steadyWork(found, steadyScene, recordingScene) }
      : NO_SUCH_ACTIVITY
  }
  const aSession = A_PLANNED_SESSION.exec(route)
  if (aSession) {
    return withOutside(
      plannedSession(
        decodeURIComponent(aSession[1] ?? ''),
        planScene,
        publishScene,
        sportScene,
        weightingSet(inputs, sportScene, history),
        scene,
      ),
      planScene,
      publishScene,
    )
  }
  const answered = A_PUBLISH_OUTSIDE.exec(route)
  if (answered) {
    return answerOutside(
      decodeURIComponent(answered[1] ?? ''),
      sent,
      planScene,
      publishScene,
    )
  }
  const usedDraft = A_SESSIONS_DRAFT_USE.exec(route)
  if (usedDraft) {
    return answerSessionsDraftUse(
      decodeURIComponent(usedDraft[1] ?? ''),
      decodeURIComponent(usedDraft[2] ?? ''),
      planScene,
      methodology,
      inputs,
      history,
    )
  }
  const changedDraft = A_CHANGES_DRAFT_USE.exec(route)
  if (changedDraft) {
    return answerChangesDraftUse(
      decodeURIComponent(changedDraft[1] ?? ''),
      decodeURIComponent(changedDraft[2] ?? ''),
      planScene,
      methodology,
      inputs,
      history,
    )
  }
  const fromDraft = A_DRAFT_GENERATE.exec(route)
  if (fromDraft) {
    return generateFromDraft(
      decodeURIComponent(fromDraft[1] ?? ''),
      decodeURIComponent(fromDraft[2] ?? ''),
      sent,
      planScene,
      methodology,
      inputs,
      history,
    )
  }
  const chosen = A_CHOICE.exec(route)
  if (chosen) {
    return choose(chosen[1] ?? '', sent, scene, (found) =>
      withConditions(found, conditionsScene, checkInScene, planScene, numbers),
    )
  }
  const removal = A_REMOVAL.exec(route)
  if (removal) return removeUpload(removal[1] ?? '', filesScene)
  const raceAsked = A_RACE_DAY.exec(route)
  if (raceAsked) return raceDay(decodeURIComponent(raceAsked[1] ?? ''))
  const changed = A_GOAL.exec(route)
  if (changed) {
    return changeGoal(changed[1] ?? '', sent, inputs, sportScene, history)
  }
  const aMethodology = A_METHODOLOGY.exec(route)
  if (aMethodology) {
    return methodologyDetail(decodeURIComponent(aMethodology[1] ?? ''))
  }
  const singleDay = AN_OVERRIDE.exec(route)
  if (singleDay) {
    return changeOverride(
      singleDay[1] ?? '',
      decodeURIComponent(singleDay[2] ?? ''),
      sent,
      inputs,
      history,
    )
  }
  switch (route) {
    case 'GET /api/v1/auth/me':
      return {
        status: 200,
        body: {
          authenticated: true,
          name: accountName,
        } satisfies SessionStatus,
      }
    case 'POST /api/v1/auth/login':
      if (
        (sent as { password?: unknown } | null | undefined)?.password ===
        WRONG_PASSWORD
      ) {
        return { status: 401, body: { detail: 'Wrong password' } }
      }
      accountName = nameIn(sent)
      return { status: 204 }
    case 'POST /api/v1/auth/logout':
      return { status: 204 }
    case 'GET /api/v1/intervals/connection':
      return { status: 200, body: connection(keyScene) }
    case 'PUT /api/v1/intervals/key':
      return keepKey(sent, keyScene)
    case 'DELETE /api/v1/intervals/key':
      keysSavedAt.delete(keyScene)
      return { status: 200, body: connection(keyScene) }
    case 'GET /api/v1/stats/load': {
      const sport = (url.searchParams.get('sport') ?? 'all') as SeriesName
      return SPORTS.includes(sport)
        ? { status: 200, body: loadSeries(sport) }
        : { status: 422, body: { detail: 'Unknown sport' } }
    }
    case 'GET /api/v1/calendar': {
      const from = url.searchParams.get('from') ?? ''
      const to = url.searchParams.get('to') ?? ''
      return A_DAY.test(from) && A_DAY.test(to) && from <= to
        ? {
            status: 200,
            body: withOutside(
              calendar(
                from,
                to,
                planScene,
                sportScene,
                weightingSet(inputs, sportScene, history),
                scene,
                readinessScene,
                inputs,
              ),
              planScene,
              publishScene,
            ),
          }
        : { status: 422, body: { detail: 'The period is not one' } }
    }
    case 'GET /api/v1/sync/status':
      return {
        status: 200,
        body: syncStatus(history, connection(keyScene).connected, garminScene),
      }
    case FILES_ROUTE:
      return addFile(filesScene)
    case 'POST /api/v1/sync/run':
      return syncRun(history)
    case 'POST /api/v1/sync/backfill': {
      // None accepted unless the address says how many, as a whole number.
      const confirm = Number(url.searchParams.get('confirm_deletions') ?? 0)
      return syncBackfill(history, Number.isInteger(confirm) ? confirm : 0)
    }
    case 'POST /api/v1/sync/streams':
      return syncStreams(history)
    case 'GET /api/v1/stats/volume': {
      const weeks = Number(url.searchParams.get('weeks') ?? 12)
      return Number.isInteger(weeks) && weeks >= 1 && weeks <= 52
        ? { status: 200, body: volume(weeks, marked()) }
        : { status: 422, body: { detail: 'Not a number of weeks' } }
    }
    case 'GET /api/v1/stats/compliance': {
      const weeks = Number(url.searchParams.get('weeks') ?? 12)
      return Number.isInteger(weeks) && weeks >= 1 && weeks <= 52
        ? { status: 200, body: compliance(weeks, marked()) }
        : { status: 422, body: { detail: 'Not a number of weeks' } }
    }
    case 'GET /api/v1/stats/benchmarks':
      return { status: 200, body: benchmarkPoints(benchmarkScene) }
    case 'GET /api/v1/stats/distribution': {
      const weeks = Number(url.searchParams.get('weeks') ?? 12)
      return Number.isInteger(weeks) && weeks >= 1 && weeks <= 52
        ? { status: 200, body: distribution(weeks, marked()) }
        : { status: 422, body: { detail: 'Not a number of weeks' } }
    }
    case 'GET /api/v1/stats/wellness': {
      const days = Number(url.searchParams.get('days') ?? 90)
      return Number.isInteger(days) && days >= 1 && days <= 366
        ? { status: 200, body: wellnessTrend(days, marked()) }
        : { status: 422, body: { detail: 'Not a number of days' } }
    }
    case 'GET /api/v1/stats/conditions': {
      const weeks = Number(url.searchParams.get('weeks') ?? 12)
      return Number.isInteger(weeks) && weeks >= 1 && weeks <= 52
        ? { status: 200, body: conditionsLog(weeks, marked(), numbers) }
        : { status: 422, body: { detail: 'Not a number of weeks' } }
    }
    case 'GET /api/v1/stats/power-curve':
      return { status: 200, body: powerCurve(scene) }
    case 'GET /api/v1/stats/pace-curve':
      return { status: 200, body: paceCurve(runScene) }
    case 'GET /api/v1/stats/data-check':
      return {
        status: 200,
        body: dataCheck(scene, weightingSet(inputs, sportScene, history)),
      }
    case 'GET /api/v1/stats/data-check/power-curve':
      return { status: 200, body: powerCurveCheck() }
    case 'GET /api/v1/athlete':
      return { status: 200, body: profile(inputs, sportScene, history) }
    case 'PUT /api/v1/athlete':
      return saveProfile(sent, inputs, sportScene, history)
    case 'GET /api/v1/athlete/thresholds':
      return {
        status: 200,
        body: thresholdsBefore(scene, sportScene, history),
      }
    case 'POST /api/v1/athlete/thresholds':
      return confirmThreshold(sent, scene, sportScene, runScene, swimScene)
    case 'POST /api/v1/athlete/thresholds/css-from-test':
      return cssFromTest(sent)
    case 'GET /api/v1/athlete/threshold-proposals':
      return {
        status: 200,
        body: thresholdProposals(scene, sportScene, runScene, swimScene),
      }
    case 'GET /api/v1/benchmarks/series':
      return { status: 200, body: benchmarkSeries(benchmarkScene, scene) }
    case 'POST /api/v1/benchmarks/series':
      return startSeries(benchmarkScene, scene)
    case 'POST /api/v1/benchmarks/series/end':
      return endSeries(benchmarkScene, scene)
    case 'GET /api/v1/athlete/thresholds/intervals':
      return { status: 200, body: thresholdsAtIntervals }
    case 'GET /api/v1/goals':
      return { status: 200, body: goals(inputs, sportScene, history) }
    case 'POST /api/v1/goals':
      return setGoal(sent, inputs, sportScene, history)
    case 'GET /api/v1/availability':
      return { status: 200, body: availability(inputs, history) }
    case 'PUT /api/v1/availability':
      return saveWeek(sent, inputs, history)
    case 'GET /api/v1/availability/overrides':
      return { status: 200, body: overrides(inputs, history) }
    case 'GET /api/v1/preferences':
      return {
        status: 200,
        body: preferences(inputs, sportScene, history, planScene),
      }
    case 'PUT /api/v1/preferences':
      return savePreferences(sent, inputs, sportScene, history, planScene)
    case 'GET /api/v1/methodologies':
      return {
        status: 200,
        body: methodologies(methodology, inputs, history),
      }
    case 'PUT /api/v1/methodologies/chosen':
      return chooseMethodology(sent, methodology, inputs, history)
    case 'GET /api/v1/plan':
      return {
        status: 200,
        body: withReportMade(
          planAnswer(planScene, methodology, inputs, history),
          reportScene,
        ),
      }
    case 'POST /api/v1/plan/generate': {
      if (!planHasAthlete(planScene, inputs, history)) return NO_ATHLETE
      const refused = reportRefusal(sent, reportScene)
      if (refused !== null) return refused
      const made = generate(sent, planScene, methodology, inputs, history)
      if (made.status !== 200) return made
      afterGenerate(sent, reportScene, planScene)
      return {
        status: 200,
        body: planAnswer(planScene, methodology, inputs, history),
      }
    }
    case 'GET /api/v1/adaptation/planning':
      return adaptationPlanning(
        reportScene,
        planScene,
        inputs,
        history,
        readinessScene,
      )
    case 'GET /api/v1/adaptation/report':
      return adaptationReport(reportScene, planScene, inputs, history)
    case 'POST /api/v1/adaptation/run':
      return adaptationRun(reportScene, planScene, inputs, history)
    case 'GET /api/v1/plan/brief':
      return weekBrief(
        url.searchParams.get('week_start') ?? '',
        planScene,
        methodology,
        inputs,
        history,
      )
    case 'GET /api/v1/plan/weeks':
      return withOutside(
        planWeeks(
          url.searchParams.get('from') ?? '',
          url.searchParams.get('to') ?? '',
          planScene,
          inputs,
          history,
        ),
        planScene,
        publishScene,
      )
    case 'GET /api/v1/language':
      return { status: 200, body: { language: accountLanguage } }
    case 'PUT /api/v1/language':
      return chooseLanguage(sent)
    case 'GET /api/v1/publish/status':
      return {
        status: 200,
        body: publishStatus(planScene, publishScene, inputs, history),
      }
    case 'POST /api/v1/publish/run':
      return publishRun(planScene, publishScene, inputs, history)
    case 'POST /api/v1/publish/check':
      return publishCheck(planScene, publishScene, inputs, history)
    case 'GET /api/v1/commands/options':
      return editOptions(
        url.searchParams.get('week_start') ?? '',
        planScene,
        inputs,
        history,
        benchmarkFtpOf(benchmarkScene),
      )
    case 'POST /api/v1/commands/preview':
      return previewCommands(
        sent,
        planScene,
        inputs,
        history,
        benchmarkFtpOf(benchmarkScene),
      )
    case 'POST /api/v1/commands/apply':
      return applyCommands(
        sent,
        planScene,
        inputs,
        history,
        benchmarkFtpOf(benchmarkScene),
      )
    case 'POST /api/v1/adaptation/week/preview':
      return previewAdaptation(
        sent,
        planScene,
        adaptScene,
        readinessScene,
        inputs,
        history,
      )
    case 'POST /api/v1/adaptation/week/apply':
      return applyAdaptation(sent, planScene, adaptScene, inputs, history)
    case 'GET /api/v1/changes':
      return weekHistory(
        url.searchParams.get('week_start') ?? '',
        planScene,
        inputs,
        history,
      )
    default:
      return { status: 404, body: { detail: 'Not Found' } }
  }
}

export function mockBackend(): Plugin {
  written = wordedJson(readWords())
  return {
    name: 'mock-backend',
    configureServer(server) {
      server.middlewares.use((request, response, next) => {
        const method = request.method ?? 'GET'
        const url = new URL(request.url ?? '/', 'http://localhost')
        const asked = A_TILE.exec(url.pathname)
        if (asked) {
          const gone = routeSceneOf(request.headers.referer) === 'no-tiles'
          response.statusCode = gone ? 404 : 200
          response.setHeader('Content-Type', 'image/svg+xml')
          response.end(gone ? undefined : tile(asked[1]!, asked[2]!, asked[3]!))
          return
        }
        // The page that asked, for the scenes of what the rides show, of the
        // history, of the athlete's inputs, of the methodology, of the plan,
        // of publishing and of the sports practiced; and of the coach, read
        // in its own part above.
        const scene = sceneOf(request.headers.referer)
        const history = historyOf(request.headers.referer)
        const inputs = inputsOf(request.headers.referer)
        const methodology = methodologySceneOf(request.headers.referer)
        const planScene = planSceneOf(request.headers.referer)
        const publishScene = publishSceneOf(request.headers.referer)
        const sportScene = sportSceneOf(request.headers.referer)
        const reportScene = reportSceneOf(request.headers.referer)
        const adaptScene = adaptSceneOf(request.headers.referer)
        // A scene of adapting the week on red readiness makes readiness red
        // on every screen that says it, the report's block among them, so
        // the page says one readiness.
        const readinessScene: ReadinessScene =
          adaptScene === 'red-move' ||
          adaptScene === 'red-ease' ||
          adaptScene === 'refused'
            ? 'red'
            : readinessSceneOf(request.headers.referer)
        const reply = (sent: unknown) => {
          // The coach's routes write their own answers: a turn's is a stream.
          if (coach(method, url, sent, request.headers.referer, response)) {
            return
          }
          const found = answer(
            method,
            url,
            sent,
            scene,
            history,
            inputs,
            methodology,
            planScene,
            publishScene,
            sportScene,
            readinessScene,
            reportScene,
            adaptScene,
            runSceneOf(request.headers.referer),
            swimSceneOf(request.headers.referer),
            keySceneOf(request.headers.referer),
            garminSceneOf(request.headers.referer),
            filesSceneOf(request.headers.referer),
            recordingSceneOf(request.headers.referer),
            routeSceneOf(request.headers.referer),
            steadySceneOf(request.headers.referer),
            checkInSceneOf(request.headers.referer),
            conditionsSceneOf(request.headers.referer),
            conditionsLogIsEmpty(request.headers.referer),
            benchmarkSceneOf(request.headers.referer),
          )
          if (found === undefined) {
            next()
            return
          }
          const send = () => {
            response.statusCode = found.status
            response.setHeader('Cache-Control', 'no-store')
            if (found.body === undefined) {
              response.end()
              return
            }
            response.setHeader('Content-Type', 'application/json')
            response.end(
              written(found.body, request.headers['accept-language']),
            )
          }
          const route = `${method} ${url.pathname}`
          const server = serverSceneOf(request.headers.referer)
          const read = method === 'GET' && url.pathname.startsWith('/api/')
          if (
            read &&
            (server === 'away' ||
              (server === 'failing' && route !== 'GET /api/v1/auth/me'))
          ) {
            response.statusCode = 500
            response.end()
          } else if (read && server === 'slow') {
            setTimeout(send, SLOW_SERVER_MS)
          } else if (
            route === FILES_ROUTE &&
            filesSceneOf(request.headers.referer) === 'slow'
          ) {
            setTimeout(send, SLOW_FILE_MS)
          } else if (
            SLOW.has(route) ||
            A_DRAFT_GENERATE.test(route) ||
            A_SESSIONS_DRAFT_USE.test(route) ||
            A_CHANGES_DRAFT_USE.test(route)
          ) {
            setTimeout(send, SLOW_MS)
          } else {
            send()
          }
        }
        if (method !== 'POST' && method !== 'PUT') {
          reply(undefined)
          return
        }
        // A file is read to its end and dropped.
        if (`${method} ${url.pathname}` === FILES_ROUTE) {
          request.on('end', () => reply(undefined))
          request.resume()
          return
        }
        // A write may say something: a choice about copies does, an event, a
        // week, a single day, the preferences, the methodology chosen,
        // whether Generate replaces and a message to the coach.
        let text = ''
        request.setEncoding('utf8')
        request.on('data', (chunk: string) => {
          text += chunk
        })
        request.on('end', () => {
          let sent: unknown
          try {
            sent = text === '' ? undefined : JSON.parse(text)
          } catch {
            sent = undefined
          }
          reply(sent)
        })
      })
    },
  }
}
