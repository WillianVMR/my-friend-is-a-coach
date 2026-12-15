import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { Link } from 'react-router'
import {
  clientIds,
  useCoachStatus,
  useConversation,
  useConversations,
} from '../../api/coach'
import { explain } from '../../api/explain'
import type { CoachSaid, ShownMessage } from '../../api/types'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import styles from './coach.module.css'
import { Earlier } from './Earlier'
import { MessageBox } from './MessageBox'
import { Messages } from './Messages'
import { useTurn } from './useTurn'

/** What a screen asked of the coach: a sentence for the message box. */
export interface AskedOfCoach {
  text: string
}

/**
 * The coach (spec 4.2, 15): a region of the page, opened from the header on
 * every screen. A column beside the screen on a wide one, a sheet from the
 * bottom on a phone; the stylesheet moves it.
 *
 * It stays on the page from its first opening on, hidden while closed, so a
 * conversation and a turn that runs go on across screens. The coach is not
 * told which screen is open.
 */
export function CoachPanel({
  id,
  open,
  asked = null,
  onClose,
}: {
  id: string
  open: boolean
  /**
   * What a screen last asked of the coach (`useAskCoach`): a new object for
   * each ask. Its text goes in the message box while the box is empty and no
   * turn runs, and the box takes the keyboard.
   */
  asked?: AskedOfCoach | null
  /** Close it; the focus goes back to the button that opens it, unless the athlete goes elsewhere. */
  onClose: (returnFocus: boolean) => void
}) {
  const status = useCoachStatus()
  const connected = status.data?.connected === true
  const list = useConversations(connected)
  // The conversation the athlete chose, or null for a new one. Until they
  // choose, the newest is shown.
  const [chosen, setChosen] = useState<{ id: string | null } | null>(null)
  const listed = list.data?.conversations ?? []
  const shownId = chosen !== null ? chosen.id : (listed[0]?.id ?? null)
  const conversation = useConversation(
    shownId ?? '',
    connected && shownId !== null,
  )
  const [draft, setDraft] = useState('')
  const [refusal, setRefusal] = useState<string | null>(null)
  // The client_id of the last message sent from the box: what is put back
  // in the box when nothing of it was stored.
  const fromBox = useRef<string | null>(null)
  const giveBack = (said: CoachSaid) => {
    if (said.client_id === fromBox.current) {
      setDraft((now) => (now === '' ? said.text : now))
    }
  }
  const turn = useTurn({
    onStarted: (started) => setChosen({ id: started }),
    onRefused: (said, error) => {
      setRefusal(explain(error))
      giveBack(said)
    },
    onNotStored: (said, sentence) => {
      // Said where a refusal is, beside the text put back: nothing of the
      // turn is among the messages.
      if (sentence !== null) setRefusal(sentence)
      giveBack(said)
    },
  })
  const running = turn.live !== null

  // An ask not yet seen: its text, in the box as an unsent draft, if it may.
  const [seen, setSeen] = useState<AskedOfCoach | null>(null)
  if (asked !== seen) {
    setSeen(asked)
    if (asked !== null && !running) {
      setDraft((now) => (now.trim() === '' ? asked.text : now))
    }
  }

  const heading = useRef<HTMLHeadingElement>(null)
  const box = useRef<HTMLTextAreaElement>(null)
  const scroller = useRef<HTMLDivElement>(null)
  // Whether the focus is to go to the message box as soon as it is there.
  const toBox = useRef(false)
  // Whether the messages keep to the newest: until the athlete scrolls up.
  const keepToNewest = useRef(true)

  useEffect(() => {
    if (!open) return
    toBox.current = true
    heading.current?.focus()
  }, [open])

  // Asked by a screen while already open: the box takes the keyboard.
  useEffect(() => {
    if (asked === null) return
    if (box.current !== null) box.current.focus()
    else toBox.current = true
  }, [asked])

  useEffect(() => {
    if (toBox.current && box.current !== null) {
      toBox.current = false
      box.current.focus()
    } else if (status.isError || (status.isSuccess && !connected)) {
      toBox.current = false
    }
    const scrolling = scroller.current
    if (keepToNewest.current && scrolling !== null) {
      scrolling.scrollTop = scrolling.scrollHeight
    }
  })

  function onKeyDown(event: KeyboardEvent) {
    if (event.key === 'Escape' && !event.nativeEvent.isComposing) {
      event.preventDefault()
      onClose(true)
    }
  }

  function onScroll() {
    const scrolling = scroller.current
    if (scrolling === null) return
    keepToNewest.current =
      scrolling.scrollHeight - scrolling.scrollTop - scrolling.clientHeight < 32
  }

  function show(id: string | null) {
    setChosen({ id })
    setRefusal(null)
    keepToNewest.current = true
    toBox.current = true
  }

  function send(text: string) {
    const said: CoachSaid = { text, client_id: clientIds.make(), about: [] }
    fromBox.current = said.client_id
    setDraft('')
    setRefusal(null)
    setChosen({ id: shownId })
    keepToNewest.current = true
    void turn.send(shownId, said)
  }

  function tryAgain(message: ShownMessage) {
    if (message.client_id === null || shownId === null) return
    setRefusal(null)
    keepToNewest.current = true
    void turn.send(shownId, {
      text: message.text,
      client_id: message.client_id,
      // The server keeps what it stored; sent as it was.
      about: message.about.map(({ kind, id }) => ({ kind, id })),
    })
  }

  const live =
    turn.live !== null && turn.live.conversationId === shownId
      ? turn.live
      : null
  const notice =
    turn.notice !== null && turn.notice.conversationId === shownId
      ? turn.notice
      : null

  let body
  if (status.isPending) {
    body = <Pending />
  } else if (status.isError) {
    body = (
      <Problem
        error={status.error}
        retrying={status.isFetching}
        onRetry={() => void status.refetch()}
      />
    )
  } else if (!connected) {
    body = (
      <div className={styles.intro}>
        <p>The coach is not connected.</p>
        <p>
          <Link to="/settings#coach" onClick={() => onClose(false)}>
            See the Coach section in Settings
          </Link>
        </p>
      </div>
    )
  } else if (chosen === null && list.isPending) {
    body = <Pending />
  } else if (shownId === null && live === null) {
    body = (
      <>
        <p className={styles.intro}>
          Ask the coach about your training, your plan or the method. It reads
          and explains, and it can draft a week&apos;s brief for you to
          generate. It changes nothing itself.
        </p>
        {list.isError ? (
          <Problem
            error={list.error}
            retrying={list.isFetching}
            onRetry={() => void list.refetch()}
          />
        ) : (
          <Earlier
            conversations={listed}
            onOpen={show}
            onDeleted={(gone) => {
              if (gone === chosen?.id) setChosen({ id: null })
              toBox.current = true
            }}
          />
        )}
      </>
    )
  } else if (shownId !== null && conversation.data === undefined) {
    body = conversation.isError ? (
      <Problem
        error={conversation.error}
        retrying={conversation.isFetching}
        onRetry={() => void conversation.refetch()}
      />
    ) : (
      <Pending />
    )
  } else {
    body = (
      <Messages
        conversationId={shownId}
        messages={conversation.data?.messages ?? []}
        live={live}
        notice={notice}
        onTryAgain={tryAgain}
        onLeave={() => onClose(false)}
      />
    )
  }

  return (
    <>
      <section
        id={id}
        hidden={!open}
        // Named apart from the Coach section of Settings; its heading stays "Coach".
        aria-label="Coach panel"
        className={styles.panel}
        onKeyDown={onKeyDown}
      >
        <div className={styles.top}>
          <h2 ref={heading} tabIndex={-1}>
            Coach
          </h2>
          {connected && shownId !== null && (
            <button
              type="button"
              className={styles.quiet}
              disabled={running}
              onClick={() => show(null)}
            >
              New conversation
            </button>
          )}
          <button
            type="button"
            className={styles.quiet}
            onClick={() => onClose(true)}
          >
            Close
          </button>
        </div>
        <div ref={scroller} className={styles.scroller} onScroll={onScroll}>
          {body}
        </div>
        {connected && (
          <>
            <p role="status" className={styles.status}>
              {turn.live?.status ?? ''}
            </p>
            <MessageBox
              draft={draft}
              onType={setDraft}
              running={running}
              stopping={turn.live?.stopping ?? false}
              refusal={refusal}
              onSend={send}
              onStop={turn.stop}
              boxRef={box}
            />
          </>
        )}
      </section>
      {/*
       * The finished reply, heard once when it is complete, never piece by
       * piece. Beside the panel, not in it, so that it is heard even if the
       * panel was closed meanwhile.
       */}
      <div aria-live="polite" className={styles.hidden}>
        {turn.heard}
      </div>
    </>
  )
}
