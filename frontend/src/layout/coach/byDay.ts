/**
 * The sessions as the server ordered them, by day then start, held by their
 * day: a brief's drafted week and a draft of sessions alike.
 */
export function byDay<Session extends { day: string }>(
  sessions: Session[],
): { day: string; sessions: Session[] }[] {
  const days: { day: string; sessions: Session[] }[] = []
  for (const one of sessions) {
    const last = days.at(-1)
    if (last !== undefined && last.day === one.day) last.sessions.push(one)
    else days.push({ day: one.day, sessions: [one] })
  }
  return days
}
