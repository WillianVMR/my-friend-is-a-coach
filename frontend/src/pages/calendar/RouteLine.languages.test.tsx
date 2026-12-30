import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { expect, it } from 'vitest'
import type { ActivityRoute } from '../../api/types'
import { besideAnActivity } from '../../test/activityPage'
import { loggedIn, stubBackend } from '../../test/backend'
import { coachOffRoutes } from '../../test/coach'
import {
  activityExample,
  activityRecordingExample,
  activityRouteExample,
} from '../../test/examples'
import { accountLanguageRoutes, speaking } from '../../test/language'
import { routeRead } from '../../test/recording'
import { renderApp } from '../../test/render'
import { wordsNow } from '../../words/catalog'
import { routeWords } from './recordingWords'

/** The route, in Portuguese and Spanish, from the made-up example. */

const SAID = [
  {
    language: 'pt',
    show: 'Mostrar o percurso',
    asking: 'Pedindo o percurso ao Intervals.icu…',
    heading: 'Percurso',
    picture:
      'A forma do percurso, com o norte no alto e o início, o fim e 1 subida marcados.',
    marks: ['Início', 'Fim'],
    notes: [
      'A linha é a forma do percurso, com o norte no alto. Não há mapa por baixo dela, e nada aqui diz onde fica.',
      'O ponto é o momento mostrado nos gráficos.',
      'Os trechos mais grossos e escuros da linha são as subidas.',
    ],
    virtual:
      'O percurso é virtual, como os do Zwift, por isso não é onde você esteve.',
    two: 'A forma do percurso, com o norte no alto e o início, o fim e 2 subidas marcados.',
    map: 'O percurso em um mapa, com o início, o fim e 1 subida marcados.',
    zoom: ['Aproximar', 'Afastar'],
    ofTheMap:
      'As imagens do mapa vêm do OpenStreetMap, que vê a área mostrada. As suas posições não são guardadas.',
    unworded: [
      'Carregando o mapa…',
      'Não foi possível carregar o mapa, por isso esta é só a linha; recarregar a página pode trazê-lo.',
      'O percurso em um mapa, com o início e o fim marcados.',
    ],
  },
  {
    language: 'es',
    show: 'Mostrar el recorrido',
    asking: 'Pidiendo el recorrido a Intervals.icu…',
    heading: 'Recorrido',
    picture:
      'La forma del recorrido, con el norte arriba y el inicio, el fin y 1 subida marcados.',
    marks: ['Inicio', 'Fin'],
    notes: [
      'La línea es la forma del recorrido, con el norte arriba. No hay ningún mapa debajo, y nada aquí dice dónde está.',
      'El punto es el momento mostrado en los gráficos.',
      'Los tramos más gruesos y oscuros de la línea son las subidas.',
    ],
    virtual:
      'El recorrido es virtual, como los de Zwift, por eso no es donde estuviste.',
    two: 'La forma del recorrido, con el norte arriba y el inicio, el fin y 2 subidas marcados.',
    map: 'El recorrido en un mapa, con el inicio, el fin y 1 subida marcados.',
    zoom: ['Acercar', 'Alejar'],
    ofTheMap:
      'Las imágenes del mapa vienen de OpenStreetMap, que ve la zona mostrada. Tus posiciones no se guardan.',
    unworded: [
      'Cargando el mapa…',
      'No se pudo cargar el mapa, por eso esta es solo la línea; recargar la página puede traerlo.',
      'El recorrido en un mapa, con el inicio y el fin marcados.',
    ],
  },
] as const

async function shown(
  said: (typeof SAID)[number],
  route: ActivityRoute,
): Promise<void> {
  speaking(said.language)
  stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    ...accountLanguageRoutes(said.language),
    ...coachOffRoutes,
    [`GET /api/v1/activities/${activityExample.id}`]: () =>
      Response.json(activityExample),
    ...besideAnActivity(activityExample.id, activityRecordingExample),
    [routeRead(activityExample.id)]: () => Response.json(route),
  })
  renderApp(`/calendar/activity/${activityExample.id}`)

  await userEvent.click(await screen.findByRole('button', { name: said.show }))
}

it.each(SAID)('shows the line alone in $language', async (said) => {
  await shown(said, {
    ...activityRouteExample,
    latitude_deg: null,
    longitude_deg: null,
    virtual: true,
  })

  const picture = await screen.findByRole('img', { name: said.picture })
  expect(
    screen.getByRole('heading', { name: said.heading }),
  ).toBeInTheDocument()
  for (const mark of said.marks) {
    expect(within(picture).getByText(mark)).toBeInTheDocument()
  }
  for (const note of [...said.notes, said.virtual]) {
    expect(screen.getByText(note)).toBeInTheDocument()
  }

  const words = wordsNow(routeWords)
  expect([words.asking, words.pictureWithClimbs(2)]).toEqual([
    said.asking,
    said.two,
  ])
})

it.each(SAID)('shows the map in $language', async (said) => {
  await shown(said, activityRouteExample)

  const map = await screen.findByRole('group', { name: said.map })
  for (const mark of said.marks) {
    expect(within(map).getByText(mark)).toBeInTheDocument()
  }
  for (const name of said.zoom) {
    expect(within(map).getByRole('button', { name })).toBeInTheDocument()
  }
  for (const note of [said.ofTheMap, ...said.notes.slice(1)]) {
    expect(screen.getByText(note)).toBeInTheDocument()
  }

  const words = wordsNow(routeWords)
  expect([words.mapLoading, words.noMap, words.map]).toEqual(said.unworded)
})
