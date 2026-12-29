import { catalog } from '../../words/catalog'

/**
 * What the athlete took during a workout, on its page and on the page of the
 * planned session it carried out. Each entry is a whole sentence, its numbers
 * formatted. None says whether it was enough.
 */
export const fuelTakenWords = catalog({
  en: {
    /** The question of the form that holds the two fields. */
    whatYouTook: 'What you took',
    carbohydrate: 'Carbohydrate, in grams',
    /** Under that field: the grams are not an hour's. */
    inAll: 'In all, over the whole workout.',
    gut: 'How your gut felt',
    /** A choice of the gut's: a number and its word of `gutWords`. */
    gutChoice: (gut: string, word: string) => `${gut}, ${word}`,
    taken: (grams: string) => `Taken: ${grams} g.`,
    takenAnHour: (grams: string, anHour: string) =>
      `Taken: ${grams} g, which is ${anHour} g an hour.`,
    gutSaid: (gut: string, highest: string, word: string) =>
      `Gut: ${gut} of ${highest}, ${word}.`,
    /** Beside what was taken, by the kind of the planned session's target. */
    planned: (low: string, high: string) =>
      `Planned: ${low} to ${high} g an hour.`,
    plannedOptional: 'Planned: carbohydrate optional.',
    plannedNone: 'Planned: no carbohydrate needed.',
    plannedNotInWater:
      'Planned: no target, since nothing is taken in the water.',
    /** By the button that removes the rating, when what was taken goes with it. */
    removedToo: 'Removing your answer also removes what you logged.',
    /** The button that removes it when nothing else was said. */
    removeLogged: 'Remove what you logged',
  },
  pt: {
    whatYouTook: 'O que você consumiu',
    carbohydrate: 'Carboidratos, em gramas',
    inAll: 'No total, no treino inteiro.',
    gut: 'Como seu intestino ficou',
    gutChoice: (gut, word) => `${gut}, ${word}`,
    taken: (grams) => `Consumido: ${grams} g.`,
    takenAnHour: (grams, anHour) =>
      `Consumido: ${grams} g, o que dá ${anHour} g por hora.`,
    gutSaid: (gut, highest, word) =>
      `Intestino: ${gut} de ${highest}, ${word}.`,
    planned: (low, high) => `Planejado: de ${low} a ${high} g por hora.`,
    plannedOptional: 'Planejado: carboidratos opcionais.',
    plannedNone: 'Planejado: sem necessidade de carboidratos.',
    plannedNotInWater:
      'Planejado: sem alvo, porque não se consome nada na água.',
    removedToo: 'Remover sua resposta também remove o que você registrou.',
    removeLogged: 'Remover o que você registrou',
  },
  es: {
    whatYouTook: 'Lo que tomaste',
    carbohydrate: 'Carbohidratos, en gramos',
    inAll: 'En total, en todo el entrenamiento.',
    gut: 'Cómo sentiste el intestino',
    gutChoice: (gut, word) => `${gut}, ${word}`,
    taken: (grams) => `Tomado: ${grams} g.`,
    takenAnHour: (grams, anHour) =>
      `Tomado: ${grams} g, es decir, ${anHour} g por hora.`,
    gutSaid: (gut, highest, word) =>
      `Intestino: ${gut} de ${highest}, ${word}.`,
    planned: (low, high) => `Planificado: de ${low} a ${high} g por hora.`,
    plannedOptional: 'Planificado: carbohidratos opcionales.',
    plannedNone: 'Planificado: sin necesidad de carbohidratos.',
    plannedNotInWater:
      'Planificado: sin objetivo, porque en el agua no se toma nada.',
    removedToo: 'Quitar tu respuesta también quita lo que registraste.',
    removeLogged: 'Quitar lo que registraste',
  },
})

/**
 * How the gut felt, by the number: a published scale's bands in short, one
 * entry a number so that nothing is compared to find a word. In Portuguese and
 * Spanish none agrees with the athlete.
 */
export const gutWords = catalog({
  en: {
    0: 'none',
    1: 'mild',
    2: 'mild',
    3: 'mild',
    4: 'mild',
    5: 'severe',
    6: 'severe',
    7: 'severe',
    8: 'severe',
    9: 'severe',
    10: 'had to stop',
  },
  pt: {
    0: 'sem sintomas',
    1: 'leve',
    2: 'leve',
    3: 'leve',
    4: 'leve',
    5: 'grave',
    6: 'grave',
    7: 'grave',
    8: 'grave',
    9: 'grave',
    10: 'precisei parar',
  },
  es: {
    0: 'sin síntomas',
    1: 'leve',
    2: 'leve',
    3: 'leve',
    4: 'leve',
    5: 'grave',
    6: 'grave',
    7: 'grave',
    8: 'grave',
    9: 'grave',
    10: 'tuve que parar',
  },
})
