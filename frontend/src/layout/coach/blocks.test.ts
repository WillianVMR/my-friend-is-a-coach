import { describe, expect, it } from 'vitest'
import { blocksOf } from './blocks'

/** The coach's reply is plain text (spec 15): paragraphs and simple lists, nothing else. */

describe('blocksOf', () => {
  it('makes a paragraph of each run of lines a blank line ends, keeping its line breaks', () => {
    expect(blocksOf('First line\nsecond line\n\nAnother one')).toEqual([
      { kind: 'paragraph', lines: ['First line', 'second line'] },
      { kind: 'paragraph', lines: ['Another one'] },
    ])
  })

  it('takes a line of spaces for a blank line, and \\r\\n for a line break', () => {
    expect(blocksOf('One\r\n   \r\nTwo\r\n')).toEqual([
      { kind: 'paragraph', lines: ['One'] },
      { kind: 'paragraph', lines: ['Two'] },
    ])
  })

  it('makes a list of lines that start with "- ", after a paragraph with no blank line between', () => {
    expect(blocksOf('Three things:\n- easy rides\n- one long ride')).toEqual([
      { kind: 'paragraph', lines: ['Three things:'] },
      { kind: 'bullets', items: ['easy rides', 'one long ride'] },
    ])
  })

  it('makes a numbered list of lines that start with a number and a point, keeping the numbers written', () => {
    expect(blocksOf('2. Rest\n3. Ride\n\n5. Sleep\nThen go on.')).toEqual([
      {
        kind: 'numbered',
        items: [
          { number: '2', text: 'Rest' },
          { number: '3', text: 'Ride' },
          { number: '5', text: 'Sleep' },
        ],
      },
      { kind: 'paragraph', lines: ['Then go on.'] },
    ])
  })

  it('keeps one list across a blank line, and starts another for the other kind', () => {
    expect(blocksOf('- a\n\n- b\n1. c')).toEqual([
      { kind: 'bullets', items: ['a', 'b'] },
      { kind: 'numbered', items: [{ number: '1', text: 'c' }] },
    ])
  })

  it('takes a line that only looks like a list for text: no space, a star, a number without a point', () => {
    expect(blocksOf('-no space\n* star\n1) round\n12 hours')).toEqual([
      {
        kind: 'paragraph',
        lines: ['-no space', '* star', '1) round', '12 hours'],
      },
    ])
  })

  it('gives nothing for nothing', () => {
    expect(blocksOf('')).toEqual([])
    expect(blocksOf('\n\n')).toEqual([])
  })
})
