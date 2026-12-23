import type { ReactNode } from 'react'
import { catalog } from '../../words/catalog'
import { plural } from '../../words/intl'
import { sharedCalendarWords } from './sharedCalendarWords'

/**
 * What the steps of a session say of their targets, wherever steps are shown:
 * the page of a planned session, the coach's draft and, for the shares, a race
 * day. Numbers come formatted.
 */

/**
 * A share of a threshold, by the threshold's code: the other languages join
 * the "of" to an article, and a speed takes another one than the rest.
 */
export const thresholdShareWords = catalog({
  en: {
    ftp: (share: string) => `${share} of FTP`,
    lthr: (share: string) => `${share} of LTHR`,
    threshold_pace: (share: string) =>
      `${share} of ${sharedCalendarWords.en.thresholdSpeed}`,
    css: (share: string) => `${share} of CSS`,
  },
  pt: {
    ftp: (share) => `${share} do FTP`,
    lthr: (share) => `${share} do LTHR`,
    threshold_pace: (share) =>
      `${share} da ${sharedCalendarWords.pt.thresholdSpeed}`,
    css: (share) => `${share} do CSS`,
  },
  es: {
    ftp: (share) => `${share} del FTP`,
    lthr: (share) => `${share} del LTHR`,
    threshold_pace: (share) =>
      `${share} de la ${sharedCalendarWords.es.thresholdSpeed}`,
    css: (share) => `${share} del CSS`,
  },
})

/**
 * The link inside `stepWords.ceilingBelow`, by the session's sport: whose LTHR
 * to confirm. `settings` is the name of that screen.
 */
export const confirmLthrWords = catalog({
  en: {
    bike: (settings: string) => `Confirm the bike's LTHR in ${settings}`,
    run: (settings: string) => `Confirm the run's LTHR in ${settings}`,
    swim: (settings: string) => `Confirm the swim's LTHR in ${settings}`,
  },
  pt: {
    bike: (settings) => `Confirme o LTHR da bike em ${settings}`,
    run: (settings) => `Confirme o LTHR da corrida em ${settings}`,
    swim: (settings) => `Confirme o LTHR da natação em ${settings}`,
  },
  es: {
    bike: (settings) => `Confirma el LTHR de la bici en ${settings}`,
    run: (settings) => `Confirma el LTHR de la carrera a pie en ${settings}`,
    swim: (settings) => `Confirma el LTHR de la natación en ${settings}`,
  },
})

/** A heart rate ceiling under its step: `below` is the beats it is below the LTHR. */
export const stepWords = catalog({
  en: {
    ceilingAt: (ceiling: string, below: number) =>
      `Heart rate at or below ${ceiling} (${below} ${plural(below, { one: 'beat', other: 'beats' })} below LTHR).`,
    /** Of a ceiling that has no beats: `confirm` is the link of `confirmLthrWords`. */
    ceilingBelow: (below: number, confirm: ReactNode) => (
      <>
        Heart rate at least {below}{' '}
        {plural(below, { one: 'beat', other: 'beats' })} below your LTHR.{' '}
        {confirm} to see it in beats.
      </>
    ),
  },
  pt: {
    ceilingAt: (ceiling, below) =>
      `Frequência cardíaca de no máximo ${ceiling} (${below} ${plural(below, { one: 'batimento', other: 'batimentos' })} abaixo do LTHR).`,
    ceilingBelow: (below, confirm) => (
      <>
        Frequência cardíaca pelo menos {below}{' '}
        {plural(below, { one: 'batimento', other: 'batimentos' })} abaixo do seu
        LTHR. {confirm} para ver o teto em batimentos.
      </>
    ),
  },
  es: {
    ceilingAt: (ceiling, below) =>
      `Frecuencia cardíaca de ${ceiling} como máximo (${below} ${plural(below, { one: 'latido', other: 'latidos' })} por debajo del LTHR).`,
    ceilingBelow: (below, confirm) => (
      <>
        Frecuencia cardíaca al menos {below}{' '}
        {plural(below, { one: 'latido', other: 'latidos' })} por debajo de tu
        LTHR. {confirm} para ver el techo en latidos.
      </>
    ),
  },
})
