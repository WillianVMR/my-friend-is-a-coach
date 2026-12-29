import { catalog } from '../../words/catalog'
import { unseen } from './unseen'

/**
 * The words of a day's windows being edited, in the form of the week and in
 * that of a single day. After each name stands, for a screen reader, which
 * window of the day it is, counted from 1, and whose windows these are: a
 * weekday or a day as it stands inside a line, or `theDay`.
 *
 * In Portuguese and Spanish the day follows a comma or a colon and takes no
 * preposition, which would have to agree with it ("na segunda-feira", "no
 * sábado").
 */
export const windowRowsWords = catalog({
  en: {
    start: (window: number, whose: string) => (
      <>Start {unseen(`of window ${window}, ${whose}`)}</>
    ),
    end: (window: number, whose: string) => (
      <>End {unseen(`of window ${window}, ${whose}`)}</>
    ),
    /** A box to tick; the sport is one of `planSportWords`. */
    sport: (sport: string, window: number, whose: string) => (
      <>
        {sport}
        {unseen(`, window ${window}, ${whose}`)}
      </>
    ),
    remove: (window: number, whose: string) => (
      <>Remove {unseen(`window ${window}, ${whose}`)}</>
    ),
    add: (whose: string) => <>Add a window {unseen(`on ${whose}`)}</>,
    /** Whose the windows are while a new day has no date to be named by. */
    theDay: 'the day',
    /** Said once, above the rows. */
    noSportTicked: 'No sport ticked: the window is for any sport.',
  },
  pt: {
    start: (window, whose) => (
      <>Início {unseen(`da janela ${window}, ${whose}`)}</>
    ),
    end: (window, whose) => <>Fim {unseen(`da janela ${window}, ${whose}`)}</>,
    sport: (sport, window, whose) => (
      <>
        {sport}
        {unseen(`, janela ${window}, ${whose}`)}
      </>
    ),
    remove: (window, whose) => (
      <>Remover {unseen(`a janela ${window}, ${whose}`)}</>
    ),
    add: (whose) => <>Adicionar uma janela{unseen(`: ${whose}`)}</>,
    theDay: 'este dia',
    noSportTicked:
      'Nenhum esporte marcado: a janela vale para qualquer esporte.',
  },
  es: {
    start: (window, whose) => (
      <>Inicio {unseen(`de la franja ${window}, ${whose}`)}</>
    ),
    end: (window, whose) => (
      <>Fin {unseen(`de la franja ${window}, ${whose}`)}</>
    ),
    sport: (sport, window, whose) => (
      <>
        {sport}
        {unseen(`, franja ${window}, ${whose}`)}
      </>
    ),
    remove: (window, whose) => (
      <>Quitar {unseen(`la franja ${window}, ${whose}`)}</>
    ),
    add: (whose) => <>Añadir una franja{unseen(`: ${whose}`)}</>,
    theDay: 'este día',
    noSportTicked:
      'Ningún deporte marcado: la franja vale para cualquier deporte.',
  },
})
