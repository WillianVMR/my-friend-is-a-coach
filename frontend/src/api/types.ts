/**
 * What the API answers (spec 16), as the frontend sees it.
 *
 * Written by hand after the API's response models. The made-up answers in
 * `src/test/examples` are checked against both (see `src/test/examples.ts`),
 * so the two cannot drift apart unnoticed. This file imports nothing, so
 * code outside the application can share it.
 */

/** Who is logged in (spec 5.6). */
export interface SessionStatus {
  authenticated: true
  /** The name of the session's account. */
  name: string
}

/** Every sport together, or one of them. */
export type SeriesName = 'all' | 'bike' | 'run' | 'swim' | 'other'

export interface LoadDay {
  /** A day on the athlete's calendar, as YYYY-MM-DD. */
  day: string
  load: number
  fitness: number
  fatigue: number
  form: number
  /** How far fitness moved in the seven days up to this one. */
  ramp: number
}

export interface LoadSeries {
  sport: SeriesName
  /** The series there are: all sports together, and each sport with an activity. */
  sports: SeriesName[]
  /** First and last day of the stored series. The last is the day of the last sync. */
  first_day: string | null
  last_day: string | null
  /** Oldest day first. */
  days: LoadDay[]
}

export interface Agreement {
  compared: number
  agreeing: number
  met: boolean
}

export interface DayCheck {
  day: string
  /** The first days of both series say little: shown, not counted. */
  in_warm_up: boolean
  /**
   * Ours are those of a series built with each ride's load worked out with the FTP
   * Intervals.icu used, not the stored series the other screens show.
   */
  fitness: number
  intervals_fitness: number
  /** Ours minus theirs. */
  fitness_difference: number
  fitness_agrees: boolean
  fatigue: number
  intervals_fatigue: number
  fatigue_difference: number
  fatigue_agrees: boolean
}

/** A period the power curve is shown for. */
export type CurveWindow = 'last_90_days' | 'previous_90_days' | 'all_time'

export interface CurvePoint {
  seconds: number
  watts: number
  /** The day of the ride that held it. */
  day: string
}

export interface WindowCurve {
  window: CurveWindow
  /** The period's first and last day; neither for all of the history. */
  first_day: string | null
  last_day: string | null
  /** How many rides with a curve the period holds. */
  rides: number
  /** Shortest duration first, up to the longest any ride of the period reaches. */
  points: CurvePoint[]
}

export interface PowerCurve {
  /** The day the periods end on. Null before the first sync. */
  today: string | null
  /** The last 90 days, the 90 before them, and all of the history, in that order. */
  curves: WindowCurve[]
  /** Over the last 90 days. Absent before the first sync. */
  critical_power?: CriticalPowerReading
}

/** Critical power read from the efforts the FTP's proposal reads. No threshold: no plan reads it. */
export interface CriticalPowerReading {
  /** The period read: the last 90 days, both days included. */
  first_day: string
  last_day: string
  /** Null when the efforts are too few or too close together. */
  fit: {
    /** Critical power in whole watts. */
    watts: number
    /** The work above it, in whole joules. */
    w_prime_joules: number
    /** The efforts fitted, from 3 to 15 minutes, shortest first. */
    efforts: CurvePoint[]
    /** What the fit gives from the shortest of them to the longest, in whole watts. */
    fitted: { seconds: number; watts: number }[]
  } | null
  /** The server's sentence for no fit, shown as sent, with no full stop. Null with a fit. */
  no_fit: string | null
}

export interface PacePoint {
  seconds: number
  /** The furthest covered in that time, to one decimal. */
  metres: number
  /** Whole seconds per kilometre. */
  pace: number
  /** The day of the run that did it. */
  day: string
}

export interface WindowPaceCurve {
  window: CurveWindow
  /** The period's first and last day; neither for all of the history. */
  first_day: string | null
  last_day: string | null
  /** How many runs both forms are read from. */
  runs: number
  /** Hill-corrected. Shortest duration first, up to the longest any run of the period reaches. */
  flat: PacePoint[]
  /** As recorded, of the same runs. */
  recorded: PacePoint[]
}

/** Critical speed read from the efforts the threshold pace's proposal reads. No threshold either. */
export interface CriticalSpeedReading {
  /** The period read: the last 90 days, both days included. */
  first_day: string
  last_day: string
  /** Null when no fit stands. */
  fit: {
    /** The pace of the critical speed, in whole seconds per kilometre. */
    pace: number
    /** The distance above it, in whole metres. */
    d_prime_metres: number
    /** The hill-corrected efforts fitted, from 3 to 30 minutes, shortest first. */
    efforts: PacePoint[]
    /** What the fit gives from the shortest of them to the longest. */
    fitted: { seconds: number; metres: number; pace: number }[]
  } | null
  no_fit: RunThresholdProposal['no_fit']
  /** The server's sentence for `no_fit`, shown as sent, with no full stop. */
  why: string | null
}

export interface PaceCurve {
  /** The day the periods end on. Null before the first sync. */
  today: string | null
  /** The last 90 days, the 90 before them, and all of the history, in that order. */
  curves: WindowPaceCurve[]
  /** Over the last 90 days. Null before the first sync. */
  critical_speed: CriticalSpeedReading | null
  /** Outdoor runs of the last 90 days a sync still has to read. */
  waiting: number
}

/** How many of the things compared agree, where nothing asks for a share of them. */
export interface Count {
  compared: number
  agreeing: number
}

export interface RideCheck {
  day: string
  name: string | null
  /** The activity's id at Intervals.icu, to find the ride there. */
  intervals_id: string
  normalized_watts: number
  intervals_normalized_watts: number
  /** Ours, rounded to whole watts as theirs is, minus theirs: what is judged. */
  normalized_watts_difference: number
  normalized_watts_agrees: boolean
  /** Our formula's load worked out with the FTP Intervals.icu used, not the stored load. */
  load: number
  intervals_load: number
  load_difference: number
  load_agrees: boolean
}

export interface RidesCheck {
  normalized_power_tolerance_watts: number
  /** Load agrees within this share of Intervals.icu's or this many points, whichever is more. */
  load_tolerance_share: number
  load_tolerance_points: number
  /** The share of rides that has to agree on load. */
  load_required_share: number
  /** Reported only: nothing asks for a share of the rides here. */
  normalized_power: Count
  load: Agreement
  /**
   * Of the rides compared, how many have a stored load worked out with another FTP than
   * Intervals.icu's. Reported only: it measures how far the two FTPs part.
   */
  rides_on_another_ftp: number
  /** Every ride compared, newest first. */
  rides: RideCheck[]
}

export interface PacedActivityCheck {
  day: string
  name: string | null
  /** The activity's id at Intervals.icu, to find it there. */
  intervals_id: string
  sport: 'run' | 'swim'
  /**
   * Our formula's load worked out with the threshold pace Intervals.icu recorded on the
   * activity, not the stored load, which may use the athlete's own.
   */
  load: number
  intervals_pace_load: number
  /** Ours minus theirs. */
  load_difference: number
  load_agrees: boolean
}

/** The load of runs and swims against Intervals.icu's pace load. Reported only: no `met`. */
export interface RunsAndSwimsCheck {
  /** Load agrees within this share of Intervals.icu's or this many points, whichever is more. */
  load_tolerance_share: number
  load_tolerance_points: number
  runs: Count
  swims: Count
  /**
   * Of the runs and swims compared, how many have a stored load worked out with another
   * threshold than Intervals.icu's. Reported only: it measures how far the two thresholds part.
   */
  on_another_threshold: number
  /** Every run and swim compared, newest first. */
  activities: PacedActivityCheck[]
}

export interface GradeAdjustedRunCheck {
  day: string
  name: string | null
  /** The activity's id at Intervals.icu, to find it there. */
  intervals_id: string
  /** Our grade factor of the current formulas. */
  grade_factor: number
  /** Ours: the run's pace over its grade factor, in seconds per kilometre. */
  grade_adjusted_pace: number
  /**
   * Intervals.icu's grade-adjusted pace in seconds per kilometre; this and the next two
   * null on a run that carries none.
   */
  intervals_grade_adjusted_pace: number | null
  /** Ours minus theirs, in seconds per kilometre. */
  pace_difference: number | null
  pace_agrees: boolean | null
  /**
   * Intervals.icu's load from pace; this and the four after it null on a run that carries
   * no load from pace and threshold pace of Intervals.icu's.
   */
  intervals_pace_load: number | null
  /**
   * Our formula's load with Intervals.icu's threshold pace, on the recorded distance and on
   * the distance times our grade factor, and whether each agrees with Intervals.icu's.
   */
  load_on_recorded_distance: number | null
  load_on_recorded_distance_agrees: boolean | null
  load_on_graded_distance: number | null
  load_on_graded_distance_agrees: boolean | null
}

/** Our grade-adjusted pace of each run against Intervals.icu's. Reported only: no `met`. */
export interface GradeAdjustedPaceCheck {
  /** Paces agree within this share of Intervals.icu's. */
  pace_tolerance_share: number
  /** Loads agree within this share of Intervals.icu's or this many points, whichever is more. */
  load_tolerance_share: number
  load_tolerance_points: number
  paces: Count
  loads_on_recorded_distance: Count
  loads_on_graded_distance: Count
  /** Every run compared, newest first. */
  runs: GradeAdjustedRunCheck[]
}

/** What a heart-rate load is counted within. */
export type HeartRateGroup =
  'ride_with_power' | 'outdoor_ride' | 'run' | 'swim' | 'other'

export interface HeartRateActivityCheck {
  day: string
  name: string | null
  /** The activity's id at Intervals.icu, to find it there. */
  intervals_id: string
  group: HeartRateGroup
  /**
   * Our formula's heart-rate load worked out with the LTHR, maximum and resting heart rate
   * Intervals.icu recorded on the activity and the athlete's weighting, not the stored load.
   */
  load: number
  intervals_hr_load: number
  /** Ours minus theirs. */
  load_difference: number
  load_agrees: boolean
}

/**
 * The heart-rate load of every activity that has one of Intervals.icu's, against it.
 * Reported only: no `met`.
 */
export interface HeartRateCheck {
  /** Whether the athlete chose a weighting. Without one nothing is compared. */
  weighting_set: boolean
  /** Load agrees within this share of Intervals.icu's or this many points, whichever is more. */
  load_tolerance_share: number
  load_tolerance_points: number
  rides_with_power: Count
  outdoor_rides: Count
  runs: Count
  swims: Count
  others: Count
  /**
   * Of the activities compared, how many have a stored heart-rate load worked out with the
   * athlete's own LTHR or maximum heart rate where it is not Intervals.icu's. Reported only.
   */
  on_other_heart_rates: number
  /** Every activity compared, newest first. */
  activities: HeartRateActivityCheck[]
}

export interface DataCheck {
  model_version: number
  /** Of the activities behind the daily series, how many bring a load of ours. */
  load_sources: { ours: number; total: number }
  /**
   * Fitness and fatigue against Intervals.icu's daily values, on a series built with each
   * ride's load worked out with the FTP Intervals.icu used: not the stored series.
   */
  daily: {
    tolerance: number
    warm_up_days: number
    fitness: Agreement
    fatigue: Agreement
    /** Oldest day first. */
    days: DayCheck[]
  }
  rides: RidesCheck
  runs_and_swims: RunsAndSwimsCheck
  grade_adjusted_pace: GradeAdjustedPaceCheck
  heart_rate: HeartRateCheck
}

export interface CurveDuration {
  seconds: number
  /** Each side's best over all the rides. Null where no ride has a value on both sides. */
  ours: number | null
  intervals: number | null
  /** Ours minus theirs. */
  difference: number | null
  agrees: boolean | null
  /** Rides with a value on both sides at this duration, and how many are within tolerance. */
  rides_compared: number
  rides_agreeing: number
}

export interface RideCurveValue {
  seconds: number
  ours: number
  intervals: number
  difference: number
  agrees: boolean
}

export interface RideCurveCheck {
  day: string
  name: string | null
  intervals_id: string
  /** The ride's value at every checked duration both sides have. */
  values: RideCurveValue[]
}

export interface PowerCurveCheck {
  /** A value agrees within this share of Intervals.icu's. */
  tolerance_share: number
  met: boolean
  durations: CurveDuration[]
  /** Rides with a value outside the tolerance at some duration, newest first. */
  rides_outside: RideCurveCheck[]
  /**
   * Rides with flagged power, newest first. Our curve counts a spike as no
   * power and Intervals.icu keeps it, so the two differ on purpose: such a
   * ride is shown and counted nowhere above.
   */
  rides_set_aside: RideCurveCheck[]
}

/**
 * A sport of the hours and load by week. Strength is taken out of the other
 * sports, so `other` is the rest of them. No activity's own `sport` is strength.
 */
export type VolumeSport = 'bike' | 'run' | 'swim' | 'strength' | 'other'

/** How many workouts are marked hot and at altitude. One with both is in both counts. */
export interface MarkedSessions {
  hot: number
  at_altitude: number
}

/** What one sport adds up to in a week, from its activities that count. */
export interface SportAmount {
  sport: VolumeSport
  activities: number
  seconds: number
  load: number
}

/** What a generated week's sessions that stand add up to. */
export interface PlannedAmount {
  sessions: number
  seconds: number
  load: number
}

export interface SportAverage {
  sport: VolumeSport
  seconds: number
  load: number
}

/** The average per week of a week and the three before it. */
export interface FourWeekVolume {
  seconds: number
  load: number
  /** The answer's `sports`, in that order, zeros included. */
  by_sport: SportAverage[]
  /** The four weeks' together. */
  marked: MarkedSessions
}

export interface VolumeWeek {
  first_day: string
  last_day: string
  /** The week that holds today. */
  under_way: boolean
  /** The Calendar's sums of the same week. */
  activities: number
  seconds: number
  load: number
  /** The answer's `sports`, in that order, zeros included. */
  by_sport: SportAmount[]
  /** Null for a week no plan generated. */
  planned: PlannedAmount | null
  /** The week's workouts marked hot and at altitude. */
  marked: MarkedSessions
  four_weeks: FourWeekVolume
}

/** The hours and the load of each week by sport, beside what was planned. */
export interface Volume {
  /** Today on the athlete's calendar. Null before the first sync. */
  today: string | null
  /**
   * The sports with an activity in any week read, those before the first week
   * answered included.
   */
  sports: VolumeSport[]
  /** Oldest first. */
  weeks: VolumeWeek[]
}

/** The planned sessions that stand, by the class the matching gives each. */
export interface SessionCounts {
  planned: number
  done_as_planned: number
  partial: number
  exceeded: number
  missed: number
  /** Those with no class yet. */
  open: number
  /** Those that have a class. */
  judged: number
  /** Done as planned over those judged, a fraction; null when none is. */
  share: number | null
}

/** A week and the three before it, added up. */
export interface FourWeekCompliance {
  /** Of the generated weeks among the four; null when none is. */
  sessions: SessionCounts | null
  key: SessionCounts | null
  unplanned: number
  /** The four weeks' together. */
  marked: MarkedSessions
}

export interface ComplianceWeek {
  first_day: string
  last_day: string
  /** The week that holds today. */
  under_way: boolean
  /** Null for a week no plan generated. */
  sessions: SessionCounts | null
  /** The key sessions among them. */
  key: SessionCounts | null
  /** The activities of a generated week that carried no session out. */
  unplanned: number
  /** The week's workouts marked hot and at altitude. */
  marked: MarkedSessions
  four_weeks: FourWeekCompliance
}

/** How many of each week's planned sessions were done as planned. */
export interface Compliance {
  /** Today on the athlete's calendar. Null before the first sync. */
  today: string | null
  /** Oldest first. */
  weeks: ComplianceWeek[]
}

/** One of the three sports a plan can hold, which have thresholds of their own. */
export type ZonedSport = 'bike' | 'run' | 'swim'

/** The three sports together, or one alone. */
export type DistributionScopeName = 'all' | ZonedSport

/** Each zone's part of the time, as fractions. */
export interface DistributionShares {
  low: number
  moderate: number
  high: number
}

/** Why a way of counting leaves an activity out. */
export type LeftOutReason =
  /** No recording was read, and none is waited for. */
  | 'no_recording'
  | 'no_power'
  | 'no_pace'
  | 'no_laps'
  | 'no_heart_rate'
  | 'no_threshold'
  /** Its recording, or a pool swim's laps, is still to be read or worked through by a sync. */
  | 'not_worked_out'
  | 'nothing_counted'

export interface DistributionLeftOut {
  reason: LeftOutReason
  activities: number
  seconds: number
}

/** What one way of counting gives of all three sports together, or of one. */
export interface DistributionScope {
  scope: DistributionScopeName
  /** Whole seconds in each zone. */
  low: number
  moderate: number
  high: number
  /** The three added up. */
  counted_seconds: number
  /** The time of every activity of the scope, counted this way or not. */
  of_seconds: number
  /** Null when nothing was counted. */
  shares: DistributionShares | null
  /** The activities counted. */
  activities: number
  /** Those of them read against the thresholds of Intervals.icu. */
  on_intervals: number
  /** Only the reasons that left an activity out, always in the same order. */
  left_out: DistributionLeftOut[]
  /** Too little of the time was counted to read the shares by. */
  thin: boolean
}

export interface DistributionView {
  /** `all`, then the answer's `sports` in that order, zeros included. */
  scopes: DistributionScope[]
}

/** The planned seconds in each zone of a generated week's sessions that stand. */
export interface PlannedScope {
  scope: DistributionScopeName
  low: number
  moderate: number
  high: number
  seconds: number
  shares: DistributionShares
}

/** What the methodology sets for the three sports together. Nothing is judged by it. */
export interface DistributionAim {
  /** Low, moderate, high: fractions of the week's time. */
  zones: {
    zone: 'low' | 'moderate' | 'high'
    target: number
    min: number
    max: number
  }[]
  /** The two places where the aim's split falls on a bar of shares. */
  marks: number[]
}

/** A week and the three before it, added up. */
export interface FourWeekDistribution {
  power_pace: DistributionView
  heart_rate: DistributionView
  planned: PlannedScope[]
  /** The one aim the four weeks share. Exactly one of this and `no_aim` is null. */
  aim: DistributionAim | null
  no_aim: { case: 'not_one_aim'; sentence: string } | null
  /** The four weeks' together. */
  marked: MarkedSessions
  /** The server's sentence beside `heart_rate` when any of them is marked, else null. */
  heart_rate_note: string | null
}

export interface DistributionWeek {
  first_day: string
  last_day: string
  /** The week that holds today. */
  under_way: boolean
  /** The activities of any other sport, which neither way counts. */
  other: { activities: number; seconds: number }
  /** The two ways of counting the same activities, never added together. */
  power_pace: DistributionView
  heart_rate: DistributionView
  /**
   * Beside `power_pace` alone, and so is the aim. Only the scopes with planned time, a
   * sport that is not in the answer's `sports` included; empty when there are none.
   */
  planned: PlannedScope[]
  /** Of `all` alone. Exactly one of this and `no_aim` is null. */
  aim: DistributionAim | null
  no_aim: { case: 'no_plan' | 'changed' | 'gone'; sentence: string } | null
  /** The week's workouts marked hot and at altitude. */
  marked: MarkedSessions
  /** The server's sentence beside `heart_rate` when any of them is marked, else null. */
  heart_rate_note: string | null
  four_weeks: FourWeekDistribution
}

/** Where the zones meet, for the screen to say. */
export interface ZoneBoundaries {
  /** Fractions of FTP, and of threshold speed: a value on one is in the zone below it. */
  ftp_low_up_to: number
  ftp_moderate_up_to: number
  pace_low_up_to: number
  pace_moderate_up_to: number
  /** Fractions of LTHR: a value on one is in the zone above it. */
  lthr_low_under: number
  lthr_moderate_under: number
  /** Seconds per 100 m from the CSS pace, a larger one slower. */
  css_low_above_seconds: number
  css_high_under_seconds: number
}

/** The time of each week in the three zones, beside what was planned and its aim. */
export interface Distribution {
  /** Today on the athlete's calendar. Null before the first sync. */
  today: string | null
  /**
   * The sports of the three with an activity in any week read, those before the first
   * week answered included.
   */
  sports: ZonedSport[]
  boundaries: ZoneBoundaries
  /** Why no plan and no aim stand beside `heart_rate`. */
  heart_rate_no_aim: string
  /** Oldest first. */
  weeks: DistributionWeek[]
}

/** HRV in milliseconds, or resting heart rate in beats per minute, on one day. */
export interface BandedSignalDay {
  /** As recorded. Null where nothing was. */
  value: number | null
  /** The mean of the recent days ending on this one, to one decimal. Null with too few. */
  recent: number | null
  /** The usual range, to one decimal. Both null when there is none yet. */
  low: number | null
  high: number | null
  /** Judged before any rounding. */
  state: ReadinessSignal['state']
}

/** One night's sleep, in whole seconds. */
export interface SleepSignalDay {
  /** As recorded. Null where nothing was. */
  seconds: number | null
  /** The mean of the nights before. Null with too few. */
  usual: number | null
  /** The night is flagged under this. Null with `usual`. */
  short_under: number | null
  /** Judged before any rounding. */
  state: ReadinessSignal['state']
}

export interface WellnessDay {
  day: string
  hrv: BandedSignalDay
  resting_hr: BandedSignalDay
  sleep: SleepSignalDay
  /** Whether a workout of the day before is marked at altitude. */
  after_altitude: boolean
}

/** The numbers of readiness's rules, for the screen to say. */
export interface WellnessRules {
  /** The days before the one judged that make the baseline: HRV's and resting heart rate's. */
  baseline_days: number
  sleep_baseline_days: number
  /** The values any baseline needs. */
  baseline_least: number
  /** The days of the recent mean, ending on the one judged, and the values it needs. */
  recent_days: number
  recent_least: number
  /** How many standard deviations the usual range reaches each way. */
  band_deviations: number
  /** How far `short_under` is below the usual sleep. */
  sleep_shortfall_minutes: number
}

/** HRV, resting heart rate and sleep over time, with the lines readiness judges them by. */
export interface WellnessTrend {
  /** Today on the athlete's calendar. Null before the first sync. */
  today: string | null
  /** The server's label, shown wherever the signals are. */
  label: string
  /** The server's sentence for each signal, shown as sent on a day it is flagged. */
  flagged: { hrv: string; resting_hr: string; sleep: string }
  /**
   * The server's sentence for a line a day lacks, shown as sent: `baseline` for the usual
   * range or the usual sleep, `recent` for the mean of the recent days.
   */
  not_enough: { baseline: string; recent: string }
  rules: WellnessRules
  /** The server's sentence, shown as sent on a day whose `after_altitude` is true. */
  after_altitude: string
  /** Every day of the period, oldest first, those with no record included. */
  days: WellnessDay[]
}

/** A mark in the log, and what put it there: null when it is not marked. */
export interface LoggedMark {
  marked: boolean
  /**
   * hand: the athlete. check_in: heat among its reasons. number: it reaches the number the
   * athlete set in the profile.
   */
  by: 'hand' | 'check_in' | 'number' | null
}

/** A workout that counts and has at least one mark. */
export interface MarkedSession {
  activity_id: string
  day: string
  start: string
  sport: Sport
  /** Intervals.icu's finer name: VirtualRide, OpenWaterSwim, WeightTraining, ... */
  type: string
  name: string | null
  hot: LoggedMark
  at_altitude: LoggedMark
  /** In whole degrees Celsius. Null without one, as its source is. */
  temperature_c: number | null
  temperature_source: ActivityConditions['temperature_source']
  /** The mean altitude in whole metres. */
  altitude_m: number | null
}

/** The workouts marked hot or at altitude: a record, which changes no number. */
export interface ConditionsLog {
  /** Today on the athlete's calendar. Null before the first sync. */
  today: string | null
  /** The athlete's two numbers, as the profile holds them. */
  hot_from_c: number | null
  altitude_from_m: number | null
  /** The server's sentence, shown wherever the log is. */
  note: string
  /** Today included, whatever weeks were asked for. */
  hot: { days_14: number; days_28: number }
  at_altitude: { days_14: number; days_28: number }
  /** Of the weeks asked for, newest first. */
  sessions: MarkedSession[]
}

/** What one sync, or one import of the history, did. Counts of things, nothing else. */
export interface SyncCounts {
  activities_created: number
  activities_updated: number
  activities_unchanged: number
  /** No longer at Intervals.icu, so no longer counted here. */
  activities_deleted: number
  /** Activities whose records came back without usable data (spec 7.4). */
  stubs_skipped: number
  /** Those among them that came from Garmin Connect. */
  garmin_stubs: number
  wellness_created: number
  wellness_updated: number
  wellness_unchanged: number
}

export interface StreamCounts {
  /** Activities whose streams were read in this batch, and those refused. */
  fetched: number
  failed: number
  /** Activities still waiting for their streams. */
  pending: number
}

/** A batch of pool swims' laps, counted as the streams are. */
export interface LapCounts {
  /** Pool swims whose laps were read in this batch, and those refused. */
  fetched: number
  failed: number
  /** Pool swims still waiting for their laps. */
  pending: number
}

export interface ModelCounts {
  /** Activities whose numbers were worked out in this batch, and those still waiting. */
  computed: number
  pending: number
}

export interface SyncRun extends SyncCounts {
  /** Null when the streams could not be fetched this time. The sync itself went through. */
  streams: StreamCounts | null
  /** Null when the laps could not be fetched this time; they stay waiting. */
  laps: LapCounts | null
  model: ModelCounts | null
  duplicates: number
}

export interface Backfill extends SyncCounts {
  /** Activities still waiting for their streams: `POST /sync/streams` fetches them. */
  streams_pending: number
  /** Activities set aside because another copy of the same workout counts. */
  duplicates: number
}

export interface StreamsBatch extends StreamCounts {
  /** Null when another batch was fetching laps at the same moment. */
  laps: LapCounts | null
  /** Null when another batch was computing at the same moment. */
  model: ModelCounts | null
}

/** What a sync or an import refused over deletions found. Nothing was changed. */
export interface Deletions {
  /** Stored activities missing from Intervals.icu, of those stored for the days asked about. */
  gone: number
  stored: number
  /** The first and the last day it asked about, as ISO days on the athlete's calendar. */
  oldest: string
  newest: string
  /** The days of the first and the last activity gone. */
  first_gone: string
  last_gone: string
}

/**
 * The 409 of a sync or an import that would mark more activities deleted than
 * it may. Every other refusal carries `detail` alone, and no code.
 */
export interface DeletionsRefused {
  /** A fixed sentence with no full stop, to repeat as it is. */
  detail: string
  code: 'deletions'
  deletions: Deletions
}

export interface LastSync extends SyncCounts {
  /**
   * The first day of the period it asked about: 14 days before the sync before
   * it, so further back after a silence. Null for a sync from before this was
   * remembered.
   */
  oldest: string | null
}

export interface LastBackfill extends SyncCounts {
  /** When the history was last imported, as an instant. */
  at: string
  /** The first day of the period it asked about. */
  oldest: string
}

/** An account's connection to Intervals.icu (spec 5.6). The key itself is in no answer. */
export interface IntervalsConnection {
  /** Whether this account has a key the server can use: true exactly when `source` is not null. */
  connected: boolean
  /** A key saved on Settings, or the one set in the server's environment, which is the owner's. */
  source: 'typed' | 'server' | null
  /** When the typed key was saved, as an instant; null for any other source. */
  set_at: string | null
  /** Whether the server is able to store keys. */
  can_store: boolean
}

/** Activities whose records came back without usable data (spec 7.4). */
export interface EmptyRecords {
  last_sync: number
  last_backfill: number
}

/** What came of a try at Garmin's door (spec 7.5). */
export type GarminOutcome =
  'granted' | 'wrong_key' | 'refused' | 'rate_limited' | 'unreachable' | 'other'

export interface GarminTryShown {
  /** An instant, as ISO 8601 with a time zone. */
  at: string
  /** Null when the server stopped before the answer. */
  outcome: GarminOutcome | null
  /** Null when nothing was answered. */
  status_code: number | null
}

/** How a fetch from Garmin ended (spec 7.8). */
export type GarminFetchEnded =
  | 'done'
  | 'busy'
  | 'out_of_time'
  | 'rate_limited'
  | 'unauthorized'
  | 'unreachable'
  | 'other'

/** The newest fetch from Garmin (spec 7.8). */
export interface GarminFetchShown {
  /** When it began: an instant, as ISO 8601 with a time zone. */
  at: string
  /** Null for a run that did not end. */
  ended: GarminFetchEnded | null
  /** False for a run that did not end or whose list was not read: the counts say nothing. */
  counts_known: boolean
  /** The workouts Garmin lists, and what became of them. */
  listed: number
  here_already: number
  from_garmin: number
  unread: number
  waiting: number
  /** What this run alone brought: workouts, and days given a value. */
  added: number
  days_filled: number
}

/** Whether Garmin lets this server in (spec 7.5), and what its last fetch found (7.8). */
export interface GarminDoor {
  /** Of `counted`, those that were given a token. */
  granted: number
  /** Of `tries`, those that say something about the server. */
  counted: number
  /** The last 14, newest first. */
  tries: GarminTryShown[]
  /** Null before the first one. */
  fetch: GarminFetchShown | null
  /** The last day of the Garmin key. Null when the service was not told it. */
  key_ends: string | null
  /** The server's verdict on that day. Null when there is nothing to warn of. */
  key_warning: 'soon' | 'ended' | null
}

export interface SyncStatus {
  /** Whether this account has an Intervals.icu API key: `connected` of its connection. */
  configured: boolean
  /** Instants, as ISO 8601 with a time zone. */
  last_succeeded_at: string | null
  last_failed_at: string | null
  /** Why the last attempt failed; cleared by a success. */
  last_error: string | null
  last_result: LastSync | null
  last_backfill: LastBackfill | null
  streams_pending: number
  /** Activities whose streams Intervals.icu refused. */
  streams_failed: number
  /** Pool swims still waiting for their laps, and those whose laps Intervals.icu refused. */
  laps_pending: number
  laps_failed: number
  /** Activities with streams whose numbers of ours are still to be computed. */
  model_pending: number
  /** Days covered by the stored series of load, fitness, fatigue and form. */
  daily_load_days: number
  /** Activities set aside because another copy of the same workout counts. */
  duplicates: number
  /** Empty records but Garmin's. Null unless the last sync or the last import saw any. */
  strava_stubs: EmptyRecords | null
  /** The same for those that came from Garmin Connect. */
  garmin_stubs: EmptyRecords | null
  /**
   * What the last attempt found, when it was a sync refused over deletions.
   * Null otherwise; `last_error` holds its sentence either way.
   */
  refused: Deletions | null
  /** The tries at Garmin's door and the last fetch. Null for all but the owner, and while no key is set. */
  garmin: GarminDoor | null
}

/** One of the three sports of a triathlon, or everything else. */
export type Sport = 'bike' | 'run' | 'swim' | 'other'

/** Whose number a load is: ours, or Intervals.icu's until the sport has a model. */
export type LoadSource = 'ours' | 'intervals'

/** One completed activity, as a card on the Calendar shows it. */
export interface CalendarActivity {
  /** Ours. A later choice about copies names an activity by it. */
  id: string
  /** The activity's id at Intervals.icu, to find it there. Null for any other origin. */
  intervals_id: string | null
  /** An instant, as ISO 8601 with a time zone. */
  start_time: string
  sport: Sport
  /** Intervals.icu's finer name: VirtualRide, OpenWaterSwim, WeightTraining. */
  type: string
  name: string | null
  /** Moving time; the time from start to finish where the device gave none. */
  seconds: number | null
  distance_m: number | null
  /** The load the daily series counts for this activity, and whose it is. */
  load: number | null
  load_source: LoadSource | null
  /** False for a copy that is set aside because another one counts. */
  counts: boolean
  /** Shared by the copies of one workout; null for an activity with no copy. */
  duplicate_group: string | null
  /**
   * The kinds of stretch a stream check flagged in its recording, each once.
   * Which stretches they are is on the activity's own page.
   */
  flags: FlagKind[]
  /** A recent workout with no answer yet, one that has it, or neither. */
  check_in: 'asked' | 'given' | null
}

/** What a week adds up to, from its activities that count. */
export interface WeekSummary {
  activities: number
  seconds: number
  load: number
  /** Of the week's activities that bring a load, how many bring ours. */
  load_sources: { ours: number; total: number }
  /** Of all sports together on `as_of`. All four are null when the series has no day in the week. */
  fitness: number | null
  fatigue: number | null
  form: number | null
  /** The week's last day, or the last day of it the daily series reaches. */
  as_of: string | null
}

/** One of the three zones of intensity (spec 8.1). */
export type Zone = 'low' | 'moderate' | 'high'

/** Whether a zone is within its bounds by W-DIST's rule, and if not, which it misses. */
export type ZoneVerdict = 'within' | 'below_min' | 'above_max'

/** One zone's planned time in a generated week, beside the target of the week's phase. */
export interface PlannedZone {
  zone: Zone
  seconds: number
  /** Of the week's planned time. */
  share: number
  /**
   * The phase's target, min and max in the methodology file the plan was made
   * with, and the server's verdict: within, or which bound it misses, by
   * W-DIST's rule with the short week's tolerance. All four null when the
   * target is not shown.
   */
  target: number | null
  min: number | null
  max: number | null
  verdict: ZoneVerdict | null
}

/** Why a week's target is not shown: its methodology file changed, or is gone. */
export type NoTargetCase = 'changed' | 'gone'

export interface NoTarget {
  case: NoTargetCase
  sentence: string
}

export interface PlannedIntensity {
  /** Low, moderate, high. */
  zones: PlannedZone[]
  /** Null when the target is shown. */
  no_target: NoTarget | null
}

/** What a generated week's planned sessions that stand add up to. */
export interface WeekPlanned {
  sessions: number
  seconds: number
  load: number
  /** Null when the week has no planned time. */
  intensity: PlannedIntensity | null
  /** A session of it was changed by a command, skipped or deleted, as GET /plan/weeks says. */
  edited: boolean
  /**
   * The rules it broke after its newest change, as that change stored them; with no
   * change, those Generate stored with it (W-RAMP of a load the athlete typed above
   * the most).
   */
  warnings: EditViolation[]
}

/**
 * An event on its day, enough to show it and lead to its race day (step B2 of
 * stage 5). A set-aside event is not listed.
 */
export interface CalendarEvent {
  /** The goal's id, which GET /goals/{id}/race-day takes. */
  id: string
  name: string
  priority: GoalPriority
  discipline: GoalDiscipline
  /** In force: its race day answers. Past: its day is over, and it has none. */
  state: 'in_force' | 'past'
}

/** Where a day stands against the athlete's today, as the server judges it. */
export type CalendarWhen = 'past' | 'today' | 'to_come'

export interface CalendarDay {
  day: string
  when: CalendarWhen
  /**
   * The day's events that are not set aside, in force or past, by priority, A
   * first, then name. Empty on most days.
   */
  events: CalendarEvent[]
  /** The day's planned sessions by start, from its week's newest plan. */
  planned: PlanSession[]
  /** In the order they started, a copy set aside right after the one that counts. */
  activities: CalendarActivity[]
}

export interface CalendarWeek {
  first_day: string
  last_day: string
  summary: WeekSummary
  /** Null for a week no plan generated. */
  planned: WeekPlanned | null
  /** All seven, the first day of the week first. */
  days: CalendarDay[]
}

export interface Calendar {
  /** The athlete's time zone, to write start times in. Null before the first sync. */
  timezone: string | null
  /** Today on the athlete's calendar. Null before the first sync. */
  today: string | null
  /** The last day of the daily series: the day of the last sync. */
  series_last_day: string | null
  /** Every week that shares a day with the period asked for, oldest first. */
  weeks: CalendarWeek[]
  /**
   * Every pair of a planned session and the activity that carried it out of
   * which either half is on a day of the weeks answered, by the session's day,
   * start and id (spec 13.1). The other half may be on the day just outside.
   */
  matches: CalendarMatch[]
  /** The ids of the planned sessions of the weeks answered that are missed. */
  missed: string[]
  /** The ids of the activities of the weeks answered that are unplanned. */
  unplanned: string[]
  /**
   * The athlete's readiness for today, the server's verdict. Null when the
   * weeks answered do not hold the athlete's today, and before the first sync.
   */
  readiness: Readiness | null
}

/**
 * The class of a pair (spec 13.1), the server's verdict. Null only for a pair
 * with no ratio to judge by.
 */
export type MatchKind = 'done_as_planned' | 'partial' | 'exceeded'

/** What a pair's two ratios and class are, as the server worked them out. */
export interface MatchJudged {
  kind: MatchKind | null
  /** True when the activity is on the day before or after the session's. */
  adjacent: boolean
  /** The activity's time and load over the session's; null when there is none. */
  time_ratio: number | null
  load_ratio: number | null
}

/** A planned session paired with the activity that carried it out. */
export interface CalendarMatch extends MatchJudged {
  session_id: string
  session_day: string
  session_title: string
  activity_id: string
  activity_day: string
  activity_name: string | null
}

/** Readiness as a whole, the server's verdict. */
export type ReadinessState =
  'green' | 'amber' | 'red' | 'not_enough_data' | 'no_recent_data'

/** One signal of readiness: HRV, resting heart rate or sleep. */
export interface ReadinessSignal {
  signal: 'hrv' | 'resting_hr' | 'sleep'
  state: 'flagged' | 'fine' | 'not_enough_data'
}

/**
 * The athlete's readiness from HRV, resting heart rate and sleep against their
 * own usual range. Decision support, not a medical judgment.
 */
export interface Readiness {
  state: ReadinessState
  /** The day judged: today or yesterday. Null only with `no_recent_data`. */
  day: string | null
  /** True when `day` is today. */
  of_today: boolean
  /** Always the three, in the order hrv, resting_hr, sleep. */
  signals: ReadinessSignal[]
  /** The server's sentence, shown as sent. */
  sentence: string
  /** The server's label, shown wherever readiness is. */
  label: string
}

/**
 * What a stream check can flag in a recording (spec 7.4): power no rider
 * produced, a heart rate that was not read, or no samples while the athlete
 * moved on.
 */
export type FlagKind = 'power_spike' | 'hr_dropout' | 'gap'

/** A stretch of a recording that a stream check does not trust. */
export interface FlaggedStretch {
  kind: FlagKind
  /** Where it starts and ends, in seconds from the start of the recording. */
  start_seconds: number
  end_seconds: number
  /** What of ours it is left out of. Empty for a stretch that is only marked. */
  left_out_of: 'power_curve'[]
}

/** What the athlete can say about a recording and its copies (spec 7.3). */
export type CopyChoice = 'counts' | 'alone'

/** Another recording of the same workout. */
export interface ActivityCopy {
  id: string
  /** An instant, as ISO 8601 with a time zone. */
  start_time: string
  type: string
  name: string | null
  device: string | null
  /** Whether this is the recording that counts. */
  counts: boolean
}

/** One activity of an uploaded file, as it is stored now. */
export interface StoredFromFile {
  id: string
  /** The day on the athlete's calendar, which is where the Calendar shows it. */
  day: string
  /** The name the activity types have at Intervals.icu, such as Ride. */
  type: string
  /** False when this very file was already here, and nothing was written for this one. */
  created: boolean
  /** False when another recording of the workout counts. */
  counts: boolean
}

/** What an uploaded file became, one activity a sport, in the order they started. */
export interface FileStored {
  activities: StoredFromFile[]
  /** Activities still without our numbers, which the next sync works out. */
  numbers_pending: number
}

/** Where an activity came from: Intervals.icu, a file the athlete uploaded, or Garmin. */
export type ActivityOrigin = 'intervals' | 'file' | 'garmin'

/** One completed activity, as its own page shows it. */
export interface ActivityDetail {
  id: string
  /** Where it came from: Intervals.icu, a file the athlete uploaded, or Garmin. */
  origin: ActivityOrigin
  /** The activity's id at Intervals.icu, to find it there. Null for any other origin. */
  intervals_id: string | null
  /** The athlete's time zone, to write the start in. */
  timezone: string
  start_time: string
  /** The day on the athlete's calendar, which is where the Calendar shows it. */
  day: string
  sport: Sport
  type: string
  name: string | null
  /** Null where Intervals.icu does not say. */
  indoor: boolean | null
  device: string | null
  moving_seconds: number | null
  elapsed_seconds: number | null
  distance_m: number | null
  /**
   * A run's pace as recorded, in seconds per kilometre: its moving time over its distance.
   * Null on any other sport, and on a run without a moving time or a distance.
   */
  pace: number | null
  /**
   * The same run's grade-adjusted pace, in seconds per kilometre: the pace it would have
   * run on the flat for the same cost. Null where `pace` is, and on a run indoors, one
   * without a grade factor, and one whose factor is of older formulas.
   */
  grade_adjusted_pace: number | null
  average_heartrate: number | null
  /** Only power that was measured. */
  average_watts: number | null
  /** Ours, when the current formulas produced it, and Intervals.icu's own. */
  normalized_watts: number | null
  intervals_normalized_watts: number | null
  /** The load the daily series counts, whose it is, and Intervals.icu's own. */
  load: number | null
  load_source: LoadSource | null
  intervals_load: number | null
  /**
   * Intervals.icu's load from pace, the formula of a run's or a swim's load of ours; its
   * training load for those is worked out from heart rate. Null on anything but a run or a
   * swim.
   */
  intervals_pace_load: number | null
  /**
   * The FTP our load was worked out with, and whose it was: the athlete's own
   * as it holds on the ride's day, or the one Intervals.icu recorded on a day
   * none of the athlete's holds. Both null with a load that is not ours.
   */
  ftp: number | null
  ftp_source: LoadSource | null
  /**
   * A run's or a swim's stored load of ours, whichever threshold it used, and that threshold:
   * in seconds per kilometre for a run and per 100 m for a swim (the CSS), and whose it was.
   * The load counts (and is `load` too) only on the athlete's own threshold. All three null
   * on a run or a swim with no load of ours, and on a ride.
   */
  pace_load: number | null
  threshold_pace: number | null
  threshold_pace_source: LoadSource | null
  /**
   * The stored heart-rate load of ours, whichever heart rates it used, and the LTHR, maximum
   * and resting heart rate it was worked out with: the first two the athlete's own as they
   * hold on the day or the ones Intervals.icu recorded (`hr_source`), the resting heart rate
   * the wellness record's of the day. It counts (and is `load` too) only on the athlete's own
   * LTHR and maximum heart rate. Intervals.icu's heart-rate load stands beside it. All null
   * with no heart-rate load of ours.
   */
  hr_load: number | null
  load_lthr: number | null
  load_max_hr: number | null
  load_rest_hr: number | null
  hr_source: LoadSource | null
  hr_load_counts: boolean | null
  intervals_hr_load: number | null
  /** False for a copy that is set aside because another recording counts. */
  counts: boolean
  duplicate_group: string | null
  /**
   * What the athlete said about this recording: that it is the one that
   * counts, or that it is no copy of anything. Null when the rules decide.
   */
  choice: CopyChoice | null
  /** The other recordings of the same workout, the one that counts first. */
  copies: ActivityCopy[]
  /** What the stream checks flagged in the recording, in its own order. */
  flags: FlaggedStretch[]
  /** The planned session it carried out (spec 13.1); null for one with no pair. */
  planned: ActivityPlanned | null
  /** True when it is unplanned; then `planned` is null. */
  unplanned: boolean
  conditions: ActivityConditions
}

/** Whether a session is marked, hot or at altitude, and what marked it. */
export interface ConditionMark {
  marked: boolean
  /**
   * hand: the athlete marked it. check_in: heat is a reason in its check-in. number: what
   * is shown reaches the number the athlete set in the profile. Null when it is not marked.
   */
  by: 'hand' | 'check_in' | 'number' | null
  /** The athlete removed the mark while something else would put it there. */
  removed: boolean
}

/** What the athlete said of the conditions, the whole of it; null where nothing was said. */
export interface SaidConditions {
  /** True: marked. False: the mark removed. */
  hot: boolean | null
  at_altitude: boolean | null
  temperature_c: number | null
}

/** The conditions of a workout: a record, which changes no number of the training. */
export interface ActivityConditions {
  /** In whole degrees Celsius. Null without one, as its source is. */
  temperature_c: number | null
  /** Typed by the athlete, the weather record's, or the device's own warmth. */
  temperature_source: 'typed' | 'weather' | 'device' | null
  /** The mean altitude in whole metres. Null without one, and indoors. */
  altitude_m: number | null
  /** A copy set aside has neither mark, and nothing said. */
  hot: ConditionMark
  at_altitude: ConditionMark
  said: SaidConditions
}

/** Why an activity's recording is drawn or not. */
export type RecordingState = 'drawn' | 'not_fetched' | 'refused' | 'none'

/** Measured power as recorded, a flagged spike too, in whole watts. */
export interface PowerDrawn {
  mean: (number | null)[]
  /** The highest sample of each point. */
  highest: (number | null)[]
  /**
   * Where the power axis ends: the highest sample that is no spike. A point above it is
   * drawn on the edge. Null when every sample is a spike.
   */
  axis_highest: number | null
}

/** Heart rate, in whole beats per minute. */
export interface HeartRateDrawn {
  mean: (number | null)[]
  highest: (number | null)[]
}

/** A run's pace as recorded, in whole seconds per kilometre. */
export interface PaceDrawn {
  /** From each point's mean speed; null where it stood still. */
  mean: (number | null)[]
  /** From each point's highest speed. */
  fastest: (number | null)[]
  /** Where the pace axis ends on its slow side: one and a half times the pace of the seconds that moved. */
  axis_slowest: number
}

/** How a workout felt, by the server's code. */
export type Feel = 'strong' | 'good' | 'normal' | 'poor' | 'weak'

/** Why it went as it did. */
export type CheckInReason =
  | 'too_hard'
  | 'tired'
  | 'slept_badly'
  | 'ill'
  | 'short_of_food'
  | 'heat'
  | 'no_time'
  | 'pain'
  | 'equipment'

export interface RatingAnswer {
  effort: number | null
  feel: Feel | null
  /** In the order the form offers them. */
  reasons: CheckInReason[]
}

/** What the check-in's form offers, and the answer. */
export interface RatingGroup {
  effort_min: number
  effort_max: number
  feels: Feel[]
  reasons: CheckInReason[]
  /** The feels after which the form asks why. */
  reason_after: Feel[]
  /** The session was done in part, so the form asks why at once. */
  reason_at_once: boolean
  /** Null while there is none, and for a copy set aside. */
  answer: RatingAnswer | null
}

/** What was taken during a workout, either of the two. */
export interface FuelAnswer {
  /** Whole grams over the whole workout. */
  carbs_g: number | null
  gut: number | null
}

/** What was taken and how the gut felt, beside what was planned. Nothing is judged. */
export interface FuelGroup {
  carbs_min: number
  carbs_max: number
  gut_min: number
  gut_max: number
  /** Null while neither is stored, and for a copy set aside. */
  answer: FuelAnswer | null
  /** The carbohydrate over the activity's moving time, in whole grams. Null without either. */
  taken_g_per_hour: number | null
  /** What the planned session it carried out takes, as that session's page says it. Null without one. */
  target: FuelSaid | null
}

/** How the athlete said a completed workout went, and what may be said of it. */
export interface CheckIn {
  /**
   * asked: a recent workout with no answer. given: it has one. none: it has
   * none and is not asked about, and takes one all the same. set_aside: a
   * copy, which takes none. What was taken alone is no answer to how it went.
   */
  state: 'asked' | 'given' | 'none' | 'set_aside'
  /** Why it takes no answer, in the server's words. Null unless `set_aside`. */
  not_asked: string | null
  /** The groups the form draws, in order. */
  groups: ('rating' | 'fuel')[]
  rating: RatingGroup
  fuel: FuelGroup
  /** When the check-in was last changed, in UTC. Null unless `given`. */
  answered_at: string | null
  /** What the answer changes, in the server's words. Null unless `given`. */
  changes: string | null
}

/** The whole check-in, as it is sent: a group that says nothing is null, and clears what is stored. */
export interface CheckInSent {
  rating: RatingAnswer | null
  fuel: FuelAnswer | null
}

/**
 * An activity's recording, thinned for its page to draw. Every list of a drawn one is as
 * long as `seconds`, null where a point has no reading, as in a pause.
 */
export interface Recording {
  state: RecordingState
  /** Why nothing is drawn, in the server's words. Null when drawn. */
  sentence: string | null
  /** The stretches the stream checks flagged, as the detail gives them. Empty unless drawn. */
  flags: FlaggedStretch[]
  /** What one point stands for. 1 unless drawn. */
  point_seconds: number
  /** Where each point starts on the recording's clock, pauses included. */
  seconds: number[]
  /** Whole metres reached by the end of each point. */
  distance_m: (number | null)[] | null
  /** Only on a ride whose power was measured. */
  power: PowerDrawn | null
  heart_rate: HeartRateDrawn | null
  /** Only on a run. */
  pace: PaceDrawn | null
  /** Whole metres, the mean of each point. Null on a swim and indoors. */
  altitude: (number | null)[] | null
  /**
   * The gradient of the road at the distance each point reached, in whole percent, a
   * descent below 0. Null as a whole without a road to read it on; when it is not null,
   * the altitude and the distance are not either.
   */
  gradient_percent: (number | null)[] | null
  /** The whole metres a gradient is read over. Given exactly when the gradients are. */
  gradient_window_m: number | null
  /**
   * The work of the key session the activity carried out, step by step. Null unless
   * drawn, and for an activity that carried out no key session with a work step.
   */
  work: RecordingWork | null
  /**
   * The climbs of the road. Null unless drawn, on a sport other than a bike ride or a run,
   * indoors, and without a road and its altitude to look for them on.
   */
  climbs: RecordingClimbs | null
  /**
   * Whether to offer the route, which is asked for by itself and only on a press. False
   * unless drawn, indoors unless on a virtual road, in a pool, without a distance and for a
   * recording that did not come from Intervals.icu.
   */
  route_offered: boolean
}

/**
 * The line of an activity's route, north up. The lists of a drawn one are as long as each
 * other, all null at a point where the route has a hole.
 */
export interface ActivityRoute {
  state: 'drawn' | 'none' | 'not_from_intervals' | 'indoors'
  /** Why there is no route to draw, in the server's words. Null when drawn. */
  sentence: string | null
  /** What one point stands for. 1 unless drawn. */
  point_seconds: number
  /** Whole metres to the east and to the north of its own corner. Empty unless drawn. */
  east_m: (number | null)[]
  north_m: (number | null)[]
  /**
   * Where each point is, for the line on a map, to about a metre. A longitude goes past 180
   * on a route across that meridian. Both null on a virtual road, and unless drawn.
   */
  latitude_deg: (number | null)[] | null
  longitude_deg: (number | null)[] | null
  /** Whole metres from side to side and from bottom to top. Null unless drawn. */
  width_m: number | null
  height_m: number | null
  /** The first and the last point with a place: the start and the finish. Null unless drawn. */
  first_point: number | null
  last_point: number | null
  /** Whether each point here is the point of the recording's charts with the same index. */
  shares_the_points: boolean
  /**
   * The recording's climbs, in its order. Null unless the points are shared, and where no
   * climb is looked for.
   */
  climbs: RouteClimb[] | null
  /** Whether the road is a virtual one, such as Zwift's. False unless drawn. */
  virtual: boolean
}

/** One climb on the line: the points that hold its start and its top. */
export interface RouteClimb {
  first_point: number
  last_point: number
}

/** The climbs of an outdoor ride or run, and the least a climb is. */
export interface RecordingClimbs {
  /** In order. Empty when the road has none. */
  climbs: ClimbRow[]
  /** The two least numbers of the rule: whole metres, and whole percent. */
  min_length_m: number
  min_gradient_percent: number
}

/** One climb of the road, as its recording holds it. */
export interface ClimbRow {
  /** Whole seconds on the recording's clock, which its points and its flags count on. */
  starts_at: number
  ends_at: number
  /** From one to the other on the clock, a pause counted. */
  seconds: number
  /** Whole metres: its length, and the gain from its start to its top. */
  length_m: number
  gain_m: number
  /** Whole metres along the recording's distance, which `distance_m` counts on. */
  start_distance_m: number
  end_distance_m: number
  /** The gain over the length, in percent to one decimal. */
  gradient_percent: number
  /** Whole metres climbed per hour of the clock. */
  climb_rate_m_per_h: number
  /** Whole metres above the sea at its start and at its top. */
  from_altitude_m: number
  to_altitude_m: number
  /** Whole beats per minute. Null without a reading, as the two below. */
  heart_rate: number | null
  /** Whole watts; only on a ride whose power was measured. */
  power: number | null
  /** Whole seconds per kilometre; only on a run. */
  pace: number | null
  /** Whether a flagged stretch touches it. */
  flagged: boolean
}

/** The averages of one half of the steady stretch, in whole numbers. */
export interface SteadyHalf {
  power_watts: number
  heart_rate_bpm: number
}

/**
 * The steady work of a ride on the trainer: how far power over heart rate went from the
 * first half of it to the second. Everything but the state is null for an activity that
 * is no such ride, and everything but the sentence for one not measured.
 */
export interface SteadyWork {
  state: 'measured' | 'not_measured' | 'none'
  /** Why it is not measured, in the server's words. Null otherwise. */
  sentence: string | null
  /** How much power over heart rate fell, in percent to one decimal: below zero when it rose. */
  decoupling_percent: number | null
  /** Which way it went, and by how much without a sign. No change is a fall of 0. */
  direction: 'fell' | 'rose' | null
  change_percent: number | null
  /** The stretch on the recording's clock, pauses included. */
  starts_seconds: number | null
  ends_seconds: number | null
  first: SteadyHalf | null
  second: SteadyHalf | null
}

/** The work of a key session on the recording of the activity that carried it out. */
export interface RecordingWork {
  session_id: string
  /** What the work is read on, so on which chart it stands. Null when not measured. */
  channel: WorkChannel | null
  /** Why the work is not measured; null when it is. */
  unmeasured: SessionWorkUnmeasured | null
  /** Work read against a pace range: by which pace. Null on any other channel. */
  pace_read: PaceRead | null
  /** One a work step, in the order they are done. Empty when the work is not measured. */
  repeats: RepeatRow[]
  /** How many seconds a repeat's `hr_end` is the mean of. */
  hr_end_seconds: number
  /** The shortest repeat, in planned seconds, that is given a rise. */
  hr_rise_min_seconds: number
}

/**
 * One work step as the recording holds it. One not found has its place and its target,
 * and null in the rest.
 */
export interface RepeatRow {
  /**
   * Its repeat among the session's, its number in it and how many they are, from 1. All
   * three null for a work step outside a repeat.
   */
  block: number | null
  number: number | null
  of: number | null
  /** As planned; on the clock it lasts longer across a pause. */
  seconds: number
  /**
   * The two ends of the target, the smaller first: whole watts, seconds per kilometre (so
   * the faster end first) or beats per minute.
   */
  low: number
  high: number
  found: boolean
  /** Whole seconds on the recording's clock, which its points and its flags count on. */
  starts_at: number | null
  ends_at: number | null
  /** What it held, in the unit of its target. */
  held: number | null
  /** That against the target: below is less effort, so a slower pace. */
  verdict: 'below' | 'in' | 'above' | null
  /** Beats per minute at its end. */
  hr_end: number | null
  /** The beats at its end above those of the first of its repeat; below 0 when fewer. */
  hr_rise: number | null
  /** Whether a flagged stretch touches it. */
  flagged: boolean
}

/** The planned session an activity carried out, as the activity's page shows it. */
export interface ActivityPlanned extends MatchJudged {
  session_id: string
  session_day: string
  session_title: string
  /** "HH:MM" on the athlete's clock. */
  start: string
  /** The session's planned time and load. */
  seconds: number
  load: number
}

/**
 * The kinds of threshold (spec 3.1). Each sport has its own: the bike an FTP,
 * an LTHR and a maximum heart rate; the run a threshold pace, an LTHR and a
 * maximum heart rate; the swim a CSS, an LTHR and a maximum heart rate.
 */
export type ThresholdKind = 'ftp' | 'threshold_pace' | 'css' | 'lthr' | 'max_hr'

/** The bike's kinds. */
export type BikeThresholdKind = 'ftp' | 'lthr' | 'max_hr'

/** The kinds that are paces, sent as text. */
export type PaceThresholdKind = 'threshold_pace' | 'css'

/** Typed by the athlete, taken from Intervals.icu, or proposed by the athlete model. */
export type ThresholdSource = 'manual' | 'imported' | 'estimated'

/** One value the athlete confirmed. */
export interface ThresholdValue {
  /**
   * In the unit of its kind: watts for an FTP, beats per minute for a heart
   * rate, whole seconds per kilometre for a threshold pace (245 is 4:05), and
   * seconds per 100 m for a CSS, whole or half (100.5 is 1:40.5).
   */
  value: number
  /** The first day it holds, on the athlete's calendar, as YYYY-MM-DD. */
  valid_from: string
  source: ThresholdSource
  confirmed_at: string
}

/** A sport the athlete may practice: the same three a window can be for. */
export type PracticedSport = WindowSport

/** The athlete's profile (GET /athlete). Units are metric and are not collected. */
export interface Profile {
  /**
   * The athlete's time zone, as the last sync copied it from Intervals.icu's
   * profile; it is changed there. Null before the first sync.
   */
  timezone: string | null
  /** Always in the order bike, run, swim. Empty before the first sync, when there is no athlete. */
  sports: PracticedSport[]
  /**
   * The weighting of the heart-rate load: one of the two published constants,
   * or null, as it starts. Until it is set no heart-rate load of ours is
   * worked out.
   */
  hr_weighting: HrWeighting | null
  /**
   * A session counts as hot from this temperature up, in whole degrees Celsius, and as at
   * altitude from this mean altitude up, in whole metres. Null, as they start, for none.
   */
  hot_from_c: number | null
  altitude_from_m: number | null
}

/** The two published constants of the heart-rate load (Banister's TRIMP). */
export type HrWeighting = 1.67 | 1.92

/**
 * The sports practiced, the heart-rate weighting and the two numbers of the
 * conditions, all always sent, and nothing else (PUT /athlete). The server checks them.
 */
export interface ProfileSent {
  /** One to three of bike, run and swim, each once. */
  sports: PracticedSport[]
  /** Null for none. */
  hr_weighting: HrWeighting | null
  /** Whole numbers, or null for none. */
  hot_from_c: number | null
  altitude_from_m: number | null
}

/** One threshold: what holds today, and what held before. */
export interface ThresholdOf {
  sport: PracticedSport
  kind: ThresholdKind
  /** What a value may be at all, in the unit of its value. A confirmation outside them is refused. */
  lowest: number
  highest: number
  /** Null while nothing was confirmed. */
  in_force: ThresholdValue | null
  /** The values that held before it, the latest first. */
  earlier: ThresholdValue[]
}

export interface Thresholds {
  /**
   * Today on the athlete's calendar: the last day a value may hold from. Null
   * before the first sync, when there is no athlete to hold a threshold.
   */
  today: string | null
  /**
   * Always all nine, in this order: the bike's FTP, LTHR and maximum heart
   * rate, the run's threshold pace, LTHR and maximum heart rate, the swim's
   * CSS, LTHR and maximum heart rate.
   */
  thresholds: ThresholdOf[]
}

/** The thresholds as they are after a confirmation, and what it changed at once. */
export interface ThresholdsConfirmed extends Thresholds {
  /**
   * How many activities had their load worked out again by this confirmation:
   * those the bike's FTP reaches whose load, or the FTP behind it, changed.
   * Zero for any other threshold.
   */
  loads_changed: number
}

/** What every confirmation holds, whatever its kind. */
interface ConfirmationOf {
  sport: PracticedSport
  /** The first day it holds; today on the athlete's calendar when left out. */
  valid_from?: string
  /**
   * Our estimate only for the bike's FTP, and only while it is the FTP the
   * rides give: otherwise the server refuses it and writes nothing.
   */
  source: ThresholdSource
}

/**
 * A value the athlete confirms. A watt or a heart rate is sent as a number in
 * `value`; a pace as the athlete wrote it, in `pace` (`4:05`, or `1:40.5` for
 * a CSS), which the server reads. A pair the sport has not, or the other
 * field, is refused.
 */
export type ThresholdConfirmation =
  | (ConfirmationOf & {
      kind: Exclude<ThresholdKind, PaceThresholdKind>
      value: number
      pace?: never
    })
  | (ConfirmationOf & {
      kind: PaceThresholdKind
      pace: string
      value?: never
    })

/** A 400 m and a 200 m test time (POST /athlete/thresholds/css-from-test). Not kept. */
export interface CssTestTimes {
  /** As the athlete writes it, like `6:40`: the server reads it. */
  time_400m: string
  /** Like `3:10`. */
  time_200m: string
}

/** The CSS two test times give. Nothing holds until the athlete confirms it. */
export interface CssFromTest {
  /** Seconds per 100 m, whole or half, worked out by the server (spec 8.4). */
  css: number
}

export interface IntervalsThreshold {
  sport: PracticedSport
  kind: ThresholdKind
  /** In the unit of `ThresholdValue.value`: a pace in whole seconds per kilometre or per 100 m. */
  value: number
}

/** What Intervals.icu holds now. Nothing here holds in the application until confirmed. */
export interface IntervalsThresholds {
  /** True when the bike's FTP is the one Intervals.icu keeps for the trainer. */
  indoor_ftp: boolean
  /**
   * Only what Intervals.icu holds, in the order of `Thresholds.thresholds`,
   * and never a pace outside its bounds.
   */
  thresholds: IntervalsThreshold[]
}

/**
 * What the athlete model makes of a threshold against the one in force
 * (spec 8.2). Never more than a proposal: nothing changes until confirmed.
 */
export type ProposalVerdict =
  'no_estimate' | 'candidate' | 'proposed' | 'unsupported' | 'in_line' | 'below'

/** The highest power held for one duration, and the day of the ride that held it. */
export interface ProposalEffort {
  seconds: number
  watts: number
  /** As YYYY-MM-DD. */
  day: string
}

/** The best 20 minutes of the period, and the ride that held them. */
export interface BestTwentyMinutes {
  watts: number
  day: string
  /** Our id of the ride: its page is /calendar/activity/{id}. */
  activity_id: string
  name: string | null
}

/** A second reading of the curve: the critical power of the efforts from 3 to 15 minutes. */
export interface ProposalCrossCheck {
  critical_power: number
  /** (critical power - estimate) / estimate, with the unrounded estimate. */
  difference: number
  /** How far below the estimate it may be and still support it. Above, by any amount. */
  tolerance: number
  supports: boolean
  /** The efforts that entered the fit, shortest first. */
  efforts: ProposalEffort[]
}

/** The FTP the rides show: a share of the best 20 minutes. */
export interface ProposalEstimate {
  /** Whole watts: what confirming it would store. */
  value: number
  /** Unrounded. */
  watts: number
  /** The share of the best 20 minutes it is. */
  share: number
  best: BestTwentyMinutes
  /** (value - FTP in force) / FTP in force. Null when no FTP is in force. */
  difference: number | null
  /** How far from the FTP in force, either way, it is still in line with it. */
  margin: number
  /** Null when fewer than two of its durations are there. */
  cross_check: ProposalCrossCheck | null
}

/**
 * The FTP the rides show from shorter efforts: a share of the critical power
 * of the efforts from 3 to 15 minutes (step A5 of stage 5).
 */
export interface ProposalShorterEstimate {
  /** Whole watts: what confirming it would store. */
  value: number
  /** Unrounded. */
  watts: number
  /** The share of the critical power it is. */
  share: number
  /** Of the fit, in watts. */
  critical_power: number
  /** (value - FTP in force) / FTP in force. Null when no FTP is in force. */
  difference: number | null
  /** How far from the FTP in force, either way, it is still in line with it. */
  margin: number
  /** The efforts that entered the fit, shortest first. */
  efforts: ProposalEffort[]
  /** What it assumes, a fixed sentence for the screen to repeat. */
  assumes: string
}

/** Which estimate a verdict rests on. */
export type ProposalBasis = 'twenty_minutes' | 'shorter_efforts'

/** What the athlete model makes of one threshold. */
export interface ThresholdProposal {
  sport: 'bike'
  kind: 'ftp'
  verdict: ProposalVerdict
  /**
   * Which estimate the verdict rests on: `twenty_minutes` (`estimate`) or
   * `shorter_efforts` (`shorter`). Null when there is neither.
   */
  basis: ProposalBasis | null
  /** The value that holds today, which the estimate is held against. */
  in_force: number | null
  /** The period the estimate is taken from: the last 90 days, as YYYY-MM-DD. */
  first_day: string
  last_day: string
  /** Rides of the period whose curves were read. */
  rides: number
  /** Rides of the period still waiting for their streams or their numbers. */
  waiting: number
  /** Null when no ride of the period reaches 20 minutes. */
  estimate: ProposalEstimate | null
  /**
   * Null when the efforts from 3 to 15 minutes are too few, or too close
   * together, for their fit to stand alone.
   */
  shorter: ProposalShorterEstimate | null
}

/**
 * What the runs make of the run's threshold pace against the one in force
 * (step A2 of stage 5): no fit stands, a candidate with none in force, a
 * faster pace (the only proposal), in line with it, or slower.
 */
export type RunProposalVerdict =
  'no_fit' | 'candidate' | 'faster' | 'in_line' | 'slower'

/** Why no fit stands: its case. The sentence for the screen is `why`. */
export type RunNoFit =
  | 'no_efforts'
  | 'too_few_durations'
  | 'shortest_too_long'
  | 'longest_too_short'
  | 'not_above_zero'

/** The furthest distance covered in one duration, hills corrected, and the day of the run. */
export interface RunProposalEffort {
  duration_seconds: number
  distance_m: number
  /** As YYYY-MM-DD. */
  day: string
}

/**
 * What the runs show for the run's threshold pace, from the athlete's best
 * efforts (step A2 of stage 5). Never more than a proposal. Paces are whole
 * seconds per kilometre.
 */
export interface RunThresholdProposal {
  sport: 'run'
  kind: 'threshold_pace'
  verdict: RunProposalVerdict
  /** What taking it would store. Null when no fit stands. */
  pace_s_per_km: number | null
  /** The threshold pace that holds today. Null when none does. */
  in_force_s_per_km: number | null
  /** (pace - in force) / in force: below zero for a faster pace. Null without both. */
  difference: number | null
  /** How far from the pace in force, either way, it is still in line with it. */
  margin: number
  /** The period: the last 90 days, as YYYY-MM-DD. */
  first_day: string
  last_day: string
  /** Outdoor runs of the period whose efforts were read. */
  runs: number
  /** Outdoor runs of the period still waiting for their streams or their numbers. */
  waiting: number
  /** The best efforts of the period from 3 to 30 minutes, shortest first. */
  efforts: RunProposalEffort[]
  /** Why no fit stands, with the verdict no_fit: its case and its fixed sentence. */
  no_fit: RunNoFit | null
  why: string | null
  /** What it assumes, a fixed sentence for the screen to repeat. */
  assumes: string
}

/**
 * What the pool swims make of the swim's CSS against the one in force (step
 * A4 of stage 5): none stands, a candidate with none in force, a faster CSS
 * (the only proposal), in line with it, or slower.
 */
export type SwimProposalVerdict =
  'no_fit' | 'candidate' | 'faster' | 'in_line' | 'slower'

/** Why no CSS stands: its case. The sentence for the screen is `why`. */
export type SwimNoFit =
  | 'no_400'
  | 'no_200'
  | 'too_alike'
  | 'not_slower'
  | 'too_far_apart'
  | 'out_of_bounds'

/** The fastest lap of one of the test's distances, and the day of its pool swim. */
export interface SwimProposalLap {
  /** 400 or 200. */
  distance_m: number
  /** Its moving time in whole seconds. */
  moving_seconds: number
  /** As YYYY-MM-DD. */
  day: string
}

/**
 * What the pool swims show for the swim's CSS, from the fastest 400 m and
 * 200 m laps of the last 90 days by the CSS test's formula (step A4 of stage
 * 5). Never more than a proposal. A CSS is in seconds per 100 m, whole or half.
 */
export interface SwimThresholdProposal {
  sport: 'swim'
  kind: 'css'
  verdict: SwimProposalVerdict
  /** What taking it would store. Null when none stands. */
  css_s_per_100m: number | null
  /** The CSS that holds today. Null when none does. */
  in_force_s_per_100m: number | null
  /** (css - in force) / in force: below zero for a faster CSS. Null without both. */
  difference: number | null
  /** How far from the CSS in force, either way, it is still in line with it. */
  margin: number
  /** The period: the last 90 days, as YYYY-MM-DD. */
  first_day: string
  last_day: string
  /** Pool swims of the period whose laps were read. */
  swims: number
  /** Pool swims of the period still waiting for their laps. */
  waiting: number
  /** The fastest 400 m lap, then the fastest 200 m lap, each only where there is one. */
  laps: SwimProposalLap[]
  /** Why no CSS stands, with the verdict no_fit: its case and its fixed sentence. */
  no_fit: SwimNoFit | null
  why: string | null
  /** What it assumes, a fixed sentence for the screen to repeat. */
  assumes: string
}

export interface ThresholdProposals {
  /** Today on the athlete's calendar: the day the period ends. Null before the first sync. */
  today: string | null
  /**
   * The bike's FTP, then the run's threshold pace, then the swim's CSS, told
   * apart by `kind`. Empty before the first sync.
   */
  proposals: (
    ThresholdProposal | RunThresholdProposal | SwimThresholdProposal
  )[]
}

/** Worked out by the server when read: never by the frontend. */
export type GoalState = 'in_force' | 'past' | 'set_aside'

export type GoalPriority = 'A' | 'B' | 'C'

/** The disciplines of an event. */
export type GoalDiscipline = 'cycling' | 'running' | 'swimming' | 'triathlon'

/** The named formats of a triathlon. */
export type NamedTriathlonFormat = 'sprint' | 'olympic' | 'half' | 'full'

/** The formats of a triathlon: a named one, or custom distances per leg. */
export type TriathlonFormat = NamedTriathlonFormat | 'custom'

/** A triathlon's three legs, in kilometres. */
export interface TriathlonLegs {
  swim_km: number
  bike_km: number
  run_km: number
}

/** A named format of a triathlon and its legs, from the server's table. */
export interface TriathlonFormatLegs extends TriathlonLegs {
  id: NamedTriathlonFormat
}

/** The thresholds a marker goal may raise: the bike's FTP, the run's threshold pace, the swim's CSS. */
export type GoalMarker = 'ftp' | 'threshold_pace' | 'css'

/** What the athlete trains for: a stored event or marker goal, or the base when none is in force. */
export interface Goal {
  /** Null for the base, which is no stored row. */
  id: string | null
  type: 'event' | 'marker' | 'base'
  state: GoalState
  /** Null for a marker goal, named by its threshold, and the base. */
  name: string | null
  /** Null for a marker goal and the base. */
  discipline: GoalDiscipline | null
  /**
   * Set by the server, in the order bike, run, swim; a marker goal's one sport,
   * that of its threshold; for the base, the profile's sports.
   */
  sports: ('bike' | 'run' | 'swim')[]
  /** A triathlon's format and legs; null for any other discipline and the base. */
  format: TriathlonFormat | null
  legs: TriathlonLegs | null
  /**
   * The day of the event, on the athlete's calendar, as YYYY-MM-DD; a marker
   * goal's day, which names its test week. Null for the base.
   */
  date: string | null
  /** For a triathlon, its three legs added up. */
  distance_km: number | null
  /** Hours without a leading zero and two digits of minutes: "5:30". */
  duration: string | null
  priority: GoalPriority | null
  /** How many lighter days a B event has just before its day; null for an A or a C event and the base. */
  light_days: number | null
  /** Set aside, its day not passed, and no goal of either kind in force: the server says so. */
  can_take_back: boolean
  /** The goal's sports the profile does not name, in the order bike, run, swim; empty for the base. */
  not_practiced: ('bike' | 'run' | 'swim')[]
  /** A marker goal's threshold; null for an event and the base, as are the fields below. */
  marker: GoalMarker | null
  /** Its target as stored: watts, whole seconds per kilometre, or seconds per 100 m whole or half. */
  target: number | null
  /** How many weeks its focus block lasts, ending with its test week. */
  focus_weeks: number | null
  /** Worked out by the server: the block's first day and the test week's days, as YYYY-MM-DD. */
  block_first_day: string | null
  test_week_first_day: string | null
  test_week_last_day: string | null
  /** The athlete's own value in force today for the marker, in the target's unit; null when none. */
  threshold_now: number | null
  /** The server's verdict: the threshold now at or past the target; null without either. */
  reached: boolean | null
  /**
   * For a goal in force, why the plan of the week Generate makes now does not
   * plan it yet: the server's fixed sentence, with its full stop. Null when it
   * is planned or there is nothing to say, for an earlier goal and the base.
   */
  not_planned_yet: string | null
  /**
   * For the marker goal a plan with an A event reads, what its test week is in
   * the plan towards that event: the server's fixed sentence, with its full
   * stop. Null when there is nothing to say, for an event, an earlier goal and
   * the base.
   */
  test_week_note: string | null
}

export interface GoalRange<T> {
  min: T
  max: T
}

/** What may be sent at all. Outside them the server refuses with a fixed sentence. */
export interface GoalBounds {
  /** Every distance and leg but a swim's. */
  distance_km: GoalRange<number>
  /** A swimming event's distance and a custom triathlon's swim leg. */
  swim_km: GoalRange<number>
  duration: GoalRange<string>
  name_length: GoalRange<number>
  /** The lighter days a B event may have, and how many it has when none is said. */
  light_days: GoalRange<number> & { default: number }
  /** The lengths of a marker goal's focus block, and its length when none is said. */
  focus_weeks: GoalRange<number> & { default: number }
  /** Each threshold a marker goal may raise, its sport and its target's bounds, in the target's unit. */
  markers: {
    marker: GoalMarker
    sport: 'bike' | 'run' | 'swim'
    lowest: number
    highest: number
  }[]
}

/** The day a marker goal's form starts from for one length of block. */
export interface GoalTestDay {
  focus_weeks: number
  /** As YYYY-MM-DD: the last day of a block of that length counted from next week. */
  date: string
}

export interface Goals {
  /** Today on the athlete's calendar, as YYYY-MM-DD. Null before there is an athlete. */
  today: string | null
  /** The latest day an event may be on. Null before there is an athlete. */
  last_day: string | null
  bounds: GoalBounds
  /** The named formats of a triathlon, in the order sprint, olympic, half, full. */
  formats: TriathlonFormatLegs[]
  /**
   * Every goal in force, events and marker goals together, earliest day first
   * (step 17 of stage 3). Empty when none is, and before there is an athlete.
   */
  in_force: Goal[]
  /** The base when no goal is in force; null while one is, and before there is an athlete. */
  base: Goal | null
  /**
   * Past and set-aside goals of both kinds, latest day first, then latest
   * created first. A goal in force is never listed here.
   */
  earlier: Goal[]
  /** For each length of a marker goal's block, shortest first, the day its form starts from. */
  test_days: GoalTestDay[]
}

/**
 * An event the athlete sets (POST /goals). The server checks every field, and
 * reads no format or legs for a single sport, and for a triathlon no distance,
 * and legs only for a custom format.
 */
export interface EventSent {
  type: 'event'
  name: string
  discipline: GoalDiscipline
  /** As YYYY-MM-DD. */
  date: string
  format?: TriathlonFormat | null
  /** Each leg in kilometres, or null. */
  legs?: {
    swim_km: number | null
    bike_km: number | null
    run_km: number | null
  } | null
  distance_km: number | null
  /** Hours and minutes, like "5:30"; null when not given. */
  duration: string | null
  /** "A" when left out. */
  priority?: GoalPriority
  /** A B event's lighter days; read for a B event alone, left out or null being the server's default. */
  light_days?: number | null
}

/** An event as the athlete changes it (PUT /goals/{id}): set aside, or taken back. */
export interface EventChanged extends EventSent {
  status: 'active' | 'set_aside'
}

/**
 * A marker goal the athlete sets (POST /goals). The server checks every field.
 * An FTP's target is sent as `target`, a number; a threshold pace's or a CSS's
 * as `target_pace`, text; the other is left out, and both for no target.
 */
export interface MarkerSent {
  type: 'marker'
  marker: GoalMarker
  /** As YYYY-MM-DD: the day that names the test week. */
  date: string
  /** 6, 7 or 8; left out or null is the server's default. */
  focus_weeks?: number | null
  target?: number | null
  target_pace?: string | null
}

/** A marker goal as the athlete changes it (PUT /goals/{id}): set aside, or taken back. */
export interface MarkerChanged extends MarkerSent {
  status: 'active' | 'set_aside'
}

/** The days of the week as the API names them. A week is answered Monday first. */
export type Weekday = 'mon' | 'tue' | 'wed' | 'thu' | 'fri' | 'sat' | 'sun'

/** A sport a window can be for. */
export type WindowSport = 'bike' | 'run' | 'swim'

/** A stretch of a day when the athlete can train, on their own clock. */
export interface AvailabilityWindow {
  /** "HH:MM", 24 hours, two digits each. */
  start: string
  end: string
  /** In the order bike, run, swim. Null: any sport. */
  sports: WindowSport[] | null
}

export interface AvailabilityDay {
  day: Weekday
  /** Ordered by start. Empty: the athlete cannot train that day. */
  windows: AvailabilityWindow[]
}

/** What may be sent at all. Outside them the server refuses with a fixed sentence. */
export interface AvailabilityBounds {
  weekly_hours_max: GoalRange<number>
  window_minutes_min: number
  windows_per_day_max: number
}

/** The weekly template of windows and the limits on the week. */
export interface Availability {
  /** The athlete's time zone, whose clock the windows are on. Null before there is an athlete. */
  timezone: string | null
  /** Always the seven days, Monday first. */
  week: AvailabilityDay[]
  /** 2 until the athlete says otherwise. */
  max_sessions_per_day: 1 | 2
  /** In half hours. Null: the windows are the limit. */
  weekly_hours_max: number | null
  /** The lengths of the template's windows added up, worked out by the server. */
  windows_seconds: number
  bounds: AvailabilityBounds
}

/** The whole week and its limits (PUT /availability). The server checks every field. */
export interface AvailabilitySent {
  /** Each of the seven days once. */
  week: AvailabilityDay[]
  max_sessions_per_day: 1 | 2
  weekly_hours_max: number | null
}

/** One day of the calendar with windows of its own, in place of the template's. */
export interface AvailabilityOverride {
  /** As YYYY-MM-DD, on the athlete's calendar. */
  date: string
  /** Ordered by start. Empty: the athlete cannot train that day. */
  windows: AvailabilityWindow[]
}

/** The single days set from today on (GET /availability/overrides). */
export interface AvailabilityOverrides {
  /** Today on the athlete's calendar: the first day that may be set. Null before there is an athlete. */
  today: string | null
  /** The latest day that may be set. Null before there is an athlete. */
  last_day: string | null
  /** From today on, oldest first. */
  overrides: AvailabilityOverride[]
}

/** The windows of one day (PUT /availability/overrides/{date}). The server checks them. */
export interface AvailabilityOverrideSent {
  /** Empty: the athlete cannot train that day. */
  windows: AvailabilityWindow[]
}

/** Where easy rides go. */
export type EasyRides = 'trainer' | 'outdoor'

/**
 * A kind of brick: two or three sessions back to back in one window, in race
 * order (spec 3.4).
 */
export type BrickKind = 'bike_run' | 'swim_bike' | 'swim_run' | 'swim_bike_run'

/** The brick days: a weekday and the kind picked for it, Monday first. */
export type Bricks = Partial<Record<Weekday, BrickKind>>

/** The athlete's preferences for planning. */
export interface Preferences {
  /** Whether there is an athlete to hold them yet. */
  athlete: boolean
  /** Null: no preference. */
  long_ride_day: Weekday | null
  rest_day: Weekday | null
  /** "trainer" until the athlete says otherwise. */
  easy_rides: EasyRides
  /** Null: no preference. Nothing plans by it before step 9 of stage 3. */
  long_run_day: Weekday | null
  /** Empty when none. Nothing plans by them yet. */
  bricks: Bricks
  /**
   * The athlete's own split: each sport's share of a week's planned time, in
   * whole percent, in the order bike, run, swim. Null when none. Generate plans
   * by it when it names exactly the plan's sports.
   */
  split: SplitShare[] | null
  /**
   * Whether a split is stored and names exactly the sports of the profile,
   * which are the sports Generate plans. False with none stored.
   */
  split_read: boolean
  /** What a split is held to, for the form's words. */
  split_rules: SplitRules
  /**
   * What the form starts from when there is no split, in the order bike, run,
   * swim; empty before the first sync. The server's, worked out from the
   * profile's sports.
   */
  split_start: SplitShare[]
  /**
   * The double threshold days, Monday first, each once; empty when none.
   * They are kept whatever methodology is chosen, and a plan reads them only
   * on a file that plans double threshold days.
   */
  doubles: Weekday[]
  /**
   * Whether the methodology chosen in Settings, as installed, plans double
   * threshold days. False with none chosen, with one no longer installed, and
   * before the first sync.
   */
  doubles_offered: boolean
}

/** A sport's share of the athlete's own split, in whole percent. */
export interface SplitShare {
  sport: PracticedSport
  percent: number
}

/** A share is a multiple of `step` percent and at least `least`; the shares add up to 100. */
export interface SplitRules {
  step: number
  least: number
}

/** The preferences as sent (PUT /preferences). The server checks them. */
export interface PreferencesSent {
  long_ride_day: Weekday | null
  rest_day: Weekday | null
  easy_rides: EasyRides
  /**
   * The server takes a body without it as none. The screen always sends it,
   * the stored value when the run is not practiced, so a save never clears it.
   */
  long_run_day: Weekday | null
  /**
   * The server takes a body without them as none. The screen always sends
   * them, the stored ones when the part is hidden, so a save never clears them.
   */
  bricks: Bricks
  /**
   * Each sport and its share, in percent; null for none. The server takes a
   * body without it as none. The screen always sends the stored split back,
   * so a save never clears it.
   */
  split: Partial<Record<PracticedSport, number>> | null
  /**
   * The double threshold days. The server takes a body without them as none.
   * The screen always sends them, the stored ones when the part is hidden, so
   * a save never clears them.
   */
  doubles: Weekday[]
}

/** The sports a methodology may name (spec 9.2). */
export type MethodologySport = 'bike' | 'run' | 'swim'

/** Where a session of a methodology is done, each sport its own (spec 9.2). */
export type MethodologyEnvironment =
  'trainer' | 'outdoor' | 'treadmill' | 'pool' | 'open_water'

/** A methodology installed, in a few words. */
export interface MethodologySummary {
  id: string
  name: string
  version: number
  summary: string
  sports: MethodologySport[]
  /** What the file is meant for; null for a file meant for anything. */
  meant_for: MethodologyMeantFor | null
}

/** The methodologies installed and the athlete's choice (GET /methodologies). */
export interface Methodologies {
  /** Whether there is an athlete to choose yet. */
  athlete: boolean
  /** The id of an installed methodology, or null when none is chosen. */
  chosen: string | null
  /** The id chosen before when it is no longer installed; `chosen` is then null. */
  gone: string | null
  /** By name, then by id. */
  installed: MethodologySummary[]
  /**
   * The server's warning when the methodology chosen is not meant for the goal
   * of the week Generate makes now; null when there is nothing to say.
   */
  not_meant_for_goal: string | null
}

/** The choice as sent (PUT /methodologies/chosen). The server checks it. */
export interface MethodologyChoice {
  id: string
}

/** A published work that backs some of a methodology's numbers. */
export interface MethodologySource {
  title: string
  author: string
  year: number | null
  url: string | null
  /** Which numbers of the file it backs. */
  supports: string
}

/** The shares of the week's time in one zone, as fractions of 0 to 1. */
export interface ZoneShares {
  target: number
  min: number
  max: number
}

export interface MethodologyDistribution {
  basis: 'time_in_zone'
  low: ZoneShares
  moderate: ZoneShares
  high: ZoneShares
  /** Under this much planned time a week, the shares may miss by the tolerance. */
  short_week_under_seconds: number
  short_week_tolerance_seconds: number
}

export interface SportMax {
  sport: MethodologySport
  max: number
}

/**
 * That a file plans double threshold days: its two bounds and the block's own
 * sentence, which the screens show as sent.
 */
export interface MethodologyDoubleDays {
  per_week_max: number
  /** Whole hours from the end of the day's first session to the start of its second. */
  hours_between_min: number
  sentence: string
}

export interface MethodologyKeySessions {
  per_week_min: number
  per_week_max: number
  per_sport_max: SportMax[]
  /** Null for a file that plans no double threshold day. */
  double_days: MethodologyDoubleDays | null
}

/** What a methodology file is meant for (long distance, stage 3). */
export interface MethodologyMeantFor {
  discipline: GoalDiscipline
  /** In the order sprint, olympic, half, full; null when it names none. */
  formats: NamedTriathlonFormat[] | null
  /** The server's sentence. */
  sentence: string
}

export interface MethodologyTemplate {
  id: string
  name: string
  description: string
  /** A key session, or an easy one that fills the week. */
  kind: 'key' | 'fill'
  sport: MethodologySport
  environment: MethodologyEnvironment
  category: 'low' | 'moderate' | 'high'
  /**
   * The sentence of a key template's heart rate ceiling; null for a template
   * without one and for every fill template.
   */
  hr_ceiling: string | null
  /**
   * The triathlon format a key template is for; null for one of every distance
   * and for every fill template.
   */
  distance: NamedTriathlonFormat | null
  /** A key template that is its sport's long session in a week that takes it. */
  long: boolean
}

export interface LongSessionShare {
  sport: MethodologySport
  /** The most of the week's time the long session may take, 0 to 1. */
  max_share_of_week: number
}

export interface MethodologyRule {
  rule: string
  /** The check of spec 11.1 it bounds. */
  invariant: string
  sentence: string
}

export type PhaseName = 'base' | 'build' | 'peak' | 'taper'

export interface MethodologyPhase {
  name: PhaseName
  low: ZoneShares
  moderate: ZoneShares
  high: ZoneShares
  per_week_min: number
  per_week_max: number
  /** The sentence of the phase's load progression. */
  progression: string
  /** The phase's double threshold days; null for a phase whose file plans none. */
  double_days: MethodologyDoubleDays | null
  /**
   * How many weeks a build or a peak lasts; null for a phase with no length of
   * its own: the base takes what remains, and the taper lasts its progression.
   */
  weeks: number | null
  /**
   * The phase's own key templates, in the file's order, when they are not the
   * base's; null when it takes the base's.
   */
  key_templates: MethodologyTemplate[] | null
}

/** What an installed methodology holds (GET /methodologies/{id}). */
export interface MethodologyDetail {
  id: string
  name: string
  version: number
  summary: string
  sports: MethodologySport[]
  /** What the file is meant for; null for a file meant for anything. */
  meant_for: MethodologyMeantFor | null
  /** SHA-256, in hex, of the file's bytes. */
  sha256: string
  sources: MethodologySource[]
  distribution: MethodologyDistribution
  key_sessions: MethodologyKeySessions
  /** Key templates first, then fill templates, each in the file's order. */
  templates: MethodologyTemplate[]
  long_session: LongSessionShare[]
  /** The sentence of the load progression. */
  progression: string
  /** In the file's order. */
  rules: MethodologyRule[]
  /** Only the phases the file has, in the order base, build, peak, taper. */
  phases: MethodologyPhase[]
}

/** The week Generate would make now. */
export interface NextWeek {
  week_start: string
  week_end: string
  /** It already has a generated week: Generate would replace it. */
  planned: boolean
  /** It is planned and its generated week was changed by hand; false when it is not planned. */
  edited: boolean
}

/** What can still stand in the way of Generate. */
export type MissingCase =
  | 'stale_sync'
  | 'no_ftp'
  | 'no_lthr'
  | 'no_threshold_pace'
  | 'no_css'
  | 'no_window'
  | 'no_run_window'
  | 'no_swim_window'
  | 'no_methodology'

/** What still stands in the way of Generate, with its fixed sentence. */
export interface Missing {
  case: MissingCase
  sentence: string
}

/** The methodology file a plan was made with. */
export interface PlanMethodology {
  id: string
  /** Null when the file is no longer installed. */
  name: string | null
  installed: boolean
  /** The installed file is not the one the plan was made with. */
  changed: boolean
}

/** An A event: the one the plan's outline counts back from, or a later one it does not plan yet. */
export interface PlanEvent {
  name: string
  day: string
}

/** An event a plan read besides its own A event, as its copy holds it. */
export interface PlanEventDay {
  day: string
  priority: GoalPriority
  /** How many days just before a B event's day are lighter days; 0 for a C event. */
  light_days: number
}

export interface PlanPhase {
  name: PhaseName
  /** Both included. */
  first_day: string
  last_day: string
  /** The fixed sentence of a phase in which no week can be built; else null. */
  no_week: string | null
  /** The sport of the marker goal's focus block on this phase, only ever a base; null for none. */
  focus: PlannedSport | null
}

/**
 * The marker goal a plan read, as its copy holds it, with the days its rules
 * give. Nothing of a target: the plan does not read one.
 */
export interface PlanMarkerGoal {
  marker: GoalMarker
  sport: PlannedSport
  /** The Monday the focus block starts. */
  block_first_day: string
  /** The test week, both included. */
  test_week_first_day: string
  test_week_last_day: string
}

/** A build, a recovery or a taper week. */
export type WeekKind = 'build' | 'recovery' | 'taper'

/** What gave a week its target load: `brief` when the week's brief set it. */
export type SetBy = 'progression' | 'ramp' | 'ceiling' | 'brief'

/** A week of a plan's outline. */
export interface PlanWeek {
  week_start: string
  week_end: string
  phase: PhaseName
  kind: WeekKind
  planned_days: number
  target_load: number
  set_by: SetBy
  /** The week this plan generated: its first. */
  generated: boolean
}

/** What a plan was made from, as its copy of the inputs holds it. */
export interface MadeFrom {
  /**
   * The week's thresholds: those of the newest "Apply thresholds" of the plan's
   * week not reverted, else the plan's own. The bike's FTP and LTHR, null in a
   * plan without the bike; the run's threshold pace in seconds per kilometre
   * and the swim's CSS in seconds per 100 m, each null unless the week's
   * thresholds hold it.
   */
  ftp: number | null
  lthr: number | null
  threshold_pace: number | null
  css: number | null
  /**
   * The run's LTHR in beats per minute, which only a run's heart rate ceiling
   * reads; null unless the week's thresholds hold one.
   */
  run_lthr: number | null
  /**
   * The five thresholds above are those of an "Apply thresholds" that stands,
   * not the plan's own, as the server says it.
   */
  thresholds_applied: boolean
  reference_load: number
  fitness: number
  series_last_day: string | null
  /**
   * The athlete's own split the plan was made with, in the order bike, run,
   * swim; null when it was made with none.
   */
  own_split: BriefPercent[] | null
  /**
   * On the last day of the plan's generated week, a threshold the plan is made
   * with (the bike's FTP and LTHR, the run's threshold pace, the swim's CSS, by
   * the plan's sports, and the run's LTHR for a plan that read it), as the
   * thresholds stand now, is not the one of the week's thresholds: those of the
   * newest "Apply thresholds" not reverted, else the plan's.
   */
  thresholds_changed: boolean
  /**
   * The event the plan was made for (its name and day, or none) is not the event
   * Generate would read now for the plan's week; an event whose day has passed is
   * not a change.
   */
  event_changed: boolean
  /**
   * The marker goal the plan read (its marker, day and block's weeks, or none)
   * is not the one Generate would read now for the plan's week; a goal whose
   * test week has passed is not a change.
   */
  goal_changed: boolean
  /**
   * The triathlon format the plan was made for, whose key templates it took;
   * null for a plan of no distance.
   */
  distance: NamedTriathlonFormat | null
  /**
   * What the weekly rules did to the plan (step 7 of stage 4); null for a plan
   * stored before that step, whose copy holds none of it.
   */
  adaptation: MadeFromAdaptation | null
}

/** The weekly report Generate was sent and confirmed, as the plan's copy holds it. */
export interface MadeFromReport {
  id: string
  /** The Monday of the week the report judged; the plan's week is the week after it. */
  week_start: string
  /** When the report was written, an instant. */
  made_at: string
}

/** The raise held for the plan's first week, a build week no brief set a load for. */
export interface MadeFromBasis {
  part: 'basis'
  rule: 'raise_held'
  /** The rule's fixed sentence, shown as sent. */
  sentence: string
}

/** A key template the rules moved to its next level, whose level no brief chose. */
export interface MadeFromTemplate {
  part: 'template'
  rule: 'advances'
  /** The rule's fixed sentence, shown as sent. */
  sentence: string
  template_id: string
  /**
   * The template's name in the methodology file the plan names; null when
   * that file is no longer installed or holds no such template.
   */
  name: string | null
  /** Indexes of levels from 0, before and after. */
  level: number
  after: number
}

/** What the weekly rules did to a plan. */
export interface MadeFromAdaptation {
  /**
   * The report Generate was sent and confirmed; null when it was sent none
   * (generated ahead, from the coach, or from no report shown).
   */
  report: MadeFromReport | null
  /** Only what acted, the basis first, then the templates by id; empty when nothing did. */
  changes: (MadeFromBasis | MadeFromTemplate)[]
}

/** The athlete's newest plan. */
export interface StoredPlan {
  /** The athlete's day it was made. */
  made_on: string
  /** The Monday of the week it generated. */
  week_start: string
  /**
   * Its week is the one Generate would make now, so generating again replaces
   * it; false once that week has begun.
   */
  is_next: boolean
  methodology: PlanMethodology
  event: PlanEvent | null
  /** Every event the plan read besides its own A event, in day order; empty with none. */
  events: PlanEventDay[]
  /** The marker goal the plan read; null when it read none. */
  marker: PlanMarkerGoal | null
  /**
   * The A events after the plan's own whose day has not passed, earliest first,
   * which the plan does not plan yet; empty for a plan with no A event of its own.
   */
  later_events: PlanEvent[]
  /** In order of their first day. */
  phases: PlanPhase[]
  /** Oldest first; the first is the week generated. */
  weeks: PlanWeek[]
  made_from: MadeFrom
}

/** What Generate would make now, and the newest plan (GET /plan, POST /plan/generate). */
export interface Plan {
  /** False before the first sync made an athlete; all below is then null or empty. */
  athlete: boolean
  today: string | null
  next: NextWeek | null
  /** In the order the planner checks them. */
  missing: Missing[]
  /**
   * The server's warning when the methodology chosen is not meant for the goal
   * of the week Generate makes now; null when there is nothing to say. It
   * refuses nothing.
   */
  not_meant_for_goal: string | null
  /** Null while no plan has been generated. */
  plan: StoredPlan | null
}

/** A brick a brief asks for: its weekday and its kind. */
export interface BrickSent {
  day: Weekday
  kind: BrickKind
}

/** A key session a brief asks for; no level for the one the engine would give it. */
export interface KeySent {
  template: string
  level?: number | null
}

/**
 * The week's brief as the athlete filled it (the week brief, stage 3). Every
 * field is optional: one left out is filled as the engine fills it.
 */
export interface BriefSent {
  /** The load the week aims at. */
  load?: number | null
  /** Each planned sport's share of the week, in whole percents. */
  split?: Partial<Record<PlannedSport, number>> | null
  /** The week's bricks, in any order; the empty list for no brick. */
  bricks?: BrickSent[] | null
  /** The sports wanted on a weekday, in any order. */
  days?: Partial<Record<Weekday, PlannedSport[]>> | null
  /** The week's key sessions; the empty list for none. */
  keys?: KeySent[] | null
  /** The seconds of the long session, by sport. */
  long?: Partial<Record<PlannedSport, number>> | null
  /** Why the brief was filled as it was. */
  why?: string | null
}

/** What Generate is sent (POST /plan/generate). */
export interface GenerateSent {
  /** The Monday of the week meant: `next.week_start` of GET /plan. */
  week_start: string
  /** Replace the week when it is already planned and has not begun. */
  replace: boolean
  /** The week's brief; none for the week as the methodology fills it. */
  brief?: BriefSent | null
  /**
   * The id of the weekly report Planning showed, which Generate confirms; the
   * server refuses one that is not the newest of its week (step 7 of stage 4).
   * None holds Generate to nothing.
   */
  report?: string | null
}

/** What stopped the easy training from being longer. */
export type LimitedBy = 'target' | 'hours' | 'windows' | 'distribution' | 'ramp'

export interface WeekLimitedBy {
  case: LimitedBy
  sentence: string
}

/** Why a session is in its week. */
export type Reason = 'key' | 'long' | 'fill'

export interface SessionReason {
  case: Reason
  sentence: string
}

/** The sports and environments a planned session may have. */
export type PlannedSport = 'bike' | 'run' | 'swim'
export type PlannedEnvironment =
  'trainer' | 'outdoor' | 'treadmill' | 'pool' | 'open_water'

/** A leg of a brick: the kind of its day's brick, its place from 1 and how many legs it has. */
export interface SessionBrick {
  kind: BrickKind
  leg: number
  legs: number
}

/**
 * One of a double threshold day's sessions: its place, 1 or 2, in time order,
 * and how many sessions the day holds, always 2.
 */
export interface SessionDouble {
  session: number
  sessions: number
}

/**
 * Who made a planned session as it is: Generate, the athlete by a command, or
 * the coach, whose draft the athlete used.
 */
export type SessionOrigin = 'engine' | 'manual' | 'coach'

/** What can differ of an event edited outside, in this order. */
export type DriftField =
  'start' | 'sport' | 'title' | 'text' | 'indoor' | 'category'

/** What the check for outside edits found of a session's event. */
export type DriftKind = 'differs' | 'missing'

/** The athlete's answer to a session edited outside. */
export type DriftAnswer = 'acknowledged' | 'overwrite'

/** What the check for outside edits found of a session's event, and the athlete's answer. */
export interface SessionOutside {
  /** `differs`: not as it was sent; `missing`: not on the calendar in the days read. */
  kind: DriftKind
  /** What differs from our event, in a fixed order; empty when missing. */
  fields: DriftField[]
  /** Null until the athlete answers. */
  answer: DriftAnswer | null
  /**
   * Whether an answer is taken now: a publish would send the session. A session a
   * publish no longer sends keeps its mark and takes no answer. The server's.
   */
  takes_answer: boolean
}

/** One planned session of a generated week. */
export interface PlanSession {
  id: string
  day: string
  /** "HH:MM" on the athlete's own clock. */
  start: string
  seconds: number
  title: string
  sport: PlannedSport
  environment: PlannedEnvironment
  key: boolean
  /** The index of its template's level from 0; null for a template without levels. */
  level: number | null
  load: number
  reason: SessionReason
  /** Null for a session that is no leg of a brick. */
  brick: SessionBrick | null
  /** Null for a session that is not one of a double threshold day's two. */
  double: SessionDouble | null
  /** Who made it as it is: Generate, or the athlete by hand. */
  origin: SessionOrigin
  locked: boolean
  /** True for a session kept and marked, which adds nothing to its week. */
  skipped: boolean
  /** True when a warning of its week names its day and its start; the server matches. */
  warned: boolean
  /** Null unless the check for outside edits found its event changed or missing. */
  edited_outside: SessionOutside | null
  /** True for a session the coach wrote, which has no template. */
  written: boolean
}

/** What one of the plan's sports adds up to in a generated week. */
export interface SportShare {
  sport: PlannedSport
  /** The sum of its sessions' seconds and of their planned loads, of those that stand. */
  seconds: number
  load: number
  /** Its seconds over the week's, a fraction; 0 when the week has no seconds. */
  share: number
}

/** An event in a generated week, or one that gives the week a lighter day. */
export interface WeekEvent {
  day: string
  priority: GoalPriority
  /** Its day is one of the week's seven. */
  in_week: boolean
  /**
   * The days of this week that are lighter days because of it, in day order:
   * empty for an A or a C event, and for a B event whose lighter days are all in
   * another week.
   */
  light_days: string[]
}

/** The test week of the marker goal a week's plan read. */
export interface WeekTest {
  marker: GoalMarker
  /** A session of the week that stands is the test's. */
  planned: boolean
  /**
   * The server's sentence when the builder left the test out; null otherwise,
   * and for an edited week or a plan's file not installed as it was.
   */
  sentence: string | null
}

/** A generated week, as the newest plan that generated it stored it. */
export interface PlannedWeek {
  week_start: string
  week_end: string
  /** The athlete's day that plan was made. */
  made_on: string
  phase: PhaseName
  kind: WeekKind
  planned_days: number
  target_load: number
  /** What gave the week its target load: `brief` when its brief set it. */
  set_by: SetBy
  /** The sum of the planned loads and seconds of its sessions that stand. */
  load: number
  seconds: number
  /** Each of the plan's sports in the order bike, run, swim, with zeros for one with no session. */
  by_sport: SportShare[]
  limited_by: WeekLimitedBy
  above_target: boolean
  /** The listed sessions by day, then start, a skipped one marked and no deleted one. */
  sessions: PlanSession[]
  /** The bricks asked of the week that it does not hold, by day; empty when none was left out. */
  left_out: LeftOut[]
  /**
   * The double threshold days wished of the week that it does not hold, in
   * weekday order; empty when none was left out, for an edited week and when
   * the plan's methodology file is not installed as it was.
   */
  doubles_left_out: DoubleLeftOut[]
  /**
   * The server's sentence of a recovery week that was asked for the benchmark
   * ride of the athlete's running series and holds none; null for a week asked
   * for none, one that holds the ride, and an edited week (step B4, part 2).
   */
  benchmark_left_out: string | null
  /** The brief the week was made with; null when it was made with none. */
  brief: WeekBriefSet | null
  /**
   * The athlete's own split its plan was made with, in the order bike, run, swim;
   * null when it was made with none.
   */
  own_split: BriefPercent[] | null
  /**
   * The events its plan read that are in the week or give it a lighter day, in
   * day order; empty when there is none.
   */
  events: WeekEvent[]
  /**
   * The sport of the focus block of the marker goal its plan read, when the
   * week is in that block; else null.
   */
  focus: PlannedSport | null
  /** The week is the test week of the marker goal its plan read; else null. */
  test: WeekTest | null
  /** A session of it was changed by a command, skipped or deleted; a lock alone is no edit. */
  edited: boolean
  /**
   * The rules it broke after its newest change, as that change stored them; with no
   * change, those Generate stored with it (W-RAMP of a load the athlete typed above
   * the most); else empty.
   */
  warnings: EditViolation[]
}

/** Who filled a week's brief: the athlete, or the coach whose draft the athlete generated. */
export type BriefBy = 'athlete' | 'coach'

/** A sport's share of the week, in whole percents. */
export interface BriefPercent {
  sport: PlannedSport
  percent: number
}

/**
 * The brief a generated week was made with, as its plan's copy holds it. A
 * field is null when the brief did not set it.
 */
export interface WeekBriefSet {
  by: BriefBy
  why: string | null
  load: number | null
  /** In the order bike, run, swim. */
  split: BriefPercent[] | null
  /** In weekday order; the empty list when the brief asked for no brick. */
  bricks: { day: Weekday; kind: BrickKind }[] | null
  /** In weekday order, each day's sports in the order bike, run, swim. */
  days: { day: Weekday; sports: PlannedSport[] }[] | null
  /**
   * As asked; the empty list when the brief asked for none. `name` is the
   * template's in the plan's own methodology file, or its id when that file
   * has changed or is gone; a null level is the one the engine gave it.
   */
  keys: { template: string; name: string; level: number | null }[] | null
  /** In the order bike, run, swim. */
  long: { sport: PlannedSport; seconds: number }[] | null
}

/** A brick asked of a week that the week does not hold, with its fixed sentence. */
export interface LeftOut {
  day: string
  kind: BrickKind
  sentence: string
}

/** A double threshold day wished of a week that the week does not hold, with its fixed sentence. */
export interface DoubleLeftOut {
  day: Weekday
  sentence: string
}

/** The generated weeks of a period (GET /plan/weeks). */
export interface PlanWeeks {
  /** Oldest first; a week nobody generated is not listed. */
  weeks: PlannedWeek[]
}

/** A brick day of the preferences that is a planned day of the week. */
export interface BriefBrickDay {
  day: Weekday
  date: string
  /** The kinds a brief may ask that day, in race order; empty for none. */
  kinds: BrickKind[]
  /** The preferences' kind. */
  preferred: BrickKind
  /** The kind the week holds with no brief; null for no brick this week. */
  methodology: BrickKind | null
}

/** A key template of the week's phase, of a planned sport. */
export interface BriefKeyTemplate {
  id: string
  name: string
  sport: PlannedSport
  /** It is its sport's long session in a week that takes it. */
  long: boolean
  /** How many levels it has; null for a template without levels. */
  levels: number | null
  /** The index of the level it would be planned at now; null without levels. */
  level: number | null
}

/** A sport's long session: the lengths a brief may ask, in seconds. */
export interface BriefLong {
  sport: PlannedSport
  least: number
  most: number
  /** Every length from the least to the most, one step apart. */
  lengths: number[]
  /** The long session of the week built with no brief; null when it has none. */
  methodology: number | null
}

/**
 * What a brief of the week Generate makes may hold, and what the methodology
 * fills with none (GET /plan/brief; the week brief, stage 3).
 */
export interface WeekBriefOptions {
  week_start: string
  week_end: string
  phase: PhaseName
  kind: WeekKind
  planned_days: number
  /** In the order bike, run, swim. */
  sports: PlannedSport[]
  /** The sentence of the week with no brief when it is refused; else null. */
  refused: string | null
  load: {
    /** The week's target with no brief, and what set it. */
    methodology: number
    set_by: SetBy
    /** The most the methodology would ask of the week; null for no bound. */
    most: number | null
    /**
     * What becomes of a load the athlete types above `most`: `warned`, taken as typed
     * and the week stored with a warning; `refused`, in a week that aims at nothing;
     * null when `most` is null.
     */
    above_most: 'warned' | 'refused' | null
  }
  split: {
    /** Each share a multiple of `step` percent and at least `least`. */
    step: number
    least: number
    /**
     * The shares the week aims at with no brief, each a fraction: the athlete's
     * own split when the plan reads one, else the default's.
     */
    methodology: { sport: PlannedSport; share: number }[]
    /** The split on the steps nearest to them, which a form starts from. */
    suggested: BriefPercent[]
    /** Whose those shares are. */
    source: 'athlete' | 'default'
  }
  /** In weekday order. */
  bricks: BriefBrickDay[]
  /** Each planned day, in order, with the plan's sports its windows allow. */
  days: { day: Weekday; date: string; allowed: PlannedSport[] }[]
  keys: {
    least: number
    most: number
    per_sport: { sport: PlannedSport; most: number }[]
    /** In the file's order. */
    templates: BriefKeyTemplate[]
    /** The week built with no brief's key sessions, by day and start. */
    methodology: { template: string; level: number | null }[]
  }
  /** Each of the plan's sports that has a long session this week, in order. */
  long: BriefLong[]
}

/** What a target is worked out against. */
export type Anchor = 'ftp' | 'lthr' | 'threshold_pace' | 'css'

/** What a step of a planned session is for. */
export type StepKind = 'warmup' | 'work' | 'recovery' | 'cooldown'

/** A stretch of a planned session at one target. */
export interface SessionStep {
  kind: StepKind
  seconds: number
  anchor: Anchor
  /**
   * Whole numbers: watts against FTP and beats per minute against LTHR, low end
   * first; seconds per kilometre against threshold pace and seconds per 100 m
   * against CSS, the faster end (the smaller number) first.
   */
  target: [number, number]
  /** The same ends as whole percentages of the anchor; null against CSS. */
  percent: [number, number] | null
  /** The distance of a swim step measured by distance, in metres; else null. */
  metres: number | null
  /** The heart rate it stays at or below; null for a step without one. */
  hr_ceiling: SessionHrCeiling | null
}

/** A heart rate a work step stays at or below, as the session stored it. */
export interface SessionHrCeiling {
  /** How many beats below the LTHR of the session's sport. */
  below_lthr: number
  /** The ceiling in beats per minute; null when that LTHR was not confirmed. */
  beats: number | null
}

/** Steps done `count` times over. */
export interface SessionRepeat {
  count: number
  steps: SessionStep[]
}

/**
 * The thresholds a session's targets were worked out from; null for one there
 * was none of. A threshold pace in seconds per kilometre, a CSS per 100 m.
 */
export interface SessionSnapshot {
  ftp: number | null
  lthr: number | null
  threshold_pace: number | null
  css: number | null
  /** The run's LTHR, which only a run's heart rate ceiling reads. */
  run_lthr: number | null
}

/** One planned session, as its own page shows it (GET /plan/sessions/{id}). */
export interface PlannedSessionDetail extends PlanSession {
  /** The Monday of its week. */
  week_start: string
  /** The thresholds its targets were worked out from; null for one there was none of. */
  snapshot: SessionSnapshot
  /** In the order they are done, a repeat once with its count. */
  steps: (SessionStep | SessionRepeat)[]
  /** Intervals.icu's plain-text workout; null for a session with two target kinds. */
  text: string | null
  /** Whether it is published to Intervals.icu: it holds the id of an event there. */
  published: boolean
  /** When it was last sent, as ISO 8601 with a time zone; null when not published. */
  published_at: string | null
  /** The length in seconds Intervals.icu answered for its event, or null. */
  remote_seconds: number | null
  /**
   * Whether that length is the session's own `seconds`; null when not published
   * or when Intervals.icu gave no length. The server's verdict.
   */
  length_agrees: boolean | null
  /**
   * The threshold test it is, when its template is a test's id among the
   * installed threshold tests; else null.
   */
  test: SessionTest | null
  /** The benchmark ride it is, when it is one; else null. */
  benchmark: SessionBenchmark | null
  /** Why the session, as the coach wrote it; null unless `written`. */
  purpose: string | null
  /** The activity that carried it out (spec 13.1); null for a session with no pair. */
  done: SessionDone | null
  /** True when the session is missed; then `done` is null. */
  missed: boolean
  /** How much carbohydrate to take during it. */
  fuel: FuelSaid
}

/**
 * How much carbohydrate to take during a planned session, as the server works it
 * out from its sport, its length and how hard it is; the page words it.
 */
export interface FuelSaid {
  /**
   * `optional` is a small amount or a mouth rinse, with no number; `not_in_water`
   * a swim, which has no target.
   */
  kind: 'none' | 'optional' | 'range' | 'not_in_water'
  /** Grams an hour. These two and the two below are null unless the kind is `range`. */
  low_g_per_hour: number | null
  high_g_per_hour: number | null
  /** The same ends over this session's own planned time, in whole grams. */
  low_g: number | null
  high_g: number | null
  /** True for a range of a session of low intensity, which a key session can be. */
  lower_end_enough: boolean
  /**
   * The grams an hour above which a mix of glucose and fructose is needed; null
   * when the range does not reach above it.
   */
  mix_above_g_per_hour: number | null
  /**
   * The grams an hour some athletes take up to once they have practised it, above
   * `high_g_per_hour`; null for every session the server does not say it of.
   */
  practised_up_to_g_per_hour: number | null
  /** True for a leg of a brick, whose legs chose it together; never for a swim. */
  by_brick: boolean
}

/** The activity that carried a planned session out, as the session's page shows it. */
export interface SessionDone extends MatchJudged {
  activity_id: string
  activity_day: string
  activity_name: string | null
  /** The activity's start, "HH:MM" on the athlete's own clock. */
  start: string
  /** Its moving time, or from start to finish where the device gave none. */
  seconds: number | null
  /** The load it brings and whose it is. */
  load: number | null
  load_source: LoadSource | null
  /**
   * A key session's planned work time against its target range (stage 4
   * step 3); null when it was not measured, or for a session that is not key
   * or has no work step.
   */
  work: SessionWork | null
  /** Why a key session with work has no `work`; null otherwise. */
  work_unmeasured: SessionWorkUnmeasured | null
  /** The heart rate ceiling of its work steps, checked; null for a session without one. */
  ceiling: SessionCeiling | null
  /** Why a session with a ceiling has no `ceiling`; null otherwise. */
  ceiling_unchecked: SessionCeilingUnchecked | null
}

/** What a session's work steps' target is read against: FTP, threshold pace, LTHR. */
export type WorkChannel = 'power' | 'pace' | 'heart_rate'

/**
 * The planned work time of a key session against its target range, in whole
 * seconds but the share. Below is less effort: lower power, lower heart rate,
 * a slower pace.
 */
export interface SessionWork {
  channel: WorkChannel
  /** The planned work time, every work step counted, a repeat as many times as its count. */
  seconds: number
  /** Of them, the seconds laid on the recording; less when the session was cut short. */
  found: number
  in_range: number
  below: number
  above: number
  /** Work not done or with no reading: the server gives it, so nothing is subtracted here. */
  rest: number
  /** `in_range` over `seconds`, the server's. */
  in_share: number
  /** Work read against a pace range: by which pace. Null on any other channel. */
  pace_read: PaceRead | null
}

/** By which pace a key run's work was read. */
export type PaceReadCase = 'recorded' | 'grade_adjusted'

export interface PaceRead {
  case: PaceReadCase
  /** The server's fixed sentence, shown as sent. */
  sentence: string
}

/** Why a key session's work is not measured. */
export type WorkUnmeasuredCase =
  | 'swim'
  | 'two_anchors'
  | 'not_fetched'
  | 'no_power'
  | 'no_speed'
  | 'no_heart_rate'

export interface SessionWorkUnmeasured {
  case: WorkUnmeasuredCase
  /** The server's fixed sentence, shown as sent. */
  sentence: string
}

/** The heart rate ceiling of a session's work steps against what was recorded. */
export interface SessionCeiling {
  /** The ceiling in beats per minute; null when the steps' ceilings differ. */
  beats: number | null
  /** The found work seconds of the steps that have a ceiling. */
  seconds: number
  /** Of them, the seconds above the step's ceiling. */
  above: number
  share_above: number
  /** The server's verdict: above more than 5% of the seconds. */
  over: boolean
}

/** Why a session with a heart rate ceiling has it not checked. */
export type CeilingUncheckedCase =
  'no_lthr' | 'work_not_found' | 'no_heart_rate'

export interface SessionCeilingUnchecked {
  case: CeilingUncheckedCase
  /** The server's fixed sentence, shown as sent. */
  sentence: string
}

/** A planned session that is a marker goal's threshold test. */
export interface SessionTest {
  marker: GoalMarker
  /** What to do once the test is done, the server's sentence: nothing confirms itself. */
  after: string
}

/** A planned session that is a benchmark ride: its numbers and sentences are the server's. */
export interface SessionBenchmark {
  /** The watts of its steady step. */
  steady_w: number
  /** The FTP its watts come from, its series', which may not be the plan's. */
  ftp_w: number
  /** What a benchmark ride is, shown as sent. */
  about: string
  /** Why its FTP may not be today's, shown as sent. */
  why_its_ftp: string
}

/** What a publish would do now (GET /publish/status), from the database alone. */
export interface PublishStatus {
  /** Whether this service may write to Intervals.icu at all. */
  writes_allowed: boolean
  /**
   * The athlete's today and the window a publish sends, today to today + 13,
   * as ISO days. Null before the first sync made an athlete.
   */
  today: string | null
  first_day: string | null
  last_day: string | null
  /** Sessions to send for the first time, to send again, whose events to delete. */
  to_create: number
  to_update: number
  to_remove: number
  /** Sent before and the same now. */
  unchanged: number
  /** With targets of two kinds: nothing is sent for them. */
  cannot: number
  /** Whether a publish would send or delete anything. */
  pending: boolean
  /** The server's fixed sentence when `cannot` is not 0; else null. */
  cannot_sentence: string | null
  /** The latest time a session was sent, as ISO 8601 with a time zone; or null. */
  last_published_at: string | null
  /**
   * When the calendar was last read for the check for outside edits, as ISO 8601
   * with a time zone; or null.
   */
  checked_at: string | null
  /** The sessions edited outside a publish looks at now, by day, start and id. */
  outside: OutsideSession[]
  /** How many they are, and how many of them the athlete has not answered. */
  edited_outside: number
  warning: number
  /**
   * The legs of the race days inside the window, by day, event name and leg;
   * empty when no race is inside it. The session counts above leave them out.
   */
  race_legs: RaceLegToPublish[]
}

/** What a publish would do now with one leg of a race day (step B2 of stage 5). */
export type RaceLegAction =
  'create' | 'update' | 'remove' | 'unchanged' | 'cannot'

/** One leg of a race day inside the window, as a publish would treat it. */
export interface RaceLegToPublish {
  /** The event's id. */
  goal_id: string
  event_name: string
  /** The race's day, as an ISO day. */
  day: string
  /** Its place in the race, from 1. */
  leg: number
  sport: PlannedSport
  /** The workout's name as sent: "<event> · <Swim|Ride|Run>". */
  name: string
  action: RaceLegAction
  /** The server's fixed sentence when `action` is `cannot`; else null. */
  cannot_sentence: string | null
}

/** A session edited outside that a publish looks at now. */
export interface OutsideSession {
  id: string
  day: string
  /** "HH:MM" on the athlete's own clock. */
  start: string
  title: string
  sport: PlannedSport
  kind: DriftKind
  /** What differs from our event, in a fixed order; empty when missing. */
  fields: DriftField[]
  /** Null until the athlete answers. */
  answer: DriftAnswer | null
}

/** What a publish did (POST /publish/run), in sessions. */
export interface PublishRun {
  created: number
  updated: number
  removed: number
  unchanged: number
  cannot: number
  /** Whether the calendar was read after the publish for the check for outside edits. */
  looked: boolean
  /**
   * Whether that check did not run to its end (the read failed, or another run held the
   * lock); false when it had nothing to look at.
   */
  look_failed: boolean
  /** What it did with the legs of the race days inside the window; 0 when none is. */
  race_legs_created: number
  race_legs_updated: number
  race_legs_removed: number
  race_legs_unchanged: number
  race_legs_cannot: number
}

/** What a check for outside edits did (POST /publish/check), in sessions. */
export interface PublishChecked {
  /** Whether the calendar was read: false when no session was to look at. */
  looked: boolean
  /** The sessions looked at. */
  sessions: number
  /** Of those, the ones edited outside, and the ones of them not answered. */
  edited_outside: number
  warning: number
}

/** A session as the preview of a change shows it: its id null for one the change adds. */
export interface EditedSession extends Omit<PlanSession, 'id'> {
  id: string | null
  /**
   * The change touches it, as the server says: before the change, a session it
   * moves, alters or takes away; after it, one it adds or alters.
   */
  changed: boolean
}

/** A rule a week breaks, with its case's fixed sentence. */
export interface EditViolation {
  invariant: string
  case: string
  sentence: string
  /** A day and a session's start ("HH:MM"), each null for a violation of the week or the day. */
  day: string | null
  start: string | null
  /** Not broken before the change at the same place; always false before it. */
  new: boolean
}

/** A week before a change or after it. */
export interface PreviewSide {
  /** The listed sessions by day and start, a skipped one marked. */
  sessions: EditedSession[]
  /** The sessions that stand, added up as GET /plan/weeks adds them. */
  load: number
  seconds: number
  by_sport: SportShare[]
  /** The zones against the week's phase, as the Calendar gives them; null with no planned time. */
  intensity: PlannedIntensity | null
  /** On the week's Sunday, projected from the day before the week over what is planned. */
  fitness: number
  fatigue: number
  form: number
  violations: EditViolation[]
}

/**
 * The thresholds a preview of "Apply thresholds" sets the week from and to,
 * each as a plan's snapshot holds them (step 14 of stage 3).
 */
export interface ThresholdsApplied {
  /** The week's thresholds: of the newest apply not reverted, else the plan's. */
  before: SessionSnapshot
  /** The thresholds in force today for the plan's sports. */
  after: SessionSnapshot
}

/** The preview of a change (POST /commands/preview). */
export interface CommandsPreview {
  /** Sent back with the same commands, it applies them while the week is as shown. */
  token: string
  before: PreviewSide
  after: PreviewSide
  /** For a list that is one `apply_threshold`, before and after; null otherwise. */
  thresholds: ThresholdsApplied | null
}

/** A change applied (POST /commands/apply). */
export interface CommandsApplied {
  /** The id of the change stored. */
  change: string
  /** The week as GET /plan/weeks answers it now. */
  week: PlannedWeek
  /** The rules the week breaks after the change, as the change keeps them. */
  violations: EditViolation[]
}

/** A command that names one session, by the `type` it is sent with. */
export type SessionCommand =
  | 'move_session'
  | 'swap_sessions'
  | 'replace_session'
  | 'resize_session'
  | 'change_level'
  | 'skip_session'
  | 'delete_session'
  | 'lock_session'
  | 'unlock_session'

/** A day of the week to edit: whether a session may still be put on it, and its windows. */
export interface EditDay {
  date: string
  /** Not before today on the athlete's calendar. */
  open: boolean
  /** As stored now, by start, as the availability routes answer a window. */
  windows: AvailabilityWindow[]
}

/** A listed session and the commands it takes now. */
export interface EditSessionOptions {
  id: string
  /** In the order of spec 12.1's table. */
  takes: SessionCommand[]
  /** The lengths in seconds it may be resized to; null unless it takes `resize_session`. */
  lengths: number[] | null
  /** How many levels its template has; null unless it takes `change_level`. */
  levels: number | null
}

/** A template a replace or an add may name. */
export interface EditTemplate {
  id: string
  name: string
  sport: PlannedSport
  key: boolean
  /** Null for a key template without levels, for an easy one and for the benchmark ride. */
  levels: number | null
  /**
   * An easy template's lengths in seconds; null for a key one and for the
   * benchmark ride, which is not key and is always the same session.
   */
  lengths: number[] | null
}

/**
 * What an edit of a generated week may hold now (GET /commands/options). The
 * screen offers only what is listed and decides nothing itself.
 */
export interface EditOptions {
  week_start: string
  week_end: string
  /** Why the week takes no edit, its fixed sentence; null when it takes one. */
  refused: string | null
  /** The week's seven days, Monday first; empty when refused. */
  days: EditDay[]
  /** The listed sessions in the order GET /plan/weeks lists them. */
  sessions: EditSessionOptions[]
  /** Keys first, then easy ones, each in the methodology file's order. */
  templates: EditTemplate[]
  /** A session can be added: a day is open and there is a template. */
  adds: boolean
  /** The week can be made again ("Make again"); false when refused. */
  regenerates: boolean
  /** Its sessions can be set on the thresholds in force; false when refused. */
  applies_thresholds: boolean
  /**
   * The week can be adapted ("Adapt the rest of this week", step 8 of stage
   * 4): it is generated and holds today on the athlete's calendar; false when
   * refused.
   */
  adapts: boolean
}

/**
 * A command that edits a generated week, as POST /commands/preview and
 * /commands/apply take it. A day is "YYYY-MM-DD", a start "HH:MM" on the
 * athlete's own clock, a level the index of one of its template's levels from
 * 0, a length in seconds.
 */
export type CommandSent =
  | { type: 'move_session'; session: string; day: string; start: string }
  | { type: 'swap_sessions'; one: string; other: string }
  | {
      type: 'replace_session'
      session: string
      template: string
      /** None for a template without levels. */
      level?: number | null
    }
  | { type: 'resize_session'; session: string; seconds: number }
  | { type: 'change_level'; session: string; level: number }
  | {
      type:
        'skip_session' | 'delete_session' | 'lock_session' | 'unlock_session'
      session: string
    }
  | {
      type: 'add_session'
      day: string
      start: string
      template: string
      /** A key template's level; none for a template without levels. */
      level?: number | null
      /** An easy template's length; none for a key one, whose level sets it. */
      seconds?: number | null
    }
  /** A stored change of the week's current plan, by its id (step 13 of stage 3). */
  | { type: 'revert_change'; change: string }
  /**
   * "Make again": the week made again around what is kept, sent alone and
   * naming nothing (step 14 of stage 3).
   */
  | { type: 'regenerate_week' }
  /**
   * "Apply thresholds": the week's sessions set on the thresholds in force,
   * which the server reads, sent alone and naming nothing (step 14 of stage 3).
   */
  | { type: 'apply_threshold' }

/** A command's `type`, as a change of the History lists its kinds. */
export type CommandKind = CommandSent['type']

/**
 * The kinds a change of the History lists: the commands' own, and the coach's
 * sessions the athlete used from a draft (`write_sessions`), which no screen
 * sends as a command.
 */
export type ChangeKind = CommandKind | 'write_sessions'

/** What POST /commands/preview takes: the Monday of the week and the commands, in order. */
export interface PreviewSent {
  week_start: string
  commands: CommandSent[]
}

/** What POST /commands/apply takes: the preview's commands and its token. */
export interface ApplySent extends PreviewSent {
  token: string
}

/**
 * A session as a change found it or left it: the fields of a listed session, and
 * whether it is deleted. Shown on its own, so its `brick` is null and `warned`
 * false; the rules broken after the change are its entry's `violations`.
 */
export interface HistorySession extends PlanSession {
  deleted: boolean
}

/** A session a change touched or added. */
export interface ChangedSession {
  /** As it was before the change; null for a session the change added. */
  before: HistorySession | null
  after: HistorySession
}

/** The change a revert reverts. */
export interface RevertedChange {
  id: string
  /** An instant, as every other instant of the API. */
  made_at: string
}

/** A stored change of a generated week. */
export interface ChangeEntry {
  id: string
  /** An instant, as every other instant of the API. */
  made_at: string
  /** Who made it; only "athlete" yet. */
  actor: string
  /**
   * Who drafted the change the athlete confirmed: the coach, the engine (the
   * rules that adapt the week under way, step 8 of stage 4), or null for the
   * athlete's own.
   */
  drafted_by: 'coach' | 'engine' | null
  /**
   * Why, as stored with it: the coach's reason for its draft, or the rule's
   * fixed sentence; null for the athlete's own change and for a change stored
   * before reasons were.
   */
  why: string | null
  /**
   * The commands' own `type`s, in the order sent: a week made again
   * (`regenerate_week`) and thresholds applied (`apply_threshold`) included,
   * and the coach's sessions used from a draft (`write_sessions`).
   */
  kinds: ChangeKind[]
  /** For a revert, the change it reverts; null for any other change. */
  reverts: RevertedChange | null
  /** A revert of it stands that was not itself reverted. */
  reverted: boolean
  /** A later change also changed one of its sessions; false for an earlier plan's change. */
  changed_later: boolean
  /** The newest change of the current plan: its revert is the undo. */
  newest: boolean
  /** It can be reverted now; false for a change of an earlier plan. */
  takes_revert: boolean
  /**
   * The command's fixed sentence when a change of the current plan takes no
   * revert; null when it takes one, for an earlier plan's change, and when the
   * week's `refused` is set.
   */
  refused: string | null
  /** The sessions it touched in their stored order, then those it added. */
  sessions: ChangedSession[]
  /** The rules the week broke after it, as it stored them. */
  violations: EditViolation[]
}

/** A plan that generated the week, with its changes. */
export interface PlanHistory {
  plan: string
  /** An instant, as every other instant of the API. */
  made_at: string
  /** The newest plan of the week: only its changes may be reverted. */
  current: boolean
  /**
   * Who filled the brief the plan was made with, and why, as its copy of the
   * inputs holds them: both null for a plan made with no brief, and
   * `brief_why` null for a brief the athlete filled (step 8 of stage 4).
   */
  brief_by: BriefBy | null
  brief_why: string | null
  /** Newest first; empty for a plan nobody changed. */
  changes: ChangeEntry[]
}

/** The history of a generated week (GET /changes). */
export interface WeekHistory {
  week_start: string
  week_end: string
  /** Why the week takes no edit, its fixed sentence; then no change takes a revert. */
  refused: string | null
  /** Every plan that generated the week, newest first; at least one. */
  plans: PlanHistory[]
}

// --- Adapt the rest of this week (spec 13.2, 16; step 8 of stage 4). ---

/** A rule that adapts the week under way, in the order they are tried. */
export type AdaptRule = 'closed_day' | 'red_readiness' | 'key_not_done'

/** The change a rule proposes. */
export type AdaptChange =
  'make_again' | 'move_key' | 'ease_key' | 'add_missed' | 'replace_easy'

/** What a rule found: a session it speaks of, or what it leaves as it is. */
export type AdaptNote =
  | 'on_closed_day'
  | 'locked_on_closed_day'
  | 'trained_on_closed_day'
  | 'red_next_key'
  | 'red_key_locked'
  | 'red_key_trained'
  | 'red_key_written'
  | 'red_key_stays'
  | 'red_no_key'
  | 'not_done'
  | 'not_done_one_a_week'
  | 'not_done_made_up'
  | 'not_done_no_day'
  | 'not_done_written'

/** What a rule found, with its note's fixed sentence. */
export interface WeekFound {
  rule: AdaptRule
  case: AdaptNote
  /** The server's, shown as sent. */
  sentence: string
  /** The session it speaks of, its day and its title; all three null for `red_no_key`. */
  session: string | null
  day: string | null
  title: string | null
}

/** The one change proposed, as the editor's commands and the editor's own preview. */
export interface WeekProposal {
  rule: AdaptRule
  case: AdaptChange
  /** The change's fixed sentence, stored as its reason when it is applied. */
  sentence: string
  /** As POST /commands/preview takes them; at least one. */
  commands: CommandSent[]
  /** As POST /commands/preview answers them; its token is the one the apply sends. */
  preview: CommandsPreview
}

/** What adapting the week under way would do now (POST /adaptation/week/preview). */
export interface WeekAdaptation {
  week_start: string
  week_end: string
  /** Today on the athlete's calendar, a day of the week. */
  today: string
  /** As the Calendar answers it, its label included (R16). */
  readiness: Readiness
  /** Every rule's findings, in the order of the rules, then of the week. */
  found: WeekFound[]
  /** The first change a rule proposes; null when none does. */
  proposal: WeekProposal | null
  /** The fixed sentence said when there is no proposal; null when there is one. */
  nothing: string | null
  /** The rules after the proposal's that would propose a change too; empty with no proposal. */
  waiting: AdaptRule[]
  /** The fixed sentence that says to adapt again; null when `waiting` is empty. */
  again: string | null
}

/** What POST /adaptation/week/preview takes: the Monday of the week under way. */
export interface AdaptSent {
  week_start: string
}

/** What POST /adaptation/week/apply takes: the Monday and the preview's token. */
export interface AdaptApplySent extends AdaptSent {
  token: string
}

// --- The coach (spec 15): read by its panel and by the Coach section of Settings. ---

/** Tokens of the model provider, summed. */
export interface CoachTokens {
  input_tokens: number
  output_tokens: number
  cache_read_tokens: number
  cache_write_tokens: number
}

/** Whether the coach is connected, and what talking to it sends (GET /coach). */
export interface CoachStatus {
  connected: boolean
  /** Null when not connected. */
  provider: string | null
  model: string | null
  /** The ceiling of turns for a day, and the turns started today. */
  turns_per_day: number
  turns_today: number
  /** What leaves the application when the athlete talks to the coach, in words. */
  sent_to_provider: string[]
}

/** A conversation as listed. */
export interface ConversationListed {
  id: string
  title: string
  started_at: string
  /** The athlete's messages in it, at least one. */
  athlete_messages: number
}

/** The conversations that hold a message, newest first (GET /coach/conversations). */
export interface Conversations {
  conversations: ConversationListed[]
}

/** How a turn ended: the coach finished it, a bound, the length limit, the athlete's
 * stop, a new message sent while it was unfinished, or the model's refusal. */
export type TurnEnd =
  'end' | 'rounds' | 'time' | 'max_tokens' | 'stopped' | 'closed' | 'refused'

/** How a turn ended, with its fixed sentence; null for one the coach finished. */
export interface TurnEnded {
  end: TurnEnd
  sentence: string | null
}

/** The brief of a draft as the engine read it; a part is null when the draft left it
 * to the methodology (the tool `propose_brief`). */
export interface DraftBrief {
  /** The coach's reason, trimmed. */
  why: string
  load: number | null
  /** In the order bike, run, swim. */
  split: { sport: PlannedSport; percent: number }[] | null
  /** In weekday order; the empty list when the draft asked for no brick. */
  bricks: { day: Weekday; kind: BrickKind }[] | null
  /** In weekday order, each day's sports in the order bike, run, swim. */
  days: { day: Weekday; sports: PlannedSport[] }[] | null
  /**
   * As asked; the empty list when the draft asked for none. `name` is the
   * template's in the methodology file; a null level is the one the engine
   * gives it.
   */
  keys: { template: string; name: string; level: number | null }[] | null
  /** In the order bike, run, swim. */
  long: { sport: PlannedSport; length_seconds: number }[] | null
}

/** What one of the plan's sports adds up to in a drafted week. */
export interface DraftSportSum {
  sport: PlannedSport
  planned_seconds: number
  load: number
  /** Its time over the week's, a fraction. */
  share: number
}

/** A session of a drafted week. It has no id: nothing is stored. */
export interface DraftSession {
  day: string
  /** "HH:MM" on the athlete's own clock. */
  start: string
  length_seconds: number
  title: string
  sport: PlannedSport
  environment: PlannedEnvironment
  key: boolean
  /** The index of its template's level from 0; null for a template without levels. */
  level: number | null
  load: number
  /** Why it is in its week. */
  reason: string
  /** The kind of brick it is a leg of, its place from 1 and how many legs; null for none. */
  brick_kind: BrickKind | null
  brick_leg: number | null
  brick_legs: number | null
}

/** The week the engine built from a draft. */
export interface DraftWeek {
  target_load: number
  set_by: SetBy
  /** The sum of its sessions' loads and of their lengths. */
  load: number
  planned_seconds: number
  /** Each of the plan's sports, in the order bike, run, swim. */
  by_sport: DraftSportSum[]
  /** What stopped the easy training from being longer, in its sentence. */
  limited_by: string
  /** The bricks asked that the week does not hold, by day. */
  left_out: LeftOut[]
  /** By day, then start. */
  sessions: DraftSession[]
  /**
   * The rules the drafted week breaks, each with its fixed sentence: a load
   * the coach asked above the most breaks the ramp rule and is kept. Left out
   * when it breaks none.
   */
  warnings?: SessionsDraftWarning[]
}

/**
 * Where a draft stands, worked out when read: its week's newest plan holds an
 * equal brief, whoever filled it (`generated`); a newer draft stands in its
 * conversation (`replaced`); Generate makes its week now (`offered`); or none
 * of these (`past`).
 */
export type DraftStanding = 'generated' | 'offered' | 'replaced' | 'past'

/** A draft of a week's brief by the coach, as its conversation shows it. */
export interface ShownDraft {
  /** The id the route that generates its week takes. */
  id: string
  week_start: string
  week_end: string
  /** The coach's reason is the brief's `why`. */
  brief: DraftBrief
  week: DraftWeek
  standing: DraftStanding
  /** Whether its week is planned now and was changed by hand, as GET /plan's next says
   * them; both false unless the draft is offered. */
  planned: boolean
  edited: boolean
}

/** What POST /coach/conversations/{id}/drafts/{draft_id}/generate takes; it answers a
 * `Plan`, as Generate does. */
export interface DraftGenerated {
  /** Replace the week when it is already planned and has not begun. */
  replace: boolean
}

/**
 * Where a draft of sessions stands, worked out when read: its sessions were used
 * for its week (`used`); a newer draft of either kind stands in its
 * conversation (`replaced`); its week can take it now (`offered`); or none of
 * these (`past`).
 */
export type SessionsDraftStanding = 'offered' | 'used' | 'replaced' | 'past'

/** A session of the week as a draft of sessions would leave it. */
export interface SessionsDraftSession {
  /** The stored session's id; null for one the draft adds. */
  id: string | null
  day: string
  /** "HH:MM" on the athlete's own clock. */
  start: string
  length_seconds: number
  title: string
  sport: PlannedSport
  environment: PlannedEnvironment
  key: boolean
  /** The index of its template's level from 0; null without levels and when written. */
  level: number | null
  load: number
  /** Why it is in its week, in its sentence. */
  reason: string
  /** The kind of brick it is a leg of, its place from 1 and how many legs; null for none. */
  brick_kind: BrickKind | null
  brick_leg: number | null
  brick_legs: number | null
  /** Its place among a double threshold day's two sessions; null for none. */
  double: SessionDouble | null
  /** Whether the coach wrote it (no template). */
  written: boolean
  /** The coach's purpose; null unless written. */
  purpose: string | null
  /** The highest zone a work step reaches. */
  category: 'low' | 'moderate' | 'high'
  /** In the order they are done, a repeat once with its count; the engine's targets. */
  steps: (SessionStep | SessionRepeat)[]
}

/** A session of the week that a draft of sessions takes away. */
export interface SessionsRemoved {
  id: string
  day: string
  title: string
}

/** A rule the week as a draft would leave it breaks, with its fixed sentence. */
export interface SessionsDraftWarning {
  /** Both null for a rule of the whole week; the start null for one of a day. */
  day: string | null
  /** "HH:MM" on the athlete's own clock. */
  start: string | null
  sentence: string
}

/**
 * A draft of a week's sessions by the coach, as its conversation shows it: what
 * the coach was shown. It is used by POST
 * /coach/conversations/{id}/sessions-drafts/{draft_id}/use, which takes no body
 * and answers a `Plan`, as generate does.
 */
export interface ShownSessionsDraft {
  /** The id the route that uses it takes. */
  id: string
  week_start: string
  week_end: string
  standing: SessionsDraftStanding
  /** Whether a day of this week is already before today: the days that passed stay as they are. */
  under_way: boolean
  /** The coach's reason. */
  why: string
  /** By day, then start. */
  removed: SessionsRemoved[]
  /** By day, then start: the sessions that stay and those added. */
  sessions: SessionsDraftSession[]
  warnings: SessionsDraftWarning[]
  target_load: number
  /** The sum of its sessions' loads and of their lengths, of those that stand. */
  load: number
  planned_seconds: number
  /** Each of the plan's sports, in the order bike, run, swim. */
  by_sport: DraftSportSum[]
}

/**
 * A command a draft of changes by the coach holds (step 9 of stage 4): one of
 * the editor's own, in the shape POST /commands/preview takes it, of the ten
 * that name sessions or add one.
 */
export type ChangesDraftCommand = Exclude<
  CommandSent,
  { type: 'revert_change' | 'regenerate_week' | 'apply_threshold' }
>

/**
 * A draft of changes to a generated week by the coach, as its conversation
 * shows it (step 9 of stage 4): the editor's commands and the editor's own
 * preview of them on the week when the draft was made. It is used by POST
 * /coach/conversations/{id}/changes-drafts/{draft_id}/use, which takes no
 * body and answers a `Plan`, as a draft of sessions does.
 */
export interface ShownChangesDraft {
  /** The id the route that uses it takes. */
  id: string
  week_start: string
  week_end: string
  /** With the meanings a draft of sessions has, worked out at each read. */
  standing: SessionsDraftStanding
  /** As on a draft of sessions: a day of this week is already before today. */
  under_way: boolean
  /** The coach's reason; it holds no number. */
  why: string
  /** One to eight, in the order applied. */
  commands: ChangesDraftCommand[]
  /** The preview's two sides, as POST /commands/preview answered them. */
  before: PreviewSide
  after: PreviewSide
}

/** A workout a message pointed at, as it was when the message was sent. */
export interface ShownAbout {
  kind: 'planned_session' | 'activity'
  id: string
  /** The workout's day, YYYY-MM-DD, on the athlete's calendar. */
  day: string
  /** Its title or name then; never empty (the server writes what its page shows for
   * one without a name). */
  title: string
}

/** A message as the screen shows it. */
export interface ShownMessage {
  id: string
  role: 'athlete' | 'coach'
  text: string
  /** What the server stored when the message was sent: the workouts it pointed at.
   * Empty on every coach message and on an athlete message that points at nothing. */
  about: ShownAbout[]
  /** The labels of the tools a coach message read, in order; empty for the athlete's. */
  tools: string[]
  /** The numbers of a coach's reply nothing the application gave supports. */
  unsupported_numbers: string[]
  /** An athlete message's own id; null for the coach's. */
  client_id: string | null
  /** How an athlete message's turn ended, null while it is unfinished ("Try again");
   * null for the coach's. */
  ended: TurnEnded | null
  /** The coach's drafts of its turn, on the turn's last coach message, in the order they
   * were made; empty on every other message. */
  drafts: ShownDraft[]
  /** The coach's drafts of sessions of its turn, placed and ordered as `drafts`;
   * empty on every other message. */
  sessions_drafts: ShownSessionsDraft[]
  /** The coach's drafts of changes of its turn, placed and ordered as `drafts`;
   * empty on every other message (step 9 of stage 4). */
  changes_drafts: ShownChangesDraft[]
}

/** A conversation and its messages (GET /coach/conversations/{id}, and what POST
 * /coach/conversations answers). */
export interface ConversationDetail {
  id: string
  title: string
  started_at: string
  provider: string
  model: string
  /** Every call of the provider in it, summed. */
  tokens: CoachTokens
  messages: ShownMessage[]
}

/** A workout a message to the coach points at. */
export interface CoachAbout {
  kind: 'planned_session' | 'activity'
  id: string
}

/** What POST /coach/conversations/{id}/messages takes. */
export interface CoachSaid {
  /** 1 to 4,000 characters once trimmed: a chip alone is not sent. */
  text: string
  /** A UUID the client made; sent again, the same turn is replayed or continued. */
  client_id: string
  /** The workouts the message points at: none to three, none twice. */
  about: CoachAbout[]
}

/** The data of a `text` event: a piece of the reply. */
export interface CoachTextEvent {
  text: string
}

/** The data of a `tool` event: the coach is reading something. */
export interface CoachToolEvent {
  label: string
}

/** The data of a `done` event: the coach finished. */
export interface CoachDoneEvent {
  message_id: string
  unsupported_numbers: string[]
  tokens: CoachTokens
}

/** Why a turn stopped before the coach finished. */
export type CoachStoppedReason =
  'rounds' | 'time' | 'max_tokens' | 'stopped' | 'closed'

/** The data of a `stopped` event, with its fixed sentence. */
export interface CoachStoppedEvent {
  reason: CoachStoppedReason
  detail: string
}

/** Why a turn failed. */
export type CoachErrorKind =
  | 'not_configured'
  | 'key_refused'
  | 'rate_limited'
  | 'overloaded'
  | 'provider_error'
  | 'refused'
  | 'ceiling'
  | 'interrupted'

/** The data of an `error` event, with its fixed sentence and, for a rate limit, the
 * wait in whole seconds when the provider said it. */
export interface CoachErrorEvent {
  kind: CoachErrorKind
  detail: string
  retry_after_seconds: number | null
}

/** An event of a turn's stream, by its name. Exactly one of done, stopped and error
 * ends a stream; keep-alive comments carry nothing. */
export type CoachEvent =
  | { event: 'text'; data: CoachTextEvent }
  | { event: 'tool'; data: CoachToolEvent }
  | { event: 'done'; data: CoachDoneEvent }
  | { event: 'stopped'; data: CoachStoppedEvent }
  | { event: 'error'; data: CoachErrorEvent }

/* --- the weekly report (spec 13.3, stage 4 steps 6 and 7) ------------------- */

/** How the week's load stands against its target, the server's verdict. */
export type LoadVerdict = 'below' | 'within' | 'above'

/** Why the week's load has no verdict. */
export type LoadUnjudged = 'not_generated' | 'no_target' | 'series_short'

/** The week's load against its target, as the rules judge it (spec 13.2). */
export interface ReportLoad {
  target: number | null
  done: number | null
  /** The load done over the target, the server's. */
  ratio: number | null
  /** Exactly one of the two is set. */
  verdict: LoadVerdict | null
  unjudged: LoadUnjudged | null
}

/** The activity that carried a planned session out. */
export interface ReportCarried {
  id: string
  day: string
  seconds: number | null
  load: number | null
  time_ratio: number | null
  load_ratio: number | null
  /** On the day before or after the session's. */
  adjacent: boolean
}

/** The class of a planned session of the week judged (spec 13.1), the server's verdict. */
export type ReportClass =
  'done_as_planned' | 'partial' | 'exceeded' | 'missed' | 'unplanned'

/** A planned session of the week judged, and what was done of it. */
export interface ReportSession {
  id: string
  day: string
  /** "HH:MM" on the athlete's own clock. */
  start: string
  sport: string
  title: string
  /** Null for a session the coach wrote. */
  template_id: string | null
  key: boolean
  seconds: number
  load: number
  /** Null while it has none yet. */
  kind: ReportClass | null
  done: ReportCarried | null
}

/** An activity of the week judged that no session planned. */
export interface ReportUnplanned {
  id: string
  day: string
  sport: string
  seconds: number | null
  load: number | null
}

/** Which rule set what the next week builds on. */
export type BasisRule =
  'builds_on_done' | 'builds_as_planned' | 'raise_held' | 'load_not_judged'

/** What the next week builds on. */
export interface BasisChange {
  part: 'basis'
  rule: BasisRule
  /** The rule's fixed sentence, shown as sent. */
  sentence: string
  reference_load: number
  reference_monday: string
  raise_held: boolean
}

/** What a key session of a template's run came to. */
export type RunOutcome =
  | 'missed'
  | 'partial'
  | 'over_ceiling'
  | 'below_range'
  | 'rated_hard'
  | 'done'
  | 'exceeded'
  | 'not_judged'

/** A session of a key template's run, with its outcome. */
export interface RunEntry {
  id: string
  day: string
  outcome: RunOutcome
}

/** Which rule set a key template's level. */
export type LevelRule = 'advances' | 'holds' | 'at_top'

/** A key template's level now and after, as indexes from 0. */
export interface TemplateChange {
  part: 'template'
  rule: LevelRule
  sentence: string
  template_id: string
  /**
   * The template's name in the methodology file the report names; null when
   * that file is no longer installed or holds no such template.
   */
  name: string | null
  level: number
  after: number
  counted: number
  needed: number
  /** Oldest first. */
  run: RunEntry[]
}

/** The bike's FTP proposal that stands. Only the athlete confirms a threshold. */
export interface ProposalChange {
  part: 'proposal'
  /**
   * Which estimate it rests on: `proposal_stands` the best 20 minutes,
   * `shorter_proposal_stands` the efforts from 3 to 15 minutes.
   */
  rule: 'proposal_stands' | 'shorter_proposal_stands'
  sentence: string
  /** The FTP proposed and the one in force, in watts. */
  value: number
  in_force: number
}

/**
 * The run's threshold pace proposal that stands (step A6 of stage 5): only
 * against a threshold pace in force, never a first one. Only the athlete
 * confirms a threshold.
 */
export interface RunProposalChange {
  part: 'run_proposal'
  rule: 'pace_proposal_stands'
  sentence: string
  /** The threshold pace proposed and the one in force, in whole seconds per km. */
  value: number
  in_force: number
}

/**
 * The swim's CSS proposal that stands (step A6 of stage 5): only against a
 * CSS in force, never a first one. Only the athlete confirms a threshold.
 */
export interface SwimProposalChange {
  part: 'swim_proposal'
  rule: 'css_proposal_stands'
  sentence: string
  /** The CSS proposed and the one in force, in whole or half seconds per 100 m. */
  value: number
  in_force: number
}

/** In this order: the basis, the templates, then the bike's, the run's and the swim's proposals. */
export type ReportChange =
  | BasisChange
  | TemplateChange
  | ProposalChange
  | RunProposalChange
  | SwimProposalChange

/** A weekly report as stored (GET /adaptation/report). */
export interface AdaptationReport {
  id: string
  /** When it was written, an instant. */
  made_at: string
  methodology_id: string
  methodology_hash: string
  /** The week judged, and the Monday of the week to be made. */
  week_start: string
  week_end: string
  next_week: string
  load: ReportLoad
  /** In the matching's order. */
  sessions: ReportSession[]
  unplanned: ReportUnplanned[]
  /** The basis, each key template's level, each threshold proposal that stands. */
  changes: ReportChange[]
  /**
   * The server's sentence of what makes a session count towards a template's
   * level; null with no template's change, and in a report stored before it.
   */
  what_counts: string | null
  /** The levels Generate would take, by template id. */
  levels: Record<string, number>
}

/** A run of the weekly adaptation (POST /adaptation/run). */
export interface AdaptationRun {
  /** This run stored the report: it differs from the week's newest before it. */
  stored: boolean
  report: AdaptationReport
}

/** Why there is no report of the week judged now. */
export type PlanningNothingCase =
  'no_methodology' | 'not_generated' | 'not_written'

export interface PlanningNothing {
  case: PlanningNothingCase
  /** The server's sentence, shown as sent. */
  sentence: string
}

/** What the report's next week is to Generate now. */
export type PlanningNextCase = 'generates' | 'made' | 'begun' | 'passed'

export interface PlanningNext {
  case: PlanningNextCase
  /** The server's sentence, shown as sent. */
  sentence: string
}

/** What Planning's report block shows (GET /adaptation/planning). */
export interface AdaptationPlanning {
  /** On the athlete's calendar. */
  today: string
  /** The newest report of the week judged now; null with `nothing` saying why. */
  report: AdaptationReport | null
  nothing: PlanningNothing | null
  /** Null exactly when `report` is. */
  next: PlanningNext | null
  /** As the Calendar answers it, never null here. */
  readiness: Readiness
}

// --- an event's race day (step B2 of stage 5) --------------------------------

/** What a leg's range is set against: the bike's LTHR, the run's threshold pace, the CSS. */
export type RaceAnchor = 'lthr' | 'threshold_pace' | 'css'

/** A threshold a race day's numbers need, in the order the server lists them. */
export type RaceThreshold =
  'ftp' | 'lthr' | 'threshold_pace' | 'run_lthr' | 'css'

/** What a step of a race day's warm-up is for. */
export type RaceStepKind = 'warmup' | 'work' | 'recovery'

/**
 * A range as the race-day file gives it, and resolved against the thresholds
 * in force. Exactly one of `share_of_anchor` and `css_offset_s_per_100m` is
 * set, by the anchor, and at most one of `target_bpm`, `target_s_per_km` and
 * `target_s_per_100m`: the one of the anchor's unit, null when that threshold
 * is not set.
 */
export interface RaceTarget {
  anchor: RaceAnchor
  /** Shares of the anchor, the smaller first: of the bike's LTHR, of the threshold speed. Null against the CSS. */
  share_of_anchor: [number, number] | null
  /** Seconds per 100 m added to the CSS, the smaller first, below zero faster. Null against any other anchor. */
  css_offset_s_per_100m: [number, number] | null
  /** Whole beats per minute, the low end first. */
  target_bpm: [number, number] | null
  /** Whole seconds per kilometre, the faster end first. */
  target_s_per_km: [number, number] | null
  /** Whole seconds per 100 m, the faster end first. */
  target_s_per_100m: [number, number] | null
  /** A ride's power equivalent as shares of FTP, the smaller first; null for a run and a swim. */
  power_share_of_ftp: [number, number] | null
  /** The same in whole watts; null without an FTP, and for a run and a swim. */
  power_watts: [number, number] | null
}

/** A run's heart rate ceiling: held at or below during the run. */
export interface RaceCeiling {
  /** A share of the run's LTHR, below 1. */
  share_of_run_lthr: number
  /** The same in whole beats per minute; null when the run's LTHR is not set. */
  ceiling_bpm: number | null
}

/** One leg of the race, in the order raced. */
export interface RaceLeg {
  sport: PlannedSport
  /** The row of the race-day file it takes; null only where no row can be chosen. */
  row: string | null
  /** Its length where the event gives one, in whole metres. */
  distance_m: number | null
  /** The event's duration in seconds, for a single-sport event that gives one. */
  duration_seconds: number | null
  /** Null only where `row` is. */
  target: RaceTarget | null
  /** A run's where its row has one; else null. */
  hr_ceiling: RaceCeiling | null
  /** The whole seconds the leg takes at the two ends of its paces, the faster first. */
  time_seconds: [number, number] | null
  /** The thresholds the leg's numbers need and that are not set. */
  missing: RaceThreshold[]
  /** The server's fixed sentences that apply, shown as given. */
  sentences: string[]
  /** Whether it is sent to Intervals.icu, as the server says (step B2 of stage 5). */
  published: RaceLegPublished
  /** When it was last sent, as ISO 8601 with a time zone; null when never. */
  published_at: string | null
  /** The server's fixed sentence for `published`, with no number, shown as given. */
  published_sentence: string
}

/**
 * Whether a leg is sent: `sent` as shown, `changed` since it was sent,
 * `not_sent` yet inside the window, `cannot` for a threshold missing, and
 * `too_far` for a race beyond the window or past.
 */
export type RaceLegPublished =
  'sent' | 'changed' | 'not_sent' | 'cannot' | 'too_far'

/** A stretch of a warm-up, by time, at its target. */
export interface RaceStep {
  kind: RaceStepKind
  seconds: number
  target: RaceTarget
}

/** Steps done `count` times over. */
export interface RaceRepeat {
  count: number
  steps: RaceStep[]
}

/** The warm-up in one sport, before the start. */
export interface RaceWarmup {
  sport: PlannedSport
  /** Its whole length, a repeat as many times as its count. */
  seconds: number
  /** In the order they are done, a repeat once with its count. */
  steps: (RaceStep | RaceRepeat)[]
  /** The server's fixed sentences that apply, shown as given. */
  sentences: string[]
}

/** An event's race day (GET /goals/{id}/race-day), worked out by the server when read. */
export interface RaceDay {
  id: string
  name: string
  /** The day of the event, on the athlete's calendar. */
  date: string
  priority: GoalPriority
  discipline: GoalDiscipline
  /** A triathlon's format; null for any other discipline. */
  format: TriathlonFormat | null
  /** In the order raced. */
  legs: RaceLeg[]
  /** In the order done. */
  warmups: RaceWarmup[]
  /** What the numbers rest on: the server's fixed sentence. */
  basis: string
}

/** The language an account chose (GET and PUT /language); null when it never did. */
export interface AccountLanguage {
  language: 'en' | 'pt' | 'es' | null
}

/** One series of the benchmark ride, open or ended. Every verdict is the server's. */
export interface BenchmarkSeries {
  id: string
  started_on: string
  /** Null while it is open. */
  ended_on: string | null
  /** The FTP it was started with, and the watts of its rides' steady part. */
  ftp_w: number
  steady_w: number
  /** The FTP in force today is another, or there is none. */
  ftp_moved: boolean
  /** The benchmark ride is no longer the one it was started with. */
  ride_changed: boolean
  /** A ride of it may be added to a week. */
  takes_a_ride: boolean
  /** What there is to know of an open one, shown as sent; null with nothing to say. */
  note: string | null
}

/** The series of the benchmark ride (GET and POST /benchmarks/series, POST /benchmarks/series/end). */
export interface BenchmarkSeriesState {
  benchmark: { id: string; name: string }
  open: BenchmarkSeries | null
  /** Newest first. */
  earlier: BenchmarkSeries[]
  can_start: boolean
  /** Why one cannot start, shown as sent; null when it can. */
  no_ftp: string | null
}

/** One benchmark ride done (GET /stats/benchmarks). Whether it is on the line, and why not, are the server's. */
export interface BenchmarkPoint {
  activity_id: string
  session_id: string
  ridden_on: string
  on_the_line: boolean
  /** The steady hour's means and its decoupling, below zero where the ratio rose; null when not measured. */
  steady_heart_rate_bpm: number | null
  steady_decoupling_percent: number | null
  held_w: number | null
  /** Why it is off the line, shown as sent; null for one that is on it. */
  left_off: string | null
  temperature_c: number | null
  /** The effort the athlete gave it, when they did. */
  effort_given: number | null
}

/** One series with the benchmark rides done of it, oldest first. */
export interface BenchmarkSeriesPoints {
  id: string
  started_on: string
  /** Null while it is open. */
  ended_on: string | null
  ftp_w: number
  steady_w: number
  points: BenchmarkPoint[]
}

/** Every benchmark ride done, by series (GET /stats/benchmarks). */
export interface BenchmarkPoints {
  benchmark: { id: string; name: string }
  /** How near the series' watts a ride must be held to be on its line, in percent. */
  held_within_percent: number
  /** Newest first. */
  series: BenchmarkSeriesPoints[]
  /** Those that belong to no series, each with its sentence. */
  no_series: BenchmarkPoint[]
}
