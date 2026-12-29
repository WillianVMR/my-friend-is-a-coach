import type { ReactNode } from 'react'
import { formatDay } from '../../format'
import { catalog } from '../../words/catalog'

/**
 * The Benchmarks section. Why a ride is left off the line is the server's
 * sentence, shown as sent, and has no entry here. Watts and percentages come
 * already written and a day as the server sends it. Nothing here says that a
 * number is good or bad.
 */
export const benchmarksSectionWords = catalog({
  en: {
    heading: 'Benchmarks',
    /** `settings` is the name of that screen, and the link leads to its series. */
    noSeries: (settings: string, link: (text: string) => ReactNode) => (
      <>No benchmark series yet. {link(`Start one in ${settings}`)}.</>
    ),
    /** The name of the choice between series, and before the only one. */
    series: 'Series',
    /** A series in one line: its watts, then its days. */
    open: (steady: string, first: string) =>
      `${steady}, since ${formatDay(first)}`,
    /** An ended series in the list of series, short enough for a phone. */
    until: (steady: string, last: string) =>
      `${steady}, until ${formatDay(last)}`,
    ended: (steady: string, first: string, last: string) =>
      `${steady}, ${formatDay(first)} to ${formatDay(last)}`,
    noRide: 'No benchmark ride of this series has been done yet.',
    noneOnTheLine:
      'No benchmark ride of this series is on the line. The table says why for each one.',
    lede: 'Each dot is the steady hour of one benchmark ride, always at the same watts.',
    heartRateChart: "Heart rate at the series' watts",
    decouplingChart: 'Decoupling of the steady hour',
    /** What each chart's slider is called. */
    shownInHeartRateChart: 'Ride shown in the heart rate chart',
    shownInDecouplingChart: 'Ride shown in the decoupling chart',
    backToNewest: 'Back to the newest ride',
    decouplingIs:
      'Decoupling is how far power to heart rate fell from the first half of the steady hour to the second. Below zero, it rose.',
    /** `percent` is the server's limit. */
    heldWithin: (percent: string) =>
      `A ride is on the line only when both halves of its steady hour were held within ${percent} of the series' watts.`,
    someLeftOff:
      'Not every benchmark ride is on the line. The table says why for each one left off.',
    effortMatters:
      'Fewer heartbeats at the same watts are good news only when the ride did not feel harder.',
    caption: (series: string) => `Benchmark rides of the series: ${series}`,
    ofNoSeries: 'Benchmark rides that belong to no series',
    heartRate: 'Heart rate',
    decoupling: 'Decoupling',
    powerHeld: 'Power held',
    leftOff: 'Left off the line',
  },
  pt: {
    heading: 'Pedais de referência',
    noSeries: (settings, link) => (
      <>
        Ainda não há nenhuma série de referência.{' '}
        {link(`Iniciar uma em ${settings}`)}.
      </>
    ),
    series: 'Série',
    open: (steady, first) => `${steady}, desde ${formatDay(first)}`,
    until: (steady, last) => `${steady}, até ${formatDay(last)}`,
    ended: (steady, first, last) =>
      `${steady}, ${formatDay(first)} a ${formatDay(last)}`,
    noRide: 'Nenhum pedal de referência desta série foi feito ainda.',
    noneOnTheLine:
      'Nenhum pedal de referência desta série está na linha. A tabela diz o motivo de cada um.',
    lede: 'Cada ponto é a hora constante de um pedal de referência, sempre com os mesmos watts.',
    heartRateChart: 'Frequência cardíaca nos watts da série',
    decouplingChart: 'Desacoplamento da hora constante',
    shownInHeartRateChart: 'Pedal mostrado no gráfico de frequência cardíaca',
    shownInDecouplingChart: 'Pedal mostrado no gráfico de desacoplamento',
    backToNewest: 'Voltar ao pedal mais recente',
    decouplingIs:
      'Desacoplamento é quanto a relação entre potência e frequência cardíaca caiu da primeira para a segunda metade da hora constante. Abaixo de zero, ela subiu.',
    heldWithin: (percent) =>
      `Um pedal só fica na linha quando as duas metades da hora constante foram mantidas com uma diferença de no máximo ${percent} em relação aos watts da série.`,
    someLeftOff:
      'Nem todo pedal de referência está na linha. A tabela diz o motivo de cada um que ficou de fora.',
    effortMatters:
      'Menos batimentos com os mesmos watts só são boa notícia quando o pedal não pareceu mais difícil.',
    caption: (series) => `Pedais de referência da série: ${series}`,
    ofNoSeries: 'Pedais de referência que não pertencem a nenhuma série',
    heartRate: 'Frequência cardíaca',
    decoupling: 'Desacoplamento',
    powerHeld: 'Potência mantida',
    leftOff: 'Fora da linha',
  },
  es: {
    heading: 'Sesiones de referencia en bici',
    noSeries: (settings, link) => (
      <>
        Aún no hay ninguna serie de referencia.{' '}
        {link(`Empezar una en ${settings}`)}.
      </>
    ),
    series: 'Serie',
    open: (steady, first) => `${steady}, desde el ${formatDay(first)}`,
    until: (steady, last) => `${steady}, hasta el ${formatDay(last)}`,
    ended: (steady, first, last) =>
      `${steady}, del ${formatDay(first)} al ${formatDay(last)}`,
    noRide: 'Aún no se ha hecho ninguna sesión de referencia de esta serie.',
    noneOnTheLine:
      'Ninguna sesión de referencia de esta serie está en la línea. La tabla dice el motivo de cada una.',
    lede: 'Cada punto es la hora constante de una sesión de referencia, siempre a los mismos vatios.',
    heartRateChart: 'Frecuencia cardíaca a los vatios de la serie',
    decouplingChart: 'Desacoplamiento de la hora constante',
    shownInHeartRateChart:
      'Sesión mostrada en el gráfico de frecuencia cardíaca',
    shownInDecouplingChart: 'Sesión mostrada en el gráfico de desacoplamiento',
    backToNewest: 'Volver a la sesión más reciente',
    decouplingIs:
      'El desacoplamiento es cuánto bajó la relación entre potencia y frecuencia cardíaca de la primera mitad de la hora constante a la segunda. Por debajo de cero, subió.',
    heldWithin: (percent) =>
      `Una sesión solo está en la línea cuando las dos mitades de la hora constante se mantuvieron con una diferencia máxima del ${percent} respecto a los vatios de la serie.`,
    someLeftOff:
      'No todas las sesiones de referencia están en la línea. La tabla dice el motivo de cada una que quedó fuera.',
    effortMatters:
      'Menos latidos a los mismos vatios solo son buena noticia cuando la sesión no se sintió más dura.',
    caption: (series) => `Sesiones de referencia de la serie: ${series}`,
    ofNoSeries: 'Sesiones de referencia que no pertenecen a ninguna serie',
    heartRate: 'Frecuencia cardíaca',
    decoupling: 'Desacoplamiento',
    powerHeld: 'Potencia mantenida',
    leftOff: 'Fuera de la línea',
  },
})
