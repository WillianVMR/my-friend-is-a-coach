/** The server answered, but not with success. */
export class ApiError extends Error {
  readonly status: number
  /** Seconds from a Retry-After header, when the server sent one. */
  readonly retryAfterSeconds: number | null

  constructor(status: number, retryAfterSeconds: number | null) {
    super(`Request failed with status ${status}`)
    this.name = 'ApiError'
    this.status = status
    this.retryAfterSeconds = retryAfterSeconds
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
    throw new ApiError(response.status, retryAfterSeconds(response))
  }
  return response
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

function retryAfterSeconds(response: Response): number | null {
  const seconds = Number(response.headers.get('Retry-After'))
  return Number.isFinite(seconds) && seconds > 0 ? seconds : null
}
