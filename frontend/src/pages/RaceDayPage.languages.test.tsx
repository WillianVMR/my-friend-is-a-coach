import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { RaceDay } from '../api/types'
import { loggedIn, stubBackend } from '../test/backend'
import { coachOffRoutes } from '../test/coach'
import { raceDay10kExample, raceDayHalfExample } from '../test/examples'
import { accountLanguageRoutes, speaking } from '../test/language'
import { figures } from '../test/read'
import { renderApp } from '../test/render'

/**
 * The page of an event's race day in Portuguese and Spanish, from the made-up
 * examples. Names and the server's sentences are as the stubbed server sends
 * them, in English.
 */

const HALF = raceDayHalfExample
const TEN_K = raceDay10kExample

const SAID = [
  {
    language: 'pt',
    back: 'Voltar ao calendário',
    raceDay: 'Dia da prova',
    half: 'Dia da prova · domingo, 13 de junho de 2027 · Triathlon, Meia distância · Prioridade A',
    legs: 'Os trechos',
    swim: {
      heading: 'Natação · 1.900 m',
      figures: {
        Faixa: '1:52–1:56/100 m',
        'A partir de': 'CSS +2 a +6 s por 100 m',
        Tempo: '35 min 28 s a 36 min 44 s',
      },
    },
    bike: {
      heading: 'Bike · 90,0 km',
      figures: {
        Faixa: '128–139 bpm',
        'A partir de': '81–88% do LTHR',
        'Equivalente em potência': '185–199 W (77–83% do FTP)',
      },
      whole: ['128–139 bpm', '81–88%', '185–199 W', '(77–83%'],
    },
    run: {
      heading: 'Corrida · 21,1 km',
      figures: {
        Faixa: '5:08–5:26/km',
        'A partir de': '86–91% da velocidade de limiar',
        'Teto de frequência cardíaca': '153 bpm (92% do LTHR da corrida)',
        Tempo: '1 h 48 min 19 s a 1 h 54 min 39 s',
      },
    },
    lastSent: 'Enviado pela última vez em 1 de jun. de 2026, 07:30.',
    publish: 'Publicar no Intervals.icu a partir de Planejamento',
    warmup: 'Aquecimento',
    warmups: 'Aquecimentos',
    swimWarmup: 'Natação · 8 min',
    bikeWarmup: 'Bike · 8 min',
    steps: 'Etapas',
    lines: [
      'Aquecimento · 6 min · 1:58–2:04/100 m · CSS +8 a +14 s por 100 m',
      '2 ×Esforço · 15 s · 1:52–1:56/100 m · CSS +2 a +6 s por 100 m' +
        'Recuperação · 45 s · 1:58–2:04/100 m · CSS +8 a +14 s por 100 m',
    ],
    bikeStep:
      'Esforço · 5 min · 128–139 bpm · 81–88% do LTHR · potência 185–199 W (77–83% do FTP)',
    tenK: 'Dia da prova · sábado, 5 de dezembro de 2026 · Corrida · Prioridade C',
    theRace: 'A prova',
    notWorkedOut: {
      Faixa: 'Não calculada',
      'A partir de': '97–102% da velocidade de limiar',
    },
    setOne: 'Definir o ritmo de limiar da corrida em Configurações',
    setTwo: 'Definir o FTP e o LTHR da bike em Configurações',
    setThree:
      'Definir o ritmo de limiar da corrida, o LTHR da corrida e o CSS em Configurações',
  },
  {
    language: 'es',
    back: 'Volver al calendario',
    raceDay: 'Día de la prueba',
    half: 'Día de la prueba · domingo, 13 de junio de 2027 · Triatlón, Media distancia · Prioridad A',
    legs: 'Los segmentos',
    swim: {
      heading: 'Natación · 1900 m',
      figures: {
        Rango: '1:52–1:56/100 m',
        'A partir de': 'CSS +2 a +6 s por 100 m',
        Tiempo: '35 min 28 s a 36 min 44 s',
      },
    },
    bike: {
      heading: 'Bici · 90,0 km',
      figures: {
        Rango: '128–139 bpm',
        'A partir de': '81–88 % del LTHR',
        'Equivalente en potencia': '185–199 W (77–83 % del FTP)',
      },
      whole: ['128–139 bpm', '81–88 %', '185–199 W', '(77–83 %'],
    },
    run: {
      heading: 'Carrera · 21,1 km',
      figures: {
        Rango: '5:08–5:26/km',
        'A partir de': '86–91 % de la velocidad umbral',
        'Techo de frecuencia cardíaca':
          '153 bpm (92 % del LTHR de la carrera a pie)',
        Tiempo: '1 h 48 min 19 s a 1 h 54 min 39 s',
      },
    },
    lastSent: 'Enviado por última vez el 1 jun 2026, 07:30.',
    publish: 'Publicar en Intervals.icu desde Planificación',
    warmup: 'Calentamiento',
    warmups: 'Calentamientos',
    swimWarmup: 'Natación · 8 min',
    bikeWarmup: 'Bici · 8 min',
    steps: 'Pasos',
    lines: [
      'Calentamiento · 6 min · 1:58–2:04/100 m · CSS +8 a +14 s por 100 m',
      '2 ×Trabajo · 15 s · 1:52–1:56/100 m · CSS +2 a +6 s por 100 m' +
        'Recuperación · 45 s · 1:58–2:04/100 m · CSS +8 a +14 s por 100 m',
    ],
    bikeStep:
      'Trabajo · 5 min · 128–139 bpm · 81–88 % del LTHR · potencia 185–199 W (77–83 % del FTP)',
    tenK: 'Día de la prueba · sábado, 5 de diciembre de 2026 · Carrera · Prioridad C',
    theRace: 'La prueba',
    notWorkedOut: {
      Rango: 'No calculado',
      'A partir de': '97–102 % de la velocidad umbral',
    },
    setOne: 'Definir el ritmo umbral de la carrera a pie en Configuración',
    setTwo: 'Definir el FTP y el LTHR de la bici en Configuración',
    setThree:
      'Definir el ritmo umbral de la carrera a pie, el LTHR de la carrera a pie y el CSS en Configuración',
  },
] as const

/** Text with its spaces told as one: Spanish puts a hard one before a percent sign. */
const told = (said: string) => said.replace(/\s+/g, ' ').trim()
const text = (element: Element) => told(element.textContent ?? '')

/** Open the page of `race` in `language` and wait for its name. */
async function open(language: 'en' | 'pt' | 'es', race: RaceDay) {
  speaking(language)
  stubBackend({
    'GET /api/v1/auth/me': loggedIn,
    ...accountLanguageRoutes(language),
    ...coachOffRoutes,
    [`GET /api/v1/goals/${race.id}/race-day`]: () => Response.json(race),
  })
  renderApp(`/calendar/event/${race.id}`)
  await screen.findByRole('heading', { level: 1, name: race.name })
}

/** A leg by its heading, and its figures by name. */
function leg(heading: string) {
  const item = screen.getByRole('listitem', { name: heading })
  const said = Object.entries(figures(item.querySelector('dl')!))
  return {
    item,
    figures: Object.fromEntries(
      said.map(([name, value]) => [name, told(value)]),
    ),
  }
}

/** The 10K with other thresholds missing. */
const missing = (names: RaceDay['legs'][number]['missing']): RaceDay => ({
  ...TEN_K,
  legs: TEN_K.legs.map((one) => ({ ...one, missing: names })),
})

describe.each(SAID)('the page of a race day in $language', (said) => {
  it('says what the event is and each leg with what its range comes from', async () => {
    await open(said.language, HALF)

    expect(text(screen.getByText(said.raceDay).closest('p')!)).toBe(said.half)
    expect(screen.getByRole('region', { name: said.legs })).toBeInTheDocument()
    for (const one of [said.swim, said.bike, said.run]) {
      expect(leg(one.heading).figures).toEqual(one.figures)
    }
    expect(screen.getByRole('link', { name: said.back })).toHaveAttribute(
      'href',
      '/calendar?day=2027-06-13',
    )
  })

  it('keeps each range with its unit on one line', async () => {
    await open(said.language, HALF)

    const { item } = leg(said.bike.heading)
    expect(Array.from(item.querySelectorAll('dd span')).map(text)).toEqual(
      said.bike.whole,
    )
  })

  it('says when a leg was last sent, beside the server’s sentence as sent', async () => {
    await open(said.language, HALF)

    const { item } = leg(said.swim.heading)
    expect(within(item).getByText(said.lastSent)).toBeInTheDocument()
    expect(
      within(item).getByText(HALF.legs[0]!.published_sentence),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: said.publish })).toHaveAttribute(
      'href',
      '/planning#publish',
    )
  })

  it('says the steps of a warm-up, and a ride’s power in its line', async () => {
    await open(said.language, {
      ...HALF,
      warmups: [
        ...HALF.warmups,
        {
          sport: 'bike',
          seconds: 480,
          steps: [
            { kind: 'work', seconds: 300, target: HALF.legs[1]!.target! },
          ],
          sentences: [],
        },
      ],
    })

    const warmups = screen.getByRole('region', { name: said.warmups })
    const stepsOf = (name: string) =>
      Array.from(
        within(within(warmups).getByRole('group', { name })).getByRole('list', {
          name: said.steps,
        }).children,
      ).map(text)
    expect(stepsOf(said.swimWarmup)).toEqual(said.lines)
    expect(stepsOf(said.bikeWarmup)).toEqual([said.bikeStep])
  })

  it('says a race of one leg, a range not worked out and the threshold to set', async () => {
    await open(said.language, TEN_K)

    expect(text(screen.getByText(said.raceDay).closest('p')!)).toBe(said.tenK)
    const race = screen.getByRole('region', { name: said.theRace })
    expect(
      Object.fromEntries(
        Object.entries(figures(race.querySelector('dl')!)).map(
          ([name, value]) => [name, told(value)],
        ),
      ),
    ).toEqual(said.notWorkedOut)
    expect(
      screen.getByRole('region', { name: said.warmup }),
    ).toBeInTheDocument()
    expect(screen.getByRole('link', { name: said.setOne })).toHaveAttribute(
      'href',
      '/settings#thresholds',
    )
  })

  it('names the page when the race day cannot be shown', async () => {
    speaking(said.language)
    stubBackend({
      'GET /api/v1/auth/me': loggedIn,
      ...accountLanguageRoutes(said.language),
      ...coachOffRoutes,
      [`GET /api/v1/goals/${HALF.id}/race-day`]: () =>
        Response.json({ detail: 'Made-up sentence' }, { status: 404 }),
    })
    renderApp(`/calendar/event/${HALF.id}`)

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Made-up sentence.',
    )
    expect(
      screen.getByRole('heading', { level: 1, name: said.raceDay }),
    ).toBeInTheDocument()
  })
})

describe.each([
  {
    language: 'en',
    setTwo: "Set the FTP and the bike's LTHR in Settings",
    setThree:
      "Set the run's threshold pace, the run's LTHR and the CSS in Settings",
  } as const,
  ...SAID,
])('several thresholds to set, in $language', (said) => {
  it('are a list of two inside the link', async () => {
    await open(said.language, missing(['ftp', 'lthr']))
    expect(screen.getByRole('link', { name: said.setTwo })).toBeInTheDocument()
  })

  it('are a list of three inside the link', async () => {
    await open(said.language, missing(['threshold_pace', 'run_lthr', 'css']))
    expect(
      screen.getByRole('link', { name: said.setThree }),
    ).toBeInTheDocument()
  })
})
