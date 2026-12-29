import { catalog } from '../../words/catalog'
import { settingsWords } from '../settings/settingsWords'

/** How a workout went, on its page: the form's words and the answer's. */
export const checkInWords = catalog({
  en: {
    howItWent: 'How it went',
    effort: 'Effort',
    howItFelt: 'How it felt',
    why: 'Why?',
    /** An effort that has a word, for a screen reader. */
    effortNamed: (effort: number, word: string) => `${effort}, ${word}`,
    noAnswer: 'No answer yet.',
    answer: 'Answer',
    change: settingsWords.en.change,
    remove: 'Remove',
    save: settingsWords.en.save,
    cancel: settingsWords.en.cancel,
    /** The answer in a line: both, or the one there is. `feel` is a word of `feelSaidWords`. */
    effortAndFeel: (effort: number, highest: number, feel: string) =>
      `Effort ${effort} of ${highest} · Felt ${feel}`,
    effortAlone: (effort: number, highest: number) =>
      `Effort ${effort} of ${highest}`,
    feelAlone: (feel: string) => `Felt ${feel}`,
    /** `reasons` is a list of the words of `reasonSaidWords`. */
    because: (reasons: string) => `Why: ${reasons}`,
  },
  pt: {
    howItWent: 'Como foi',
    effort: 'Esforço',
    howItFelt: 'Como você se sentiu',
    why: 'Por quê?',
    effortNamed: (effort, word) => `${effort}, ${word}`,
    noAnswer: 'Ainda sem resposta.',
    answer: 'Responder',
    change: settingsWords.pt.change,
    remove: 'Remover',
    save: settingsWords.pt.save,
    cancel: settingsWords.pt.cancel,
    effortAndFeel: (effort, highest, feel) =>
      `Esforço ${effort} de ${highest} · Você se sentiu ${feel}`,
    effortAlone: (effort, highest) => `Esforço ${effort} de ${highest}`,
    feelAlone: (feel) => `Você se sentiu ${feel}`,
    because: (reasons) => `Por quê: ${reasons}`,
  },
  es: {
    howItWent: 'Cómo fue',
    effort: 'Esfuerzo',
    howItFelt: 'Cómo te sentiste',
    why: '¿Por qué?',
    effortNamed: (effort, word) => `${effort}, ${word}`,
    noAnswer: 'Aún sin respuesta.',
    answer: 'Responder',
    change: settingsWords.es.change,
    remove: 'Quitar',
    save: settingsWords.es.save,
    cancel: settingsWords.es.cancel,
    effortAndFeel: (effort, highest, feel) =>
      `Esfuerzo ${effort} de ${highest} · Te sentiste ${feel}`,
    effortAlone: (effort, highest) => `Esfuerzo ${effort} de ${highest}`,
    feelAlone: (feel) => `Te sentiste ${feel}`,
    because: (reasons) => `Por qué: ${reasons}`,
  },
})

/** The words under five of the efforts, by the effort. */
export const effortWords = catalog({
  en: {
    1: 'Very easy',
    3: 'Moderate',
    5: 'Hard',
    7: 'Very hard',
    10: 'Maximal',
  },
  pt: {
    1: 'Muito fácil',
    3: 'Moderado',
    5: 'Difícil',
    7: 'Muito difícil',
    10: 'Máximo',
  },
  es: {
    1: 'Muy fácil',
    3: 'Moderado',
    5: 'Duro',
    7: 'Muy duro',
    10: 'Máximo',
  },
})

/**
 * How it felt, by the server's code, as the form offers it. No word may agree
 * with the athlete, whose gender the application does not know: so "Sem força"
 * and not "Fraco".
 */
export const feelWords = catalog({
  en: {
    strong: 'Strong',
    good: 'Good',
    normal: 'Normal',
    poor: 'Poor',
    weak: 'Weak',
  },
  pt: {
    strong: 'Forte',
    good: 'Bem',
    normal: 'Normal',
    poor: 'Mal',
    weak: 'Sem força',
  },
  es: {
    strong: 'Fuerte',
    good: 'Bien',
    normal: 'Normal',
    poor: 'Mal',
    weak: 'Débil',
  },
})

/** The same inside the line of an answer. */
export const feelSaidWords = catalog({
  en: {
    strong: 'strong',
    good: 'good',
    normal: 'normal',
    poor: 'poor',
    weak: 'weak',
  },
  pt: {
    strong: 'forte',
    good: 'bem',
    normal: 'normal',
    poor: 'mal',
    weak: 'sem força',
  },
  es: {
    strong: 'fuerte',
    good: 'bien',
    normal: 'normal',
    poor: 'mal',
    weak: 'débil',
  },
})

/** Why it went so, by the server's code, as the form offers it. */
export const reasonWords = catalog({
  en: {
    too_hard: 'Too hard',
    tired: 'Tired',
    slept_badly: 'Slept badly',
    ill: 'Ill',
    short_of_food: 'Short of food',
    heat: 'Heat',
    no_time: 'No time',
    pain: 'Pain or injury',
    equipment: 'Equipment',
  },
  pt: {
    too_hard: 'Difícil demais',
    tired: 'Cansaço',
    slept_badly: 'Dormi mal',
    ill: 'Doente',
    short_of_food: 'Pouca comida',
    heat: 'Calor',
    no_time: 'Sem tempo',
    pain: 'Dor ou lesão',
    equipment: 'Equipamento',
  },
  es: {
    too_hard: 'Demasiado duro',
    tired: 'Cansancio',
    slept_badly: 'Dormí mal',
    ill: 'Enfermedad',
    short_of_food: 'Poca comida',
    heat: 'Calor',
    no_time: 'Sin tiempo',
    pain: 'Dolor o lesión',
    equipment: 'Equipo',
  },
})

/** The same inside the line of an answer. */
export const reasonSaidWords = catalog({
  en: {
    too_hard: 'too hard',
    tired: 'tired',
    slept_badly: 'slept badly',
    ill: 'ill',
    short_of_food: 'short of food',
    heat: 'heat',
    no_time: 'no time',
    pain: 'pain or injury',
    equipment: 'equipment',
  },
  pt: {
    too_hard: 'difícil demais',
    tired: 'cansaço',
    slept_badly: 'dormi mal',
    ill: 'doente',
    short_of_food: 'pouca comida',
    heat: 'calor',
    no_time: 'sem tempo',
    pain: 'dor ou lesão',
    equipment: 'equipamento',
  },
  es: {
    too_hard: 'demasiado duro',
    tired: 'cansancio',
    slept_badly: 'dormí mal',
    ill: 'enfermedad',
    short_of_food: 'poca comida',
    heat: 'calor',
    no_time: 'sin tiempo',
    pain: 'dolor o lesión',
    equipment: 'equipo',
  },
})
