import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'
import type { SessionDone } from '../../api/types'
import { planSessionExample } from '../../test/examples'
import { speaking } from '../../test/language'
import { figures } from '../../test/read'
import { WhatWasDone } from './Matched'

/**
 * What was done of a planned session, in Portuguese and Spanish, from the
 * made-up example with some of it changed. The server's sentences are shown
 * as sent.
 */

const DONE = planSessionExample.done!
const CEILING = {
  beats: 155,
  seconds: 1440,
  above: 312,
  share_above: 0.216667,
  over: true,
}

const SAID = [
  {
    language: 'pt',
    heading: 'O que foi feito',
    untitled: 'Sem título',
    dayAndStart: 'qua., 25 de nov. de 2026, 07:10',
    doneOn:
      'Feito na quarta-feira, 25 de nov., não no dia para o qual foi planejado.',
    measured: {
      'Tempo feito': '1 h de 1 h 3 min no plano, 95,2%',
      'Carga feita': '61,5 de 72,5 no plano, 84,8%',
      'Esforço dentro da faixa':
        '13 min 12 s de 16 min, 82,5% por potência, como média de 30 segundos Abaixo da faixa 2 min Acima da faixa 48 s Não feito ou não lido 5 s',
      'Teto de frequência cardíaca':
        'Ultrapassado. 5 min 12 s acima de 155 bpm, 21,7% do esforço',
    },
    unmeasured: {
      'Tempo feito': 'Não registrado de 1 h 3 min no plano',
      'Carga feita': '40,0, do Intervals.icu de 72,5 no plano',
      'Esforço dentro da faixa': 'Não medido. Made-up work.',
      'Teto de frequência cardíaca': 'Não verificado. Made-up ceiling.',
    },
    noLoad: ['Carga feita', 'Nenhuma de 72,5 no plano'],
    held: [
      'Teto de frequência cardíaca',
      'Respeitado. 36 s acima do teto, 2,5% do esforço',
    ],
  },
  {
    language: 'es',
    heading: 'Lo que se hizo',
    untitled: 'Sin título',
    dayAndStart: 'mié, 25 nov 2026, 07:10',
    doneOn:
      'Hecha el miércoles, 25 nov, no el día para el que estaba planificada.',
    measured: {
      'Tiempo hecho': '1 h de 1 h 3 min en el plan, 95,2 %',
      'Carga hecha': '61,5 de 72,5 en el plan, 84,8 %',
      'Trabajo dentro del rango':
        '13 min 12 s de 16 min, 82,5 % por potencia, como media de 30 segundos Por debajo del rango 2 min Por encima del rango 48 s No hecho o no leído 5 s',
      'Techo de frecuencia cardíaca':
        'Superado. 5 min 12 s por encima de 155 bpm, 21,7 % del trabajo',
    },
    unmeasured: {
      'Tiempo hecho': 'No registrado de 1 h 3 min en el plan',
      'Carga hecha': '40,0, de Intervals.icu de 72,5 en el plan',
      'Trabajo dentro del rango': 'No medido. Made-up work.',
      'Techo de frecuencia cardíaca': 'No comprobado. Made-up ceiling.',
    },
    noLoad: ['Carga hecha', 'Ninguna de 72,5 en el plan'],
    held: [
      'Techo de frecuencia cardíaca',
      'Respetado. 36 s por encima del techo, 2,5 % del trabajo',
    ],
  },
] as const

describe.each(SAID)('what was done of a session in $language', (said) => {
  function show(changes: Partial<SessionDone>) {
    speaking(said.language)
    render(
      <MemoryRouter>
        <WhatWasDone
          done={{ ...DONE, ...changes }}
          seconds={planSessionExample.seconds}
          load={planSessionExample.load}
        />
      </MemoryRouter>,
    )
    const section = screen.getByRole('region', { name: said.heading })
    // Spanish puts a hard space before a percent sign.
    const rows = Object.fromEntries(
      Object.entries(figures(section)).map(([name, value]) => [
        name,
        value.replace(/\s+/g, ' '),
      ]),
    )
    return { section, rows }
  }

  it('says the times and the loads, the work and a ceiling that was passed', () => {
    const { rows } = show({
      work: { ...DONE.work!, rest: 5 },
      ceiling: CEILING,
    })

    expect(rows).toEqual(said.measured)
  })

  it('says a ceiling that was held, where the steps have their own', () => {
    const { rows } = show({
      ceiling: {
        ...CEILING,
        beats: null,
        above: 36,
        share_above: 0.025,
        over: false,
      },
    })

    const [name, value] = said.held
    expect(rows[name]).toBe(value)
  })

  it('says what was not recorded, not measured and not checked', () => {
    const { rows } = show({
      seconds: null,
      time_ratio: null,
      load: 40,
      load_source: 'intervals',
      load_ratio: null,
      work: null,
      work_unmeasured: { case: 'no_power', sentence: 'Made-up work.' },
      ceiling: null,
      ceiling_unchecked: { case: 'no_lthr', sentence: 'Made-up ceiling.' },
    })

    expect(rows).toEqual(said.unmeasured)
  })

  it('says the day it was done on when it is another, and an activity with no name or load', () => {
    const { section, rows } = show({
      activity_name: null,
      activity_day: '2026-11-25',
      start: '07:10',
      adjacent: true,
      load: null,
      load_source: null,
      load_ratio: null,
    })

    expect(
      screen.getByRole('link', { name: said.untitled }),
    ).toBeInTheDocument()
    expect(section).toHaveTextContent(said.dayAndStart)
    expect(screen.getByText(said.doneOn)).toBeInTheDocument()
    const [name, value] = said.noLoad
    expect(rows[name]).toBe(value)
  })
})
