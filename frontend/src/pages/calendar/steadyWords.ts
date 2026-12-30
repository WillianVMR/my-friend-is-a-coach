import { catalog } from '../../words/catalog'

/**
 * The steady work of a ride on the trainer, on its page (spec 4.1). A percentage
 * and a moment of the recording's clock come formatted.
 */
export const steadyWords = catalog({
  en: {
    steadyWork: 'Steady work',
    /** `percent` has no sign: the sentence says which way it went. */
    fell: (percent: string) =>
      `Power to heart rate fell by ${percent} from the first half to the second.`,
    rose: (percent: string) =>
      `Power to heart rate rose by ${percent} from the first half to the second.`,
    whatItIs:
      'Decoupling: how much the power you held for each heartbeat changed between the two halves of the steady part. A rise in heart rate at the same power shows as a fall.',
    measuredFrom: (start: string, end: string) =>
      `Measured from ${start} to ${end} of the recording.`,
    /** Only beside a number: theirs is shown nowhere here, and not compared. */
    mayDiffer:
      'The app works this number out its own way, so it may differ from the decoupling Intervals.icu shows for the same ride.',
    /** The name of the table of the two halves, and its heads. */
    halves: 'The two halves of the steady part',
    half: 'Half',
    averagePower: 'Average power',
    averageHeartRate: 'Average heart rate',
    /** Its rows: the first half and the second. */
    first: 'First',
    second: 'Second',
  },
  pt: {
    steadyWork: 'Trabalho constante',
    fell: (percent) =>
      `A relação entre potência e frequência cardíaca caiu ${percent} da primeira para a segunda metade.`,
    rose: (percent) =>
      `A relação entre potência e frequência cardíaca subiu ${percent} da primeira para a segunda metade.`,
    whatItIs:
      'Desacoplamento: quanto mudou, entre as duas metades da parte constante, a potência que você manteve para cada batimento. Uma frequência cardíaca que sobe com a mesma potência aparece como uma queda.',
    measuredFrom: (start, end) => `Medido de ${start} a ${end} do registro.`,
    mayDiffer:
      'O aplicativo tem um cálculo próprio para este número, por isso ele pode ser diferente do desacoplamento que o Intervals.icu mostra para o mesmo pedal.',
    halves: 'As duas metades da parte constante',
    half: 'Metade',
    averagePower: 'Potência média',
    averageHeartRate: 'FC média',
    first: 'Primeira',
    second: 'Segunda',
  },
  es: {
    steadyWork: 'Trabajo constante',
    fell: (percent) =>
      `La relación entre potencia y frecuencia cardíaca bajó un ${percent} de la primera mitad a la segunda.`,
    rose: (percent) =>
      `La relación entre potencia y frecuencia cardíaca subió un ${percent} de la primera mitad a la segunda.`,
    whatItIs:
      'Desacoplamiento: cuánto cambió, entre las dos mitades de la parte constante, la potencia que mantuviste por cada latido. Una frecuencia cardíaca que sube con la misma potencia aparece como una bajada.',
    measuredFrom: (start, end) => `Medido de ${start} a ${end} del registro.`,
    mayDiffer:
      'La aplicación tiene un cálculo propio para este número, por eso puede ser distinto del desacoplamiento que Intervals.icu muestra para la misma sesión en bici.',
    halves: 'Las dos mitades de la parte constante',
    half: 'Mitad',
    averagePower: 'Potencia media',
    averageHeartRate: 'FC media',
    first: 'Primera',
    second: 'Segunda',
  },
})
