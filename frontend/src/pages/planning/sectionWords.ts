import { formatDay } from '../../format'
import { catalog } from '../../words/catalog'

/**
 * The names of Planning's sections, by their ids (`SECTIONS`): each is a
 * heading and a link of "On this page". "Generate" and "Publish" are the
 * sections' names here, not their buttons'.
 */
export const sectionWords = catalog({
  en: {
    report: 'Weekly report',
    generate: 'Generate',
    weeks: 'This week and next',
    publish: 'Publish',
    outline: 'The outline',
    'made-from': 'Made from',
  },
  pt: {
    report: 'Relatório semanal',
    generate: 'Gerar',
    weeks: 'Esta semana e a próxima',
    publish: 'Publicar',
    outline: 'A estrutura do plano',
    'made-from': 'Feito a partir de',
  },
  es: {
    report: 'Informe semanal',
    generate: 'Generar',
    weeks: 'Esta semana y la próxima',
    publish: 'Publicar',
    outline: 'La estructura del plan',
    'made-from': 'Hecho a partir de',
  },
})

/** The name of a generated week's section, from its first and last day, "2026-12-07". */
export const weekSectionWords = catalog({
  en: {
    name: (first: string, last: string) =>
      `Week of ${formatDay(first)} to ${formatDay(last)}`,
  },
  pt: {
    name: (first, last) => `Semana de ${formatDay(first)} a ${formatDay(last)}`,
  },
  es: {
    name: (first, last) =>
      `Semana del ${formatDay(first)} al ${formatDay(last)}`,
  },
})
