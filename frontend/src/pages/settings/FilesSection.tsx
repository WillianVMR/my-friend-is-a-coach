import { useQueryClient } from '@tanstack/react-query'
import {
  useEffect,
  useId,
  useRef,
  useState,
  type ChangeEvent,
  type MouseEvent,
} from 'react'
import { Link } from 'react-router'
import { explain } from '../../api/explain'
import {
  addFile,
  askAgainAfterFiles,
  type FileStored,
  type StoredFromFile,
} from '../../api/files'
import { ApiError } from '../../api/http'
import { sharedWords } from '../../components/sharedWords'
import { formatActivityType, formatDay } from '../../format'
import { wordsNow } from '../../words/catalog'
import { useWords } from '../../words/useLanguage'
import { becameWords, filesWords } from './filesWords'
import { sectionName, type SectionId } from './sections'
import styles from './settings.module.css'

type State =
  | { phase: 'waiting' }
  | { phase: 'reading' }
  | { phase: 'stored'; stored: FileStored }
  | { phase: 'failed'; error: unknown }

/** One file chosen. The same file chosen twice is two of these. */
interface Chosen {
  id: number
  file: File
  state: State
}

/**
 * Adding workouts from FIT files (spec 4.4 and 7.7). The files chosen are sent
 * by themselves, one at a time, and each says what became of it. What a file
 * is, is the server's to say, so the chooser hides none: a phone may not know
 * the extension `.fit`, and would then let none be chosen.
 */
export function FilesSection() {
  const headingId = useId()
  const client = useQueryClient()
  const words = useWords(filesWords)
  const { tryAgain: tryAgainWord } = useWords(sharedWords)
  const [chosen, setChosen] = useState<Chosen[]>([])
  const lastId = useRef(0)
  // The files still to send, in order. The one being read is no longer here.
  const queue = useRef<Chosen[]>([])
  // Leaving the screen sends no further file; a request on its way may finish.
  const running = useRef<AbortController | null>(null)
  useEffect(() => () => running.current?.abort(), [])

  const say = (id: number, state: State) =>
    setChosen((all) =>
      all.map((one) => (one.id === id ? { ...one, state } : one)),
    )

  /** Send what is in the queue, unless that is being done already. */
  async function send() {
    if (running.current !== null) return
    const controller = new AbortController()
    running.current = controller
    let mayHaveStored = false
    while (!controller.signal.aborted) {
      const next = queue.current.shift()
      if (next === undefined) break
      say(next.id, { phase: 'reading' })
      try {
        const stored = await addFile(next.file, controller.signal)
        mayHaveStored = true
        say(next.id, { phase: 'stored', stored })
      } catch (error) {
        // A refusal stored nothing. A request that was cut, or a server that
        // failed, may have stored the file and lost its answer.
        if (!(error instanceof ApiError && error.status < 500)) {
          mayHaveStored = true
        }
        say(next.id, { phase: 'failed', error })
      }
    }
    running.current = null
    if (mayHaveStored) askAgainAfterFiles(client)
  }

  function choose(event: ChangeEvent<HTMLInputElement>) {
    const added = Array.from(event.target.files ?? [], (file): Chosen => {
      lastId.current += 1
      return { id: lastId.current, file, state: { phase: 'waiting' } }
    })
    // Emptied, or choosing the same file again would change nothing.
    event.target.value = ''
    setChosen((all) => [...all, ...added])
    queue.current.push(...added)
    void send()
  }

  function tryAgain(event: MouseEvent<HTMLButtonElement>, one: Chosen) {
    // The button goes away now: the focus stays on the file it is of.
    event.currentTarget.closest('li')?.focus()
    say(one.id, { phase: 'waiting' })
    queue.current.push(one)
    void send()
  }

  return (
    <section
      id={'files' satisfies SectionId}
      aria-labelledby={headingId}
      className={styles.section}
    >
      <h2 id={headingId} className={styles.heading} tabIndex={-1}>
        {sectionName('files')}
      </h2>
      <p className={styles.lede}>{words.lede}</p>
      {/* The label is the button: the browser's own box would go on saying
          that no file was chosen, since it is emptied after each choice. */}
      <label className={`button ${styles.chooseFiles}`}>
        {words.choose}
        <input
          type="file"
          multiple
          className={styles.unseen}
          onChange={choose}
        />
      </label>
      {chosen.length > 0 && (
        <ul className={styles.files}>
          {chosen.map((one) => (
            <li
              key={one.id}
              tabIndex={-1}
              className={`${styles.file} ${styles.focusable}`}
            >
              <Outcome name={one.file.name} state={one.state} />
              {one.state.phase === 'failed' && (
                <button
                  type="button"
                  className={styles.quiet}
                  onClick={(event) => tryAgain(event, one)}
                >
                  {tryAgainWord}
                  <span className={styles.unseen}>: {one.file.name}</span>
                </button>
              )}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}

/** A file's name and how it goes, announced together: there may be many files. */
function Outcome({ name, state }: { name: string; state: State }) {
  const words = useWords(filesWords)
  const failed = state.phase === 'failed'
  return (
    <div key={failed ? 'failed' : 'going'} role={failed ? 'alert' : 'status'}>
      <span className={styles.fileName}>{name}</span>{' '}
      {state.phase === 'waiting' && <p>{words.waiting}</p>}
      {state.phase === 'reading' && <p>{words.reading}</p>}
      {state.phase === 'failed' && (
        <p className={styles.failure}>{explain(state.error)}</p>
      )}
      {state.phase === 'stored' && (
        <>
          {state.stored.activities.map((activity) => (
            <p key={activity.id}>
              <span>{became(activity)}</span>{' '}
              <Link to={`/calendar/activity/${activity.id}`}>
                {formatActivityType(activity.type)}, {formatDay(activity.day)}
              </Link>
            </p>
          ))}
          {state.stored.numbers_pending > 0 && <p>{words.numbersFollow}</p>}
        </>
      )}
    </div>
  )
}

/** What became of one activity of a file, by the server's word. */
function became({ created, counts }: StoredFromFile): string {
  const words = wordsNow(becameWords)
  if (!created) return words.alreadyHere
  return counts ? words.added : words.notCounted
}
