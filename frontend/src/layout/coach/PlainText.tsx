import { Fragment } from 'react'
import { blocksOf, runsOf } from './blocks'

/**
 * A reply of the coach: paragraphs and simple lists, its line breaks kept,
 * and bold where it wrote a run between two "**", all as text. Only the
 * coach's replies are read so: the athlete's messages are shown as written.
 */
export function PlainText({ text }: { text: string }) {
  return blocksOf(text).map((block, index) => {
    switch (block.kind) {
      case 'paragraph':
        return (
          <p key={index}>
            {block.lines.map((line, at) => (
              <Fragment key={at}>
                {at > 0 && <br />}
                <Line text={line} />
              </Fragment>
            ))}
          </p>
        )
      case 'bullets':
        return (
          <ul key={index}>
            {block.items.map((item, at) => (
              <li key={at}>
                <Line text={item} />
              </li>
            ))}
          </ul>
        )
      case 'numbered':
        return (
          <ol key={index}>
            {block.items.map((item, at) => (
              <li key={at} value={item.number}>
                <Line text={item.text} />
              </li>
            ))}
          </ol>
        )
    }
  })
}

/** A line, or an item of a list, with its bold runs in `<strong>`. */
function Line({ text }: { text: string }) {
  return runsOf(text).map((run, at) =>
    run.bold ? (
      <strong key={at}>{run.text}</strong>
    ) : (
      <Fragment key={at}>{run.text}</Fragment>
    ),
  )
}
