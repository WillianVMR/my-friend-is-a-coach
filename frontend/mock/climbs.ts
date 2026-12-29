import type {
  ClimbRow,
  FlaggedStretch,
  RecordingClimbs,
} from '../src/api/types.ts'

/**
 * The climbs of an invented road, by the server's own rule
 * (`backend/app/adaptation/ascents.py`). The server works them out, never the
 * app; the stand-in does it in the server's place, so that each climb's
 * numbers and its box agree with the invented charts.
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
/** The points of the grid in half a window of 100 metres. */
const HALF = 5
const WINDOW = 2 * HALF

/** What is read over a climb: beats, watts and metres a second; null for what was not recorded. */
interface Held {
  heart: Samples
  power: Samples | null
  speed: Samples | null
}

/** Null where there is no road to look on, an empty list where it has no climb. */
export function climbsOf(
  metres: Samples,
  altitude: Samples,
  held: Held,
  flags: FlaggedStretch[],
): RecordingClimbs | null {
  // Each second that went further than all before it, with its height there.
  const road: { at: number; height: number; second: number }[] = []
  metres.forEach((at, second) => {
    const height = altitude[second] ?? null
    if (at === null || height === null) return
    if (at > (road.at(-1)?.at ?? -Infinity)) road.push({ at, height, second })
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
  const steps = Math.floor((last.at - first.at) / GRID_M)
  const read = Array.from({ length: steps + 1 + WINDOW }, (_, point) =>
    heightAt(first.at + (point - HALF) * GRID_M),
  )
  const heights = read.slice(HALF, HALF + steps + 1)
  const smoothed = heights.map((_, point) =>
    meanOf(read.slice(point, point + WINDOW + 1)),
  )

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

    const startsAt = road[reaching(first.at + start * GRID_M)]!.second
    const endsAt = road[reaching(first.at + top * GRID_M)]!.second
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
