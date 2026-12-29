import { catalog } from '../../words/catalog'

/** "Fuel" on the page of a planned session: each entry a whole sentence, its numbers formatted. */
export const fuelWords = catalog({
  en: {
    /** The heading of the part. */
    fuel: 'Fuel',
    none: 'No carbohydrate is needed during this session.',
    optional:
      'Carbohydrate is optional for this session: a small amount, or a mouth rinse, can help.',
    /** A range in grams an hour, then the same range in grams over the session. */
    range: (lowAnHour: string, highAnHour: string, low: string, high: string) =>
      `Take ${lowAnHour} to ${highAnHour} g of carbohydrate an hour: ${low} to ${high} g over this session.`,
    /** After a range, for a session of low intensity: a key one can be, so it is not called easy. */
    lowerEnd: 'At a low intensity the lower end is enough.',
    /** After a range that reaches above so many grams an hour. */
    mix: (anHour: string) =>
      `More than ${anHour} g an hour needs a mix of glucose and fructose.`,
    /** Right after the mix, which "such a mix" points at: what some take, above the range. */
    practisedUpTo: (upTo: string) =>
      `With practice in training, some athletes take up to ${upTo} g an hour of such a mix.`,
    /** Right after that, which "it" points at: beside the high end of the range. */
    notShownFaster: (high: string) =>
      `Studies so far have not shown that it makes you faster than ${high} g an hour.`,
    notInWater: 'Nothing is taken in the water, so a swim has no target.',
    /** After what a leg of a brick takes, a range or not. */
    byBrick:
      "This session is a leg of a brick, so what to take goes by the whole brick's length.",
    /** Always, under the rest. */
    guidance:
      'A starting point from published guidance, not advice made for you.',
  },
  pt: {
    fuel: 'Alimentação no treino',
    none: 'Não é preciso consumir carboidratos durante este treino.',
    optional:
      'Os carboidratos são opcionais neste treino: uma pequena quantidade, ou um bochecho, pode ajudar.',
    range: (lowAnHour, highAnHour, low, high) =>
      `Consuma de ${lowAnHour} a ${highAnHour} g de carboidratos por hora: de ${low} a ${high} g neste treino.`,
    lowerEnd: 'Em intensidade baixa, o limite inferior basta.',
    mix: (anHour) =>
      `Mais de ${anHour} g por hora exige uma mistura de glicose e frutose.`,
    practisedUpTo: (upTo) =>
      `Com prática nos treinos, alguns atletas consomem até ${upTo} g por hora de uma mistura assim.`,
    notShownFaster: (high) =>
      `Até agora, os estudos não mostraram que isso faça você ir mais rápido do que com ${high} g por hora.`,
    notInWater:
      'Não se consome nada na água, por isso um treino de natação não tem alvo.',
    byBrick:
      'Este treino é um trecho de um brick, por isso o que consumir depende da duração do brick inteiro.',
    guidance:
      'Um ponto de partida baseado em recomendações publicadas, não um conselho feito para você.',
  },
  es: {
    fuel: 'Alimentación en el entrenamiento',
    none: 'No hace falta tomar carbohidratos durante esta sesión.',
    optional:
      'Los carbohidratos son opcionales en esta sesión: una pequeña cantidad, o un enjuague bucal, puede ayudar.',
    range: (lowAnHour, highAnHour, low, high) =>
      `Toma de ${lowAnHour} a ${highAnHour} g de carbohidratos por hora: de ${low} a ${high} g en esta sesión.`,
    lowerEnd: 'A intensidad baja, basta con el límite inferior.',
    mix: (anHour) =>
      `Más de ${anHour} g por hora requiere una mezcla de glucosa y fructosa.`,
    practisedUpTo: (upTo) =>
      `Con práctica en los entrenamientos, algunos atletas toman hasta ${upTo} g por hora de una mezcla así.`,
    notShownFaster: (high) =>
      `Hasta ahora, los estudios no han mostrado que eso te haga ir más rápido que con ${high} g por hora.`,
    notInWater:
      'En el agua no se toma nada, por eso una sesión de natación no tiene objetivo.',
    byBrick:
      'Esta sesión es un segmento de un brick, por eso lo que conviene tomar depende de la duración del brick entero.',
    guidance:
      'Un punto de partida basado en recomendaciones publicadas, no un consejo hecho para ti.',
  },
})
