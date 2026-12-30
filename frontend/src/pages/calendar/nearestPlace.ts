export interface Place {
  x: number
  y: number
}

/** Places this much further away than the nearest are as near as it, in pixels. */
const AS_NEAR = 6

/**
 * Which point's place is nearest to `to`, or null with none within `reach`.
 *
 * Where the road is passed twice, it is the pass nearest the moment shown: the
 * pointer follows the way it is on.
 */
export function nearestPlace(
  places: readonly (Place | null)[],
  to: Place,
  shown: number,
  reach = Infinity,
): number | null {
  const away = places.map((place) =>
    place === null ? Infinity : Math.hypot(place.x - to.x, place.y - to.y),
  )
  const closest = Math.min(...away)
  if (closest === Infinity || closest > reach) return null
  let nearest: number | null = null
  away.forEach((distance, index) => {
    if (distance > closest + AS_NEAR) return
    if (nearest === null || Math.abs(index - shown) < Math.abs(nearest - shown))
      nearest = index
  })
  return nearest
}
