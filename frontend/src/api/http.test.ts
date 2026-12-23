import { describe, expect, it, vi } from 'vitest'
import { speaking } from '../test/language'
import { LANGUAGES } from '../words/language'
import { ApiError, getJson, postFile, putJson } from './http'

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

describe('a file sent as it is', () => {
  it('goes as bytes with no name, in the language of the screen', async () => {
    const asked: RequestInit[] = []
    vi.stubGlobal('fetch', async (_path: string, init: RequestInit) => {
      asked.push(init)
      return Response.json({ stored: true })
    })
    speaking('pt')

    const answer = await postFile(
      '/api/v1/files',
      new File(['bytes'], 'private-name.fit', { type: 'text/plain' }),
    )

    expect(answer).toEqual({ stored: true })
    const [init] = asked
    expect(init?.method).toBe('POST')
    expect(init?.credentials).toBe('same-origin')
    expect(Object.fromEntries(new Headers(init?.headers))).toEqual({
      'accept-language': 'pt',
      'content-type': 'application/octet-stream',
    })
    expect(init?.body).toBeInstanceOf(Blob)
    // A File carries its name; what is sent does not.
    expect(init?.body).not.toBeInstanceOf(File)
    expect(await (init!.body as Blob).text()).toBe('bytes')
  })

  it('is refused as any request is', async () => {
    vi.stubGlobal('fetch', async () =>
      Response.json({ detail: 'This is not a FIT file' }, { status: 422 }),
    )

    await expect(postFile('/api/v1/files', new Blob(['x']))).rejects.toEqual(
      new ApiError(422, null, 'This is not a FIT file'),
    )
  })
})
