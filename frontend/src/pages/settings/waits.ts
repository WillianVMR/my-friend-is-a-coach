/** "12 activities wait for their streams." */
export function waits(count: number, what: 'streams' | 'numbers'): string {
  return count === 1
    ? `1 activity waits for its ${what}.`
    : `${count} activities wait for their ${what}.`
}
