import { screen, within } from '@testing-library/react'
import { expect, it } from 'vitest'
import { renderPart } from '../../test/coachPart'
import { speaking } from '../../test/language'
import { serverSays } from '../../test/serverWords'
import { DraftWarnings } from './DraftWarnings'

/** The rules a drafted week breaks, in Portuguese and Spanish: where each is, in our words, and the server's sentence. */

const RULE = 'This key session starts too soon after the key session before it.'

it.each([
  [
    'pt',
    'Regras que esta semana quebra',
    [
      'quarta-feira, 16 de dez., 07:00: Este treino-chave começa cedo demais depois do treino-chave anterior.',
      'quarta-feira, 16 de dez.: Este treino-chave começa cedo demais depois do treino-chave anterior.',
      'Este treino-chave começa cedo demais depois do treino-chave anterior.',
    ],
  ],
  [
    'es',
    'Reglas que incumple esta semana',
    [
      'miércoles, 16 dic, 07:00: Esta sesión clave empieza demasiado pronto después de la sesión clave anterior.',
      'miércoles, 16 dic: Esta sesión clave empieza demasiado pronto después de la sesión clave anterior.',
      'Esta sesión clave empieza demasiado pronto después de la sesión clave anterior.',
    ],
  ],
] as const)('says in %s where each rule is broken', (language, name, lines) => {
  speaking(language)
  const sentence = serverSays(RULE, language)
  renderPart(
    <DraftWarnings
      warnings={[
        { day: '2026-12-16', start: '07:00', sentence },
        { day: '2026-12-16', start: null, sentence },
        { day: null, start: null, sentence },
      ]}
    />,
  )

  expect(screen.getByRole('heading', { level: 4, name })).toBeInTheDocument()
  expect(
    within(screen.getByRole('list', { name }))
      .getAllByRole('listitem')
      .map((one) => one.textContent),
  ).toEqual(lines)
})
