import type { CoachEvent } from './types'

/**
 * The events of a turn's stream, read from its bytes as they come (spec 15, 16).
 *
 * The server writes each event as an `event:` line, a `data:` line holding one
 * line of JSON, and a blank line, and a comment line (`: keep-alive`) when it
 * has been silent for a while. The bytes may arrive cut anywhere: inside a
 * line, inside a character, between the two line breaks that end an event. So
 * they are decoded as a stream and kept until a line is whole, and an event is
 * given only when its blank line has come.
 *
 * What the parser does not know it skips: a comment, a field other than
 * `event` and `data`, an event with an unknown name, data that is not a JSON
 * object. A newer server must not break an older page. After the last event
 * (done, stopped or error) nothing more is given.
 */

const NAMES: ReadonlySet<string> = new Set([
  'text',
  'tool',
  'done',
  'stopped',
  'error',
])

const LAST: ReadonlySet<string> = new Set(['done', 'stopped', 'error'])

export class EventStreamParser {
  private readonly decoder = new TextDecoder()
  // Text of a line not yet ended.
  private pending = ''
  // The fields of the event being read.
  private name = ''
  private data: string[] = []
  private ended = false

  /** True once the last event of the turn was given. */
  get finished(): boolean {
    return this.ended
  }

  /** The events that `chunk` completes, in order. */
  push(chunk: Uint8Array): CoachEvent[] {
    return this.lines(this.decoder.decode(chunk, { stream: true }))
  }

  /** The stream ended. An event it ended in the middle of is dropped. */
  end(): CoachEvent[] {
    const events = this.lines(this.decoder.decode())
    this.pending = ''
    this.name = ''
    this.data = []
    return events
  }

  private lines(text: string): CoachEvent[] {
    const events: CoachEvent[] = []
    this.pending += text
    let start = 0
    for (;;) {
      const end = this.pending.indexOf('\n', start)
      if (end === -1) break
      let line = this.pending.slice(start, end)
      if (line.endsWith('\r')) line = line.slice(0, -1)
      start = end + 1
      const event = this.line(line)
      if (event !== null && !this.ended) {
        events.push(event)
        if (LAST.has(event.event)) this.ended = true
      }
    }
    this.pending = this.pending.slice(start)
    return events
  }

  /** Read one whole line; a blank one ends the event being read. */
  private line(line: string): CoachEvent | null {
    if (line === '') return this.dispatch()
    if (line.startsWith(':')) return null
    const colon = line.indexOf(':')
    const field = colon === -1 ? line : line.slice(0, colon)
    let value = colon === -1 ? '' : line.slice(colon + 1)
    if (value.startsWith(' ')) value = value.slice(1)
    if (field === 'event') this.name = value
    else if (field === 'data') this.data.push(value)
    return null
  }

  private dispatch(): CoachEvent | null {
    const name = this.name
    const data = this.data
    this.name = ''
    this.data = []
    if (!NAMES.has(name) || data.length === 0) return null
    let parsed: unknown
    try {
      parsed = JSON.parse(data.join('\n'))
    } catch {
      return null
    }
    if (
      typeof parsed !== 'object' ||
      parsed === null ||
      Array.isArray(parsed)
    ) {
      return null
    }
    return { event: name, data: parsed } as CoachEvent
  }
}
