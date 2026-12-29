import type { ReactNode } from 'react'
import { catalog } from '../../words/catalog'

/**
 * The words of the Destinations section: the setup to do once. "Upload planned
 * workouts", "Calendar", "Options" and "Export Calendar" are names on
 * Intervals.icu's own pages, so they stay as they are written there.
 */
export const destinationsWords = catalog({
  en: {
    lede: 'Workouts go to Intervals.icu alone. Zwift, the watch and Google Calendar get them from there, once this is set up:',
    /** What a screen reader calls the four steps. */
    setup: 'The setup',
    connect:
      'Connect Garmin Connect and Zwift to Intervals.icu directly, not through Strava.',
    turnOn:
      'In Intervals.icu, turn on “Upload planned workouts” and set its filter.',
    subscribe:
      'Subscribe Google Calendar to the export address of your Intervals.icu calendar: in Intervals.icu, Calendar, then Options, then Export Calendar.',
    /** `thresholds` is the link to that section. */
    sameFtp: (thresholds: ReactNode) => (
      <>
        Make the FTP the same in Zwift, in Intervals.icu and here, under{' '}
        {thresholds}: Zwift applies its own FTP to the percentages it is sent.
      </>
    ),
  },
  pt: {
    lede: 'Os treinos vão só para o Intervals.icu. O Zwift, o relógio e o Google Calendar os recebem de lá, depois que isto estiver configurado:',
    setup: 'O que configurar',
    connect:
      'Conecte o Garmin Connect e o Zwift diretamente ao Intervals.icu, não pelo Strava.',
    turnOn:
      'No Intervals.icu, ative “Upload planned workouts” e defina o filtro dessa opção.',
    subscribe:
      'Assine no Google Calendar o endereço de exportação do seu calendário do Intervals.icu: no Intervals.icu, Calendar, depois Options, depois Export Calendar.',
    sameFtp: (thresholds) => (
      <>
        Deixe o FTP igual no Zwift, no Intervals.icu e aqui, em {thresholds}: o
        Zwift aplica o próprio FTP aos percentuais que recebe.
      </>
    ),
  },
  es: {
    lede: 'Los entrenamientos van solo a Intervals.icu. Zwift, el reloj y Google Calendar los reciben desde allí, una vez configurado esto:',
    setup: 'Qué configurar',
    connect:
      'Conecta Garmin Connect y Zwift directamente a Intervals.icu, no a través de Strava.',
    turnOn:
      'En Intervals.icu, activa «Upload planned workouts» y define el filtro de esa opción.',
    subscribe:
      'Suscribe Google Calendar a la dirección de exportación de tu calendario de Intervals.icu: en Intervals.icu, Calendar, luego Options, luego Export Calendar.',
    sameFtp: (thresholds) => (
      <>
        Pon el mismo FTP en Zwift, en Intervals.icu y aquí, en {thresholds}:
        Zwift aplica su propio FTP a los porcentajes que recibe.
      </>
    ),
  },
})
