import { catalog } from '../../words/catalog'

/** The three zones, by the server's code. Feminine in Portuguese and Spanish, as intensity is. */
export const zoneWords = catalog({
  en: { low: 'Low', moderate: 'Moderate', high: 'High' },
  pt: { low: 'Baixa', moderate: 'Moderada', high: 'Alta' },
  es: { low: 'Baja', moderate: 'Moderada', high: 'Alta' },
})

/** The server's verdict on a zone, by its code, as it stands after a dot or a comma. */
export const zoneVerdictWords = catalog({
  en: {
    within: 'in the range',
    below_min: 'below the range',
    above_max: 'above the range',
  },
  pt: {
    within: 'dentro da faixa',
    below_min: 'abaixo da faixa',
    above_max: 'acima da faixa',
  },
  es: {
    within: 'dentro del rango',
    below_min: 'por debajo del rango',
    above_max: 'por encima del rango',
  },
})

/** The shares come already formatted. */
export const intensityWords = catalog({
  en: {
    plannedIntensity: 'Planned intensity',
    aim: (target: string, min: string, max: string) =>
      `aim ${target}, range ${min} to ${max}`,
    /** A zone's line as a screen reader hears it, made of the words it shows. */
    heard: (zone: string, share: string, aim: string, verdict: string) =>
      `${zone} ${share}, ${aim}, ${verdict}.`,
  },
  pt: {
    plannedIntensity: 'Intensidade planejada',
    aim: (target, min, max) => `alvo ${target}, faixa de ${min} a ${max}`,
    heard: (zone, share, aim, verdict) =>
      `${zone} ${share}, ${aim}, ${verdict}.`,
  },
  es: {
    plannedIntensity: 'Intensidad planificada',
    aim: (target, min, max) => `objetivo ${target}, rango de ${min} a ${max}`,
    heard: (zone, share, aim, verdict) =>
      `${zone} ${share}, ${aim}, ${verdict}.`,
  },
})
