import type { ReactNode } from 'react'
import type { ThresholdOf } from '../../api/thresholds'
import { formatDay } from '../../format'
import { catalog } from '../../words/catalog'
import { plural } from '../../words/intl'
import { ridesShowWords } from './whatTrainingShowsWords'

/**
 * The words of the Thresholds section: what holds, a new value, the CSS from
 * test times and what Intervals.icu holds. The names of the thresholds, their
 * units, their hints and where a value came from are `thresholdWords.ts`'s,
 * the sports `planSportWords`', "Cancel" `settingsWords`'.
 *
 * A day is given as the server sends it, and a value already written. A
 * `source` is of `thresholdSourceWords`, a `name` of `thresholdKindWords`.
 */
export const thresholdsSectionWords = catalog({
  en: {
    lede: 'Your thresholds, for each sport you practice. The bike’s FTP is the trainer’s: power is only prescribed there. A value changes only when you confirm one here.',
    whatReadsThem:
      'The load of a ride is worked out with the FTP that holds on its day, of a run with the threshold pace and of a swim with the CSS, and with the one Intervals.icu recorded on the days before your first. A run’s or a swim’s load counts towards your fitness only from the first day of yours on: before it, Intervals.icu’s own load counts. The plan generated on Planning reads the bike’s FTP and LTHR, the run’s threshold pace and the swim’s CSS, for the sports it plans. A heart-rate load reads the LTHR and maximum heart rate of its sport, the bike’s for a ride without measured power and for any other activity, and counts only once both of yours hold.',
    importFirst:
      'Import the history first, under Intervals.icu above: a threshold belongs to an athlete, and there is none before anything has come in.',
    /** Where the thresholds of the sports not practiced are. */
    runAndSwimElsewhere:
      'The run’s and the swim’s thresholds show here once you tick Run or Swim under Profile above.',
    runElsewhere:
      'The run’s thresholds show here once you tick Run under Profile above.',
    swimElsewhere:
      'The swim’s thresholds show here once you tick Swim under Profile above.',

    since: (day: string, source: string) =>
      `since ${formatDay(day)}, ${source}`,
    notSet: 'Not set',
    /** Of the FTP alone. The link leads to the block of that heading. */
    proposed: (value: string, link: (text: string) => ReactNode) => (
      <>
        Proposed: {value}. See {link(ridesShowWords.en.headingInLine)}.
      </>
    ),
    /**
     * `which` is of `thresholdOnButtonWords`, seen by a screen reader alone. The
     * space stands outside it, or the button's name runs together.
     */
    change: (which: ReactNode) => <>Change {which}</>,
    set: (which: ReactNode) => <>Set {which}</>,
    /** The sentence on the loads (`loadsWorkedOutWords`) follows it. */
    confirmed: 'Confirmed.',
    setInZwiftToo:
      'Zwift and Intervals.icu each keep an FTP of their own, and this application changes neither: set the same value there.',
    heldBefore: 'What held before',
    before: (value: string, day: string, source: string) =>
      `${value} from ${formatDay(day)}, ${source}`,

    /** The form of a new value, for a screen reader; and the label of its field. */
    newValue: (name: string) => `${name}, a new value`,
    valueIn: (name: string, unit: string) => `${name}, ${unit}`,
    holdsFrom: 'Holds from',
    confirm: 'Confirm',

    atIntervals: 'What Intervals.icu holds',
    seeAtIntervals:
      'See what Intervals.icu holds for these now. Nothing is taken over until you confirm it.',
    lookUp: 'Look it up at Intervals.icu',
    noneAtIntervals: 'Intervals.icu holds none of these.',
    forTheTrainer: (value: string) => `${value}, its FTP for the trainer`,
    /** `hidden` marks the part that a screen reader alone is told. */
    useThis: (which: string, hidden: (text: string) => ReactNode) => (
      <>Use this {hidden(`as ${which}`)}</>
    ),
  },
  pt: {
    lede: 'Seus limiares, para cada esporte que você pratica. O FTP da bike é o do rolo: a potência só é prescrita ali. Um valor só muda quando você confirma um aqui.',
    whatReadsThem:
      'A carga de um pedal é calculada com o FTP em vigor no dia dele, a de uma corrida com o ritmo de limiar e a de um treino de natação com o CSS; nos dias anteriores ao seu primeiro limiar, com o que o Intervals.icu registrou. A carga de uma corrida ou de um treino de natação só conta para seu condicionamento a partir do primeiro dia do seu próprio limiar: antes dele, conta a carga do próprio Intervals.icu. O plano gerado em Planejamento lê o FTP e o LTHR da bike, o ritmo de limiar da corrida e o CSS da natação, para os esportes que ele planeja. Uma carga por frequência cardíaca lê o LTHR e a frequência cardíaca máxima do esporte dela, os da bike para um pedal sem potência medida e para qualquer outra atividade, e só conta quando você tem os dois em vigor.',
    importFirst:
      'Importe primeiro o histórico, na seção Intervals.icu, acima: não há limiar sem atleta, e não há atleta antes de chegar algum dado.',
    runAndSwimElsewhere:
      'Os limiares da corrida e da natação aparecem aqui quando você marcar Corrida ou Natação em Perfil, acima.',
    runElsewhere:
      'Os limiares da corrida aparecem aqui quando você marcar Corrida em Perfil, acima.',
    swimElsewhere:
      'Os limiares da natação aparecem aqui quando você marcar Natação em Perfil, acima.',

    since: (day, source) => `desde ${formatDay(day)}, ${source}`,
    notSet: 'Sem valor definido',
    proposed: (value, link) => (
      <>
        Proposto: {value}. Veja {link(ridesShowWords.pt.headingInLine)}.
      </>
    ),
    change: (which) => <>Alterar {which}</>,
    set: (which) => <>Definir {which}</>,
    confirmed: 'Confirmado.',
    setInZwiftToo:
      'O Zwift e o Intervals.icu guardam cada um o próprio FTP, e este aplicativo não altera nenhum dos dois: defina o mesmo valor lá.',
    heldBefore: 'O que estava em vigor antes',
    before: (value, day, source) =>
      `${value} a partir de ${formatDay(day)}, ${source}`,

    newValue: (name) => `${name}, novo valor`,
    valueIn: (name, unit) => `${name}, ${unit}`,
    holdsFrom: 'Em vigor a partir de',
    confirm: 'Confirmar',

    atIntervals: 'O que o Intervals.icu tem',
    seeAtIntervals:
      'Veja o que o Intervals.icu tem agora para estes limiares. Nada é adotado até você confirmar.',
    lookUp: 'Consultar no Intervals.icu',
    noneAtIntervals: 'O Intervals.icu não tem nenhum destes limiares.',
    forTheTrainer: (value) => `${value}, o FTP do Intervals.icu para o rolo`,
    useThis: (which, hidden) => <>Usar este valor {hidden(`como ${which}`)}</>,
  },
  es: {
    lede: 'Tus umbrales, para cada deporte que practicas. El FTP de la bici es el del rodillo: la potencia solo se prescribe ahí. Un valor solo cambia cuando confirmas uno aquí.',
    whatReadsThem:
      'La carga de una salida en bici se calcula con el FTP vigente ese día, la de una sesión de carrera con el ritmo umbral y la de una sesión de natación con el CSS; en los días anteriores a tu primer umbral, con el que registró Intervals.icu. La carga de una sesión de carrera o de natación solo cuenta para tu condición física a partir del primer día de tu propio umbral: antes de él, cuenta la carga del propio Intervals.icu. El plan generado en Planificación lee el FTP y el LTHR de la bici, el ritmo umbral de la carrera a pie y el CSS de la natación, para los deportes que planifica. Una carga por frecuencia cardíaca lee el LTHR y la frecuencia cardíaca máxima de su deporte, los de la bici para una salida en bici sin potencia medida y para cualquier otra actividad, y solo cuenta cuando tus dos valores están vigentes.',
    importFirst:
      'Importa primero el historial, en la sección Intervals.icu, más arriba: no hay umbral sin atleta, y no hay atleta antes de que llegue algún dato.',
    runAndSwimElsewhere:
      'Los umbrales de la carrera a pie y de la natación aparecerán aquí cuando marques Carrera o Natación en Perfil, más arriba.',
    runElsewhere:
      'Los umbrales de la carrera a pie aparecerán aquí cuando marques Carrera en Perfil, más arriba.',
    swimElsewhere:
      'Los umbrales de la natación aparecerán aquí cuando marques Natación en Perfil, más arriba.',

    since: (day, source) => `desde el ${formatDay(day)}, ${source}`,
    notSet: 'Sin valor definido',
    proposed: (value, link) => (
      <>
        Propuesto: {value}. Mira {link(ridesShowWords.es.headingInLine)}.
      </>
    ),
    change: (which) => <>Modificar {which}</>,
    set: (which) => <>Definir {which}</>,
    confirmed: 'Confirmado.',
    setInZwiftToo:
      'Zwift e Intervals.icu guardan cada uno su propio FTP, y esta aplicación no modifica ninguno de los dos: define allí el mismo valor.',
    heldBefore: 'Lo que estaba vigente antes',
    before: (value, day, source) =>
      `${value} a partir del ${formatDay(day)}, ${source}`,

    newValue: (name) => `${name}, nuevo valor`,
    valueIn: (name, unit) => `${name}, ${unit}`,
    holdsFrom: 'Vigente a partir de',
    confirm: 'Confirmar',

    atIntervals: 'Lo que tiene Intervals.icu',
    seeAtIntervals:
      'Mira lo que Intervals.icu tiene ahora para estos umbrales. No se adopta nada hasta que lo confirmes.',
    lookUp: 'Consultar en Intervals.icu',
    noneAtIntervals: 'Intervals.icu no tiene ninguno de estos umbrales.',
    forTheTrainer: (value) =>
      `${value}, el FTP de Intervals.icu para el rodillo`,
    useThis: (which, hidden) => <>Usar este valor {hidden(`como ${which}`)}</>,
  },
})

/** The CSS from a 400 m and a 200 m test time. The server's refusals stand beside it as they come. */
export const cssTestWords = catalog({
  en: {
    legend: 'Or work it out from test times',
    explained: 'An all-out 400 m and an all-out 200 m, timed on the same day.',
    time400: '400 m time',
    time200: '200 m time',
    workOut: 'Work out the CSS',
  },
  pt: {
    legend: 'Ou calcule a partir de tempos de teste',
    explained:
      'Um teste de 400 m e um de 200 m, os dois na intensidade máxima, cronometrados no mesmo dia.',
    time400: 'Tempo dos 400 m',
    time200: 'Tempo dos 200 m',
    workOut: 'Calcular o CSS',
  },
  es: {
    legend: 'O calcúlalo a partir de tiempos de test',
    explained:
      'Un test de 400 m y uno de 200 m, los dos a la máxima intensidad, cronometrados el mismo día.',
    time400: 'Tiempo de los 400 m',
    time200: 'Tiempo de los 200 m',
    workOut: 'Calcular el CSS',
  },
})

/**
 * What the loads a threshold is worked out with reach, as the hint at its day
 * says, by the threshold (`thresholdKey`): every threshold works loads out
 * again. The bike's FTP the rides' from power, the run's threshold pace the
 * runs' and the swim's CSS the swims' (decided by the athlete on 2026-12-07,
 * step 3 of stage 3), and an LTHR or a maximum heart rate the heart-rate loads
 * of its sport: the bike's those of a ride without measured power and of any
 * other activity (step 4 of stage 3).
 */
export const reachesWords = catalog({
  en: {
    bike_ftp:
      'The load of every ride from this day on is worked out again with this FTP.',
    bike_lthr:
      'The heart-rate load of every ride without measured power and of every activity of another sport from this day on is worked out again with this LTHR.',
    bike_max_hr:
      'The heart-rate load of every ride without measured power and of every activity of another sport from this day on is worked out again with this maximum heart rate.',
    run_threshold_pace:
      'The load of every run from this day on is worked out again with this threshold pace.',
    run_lthr:
      'The heart-rate load of every run from this day on is worked out again with this LTHR.',
    run_max_hr:
      'The heart-rate load of every run from this day on is worked out again with this maximum heart rate.',
    swim_css:
      'The load of every swim from this day on is worked out again with this CSS.',
    swim_lthr:
      'The heart-rate load of every swim from this day on is worked out again with this LTHR.',
    swim_max_hr:
      'The heart-rate load of every swim from this day on is worked out again with this maximum heart rate.',
  },
  pt: {
    bike_ftp:
      'A carga de todos os pedais a partir deste dia é recalculada com este FTP.',
    bike_lthr:
      'A carga por frequência cardíaca de todos os pedais sem potência medida e de todas as atividades de outros esportes a partir deste dia é recalculada com este LTHR.',
    bike_max_hr:
      'A carga por frequência cardíaca de todos os pedais sem potência medida e de todas as atividades de outros esportes a partir deste dia é recalculada com esta frequência cardíaca máxima.',
    run_threshold_pace:
      'A carga de todas as corridas a partir deste dia é recalculada com este ritmo de limiar.',
    run_lthr:
      'A carga por frequência cardíaca de todas as corridas a partir deste dia é recalculada com este LTHR.',
    run_max_hr:
      'A carga por frequência cardíaca de todas as corridas a partir deste dia é recalculada com esta frequência cardíaca máxima.',
    swim_css:
      'A carga de todos os treinos de natação a partir deste dia é recalculada com este CSS.',
    swim_lthr:
      'A carga por frequência cardíaca de todos os treinos de natação a partir deste dia é recalculada com este LTHR.',
    swim_max_hr:
      'A carga por frequência cardíaca de todos os treinos de natação a partir deste dia é recalculada com esta frequência cardíaca máxima.',
  },
  es: {
    bike_ftp:
      'La carga de todas las salidas en bici a partir de este día se vuelve a calcular con este FTP.',
    bike_lthr:
      'La carga por frecuencia cardíaca de todas las salidas en bici sin potencia medida y de todas las actividades de otros deportes a partir de este día se vuelve a calcular con este LTHR.',
    bike_max_hr:
      'La carga por frecuencia cardíaca de todas las salidas en bici sin potencia medida y de todas las actividades de otros deportes a partir de este día se vuelve a calcular con esta frecuencia cardíaca máxima.',
    run_threshold_pace:
      'La carga de todas las sesiones de carrera a partir de este día se vuelve a calcular con este ritmo umbral.',
    run_lthr:
      'La carga por frecuencia cardíaca de todas las sesiones de carrera a partir de este día se vuelve a calcular con este LTHR.',
    run_max_hr:
      'La carga por frecuencia cardíaca de todas las sesiones de carrera a partir de este día se vuelve a calcular con esta frecuencia cardíaca máxima.',
    swim_css:
      'La carga de todas las sesiones de natación a partir de este día se vuelve a calcular con este CSS.',
    swim_lthr:
      'La carga por frecuencia cardíaca de todas las sesiones de natación a partir de este día se vuelve a calcular con este LTHR.',
    swim_max_hr:
      'La carga por frecuencia cardíaca de todas las sesiones de natación a partir de este día se vuelve a calcular con esta frecuencia cardíaca máxima.',
  },
})

/**
 * How many loads a confirmed threshold worked out again, as the server counted
 * them, by what was counted (`countedFor`): none, one or many.
 */
export const loadsWorkedOutWords = catalog({
  en: {
    ride: (count: number) =>
      count === 0
        ? 'No ride’s load changed.'
        : plural(count, {
            one: `The load of ${count} ride was worked out again.`,
            other: `The load of ${count} rides was worked out again.`,
          }),
    run: (count: number) =>
      count === 0
        ? 'No run’s load changed.'
        : plural(count, {
            one: `The load of ${count} run was worked out again.`,
            other: `The load of ${count} runs was worked out again.`,
          }),
    swim: (count: number) =>
      count === 0
        ? 'No swim’s load changed.'
        : plural(count, {
            one: `The load of ${count} swim was worked out again.`,
            other: `The load of ${count} swims was worked out again.`,
          }),
    activity: (count: number) =>
      count === 0
        ? 'No activity’s load changed.'
        : plural(count, {
            one: `The load of ${count} activity was worked out again.`,
            other: `The load of ${count} activities was worked out again.`,
          }),
  },
  pt: {
    ride: (count) =>
      count === 0
        ? 'Nenhum pedal teve a carga alterada.'
        : plural(count, {
            one: `A carga de ${count} pedal foi recalculada.`,
            other: `A carga de ${count} pedais foi recalculada.`,
          }),
    run: (count) =>
      count === 0
        ? 'Nenhuma corrida teve a carga alterada.'
        : plural(count, {
            one: `A carga de ${count} corrida foi recalculada.`,
            other: `A carga de ${count} corridas foi recalculada.`,
          }),
    swim: (count) =>
      count === 0
        ? 'Nenhum treino de natação teve a carga alterada.'
        : plural(count, {
            one: `A carga de ${count} treino de natação foi recalculada.`,
            other: `A carga de ${count} treinos de natação foi recalculada.`,
          }),
    activity: (count) =>
      count === 0
        ? 'Nenhuma atividade teve a carga alterada.'
        : plural(count, {
            one: `A carga de ${count} atividade foi recalculada.`,
            other: `A carga de ${count} atividades foi recalculada.`,
          }),
  },
  es: {
    ride: (count) =>
      count === 0
        ? 'No cambió la carga de ninguna salida en bici.'
        : plural(count, {
            one: `Se volvió a calcular la carga de ${count} salida en bici.`,
            other: `Se volvió a calcular la carga de ${count} salidas en bici.`,
          }),
    run: (count) =>
      count === 0
        ? 'No cambió la carga de ninguna sesión de carrera.'
        : plural(count, {
            one: `Se volvió a calcular la carga de ${count} sesión de carrera.`,
            other: `Se volvió a calcular la carga de ${count} sesiones de carrera.`,
          }),
    swim: (count) =>
      count === 0
        ? 'No cambió la carga de ninguna sesión de natación.'
        : plural(count, {
            one: `Se volvió a calcular la carga de ${count} sesión de natación.`,
            other: `Se volvió a calcular la carga de ${count} sesiones de natación.`,
          }),
    activity: (count) =>
      count === 0
        ? 'No cambió la carga de ninguna actividad.'
        : plural(count, {
            one: `Se volvió a calcular la carga de ${count} actividad.`,
            other: `Se volvió a calcular la carga de ${count} actividades.`,
          }),
  },
})

const COUNTED_FOR = { bike: 'ride', run: 'run', swim: 'swim' } as const

/** What the server counted for a threshold: activities for the bike's heart rates, else its sport's own. */
export const countedFor = ({
  sport,
  kind,
}: Pick<ThresholdOf, 'sport' | 'kind'>): keyof typeof loadsWorkedOutWords.en =>
  sport === 'bike' && kind !== 'ftp' ? 'activity' : COUNTED_FOR[sport]
