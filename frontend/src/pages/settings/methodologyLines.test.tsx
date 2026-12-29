import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type {
  Methodologies,
  MethodologyDetail,
  MethodologyPhase,
  MethodologySport,
  PhaseName,
} from '../../api/types'
import { stubBackend } from '../../test/backend'
import { methodologiesExample, methodologyExample } from '../../test/examples'
import { renderApp } from '../../test/render'
import { settingsRoutes } from '../../test/settings'

/**
 * Every form of the lines of the Methodology section that are put together
 * from pieces, in English. Each is read whole, so that wording the section
 * changes none of them. Every methodology is made up.
 */

/** The section with these methodologies, and the detail of the one chosen. */
async function open(
  methodologies: Partial<Methodologies> = {},
  detail: Partial<MethodologyDetail> = {},
) {
  stubBackend({
    ...settingsRoutes(),
    'GET /api/v1/methodologies': () =>
      Response.json({ ...methodologiesExample, ...methodologies }),
    'GET /api/v1/methodologies/made_up_polarized': () =>
      Response.json({ ...methodologyExample, ...detail }),
  })
  renderApp('/settings')
  return screen.findByRole('region', { name: 'Methodology' })
}

/** What the one chosen holds, opened. */
async function openDetail(detail: Partial<MethodologyDetail>) {
  const section = await open({}, detail)
  await userEvent.click(
    await within(section).findByText('What Made-up polarized holds'),
  )
  await within(section).findByRole('group', { name: 'The week' })
  return section
}

const texts = (inside: Element, selector: string) =>
  Array.from(inside.querySelectorAll(selector), (one) => one.textContent)

/** The example's second phase, with a length and key sessions of its own, under another name. */
const phase = (
  name: PhaseName,
  changes: Partial<MethodologyPhase> = {},
): MethodologyPhase => ({ ...methodologyExample.phases[1]!, name, ...changes })

const own = [methodologyExample.templates[0]!]

describe('the lines of the methodology chosen', () => {
  it('says which one is gone, by its id', async () => {
    const section = await open({ chosen: null, gone: 'made_up_other' })
    expect(
      (await within(section).findByText(/^The methodology chosen before/))
        .textContent,
    ).toBe(
      'The methodology chosen before, made_up_other, is no longer installed. Choose another one.',
    )
  })

  it('leads to the goal after the server’s warning', async () => {
    const section = await open({ not_meant_for_goal: 'Made up, for no goal.' })
    const warning = await within(section).findByText(/^Made up, for no goal/)
    expect(warning.textContent).toBe(
      'Made up, for no goal. The goal is set under Goal.',
    )
    expect(texts(warning, 'a')).toEqual(['Goal'])
  })

  it.each(['Made-up polarized', 'Hills 2'])(
    'names what it holds: %s',
    async (name) => {
      const [first, ...others] = methodologiesExample.installed
      const section = await open({
        installed: [{ ...first!, name }, ...others],
      })
      await within(section).findByRole('button', {
        name: 'Change the methodology',
      })
      expect(texts(section, 'summary')).toEqual([`What ${name} holds`])
    },
  )
})

describe('the lines of the week', () => {
  /** The texts of the group's own paragraphs. */
  async function week(detail: Partial<MethodologyDetail>) {
    const section = await openDetail(detail)
    return texts(
      within(section).getByRole('group', { name: 'The week' }),
      ':scope > p',
    )
  }

  const keySessions = (min: number, max: number) => ({
    key_sessions: {
      ...methodologyExample.key_sessions,
      per_week_min: min,
      per_week_max: max,
    },
    long_session: [],
  })

  it.each([
    [1, 1, 'Key sessions: 1 a week.'],
    [3, 3, 'Key sessions: 3 a week.'],
    [1, 2, 'Key sessions: 1 to 2 a week.'],
    [0, 3, 'Key sessions: 0 to 3 a week.'],
  ])('says %i to %i key sessions a week', async (min, max, said) => {
    expect(await week(keySessions(min, max))).toEqual([
      'In a week planned under 3 h, each share may miss by up to 20 min.',
      said,
    ])
  })

  it('says the most of each sport’s long session', async () => {
    const sports: MethodologySport[] = ['bike', 'run', 'swim']
    const said = await week({
      long_session: sports.map((sport, at) => ({
        sport,
        max_share_of_week: 0.2 + at / 10,
      })),
    })
    expect(said.slice(2)).toEqual([
      'The long ride: at most 20% of the week.',
      'The long run: at most 30% of the week.',
      'The long swim: at most 40% of the week.',
    ])
  })
})

describe('the lines of a phase', () => {
  it.each([
    ['base', 'Base', 'Shares of the week in base', 'Key sessions in base'],
    ['build', 'Build', 'Shares of the week in build', 'Key sessions in build'],
    ['peak', 'Peak', 'Shares of the week in peak', 'Key sessions in peak'],
    ['taper', 'Taper', 'Shares of the week in taper', 'Key sessions in taper'],
  ] as const)('names the phase %s', async (code, name, shares, sessions) => {
    const section = await openDetail({
      phases: [phase(code, { key_templates: own })],
    })
    const group = within(section).getByRole('group', { name })
    expect(texts(group, 'h4')).toEqual([name])
    expect(texts(group, 'caption')).toEqual([shares])
    expect(texts(group, 'h5')).toEqual([sessions])
  })

  it.each([
    [1, 'Length: 1 week.'],
    [2, 'Length: 2 weeks.'],
    [8, 'Length: 8 weeks.'],
  ])('says it lasts %i', async (weeks, said) => {
    const section = await openDetail({
      phases: [phase('peak', { weeks, per_week_min: 2, per_week_max: 2 })],
    })
    const group = within(section).getByRole('group', { name: 'Peak' })
    expect(texts(group, ':scope > p').slice(0, 2)).toEqual([
      said,
      'Key sessions: 2 a week.',
    ])
  })
})

describe('the lines of a source', () => {
  it('says what it backs after its author and year', async () => {
    const section = await openDetail({})
    const sources = within(section).getByRole('list', { name: 'Sources' })
    expect(texts(sources, 'li > span')).toEqual([
      'An invented book on easy riding',
      'A. Nobody, 2001',
      'Backs: intensity_distribution.zones',
      'An invented note',
      'B. Nobody',
      'Backs: progression.weekly_load',
    ])
  })

  it('lists two that have one title and back the same', async () => {
    const [first] = methodologyExample.sources
    const section = await openDetail({
      sources: [first!, { ...first!, author: 'C. Nobody', year: 2002 }],
    })
    const sources = within(section).getByRole('list', { name: 'Sources' })
    expect(texts(sources, 'li > span')).toEqual([
      'An invented book on easy riding',
      'A. Nobody, 2001',
      'Backs: intensity_distribution.zones',
      'An invented book on easy riding',
      'C. Nobody, 2002',
      'Backs: intensity_distribution.zones',
    ])
  })
})
