import type {
  ClimbRow,
  FlaggedStretch,
  RecordingClimbs,
} from '../src/api/types.ts'

/**
 * The climbs of an invented road, and its gradients: a copy of the server's rule for the mock's
 * invented roads only. The server's (`backend/app/adaptation/ascents.py`,
 * and rule 12 of `backend/app/api/recording.py`) is the rule, and the app works
 * neither out. The copy is here so that the numbers and the boxes agree
 * with the invented charts.
 */

/** One reading a second, null where there is none. */
type Samples = (number | null)[]

// The rule's numbers, as on the server.
const MIN_LENGTH_M = 500
const MIN_GRADIENT_PERCENT = 3
const DIP_SHARE = 0.2
const FLAT_SHARE = 1 / 3
const TRIM_GRADIENT = 0.02
const GRID_M = 10
/** A step along the road that takes more seconds than this is a stand. */
const PAUSE_OVER = 10
/** Two distances this near are the same one. */
const HAIR = 1e-9
/** The points of the grid in half a window of 100 metres. */
const HALF = 5
const WINDOW = 2 * HALF

/** What is read over a climb: beats, watts and metres a second; null for what was not recorded. */
interface Held {
  heart: Samples
  power: Samples | null
  speed: Samples | null
}

/** The road by its distance and its height, null for one shorter than a window. */
function roadOf(metres: Samples, altitude: Samples) {
  // Each distance further than all before it, with its height there.
  const road: { at: number; height: number }[] = []
  metres.forEach((at, second) => {
    const height = altitude[second] ?? null
    if (at === null || height === null) return
    if (at > (road.at(-1)?.at ?? -Infinity)) road.push({ at, height })
  })
  const first = road[0]
  const last = road.at(-1)
  if (!first || !last || last.at - first.at < WINDOW * GRID_M) return null

  /** The first point of the road at or beyond a distance. */
  const reaching = (at: number) => {
    let low = 0
    let high = road.length - 1
    while (low < high) {
      const middle = Math.floor((low + high) / 2)
      if (road[middle]!.at < at) low = middle + 1
      else high = middle
    }
    return low
  }
  const heightAt = (at: number) => {
    if (at >= last.at) return last.height
    const right = reaching(at)
    const after = road[right]!
    const before = road[right - 1]
    if (before === undefined) return after.height
    const share = (at - before.at) / (after.at - before.at)
    return before.height + share * (after.height - before.height)
  }
  return { first, last, heightAt }
}

/** The metres a gradient is read over. */
export const GRADIENT_WINDOW_M = WINDOW * GRID_M

/**
 * The road's gradient at each distance reached, in whole percent: over the
 * window around it, held inside the road. Null without a road.
 */
export function gradientsOf(
  metres: Samples,
  altitude: Samples,
  reached: Samples,
): (number | null)[] | null {
  const road = roadOf(metres, altitude)
  if (road === null) return null
  const { first, last, heightAt } = road
  return reached.map((at) => {
    if (at === null) return null
    const low = Math.min(
      Math.max(at - GRADIENT_WINDOW_M / 2, first.at),
      last.at - GRADIENT_WINDOW_M,
    )
    const rise = heightAt(low + GRADIENT_WINDOW_M) - heightAt(low)
    return Math.round((100 * rise) / GRADIENT_WINDOW_M)
  })
}

/** Null where there is no road to look on, an empty list where it has no climb. */
export function climbsOf(
  metres: Samples,
  altitude: Samples,
  held: Held,
  flags: FlaggedStretch[],
): RecordingClimbs | null {
  const road = roadOf(metres, altitude)
  if (road === null) return null
  const { first, last, heightAt } = road
  const steps = Math.floor((last.at - first.at) / GRID_M)
  const read = Array.from({ length: steps + 1 + WINDOW }, (_, point) =>
    heightAt(first.at + (point - HALF) * GRID_M),
  )
  const heights = read.slice(HALF, HALF + steps + 1)
  const smoothed = heights.map((_, point) =>
    meanOf(read.slice(point, point + WINDOW + 1)),
  )

  const reached = reachedOf(metres)
  const climbs: ClimbRow[] = []
  let above = 0
  for (const [from, to] of walked(smoothed)) {
    // The ends of the road as recorded: the last of its lowest points, the first of its highest.
    let start = Math.max(from - HALF, above)
    for (let at = start; at <= Math.min(from + HALF, steps); at += 1) {
      if (heights[at]! <= heights[start]!) start = at
    }
    let top = Math.max(to - HALF, 0)
    for (let at = top; at <= Math.min(to + HALF, steps); at += 1) {
      if (heights[at]! > heights[top]!) top = at
    }
    // Without its flat ends.
    const rise = (at: number) => heights[at + WINDOW]! - heights[at]!
    const least = TRIM_GRADIENT * WINDOW * GRID_M
    while (top - start >= WINDOW && rise(start) < least) start += 1
    while (top - start >= WINDOW && rise(top - WINDOW) < least) top -= 1
    const length = (top - start) * GRID_M
    if (length < MIN_LENGTH_M) continue
    const gain = heights[top]! - heights[start]!
    if ((100 * gain) / length < MIN_GRADIENT_PERCENT) continue
    above = top

    const startsAt = Math.max(
      setOff(reached, first.at + start * GRID_M),
      climbs.at(-1)?.ends_at ?? 0,
    )
    const endsAt = arrived(reached, first.at + top * GRID_M)
    if (endsAt <= startsAt) continue
    const seconds = endsAt - startsAt
    const over = (samples: Samples | null) => {
      const readings = (samples ?? [])
        .slice(startsAt, endsAt)
        .filter((one) => one !== null)
      return readings.length === 0 ? null : meanOf(readings)
    }
    const speed = over(held.speed)
    climbs.push({
      starts_at: startsAt,
      ends_at: endsAt,
      seconds,
      length_m: length,
      gain_m: Math.round(gain),
      start_distance_m: Math.round(first.at + start * GRID_M),
      end_distance_m: Math.round(first.at + top * GRID_M),
      gradient_percent: Math.round((1_000 * gain) / length) / 10,
      climb_rate_m_per_h: Math.round((3_600 * gain) / seconds),
      from_altitude_m: Math.round(heights[start]!),
      to_altitude_m: Math.round(heights[top]!),
      heart_rate: whole(over(held.heart)),
      power: whole(over(held.power)),
      pace: speed === null || speed <= 0 ? null : Math.round(1_000 / speed),
      flagged: flags.some(
        (flag) => startsAt <= flag.end_seconds && flag.start_seconds < endsAt,
      ),
    })
  }
  return {
    climbs,
    min_length_m: MIN_LENGTH_M,
    min_gradient_percent: MIN_GRADIENT_PERCENT,
  }
}

/** A distance further than any before it: the second it was reached, and the last one spent there. */
interface Reached {
  at: number
  first: number
  last: number
}

function reachedOf(metres: Samples): Reached[] {
  const reached: Reached[] = []
  metres.forEach((at, second) => {
    if (at === null) return
    const before = reached.at(-1)
    if (!before || at > before.at) {
      reached.push({ at, first: second, last: second })
    } else before.last = second
  })
  return reached
}

const stands = (reached: Reached[], step: number) =>
  reached[step + 1]!.first - reached[step]!.first > PAUSE_OVER

/** When a climb from this distance starts: a stop at its foot, to `GRID_M`, is before it. */
function setOff(reached: Reached[], start: number): number {
  const beyond = reached.findIndex(({ at }) => at > start + HAIR)
  const here = Math.max((beyond === -1 ? reached.length : beyond) - 1, 0)
  let second = reached[here]!.last
  for (let step = here; step < reached.length - 1; step += 1) {
    if (step > here && reached[step + 1]!.at > start + GRID_M + HAIR) break
    if (stands(reached, step)) second = reached[step + 1]!.first
  }
  return second
}

/** When a climb to this distance ends: a stop at its top, to `GRID_M`, is after it. */
function arrived(reached: Reached[], top: number): number {
  const beyond = reached.findIndex(({ at }) => at >= top - HAIR)
  const there = beyond === -1 ? reached.length - 1 : beyond
  let second = reached[there]!.first
  const across = reached[there]!.at > top + HAIR ? there - 1 : null
  for (let step = there - 1; step >= 0; step -= 1) {
    if (step !== across && reached[step]!.at < top - GRID_M - HAIR) break
    if (stands(reached, step)) second = reached[step]!.first
  }
  return second
}

const meanOf = (values: number[]) =>
  values.reduce((sum, one) => sum + one, 0) / values.length

const whole = (value: number | null) =>
  value === null ? null : Math.round(value)

/** Roughly where the road climbs: each start and top, as points of the grid. */
function walked(heights: number[]): [number, number][] {
  const found: [number, number][] = []
  let start = 0
  let top = 0
  for (let here = 1; here < heights.length; here += 1) {
    const height = heights[here]!
    if (height > heights[top]!) {
      top = here
    } else if (top === start) {
      start = here
      top = here
    } else if (
      heights[top]! - height > DIP_SHARE * (heights[top]! - heights[start]!) ||
      here - top > FLAT_SHARE * (top - start)
    ) {
      found.push([start, top])
      start = top
      here = top
    }
    // What follows the last top is road too.
    if (here === heights.length - 1 && top > start) {
      found.push([start, top])
      start = top
      here = top
    }
  }
  return found
}
