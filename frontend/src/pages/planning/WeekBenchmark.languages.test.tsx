import { screen, waitFor, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { PlanSession, PlanWeeks } from '../../api/types'
import { loggedIn, stubBackend } from '../../test/backend'
import { coachOffRoutes } from '../../test/coach'
import { nothingToOfferRoutes } from '../../test/editOptions'
import {
  planExample,
  planWeeksExample,
  publishStatusExample,
} from '../../test/examples'
import { accountLanguageRoutes, speaking } from '../../test/language'
import { renderApp } from '../../test/render'
import { noReportRoutes } from '../../test/report'
import { serverSays } from '../../test/serverWords'

/**
 * The benchmark ride left out of a recovery week, in Portuguese and Spanish
 * (step B4, part 2), and why a ride the week holds is there (follow-up to
 * step B4). Each sentence is the server's, worded by the server for the
 * request's language: the screen says it as it comes. Each is held to the
 * server's own export of its words, so a catalog changed fails here until the
 * text below follows it.
 */

const ENGLISH =
  'This recovery week has no room for the benchmark ride, so it is planned without it.'

/** Why the ride is in its week, as the athlete accepted it on 2026-12-30. */
const ENGLISH_REASON =
  'The benchmark ride of your series: the same watts each time.'

const SAID = [
  {
    language: 'pt',
    week: 'Semana de 7 de dez. de 2026 a 13 de dez. de 2026',
    leftOut:
      'Esta semana de recuperação não tem espaço para o pedal de referência, por isso foi planejada sem ele.',
    ride: 'Pedal de referência',
    reason: 'O pedal de referência da sua série: sempre os mesmos watts.',
  },
  {
    language: 'es',
    week: 'Semana del 7 dic 2026 al 13 dic 2026',
    leftOut:
      'Esta semana de recuperación no tiene espacio para la sesión de referencia en bici, por eso se planificó sin ella.',
    ride: 'Sesión de referencia en bici',
    reason:
      'La sesión de referencia en bici de tu serie: siempre los mismos vatios.',
  },
] as const

const json = (body: unknown) => () => Response.json(body)

/**
 * The example's first week, a recovery week here, saying what the server says
 * of the ride; with `ride`, it holds the ride on its Sunday as Generate plans
 * it, titled and reasoned as the server words them.
 */
const weeks = (
  leftOut: string | null,
  ride?: { title: string; reason: string },
): PlanWeeks => {
  const week = planWeeksExample.weeks[0]!
  const held: PlanSession[] =
    ride === undefined
      ? []
      : [
          {
            ...week.sessions[0]!,
            id: '01938a2e-7c00-7000-8000-000000000031',
            day: '2026-12-13',
            start: '07:00',
            seconds: 4500,
            title: ride.title,
            sport: 'bike',
            environment: 'trainer',
            key: false,
            level: null,
            load: 57.2,
            reason: { case: 'fill', sentence: ride.reason },
            origin: 'engine',
            locked: false,
          },
        ]
  return {
    weeks: [
      {
        ...week,
        kind: 'recovery',
        sessions: [...week.sessions, ...held],
        benchmark_left_out: leftOut,
      },
    ],
  }
}

describe.each(SAID)('a recovery week in $language', (said) => {
  /** Open Planning on the week and answer with its section, once it is read. */
  async function openWeek(
    leftOut: string | null,
    ride?: { title: string; reason: string },
  ) {
    speaking(said.language)
    stubBackend({
      'GET /api/v1/auth/me': loggedIn,
      ...accountLanguageRoutes(said.language),
      ...coachOffRoutes,
      'GET /api/v1/plan': json(planExample),
      'GET /api/v1/plan/weeks?from=2026-12-02&to=2026-12-13': json(
        weeks(leftOut, ride),
      ),
      'GET /api/v1/publish/status': json(publishStatusExample),
      ...nothingToOfferRoutes,
      ...noReportRoutes,
    })
    renderApp('/planning')
    const region = await screen.findByRole('region', { name: said.week })
    await waitFor(() =>
      expect(within(region).getAllByRole('listitem').length).toBeGreaterThan(0),
    )
    return region
  }

  const paragraphs = (region: HTMLElement, line: string) =>
    Array.from(region.querySelectorAll('p')).filter(
      (one) => one.textContent === line,
    )

  it('is worded by the server as the text here has it', () => {
    expect(serverSays(ENGLISH, said.language)).toBe(said.leftOut)
  })

  it('says the benchmark ride left out in the server’s sentence, as it comes, once', async () => {
    const region = await openWeek(said.leftOut)

    expect(paragraphs(region, said.leftOut)).toHaveLength(1)
    // Nothing of it stays in English, and nothing is said twice.
    expect(paragraphs(region, ENGLISH)).toHaveLength(0)
  })

  it('says nothing of the ride in a week that was asked for none', async () => {
    const region = await openWeek(null)

    expect(paragraphs(region, said.leftOut)).toHaveLength(0)
    expect(paragraphs(region, said.reason)).toHaveLength(0)
  })

  it('words why the ride is in its week as the text here has it', () => {
    expect(serverSays(ENGLISH_REASON, said.language)).toBe(said.reason)
  })

  it('says why a ride the week holds is there in the server’s sentence, as it comes, once', async () => {
    const region = await openWeek(null, {
      title: said.ride,
      reason: said.reason,
    })

    expect(
      within(region).getByRole('link', { name: said.ride }),
    ).toBeInTheDocument()
    expect(paragraphs(region, said.reason)).toHaveLength(1)
    // Nothing of it stays in English.
    expect(paragraphs(region, ENGLISH_REASON)).toHaveLength(0)
  })
})
