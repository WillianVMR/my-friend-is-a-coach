import { currentLanguage } from '../words/language'
import type { Deletions } from './types'

/** The server answered, but not with success. */
export class ApiError extends Error {
  readonly status: number
  /** Seconds from a Retry-After header, when the server sent one. */
  readonly retryAfterSeconds: number | null
  /** The sentence the API gave as its reason, when it gave one. */
  readonly detail: string | null
  /** What a refusal over deletions found, when the refusal was one (spec 7.2). */
  readonly deletions: Deletions | null

  constructor(
    status: number,
    retryAfterSeconds: number | null,
    detail: string | null = null,
    deletions: Deletions | null = null,
  ) {
    super(`Request failed with status ${status}`)
    this.name = 'ApiError'
    this.status = status
    this.retryAfterSeconds = retryAfterSeconds
    this.detail = detail
    this.deletions = deletions
  }
}

/** No answer at all: offline, or the service is still waking up (spec 5.4). */
export class NetworkError extends Error {
  constructor() {
    super('The server could not be reached')
    this.name = 'NetworkError'
  }
}

/**
 * Send a request and answer its response when it succeeded. `signal` aborts
 * it, which fails it as no answer at all (`NetworkError`): the caller that
 * aborted knows why. Every request says which language the screen is in, so
 * the server can word its answer in it. A body is sent as JSON, except a
 * file's bytes, which go as they are. `cache` says how the browser's own cache
 * is used, where its usual way will not do.
 */
export async function request(
  method: 'GET' | 'POST' | 'PUT' | 'DELETE',
  path: string,
  body?: unknown,
  signal?: AbortSignal,
  cache?: RequestCache,
): Promise<Response> {
  const bytes = body instanceof Blob
  let response: Response
  try {
    response = await fetch(path, {
      method,
      credentials: 'same-origin',
      headers: {
        'Accept-Language': currentLanguage(),
        ...(body === undefined
          ? {}
          : {
              'Content-Type': bytes
                ? 'application/octet-stream'
                : 'application/json',
            }),
      },
      body: bytes || body === undefined ? body : JSON.stringify(body),
      signal,
      cache,
    })
  } catch {
    throw new NetworkError()
  }
  if (!response.ok) {
    const { detail, deletions } = await refusal(response)
    throw new ApiError(
      response.status,
      retryAfterSeconds(response),
      detail,
      deletions,
    )
  }
  return response
}

/**
 * The API explains a refusal as `{"detail": "..."}`. Anything else explains
 * nothing. A refusal over deletions also says what it found, as
 * `{"code": "deletions", "deletions": {...}}`; anything short of all of that
 * is an ordinary refusal. The body is read once.
 */
async function refusal(
  response: Response,
): Promise<{ detail: string | null; deletions: Deletions | null }> {
  let body: unknown
  try {
    body = await response.json()
  } catch {
    return { detail: null, deletions: null }
  }
  const said = (body as { detail?: unknown } | null)?.detail
  return {
    detail: typeof said === 'string' ? said : null,
    deletions: deletionsIn(body),
  }
}

function deletionsIn(body: unknown): Deletions | null {
  if (typeof body !== 'object' || body === null) return null
  const { code, deletions } = body as { code?: unknown; deletions?: unknown }
  if (code !== 'deletions') return null
  if (typeof deletions !== 'object' || deletions === null) return null
  const found = deletions as Record<string, unknown>
  const { gone, stored, oldest, newest, first_gone, last_gone } = found
  if (
    typeof gone !== 'number' ||
    typeof stored !== 'number' ||
    typeof oldest !== 'string' ||
    typeof newest !== 'string' ||
    typeof first_gone !== 'string' ||
    typeof last_gone !== 'string'
  ) {
    return null
  }
  return { gone, stored, oldest, newest, first_gone, last_gone }
}

/**
 * GET `path` and read the answer as JSON.
 *
 * An answer that is not JSON did not come from the application: while the
 * service is not up, the host in front of it answers with a page of its own
 * (spec 5.4). That counts as no answer.
 */
export async function getJson<T>(path: string): Promise<T> {
  const response = await request('GET', path)
  try {
    return (await response.json()) as T
  } catch {
    throw new NetworkError()
  }
}

/** POST to `path`, with a body if there is one, and read the answer as JSON, on the same terms as `getJson`. */
export async function postJson<T>(path: string, body?: unknown): Promise<T> {
  const response = await request('POST', path, body)
  try {
    return (await response.json()) as T
  } catch {
    throw new NetworkError()
  }
}

/**
 * POST the bytes of a file to `path`, and read the answer as JSON, on the same
 * terms as `getJson`. Only the bytes go: the copy sent has no name.
 */
export function postFile<T>(path: string, file: Blob): Promise<T> {
  return postJson<T>(path, new Blob([file]))
}

/** PUT to `path` with a JSON body, and read the answer as JSON, on the same terms as `getJson`. */
export async function putJson<T>(path: string, body: unknown): Promise<T> {
  const response = await request('PUT', path, body)
  try {
    return (await response.json()) as T
  } catch {
    throw new NetworkError()
  }
}

/** DELETE `path`, and read the answer as JSON, on the same terms as `getJson`. */
export async function deleteJson<T>(path: string): Promise<T> {
  const response = await request('DELETE', path)
  try {
    return (await response.json()) as T
  } catch {
    throw new NetworkError()
  }
}

function retryAfterSeconds(response: Response): number | null {
  const seconds = Number(response.headers.get('Retry-After'))
  return Number.isFinite(seconds) && seconds > 0 ? seconds : null
}
