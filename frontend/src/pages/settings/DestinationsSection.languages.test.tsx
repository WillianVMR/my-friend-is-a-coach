import { screen, within } from '@testing-library/react'
import { expect, it } from 'vitest'
import { stubBackend } from '../../test/backend'
import { speaking } from '../../test/language'
import { renderApp } from '../../test/render'
import { settingsRoutes } from '../../test/settings'

/**
 * The destinations in Portuguese and Spanish. The names on Intervals.icu's own
 * pages stay as they are written there.
 */

const SAID = [
  {
    language: 'pt',
    section: 'Destinos',
    lede: 'Os treinos vão só para o Intervals.icu. O Zwift, o relógio e o Google Calendar os recebem de lá, depois que isto estiver configurado:',
    setup: 'O que configurar',
    steps: [
      'Conecte o Garmin Connect e o Zwift diretamente ao Intervals.icu, não pelo Strava.',
      'No Intervals.icu, ative “Upload planned workouts” e defina o filtro dessa opção.',
      'Assine no Google Calendar o endereço de exportação do seu calendário do Intervals.icu: no Intervals.icu, Calendar, depois Options, depois Export Calendar.',
      'Deixe o FTP igual no Zwift, no Intervals.icu e aqui, em Limiares: o Zwift aplica o próprio FTP aos percentuais que recebe.',
    ],
    thresholds: 'Limiares',
  },
  {
    language: 'es',
    section: 'Destinos',
    lede: 'Los entrenamientos van solo a Intervals.icu. Zwift, el reloj y Google Calendar los reciben desde allí, una vez configurado esto:',
    setup: 'Qué configurar',
    steps: [
      'Conecta Garmin Connect y Zwift directamente a Intervals.icu, no a través de Strava.',
      'En Intervals.icu, activa «Upload planned workouts» y define el filtro de esa opción.',
      'Suscribe Google Calendar a la dirección de exportación de tu calendario de Intervals.icu: en Intervals.icu, Calendar, luego Options, luego Export Calendar.',
      'Pon el mismo FTP en Zwift, en Intervals.icu y aquí, en Umbrales: Zwift aplica su propio FTP a los porcentajes que recibe.',
    ],
    thresholds: 'Umbrales',
  },
] as const

it.each(SAID)(
  'says where workouts go and what to set up, in $language',
  async (said) => {
    speaking(said.language)
    stubBackend(settingsRoutes())
    renderApp('/settings')
    const section = within(
      await screen.findByRole('region', { name: said.section }),
    )

    expect(section.getByText(said.lede)).toBeInTheDocument()
    expect(
      within(section.getByRole('list', { name: said.setup }))
        .getAllByRole('listitem')
        .map((step) => step.textContent),
    ).toEqual(said.steps)
    expect(
      section.getByRole('link', { name: said.thresholds }),
    ).toHaveAttribute('href', '#thresholds')
  },
)
