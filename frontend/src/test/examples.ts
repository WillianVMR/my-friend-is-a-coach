import type {
  DataCheck,
  LoadSeries,
  PowerCurve,
  PowerCurveCheck,
} from '../api/types'
import curveCheck from './examples/stats-data-check-power-curve.json'
import dataCheck from './examples/stats-data-check.json'
import load from './examples/stats-load.json'
import powerCurve from './examples/stats-power-curve.json'

/**
 * Made-up answers of the API, one per route. Every value is invented.
 *
 * The same files are checked on both sides. A backend test
 * (`tests/api/test_examples.py`) says each is exactly what its route's response
 * model sends. Here the type check says each has the shape the frontend's
 * hand-written types expect. So neither side can change a field alone.
 */

/** T with its unions of fixed words widened to plain strings, as a JSON import has them. */
type AsJson<T> = T extends string
  ? string
  : T extends readonly (infer Item)[]
    ? AsJson<Item>[]
    : T extends object
      ? { [Key in keyof T]: AsJson<T[Key]> }
      : T

const checkedLoad: AsJson<LoadSeries> = load
const checkedPowerCurve: AsJson<PowerCurve> = powerCurve
const checkedDataCheck: AsJson<DataCheck> = dataCheck
const checkedCurveCheck: AsJson<PowerCurveCheck> = curveCheck

export const loadExample = checkedLoad as LoadSeries
export const powerCurveExample = checkedPowerCurve as PowerCurve
export const dataCheckExample = checkedDataCheck as DataCheck
export const curveCheckExample = checkedCurveCheck as PowerCurveCheck
