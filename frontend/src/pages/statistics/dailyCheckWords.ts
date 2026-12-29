import { catalog } from '../../words/catalog'
import { plural } from '../../words/intl'

/**
 * The data check of the days: our fitness and fatigue beside Intervals.icu's.
 * Which day agrees is the server's verdict. The tolerance, the days and the
 * differences come already formatted; the counts are the server's, as sent.
 */
export const dailyCheckWords = catalog({
  en: {
    heading: 'Data check: fitness and fatigue',
    lede: (tolerance: string) =>
      `Our numbers next to the ones Intervals.icu works out from the same training. A day agrees when the two are within ${tolerance} of each other, and every day has to.`,
    /** The group of the two verdicts, for a screen reader. */
    verdicts: (tolerance: string) =>
      `Days within ${tolerance} of Intervals.icu's`,
    daysAgreeing: (agreeing: number, compared: number) =>
      `${agreeing} of ${compared} days`,
    noneYet: 'No day to compare yet.',
    warmUp: (days: number) =>
      `The first ${days} days of the series are not counted: both sides start from nothing and need time to meet.`,
    sources: (ours: number, total: number) =>
      `${ours} of ${total} activities bring a load of our own. The others bring Intervals.icu's, until their sport has a model.`,
    whoseFtp:
      'Fitness and fatigue here are built from loads worked out with the FTP Intervals.icu used. The chart of fitness follows your own FTP where one holds, so the two can differ.',
    noneOutside: 'No day is outside the tolerance.',
    dayShown: (day: string) => `Day shown: ${day}`,
    dayShownInChart: 'Day shown in the chart of differences',
    /** Under the chart: what a line and the band are. */
    drawnAs:
      "Ours minus Intervals.icu's, day by day. The shaded band is the tolerance.",
    /** A day of the chart, for a screen reader: the two differences. */
    spoken: (day: string, fitness: string, fatigue: string) =>
      `${day}: fitness ${fitness}, fatigue ${fatigue} from Intervals.icu`,
    outside: 'Days outside the tolerance',
    fitnessDifference: 'Fitness difference',
    fatigueDifference: 'Fatigue difference',
  },
  pt: {
    heading: 'Conferência dos dados: condicionamento e fadiga',
    lede: (tolerance) =>
      `Nossos números ao lado dos que o Intervals.icu calcula a partir dos mesmos treinos. Um dia condiz quando a diferença entre os dois não passa de ${tolerance}, e todos os dias precisam condizer.`,
    verdicts: (tolerance) =>
      `Dias com diferença de até ${tolerance} em relação ao Intervals.icu`,
    daysAgreeing: (agreeing, compared) =>
      `${agreeing} de ${compared} ${plural(compared, { one: 'dia', other: 'dias' })}`,
    noneYet: 'Ainda não há nenhum dia para comparar.',
    warmUp: (days) =>
      `${plural(days, {
        one: `O primeiro dia do histórico não conta`,
        other: `Os primeiros ${days} dias do histórico não contam`,
      })}: os dois lados partem do zero e precisam de tempo para se aproximar.`,
    // Of one activity the verb is singular, also where none is ours.
    sources: (ours, total) =>
      `${ours} de ${total} ${plural(total, { one: 'atividade', other: 'atividades' })} ${plural(total === 1 ? 1 : ours, { one: 'traz', other: 'trazem' })} uma carga nossa. As outras trazem a do Intervals.icu, até que o esporte de cada uma tenha um modelo.`,
    whoseFtp:
      'O condicionamento e a fadiga aqui partem de cargas calculadas com o FTP que o Intervals.icu usou. No gráfico de condicionamento vale seu próprio FTP, nos dias em que há um em vigor, por isso os números daqui e os do gráfico podem diferir.',
    noneOutside: 'Nenhum dia está fora da tolerância.',
    dayShown: (day) => `Dia mostrado: ${day}`,
    dayShownInChart: 'Dia mostrado no gráfico de diferenças',
    drawnAs:
      'Nosso valor menos o do Intervals.icu, dia a dia. A área sombreada é a tolerância.',
    spoken: (day, fitness, fatigue) =>
      `${day}, diferença em relação ao Intervals.icu: condicionamento ${fitness}, fadiga ${fatigue}`,
    outside: 'Dias fora da tolerância',
    fitnessDifference: 'Diferença de condicionamento',
    fatigueDifference: 'Diferença de fadiga',
  },
  es: {
    heading: 'Comprobación de datos: condición física y fatiga',
    lede: (tolerance) =>
      `Nuestros números junto a los que Intervals.icu calcula a partir de las mismas sesiones. Un día concuerda cuando la diferencia entre los dos no pasa de ${tolerance}, y todos los días tienen que concordar.`,
    verdicts: (tolerance) =>
      `Días con una diferencia de hasta ${tolerance} respecto a Intervals.icu`,
    daysAgreeing: (agreeing, compared) =>
      `${agreeing} de ${compared} ${plural(compared, { one: 'día', other: 'días' })}`,
    noneYet: 'Aún no hay ningún día que comparar.',
    warmUp: (days) =>
      `${plural(days, {
        one: `El primer día del historial no cuenta`,
        other: `Los primeros ${days} días del historial no cuentan`,
      })}: los dos lados parten de cero y necesitan tiempo para acercarse.`,
    sources: (ours, total) =>
      `${ours} de ${total} ${plural(total, { one: 'actividad', other: 'actividades' })} ${plural(total === 1 ? 1 : ours, { one: 'trae', other: 'traen' })} una carga nuestra. Las demás traen la de Intervals.icu, hasta que el deporte de cada una tenga un modelo.`,
    whoseFtp:
      'La condición física y la fatiga parten aquí de cargas calculadas con el FTP que usó Intervals.icu. En el gráfico de condición física vale tu propio FTP, en los días en que hay uno vigente, por eso los números de aquí y los del gráfico pueden diferir.',
    noneOutside: 'Ningún día está fuera de la tolerancia.',
    dayShown: (day) => `Día mostrado: ${day}`,
    dayShownInChart: 'Día mostrado en el gráfico de diferencias',
    drawnAs:
      'Nuestro valor menos el de Intervals.icu, día a día. El área sombreada es la tolerancia.',
    spoken: (day, fitness, fatigue) =>
      `${day}, diferencia respecto a Intervals.icu: condición física ${fitness}, fatiga ${fatigue}`,
    outside: 'Días fuera de la tolerancia',
    fitnessDifference: 'Diferencia de condición física',
    fatigueDifference: 'Diferencia de fatiga',
  },
})
