import { describe, expect, it, vi } from 'vitest'
import { speaking } from '../test/language'
import { LANGUAGES } from '../words/language'
import { getJson, putJson } from './http'

/** Answer everything, and tell what each request carried. */
function sent() {
  const asked: Record<string, string>[] = []
  vi.stubGlobal('fetch', async (_path: string, init: RequestInit) => {
    asked.push(Object.fromEntries(new Headers(init.headers)))
    return Response.json({})
  })
  return asked
}

describe('the language of a request', () => {
  it.each(LANGUAGES)('is said on every request: %s', async (language) => {
    const asked = sent()
    speaking(language)

    await getJson('/api/v1/one')
    await putJson('/api/v1/two', { value: 1 })

    expect(asked).toEqual([
      { 'accept-language': language },
      { 'accept-language': language, 'content-type': 'application/json' },
    ])
  })
})
