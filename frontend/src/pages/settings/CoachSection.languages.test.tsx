import { screen, within } from '@testing-library/react'
import { describe, expect, it } from 'vitest'
import type { CoachStatus } from '../../api/coach'
import { stubBackend } from '../../test/backend'
import { coachExample } from '../../test/examples'
import { speaking } from '../../test/language'
import { figures } from '../../test/read'
import { renderApp } from '../../test/render'
import { serverSays } from '../../test/serverWords'
import { settingsRoutes } from '../../test/settings'

/**
 * The coach's section in Portuguese and Spanish, connected and not. What is
 * sent is the server's list, shown as it comes: in the language of the request.
 */

const SAID = [
  {
    language: 'pt',
    section: 'Treinador',
    lede: 'O treinador lê seus treinos e os explica, no painel que se abre pelo cabeçalho. Ele pode fazer um rascunho das orientações de uma semana, para você gerar a semana, e não altera nada por conta própria.',
    theCoach: 'O treinador',
    connected: {
      Conexão: 'Ativa',
      Provedor: 'anthropic',
      Modelo: 'claude-opus-5-5',
      'Mensagens hoje': '3 de 50',
    },
    notConnected: { Conexão: 'Inativa', 'Mensagens hoje': '0 de 50' },
    whoConnectsIt:
      'O treinador não está conectado: quem hospeda o aplicativo faz a conexão no servidor, como explica o README.',
    sends: 'O que é enviado quando você fala com o treinador',
    firstSent:
      'Suas mensagens ao treinador, as respostas anteriores dele na mesma conversa e o dia em que a conversa começou.',
  },
  {
    language: 'es',
    section: 'Entrenador',
    lede: 'El entrenador lee tus entrenamientos y los explica, en el panel que se abre desde el encabezado. Puede hacer un borrador de las indicaciones de una semana, para que generes la semana, y no modifica nada por su cuenta.',
    theCoach: 'El entrenador',
    connected: {
      Conexión: 'Activa',
      Proveedor: 'anthropic',
      Modelo: 'claude-opus-5-5',
      'Mensajes hoy': '3 de 50',
    },
    notConnected: { Conexión: 'Inactiva', 'Mensajes hoy': '0 de 50' },
    whoConnectsIt:
      'El entrenador no está conectado: quien aloja la aplicación hace la conexión en el servidor, como explica el README.',
    sends: 'Lo que se envía cuando hablas con el entrenador',
    firstSent:
      'Tus mensajes al entrenador, sus respuestas anteriores en la misma conversación y el día en que empezó la conversación.',
  },
] as const

describe.each(SAID)('the coach’s section in $language', (said) => {
  async function open(changes: Partial<CoachStatus> = {}) {
    speaking(said.language)
    stubBackend({
      ...settingsRoutes(),
      'GET /api/v1/coach': () => Response.json({ ...coachExample, ...changes }),
    })
    renderApp('/settings')
    const section = await screen.findByRole('region', { name: said.section })
    const group = await within(section).findByRole('group', {
      name: said.theCoach,
    })
    return { section: within(section), shown: figures(group) }
  }

  it('says what the coach does, and to what it is connected', async () => {
    const { section, shown } = await open()
    expect(section.getByText(said.lede)).toBeInTheDocument()
    expect(shown).toEqual(said.connected)
    expect(section.queryByText(said.whoConnectsIt)).toBeNull()
  })

  it('says when it is not connected, and who connects it', async () => {
    const { section, shown } = await open({
      connected: false,
      provider: null,
      model: null,
      turns_today: 0,
    })
    expect(shown).toEqual(said.notConnected)
    expect(section.getByText(said.whoConnectsIt)).toBeInTheDocument()
  })

  it('heads what is sent in words, and lists the server’s own, in the language spoken', async () => {
    const sent = coachExample.sent_to_provider.map((sentence) =>
      serverSays(sentence, said.language),
    )
    const { section } = await open({ sent_to_provider: sent })
    expect(
      section.getByRole('heading', { level: 3, name: said.sends }),
    ).toBeInTheDocument()
    expect(
      within(section.getByRole('list', { name: said.sends }))
        .getAllByRole('listitem')
        .map((item) => item.textContent),
    ).toEqual(sent)
    // Each is a line of its own, by its words: no two are alike.
    expect(new Set(sent).size).toBe(sent.length)
    expect(sent[0]).toBe(said.firstSent)
  })
})
