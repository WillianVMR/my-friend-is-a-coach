import { catalog } from '../../words/catalog'
import { plural } from '../../words/intl'

/**
 * The Sessions done as planned section. The names of the classes are the
 * Calendar's (`matchingWords.ts`). Shares come already formatted.
 */
export const complianceWords = catalog({
  en: {
    heading: 'Sessions done as planned',
    /** Before the choice between every session and the key ones. */
    sessions: 'Sessions',
    all: 'All',
    key: 'Key sessions',
    /** Of the sessions that have a class, those done as planned. */
    doneOfJudged: (done: number, judged: number, share: string) =>
      `${done} of ${judged} judged ${plural(judged, { one: 'session', other: 'sessions' })} done as planned (${share})`,
    noneJudged: 'No session judged yet.',
    /** The class of a session that has none yet. */
    open: 'Not judged yet',
    unplannedActivities: (count: number) => `Unplanned activities: ${count}`,
    noPlan: 'No plan was generated for this week.',
    noPlanInPeriod: 'No week of this period was generated from a plan.',
    fourWeekSum:
      'Each bar adds up the sessions of that week and the three before it.',
    classes:
      'These are the classes the Calendar shows on each session. A session is not judged yet while its day is not over, or when its activity has neither a time nor a load to judge it by.',
    /** How many sessions were planned. */
    planned: 'Planned',
    share: 'Share',
    caption: 'Sessions by week and class',
    keyCaption: 'Key sessions by week and class',
    nothingYet:
      'Nothing to show yet. Import your history from Intervals.icu first.',
  },
  pt: {
    heading: 'Treinos feitos como planejado',
    sessions: 'Treinos',
    all: 'Todos',
    key: 'Treinos-chave',
    doneOfJudged: (done, judged, share) =>
      `${done} de ${judged} ${plural(judged, { one: 'treino avaliado feito', other: 'treinos avaliados feitos' })} como planejado (${share})`,
    noneJudged: 'Nenhum treino avaliado ainda.',
    open: 'Ainda não avaliado',
    unplannedActivities: (count) => `Atividades fora do plano: ${count}`,
    noPlan: 'Nenhum plano foi gerado para esta semana.',
    noPlanInPeriod: 'Nenhuma semana deste período foi gerada por um plano.',
    fourWeekSum:
      'Cada barra soma os treinos dessa semana e das três anteriores.',
    classes:
      'Estas são as classes que o Calendário mostra em cada treino. Um treino ainda não é avaliado enquanto o dia dele não termina, ou quando a atividade dele não tem nem tempo nem carga para avaliar.',
    planned: 'Planejado',
    share: 'Percentual',
    caption: 'Treinos por semana e classe',
    keyCaption: 'Treinos-chave por semana e classe',
    nothingYet:
      'Ainda não há nada para mostrar. Importe primeiro seu histórico do Intervals.icu.',
  },
  es: {
    heading: 'Sesiones hechas según lo planificado',
    sessions: 'Sesiones',
    all: 'Todas',
    key: 'Sesiones clave',
    doneOfJudged: (done, judged, share) =>
      `${done} de ${judged} ${plural(judged, { one: 'sesión evaluada hecha', other: 'sesiones evaluadas hechas' })} según lo planificado (${share})`,
    noneJudged: 'Ninguna sesión evaluada todavía.',
    open: 'Aún sin evaluar',
    unplannedActivities: (count) => `Actividades fuera del plan: ${count}`,
    noPlan: 'No se generó ningún plan para esta semana.',
    noPlanInPeriod: 'Ninguna semana de este periodo se generó con un plan.',
    fourWeekSum:
      'Cada barra suma las sesiones de esa semana y de las tres anteriores.',
    classes:
      'Estas son las clases que el Calendario muestra en cada sesión. Una sesión aún no se evalúa mientras su día no termina, o cuando su actividad no tiene ni tiempo ni carga con que evaluarla.',
    planned: 'Planificada',
    share: 'Porcentaje',
    caption: 'Sesiones por semana y clase',
    keyCaption: 'Sesiones clave por semana y clase',
    nothingYet:
      'Aún no hay nada que mostrar. Importa primero tu historial de Intervals.icu.',
  },
})
