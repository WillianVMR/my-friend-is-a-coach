import { expect, it } from 'vitest'
import { EventStreamParser } from './eventStream'
import type { CoachEvent } from './types'

/** The parser of a turn's stream (spec 15, 16). Every value is made up. */

const bytes = (text: string) => new TextEncoder().encode(text)

/** Every event the parser gives for `chunks`, pushed in order, and then the end. */
function parse(chunks: Uint8Array[]): CoachEvent[] {
  const parser = new EventStreamParser()
  const events = chunks.flatMap((chunk) => parser.push(chunk))
  return [...events, ...parser.end()]
}

/** `whole` cut at each of `at`, given in bytes. */
function cut(whole: Uint8Array, at: number[]): Uint8Array[] {
  const bounds = [0, ...at, whole.length]
  return bounds.slice(1).map((end, index) => whole.slice(bounds[index], end))
}

// One made-up stream, written as the server writes it: a keep-alive, a tool,
// two pieces of text (one with a character of two bytes and one of four), a
// keep-alive and the last event.
const STREAM =
  ': keep-alive\n\n' +
  'event: tool\ndata: {"label":"Reading your week"}\n\n' +
  'event: text\ndata: {"text":"Olá, "}\n\n' +
  'event: text\ndata: {"text":"rest 🚴 now"}\n\n' +
  ': keep-alive\n\n' +
  'event: done\ndata: {"message_id":"0192f000-0000-7000-8000-000000000001",' +
  '"unsupported_numbers":[],"tokens":{"input_tokens":10,"output_tokens":5,' +
  '"cache_read_tokens":0,"cache_write_tokens":0}}\n\n'

const EVENTS: CoachEvent[] = [
  { event: 'tool', data: { label: 'Reading your week' } },
  { event: 'text', data: { text: 'Olá, ' } },
  { event: 'text', data: { text: 'rest 🚴 now' } },
  {
    event: 'done',
    data: {
      message_id: '0192f000-0000-7000-8000-000000000001',
      unsupported_numbers: [],
      tokens: {
        input_tokens: 10,
        output_tokens: 5,
        cache_read_tokens: 0,
        cache_write_tokens: 0,
      },
    },
  },
]

const WHOLE = bytes(STREAM)
const offset = (text: string) =>
  bytes(STREAM.slice(0, STREAM.indexOf(text))).length

it('gives the events of a stream in one piece, and nothing for a keep-alive', () => {
  expect(parse([WHOLE])).toEqual(EVENTS)
})

it.each([
  ['inside the keep-alive', [3]],
  ['inside a line', [offset('label') + 2]],
  ['between event: and data:', [offset('data: {"label"')]],
  ['right after the event name', [offset('\ndata: {"label"')]],
  [
    'between the two line breaks that end an event',
    [offset('\n\nevent: text') + 1],
  ],
  ['inside a character of two bytes', [offset('á') + 1]],
  [
    'inside a character of four bytes, twice',
    [offset('\ud83d') + 1, offset('\ud83d') + 3],
  ],
  ['inside the last event', [WHOLE.length - 3]],
])('gives the same events when the stream is cut %s', (_where, at) => {
  expect(parse(cut(WHOLE, at))).toEqual(EVENTS)
})

it('gives the same events when every byte comes alone', () => {
  const each = Array.from(WHOLE, (byte) => Uint8Array.of(byte))

  expect(parse(each)).toEqual(EVENTS)
})

it('gives the same events when the lines end with \\r\\n, cut between the \\r and the \\n', () => {
  const crlf = bytes(STREAM.replaceAll('\n', '\r\n'))
  const at = Array.from(crlf.entries())
    .filter(([, byte]) => byte === 13)
    .map(([index]) => index + 1)

  expect(parse(cut(crlf, at))).toEqual(EVENTS)
})

it('gives an event only once its blank line has come', () => {
  const parser = new EventStreamParser()

  expect(parser.push(bytes('event: text\ndata: {"text":"a"}\n'))).toEqual([])
  expect(parser.push(bytes('\n'))).toEqual([
    { event: 'text', data: { text: 'a' } },
  ])
})

it('drops an event the stream ended in the middle of', () => {
  const parser = new EventStreamParser()

  expect(parser.push(bytes('event: text\ndata: {"text":"a"}'))).toEqual([])
  expect(parser.end()).toEqual([])
})

it('skips an event of an unknown name, data that is not JSON, and an event with no name', () => {
  const stream =
    'event: thinking\ndata: {"text":"hm"}\n\n' +
    'event: text\ndata: not json\n\n' +
    'event: text\ndata: "a string"\n\n' +
    'data: {"text":"no name"}\n\n' +
    'event: text\n\n' +
    'event: text\ndata: {"text":"kept"}\n\n'

  expect(parse([bytes(stream)])).toEqual([
    { event: 'text', data: { text: 'kept' } },
  ])
})

it('reads a data line with no space after the colon, and ignores fields it does not know', () => {
  const stream = 'id: 7\nevent:text\nretry: 10\ndata:{"text":"a"}\n\n'

  expect(parse([bytes(stream)])).toEqual([
    { event: 'text', data: { text: 'a' } },
  ])
})

it.each([
  ['done', STREAM.slice(STREAM.indexOf('event: done'))],
  ['stopped', 'event: stopped\ndata: {"reason":"time","detail":"Stop."}\n\n'],
  [
    'error',
    'event: error\ndata: {"kind":"overloaded","detail":"Busy","retry_after_seconds":null}\n\n',
  ],
])('ignores anything that comes after %s', (_name, last) => {
  const parser = new EventStreamParser()
  const after = 'event: text\ndata: {"text":"late"}\n\n'

  const events = [
    ...parser.push(bytes(last + after)),
    ...parser.push(bytes(after)),
  ]

  expect(events.map((one) => one.event)).toEqual([_name])
  expect(parser.finished).toBe(true)
})
