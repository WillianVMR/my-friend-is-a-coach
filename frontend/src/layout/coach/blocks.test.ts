import { describe, expect, it } from 'vitest'
import { blocksOf, runsOf } from './blocks'

/** The coach's reply is plain text (spec 15): paragraphs, simple lists and bold, nothing else. */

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

const text = (one: string) => ({ text: one, bold: false })
const bold = (one: string) => ({ text: one, bold: true })

describe('runsOf', () => {
  it('reads a run between two "**" as bold, dropping its asterisks', () => {
    expect(runsOf('Keep the **long ride** easy.')).toEqual([
      text('Keep the '),
      bold('long ride'),
      text(' easy.'),
    ])
  })

  it('reads several runs on a line, and one at each end', () => {
    expect(runsOf('**Rest** first, then **ride**')).toEqual([
      bold('Rest'),
      text(' first, then '),
      bold('ride'),
    ])
  })

  it('reads a line that is only a bold run as that run, nothing more', () => {
    expect(runsOf('**This week**')).toEqual([bold('This week')])
    expect(blocksOf('**This week**\nThree rides.')).toEqual([
      { kind: 'paragraph', lines: ['**This week**', 'Three rides.'] },
    ])
  })

  it('opens only where a character that is not a space follows the "**"', () => {
    expect(runsOf('2 ** 3 and ** not**')).toEqual([text('2 ** 3 and ** not**')])
    expect(runsOf('a ** b **c**')).toEqual([text('a ** b '), bold('c')])
  })

  it('closes at the next "**" that follows a character that is not a space', () => {
    expect(runsOf('**easy **and** steady')).toEqual([
      bold('easy **and'),
      text(' steady'),
    ])
  })

  it('leaves a "**" with no closing pair on the line as the characters it is', () => {
    expect(runsOf('**Unclosed and **open')).toEqual([
      text('**Unclosed and **open'),
    ])
    expect(runsOf('**empty****')).toEqual([bold('empty'), text('**')])
    expect(runsOf('****')).toEqual([text('****')])
    expect(runsOf('Done **')).toEqual([text('Done **')])
  })

  it('reads nothing else of Markdown: a single star, underscores, headings, backticks, tables, links, HTML', () => {
    for (const line of [
      '*one star*',
      '__two underscores__',
      '_one underscore_',
      '# Heading',
      '`code` and ``more``',
      '| a | b |',
      '[a link](https://example.com)',
      '<b>not bold</b>',
    ]) {
      expect(runsOf(line)).toEqual([text(line)])
    }
  })

  it('keeps what stands between as text, Markdown and HTML included', () => {
    expect(runsOf('**<i>a</i> _b_ `c`**')).toEqual([bold('<i>a</i> _b_ `c`')])
  })

  it('gives nothing for nothing', () => {
    expect(runsOf('')).toEqual([])
  })
})
