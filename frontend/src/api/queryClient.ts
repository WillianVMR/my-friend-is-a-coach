import { QueryCache, QueryClient } from '@tanstack/react-query'
import { ApiError } from './http'

/** `onSessionEnded` is told when a read is refused because nobody is logged in. */
export function createQueryClient(onSessionEnded?: () => void): QueryClient {
  return new QueryClient({
    queryCache: new QueryCache({
      onError: (error) => {
        if (error instanceof ApiError && error.status === 401) {
          onSessionEnded?.()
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
}
