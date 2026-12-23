import { catalog } from '../../words/catalog'

/** What only the page of an activity from Garmin says (spec 4.1). */
export const garminWords = catalog({
  en: {
    from: 'From Garmin',
    noLoad:
      "No load yet. A recording from Garmin needs your own thresholds. A load from heart rate also needs your weighting and the day's resting heart rate.",
    open: 'Hide this workout',
    question: 'Hide this workout? It will not come back from Garmin.',
    remove: 'Hide',
    keep: 'Keep it',
  },
  pt: {
    from: 'Do Garmin',
    noLoad:
      'Ainda sem carga. Um registro vindo do Garmin precisa dos seus próprios limiares. Uma carga por frequência cardíaca também precisa da sua ponderação e da frequência cardíaca em repouso do dia.',
    open: 'Ocultar este treino',
    question: 'Ocultar este treino? Ele não voltará do Garmin.',
    remove: 'Ocultar',
    keep: 'Manter',
  },
  es: {
    from: 'De Garmin',
    noLoad:
      'Todavía sin carga. Un registro procedente de Garmin necesita tus propios umbrales. Una carga por frecuencia cardíaca también necesita tu ponderación y la frecuencia cardíaca en reposo del día.',
    open: 'Ocultar este entrenamiento',
    question: '¿Ocultar este entrenamiento? No volverá desde Garmin.',
    remove: 'Ocultar',
    keep: 'Conservar',
  },
})
