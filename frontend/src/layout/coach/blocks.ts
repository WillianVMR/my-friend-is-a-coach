/**
 * The coach's reply as blocks of plain text (spec 15).
 *
 * The coach is told to write plain text. What it writes is read for three
 * things only: paragraphs where a blank line stands, a list where lines start
 * with "- ", and a numbered list where they start with a number and a point.
 * Anything else, such as Markdown or HTML, stays the characters it is: the
 * blocks hold text, and React shows text as text.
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
