import { useQuery } from '@tanstack/react-query'
import { getJson, putJson } from './http'
import type {
  Methodologies,
  MethodologyChoice,
  MethodologyDetail,
} from './types'
import { whenAwake } from './wake'

/**
 * The methodologies installed and the athlete's choice of one for the plan
 * (spec 3.4 and 9). What each holds, and whether a choice can be made, is the
 * server's to say.
 */

export type { Methodologies, MethodologyDetail } from './types'

/** Where the methodologies installed and the choice are kept, once read. */
export const methodologiesKey = ['methodologies'] as const

/** Where what one methodology holds is kept, once read. */
export const methodologyKey = (id: string) => ['methodology', id] as const

export function useMethodologies() {
  return useQuery({
    queryKey: methodologiesKey,
    queryFn: ({ signal }) =>
      whenAwake(() => getJson<Methodologies>('/api/v1/methodologies'), signal),
  })
}

/** What one methodology holds, asked for only while `enabled`. */
export function useMethodology(id: string, enabled: boolean) {
  return useQuery({
    queryKey: methodologyKey(id),
    queryFn: ({ signal }) =>
      whenAwake(
        () =>
          getJson<MethodologyDetail>(
            `/api/v1/methodologies/${encodeURIComponent(id)}`,
          ),
        signal,
      ),
    enabled,
  })
}

/**
 * Choose the methodology by its id. Answers with the methodologies as they
 * then stand.
 *
 * The same choice twice writes nothing, so this is safe to send again, and a
 * sleeping server is waited for like for a read (spec 5.4).
 */
export function chooseMethodology(id: string): Promise<Methodologies> {
  const said: MethodologyChoice = { id }
  return whenAwake(() =>
    putJson<Methodologies>('/api/v1/methodologies/chosen', said),
  )
}
