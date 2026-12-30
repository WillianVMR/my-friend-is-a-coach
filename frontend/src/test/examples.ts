import type {
  AccountLanguage,
  ActivityConditions,
  ActivityDetail,
  ActivityRoute,
  AdaptationPlanning,
  AdaptationReport,
  AdaptationRun,
  Availability,
  AvailabilityOverrides,
  Backfill,
  BenchmarkPoints,
  BenchmarkSeriesState,
  Calendar,
  CheckIn,
  CoachDoneEvent,
  CoachErrorEvent,
  CoachStatus,
  CoachStoppedEvent,
  CoachTextEvent,
  CoachToolEvent,
  CommandsApplied,
  CommandsPreview,
  Compliance,
  ConditionsLog,
  ConversationDetail,
  Conversations,
  CssFromTest,
  DataCheck,
  DeletionsRefused,
  Distribution,
  EditOptions,
  FileStored,
  Goals,
  IntervalsConnection,
  IntervalsThresholds,
  LoadSeries,
  Methodologies,
  MethodologyDetail,
  Plan,
  PlannedSessionDetail,
  PlanWeeks,
  PaceCurve,
  PowerCurve,
  PowerCurveCheck,
  Preferences,
  Profile,
  PublishChecked,
  PublishRun,
  PublishStatus,
  RaceDay,
  Recording,
  SessionOutside,
  SteadyWork,
  StreamsBatch,
  SyncRun,
  SyncStatus,
  ThresholdProposals,
  Thresholds,
  ThresholdsConfirmed,
  Volume,
  WeekAdaptation,
  WeekBriefOptions,
  WeekHistory,
  WellnessTrend,
} from '../api/types'
import activityCheckIn from './examples/activity-check-in.json'
import activityConditions from './examples/activity-conditions.json'
import activityFile from './examples/activity-file.json'
import activityGarmin from './examples/activity-garmin.json'
import activityRecording from './examples/activity-recording.json'
import activityRoute from './examples/activity-route.json'
import activityRun from './examples/activity-run.json'
import activitySteady from './examples/activity-steady.json'
import activity from './examples/activity.json'
import adaptationPlanning from './examples/adaptation-planning.json'
import adaptationReport from './examples/adaptation-report.json'
import adaptationRun from './examples/adaptation-run.json'
import adaptationWeekPreviewNothing from './examples/adaptation-week-preview-nothing.json'
import adaptationWeekPreview from './examples/adaptation-week-preview.json'
import profile from './examples/athlete.json'
import thresholdProposals from './examples/athlete-threshold-proposals.json'
import thresholdsConfirmed from './examples/athlete-thresholds-confirmed.json'
import cssFromTest from './examples/athlete-thresholds-css-from-test.json'
import intervalsThresholds from './examples/athlete-thresholds-intervals.json'
import thresholds from './examples/athlete-thresholds.json'
import availabilityOverrides from './examples/availability-overrides.json'
import availability from './examples/availability.json'
import benchmarkSeries from './examples/benchmark-series.json'
import calendar from './examples/calendar.json'
import changes from './examples/changes.json'
import coachConversationBriefWarned from './examples/coach-conversation-brief-warned.json'
import coachConversationChanges from './examples/coach-conversation-changes.json'
import coachConversation from './examples/coach-conversation.json'
import coachConversationSessionsChange from './examples/coach-conversation-sessions-change.json'
import coachConversationSessions from './examples/coach-conversation-sessions.json'
import coachConversations from './examples/coach-conversations.json'
import coachDone from './examples/coach-event-done.json'
import coachError from './examples/coach-event-error.json'
import coachStopped from './examples/coach-event-stopped.json'
import coachText from './examples/coach-event-text.json'
import coachTool from './examples/coach-event-tool.json'
import coach from './examples/coach.json'
import commandsApply from './examples/commands-apply.json'
import commandsOptions from './examples/commands-options.json'
import commandsPreview from './examples/commands-preview.json'
import fileStored from './examples/file-stored.json'
import goals from './examples/goals.json'
import intervalsConnection from './examples/intervals-connection.json'
import language from './examples/language.json'
import methodologies from './examples/methodologies.json'
import methodology from './examples/methodology.json'
import planBrief from './examples/plan-brief.json'
import planSessionBenchmark from './examples/plan-session-benchmark.json'
import planSessionRun from './examples/plan-session-run.json'
import planSessionWritten from './examples/plan-session-written.json'
import planSession from './examples/plan-session.json'
import planWeeksWritten from './examples/plan-weeks-written.json'
import planWeeks from './examples/plan-weeks.json'
import plan from './examples/plan.json'
import preferences from './examples/preferences.json'
import publishCheck from './examples/publish-check.json'
import publishOutside from './examples/publish-outside.json'
import publishRun from './examples/publish-run.json'
import publishStatus from './examples/publish-status.json'
import raceDay10k from './examples/race-day-10k.json'
import raceDayHalf from './examples/race-day-half.json'
import benchmarkPoints from './examples/stats-benchmarks.json'
import compliance from './examples/stats-compliance.json'
import conditionsLog from './examples/stats-conditions.json'
import curveCheck from './examples/stats-data-check-power-curve.json'
import dataCheck from './examples/stats-data-check.json'
import distribution from './examples/stats-distribution.json'
import load from './examples/stats-load.json'
import paceCurve from './examples/stats-pace-curve.json'
import powerCurve from './examples/stats-power-curve.json'
import volume from './examples/stats-volume.json'
import wellness from './examples/stats-wellness.json'
import syncBackfill from './examples/sync-backfill.json'
import syncRefused from './examples/sync-refused.json'
import syncRun from './examples/sync-run.json'
import syncStatus from './examples/sync-status.json'
import syncStreams from './examples/sync-streams.json'

/**
 * Made-up answers of the API, one per route. Every value is invented.
 *
 * The same files are checked on both sides. A backend test
 * (`tests/api/test_examples.py`) says each is exactly what its route's response
 * model sends. Here the type check says each has the shape the frontend's
 * hand-written types expect. So neither side can change a field alone.
 */

/**
 * T with its unions of fixed words widened to plain strings, and of fixed
 * numbers to plain numbers, as a JSON import has them.
 */
type AsJson<T> = T extends string
  ? string
  : T extends number
    ? number
    : T extends readonly (infer Item)[]
      ? AsJson<Item>[]
      : T extends object
        ? { [Key in keyof T]: AsJson<T[Key]> }
        : T

const checkedLoad: AsJson<LoadSeries> = load
const checkedPaceCurve: AsJson<PaceCurve> = paceCurve
const checkedPowerCurve: AsJson<PowerCurve> = powerCurve
const checkedDataCheck: AsJson<DataCheck> = dataCheck
const checkedCurveCheck: AsJson<PowerCurveCheck> = curveCheck
const checkedVolume: AsJson<Volume> = volume
const checkedCompliance: AsJson<Compliance> = compliance
const checkedConditionsLog: AsJson<ConditionsLog> = conditionsLog
const checkedDistribution: AsJson<Distribution> = distribution
const checkedWellness: AsJson<WellnessTrend> = wellness
const checkedSyncStatus: AsJson<SyncStatus> = syncStatus
const checkedIntervalsConnection: AsJson<IntervalsConnection> =
  intervalsConnection
const checkedSyncRun: AsJson<SyncRun> = syncRun
const checkedSyncStreams: AsJson<StreamsBatch> = syncStreams
const checkedSyncBackfill: AsJson<Backfill> = syncBackfill
const checkedSyncRefused: AsJson<DeletionsRefused> = syncRefused
const checkedCalendar: AsJson<Calendar> = calendar
const checkedActivity: AsJson<ActivityDetail> = activity
const checkedActivityRun: AsJson<ActivityDetail> = activityRun
const checkedActivityFile: AsJson<ActivityDetail> = activityFile
const checkedActivityCheckIn: AsJson<CheckIn> = activityCheckIn
const checkedActivityConditions: AsJson<ActivityConditions> = activityConditions
const checkedActivityRecording: AsJson<Recording> = activityRecording
const checkedActivityRoute: AsJson<ActivityRoute> = activityRoute
const checkedActivitySteady: AsJson<SteadyWork> = activitySteady
const checkedActivityGarmin: AsJson<ActivityDetail> = activityGarmin
const checkedFileStored: AsJson<FileStored> = fileStored
const checkedProfile: AsJson<Profile> = profile
const checkedThresholds: AsJson<Thresholds> = thresholds
const checkedThresholdsConfirmed: AsJson<ThresholdsConfirmed> =
  thresholdsConfirmed
const checkedIntervalsThresholds: AsJson<IntervalsThresholds> =
  intervalsThresholds
const checkedCssFromTest: AsJson<CssFromTest> = cssFromTest
const checkedThresholdProposals: AsJson<ThresholdProposals> = thresholdProposals
const checkedGoals: AsJson<Goals> = goals
const checkedAvailability: AsJson<Availability> = availability
const checkedAvailabilityOverrides: AsJson<AvailabilityOverrides> =
  availabilityOverrides
const checkedPreferences: AsJson<Preferences> = preferences
const checkedMethodologies: AsJson<Methodologies> = methodologies
const checkedMethodology: AsJson<MethodologyDetail> = methodology
const checkedPlan: AsJson<Plan> = plan
const checkedPlanWeeks: AsJson<PlanWeeks> = planWeeks
const checkedPlanSession: AsJson<PlannedSessionDetail> = planSession
const checkedPlanWeeksWritten: AsJson<PlanWeeks> = planWeeksWritten
const checkedPlanSessionWritten: AsJson<PlannedSessionDetail> =
  planSessionWritten
const checkedPlanSessionRun: AsJson<PlannedSessionDetail> = planSessionRun
const checkedPlanSessionBenchmark: AsJson<PlannedSessionDetail> =
  planSessionBenchmark
const checkedBenchmarkPoints: AsJson<BenchmarkPoints> = benchmarkPoints
const checkedBenchmarkSeries: AsJson<BenchmarkSeriesState> = benchmarkSeries
const checkedPlanBrief: AsJson<WeekBriefOptions> = planBrief
const checkedPublishStatus: AsJson<PublishStatus> = publishStatus
const checkedPublishRun: AsJson<PublishRun> = publishRun
const checkedPublishCheck: AsJson<PublishChecked> = publishCheck
const checkedPublishOutside: AsJson<SessionOutside> = publishOutside
const checkedCommandsPreview: AsJson<CommandsPreview> = commandsPreview
const checkedCommandsApplied: AsJson<CommandsApplied> = commandsApply
const checkedCommandsOptions: AsJson<EditOptions> = commandsOptions
const checkedChanges: AsJson<WeekHistory> = changes
const checkedAdaptationWeekPreview: AsJson<WeekAdaptation> =
  adaptationWeekPreview
const checkedAdaptationWeekPreviewNothing: AsJson<WeekAdaptation> =
  adaptationWeekPreviewNothing
const checkedCoach: AsJson<CoachStatus> = coach
const checkedCoachConversations: AsJson<Conversations> = coachConversations
const checkedCoachConversation: AsJson<ConversationDetail> = coachConversation
const checkedCoachConversationBriefWarned: AsJson<ConversationDetail> =
  coachConversationBriefWarned
const checkedCoachConversationSessions: AsJson<ConversationDetail> =
  coachConversationSessions
const checkedCoachConversationSessionsChange: AsJson<ConversationDetail> =
  coachConversationSessionsChange
const checkedCoachConversationChanges: AsJson<ConversationDetail> =
  coachConversationChanges
const checkedCoachText: AsJson<CoachTextEvent> = coachText
const checkedCoachTool: AsJson<CoachToolEvent> = coachTool
const checkedCoachDone: AsJson<CoachDoneEvent> = coachDone
const checkedCoachStopped: AsJson<CoachStoppedEvent> = coachStopped
const checkedCoachError: AsJson<CoachErrorEvent> = coachError
const checkedAdaptationReport: AsJson<AdaptationReport> = adaptationReport
const checkedAdaptationRun: AsJson<AdaptationRun> = adaptationRun
const checkedAdaptationPlanning: AsJson<AdaptationPlanning> = adaptationPlanning
const checkedRaceDayHalf: AsJson<RaceDay> = raceDayHalf
const checkedRaceDay10k: AsJson<RaceDay> = raceDay10k
const checkedLanguage: AsJson<AccountLanguage> = language

export const loadExample = checkedLoad as LoadSeries
export const paceCurveExample = checkedPaceCurve as PaceCurve
export const powerCurveExample = checkedPowerCurve as PowerCurve
export const dataCheckExample = checkedDataCheck as DataCheck
export const curveCheckExample = checkedCurveCheck as PowerCurveCheck
/**
 * Three weeks: one no plan generated, with a strength session, one whole beside its plan, and
 * the one under way.
 */
export const volumeExample = checkedVolume as Volume
/** Three weeks: one no plan generated, one whole, and the one under way, most of it open. */
export const complianceExample = checkedCompliance as Compliance
/**
 * The volume's three weeks but for its strength: one no plan generated, one whole beside its
 * plan and its aim with a run not counted by pace, and the one under way, thin by power and pace.
 */
export const distributionExample = checkedDistribution as Distribution
/**
 * Four marked workouts: a ride hot by the athlete's number, a run hot by its check-in and at
 * altitude by the number, a swim hot by hand, and a hike at altitude by hand.
 */
export const conditionsLogExample = checkedConditionsLog as ConditionsLog
/**
 * Fourteen days up to today: the first two with too few values for a line, a night flagged
 * for its sleep, HRV flagged for a week with a day of no record in it, and resting heart
 * rate flagged on the last three.
 */
export const wellnessExample = checkedWellness as WellnessTrend
export const syncStatusExample = checkedSyncStatus as SyncStatus
/** An account connected with a key saved on Settings (step D2 of stage 5). */
export const intervalsConnectionExample =
  checkedIntervalsConnection as IntervalsConnection
export const syncRunExample = checkedSyncRun as SyncRun
export const syncStreamsExample = checkedSyncStreams as StreamsBatch
export const syncBackfillExample = checkedSyncBackfill as Backfill
export const syncRefusedExample = checkedSyncRefused as DeletionsRefused
export const calendarExample = checkedCalendar as Calendar
export const activityExample = checkedActivity as ActivityDetail
/** A run outdoors, with its pace and its grade-adjusted pace (step A1 of stage 5). */
export const activityRunExample = checkedActivityRun as ActivityDetail
/** An outdoor ride read from a file the athlete uploaded, which Intervals.icu has not. */
export const activityFileExample = checkedActivityFile as ActivityDetail
/** The first seconds of a ride outdoors, with a stretch flagged as a power spike. */
export const activityRecordingExample = checkedActivityRecording as Recording
export const activityRouteExample = checkedActivityRoute as ActivityRoute
/** The steady work of a ride on the trainer, measured: power over heart rate fell. */
export const activitySteadyExample = checkedActivitySteady as SteadyWork
/** How a workout went, answered: an effort and a feel, and no reason. */
export const activityCheckInExample = checkedActivityCheckIn as CheckIn
/** A ride by the weather record, marked hot by its check-in and at altitude by hand. */
export const activityConditionsExample =
  checkedActivityConditions as ActivityConditions
/** An outdoor ride fetched from Garmin, which Intervals.icu has not. */
export const activityGarminExample = checkedActivityGarmin as ActivityDetail
/** What a file of a ride and a run became, the run being another recording of one here. */
export const fileStoredExample = checkedFileStored as FileStored
export const profileExample = checkedProfile as Profile
export const thresholdsExample = checkedThresholds as Thresholds
export const thresholdsConfirmedExample =
  checkedThresholdsConfirmed as ThresholdsConfirmed
export const intervalsThresholdsExample =
  checkedIntervalsThresholds as IntervalsThresholds
export const cssFromTestExample = checkedCssFromTest as CssFromTest
export const thresholdProposalsExample =
  checkedThresholdProposals as ThresholdProposals
export const goalsExample = checkedGoals as Goals
export const availabilityExample = checkedAvailability as Availability
export const availabilityOverridesExample =
  checkedAvailabilityOverrides as AvailabilityOverrides
export const preferencesExample = checkedPreferences as Preferences
export const methodologiesExample = checkedMethodologies as Methodologies
export const methodologyExample = checkedMethodology as MethodologyDetail
export const planExample = checkedPlan as Plan
export const planWeeksExample = checkedPlanWeeks as PlanWeeks
export const planSessionExample = checkedPlanSession as PlannedSessionDetail
/** A week holding a session the coach wrote (step C4 of the coach). */
export const planWeeksWrittenExample = checkedPlanWeeksWritten as PlanWeeks
/** The page of a session the coach wrote, with its purpose. */
export const planSessionWrittenExample =
  checkedPlanSessionWritten as PlannedSessionDetail
/** A key run whose work was read by grade-adjusted pace (step A1 of stage 5). */
export const planSessionRunExample =
  checkedPlanSessionRun as PlannedSessionDetail
export const planBriefExample = checkedPlanBrief as WeekBriefOptions
export const publishStatusExample = checkedPublishStatus as PublishStatus
export const publishRunExample = checkedPublishRun as PublishRun
export const publishCheckExample = checkedPublishCheck as PublishChecked
export const publishOutsideExample = checkedPublishOutside as SessionOutside
export const commandsPreviewExample = checkedCommandsPreview as CommandsPreview
export const commandsAppliedExample = checkedCommandsApplied as CommandsApplied
export const commandsOptionsExample = checkedCommandsOptions as EditOptions
export const changesExample = checkedChanges as WeekHistory
/** Readiness red: the next key session moved, a missed one waiting for another press. */
export const adaptationWeekPreviewExample =
  checkedAdaptationWeekPreview as WeekAdaptation
/** Nothing to adapt. */
export const adaptationWeekPreviewNothingExample =
  checkedAdaptationWeekPreviewNothing as WeekAdaptation
export const coachExample = checkedCoach as CoachStatus
export const coachConversationsExample =
  checkedCoachConversations as Conversations
export const coachConversationExample =
  checkedCoachConversation as ConversationDetail
/** The same conversation, its draft's week breaking the ramp rule (a load above the most). */
export const coachConversationBriefWarnedExample =
  checkedCoachConversationBriefWarned as ConversationDetail
/** A conversation whose last message holds a draft of a whole week's sessions. */
export const coachConversationSessionsExample =
  checkedCoachConversationSessions as ConversationDetail
/** A conversation whose last message holds a draft of one change: one out, one in. */
export const coachConversationSessionsChangeExample =
  checkedCoachConversationSessionsChange as ConversationDetail
/** A conversation whose last message holds a draft of changes: a session moved and one added. */
export const coachConversationChangesExample =
  checkedCoachConversationChanges as ConversationDetail
export const coachTextExample = checkedCoachText as CoachTextEvent
export const coachToolExample = checkedCoachTool as CoachToolEvent
export const coachDoneExample = checkedCoachDone as CoachDoneEvent
export const coachStoppedExample = checkedCoachStopped as CoachStoppedEvent
export const coachErrorExample = checkedCoachError as CoachErrorEvent
/** A weekly report as stored (stage 4 step 6). */
export const adaptationReportExample =
  checkedAdaptationReport as AdaptationReport
/** A run of the weekly adaptation that stored its report. */
export const adaptationRunExample = checkedAdaptationRun as AdaptationRun
/** Planning's read of the report: one whose next week Generate makes now (stage 4 step 7). */
export const adaptationPlanningExample =
  checkedAdaptationPlanning as AdaptationPlanning
/** An event's race day (step B2 of stage 5): a half triathlon, every threshold set. */
export const raceDayHalfExample = checkedRaceDayHalf as RaceDay
/** An event's race day: a 10K run, a single sport. */
export const raceDay10kExample = checkedRaceDay10k as RaceDay
/** An account that chose Portuguese. */
export const accountLanguageExample = checkedLanguage as AccountLanguage
/** A benchmark ride added to a week, on its series' FTP and not the plan's. */
export const planSessionBenchmarkExample =
  checkedPlanSessionBenchmark as PlannedSessionDetail
/** A series that is open, the FTP having moved since, and one that ended before it. */
export const benchmarkSeriesExample =
  checkedBenchmarkSeries as BenchmarkSeriesState
/**
 * Two series, the open one with a ride left off its line for its watts, and a
 * ride that belongs to no series.
 */
export const benchmarkPointsExample = checkedBenchmarkPoints as BenchmarkPoints
