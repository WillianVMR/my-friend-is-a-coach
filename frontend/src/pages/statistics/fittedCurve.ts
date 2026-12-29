import type { ChartSeries } from '../../charts/LineChart'

/** The ink: none of the three periods is drawn in it. */
export const FIT_COLOR = 'var(--ink)'

/**
 * The curve fitted to the best efforts as the chart draws it: faint dots, one
 * a duration, on a thin line. The three periods are solid lines, so it is told
 * from them by its shape and by its name, never by its color alone. It lies
 * close to the last 90 days' line, whose best efforts it was fitted to.
 */
export function fittedSeries(
  name: string,
  values: (number | null)[],
): ChartSeries {
  return { name, color: FIT_COLOR, values, edge: values, dotsAlone: true }
}

/** The fit's values in step with a chart's durations; null where it does not reach. */
export function fittedAt<Point extends { seconds: number }>(
  seconds: number[],
  fitted: Point[],
  value: (point: Point) => number,
): (number | null)[] {
  const points = new Map(fitted.map((one) => [one.seconds, value(one)]))
  return seconds.map((each) => points.get(each) ?? null)
}
