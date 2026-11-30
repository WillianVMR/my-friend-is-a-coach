import { QueryCache, QueryClient } from '@tanstack/react-query'
import { sessionQueryKey } from './auth'
import { ApiError } from './http'

export function createQueryClient(): QueryClient {
  const client: QueryClient = new QueryClient({
    queryCache: new QueryCache({
      onError: (error, query) => {
        // The session ended while the app was open: back to the login page.
        if (
          error instanceof ApiError &&
          error.status === 401 &&
          query.queryKey[0] !== sessionQueryKey[0]
        ) {
          client.setQueryData(sessionQueryKey, false)
        }
      },
    }),
    defaultOptions: {
      queries: {
        // `whenAwake` decides when asking again makes sense (spec 5.4).
        retry: false,
        // The numbers change when a sync runs, not from one minute to the next.
        staleTime: 60_000,
      },
    },
  })
  return client
}
