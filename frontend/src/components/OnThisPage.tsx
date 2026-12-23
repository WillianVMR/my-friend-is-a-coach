import { type ReactNode, useId } from 'react'
import { useLinkClickHandler } from 'react-router'
import { useWords } from '../words/useLanguage'
import { LANDED, land } from './arrival'
import styles from './OnThisPage.module.css'
import { sharedWords } from './sharedWords'

/** A section of a page: its `id`, which an address may name, and its heading. */
export type PageSection = { id: string; name: string }

/**
 * "On this page": links to the sections of a long page, under its title, in
 * the order given. Settings and Planning share it. With `focuses` a link also
 * puts the focus on the section's heading (`SectionLink`); without it, it is
 * the browser's own link, which is how Settings has it (R45). `className` is the
 * page's: it makes the row as wide as the page's sections.
 */
export function OnThisPage({
  sections,
  className,
  focuses = false,
}: {
  sections: readonly PageSection[]
  className: string | undefined
  focuses?: boolean
}) {
  const nameId = useId()
  const words = useWords(sharedWords)
  return (
    <nav
      aria-labelledby={nameId}
      className={`${styles.onThisPage} ${className}`}
    >
      <p id={nameId} className={styles.name}>
        {words.onThisPage}
      </p>
      <ul>
        {sections.map(({ id, name }) => (
          <li key={id}>
            {focuses ? (
              <SectionLink id={id}>{name}</SectionLink>
            ) : (
              <a href={`#${id}`}>{name}</a>
            )}
          </li>
        ))}
      </ul>
    </nav>
  )
}

/**
 * A link to a section of the page it stands on: it brings the section into
 * view and the focus to its heading at once, whatever the page still asks
 * for, and the address names the section. Opened in a new tab it is a link
 * like any other.
 */
export function SectionLink({
  id,
  children,
}: {
  id: string
  children: ReactNode
}) {
  const go = useLinkClickHandler<HTMLAnchorElement>(`#${id}`, {
    state: LANDED,
  })
  return (
    <a
      href={`#${id}`}
      onClick={(event) => {
        go(event)
        // Not prevented: the browser follows the link, to a new tab say.
        if (!event.defaultPrevented) return
        const section = document.getElementById(id)
        if (section !== null) land(section)
      }}
    >
      {children}
    </a>
  )
}
