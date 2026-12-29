import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { PlannedSessionDetail, SessionStep } from '../api/types'
import { loggedIn, stubBackend } from '../test/backend'
import { checkInRoute } from '../test/checkIn'
import { coachOffRoutes } from '../test/coach'
import {
  planSessionBenchmarkExample,
  planSessionExample,
} from '../test/examples'
import { accountLanguageRoutes, speaking } from '../test/language'
import { figures } from '../test/read'
import { renderApp } from '../test/render'
import { onAPhone } from '../test/viewport'

/**
 * The page of a planned session in Portuguese and Spanish, from the made-up
 * example with some of it changed. Titles, the server's sentences and the
 * workout text are as the stubbed server sends them, in English.
 */

const SESSION = `GET /api/v1/plan/sessions/${planSessionExample.id}`
const PAGE = `/calendar/planned/${planSessionExample.id}`

const SAID = [
  {
    language: 'pt',
    back: 'Voltar ao calendário',
    open: 'Abrir Planejamento',
    change: 'Alterar em Planejamento',
    session: 'Treino planejado',
    ride: 'Pedal planejado · ter., 24 de nov. de 2026, 17:00 · No rolo',
    run: 'Corrida planejada · ter., 24 de nov. de 2026, 17:00 · Na esteira',
    swim: 'Natação planejada · ter., 24 de nov. de 2026, 17:00 · Em águas abertas',
    numbers: 'Números',
    figures: { Duração: '1 h 3 min', 'Carga planejada': '72,5' },
    key: 'Treino-chave',
    whatWasDone: 'O que foi feito',
    from: 'Alvos calculados a partir de',
    thresholds: 'Os limiares dos quais vieram os alvos',
    ofRide: { FTP: '250 W', LTHR: 'Nenhum' },
    ofRun: { 'Ritmo de limiar': '4:30/km', LTHR: '170 bpm' },
    ofSwim: { CSS: 'Nenhum' },
    steps: 'Etapas',
    lines: [
      'Aquecimento · 20 min · 140–188 W · 56–75% do FTP',
      '4 ×Esforço · 4 min · 265–288 W · 106–115% do FTPRecuperação · 3 min · 113–138 W · 45–55% do FTP',
      'Desaquecimento · 15 min · 113–163 W · 45–65% do FTP',
    ],
    ofLthr: 'Esforço · 10 min · 112–133 bpm · 70–83% do LTHR',
    ofSpeed: 'Esforço · 10 min · 5:07–5:38/km · 80–88% da velocidade de limiar',
    ofCss: 'Esforço · 1.500 m · 1:53–1:59/100 m',
    ceiling:
      'Frequência cardíaca de no máximo 155 bpm (5 batimentos abaixo do LTHR).',
    oneBelow:
      'Frequência cardíaca pelo menos 1 batimento abaixo do seu LTHR. Confirme o LTHR da bike em Configurações para ver o teto em batimentos.',
    fiveBelow:
      'Frequência cardíaca pelo menos 5 batimentos abaixo do seu LTHR. Confirme o LTHR da corrida em Configurações para ver o teto em batimentos.',
    confirm: {
      bike: 'Confirme o LTHR da bike em Configurações',
      run: 'Confirme o LTHR da corrida em Configurações',
    },
    toBeSent: 'A enviar',
    notPublished: 'Não publicado',
    published: 'Publicado',
    publishedOn: 'Publicado em 24 de nov. de 2026, 21:15',
    anotherLength:
      'Intervals.icu leu este treino com outra duração: 1 h lá, 1 h 3 min aqui.',
    noText:
      'Este treino tem alvos de dois tipos, por isso não é possível escrever um texto de treino para ele.',
    leg: 'Trecho 1 de 2 de um brick: bike e depois corrida. Cada trecho começa quando o anterior termina.',
    double:
      'Treino 2 de 2 de um dia de limiar duplo: dois treinos de limiar no mesmo dia, cada um na sua própria janela.',
    marks: [
      'Alterado à mão',
      'Travado',
      'Quebra uma regra',
      'Escrito pelo treinador',
      'Não feito',
    ],
    thresholdsIn: 'Limiares em Configurações',
    benchmarkAt: 'Potência constante de 161 W, a partir de um FTP de 230 W.',
  },
  {
    language: 'es',
    back: 'Volver al calendario',
    open: 'Abrir Planificación',
    change: 'Modificar en Planificación',
    session: 'Sesión planificada',
    ride: 'Bici planificada · mar, 24 nov 2026, 17:00 · En rodillo',
    run: 'Carrera planificada · mar, 24 nov 2026, 17:00 · En cinta',
    swim: 'Natación planificada · mar, 24 nov 2026, 17:00 · En aguas abiertas',
    numbers: 'Números',
    figures: { Duración: '1 h 3 min', 'Carga planificada': '72,5' },
    key: 'Sesión clave',
    whatWasDone: 'Lo que se hizo',
    from: 'Objetivos calculados a partir de',
    thresholds: 'Los umbrales de los que salieron los objetivos',
    ofRide: { FTP: '250 W', LTHR: 'Ninguno' },
    ofRun: { 'Ritmo umbral': '4:30/km', LTHR: '170 bpm' },
    ofSwim: { CSS: 'Ninguno' },
    steps: 'Pasos',
    lines: [
      'Calentamiento · 20 min · 140–188 W · 56–75 % del FTP',
      '4 ×Trabajo · 4 min · 265–288 W · 106–115 % del FTPRecuperación · 3 min · 113–138 W · 45–55 % del FTP',
      'Enfriamiento · 15 min · 113–163 W · 45–65 % del FTP',
    ],
    ofLthr: 'Trabajo · 10 min · 112–133 bpm · 70–83 % del LTHR',
    ofSpeed: 'Trabajo · 10 min · 5:07–5:38/km · 80–88 % de la velocidad umbral',
    ofCss: 'Trabajo · 1500 m · 1:53–1:59/100 m',
    ceiling:
      'Frecuencia cardíaca de 155 bpm como máximo (5 latidos por debajo del LTHR).',
    oneBelow:
      'Frecuencia cardíaca al menos 1 latido por debajo de tu LTHR. Confirma el LTHR de la bici en Configuración para ver el techo en latidos.',
    fiveBelow:
      'Frecuencia cardíaca al menos 5 latidos por debajo de tu LTHR. Confirma el LTHR de la carrera a pie en Configuración para ver el techo en latidos.',
    confirm: {
      bike: 'Confirma el LTHR de la bici en Configuración',
      run: 'Confirma el LTHR de la carrera a pie en Configuración',
    },
    toBeSent: 'Por enviar',
    notPublished: 'No publicada',
    published: 'Publicada',
    publishedOn: 'Publicada el 24 nov 2026, 21:15',
    anotherLength:
      'Intervals.icu leyó este entrenamiento con otra duración: 1 h allí, 1 h 3 min aquí.',
    noText:
      'Esta sesión tiene objetivos de dos tipos, por eso no se puede escribir un texto de entrenamiento para ella.',
    leg: 'Segmento 1 de 2 de un brick: bici y luego carrera. Cada segmento empieza cuando termina el anterior.',
    double:
      'Sesión 2 de 2 de un día de doble umbral: dos sesiones de umbral en un mismo día, cada una en su propia franja.',
    marks: [
      'Modificada a mano',
      'Bloqueada',
      'Incumple una regla',
      'Escrita por el entrenador',
      'No hecha',
    ],
    thresholdsIn: 'Umbrales en Configuración',
    benchmarkAt: 'Potencia constante de 161 W, a partir de un FTP de 230 W.',
  },
] as const

/** What an element says, its spaces told as one: Spanish puts a hard one before a percent sign. */
const text = (element: Element) =>
  (element.textContent ?? '').replace(/\s+/g, ' ').trim()

/** A made-up step of ten minutes of work, with some of it changed. */
const step = (changes: Partial<SessionStep>): SessionStep => ({
  kind: 'work',
  seconds: 600,
  anchor: 'ftp',
  target: [220, 235],
  percent: [88, 94],
  metres: null,
  hr_ceiling: null,
  ...changes,
})

/** Made up: a plan that holds every threshold. */
const EVERY = {
  ftp: 250,
  lthr: 160,
  threshold_pace: 270,
  css: 100,
  run_lthr: 170,
}

describe.each(SAID)('the page of a planned session in $language', (said) => {
  function backend(answer: () => Response) {
    speaking(said.language)
    stubBackend({
      'GET /api/v1/auth/me': loggedIn,
      ...accountLanguageRoutes(said.language),
      ...coachOffRoutes,
      ...checkInRoute(planSessionExample.done!.activity_id),
      [SESSION]: answer,
    })
    renderApp(PAGE)
  }

  /** The page of the example with some of it changed, once it is there. */
  async function open(changes: Partial<PlannedSessionDetail> = {}) {
    backend(() => Response.json({ ...planSessionExample, ...changes }))
    await screen.findByRole('heading', {
      level: 1,
      name: planSessionExample.title,
    })
  }

  const thresholds = () =>
    figures(screen.getByRole('group', { name: said.thresholds }))
  const steps = () => screen.getByRole('list', { name: said.steps })
  const sent = () => screen.getByRole('region', { name: said.toBeSent })

  it('says what it is, its numbers, its steps and the ways out', async () => {
    await open({ snapshot: { ...planSessionExample.snapshot, lthr: null } })

    expect(screen.getByText(said.ride)).toBeInTheDocument()
    const numbers = screen.getByRole('group', { name: said.numbers })
    expect(figures(numbers)).toEqual(said.figures)
    expect(within(numbers).getByText(said.key)).toBeInTheDocument()
    expect(
      screen.getByRole('region', { name: said.whatWasDone }),
    ).toBeInTheDocument()
    expect(screen.getByText(said.from)).toBeInTheDocument()
    expect(thresholds()).toEqual(said.ofRide)
    expect(Array.from(steps().children).map(text)).toEqual(said.lines)
    expect(screen.getByRole('link', { name: said.back })).toHaveAttribute(
      'href',
      '/calendar?day=2026-11-24',
    )
    for (const name of [said.change, said.open]) {
      expect(screen.getByRole('link', { name })).toHaveAttribute(
        'href',
        '/planning',
      )
    }
  })

  it('leaves the workout text and the server’s sentence as sent', async () => {
    await open()

    expect(sent().querySelector('pre')?.textContent).toBe(
      planSessionExample.text,
    )
    expect(within(sent()).getByText(said.notPublished)).toBeInTheDocument()
    expect(
      screen.getByText(planSessionExample.reason.sentence),
    ).toBeInTheDocument()
  })

  it('says a share of a threshold with the article that threshold takes', async () => {
    await open({
      sport: 'run',
      environment: 'treadmill',
      snapshot: EVERY,
      steps: [
        step({ anchor: 'lthr', target: [112, 133], percent: [70, 83] }),
        step({
          anchor: 'threshold_pace',
          target: [307, 338],
          percent: [80, 88],
        }),
        step({
          anchor: 'css',
          target: [113, 119],
          percent: null,
          metres: 1500,
        }),
      ],
    })

    expect(screen.getByText(said.run)).toBeInTheDocument()
    expect(thresholds()).toEqual(said.ofRun)
    expect(Array.from(steps().children).map(text)).toEqual([
      said.ofLthr,
      said.ofSpeed,
      said.ofCss,
    ])
  })

  it('says a swim, where it is and that the plan had no CSS', async () => {
    await open({
      sport: 'swim',
      environment: 'open_water',
      snapshot: { ...EVERY, css: null },
    })

    expect(screen.getByText(said.swim)).toBeInTheDocument()
    expect(thresholds()).toEqual(said.ofSwim)
  })

  it('says a heart rate ceiling in beats, and one without them with the link inside its sentence', async () => {
    await open({
      steps: [
        step({ hr_ceiling: { below_lthr: 5, beats: 155 } }),
        step({ hr_ceiling: { below_lthr: 1, beats: null } }),
      ],
    })

    const [inBeats, without] = Array.from(steps().children)
    expect(text(inBeats!.querySelector('p')!)).toBe(said.ceiling)
    expect(text(without!.querySelector('p')!)).toBe(said.oneBelow)
    expect(
      screen.getByRole('link', { name: said.confirm.bike }),
    ).toHaveAttribute('href', '/settings#thresholds')
  })

  it('names the run’s LTHR in that link for a run', async () => {
    await open({
      sport: 'run',
      snapshot: EVERY,
      steps: [step({ hr_ceiling: { below_lthr: 5, beats: null } })],
    })

    expect(text(steps().querySelector('p')!)).toBe(said.fiveBelow)
    expect(
      screen.getByRole('link', { name: said.confirm.run }),
    ).toBeInTheDocument()
  })

  it('says when it was published, and the other length Intervals.icu read', async () => {
    await open({
      published: true,
      published_at: '2026-11-24T21:15:00Z',
      remote_seconds: 3600,
      length_agrees: false,
      text: null,
    })

    expect(within(sent()).getByText(said.publishedOn)).toBeInTheDocument()
    expect(within(sent()).getByText(said.anotherLength)).toBeInTheDocument()
    expect(within(sent()).getByText(said.noText)).toBeInTheDocument()
  })

  it('says it was published when no time was kept', async () => {
    await open({ published: true, published_at: null })

    expect(within(sent()).getByText(said.published)).toBeInTheDocument()
  })

  it('says its brick, its double threshold day, its marks and the way to the thresholds, on a phone too', async () => {
    onAPhone()
    await open({
      brick: { kind: 'bike_run', leg: 1, legs: 2 },
      double: { session: 2, sessions: 2 },
      origin: 'manual',
      locked: true,
      warned: true,
      written: true,
      missed: true,
      test: { marker: 'ftp', after: 'Made-up sentence.' },
    })

    expect(screen.getByText(said.leg)).toBeInTheDocument()
    expect(screen.getByText(said.double)).toBeInTheDocument()
    for (const mark of said.marks) {
      expect(screen.getByText(mark)).toBeInTheDocument()
    }
    expect(
      screen.getByRole('link', { name: said.thresholdsIn }),
    ).toHaveAttribute('href', '/settings#thresholds')
  })

  it('says a benchmark ride’s watts and the FTP they come from', async () => {
    await open({ benchmark: planSessionBenchmarkExample.benchmark })

    expect(screen.getByText(said.benchmarkAt)).toBeInTheDocument()
  })

  it('names the page when the session cannot be shown', async () => {
    backend(() =>
      Response.json({ detail: 'Made-up sentence' }, { status: 404 }),
    )

    expect(await screen.findByRole('alert')).toHaveTextContent(
      'Made-up sentence.',
    )
    expect(
      screen.getByRole('heading', { level: 1, name: said.session }),
    ).toBeInTheDocument()
  })
})
