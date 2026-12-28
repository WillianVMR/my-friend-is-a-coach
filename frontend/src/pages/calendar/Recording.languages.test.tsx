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
import { recordingWords, repeatsWords } from './recordingWords'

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

const REPEATS = [
  {
    language: 'pt',
    table: 'Tiros',
    heads: [
      'Tiro',
      'Mantido',
      'Desde o primeiro',
      'FC no fim',
      'Alvo',
      'No relógio',
    ],
    rows: [
      '1 de 3 210 W Abaixo da faixa — 123 bpm 211–225 W 0:00:03–0:00:05',
      '2 de 3 Sinalizado 2.415 W Acima da faixa — 126 bpm 211–225 W 0:00:05–0:00:07',
      '3 de 3 Não encontrado no registro. 211–225 W —',
    ],
    notes: [
      'As caixas sombreadas são o esforço planejado: cada uma tem a altura da faixa do alvo e fica onde o esforço foi feito.',
      'Sinalizado: uma verificação não confia em parte desse tiro. Os números estão como foram registrados.',
      'A frequência cardíaca no fim é a média dos últimos 30 segundos de cada tiro.',
      'A subida desde o primeiro tiro é dada para tiros de 4 min ou mais.',
    ],
    words: ['Bloco 2, 1 de 4', 'Esforço', 'sem valor'],
  },
  {
    language: 'es',
    table: 'Series',
    heads: [
      'Serie',
      'Mantenido',
      'Desde la primera',
      'FC al final',
      'Objetivo',
      'En el reloj',
    ],
    rows: [
      '1 de 3 210 W Por debajo del rango — 123 bpm 211–225 W 0:00:03–0:00:05',
      '2 de 3 Señalada 2415 W Por encima del rango — 126 bpm 211–225 W 0:00:05–0:00:07',
      '3 de 3 No se encontró en el registro. 211–225 W —',
    ],
    notes: [
      'Los recuadros sombreados son el trabajo planificado: cada uno tiene la altura de su rango objetivo y está donde se hizo el trabajo.',
      'Señalada: una comprobación no confía en parte de esa serie. Sus números están como se registraron.',
      'La frecuencia cardíaca al final es la media de los últimos 30 segundos de cada serie.',
      'La subida desde la primera serie se da para series de 4 min o más.',
    ],
    words: ['Bloque 2, 1 de 4', 'Trabajo', 'sin valor'],
  },
] as const

it.each(REPEATS)('has the repeats in $language', async (said) => {
  speaking(said.language)
  const work = activityRecordingExample.work!
  stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    ...accountLanguageRoutes(said.language),
    ...coachOffRoutes,
    [`GET /api/v1/activities/${activityExample.id}`]: () =>
      Response.json(activityExample),
    ...recordingRoute(activityExample.id, {
      ...activityRecordingExample,
      work: {
        ...work,
        repeats: work.repeats.map((row) =>
          row.number === 3 ? { ...row, found: false, starts_at: null } : row,
        ),
      },
    }),
  })
  renderApp(`/calendar/activity/${activityExample.id}`)

  const table = await screen.findByRole('table', { name: said.table })
  const [heads, ...rows] = within(table)
    .getAllByRole('row')
    .map((row) => [...row.children].map((cell) => cell.textContent))
  expect(heads).toEqual(said.heads)
  expect(rows.map((row) => row.join(' '))).toEqual(said.rows)
  for (const note of said.notes) {
    expect(screen.getByText(note)).toBeInTheDocument()
  }

  const words = wordsNow(repeatsWords)
  expect([words.placeInBlock(2, 1, 4), words.work, words.none]).toEqual(
    said.words,
  )
})
