import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { FuelSaid } from '../../api/types'
import { loggedIn, stubBackend } from '../../test/backend'
import { checkInRoute } from '../../test/checkIn'
import { coachOffRoutes } from '../../test/coach'
import { planSessionExample } from '../../test/examples'
import { accountLanguageRoutes, speaking } from '../../test/language'
import { renderApp } from '../../test/render'

/** "Fuel" on the page of a planned session, in Portuguese and Spanish. Numbers made up. */

const SWIM: FuelSaid = {
  kind: 'not_in_water',
  low_g_per_hour: null,
  high_g_per_hour: null,
  low_g: null,
  high_g: null,
  lower_end_enough: false,
  mix_above_g_per_hour: null,
  practised_up_to_g_per_hour: null,
  by_brick: false,
}

const LEG: FuelSaid = {
  kind: 'range',
  low_g_per_hour: 37,
  high_g_per_hour: 71,
  low_g: 11,
  high_g: 1333,
  lower_end_enough: true,
  mix_above_g_per_hour: 53,
  practised_up_to_g_per_hour: 97,
  by_brick: true,
}

describe.each([
  {
    language: 'pt',
    heading: 'Alimentação no treino',
    leg: [
      'Consuma de 37 a 71 g de carboidratos por hora: de 11 a 1.333 g neste treino.',
      'Em intensidade baixa, o limite inferior basta.',
      'Mais de 53 g por hora exige uma mistura de glicose e frutose.',
      'Com prática nos treinos, alguns atletas consomem até 97 g por hora de uma mistura assim.',
      'Até agora, os estudos não mostraram que isso faça você ir mais rápido do que com 71 g por hora.',
      'Este treino é um trecho de um brick, por isso o que consumir depende da duração do brick inteiro.',
      'Um ponto de partida baseado em recomendações publicadas, não um conselho feito para você.',
    ],
    swim: 'Não se consome nada na água, por isso um treino de natação não tem alvo.',
  },
  {
    language: 'es',
    heading: 'Alimentación en el entrenamiento',
    leg: [
      'Toma de 37 a 71 g de carbohidratos por hora: de 11 a 1333 g en esta sesión.',
      'A intensidad baja, basta con el límite inferior.',
      'Más de 53 g por hora requiere una mezcla de glucosa y fructosa.',
      'Con práctica en los entrenamientos, algunos atletas toman hasta 97 g por hora de una mezcla así.',
      'Hasta ahora, los estudios no han mostrado que eso te haga ir más rápido que con 71 g por hora.',
      'Esta sesión es un segmento de un brick, por eso lo que conviene tomar depende de la duración del brick entero.',
      'Un punto de partida basado en recomendaciones publicadas, no un consejo hecho para ti.',
    ],
    swim: 'En el agua no se toma nada, por eso una sesión de natación no tiene objetivo.',
  },
] as const)('the fuel of a planned session in $language', (said) => {
  async function part(fuel: FuelSaid) {
    speaking(said.language)
    stubBackend({
      'GET /api/v1/auth/me': loggedIn,
      ...accountLanguageRoutes(said.language),
      ...coachOffRoutes,
      [`GET /api/v1/plan/sessions/${planSessionExample.id}`]: () =>
        Response.json({ ...planSessionExample, fuel }),
      ...checkInRoute(planSessionExample.done!.activity_id),
    })
    renderApp(`/calendar/planned/${planSessionExample.id}`)
    const region = await screen.findByRole('region', { name: said.heading })
    return within(region)
      .getAllByRole('paragraph')
      .map((one) => one.textContent)
  }

  it('says a range with all that goes with it', async () => {
    expect(await part(LEG)).toEqual(said.leg)
  })

  it('says that a swim has no target', async () => {
    expect((await part(SWIM))[0]).toBe(said.swim)
  })
})
