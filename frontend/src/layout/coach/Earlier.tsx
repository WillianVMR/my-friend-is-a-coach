import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useId, useRef, useState } from 'react'
import { deleteConversation } from '../../api/coach'
import { explain } from '../../api/explain'
import type { ConversationListed } from '../../api/types'
import { formatDayOfInstant } from '../../format'
import styles from './coach.module.css'

/**
 * The earlier conversations, newest first, each opened by its title, each
 * with Delete, which asks once before the conversation is removed.
 */
export function Earlier({
  conversations,
  onOpen,
  onDeleted,
}: {
  conversations: ConversationListed[]
  onOpen: (id: string) => void
  onDeleted: (id: string) => void
}) {
  const client = useQueryClient()
  const headingId = useId()
  const [asking, setAsking] = useState<string | null>(null)
  const [deleting, setDeleting] = useState(false)
  const [problem, setProblem] = useState<string | null>(null)
  const deleteButtons = useRef(new Map<string, HTMLButtonElement>())
  // The Delete button the focus goes back to once the question is gone.
  const focusBack = useRef<string | null>(null)

  useEffect(() => {
    const id = focusBack.current
    if (id === null) return
    focusBack.current = null
    deleteButtons.current.get(id)?.focus()
  })

  if (conversations.length === 0) return null

  function ask(id: string) {
    setProblem(null)
    setAsking(id)
  }

  function keep(id: string) {
    focusBack.current = id
    setProblem(null)
    setAsking(null)
  }

  async function remove(id: string) {
    setDeleting(true)
    setProblem(null)
    try {
      await deleteConversation(client, id)
      setAsking(null)
      onDeleted(id)
    } catch (error) {
      setProblem(explain(error))
    } finally {
      setDeleting(false)
    }
  }

  return (
    <section aria-labelledby={headingId} className={styles.earlier}>
      <h3 id={headingId}>Earlier conversations</h3>
      <ul>
        {conversations.map((conversation) => (
          <li key={conversation.id}>
            {asking === conversation.id ? (
              <DeleteQuestion
                title={conversation.title}
                deleting={deleting}
                problem={problem}
                onDelete={() => void remove(conversation.id)}
                onKeep={() => keep(conversation.id)}
              />
            ) : (
              <div className={styles.listed}>
                <button
                  type="button"
                  className={styles.open}
                  onClick={() => onOpen(conversation.id)}
                >
                  <span className={styles.title}>{conversation.title}</span>{' '}
                  <span className={styles.day}>
                    {formatDayOfInstant(conversation.started_at)}
                  </span>
                </button>
                <button
                  type="button"
                  ref={(button) => {
                    if (button)
                      deleteButtons.current.set(conversation.id, button)
                    else deleteButtons.current.delete(conversation.id)
                  }}
                  className={styles.quiet}
                  aria-label={`Delete ${conversation.title}`}
                  onClick={() => ask(conversation.id)}
                >
                  Delete
                </button>
              </div>
            )}
          </li>
        ))}
      </ul>
    </section>
  )
}

/** Asked once before a conversation is removed, in place of its row. */
function DeleteQuestion({
  title,
  deleting,
  problem,
  onDelete,
  onKeep,
}: {
  title: string
  deleting: boolean
  problem: string | null
  onDelete: () => void
  onKeep: () => void
}) {
  const questionId = useId()
  const group = useRef<HTMLDivElement>(null)
  useEffect(() => group.current?.focus(), [])

  return (
    <div
      ref={group}
      role="group"
      aria-labelledby={questionId}
      tabIndex={-1}
      className={styles.question}
    >
      <p id={questionId}>Delete &ldquo;{title}&rdquo;? It cannot be undone.</p>
      {problem !== null && (
        <p role="alert" className={styles.problem}>
          {problem}
        </p>
      )}
      <div className={styles.questionButtons}>
        <button
          type="button"
          className="button"
          disabled={deleting}
          onClick={onDelete}
        >
          Delete it
        </button>
        <button type="button" className={styles.quiet} onClick={onKeep}>
          Keep it
        </button>
      </div>
    </div>
  )
}
