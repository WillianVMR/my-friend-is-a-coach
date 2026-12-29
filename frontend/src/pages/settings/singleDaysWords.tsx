import { formatDayInFull } from '../../format'
import { catalog } from '../../words/catalog'
import { standingAlone } from '../planning/words'
import { settingsWords } from './settingsWords'
import { unseen } from './unseen'

/**
 * The words of the single days that differ from the usual week, and of the
 * form one is added or changed in. A day is given as the server sends it. The
 * rows of its windows are `windowRowsWords`'.
 */
export const singleDaysWords = catalog({
  en: {
    heading: 'Days that differ',
    explained:
      'A single day can have other windows than its weekday, or none. They take the place of the week on that day only.',
    none: 'No day differs from the usual week.',
    /** Beside a day with no window. */
    notAvailable: 'Not available',
    /** Two buttons, and after each, for a screen reader, the day. */
    change: (day: string) => (
      <>
        {settingsWords.en.change} {unseen(formatDayInFull(day))}
      </>
    ),
    backToTheWeek: (day: string) => (
      <>Back to the usual week {unseen(`on ${formatDayInFull(day)}`)}</>
    ),
    /** Announced once a day was given back to the week. */
    givenBack: (day: string) =>
      `${formatDayInFull(day)} follows the usual week again.`,

    /** The button, and the name of the form it opens. */
    add: 'Add a day',
    /** The name of the form of a day that differs already. */
    changing: (day: string) => `Change ${formatDayInFull(day)}`,
    day: 'Day',
    differsAlready:
      'This day already differs from the usual week. Saving replaces what it has.',
    noWindowSaved: 'A day saved with no window is a day you are not available.',
  },
  pt: {
    heading: 'Dias diferentes da semana habitual',
    explained:
      'Um dia específico pode ter janelas diferentes das habituais daquele dia da semana, ou nenhuma. Elas ocupam o lugar da semana só nesse dia.',
    none: 'Nenhum dia difere da semana habitual.',
    notAvailable: 'Sem disponibilidade',
    change: (day) => (
      <>
        {settingsWords.pt.change}
        {unseen(`: ${formatDayInFull(day)}`)}
      </>
    ),
    backToTheWeek: (day) => (
      <>Voltar à semana habitual{unseen(`: ${formatDayInFull(day)}`)}</>
    ),
    givenBack: (day) =>
      `${standingAlone(formatDayInFull(day))}, volta a seguir a semana habitual.`,

    add: 'Adicionar um dia',
    changing: (day) => `Alterar: ${formatDayInFull(day)}`,
    day: 'Dia',
    differsAlready:
      'Este dia já difere da semana habitual. Ao salvar, o que ele tem é substituído.',
    noWindowSaved:
      'Um dia salvo sem nenhuma janela é um dia em que você não tem disponibilidade.',
  },
  es: {
    heading: 'Días distintos de la semana habitual',
    explained:
      'Un día concreto puede tener franjas distintas de las de su día de la semana, o ninguna. Ocupan el lugar de la semana solo ese día.',
    none: 'Ningún día difiere de la semana habitual.',
    notAvailable: 'Sin disponibilidad',
    change: (day) => (
      <>
        {settingsWords.es.change}
        {unseen(`: ${formatDayInFull(day)}`)}
      </>
    ),
    backToTheWeek: (day) => (
      <>Volver a la semana habitual{unseen(`: ${formatDayInFull(day)}`)}</>
    ),
    givenBack: (day) =>
      `El ${formatDayInFull(day)}, vuelve a seguir la semana habitual.`,

    add: 'Añadir un día',
    changing: (day) => `Modificar: ${formatDayInFull(day)}`,
    day: 'Día',
    differsAlready:
      'Este día ya difiere de la semana habitual. Al guardar, se reemplaza lo que tiene.',
    noWindowSaved:
      'Un día guardado sin ninguna franja es un día en el que no tienes disponibilidad.',
  },
})
