import type { ReactNode } from 'react'
import { catalog } from '../../words/catalog'

/**
 * The section Thresholds over time. A threshold's name is Settings'
 * (`thresholdNameWords`), and so is "Holds from". Days and values come already
 * written.
 */
export const thresholdsOverTimeWords = catalog({
  en: {
    heading: 'Thresholds over time',
    /** `settings` is the name of that screen, and the link leads to it. */
    importFirst: (settings: string, link: (text: string) => ReactNode) => (
      <>
        Nothing to show yet. Import your history from Intervals.icu first, then
        set your thresholds on the {link(`${settings} screen`)}.
      </>
    ),
    noneConfirmed: (settings: string, link: (text: string) => ReactNode) => (
      <>
        No threshold confirmed yet. Thresholds are set on the{' '}
        {link(`${settings} screen`)}.
      </>
    ),
    lede: 'Each value of a threshold you confirmed, from the first to today. A value holds from its first day until the next one.',
    /** Before the choice of one. */
    threshold: 'Threshold',
    valueShown: 'Value shown',
    valueShownInChart: 'Value shown in the chart',
    dayToday: (day: string) => `${day}, today`,
    /** Where a value came from: the name of a figure and of a column. */
    source: 'Source',
    backToToday: 'Back to today',
    fasterIsHigher: 'A faster pace stands higher up, as a higher FTP does.',
    caption: (threshold: string) => `${threshold}, each value confirmed`,
    value: 'Value',
    /** Over the day each value was confirmed. */
    confirmedOn: 'Confirmed on',
    /** A point of the chart, for a screen reader; `source` is of `thresholdSourceWords`. */
    spoken: (day: string, value: string, source: string) =>
      `${day}: ${value}, ${source}`,
    spokenToday: (day: string, value: string, source: string, since: string) =>
      `${day}, today: ${value}, ${source}, holding since ${since}`,
  },
  pt: {
    heading: 'Limiares ao longo do tempo',
    importFirst: (settings, link) => (
      <>
        Ainda não há nada para mostrar. Importe primeiro seu histórico do
        Intervals.icu e depois defina seus limiares na{' '}
        {link(`tela ${settings}`)}.
      </>
    ),
    noneConfirmed: (settings, link) => (
      <>
        Ainda não há nenhum limiar confirmado. Os limiares são definidos na{' '}
        {link(`tela ${settings}`)}.
      </>
    ),
    lede: 'Cada valor de um limiar que você confirmou, do primeiro até hoje. Um valor fica em vigor do primeiro dia dele até o valor seguinte.',
    threshold: 'Limiar',
    valueShown: 'Valor mostrado',
    valueShownInChart: 'Valor mostrado no gráfico',
    dayToday: (day) => `${day}, hoje`,
    source: 'Origem',
    backToToday: 'Voltar a hoje',
    fasterIsHigher:
      'Um ritmo mais rápido fica mais acima, como um FTP mais alto.',
    caption: (threshold) => `${threshold}, cada valor confirmado`,
    value: 'Valor',
    confirmedOn: 'Confirmado em',
    spoken: (day, value, source) => `${day}: ${value}, ${source}`,
    spokenToday: (day, value, source, since) =>
      `${day}, hoje: ${value}, ${source}, em vigor desde ${since}`,
  },
  es: {
    heading: 'Umbrales a lo largo del tiempo',
    importFirst: (settings, link) => (
      <>
        Aún no hay nada que mostrar. Importa primero tu historial de
        Intervals.icu y después define tus umbrales en la{' '}
        {link(`pantalla ${settings}`)}.
      </>
    ),
    noneConfirmed: (settings, link) => (
      <>
        Aún no hay ningún umbral confirmado. Los umbrales se definen en la{' '}
        {link(`pantalla ${settings}`)}.
      </>
    ),
    lede: 'Cada valor de un umbral que confirmaste, desde el primero hasta hoy. Un valor está vigente desde su primer día hasta el valor siguiente.',
    threshold: 'Umbral',
    valueShown: 'Valor mostrado',
    valueShownInChart: 'Valor mostrado en el gráfico',
    dayToday: (day) => `${day}, hoy`,
    source: 'Origen',
    backToToday: 'Volver a hoy',
    fasterIsHigher:
      'Un ritmo más rápido queda más arriba, como un FTP más alto.',
    caption: (threshold) => `${threshold}, cada valor confirmado`,
    value: 'Valor',
    confirmedOn: 'Confirmado el',
    spoken: (day, value, source) => `${day}: ${value}, ${source}`,
    spokenToday: (day, value, source, since) =>
      `${day}, hoy: ${value}, ${source}, vigente desde el ${since}`,
  },
})

/**
 * Where a value came from, standing alone under its name. In Portuguese and
 * Spanish it says "value", so that it agrees with no threshold's name, as
 * `thresholdSourceWords` does inside a line.
 */
export const thresholdSourceAloneWords = catalog({
  en: {
    manual: 'Typed by hand',
    imported: 'From Intervals.icu',
    estimated: 'From our estimate',
  },
  pt: {
    manual: 'Valor digitado à mão',
    imported: 'Valor do Intervals.icu',
    estimated: 'Valor da nossa estimativa',
  },
  es: {
    manual: 'Valor introducido a mano',
    imported: 'Valor de Intervals.icu',
    estimated: 'Valor de nuestra estimación',
  },
})
