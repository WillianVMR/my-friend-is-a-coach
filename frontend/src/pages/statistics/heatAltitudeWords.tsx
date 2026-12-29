import type { ReactNode } from 'react'
import { catalog } from '../../words/catalog'

/** What makes the link of a sentence: its text goes in, the link comes out. */
type Link = (text: string) => ReactNode

/**
 * The Heat and altitude section: a record of the workouts marked, by day.
 * Temperatures, altitudes and counts come already formatted, and `settings` is
 * the name of that screen. A mark is said of the workout ("no calor", "con
 * calor") and never by an adjective, as on a workout's page.
 */
export const heatAltitudeWords = catalog({
  en: {
    heading: 'Heat and altitude',
    /** The athlete's two numbers in one line, one entry for each case. */
    bothNumbers: (
      temperature: string,
      altitude: string,
      settings: string,
      link: Link,
    ) => (
      <>
        A ride or a run outdoors counts as hot from {temperature}, and any
        session as at altitude from {altitude}.{' '}
        {link(`Change the numbers in ${settings}`)}
      </>
    ),
    hotNumber: (temperature: string, settings: string, link: Link) => (
      <>
        A ride or a run outdoors counts as hot from {temperature}. No number is
        set for altitude. {link(`Change the numbers in ${settings}`)}
      </>
    ),
    altitudeNumber: (altitude: string, settings: string, link: Link) => (
      <>
        A session counts as at altitude from {altitude}. No number is set for
        heat. {link(`Change the numbers in ${settings}`)}
      </>
    ),
    noNumber: (settings: string, link: Link) => (
      <>
        You set no number for heat or altitude, so none marks a session.{' '}
        {link(`Set the numbers in ${settings}`)}
      </>
    ),
    hotCounts: (in14: string, in28: string) =>
      `Sessions marked hot: ${in14} in the last 14 days, ${in28} in the last 28.`,
    altitudeCounts: (in14: string, in28: string) =>
      `Sessions marked at altitude: ${in14} in the last 14 days, ${in28} in the last 28.`,
    noneInPeriod: 'No session marked hot or at altitude in this period.',
    caption: 'Sessions marked hot or at altitude',
    day: 'Day',
    session: 'Session',
    sport: 'Sport',
    mark: 'Mark',
    temperature: 'Temperature',
    meanAltitude: 'Mean altitude',
    /** What a session is marked, and by what. */
    hotByHand: 'Hot, marked by you',
    hotByCheckIn: 'Hot, by “How it went”',
    hotByNumber: 'Hot, by your number',
    altitudeByHand: 'At altitude, marked by you',
    altitudeByNumber: 'At altitude, by your number',
    /** By whose the temperature is. */
    byDevice: (temperature: string) => `${temperature}, by the device`,
    byWeather: (temperature: string) => `${temperature}, by the weather record`,
    asTyped: (temperature: string) => `${temperature}, as you typed`,
  },
  pt: {
    heading: 'Calor e altitude',
    bothNumbers: (temperature, altitude, settings, link) => (
      <>
        Um pedal ou uma corrida ao ar livre conta como treino no calor a partir
        de {temperature}, e qualquer treino conta como treino em altitude a
        partir de {altitude}. {link(`Alterar os valores em ${settings}`)}
      </>
    ),
    hotNumber: (temperature, settings, link) => (
      <>
        Um pedal ou uma corrida ao ar livre conta como treino no calor a partir
        de {temperature}. Não há valor definido para a altitude.{' '}
        {link(`Alterar os valores em ${settings}`)}
      </>
    ),
    altitudeNumber: (altitude, settings, link) => (
      <>
        Um treino conta como treino em altitude a partir de {altitude}. Não há
        valor definido para o calor. {link(`Alterar os valores em ${settings}`)}
      </>
    ),
    noNumber: (settings, link) => (
      <>
        Você não definiu um valor para o calor nem para a altitude, então nenhum
        treino é marcado por um valor.{' '}
        {link(`Definir os valores em ${settings}`)}
      </>
    ),
    hotCounts: (in14, in28) =>
      `Marcados como treino no calor: ${in14} nos últimos 14 dias, ${in28} nos últimos 28.`,
    altitudeCounts: (in14, in28) =>
      `Marcados como treino em altitude: ${in14} nos últimos 14 dias, ${in28} nos últimos 28.`,
    noneInPeriod:
      'Nenhum treino marcado como treino no calor ou em altitude neste período.',
    caption: 'Treinos marcados',
    day: 'Dia',
    session: 'Treino',
    sport: 'Esporte',
    mark: 'Marca',
    temperature: 'Temperatura',
    meanAltitude: 'Altitude média',
    hotByHand: 'No calor, marcado por você',
    hotByCheckIn: 'No calor, por “Como foi”',
    hotByNumber: 'No calor, pelo seu valor',
    altitudeByHand: 'Em altitude, marcado por você',
    altitudeByNumber: 'Em altitude, pelo seu valor',
    byDevice: (temperature) => `${temperature}, segundo o dispositivo`,
    byWeather: (temperature) =>
      `${temperature}, segundo o registro meteorológico`,
    asTyped: (temperature) => `${temperature}, como você digitou`,
  },
  es: {
    heading: 'Calor y altitud',
    bothNumbers: (temperature, altitude, settings, link) => (
      <>
        Una sesión en bici o de carrera al aire libre cuenta como entrenamiento
        con calor desde {temperature}, y cualquier entrenamiento cuenta como
        entrenamiento en altitud desde {altitude}.{' '}
        {link(`Cambiar los valores en ${settings}`)}
      </>
    ),
    hotNumber: (temperature, settings, link) => (
      <>
        Una sesión en bici o de carrera al aire libre cuenta como entrenamiento
        con calor desde {temperature}. No hay ningún valor definido para la
        altitud. {link(`Cambiar los valores en ${settings}`)}
      </>
    ),
    altitudeNumber: (altitude, settings, link) => (
      <>
        Un entrenamiento cuenta como entrenamiento en altitud desde {altitude}.
        No hay ningún valor definido para el calor.{' '}
        {link(`Cambiar los valores en ${settings}`)}
      </>
    ),
    noNumber: (settings, link) => (
      <>
        No definiste ningún valor para el calor ni para la altitud, así que
        ningún entrenamiento se marca por un valor.{' '}
        {link(`Definir los valores en ${settings}`)}
      </>
    ),
    hotCounts: (in14, in28) =>
      `Marcados como entrenamiento con calor: ${in14} en los últimos 14 días, ${in28} en los últimos 28.`,
    altitudeCounts: (in14, in28) =>
      `Marcados como entrenamiento en altitud: ${in14} en los últimos 14 días, ${in28} en los últimos 28.`,
    noneInPeriod:
      'Ningún entrenamiento marcado como entrenamiento con calor o en altitud en este periodo.',
    caption: 'Entrenamientos marcados',
    day: 'Día',
    session: 'Entrenamiento',
    sport: 'Deporte',
    mark: 'Marca',
    temperature: 'Temperatura',
    meanAltitude: 'Altitud media',
    hotByHand: 'Con calor, marcado por ti',
    hotByCheckIn: 'Con calor, por «Cómo fue»',
    hotByNumber: 'Con calor, por tu valor',
    altitudeByHand: 'En altitud, marcado por ti',
    altitudeByNumber: 'En altitud, por tu valor',
    byDevice: (temperature) => `${temperature}, según el dispositivo`,
    byWeather: (temperature) =>
      `${temperature}, según el registro meteorológico`,
    asTyped: (temperature) => `${temperature}, como la escribiste`,
  },
})
