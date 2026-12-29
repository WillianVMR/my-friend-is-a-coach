import { expect, it } from 'vitest'
import {
  distributionExample,
  paceCurveExample,
  volumeExample,
} from '../test/examples'
import { askLoadsAgain } from './athlete'
import { createQueryClient } from './queryClient'

// After a confirmed threshold and a saved profile: the zones are worked out against the
// thresholds of each day when they are read.
it('has the time in the zones asked for again with the loads', () => {
  const client = createQueryClient()
  const distribution = ['stats', 'distribution', 12] as const
  const volume = ['stats', 'volume', 12] as const
  client.setQueryData(distribution, distributionExample)
  client.setQueryData(volume, volumeExample)

  askLoadsAgain(client)

  expect(client.getQueryState(distribution)?.isInvalidated).toBe(true)
  expect(client.getQueryState(volume)?.isInvalidated).toBe(true)
})

it('has the pace curve asked for again with everything else on Statistics', () => {
  const client = createQueryClient()
  const paceCurve = ['stats', 'pace-curve'] as const
  client.setQueryData(paceCurve, paceCurveExample)

  askLoadsAgain(client)

  expect(client.getQueryState(paceCurve)?.isInvalidated).toBe(true)
})
