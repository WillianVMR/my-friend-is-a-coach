import { catalog } from '../../words/catalog'

/** What a week adds up to, in the month and on a phone. Days come already formatted. */
export const summaryWords = catalog({
  en: {
    weekOf: (day: string) => `Week of ${day}`,
    /** The heads of the two sides of a generated week. */
    plannedSide: 'Planned',
    doneSide: 'Done',
    sessions: 'Sessions',
    activities: 'Activities',
    time: 'Time',
    load: 'Load',
    /** Of the week's loads: those of our own formulas. */
    workedOutHere: 'Worked out here',
    ofAll: (ours: number, all: number) => `${ours} of ${all}`,
    fitness: 'Fitness',
    fatigue: 'Fatigue',
    form: 'Form',
    /** The day fitness, fatigue and form are of. */
    asOf: (day: string) => `On ${day}`,
    breaksARule: 'This week breaks a rule.',
    /** `planning` is the name of that screen. */
    seeIt: (planning: string) => `See it on ${planning}`,
  },
  pt: {
    weekOf: (day) => `Semana de ${day}`,
    plannedSide: 'Planejado',
    doneSide: 'Feito',
    sessions: 'Treinos',
    activities: 'Atividades',
    time: 'Tempo',
    load: 'Carga',
    workedOutHere: 'Calculadas aqui',
    ofAll: (ours, all) => `${ours} de ${all}`,
    fitness: 'Condicionamento',
    fatigue: 'Fadiga',
    form: 'Forma',
    asOf: (day) => `Em ${day}`,
    breaksARule: 'Esta semana quebra uma regra.',
    seeIt: (planning) => `Ver em ${planning}`,
  },
  es: {
    weekOf: (day) => `Semana del ${day}`,
    plannedSide: 'Planificado',
    doneSide: 'Hecho',
    sessions: 'Sesiones',
    activities: 'Actividades',
    time: 'Tiempo',
    load: 'Carga',
    workedOutHere: 'Calculadas aquí',
    ofAll: (ours, all) => `${ours} de ${all}`,
    fitness: 'Condición física',
    fatigue: 'Fatiga',
    form: 'Forma',
    asOf: (day) => `El ${day}`,
    breaksARule: 'Esta semana incumple una regla.',
    seeIt: (planning) => `Ver en ${planning}`,
  },
})
