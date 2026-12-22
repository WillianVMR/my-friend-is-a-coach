import { render, screen } from '@testing-library/react'
import type { ReactNode } from 'react'
import { describe, expect, it } from 'vitest'
import { speaking } from '../test/language'
import { catalog, wordsNow } from './catalog'
import { listOf, plural } from './intl'
import { LANGUAGES } from './language'
import { useWords } from './useLanguage'

/** Made up: a string, a function of values, and one that holds an element. */
const words = catalog({
  en: {
    title: 'Week',
    sessions: (count: number) =>
      `${count} ${plural(count, { one: 'session', other: 'sessions' })}`,
    moved: (day: ReactNode, from: string) => (
      <>
        Moved from {from} to {day}
      </>
    ),
  },
  pt: {
    title: 'Semana',
    sessions: (count) =>
      `${count} ${plural(count, { one: 'sessão', other: 'sessões' })}`,
    moved: (day, from) => (
      <>
        Para {day}, antes em {from}
      </>
    ),
  },
  es: {
    title: 'Semana',
    sessions: (count) =>
      `${count} ${plural(count, { one: 'sesión', other: 'sesiones' })}`,
    moved: (day, from) => (
      <>
        De {from} a {day}
      </>
    ),
  },
})

function Example() {
  const said = useWords(words)
  return (
    <section aria-label={said.title}>
      <p>{said.sessions(2)}</p>
      <p>{said.moved(<strong>B</strong>, 'A')}</p>
    </section>
  )
}

describe('the words of a component', () => {
  it.each([
    ['en', 'Week', '2 sessions', 'Moved from A to B'],
    ['pt', 'Semana', '2 sessões', 'Para B, antes em A'],
    ['es', 'Semana', '2 sesiones', 'De A a B'],
  ] as const)('are those of %s', (language, title, sessions, moved) => {
    speaking(language)
    render(<Example />)

    const section = screen.getByRole('region', { name: title })
    expect(section).toHaveTextContent(`${sessions}${moved}`)
    expect(screen.getByText('B').tagName).toBe('STRONG')
  })

  it('are to be had outside a component too', () => {
    speaking('pt')
    expect(wordsNow(words).sessions(1)).toBe('1 sessão')
  })
})

describe('the form a number takes', () => {
  const form = (count: number) => plural(count, { one: 'one', other: 'other' })

  it.each([
    ['en', ['other', 'one', 'other', 'other', 'other']],
    ['pt', ['one', 'one', 'one', 'other', 'other']],
    ['es', ['other', 'one', 'other', 'other', 'other']],
  ] as const)('is that of %s', (language, forms) => {
    speaking(language)
    // A million has a form of its own in Portuguese and Spanish; not given, it is `other`.
    expect([0, 1, 1.5, 2, 1_000_000].map(form)).toEqual(forms)
  })
})

describe('a list', () => {
  it.each([
    ['en', 'bike, run and swim'],
    ['pt', 'bike, run e swim'],
    ['es', 'bike, run y swim'],
  ] as const)('is joined as in %s', (language, joined) => {
    speaking(language)
    expect(listOf(['bike', 'run', 'swim'])).toBe(joined)
  })

  it.each(LANGUAGES)('of one or of none has no joining word in %s', (one) => {
    speaking(one)
    expect(listOf(['bike'])).toBe('bike')
    expect(listOf([])).toBe('')
  })
})

/**
 * What the type check refuses. Nothing here runs: `pnpm typecheck` fails when
 * one of these stops being an error.
 */
export function refusedByTheTypeCheck() {
  const en = { title: 'Week', days: (count: number) => `${count} days` }
  const good = { title: 'Semana', days: (count: number) => `${count} dias` }

  // The measure: this one is right.
  catalog({ en, pt: good, es: good })

  // A language is missing.
  // @ts-expect-error
  catalog({ en, pt: good })

  // An entry is missing.
  // @ts-expect-error
  catalog({ en, pt: { title: 'Semana' }, es: good })

  // One entry too many.
  // @ts-expect-error
  catalog({ en, pt: { ...good, more: 'Mais' }, es: good })
  catalog({
    en: { title: 'Week' },
    pt: { title: 'Semana' },
    // @ts-expect-error
    es: { title: 'Semana', more: 'Más' },
  })

  // A function that takes another kind of value.
  const ofText = { title: 'Semana', days: (count: string) => `${count} dias` }
  // @ts-expect-error
  catalog({ en, pt: good, es: ofText })

  // A function that takes one value too many.
  const ofTwo = {
    title: 'Semana',
    days: (count: number, week: number) => `${count} ${week}`,
  }
  // @ts-expect-error
  catalog({ en, pt: ofTwo, es: good })

  // A function that leaves a value out.
  const ofNone = { title: 'Semana', days: () => 'dias' }
  // @ts-expect-error
  catalog({ en, pt: ofNone, es: good })

  // A string where the English takes a value.
  // @ts-expect-error
  catalog({ en, pt: { title: 'Semana', days: 'dias' }, es: good })

  // A function where the English is a string.
  // @ts-expect-error
  catalog({ en, pt: { ...good, title: () => 'Semana' }, es: good })

  // An element where the English gives a string, which may be a label.
  // @ts-expect-error
  catalog({ en, pt: { ...good, days: (n: number) => <b>{n}</b> }, es: good })

  // What a component asks for has to be there, and takes its values.
  const words = catalog({ en, pt: good, es: good })
  // @ts-expect-error
  void words.pt.nothing
  // @ts-expect-error
  void words.pt.days('2')
}
