import { catalog } from '../../words/catalog'
import { plural } from '../../words/intl'

/**
 * The words of the two forms a goal is set or changed in. A new goal's form is
 * named by the button that opens it (`setGoalWords`). The hints of a decimal
 * field are `decimalHintWords`, a target's hint and unit `thresholdWords.ts`.
 */

/** The form of an event. A priority's letter and the examples of a duration are the same in every language. */
export const eventFormWords = catalog({
  en: {
    /** The form of an event in force. */
    change: 'Change the event',
    /** An event's name, which the athlete gives it. */
    name: 'Name',
    /** Under the format of a triathlon of one's own. */
    ownDistances: 'Your own distance for each leg',
    swim_km: 'Swim, in km',
    bike_km: 'Ride, in km',
    run_km: 'Run, in km',
    distance: 'Distance, in km',
    durationHint: 'Hours and minutes, like 5:30.',
    triathlonDurationHint:
      'Optional for a triathlon. Hours and minutes, like 5:30.',
    priorityHint:
      "In the plan, an A event gets a full taper. A B event gets a few lighter days before it, and its day is kept free. A C event's day is kept free and the week is otherwise trained as usual.",
    /** Over the numbers of days a B event may have. */
    lighterDays: 'Lighter days before',
    lighterDaysHint:
      'The days just before a B event hold only short easy sessions.',
  },
  pt: {
    change: 'Alterar a prova',
    name: 'Nome',
    ownDistances: 'Sua própria distância para cada trecho',
    swim_km: 'Natação, em km',
    bike_km: 'Bike, em km',
    run_km: 'Corrida, em km',
    distance: 'Distância, em km',
    durationHint: 'Horas e minutos, como 5:30.',
    triathlonDurationHint:
      'Opcional para um triathlon. Horas e minutos, como 5:30.',
    priorityHint:
      'No plano, uma prova A tem um polimento completo. Uma prova B tem alguns dias mais leves antes dela, e o dia da prova fica livre. O dia de uma prova C fica livre e, fora isso, você treina normalmente no resto da semana.',
    lighterDays: 'Dias mais leves antes',
    lighterDaysHint:
      'Os dias logo antes de uma prova B só têm treinos leves e curtos.',
  },
  es: {
    change: 'Modificar la prueba',
    name: 'Nombre',
    ownDistances: 'Tu propia distancia para cada segmento',
    swim_km: 'Natación, en km',
    bike_km: 'Bici, en km',
    run_km: 'Carrera a pie, en km',
    distance: 'Distancia, en km',
    durationHint: 'Horas y minutos, como 5:30.',
    triathlonDurationHint:
      'Opcional para un triatlón. Horas y minutos, como 5:30.',
    priorityHint:
      'En el plan, una prueba A tiene un afinamiento completo. Una prueba B tiene algunos días más suaves antes de ella, y el día de la prueba queda libre. El día de una prueba C queda libre y, por lo demás, entrenas con normalidad el resto de la semana.',
    lighterDays: 'Días más suaves antes',
    lighterDaysHint:
      'Los días justo antes de una prueba B solo tienen sesiones suaves y cortas.',
  },
})

/** The form of a marker goal. */
export const markerFormWords = catalog({
  en: {
    /** The form of a marker goal in force. */
    change: 'Change the marker goal',
    threshold: 'Threshold to raise',
    focusBlock: 'Focus block',
    /** A length of the block: the server offers 6 to 8. */
    weeks: (weeks: number) => `${weeks} weeks`,
    testWeek: 'Test week',
    /** What the day typed means. */
    testWeekHint:
      'The day names a week: the test is planned in that week, not on that day exactly.',
    /** `unit` is of `thresholdUnitWords`: "in watts". */
    target: (unit: string) => `Target (optional), ${unit}`,
  },
  pt: {
    change: 'Alterar o objetivo de limiar',
    threshold: 'Limiar que você quer melhorar',
    focusBlock: 'Bloco de foco',
    weeks: (weeks) =>
      plural(weeks, { one: `${weeks} semana`, other: `${weeks} semanas` }),
    testWeek: 'Semana de teste',
    testWeekHint:
      'O dia indica uma semana: o teste é planejado nessa semana, não exatamente nesse dia.',
    target: (unit) => `Alvo (opcional), ${unit}`,
  },
  es: {
    change: 'Modificar el objetivo de umbral',
    threshold: 'Umbral que quieres mejorar',
    focusBlock: 'Bloque de enfoque',
    weeks: (weeks) =>
      plural(weeks, { one: `${weeks} semana`, other: `${weeks} semanas` }),
    testWeek: 'Semana de test',
    testWeekHint:
      'El día indica una semana: el test se planifica en esa semana, no exactamente ese día.',
    target: (unit) => `Valor objetivo (opcional), ${unit}`,
  },
})
