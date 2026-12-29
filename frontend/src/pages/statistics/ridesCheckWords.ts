import { formatAsItIs } from '../../format'
import { catalog } from '../../words/catalog'
import { plural } from '../../words/intl'
import { pontos, puntos } from './checksWords'

/**
 * The data check of the rides, and of the power curve under it. Which ride
 * agrees is the server's verdict. Shares come already formatted; the other
 * tolerances and the counts are the server's, as sent.
 */
export const ridesCheckWords = catalog({
  en: {
    heading: 'Data check: rides',
    lede: (share: string, points: number, required: string, watts: number) =>
      `Load agrees within ${share} or ${formatAsItIs(points)} points of Intervals.icu's, whichever is more, and ${required} of the rides have to agree. Normalized power agrees within ${formatAsItIs(watts)} W, with ours rounded to whole watts as theirs is; it is counted, and nothing is asked of it.`,
    whoseFtp:
      'Each load here is worked out with the FTP Intervals.icu used, so that what is compared is the formula.',
    /** How many of the rides compared have a load on the other screens from another FTP. */
    onAnotherFtp: (count: number) =>
      count === 0
        ? 'No ride compared uses another FTP of yours.'
        : plural(count, {
            one: `${count} ride compared uses another FTP of yours on the other screens.`,
            other: `${count} rides compared use another FTP of yours on the other screens.`,
          }),
    /** The group of the two counts, for a screen reader. */
    counts: 'Rides that agree with Intervals.icu',
    ridesAgreeing: (agreeing: number, compared: number) =>
      `${agreeing} of ${compared} rides`,
    noneYet: 'No ride to compare yet.',
    all: 'All rides compared',
    outside: 'Rides outside the tolerance',
    noneOutside: 'No ride is outside the tolerance.',
    showOutside: 'Show only the rides outside the tolerance',
    showAll: (count: number) => `Show all ${count} rides`,
    /** The head of a column of names. */
    ride: 'Ride',
    powerDifference: 'Power difference',

    curveLede:
      "Each side's best power over all the rides, at the five durations the check looks at. Intervals.icu is asked for its own here, so this part loads by itself.",
    /** The group of the curve's verdict, for a screen reader. */
    curveVerdict: 'Power curve against Intervals.icu',
    withinAtEveryDuration: (share: string) =>
      `Within ${share} at every duration`,
    curveCaption: 'Best power over all rides',
    ridesWithin: (share: string) => `Rides within ${share}`,
    nothingToCompare: 'Nothing to compare',
    noneOutsideAtAnyDuration:
      'No ride is outside the tolerance at any duration.',
    valuesOutside: 'Values outside the tolerance',
    setAside: (count: number) =>
      plural(count, {
        one: `${count} ride is set aside: part of its power was flagged. Our curve counts that part as no power and Intervals.icu keeps it, so the two differ on purpose.`,
        other: `${count} rides are set aside: part of their power was flagged. Our curve counts that part as no power and Intervals.icu keeps it, so the two differ on purpose.`,
      }),
    setAsideCaption: 'Rides set aside',
  },
  pt: {
    heading: 'Conferência dos dados: pedais',
    lede: (share, points, required, watts) =>
      `A carga condiz quando a diferença em relação à do Intervals.icu não passa de ${share} ou de ${pontos(points)}, o que for maior, e ${required} dos pedais precisam condizer. A potência normalizada condiz quando a diferença não passa de ${formatAsItIs(watts)} W, com a nossa arredondada para watts inteiros, como a do Intervals.icu; neste caso, o resultado é contado, sem exigência de um mínimo.`,
    whoseFtp:
      'Cada carga aqui é calculada com o FTP que o Intervals.icu usou, para que o que se compara seja a fórmula.',
    onAnotherFtp: (count) =>
      count === 0
        ? 'Nenhum pedal comparado usa outro FTP seu.'
        : plural(count, {
            one: `${count} pedal comparado usa outro FTP seu nas outras telas.`,
            other: `${count} pedais comparados usam outro FTP seu nas outras telas.`,
          }),
    counts: 'Pedais que condizem com o Intervals.icu',
    ridesAgreeing: (agreeing, compared) =>
      `${agreeing} de ${compared} ${plural(compared, { one: 'pedal', other: 'pedais' })}`,
    noneYet: 'Ainda não há nenhum pedal para comparar.',
    all: 'Todos os pedais comparados',
    outside: 'Pedais fora da tolerância',
    noneOutside: 'Nenhum pedal está fora da tolerância.',
    showOutside: 'Mostrar só os pedais fora da tolerância',
    showAll: (count) =>
      plural(count, {
        one: `Mostrar ${count} pedal`,
        other: `Mostrar todos os ${count} pedais`,
      }),
    ride: 'Pedal',
    powerDifference: 'Diferença de potência',

    curveLede:
      'A melhor potência de cada lado em todos os pedais, nas cinco durações que a conferência examina. Aqui o Intervals.icu é consultado para obter a dele, por isso esta parte carrega separadamente.',
    curveVerdict: 'Curva de potência em comparação com a do Intervals.icu',
    withinAtEveryDuration: (share) =>
      `Diferença de até ${share} em todas as durações`,
    curveCaption: 'Melhor potência em todos os pedais',
    ridesWithin: (share) => `Pedais com diferença de até ${share}`,
    nothingToCompare: 'Nada para comparar',
    noneOutsideAtAnyDuration:
      'Nenhum pedal está fora da tolerância em nenhuma duração.',
    valuesOutside: 'Valores fora da tolerância',
    setAside: (count) =>
      plural(count, {
        one: `${count} pedal foi deixado de lado: parte da potência dele está sinalizada. Nossa curva conta essa parte como se não houvesse potência e o Intervals.icu a mantém, por isso as duas diferem de propósito.`,
        other: `${count} pedais foram deixados de lado: parte da potência deles está sinalizada. Nossa curva conta essa parte como se não houvesse potência e o Intervals.icu a mantém, por isso as duas diferem de propósito.`,
      }),
    setAsideCaption: 'Pedais deixados de lado',
  },
  es: {
    heading: 'Comprobación de datos: sesiones en bici',
    lede: (share, points, required, watts) =>
      `La carga concuerda cuando la diferencia respecto a la de Intervals.icu no pasa del ${share} o de ${puntos(points)}, lo que sea mayor, y el ${required} de las sesiones en bici tiene que concordar. La potencia normalizada concuerda cuando la diferencia no pasa de ${formatAsItIs(watts)} W, con la nuestra redondeada a vatios enteros, como la de Intervals.icu; en este caso, el resultado se cuenta, sin exigir un mínimo.`,
    whoseFtp:
      'Cada carga se calcula aquí con el FTP que usó Intervals.icu, para que lo que se compare sea la fórmula.',
    onAnotherFtp: (count) =>
      count === 0
        ? 'Ninguna sesión en bici comparada usa otro FTP tuyo.'
        : plural(count, {
            one: `${count} sesión en bici comparada usa otro FTP tuyo en las demás pantallas.`,
            other: `${count} sesiones en bici comparadas usan otro FTP tuyo en las demás pantallas.`,
          }),
    counts: 'Sesiones en bici que concuerdan con Intervals.icu',
    ridesAgreeing: (agreeing, compared) =>
      `${agreeing} de ${compared} ${plural(compared, { one: 'sesión en bici', other: 'sesiones en bici' })}`,
    noneYet: 'Aún no hay ninguna sesión en bici que comparar.',
    all: 'Todas las sesiones en bici comparadas',
    outside: 'Sesiones en bici fuera de la tolerancia',
    noneOutside: 'Ninguna sesión en bici está fuera de la tolerancia.',
    showOutside: 'Mostrar solo las sesiones en bici fuera de la tolerancia',
    showAll: (count) =>
      plural(count, {
        one: `Mostrar ${count} sesión en bici`,
        other: `Mostrar las ${count} sesiones en bici`,
      }),
    ride: 'Sesión en bici',
    powerDifference: 'Diferencia de potencia',

    curveLede:
      'La mejor potencia de cada lado en todas las sesiones en bici, en las cinco duraciones que mira la comprobación. Aquí se consulta a Intervals.icu para obtener la suya, por eso esta parte se carga por separado.',
    curveVerdict: 'Curva de potencia comparada con la de Intervals.icu',
    withinAtEveryDuration: (share) =>
      `Diferencia de hasta un ${share} en todas las duraciones`,
    curveCaption: 'Mejor potencia en todas las sesiones en bici',
    ridesWithin: (share) =>
      `Sesiones en bici con una diferencia de hasta un ${share}`,
    nothingToCompare: 'Nada que comparar',
    noneOutsideAtAnyDuration:
      'Ninguna sesión en bici está fuera de la tolerancia en ninguna duración.',
    valuesOutside: 'Valores fuera de la tolerancia',
    setAside: (count) =>
      plural(count, {
        one: `${count} sesión en bici se dejó de lado: parte de su potencia está señalada. Nuestra curva cuenta esa parte como si no hubiera potencia e Intervals.icu la conserva, por eso las dos difieren a propósito.`,
        other: `${count} sesiones en bici se dejaron de lado: parte de su potencia está señalada. Nuestra curva cuenta esa parte como si no hubiera potencia e Intervals.icu la conserva, por eso las dos difieren a propósito.`,
      }),
    setAsideCaption: 'Sesiones en bici dejadas de lado',
  },
})
