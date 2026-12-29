import { catalog } from '../../words/catalog'
import { listOf } from '../../words/intl'

/**
 * The words of the Preferences section: what is stored and the form it is
 * changed in. A long session's name is `longWords`', where the easy rides are
 * done `environmentWords`', a kind of brick `brickWords`', a sport
 * `planSportWords`' and its field `sportInPercentWords`', what a split may be
 * `briefWords.splitRule`, and a weekday `weekdayNow`.
 */
export const preferencesWords = catalog({
  en: {
    whatReadsThem: 'The plan generated on Planning reads the preferences.',
    importFirst:
      'Import the history first, under Intervals.icu above: the preferences belong to an athlete, and there is none before anything has come in.',
    /** The button, and the name of the form it opens. */
    change: 'Change the preferences',

    /** What a screen reader calls the figures. */
    yours: 'Your preferences',
    restDay: 'Rest day',
    easyRides: 'Easy rides',
    /** Of a day: none is preferred. */
    noPreference: 'No preference',
    restDayIsAWish:
      'The rest day is a wish: the plan keeps it when the week allows. It is not a rule.',
    /** The same, as the hint of the rest day's field. */
    aWish: 'A wish: the plan keeps it when the week allows. It is not a rule.',
    longRunDay: 'Weeks with runs keep this day for the long run.',

    bricks: 'Bricks',
    yourBricks: 'Your bricks',
    noBrickAnyDay: 'No day has a brick.',
    /** The choice of no brick on a day. */
    none: 'None',
    whatABrickIs:
      'A brick is two or three sessions back to back in one window, in race order.',
    brickDay:
      'A brick day is a day a brick may go on. With no brief, a week holds its bricks every second week; a week’s brief on Planning decides otherwise.',
    brickAlone: 'A brick’s day holds the brick alone.',
    brickPlanned:
      'A brick is planned when one window of its day allows all its sports and has room for them. Otherwise it is left out, and the week says so.',

    ownSplit: 'Your own split',
    setOwnSplit: 'Set your own split',
    whatTheSplitIs:
      'Each sport’s share of a week’s planned time. A week’s brief on Planning can set another for its week.',
    noSplit:
      'You have no split of your own: the plan splits each week by its default shares.',
    splitOff: 'With none, the plan splits each week by its default shares.',
    splitNotRead:
      'Your split names other sports than your profile does, so the plan does not read it.',
    splitKept:
      'Your split names other sports than your profile does, so the plan does not read it. It is kept as it is unless you change this part.',

    doubleDays: 'Double threshold days',
    whatADoubleDayIs:
      'A double threshold day holds two threshold sessions, each in its own window of the day, and the plan holds one where the week has room.',
    noDoubleDay: 'No day is a double threshold day.',
    /** The weekdays, as they stand inside a line. */
    yourDoubleDays: (days: string[]) =>
      `Your double threshold days: ${days.join(', ')}.`,
  },
  pt: {
    whatReadsThem: 'O plano gerado em Planejamento lê as preferências.',
    importFirst:
      'Importe primeiro o histórico, na seção Intervals.icu, acima: não há preferências sem atleta, e não há atleta antes de chegar algum dado.',
    change: 'Alterar as preferências',

    yours: 'Suas preferências',
    restDay: 'Dia de descanso',
    easyRides: 'Pedais leves',
    noPreference: 'Sem preferência',
    restDayIsAWish:
      'O dia de descanso é um desejo: o plano o respeita quando a semana permite. Não é uma regra.',
    aWish:
      'Um desejo: o plano o respeita quando a semana permite. Não é uma regra.',
    longRunDay:
      'As semanas com treinos de corrida reservam este dia para a corrida longa.',

    bricks: 'Bricks',
    yourBricks: 'Seus bricks',
    noBrickAnyDay: 'Nenhum dia tem brick.',
    none: 'Nenhum',
    whatABrickIs:
      'Um brick são dois ou três treinos, um logo depois do outro, em uma mesma janela, na ordem da prova.',
    brickDay:
      'Um dia de brick é um dia em que um brick pode entrar. Sem orientações, os bricks entram em semanas alternadas; as orientações de uma semana, em Planejamento, podem definir outra coisa.',
    brickAlone: 'O dia de um brick tem só o brick.',
    brickPlanned:
      'Um brick é planejado quando uma mesma janela do dia dele permite todos os esportes do brick e tem espaço para eles. Caso contrário, ele fica de fora, e a semana avisa.',

    ownSplit: 'Sua própria divisão por esporte',
    setOwnSplit: 'Definir sua própria divisão por esporte',
    whatTheSplitIs:
      'O percentual de cada esporte no tempo planejado de uma semana. As orientações de uma semana, em Planejamento, podem definir outra divisão para essa semana.',
    noSplit:
      'Você não tem sua própria divisão por esporte: o plano divide cada semana pelos percentuais padrão.',
    splitOff:
      'Sem uma divisão própria, o plano divide cada semana pelos percentuais padrão.',
    splitNotRead:
      'Sua divisão por esporte inclui esportes diferentes dos do seu perfil, por isso o plano não a lê.',
    splitKept:
      'Sua divisão por esporte inclui esportes diferentes dos do seu perfil, por isso o plano não a lê. Ela continua como está, a menos que você altere esta parte.',

    doubleDays: 'Dias de limiar duplo',
    whatADoubleDayIs:
      'Um dia de limiar duplo tem dois treinos de limiar, cada um na sua própria janela do dia, e o plano inclui um desses dias quando a semana tem espaço.',
    noDoubleDay: 'Nenhum dia é de limiar duplo.',
    yourDoubleDays: (days) => `Seus dias de limiar duplo: ${listOf(days)}.`,
  },
  es: {
    whatReadsThem: 'El plan generado en Planificación lee las preferencias.',
    importFirst:
      'Importa primero el historial, en la sección Intervals.icu, más arriba: no hay preferencias sin atleta, y no hay atleta antes de que llegue algún dato.',
    change: 'Modificar las preferencias',

    yours: 'Tus preferencias',
    restDay: 'Día de descanso',
    easyRides: 'Sesiones suaves en bici',
    noPreference: 'Sin preferencia',
    restDayIsAWish:
      'El día de descanso es un deseo: el plan lo respeta cuando la semana lo permite. No es una regla.',
    aWish:
      'Un deseo: el plan lo respeta cuando la semana lo permite. No es una regla.',
    longRunDay:
      'Las semanas con sesiones de carrera reservan este día para el rodaje largo.',

    bricks: 'Bricks',
    yourBricks: 'Tus bricks',
    noBrickAnyDay: 'Ningún día tiene brick.',
    none: 'Ninguno',
    whatABrickIs:
      'Un brick son dos o tres sesiones, una justo después de la otra, en una misma franja, en el orden de la prueba.',
    brickDay:
      'Un día de brick es un día en el que puede ir un brick. Sin indicaciones, los bricks van en semanas alternas; las indicaciones de una semana, en Planificación, pueden definir otra cosa.',
    brickAlone: 'El día de un brick tiene solo el brick.',
    brickPlanned:
      'Un brick se planifica cuando una misma franja de su día permite todos sus deportes y tiene espacio para ellos. Si no, queda fuera, y la semana lo indica.',

    ownSplit: 'Tu propio reparto por deporte',
    setOwnSplit: 'Definir tu propio reparto por deporte',
    whatTheSplitIs:
      'El porcentaje de cada deporte en el tiempo planificado de una semana. Las indicaciones de una semana, en Planificación, pueden definir otro reparto para esa semana.',
    noSplit:
      'No tienes tu propio reparto por deporte: el plan reparte cada semana según sus porcentajes predeterminados.',
    splitOff:
      'Sin un reparto propio, el plan reparte cada semana según sus porcentajes predeterminados.',
    splitNotRead:
      'Tu reparto por deporte incluye deportes distintos de los de tu perfil, por eso el plan no lo lee.',
    splitKept:
      'Tu reparto por deporte incluye deportes distintos de los de tu perfil, por eso el plan no lo lee. Se queda como está, salvo que modifiques esta parte.',

    doubleDays: 'Días de doble umbral',
    whatADoubleDayIs:
      'Un día de doble umbral tiene dos sesiones de umbral, cada una en su propia franja del día, y el plan incluye uno de esos días cuando la semana tiene espacio.',
    noDoubleDay: 'Ningún día es de doble umbral.',
    yourDoubleDays: (days) => `Tus días de doble umbral: ${listOf(days)}.`,
  },
})

/**
 * What the section opens with, by what it holds for this athlete (`ledeFor`):
 * always the long ride, the rest day and the easy rides, and with them the
 * long run, the bricks with the split, and the double threshold days.
 */
export const preferencesLedeWords = catalog({
  en: {
    always:
      'How you like your week to go: the day of the long ride, a rest day, and where the easy rides are done.',
    run: 'How you like your week to go: the day of the long ride, a rest day, where the easy rides are done, and the day of the long run.',
    bricks:
      'How you like your week to go: the day of the long ride, a rest day, where the easy rides are done, the days of the bricks, and your own split.',
    run_bricks:
      'How you like your week to go: the day of the long ride, a rest day, where the easy rides are done, the day of the long run, the days of the bricks, and your own split.',
    doubles:
      'How you like your week to go: the day of the long ride, a rest day, where the easy rides are done, and your double threshold days.',
    run_doubles:
      'How you like your week to go: the day of the long ride, a rest day, where the easy rides are done, the day of the long run, and your double threshold days.',
    bricks_doubles:
      'How you like your week to go: the day of the long ride, a rest day, where the easy rides are done, the days of the bricks, your own split, and your double threshold days.',
    run_bricks_doubles:
      'How you like your week to go: the day of the long ride, a rest day, where the easy rides are done, the day of the long run, the days of the bricks, your own split, and your double threshold days.',
  },
  pt: {
    always:
      'Como você gosta que sua semana seja: o dia do pedal longo, um dia de descanso e onde os pedais leves são feitos.',
    run: 'Como você gosta que sua semana seja: o dia do pedal longo, um dia de descanso, onde os pedais leves são feitos e o dia da corrida longa.',
    bricks:
      'Como você gosta que sua semana seja: o dia do pedal longo, um dia de descanso, onde os pedais leves são feitos, os dias dos bricks e sua própria divisão por esporte.',
    run_bricks:
      'Como você gosta que sua semana seja: o dia do pedal longo, um dia de descanso, onde os pedais leves são feitos, o dia da corrida longa, os dias dos bricks e sua própria divisão por esporte.',
    doubles:
      'Como você gosta que sua semana seja: o dia do pedal longo, um dia de descanso, onde os pedais leves são feitos e seus dias de limiar duplo.',
    run_doubles:
      'Como você gosta que sua semana seja: o dia do pedal longo, um dia de descanso, onde os pedais leves são feitos, o dia da corrida longa e seus dias de limiar duplo.',
    bricks_doubles:
      'Como você gosta que sua semana seja: o dia do pedal longo, um dia de descanso, onde os pedais leves são feitos, os dias dos bricks, sua própria divisão por esporte e seus dias de limiar duplo.',
    run_bricks_doubles:
      'Como você gosta que sua semana seja: o dia do pedal longo, um dia de descanso, onde os pedais leves são feitos, o dia da corrida longa, os dias dos bricks, sua própria divisão por esporte e seus dias de limiar duplo.',
  },
  es: {
    always:
      'Cómo te gusta que sea tu semana: el día de la salida larga en bici, un día de descanso y dónde se hacen las sesiones suaves en bici.',
    run: 'Cómo te gusta que sea tu semana: el día de la salida larga en bici, un día de descanso, dónde se hacen las sesiones suaves en bici y el día del rodaje largo.',
    bricks:
      'Cómo te gusta que sea tu semana: el día de la salida larga en bici, un día de descanso, dónde se hacen las sesiones suaves en bici, los días de los bricks y tu propio reparto por deporte.',
    run_bricks:
      'Cómo te gusta que sea tu semana: el día de la salida larga en bici, un día de descanso, dónde se hacen las sesiones suaves en bici, el día del rodaje largo, los días de los bricks y tu propio reparto por deporte.',
    doubles:
      'Cómo te gusta que sea tu semana: el día de la salida larga en bici, un día de descanso, dónde se hacen las sesiones suaves en bici y tus días de doble umbral.',
    run_doubles:
      'Cómo te gusta que sea tu semana: el día de la salida larga en bici, un día de descanso, dónde se hacen las sesiones suaves en bici, el día del rodaje largo y tus días de doble umbral.',
    bricks_doubles:
      'Cómo te gusta que sea tu semana: el día de la salida larga en bici, un día de descanso, dónde se hacen las sesiones suaves en bici, los días de los bricks, tu propio reparto por deporte y tus días de doble umbral.',
    run_bricks_doubles:
      'Cómo te gusta que sea tu semana: el día de la salida larga en bici, un día de descanso, dónde se hacen las sesiones suaves en bici, el día del rodaje largo, los días de los bricks, tu propio reparto por deporte y tus días de doble umbral.',
  },
})

/**
 * Which of `preferencesLedeWords` holds: the long run only when its day is
 * shown, the bricks only when they are, and the double threshold days only
 * when the server offers them.
 */
export function ledeFor(
  runs: boolean,
  bricksShown: boolean,
  doublesShown: boolean,
): keyof typeof preferencesLedeWords.en {
  if (runs && bricksShown) {
    return doublesShown ? 'run_bricks_doubles' : 'run_bricks'
  }
  if (runs) return doublesShown ? 'run_doubles' : 'run'
  if (bricksShown) return doublesShown ? 'bricks_doubles' : 'bricks'
  return doublesShown ? 'doubles' : 'always'
}
