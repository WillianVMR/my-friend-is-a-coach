import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import { besideAnActivity } from '../../test/activityPage'
import { loggedIn, stubBackend } from '../../test/backend'
import { givenWith } from '../../test/checkIn'
import { coachOffRoutes } from '../../test/coach'
import { activityExample } from '../../test/examples'
import { accountLanguageRoutes, speaking } from '../../test/language'
import { renderApp } from '../../test/render'
import { wordsNow } from '../../words/catalog'
import { cardWords } from './cardWords'

/** How a workout went, in Portuguese and Spanish. The answer is made up. */

const SAID = [
  {
    language: 'pt',
    heading: 'Como foi',
    line: 'Esforço 9 de 10 · Você se sentiu sem força',
    why: 'Por quê: cansaço, dormi mal e calor',
    change: 'Alterar',
    remove: 'Remover',
    effort: 'Esforço',
    felt: 'Como você se sentiu',
    asksWhy: 'Por quê?',
    hardest: '10, Máximo',
    feels: ['Forte', 'Bem', 'Normal', 'Mal', 'Sem força'],
    save: 'Salvar',
    card: ['Como foi?', 'Como foi?'],
  },
  {
    language: 'es',
    heading: 'Cómo fue',
    line: 'Esfuerzo 9 de 10 · Te sentiste débil',
    why: 'Por qué: cansancio, dormí mal y calor',
    change: 'Modificar',
    remove: 'Quitar',
    effort: 'Esfuerzo',
    felt: 'Cómo te sentiste',
    asksWhy: '¿Por qué?',
    hardest: '10, Máximo',
    feels: ['Fuerte', 'Bien', 'Normal', 'Mal', 'Débil'],
    save: 'Guardar',
    card: ['¿Cómo fue?', '¿Cómo fue?'],
  },
] as const

it.each(SAID)('says how it went in $language', async (said) => {
  const user = userEvent.setup()
  speaking(said.language)
  stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    ...accountLanguageRoutes(said.language),
    ...coachOffRoutes,
    [`GET /api/v1/activities/${activityExample.id}`]: () =>
      Response.json(activityExample),
    ...besideAnActivity(activityExample.id, undefined, {
      checkIn: givenWith({
        effort: 9,
        feel: 'weak',
        reasons: ['tired', 'slept_badly', 'heat'],
      }),
    }),
  })
  renderApp(`/calendar/activity/${activityExample.id}`)

  expect(await screen.findByText(said.line)).toBeInTheDocument()
  expect(screen.getByRole('region', { name: said.heading })).toBeInTheDocument()
  expect(screen.getByText(said.why)).toBeInTheDocument()
  expect(screen.getByRole('button', { name: said.remove })).toBeInTheDocument()

  await user.click(screen.getByRole('button', { name: said.change }))
  const effort = screen.getByRole('group', { name: said.effort })
  expect(
    within(effort).getByRole('radio', { name: said.hardest }),
  ).toBeInTheDocument()
  expect(
    within(screen.getByRole('group', { name: said.felt }))
      .getAllByRole('radio')
      .map((one) => one.parentElement?.textContent),
  ).toEqual(said.feels)
  expect(screen.getByRole('group', { name: said.asksWhy })).toBeInTheDocument()
  expect(screen.getByRole('button', { name: said.save })).toBeInTheDocument()
})

it.each(SAID)('asks on a card in $language', ({ language, card }) => {
  speaking(language)
  const words = wordsNow(cardWords)
  expect([words.howDidItGo, words.howDidItGoShort]).toEqual(card)
})
