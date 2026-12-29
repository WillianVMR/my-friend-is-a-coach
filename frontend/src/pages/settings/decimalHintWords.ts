import { catalog } from '../../words/catalog'

/**
 * The hint under each text field of Settings that holds a decimal, by the
 * field. Each names the mark its field takes in the language
 * (`words/typed.ts`), so a hint and its field change together. The hint of a
 * pace is `typingHintNow`'s, in `thresholdWords.ts`.
 */
export const decimalHintWords = catalog({
  en: {
    /** A leg of a custom triathlon, in km. */
    leg: 'Decimals with a point, like 1.5.',
    /** The distance of an event of one sport, in km. */
    distance:
      'A distance, a duration, or both. Decimals with a point, like 120.5.',
    /** The most hours a week holds. */
    weeklyHours: 'In half hours, like 7.5. Empty: the windows are the limit.',
  },
  pt: {
    leg: 'Decimais com vírgula, como 1,5.',
    distance:
      'Uma distância, uma duração ou as duas. Decimais com vírgula, como 120,5.',
    weeklyHours:
      'De meia em meia hora, como 7,5. Vazio: as janelas são o limite.',
  },
  es: {
    leg: 'Decimales con coma, como 1,5.',
    distance:
      'Una distancia, una duración o ambas. Decimales con coma, como 120,5.',
    weeklyHours:
      'De media en media hora, como 7,5. Vacío: las franjas son el límite.',
  },
})
