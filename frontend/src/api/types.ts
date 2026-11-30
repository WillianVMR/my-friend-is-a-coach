/**
 * What the API answers (spec 16), as the frontend sees it.
 *
 * Written by hand after the API's response models. The made-up answers in
 * `src/test/examples` are checked against both (see `src/test/examples.ts`),
 * so the two cannot drift apart unnoticed. This file imports nothing, so
 * code outside the application can share it.
 */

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
  /** Every ride compared, newest first. */
  rides: RideCheck[]
}

export interface DataCheck {
  model_version: number
  /** Of the activities behind the daily series, how many bring a load of ours. */
  load_sources: { ours: number; total: number }
  daily: {
    tolerance: number
    warm_up_days: number
    fitness: Agreement
    fatigue: Agreement
    /** Oldest day first. */
    days: DayCheck[]
  }
  rides: RidesCheck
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
}
