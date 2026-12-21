/** "12 activities wait for their streams." The laps are a pool swim's alone. */
export function waits(
  count: number,
  what: 'streams' | 'laps' | 'numbers',
): string {
  const [one, many] =
    what === 'laps' ? ['pool swim', 'pool swims'] : ['activity', 'activities']
  return count === 1
    ? `1 ${one} waits for its ${what}.`
    : `${count} ${many} wait for their ${what}.`
}
