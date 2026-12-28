import { expect, it } from 'vitest'
import { activityExample, activityRecordingExample } from '../test/examples'
import { activityKey } from './activities'
import { forgetUpload } from './files'
import { createQueryClient } from './queryClient'
import { recordingKey } from './recording'

it('forgets an upload with its recording, and no other activity', () => {
  const client = createQueryClient()
  for (const id of ['gone', 'kept']) {
    client.setQueryData(activityKey(id), activityExample)
    client.setQueryData(recordingKey(id), activityRecordingExample)
  }

  forgetUpload(client, 'gone')

  expect(client.getQueryData(activityKey('gone'))).toBeUndefined()
  expect(client.getQueryData(recordingKey('gone'))).toBeUndefined()
  expect(client.getQueryData(activityKey('kept'))).toBe(activityExample)
  expect(client.getQueryData(recordingKey('kept'))).toBe(
    activityRecordingExample,
  )
})
