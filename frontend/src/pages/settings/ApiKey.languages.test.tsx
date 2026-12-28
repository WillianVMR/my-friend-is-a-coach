import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import type { IntervalsConnection } from '../../api/types'
import { stubBackend } from '../../test/backend'
import { intervalsConnectionExample } from '../../test/examples'
import { speaking } from '../../test/language'
import { renderApp } from '../../test/render'
import { settingsRoutes } from '../../test/settings'

/**
 * The account's own Intervals.icu key in Portuguese and Spanish. Every key is
 * made up, and the server's sentence is as the stubbed server sends it.
 */

const SAID = [
  {
    language: 'pt',
    heading: 'Chave de API',
    states: {
      savedHere: 'Conexão feita com a chave de API salva aqui.',
      savedHereOn:
        'Conexão feita com a chave de API salva aqui em 20 de dez. de 2026, 18:04.',
      onServer:
        'Conexão feita com a chave de API definida no servidor. Uma chave salva aqui é usada no lugar dela.',
      onServerOnly: 'Conexão feita com a chave de API definida no servidor.',
      none: 'Salve sua chave de API do Intervals.icu para conectar.',
      noneNorStore:
        'Não é possível salvar uma chave de API aqui: este servidor não está configurado para salvar chaves.',
    },
    label: 'Chave de API do Intervals.icu',
    help: 'Encontre-a na página Settings do Intervals.icu, em Developer Settings. Ela é salva com criptografia e nunca mais é mostrada.',
    save: 'Salvar chave',
    saving: 'Salvando…',
    saved: 'Chave salva.',
    cancel: 'Cancelar',
    replace: 'Substituir chave',
    remove: 'Remover chave',
    question: 'Remover a chave de API salva aqui?',
    means:
      'O que já chegou fica. Se o servidor tiver uma chave para esta conta, ela passa a ser usada; caso contrário, nada mais chega do Intervals.icu e nada é publicado nele.',
    removeIt: 'Remover a chave',
    removing: 'Removendo…',
    keep: 'Manter',
    removed: 'Chave removida.',
  },
  {
    language: 'es',
    heading: 'Clave de API',
    states: {
      savedHere: 'Conexión hecha con la clave de API guardada aquí.',
      savedHereOn:
        'Conexión hecha con la clave de API guardada aquí el 20 dic 2026, 18:04.',
      onServer:
        'Conexión hecha con la clave de API definida en el servidor. Una clave guardada aquí se usa en su lugar.',
      onServerOnly:
        'Conexión hecha con la clave de API definida en el servidor.',
      none: 'Guarda tu clave de API de Intervals.icu para establecer la conexión.',
      noneNorStore:
        'No se puede guardar una clave de API aquí: este servidor no está configurado para guardar claves.',
    },
    label: 'Clave de API de Intervals.icu',
    help: 'Encuéntrala en la página Settings de Intervals.icu, en Developer Settings. Se guarda cifrada y no se vuelve a mostrar.',
    save: 'Guardar clave',
    saving: 'Guardando…',
    saved: 'Clave guardada.',
    cancel: 'Cancelar',
    replace: 'Reemplazar clave',
    remove: 'Quitar clave',
    question: '¿Quitar la clave de API guardada aquí?',
    means:
      'Lo que ya llegó se queda. Si el servidor tiene una clave para esta cuenta, se usa esa a partir de entonces; si no, no llega nada más de Intervals.icu y no se publica nada en él.',
    removeIt: 'Quitar la clave',
    removing: 'Quitando…',
    keep: 'Conservar',
    removed: 'Clave quitada.',
  },
] as const

const TYPED = intervalsConnectionExample
const SERVER: IntervalsConnection = {
  connected: true,
  source: 'server',
  set_at: null,
  can_store: true,
}
const NONE: IntervalsConnection = { ...SERVER, connected: false, source: null }

type Routes = Parameters<typeof stubBackend>[0]

describe.each(SAID)('the Intervals.icu key in $language', (said) => {
  async function open(connection: IntervalsConnection, routes: Routes = {}) {
    speaking(said.language)
    stubBackend({
      ...settingsRoutes(),
      'GET /api/v1/intervals/connection': () => Response.json(connection),
      ...routes,
    })
    renderApp('/settings')
    const region = await screen.findByRole('region', { name: 'Intervals.icu' })
    expect(
      await within(region).findByRole('heading', {
        level: 3,
        name: said.heading,
      }),
    ).toBeInTheDocument()
    return { section: within(region), user: userEvent.setup() }
  }

  it.each<[keyof typeof said.states, IntervalsConnection]>([
    ['savedHereOn', TYPED],
    ['savedHere', { ...TYPED, set_at: null }],
    ['onServer', SERVER],
    ['onServerOnly', { ...SERVER, can_store: false }],
    ['none', NONE],
    ['noneNorStore', { ...NONE, can_store: false }],
  ])('says which key is in use: %s', async (state, connection) => {
    const { section } = await open(connection)

    expect(await section.findByText(said.states[state])).toBeInTheDocument()
  })

  it('takes a key, and says while and once it is saved', async () => {
    let answer = (_response: Response) => {}
    const { section, user } = await open(NONE, {
      'PUT /api/v1/intervals/key': () =>
        new Promise<Response>((resolve) => {
          answer = resolve
        }),
    })

    const field = await section.findByLabelText(said.label)
    expect(field).toHaveAccessibleDescription(said.help)
    await user.type(field, 'a-made-up-key-0123')
    await user.click(section.getByRole('button', { name: said.save }))
    expect(
      await section.findByRole('button', { name: said.saving }),
    ).toBeDisabled()

    answer(Response.json(TYPED))
    expect(await section.findByText(said.saved)).toHaveRole('status')
  })

  it('offers to replace the key saved here, with a way back', async () => {
    const { section, user } = await open(TYPED)

    await user.click(await section.findByRole('button', { name: said.replace }))
    expect(section.getByLabelText(said.label)).toHaveFocus()
    await user.click(section.getByRole('button', { name: said.cancel }))
    expect(section.queryByLabelText(said.label)).toBeNull()
  })

  it('asks before it removes the key, and says while and once it is gone', async () => {
    let answer = (_response: Response) => {}
    const { section, user } = await open(TYPED, {
      'DELETE /api/v1/intervals/key': () =>
        new Promise<Response>((resolve) => {
          answer = resolve
        }),
    })

    await user.click(await section.findByRole('button', { name: said.remove }))
    const question = section.getByRole('group', { name: said.question })
    expect(question).toHaveAccessibleDescription(said.means)
    await user.click(within(question).getByRole('button', { name: said.keep }))
    expect(section.queryByRole('group', { name: said.question })).toBeNull()

    await user.click(section.getByRole('button', { name: said.remove }))
    await user.click(section.getByRole('button', { name: said.removeIt }))
    expect(
      await section.findByRole('button', { name: said.removing }),
    ).toBeDisabled()

    answer(Response.json(NONE))
    await waitFor(() =>
      expect(section.getByText(said.removed)).toHaveRole('status'),
    )
  })
})
