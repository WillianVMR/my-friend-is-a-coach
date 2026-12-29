import { useEffect, useRef, useState, type KeyboardEvent } from 'react'
import { Link } from 'react-router'
import {
  clientIds,
  useCoachStatus,
  useConversation,
  useConversations,
  type TurnEnding,
} from '../../api/coach'
import { explain, explainTurnEnding } from '../../api/explain'
import type { CoachSaid, ShownAbout, ShownMessage } from '../../api/types'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { changeWords } from '../../pages/planning/changeWords'
import { sectionName } from '../../pages/settings/sections'
import { useWords } from '../../words/useLanguage'
import { frameWords } from '../frameWords'
import styles from './coach.module.css'
import { Earlier } from './Earlier'
import { MessageBox } from './MessageBox'
import { Messages } from './Messages'
import { panelWords, turnStatusWords } from './panelWords'
import { useTurn } from './useTurn'

/** What a screen asked of the coach: a sentence for the message box, or a workout to attach. */
export type AskedOfCoach = { text: string } | { workout: ShownAbout }

/** The most workouts a message may point at (the server refuses more). */
const MOST_ATTACHED = 3

/** The workouts of `first`, then those of `then` not among them, three at most. */
function joined(first: ShownAbout[], then: ShownAbout[]): ShownAbout[] {
  const all = [...first]
  for (const one of then) {
    if (!all.some((had) => had.kind === one.kind && had.id === one.id)) {
      all.push(one)
    }
  }
  return all.slice(0, MOST_ATTACHED)
}

/** Why a message was not taken: refused before any stream, or ended with nothing of it stored. */
type Refusal = { error: unknown } | { ending: TurnEnding }

const inWords = (refusal: Refusal): string | null =>
  'ending' in refusal
    ? explainTurnEnding(refusal.ending)
    : explain(refusal.error)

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
   * turn runs; its workout is attached to what the box holds, even while a
   * turn runs. The box takes the keyboard.
   */
  asked?: AskedOfCoach | null
  /** Close it; the focus goes back to the button that opens it, unless the athlete goes elsewhere. */
  onClose: (returnFocus: boolean) => void
}) {
  const words = useWords(panelWords)
  const frame = useWords(frameWords)
  const statusWords = useWords(turnStatusWords)
  const { close } = useWords(changeWords)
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
  // What the box holds: the text typed, and the workouts attached to the
  // next message, which belong to the box as its text does.
  const [held, setHeld] = useState<{ draft: string; attached: ShownAbout[] }>({
    draft: '',
    attached: [],
  })
  const { draft, attached } = held
  const setDraft = (change: (now: string) => string) =>
    setHeld((now) => ({ ...now, draft: change(now.draft) }))
  const [tooMany, setTooMany] = useState(false)
  // Why the last message was not taken; put into words when it is drawn.
  const [refusal, setRefusal] = useState<Refusal | null>(null)
  // The last message sent from the box, and the workouts it pointed at: what
  // is put back in the box when nothing of it was stored.
  const fromBox = useRef<{ clientId: string; about: ShownAbout[] } | null>(null)
  // The workouts of the message whose turn runs, as its chips show them.
  const [sentAbout, setSentAbout] = useState<{
    clientId: string
    about: ShownAbout[]
  } | null>(null)
  const giveBack = (said: CoachSaid) => {
    const sent = fromBox.current
    if (sent === null || said.client_id !== sent.clientId) return
    // The text is put back only into an empty box, and the workouts with it,
    // before any attached since.
    setHeld((now) =>
      now.draft === ''
        ? { draft: said.text, attached: joined(sent.about, now.attached) }
        : now,
    )
  }
  const turn = useTurn({
    onStarted: (started) => setChosen({ id: started }),
    onRefused: (said, error) => {
      setRefusal({ error })
      giveBack(said)
    },
    onNotStored: (said, ending) => {
      // Said where a refusal is, beside the text put back: nothing of the
      // turn is among the messages.
      if (ending !== null) setRefusal({ ending })
      giveBack(said)
    },
  })
  const running = turn.live !== null

  // An ask not yet seen: its text, in the box as an unsent draft, if it may;
  // its workout, attached once and three at most.
  const [seen, setSeen] = useState<AskedOfCoach | null>(null)
  if (asked !== seen) {
    setSeen(asked)
    if (asked !== null && 'workout' in asked) {
      const { workout } = asked
      const had = attached.some(
        (one) => one.kind === workout.kind && one.id === workout.id,
      )
      if (!had && attached.length >= MOST_ATTACHED) {
        setTooMany(true)
      } else if (!had) {
        setHeld((now) => ({ ...now, attached: [...now.attached, workout] }))
        setTooMany(false)
      }
    } else if (asked !== null && !running) {
      const { text } = asked
      setDraft((now) => (now.trim() === '' ? text : now))
    }
  }

  function detach(workout: ShownAbout) {
    setHeld((now) => ({
      ...now,
      attached: now.attached.filter(
        (one) => one.kind !== workout.kind || one.id !== workout.id,
      ),
    }))
    setTooMany(false)
    box.current?.focus()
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
    const said: CoachSaid = {
      text,
      client_id: clientIds.make(),
      about: attached.map(({ kind, id }) => ({ kind, id })),
    }
    fromBox.current = { clientId: said.client_id, about: attached }
    setSentAbout({ clientId: said.client_id, about: attached })
    setHeld({ draft: '', attached: [] })
    setTooMany(false)
    setRefusal(null)
    setChosen({ id: shownId })
    keepToNewest.current = true
    void turn.send(shownId, said)
  }

  function tryAgain(message: ShownMessage) {
    if (message.client_id === null || shownId === null) return
    setRefusal(null)
    keepToNewest.current = true
    setSentAbout({ clientId: message.client_id, about: message.about })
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
        <p>{words.notConnected}</p>
        <p>
          <Link to="/settings#coach" onClick={() => onClose(false)}>
            {words.seeSection(sectionName('coach'), frame.settings)}
          </Link>
        </p>
      </div>
    )
  } else if (chosen === null && list.isPending) {
    body = <Pending />
  } else if (shownId === null && live === null) {
    body = (
      <>
        <p className={styles.intro}>{words.intro}</p>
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
        liveAbout={
          live !== null && sentAbout?.clientId === live.said.client_id
            ? sentAbout.about
            : []
        }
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
        aria-label={words.panel}
        className={styles.panel}
        onKeyDown={onKeyDown}
      >
        <div className={styles.top}>
          <h2 ref={heading} tabIndex={-1}>
            {frame.coach}
          </h2>
          {connected && shownId !== null && (
            <button
              type="button"
              className={styles.quiet}
              disabled={running}
              onClick={() => show(null)}
            >
              {words.newConversation}
            </button>
          )}
          <button
            type="button"
            className={styles.quiet}
            onClick={() => onClose(true)}
          >
            {close}
          </button>
        </div>
        <div ref={scroller} className={styles.scroller} onScroll={onScroll}>
          {body}
        </div>
        {connected && (
          <>
            <p role="status" className={styles.status}>
              {turn.live?.status ? statusWords[turn.live.status] : ''}
            </p>
            <MessageBox
              draft={draft}
              onType={(text) => setDraft(() => text)}
              attached={attached}
              tooMany={tooMany}
              onDetach={detach}
              running={running}
              stopping={turn.live?.stopping ?? false}
              refusal={refusal === null ? null : inWords(refusal)}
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
