import { expect, it } from 'vitest'
import {
  activityExample,
  activityRecordingExample,
  activityRouteExample,
  activitySteadyExample,
} from '../test/examples'
import { activityKey } from './activities'
import { forgetUpload } from './files'
import { createQueryClient } from './queryClient'
import { recordingKey, routeKey } from './recording'
import { steadyKey } from './steady'

it('forgets an upload with its recording, its route and its steady work, and no other activity', () => {
  const client = createQueryClient()
  for (const id of ['gone', 'kept']) {
    client.setQueryData(activityKey(id), activityExample)
    client.setQueryData(recordingKey(id), activityRecordingExample)
    client.setQueryData(routeKey(id), activityRouteExample)
    client.setQueryData(steadyKey(id), activitySteadyExample)
  }

  forgetUpload(client, 'gone')

  expect(client.getQueryData(activityKey('gone'))).toBeUndefined()
  expect(client.getQueryData(recordingKey('gone'))).toBeUndefined()
  expect(client.getQueryData(routeKey('gone'))).toBeUndefined()
  expect(client.getQueryData(steadyKey('gone'))).toBeUndefined()
  expect(client.getQueryData(activityKey('kept'))).toBe(activityExample)
  expect(client.getQueryData(recordingKey('kept'))).toBe(
    activityRecordingExample,
  )
  expect(client.getQueryData(routeKey('kept'))).toBe(activityRouteExample)
  expect(client.getQueryData(steadyKey('kept'))).toBe(activitySteadyExample)
})
