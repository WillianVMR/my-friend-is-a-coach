import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useId, useRef, useState, type FormEvent } from 'react'
import { useLocation, useNavigate } from 'react-router'
import { explain } from '../../api/explain'
import { accountLanguageKey } from '../../api/language'
import { useAccount } from '../../auth/account'
import { DOCUMENT_LANGUAGES } from '../../words/language'
import { offeredLanguages } from '../../words/offered'
import { useLanguage, useWords } from '../../words/useLanguage'
import { languageNameWords, languageWords } from './languageWords'
import { useReturnFocus } from './returnFocus'
import { sectionName, type SectionId } from './sections'
import styles from './settings.module.css'
import { settingsWords } from './settingsWords'

const ID = 'language' satisfies SectionId

/**
 * The language of the application (spec D23), for the account that is logged
 * in. Drawn only where there is a language to choose, and asks nothing when it
 * is drawn: the choice starts from the language spoken now.
 *
 * Saving another language mounts the whole application again, this section
 * included. So nothing says "Saved.": the language is the answer, and the
 * address is made to name this section, where the new page then arrives.
 */
export function LanguageSection() {
  const { language } = useLanguage()
  const { saveLanguage } = useAccount()
  const client = useQueryClient()
  const navigate = useNavigate()
  const { search, hash } = useLocation()
  const words = useWords(languageWords)
  const names = useWords(languageNameWords)
  const shared = useWords(settingsWords)
  const headingId = useId()
  const startsAgainId = useId()
  const heading = useRef<HTMLHeadingElement>(null)
  const saveButton = useRef<HTMLButtonElement>(null)
  const [chosen, setChosen] = useState(language)
  const [sending, setSending] = useState(false)
  const [failure, setFailure] = useState<unknown>(null)
  const returnFocus = useReturnFocus(
    accountLanguageKey,
    client.getQueryData(accountLanguageKey),
  )

  // Whether this is still on the page when the answer comes: an athlete who
  // went to another screen meanwhile is not brought back to this one.
  const here = useRef(false)
  useEffect(() => {
    here.current = true
    return () => {
      here.current = false
    }
  }, [])

  async function save(event: FormEvent) {
    event.preventDefault()
    setSending(true)
    setFailure(null)
    try {
      await saveLanguage(chosen)
      const there = `#${ID}`
      // An address that names this section already is arrived at as it is.
      if (chosen !== language && here.current && hash !== there) {
        void navigate({ search, hash: there }, { replace: true })
      }
    } catch (error) {
      setFailure(error)
    } finally {
      setSending(false)
      // Save was disabled while it was sent, and a disabled button loses the focus.
      returnFocus(
        () => saveButton.current,
        () => heading.current,
      )
    }
  }

  return (
    <section id={ID} aria-labelledby={headingId} className={styles.section}>
      <h2 ref={heading} id={headingId} className={styles.heading} tabIndex={-1}>
        {sectionName(ID)}
      </h2>
      <p className={styles.lede}>{words.lede}</p>
      <form
        className={styles.confirming}
        noValidate
        onSubmit={(event) => void save(event)}
      >
        <fieldset
          className={`${styles.priorities} ${styles.whole}`}
          aria-describedby={startsAgainId}
        >
          <legend>{words.choose}</legend>
          <div className={styles.choices}>
            {offeredLanguages().map((one) => (
              <label
                key={one}
                lang={DOCUMENT_LANGUAGES[one]}
                className={styles.choice}
              >
                <input
                  type="radio"
                  name="language"
                  value={one}
                  checked={chosen === one}
                  disabled={sending}
                  onChange={() => setChosen(one)}
                />
                {names[one]}
              </label>
            ))}
          </div>
        </fieldset>
        <p id={startsAgainId} className={`${styles.aside} ${styles.whole}`}>
          {words.startsAgain}
        </p>
        <div className={styles.confirmingButtons}>
          <button
            ref={saveButton}
            type="submit"
            className="button"
            disabled={sending}
          >
            {shared.save}
          </button>
        </div>
        {failure !== null && (
          <p role="alert" className={styles.failure}>
            {explain(failure)}
          </p>
        )}
      </form>
    </section>
  )
}
