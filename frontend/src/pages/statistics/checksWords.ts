import { formatAsItIs } from '../../format'
import { catalog } from '../../words/catalog'
import { plural } from '../../words/intl'

/** "2 points" of load in Portuguese and in Spanish: the number is the server's. */
export const pontos = (points: number) =>
  `${formatAsItIs(points)} ${plural(points, { one: 'ponto', other: 'pontos' })}`
export const puntos = (points: number) =>
  `${formatAsItIs(points)} ${plural(points, { one: 'punto', other: 'puntos' })}`

/**
 * What the five data checks share, and the part of the screen they stand in.
 * A tolerance and a count are the server's. Shares come already formatted.
 *
 * "Agrees" is "condiz" and "concuerda", and "within" a tolerance is "com
 * diferença de até" and "con una diferencia de hasta", in every check.
 */
export const checksWords = catalog({
  en: {
    heading: 'Data checks',
    lede: "Our numbers beside Intervals.icu's. Opening this asks Intervals.icu for its power curve.",
    fiveChecks: 'The five checks',

    /** The heads over a number of ours, and over how far it is from Intervals.icu's. */
    ours: 'Ours',
    difference: 'Difference',
    loadDifference: 'Load difference',
    /** Whether the server found that enough agrees. */
    met: 'Met',
    notMet: 'Not met',
    /** Over a yes or a no. */
    within: (share: string) => `Within ${share}`,

    /** The names of the groups counted. */
    runs: 'Runs',
    swims: 'Swims',
    /** Of the loads of one group, those that agree; and a group with none. */
    loadsAgreeing: (
      agreeing: number,
      compared: number,
      share: string,
      points: number,
    ) =>
      `${agreeing} of ${compared} within ${share} or ${formatAsItIs(points)} points`,
    noRunCompared: 'No run compared',
    noSwimCompared: 'No swim compared',

    /** In place of a name the device did not give. */
    untitledRide: 'Untitled ride',
    untitledRun: 'Untitled run',
    untitledSwim: 'Untitled swim',
    untitledActivity: 'Untitled activity',
  },
  pt: {
    heading: 'Conferências dos dados',
    lede: 'Nossos números ao lado dos do Intervals.icu. Abrir esta parte pede ao Intervals.icu a curva de potência dele.',
    fiveChecks: 'As cinco conferências',

    ours: 'Nosso valor',
    difference: 'Diferença',
    loadDifference: 'Diferença de carga',
    met: 'Cumpre',
    notMet: 'Não cumpre',
    within: (share) => `Diferença de até ${share}`,

    runs: 'Corridas',
    swims: 'Treinos de natação',
    loadsAgreeing: (agreeing, compared, share, points) =>
      `${agreeing} de ${compared} com diferença de até ${share} ou ${pontos(points)}`,
    noRunCompared: 'Nenhuma corrida comparada',
    noSwimCompared: 'Nenhum treino de natação comparado',

    untitledRide: 'Pedal sem título',
    untitledRun: 'Corrida sem título',
    untitledSwim: 'Treino de natação sem título',
    untitledActivity: 'Atividade sem título',
  },
  es: {
    heading: 'Comprobaciones de datos',
    lede: 'Nuestros números junto a los de Intervals.icu. Al abrir esta parte, se pide a Intervals.icu su curva de potencia.',
    fiveChecks: 'Las cinco comprobaciones',

    ours: 'Nuestro valor',
    difference: 'Diferencia',
    loadDifference: 'Diferencia de carga',
    met: 'Cumple',
    notMet: 'No cumple',
    within: (share) => `Diferencia de hasta un ${share}`,

    runs: 'Sesiones de carrera',
    swims: 'Sesiones de natación',
    loadsAgreeing: (agreeing, compared, share, points) =>
      `${agreeing} de ${compared} con una diferencia de hasta un ${share} o ${puntos(points)}`,
    noRunCompared: 'Ninguna sesión de carrera comparada',
    noSwimCompared: 'Ninguna sesión de natación comparada',

    untitledRide: 'Sesión en bici sin título',
    untitledRun: 'Sesión de carrera sin título',
    untitledSwim: 'Sesión de natación sin título',
    untitledActivity: 'Actividad sin título',
  },
})
