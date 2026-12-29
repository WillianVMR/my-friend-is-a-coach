import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import type { Recording } from '../../api/types'
import { besideAnActivity } from '../../test/activityPage'
import { loggedIn, stubBackend } from '../../test/backend'
import { coachOffRoutes } from '../../test/coach'
import { activityExample, activityRecordingExample } from '../../test/examples'
import { accountLanguageRoutes, speaking } from '../../test/language'
import { figures } from '../../test/read'
import { renderApp } from '../../test/render'
import { wordsNow } from '../../words/catalog'
import { climbsWords, recordingWords, repeatsWords } from './recordingWords'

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
    captions: [
      'Potência (W)',
      'Frequência cardíaca (bpm)',
      'Altitude (m)',
      'Perfil de altitude (m)',
    ],
    moment: 'Aos 0:00:00',
    numbers: {
      Potência: '182 W máxima 182 W',
      'Frequência cardíaca': '118 bpm máxima 118 bpm',
      Altitude: '742 m',
      Inclinação: '0%',
      Distância: '0,0 km',
    },
    slider: 'Momento mostrado nos gráficos',
    readOut:
      'Aos 0:00:45: potência sem leitura; frequência cardíaca 130 bpm, máxima 130 bpm; altitude 762 m; inclinação 5%; distância 0,5 km',
    notes: [
      'Cada ponto dos gráficos representa 5 segundos: a média e, na linha mais clara, o valor mais alto.',
      'Uma interrupção na linha é uma pausa ou um trecho sem leitura.',
      'Os trechos hachurados estão sinalizados no registro, listados abaixo.',
      'O perfil de altitude é traçado pela distância, por isso a linha fica mais inclinada onde o percurso é mais íngreme. O gráfico de altitude acima dele é traçado pelo tempo.',
      'A inclinação em cada ponto é medida em um trecho de 100 m do percurso, com o ponto no meio.',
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
      'Inclinação',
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
    captions: [
      'Potencia (W)',
      'Frecuencia cardíaca (bpm)',
      'Altitud (m)',
      'Perfil de altitud (m)',
    ],
    moment: 'A los 0:00:00',
    numbers: {
      Potencia: '182 W máxima 182 W',
      'Frecuencia cardíaca': '118 bpm máxima 118 bpm',
      Altitud: '742 m',
      Pendiente: '0\u00a0%',
      Distancia: '0,0 km',
    },
    slider: 'Momento mostrado en los gráficos',
    readOut:
      'A los 0:00:45: potencia sin lectura; frecuencia cardíaca 130 bpm, máxima 130 bpm; altitud 762 m; pendiente 5\u00a0%; distancia 0,5 km',
    notes: [
      'Cada punto de los gráficos representa 5 segundos: la media y, en la línea más clara, el valor más alto.',
      'Un corte en la línea es una pausa o un tramo sin lectura.',
      'Los tramos rayados están señalados en el registro, listados abajo.',
      'El perfil de altitud sigue la distancia, por eso la línea se inclina más donde el recorrido es más empinado. El gráfico de altitud de arriba sigue el tiempo.',
      'La pendiente en cada punto se mide sobre un tramo de 100 m de recorrido centrado en él.',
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
      'Pendiente',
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
    ...besideAnActivity(activityExample.id, RECORDING),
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
      'Média',
      'FC desde o 1º tiro',
      'FC no fim',
      'Alvo',
      'Início e fim',
    ],
    rows: [
      '1 de 3 210 W Abaixo da faixa — 123 bpm 211–225 W 0:00:03–0:00:05',
      '2 de 3 Sinalizado 2.415 W Acima da faixa — 126 bpm 211–225 W 0:00:05–0:00:07',
      '3 de 3 Não encontrado no registro. 211–225 W —',
    ],
    notes: [
      'As áreas sombreadas mostram o esforço planejado: a altura é a faixa do alvo, e a posição é o momento em que o esforço foi feito.',
      'Sinalizado: uma verificação não confia em parte desse tiro. Os números estão como foram registrados.',
      'A FC no fim é a média dos últimos 30 segundos de cada tiro.',
      'A subida da FC desde o primeiro tiro só aparece em tiros de 4 min ou mais.',
    ],
    words: ['Bloco 2, tiro 1 de 4', 'Esforço', 'sem valor'],
  },
  {
    language: 'es',
    table: 'Series',
    heads: [
      'Serie',
      'Media',
      'FC desde la 1.ª serie',
      'FC al final',
      'Objetivo',
      'Inicio y fin',
    ],
    rows: [
      '1 de 3 210 W Por debajo del rango — 123 bpm 211–225 W 0:00:03–0:00:05',
      '2 de 3 Señalada 2415 W Por encima del rango — 126 bpm 211–225 W 0:00:05–0:00:07',
      '3 de 3 No se encontró en el registro. 211–225 W —',
    ],
    notes: [
      'Las áreas sombreadas muestran el trabajo planificado: la altura es el rango objetivo y la posición es el momento en que se hizo el trabajo.',
      'Señalada: una comprobación no confía en parte de esa serie. Sus números están como se registraron.',
      'La FC al final es la media de los últimos 30 segundos de cada serie.',
      'La subida de la FC desde la primera serie solo aparece en series de 4 min o más.',
    ],
    words: ['Bloque 2, serie 1 de 4', 'Trabajo', 'sin valor'],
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
    ...besideAnActivity(activityExample.id, {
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

const CLIMBS = [
  {
    language: 'pt',
    table: 'Subidas',
    heads: [
      'Subida',
      'Início e fim',
      'Extensão',
      'Ganho de altitude',
      'Inclinação',
      'Tempo',
      'Ganho de altitude por hora',
      'FC',
      'Potência',
    ],
    row: '1 Sinalizada 0:00:02–0:00:11 2,1 km 26 m 5,6% 9 s 1.050 m/h 126 bpm 759 W',
    notes: [
      'Nos gráficos de altitude, as áreas sombreadas são as subidas: cada uma vai do início ao topo, e a altura da área mostra o ganho de altitude.',
      'Sinalizada: uma verificação não confia em parte dessa subida. Os números estão como foram registrados.',
      'Médias ao longo da subida: inclinação, FC e potência.',
      'Aqui, uma subida tem 500 m ou mais, com inclinação média de 3% ou mais.',
      'O tempo é contado do início ao fim da subida no registro, incluindo as pausas no caminho.',
    ],
    least: '3%',
    words: [
      'Nenhuma subida aqui de 500 m ou mais com inclinação média de 3% ou mais.',
      'Ritmo',
    ],
  },
  {
    language: 'es',
    table: 'Subidas',
    heads: [
      'Subida',
      'Inicio y fin',
      'Longitud',
      'Desnivel',
      'Pendiente',
      'Tiempo',
      'Desnivel por hora',
      'FC',
      'Potencia',
    ],
    row: '1 Señalada 0:00:02–0:00:11 2,1 km 26 m 5,6\u00a0% 9 s 1050 m/h 126 bpm 759 W',
    notes: [
      'En los gráficos de altitud, las áreas sombreadas son las subidas: cada una va del inicio a la cima, y la altura del área muestra el desnivel.',
      'Señalada: una comprobación no confía en parte de esa subida. Sus números están como se registraron.',
      'Medias a lo largo de la subida: pendiente, FC y potencia.',
      'Aquí, una subida tiene 500 m o más, con una pendiente media del 3 % o más.',
      'El tiempo se cuenta del inicio al fin de la subida en el registro, incluidas las pausas en el camino.',
    ],
    least: '3 %',
    words: [
      'Ninguna subida aquí de 500 m o más con una pendiente media del 3 % o más.',
      'Ritmo',
    ],
  },
] as const

it.each(CLIMBS)('has the climbs in $language', async (said) => {
  speaking(said.language)
  const found = activityRecordingExample.climbs!
  stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    ...accountLanguageRoutes(said.language),
    ...coachOffRoutes,
    [`GET /api/v1/activities/${activityExample.id}`]: () =>
      Response.json(activityExample),
    ...besideAnActivity(activityExample.id, {
      ...activityRecordingExample,
      climbs: {
        ...found,
        climbs: found.climbs.map((row) => ({
          ...row,
          length_m: 2140,
          gradient_percent: 5.6,
          climb_rate_m_per_h: 1050,
        })),
      },
    }),
  })
  renderApp(`/calendar/activity/${activityExample.id}`)

  const table = await screen.findByRole('table', { name: said.table })
  const [heads, row] = within(table)
    .getAllByRole('row')
    .map((one) => [...one.children].map((cell) => cell.textContent))
  expect(heads).toEqual(said.heads)
  expect(row!.join(' ')).toBe(said.row)
  // The space before a percent sign is a hard one, which the page's text is read without.
  for (const note of said.notes) {
    expect(screen.getByText(note)).toBeInTheDocument()
  }

  const words = wordsNow(climbsWords)
  expect([words.noClimb('500 m', said.least), words.pace]).toEqual(said.words)
})
