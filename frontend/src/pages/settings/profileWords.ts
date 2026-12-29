import { catalog } from '../../words/catalog'

/**
 * The words of the Profile section. The sports are `planSportWords`', and a
 * weighting is a number, written by `format.ts`.
 */
export const profileWords = catalog({
  en: {
    lede: 'The sports you practice, and your time zone.',
    importFirst:
      'Import the history first, under Intervals.icu above: the profile belongs to an athlete, and there is none before anything has come in.',
    sports: 'Sports you practice',
    generatePlans: 'Generate plans the sports ticked here.',
    chooseOne: 'Choose at least one sport.',
    weighting: 'Heart-rate weighting',
    /** The choice of no weighting. */
    noWeighting: 'None',
    weightingHelp:
      'The constant of the heart-rate load (Banister’s TRIMP). Heart-rate loads of ours are worked out once it is set.',
    /** The two numbers that mark a workout, each with its unit. */
    hotFrom: 'Count a session as hot from, °C',
    altitudeFrom: 'Count a session as at altitude from, m',
    numbersHelp:
      'Leave a field empty for none. The temperature marks only rides and runs outdoors, the altitude any session, and you can mark any session by hand on its page. A mark changes no number of your training.',
    /** What a screen reader calls the figure, and the figure's name. */
    yourTimeZone: 'Your time zone',
    timeZone: 'Time zone',
    timeZoneFrom: 'It comes from Intervals.icu at each sync. Change it there.',
  },
  pt: {
    lede: 'Os esportes que você pratica e seu fuso horário.',
    importFirst:
      'Importe primeiro o histórico, na seção Intervals.icu, acima: não há perfil sem atleta, e não há atleta antes de chegar algum dado.',
    sports: 'Esportes que você pratica',
    generatePlans: '“Gerar” planeja os esportes marcados aqui.',
    chooseOne: 'Escolha pelo menos um esporte.',
    weighting: 'Ponderação da frequência cardíaca',
    noWeighting: 'Nenhuma',
    weightingHelp:
      'A constante da carga por frequência cardíaca (TRIMP de Banister). Nossas cargas por frequência cardíaca são calculadas depois que ela é definida.',
    hotFrom: 'Contar um treino como no calor a partir de, °C',
    altitudeFrom: 'Contar um treino como em altitude a partir de, m',
    numbersHelp:
      'Deixe um campo vazio para não usar nenhum valor. A temperatura marca só pedais e corridas ao ar livre, a altitude marca qualquer treino, e você pode marcar qualquer treino manualmente na página dele. Uma marca não altera nenhum número dos seus treinos.',
    yourTimeZone: 'Seu fuso horário',
    timeZone: 'Fuso horário',
    timeZoneFrom: 'Ele vem do Intervals.icu a cada sincronização. Altere-o lá.',
  },
  es: {
    lede: 'Los deportes que practicas y tu zona horaria.',
    importFirst:
      'Importa primero el historial, en la sección Intervals.icu, más arriba: no hay perfil sin atleta, y no hay atleta antes de que llegue algún dato.',
    sports: 'Deportes que practicas',
    generatePlans: '«Generar» planifica los deportes marcados aquí.',
    chooseOne: 'Elige al menos un deporte.',
    weighting: 'Ponderación de la frecuencia cardíaca',
    noWeighting: 'Ninguna',
    weightingHelp:
      'La constante de la carga por frecuencia cardíaca (TRIMP de Banister). Nuestras cargas por frecuencia cardíaca se calculan una vez que está definida.',
    hotFrom: 'Contar un entrenamiento como con calor desde, °C',
    altitudeFrom: 'Contar un entrenamiento como en altitud desde, m',
    numbersHelp:
      'Deja un campo vacío para no usar ningún valor. La temperatura marca solo sesiones en bici y de carrera al aire libre, la altitud marca cualquier entrenamiento, y puedes marcar a mano cualquier entrenamiento en su página. Una marca no cambia ningún número de tu entrenamiento.',
    yourTimeZone: 'Tu zona horaria',
    timeZone: 'Zona horaria',
    timeZoneFrom:
      'Viene de Intervals.icu en cada sincronización. Modifícala allí.',
  },
})
