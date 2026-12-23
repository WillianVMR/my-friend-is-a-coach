import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import type { Recording } from '../../api/types'
import { loggedIn, stubBackend } from '../../test/backend'
import { coachOffRoutes } from '../../test/coach'
import { activityExample, activityRecordingExample } from '../../test/examples'
import { accountLanguageRoutes, speaking } from '../../test/language'
import { figures } from '../../test/read'
import { recordingRoute } from '../../test/recording'
import { renderApp } from '../../test/render'
import { wordsNow } from '../../words/catalog'
import { recordingWords } from './recordingWords'

/** What was recorded, in Portuguese and Spanish, from the made-up example thinned to 5 seconds a point. */

const RECORDING: Recording = {
  ...activityRecordingExample,
  point_seconds: 5,
  seconds: activityRecordingExample.seconds.map((second) => second * 5),
}

const SAID = [
  {
    language: 'pt',
    recording: 'Registro',
    captions: ['Potência (W)', 'Frequência cardíaca (bpm)', 'Altitude (m)'],
    moment: 'Aos 0:00:00',
    numbers: {
      Potência: '182 W máxima 182 W',
      'Frequência cardíaca': '118 bpm máxima 118 bpm',
      Altitude: '742 m',
      Distância: '0,0 km',
    },
    slider: 'Momento mostrado nos gráficos',
    readOut:
      'Aos 0:00:45: potência sem leitura; frequência cardíaca 130 bpm, máxima 130 bpm; altitude 747 m; distância 0,1 km',
    notes: [
      'Cada ponto dos gráficos representa 5 segundos: a média e, na linha mais clara, o valor mais alto.',
      'Uma interrupção na linha é uma pausa ou um trecho sem leitura.',
      'Os trechos hachurados estão sinalizados no registro, listados abaixo.',
    ],
    show: 'Mostrar como tabela',
    hide: 'Ocultar a tabela',
    table: 'O registro, ponto a ponto',
    heads: [
      'Tempo',
      'Potência',
      'Potência máxima',
      'FC',
      'FC máxima',
      'Altitude',
      'Distância',
    ],
    run: [
      'Cada ponto dos gráficos representa 1 segundo: a média e, na linha mais clara, o mais rápido.',
      'Cada ponto dos gráficos representa 5 segundos: a média e, na linha mais clara, o ritmo mais rápido e a frequência cardíaca mais alta.',
      'mais rápido 3:58/km',
      'Ritmo mais rápido',
    ],
  },
  {
    language: 'es',
    recording: 'Registro',
    captions: ['Potencia (W)', 'Frecuencia cardíaca (bpm)', 'Altitud (m)'],
    moment: 'A los 0:00:00',
    numbers: {
      Potencia: '182 W máxima 182 W',
      'Frecuencia cardíaca': '118 bpm máxima 118 bpm',
      Altitud: '742 m',
      Distancia: '0,0 km',
    },
    slider: 'Momento mostrado en los gráficos',
    readOut:
      'A los 0:00:45: potencia sin lectura; frecuencia cardíaca 130 bpm, máxima 130 bpm; altitud 747 m; distancia 0,1 km',
    notes: [
      'Cada punto de los gráficos representa 5 segundos: la media y, en la línea más clara, el valor más alto.',
      'Un corte en la línea es una pausa o un tramo sin lectura.',
      'Los tramos rayados están señalados en el registro, listados abajo.',
    ],
    show: 'Mostrar como tabla',
    hide: 'Ocultar la tabla',
    table: 'El registro, punto a punto',
    heads: [
      'Tiempo',
      'Potencia',
      'Potencia máxima',
      'FC',
      'FC máxima',
      'Altitud',
      'Distancia',
    ],
    run: [
      'Cada punto de los gráficos representa 1 segundo: la media y, en la línea más clara, el más rápido.',
      'Cada punto de los gráficos representa 5 segundos: la media y, en la línea más clara, el ritmo más rápido y la frecuencia cardíaca más alta.',
      'más rápido 3:58/km',
      'Ritmo más rápido',
    ],
  },
] as const

it.each(SAID)('draws what was recorded in $language', async (said) => {
  const user = userEvent.setup()
  speaking(said.language)
  stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    ...accountLanguageRoutes(said.language),
    ...coachOffRoutes,
    [`GET /api/v1/activities/${activityExample.id}`]: () =>
      Response.json(activityExample),
    ...recordingRoute(activityExample.id, RECORDING),
  })
  renderApp(`/calendar/activity/${activityExample.id}`)

  const chart = await screen.findByRole('slider', { name: said.slider })
  const recording = screen.getByRole('region', { name: said.recording })
  expect(
    [...recording.querySelectorAll('figcaption')].map((one) => one.textContent),
  ).toEqual(said.captions)
  expect(figures(screen.getByRole('group', { name: said.moment }))).toEqual(
    said.numbers,
  )
  for (const note of said.notes) {
    expect(within(recording).getByText(note)).toBeInTheDocument()
  }

  chart.focus()
  await user.keyboard('{End}{ArrowLeft}{ArrowLeft}')
  expect(chart).toHaveAttribute('aria-valuetext', said.readOut)

  await user.click(screen.getByRole('button', { name: said.show }))
  const table = screen.getByRole('table', { name: said.table })
  expect(
    within(table)
      .getAllByRole('columnheader')
      .map((one) => one.textContent),
  ).toEqual(said.heads)
  expect(screen.getByRole('button', { name: said.hide })).toBeInTheDocument()
})

it.each(SAID)('has the words of a run in $language', (said) => {
  speaking(said.language)
  const words = wordsNow(recordingWords)
  expect([
    words.pointsWithFastest(1),
    words.pointsWithBoth(5),
    words.fastest('3:58/km'),
    words.fastestPace,
  ]).toEqual(said.run)
})
