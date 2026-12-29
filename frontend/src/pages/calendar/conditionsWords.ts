import { catalog } from '../../words/catalog'

/**
 * The conditions of a workout, on its page: how warm it was, how high, and the
 * athlete's marks. Each entry is whole; a temperature and an altitude come
 * formatted.
 *
 * A mark is named by the workout ("treino no calor", "entrenamiento con
 * calor") and never by an adjective, which would have to agree.
 */
export const conditionsWords = catalog({
  en: {
    /** The heading of the part. */
    conditions: 'Conditions',
    /** By whose the temperature is. */
    byDevice: (temperature: string) =>
      `Temperature: ${temperature}, by the device.`,
    byWeather: (temperature: string) =>
      `Temperature: ${temperature}, by the weather record.`,
    asTyped: (temperature: string) =>
      `Temperature: ${temperature}, as you typed.`,
    meanAltitude: (altitude: string) => `Mean altitude: ${altitude}.`,
    /** Under a device's temperature. */
    deviceWarmth: "A device reads its own warmth, not the air's.",
    hotByHand: 'Marked hot by you.',
    hotByCheckIn: 'Marked hot: heat is a reason you gave under “How it went”.',
    /** By the athlete's own number, set in Settings. */
    hotByNumber:
      'Marked hot: its temperature reaches the number you set in Settings.',
    hotRemoved: 'You removed the hot mark.',
    altitudeByHand: 'Marked at altitude by you.',
    altitudeByNumber:
      'Marked at altitude: its mean altitude reaches the number you set in Settings.',
    altitudeRemoved: 'You removed the altitude mark.',
    markHot: 'Mark as hot',
    removeHot: 'Remove the hot mark',
    markAltitude: 'Mark as at altitude',
    removeAltitude: 'Remove the altitude mark',
    /** The name of the field, with its unit. */
    youMeasured: 'Temperature you measured, °C',
    /** Names the temperature: the check-in's own form has a Save on the same page. */
    save: 'Save the temperature',
    removeTemperature: 'Remove this temperature',
    /** Always, under the rest. */
    changesNothing: 'A mark changes no number of your training.',
  },
  pt: {
    conditions: 'Condições',
    byDevice: (temperature) =>
      `Temperatura: ${temperature}, segundo o dispositivo.`,
    byWeather: (temperature) =>
      `Temperatura: ${temperature}, segundo o registro meteorológico.`,
    asTyped: (temperature) => `Temperatura: ${temperature}, como você digitou.`,
    meanAltitude: (altitude) => `Altitude média: ${altitude}.`,
    deviceWarmth: 'Um dispositivo mede o próprio calor, não o do ar.',
    hotByHand: 'Você marcou como treino no calor.',
    hotByCheckIn:
      'Marcado como treino no calor: o calor é um dos motivos que você deu em “Como foi”.',
    hotByNumber:
      'Marcado como treino no calor: a temperatura atinge o valor que você definiu em Configurações.',
    hotRemoved: 'Você removeu a marca de calor.',
    altitudeByHand: 'Você marcou como treino em altitude.',
    altitudeByNumber:
      'Marcado como treino em altitude: a altitude média atinge o valor que você definiu em Configurações.',
    altitudeRemoved: 'Você removeu a marca de altitude.',
    markHot: 'Marcar como treino no calor',
    removeHot: 'Remover a marca de calor',
    markAltitude: 'Marcar como treino em altitude',
    removeAltitude: 'Remover a marca de altitude',
    youMeasured: 'Temperatura que você mediu, °C',
    save: 'Salvar a temperatura',
    removeTemperature: 'Remover esta temperatura',
    changesNothing: 'Uma marca não altera nenhum número dos seus treinos.',
  },
  es: {
    conditions: 'Condiciones',
    byDevice: (temperature) =>
      `Temperatura: ${temperature}, según el dispositivo.`,
    byWeather: (temperature) =>
      `Temperatura: ${temperature}, según el registro meteorológico.`,
    asTyped: (temperature) =>
      `Temperatura: ${temperature}, como la escribiste.`,
    meanAltitude: (altitude) => `Altitud media: ${altitude}.`,
    deviceWarmth: 'Un dispositivo mide su propio calor, no el del aire.',
    hotByHand: 'Lo marcaste como entrenamiento con calor.',
    hotByCheckIn:
      'Marcado como entrenamiento con calor: el calor es uno de los motivos que diste en «Cómo fue».',
    hotByNumber:
      'Marcado como entrenamiento con calor: la temperatura alcanza el valor que definiste en Configuración.',
    hotRemoved: 'Quitaste la marca de calor.',
    altitudeByHand: 'Lo marcaste como entrenamiento en altitud.',
    altitudeByNumber:
      'Marcado como entrenamiento en altitud: la altitud media alcanza el valor que definiste en Configuración.',
    altitudeRemoved: 'Quitaste la marca de altitud.',
    markHot: 'Marcar como entrenamiento con calor',
    removeHot: 'Quitar la marca de calor',
    markAltitude: 'Marcar como entrenamiento en altitud',
    removeAltitude: 'Quitar la marca de altitud',
    youMeasured: 'Temperatura que mediste, °C',
    save: 'Guardar la temperatura',
    removeTemperature: 'Quitar esta temperatura',
    changesNothing: 'Una marca no cambia ningún número de tu entrenamiento.',
  },
})
