/** The server answered, but not with success. */
export class ApiError extends Error {
  readonly status: number
  /** Seconds from a Retry-After header, when the server sent one. */
  readonly retryAfterSeconds: number | null
  /** The sentence the API gave as its reason, when it gave one. */
  readonly detail: string | null

  constructor(
    status: number,
    retryAfterSeconds: number | null,
    detail: string | null = null,
  ) {
    super(`Request failed with status ${status}`)
    this.name = 'ApiError'
    this.status = status
    this.retryAfterSeconds = retryAfterSeconds
    this.detail = detail
  }
}

/** No answer at all: offline, or the service is still waking up (spec 5.4). */
export class NetworkError extends Error {
  constructor() {
    super('The server could not be reached')
    this.name = 'NetworkError'
  }
}

export async function request(
  method: 'GET' | 'POST',
  path: string,
  body?: unknown,
): Promise<Response> {
  let response: Response
  try {
    response = await fetch(path, {
      method,
      credentials: 'same-origin',
      headers:
        body === undefined ? undefined : { 'Content-Type': 'application/json' },
      body: body === undefined ? undefined : JSON.stringify(body),
    })
  } catch {
    throw new NetworkError()
  }
  if (!response.ok) {
    throw new ApiError(
      response.status,
      retryAfterSeconds(response),
      await detail(response),
    )
  }
  return response
}

/** The API explains a refusal as `{"detail": "..."}`. Anything else explains nothing. */
async function detail(response: Response): Promise<string | null> {
  try {
    const body: unknown = await response.json()
    const said = (body as { detail?: unknown } | null)?.detail
    return typeof said === 'string' ? said : null
  } catch {
    return null
  }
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

/** POST to `path`, with a JSON body if there is one, and read the answer as JSON, on the same terms as `getJson`. */
export async function postJson<T>(path: string, body?: unknown): Promise<T> {
  const response = await request('POST', path, body)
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
