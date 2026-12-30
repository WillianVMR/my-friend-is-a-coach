/**
 * Where a map's pictures, its tiles, are asked for (spec 4.1, 5.2).
 *
 * OpenStreetMap's own, at the one address its tile policy gives
 * (https://operations.osmfoundation.org/policies/tiles/). The policy also asks
 * for the credit on the map, for a `Referer`, which is the origin alone, and
 * for no tile but those on the screen. Do not put them behind a server of ours.
 */
export const OPENSTREETMAP_TILES =
  'https://tile.openstreetmap.org/{z}/{x}/{y}.png'

/** A plain grid, which `mock/backend.ts` draws. */
export const OUR_TILES = '/mock-tiles/{z}/{x}/{y}.svg'

/** No test and no look at the mock may ask OpenStreetMap for anything. */
export const tilesIn = (mode: string) =>
  mode === 'mock' || mode === 'test' ? OUR_TILES : OPENSTREETMAP_TILES
