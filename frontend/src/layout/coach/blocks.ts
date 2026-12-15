/**
 * The coach's reply as blocks of plain text (spec 15).
 *
 * The coach is told to write plain text. What it writes is read for four
 * things only: paragraphs where a blank line stands, a list where lines start
 * with "- ", a numbered list where they start with a number and a point, and,
 * inside a line, bold where a run of words stands between two "**" (see
 * `runsOf`). Anything else, such as the rest of Markdown or HTML, stays the
 * characters it is: the blocks and runs hold text, and React shows text as
 * text.
 */

export type Block =
  | { kind: 'paragraph'; lines: string[] }
  | { kind: 'bullets'; items: string[] }
  | { kind: 'numbered'; items: { number: string; text: string }[] }

const BULLET = /^- (.*)$/
const NUMBERED = /^(\d+)\. (.*)$/

export function blocksOf(text: string): Block[] {
  const blocks: Block[] = []
  let current: Block | null = null
  // A blank line ends a paragraph. A list goes on after one, so that items
  // written apart are still one list.
  let blank = false
  for (const line of text.split(/\r?\n/)) {
    if (line.trim() === '') {
      blank = true
      continue
    }
    const bullet = BULLET.exec(line)
    const numbered = NUMBERED.exec(line)
    if (bullet) {
      const item = bullet[1] ?? ''
      if (current?.kind === 'bullets') current.items.push(item)
      else blocks.push((current = { kind: 'bullets', items: [item] }))
    } else if (numbered) {
      const item = { number: numbered[1] ?? '', text: numbered[2] ?? '' }
      if (current?.kind === 'numbered') current.items.push(item)
      else blocks.push((current = { kind: 'numbered', items: [item] }))
    } else if (current?.kind === 'paragraph' && !blank) {
      current.lines.push(line)
    } else {
      blocks.push((current = { kind: 'paragraph', lines: [line] }))
    }
    blank = false
  }
  return blocks
}

/** A piece of a line: its text, and whether it is shown bold. */
export interface Run {
  text: string
  bold: boolean
}

/**
 * A line of the coach's text as runs, bold or not, read for "**" alone.
 *
 * A bold run opens with "**" followed by a character that is not a space,
 * and closes with the next "**" that follows a character that is not a
 * space, on the same line; its asterisks are dropped. A "**" that opens
 * nothing, or finds no closing pair, stays the characters it is, and so does
 * everything else: a single "*", "_", "#", backticks, tables and links. The
 * runs are text, never markup.
 */
export function runsOf(line: string): Run[] {
  const runs: Run[] = []
  let plain = ''
  let at = 0
  while (at < line.length) {
    const open = line.indexOf('**', at)
    if (open < 0) break
    const first = line.charAt(open + 2)
    if (first === '' || /\s/.test(first)) {
      // Not an opening: the asterisks are text, and the next one may open.
      plain += line.slice(at, open + 1)
      at = open + 1
      continue
    }
    const close = closingOf(line, open + 3)
    // No closing pair on the line: no later "**" could have one either.
    if (close < 0) break
    plain += line.slice(at, open)
    if (plain !== '') runs.push({ text: plain, bold: false })
    plain = ''
    runs.push({ text: line.slice(open + 2, close), bold: true })
    at = close + 2
  }
  plain += line.slice(at)
  if (plain !== '') runs.push({ text: plain, bold: false })
  return runs
}

/** The first "**" from `from` on that follows a character that is not a space, or -1. */
function closingOf(line: string, from: number): number {
  for (let at = line.indexOf('**', from); at >= 0;) {
    if (!/\s/.test(line.charAt(at - 1))) return at
    at = line.indexOf('**', at + 1)
  }
  return -1
}
