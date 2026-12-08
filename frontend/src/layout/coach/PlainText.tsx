import { Fragment } from 'react'
import { blocksOf } from './blocks'

/** A reply of the coach: paragraphs and simple lists, its line breaks kept, as text. */
export function PlainText({ text }: { text: string }) {
  return blocksOf(text).map((block, index) => {
    switch (block.kind) {
      case 'paragraph':
        return (
          <p key={index}>
            {block.lines.map((line, at) => (
              <Fragment key={at}>
                {at > 0 && <br />}
                {line}
              </Fragment>
            ))}
          </p>
        )
      case 'bullets':
        return (
          <ul key={index}>
            {block.items.map((item, at) => (
              <li key={at}>{item}</li>
            ))}
          </ul>
        )
      case 'numbered':
        return (
          <ol key={index}>
            {block.items.map((item, at) => (
              <li key={at} value={item.number}>
                {item.text}
              </li>
            ))}
          </ol>
        )
    }
  })
}
