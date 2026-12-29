import { screen, within } from '@testing-library/react'
import { expect, it } from 'vitest'
import { besideAnActivity } from '../../test/activityPage'
import { loggedIn, stubBackend } from '../../test/backend'
import { coachOffRoutes } from '../../test/coach'
import { activityExample, activitySteadyExample } from '../../test/examples'
import { accountLanguageRoutes, speaking } from '../../test/language'
import { renderApp } from '../../test/render'
import { steadyRoute } from '../../test/steady'
import { wordsNow } from '../../words/catalog'
import { steadyWords } from './steadyWords'

/** The steady work of a ride in Portuguese and Spanish, from the made-up example. */

const SAID = [
  {
    language: 'pt',
    heading: 'Trabalho constante',
    sentences: [
      'A relação entre potência e frequência cardíaca caiu 3,3% da primeira para a segunda metade.',
      'Desacoplamento: quanto mudou, entre as duas metades da parte constante, a potência que você manteve para cada batimento. Uma frequência cardíaca que sobe com a mesma potência aparece como uma queda.',
      'Medido de 0:10:00 a 1:10:00 do registro.',
      'O aplicativo tem um cálculo próprio para este número, por isso ele pode ser diferente do desacoplamento que o Intervals.icu mostra para o mesmo pedal.',
    ],
    table: 'As duas metades da parte constante',
    heads: ['Metade', 'Potência média', 'FC média'],
    first: ['Primeira', '185 W', '138 bpm'],
    rose: 'A relação entre potência e frequência cardíaca subiu 1,4% da primeira para a segunda metade.',
  },
  {
    language: 'es',
    heading: 'Trabajo constante',
    sentences: [
      'La relación entre potencia y frecuencia cardíaca bajó un 3,3\u00a0% de la primera mitad a la segunda.',
      'Desacoplamiento: cuánto cambió, entre las dos mitades de la parte constante, la potencia que mantuviste por cada latido. Una frecuencia cardíaca que sube con la misma potencia aparece como una bajada.',
      'Medido de 0:10:00 a 1:10:00 del registro.',
      'La aplicación tiene un cálculo propio para este número, por eso puede ser distinto del desacoplamiento que Intervals.icu muestra para la misma sesión en bici.',
    ],
    table: 'Las dos mitades de la parte constante',
    heads: ['Mitad', 'Potencia media', 'FC media'],
    first: ['Primera', '185 W', '138 bpm'],
    rose: 'La relación entre potencia y frecuencia cardíaca subió un 1,4\u00a0% de la primera mitad a la segunda.',
  },
] as const

it.each(SAID)('says the steady work in $language', async (said) => {
  speaking(said.language)
  stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    ...accountLanguageRoutes(said.language),
    ...coachOffRoutes,
    [`GET /api/v1/activities/${activityExample.id}`]: () =>
      Response.json(activityExample),
    ...besideAnActivity(activityExample.id),
    ...steadyRoute(activityExample.id, activitySteadyExample),
  })
  renderApp(`/calendar/activity/${activityExample.id}`)

  const steady = await screen.findByRole('region', { name: said.heading })
  expect(
    [...steady.querySelectorAll('p')].map((one) => one.textContent),
  ).toEqual(said.sentences)
  const rows = within(
    within(steady).getByRole('table', { name: said.table }),
  ).getAllByRole('row')
  expect(
    rows.slice(0, 2).map((row) => [...row.children].map((c) => c.textContent)),
  ).toEqual([said.heads, said.first])
})

it.each(SAID)('says in $language that it rose', ({ language, rose }) => {
  speaking(language)
  const percent = language === 'pt' ? '1,4%' : '1,4\u00a0%'
  expect(wordsNow(steadyWords).rose(percent)).toBe(rose)
})
