import { catalog } from '../../words/catalog'
import { plural } from '../../words/intl'

/**
 * The Recovery signals section. What the server says of a night (a flag, too
 * few values, its label) is shown as sent and has no entry here. Every number
 * comes in, from the server's rules.
 */
export const recoveryWords = catalog({
  en: {
    heading: 'Recovery signals',
    /** Before the choice between the three signals. */
    signal: 'Signal',
    hrv: 'HRV',
    restingHr: 'Resting heart rate',
    sleep: 'Sleep',
    months: (count: number) =>
      `${count} ${plural(count, { one: 'month', other: 'months' })}`,
    nightShown: 'Night shown',
    nightShownInChart: 'Night shown in the chart',
    backToNewest: 'Back to the newest night',
    day: 'Day',
    average: (days: number) => `${days}-day average`,
    usualRange: 'Your usual range',
    /** A night's sleep under this is short. */
    shortUnder: 'Short under',
    notRecorded: 'Not recorded',
    noneInPeriod: 'No night in this period has this signal.',
    rangeLines: (recent: number, before: number) =>
      `Each dot is a night, the line is the average of the last ${recent} ${plural(recent, { one: 'day', other: 'days' })}, and the shaded area is your usual range, from the ${before} ${plural(before, { one: 'day', other: 'days' })} before.`,
    sleepLines: (before: number, minutes: number) =>
      `Each dot is a night, the upper line is your average of the ${before} ${plural(before, { one: 'day', other: 'days' })} before, and the lower line is ${minutes} ${plural(minutes, { one: 'minute', other: 'minutes' })} under it.`,
    notes: 'Notes',
    caption: (signal: string) => `${signal} by night`,
  },
  pt: {
    heading: 'Sinais de recuperação',
    signal: 'Sinal',
    hrv: 'HRV',
    restingHr: 'Frequência cardíaca em repouso',
    sleep: 'Sono',
    months: (count) =>
      `${count} ${plural(count, { one: 'mês', other: 'meses' })}`,
    nightShown: 'Noite mostrada',
    nightShownInChart: 'Noite mostrada no gráfico',
    backToNewest: 'Voltar à noite mais recente',
    day: 'Dia',
    average: (days) =>
      `Média de ${days} ${plural(days, { one: 'dia', other: 'dias' })}`,
    usualRange: 'Sua faixa habitual',
    shortUnder: 'Sono curto abaixo de',
    notRecorded: 'Sem registro',
    noneInPeriod: 'Nenhuma noite deste período tem este sinal.',
    rangeLines: (recent, before) =>
      `Cada ponto é uma noite, a linha é a média ${plural(recent, { one: 'do último dia', other: `dos últimos ${recent} dias` })}, e a área sombreada é a sua faixa habitual, com base ${plural(before, { one: 'no dia anterior', other: `nos ${before} dias anteriores` })}.`,
    sleepLines: (before, minutes) =>
      `Cada ponto é uma noite, a linha de cima é a sua média ${plural(before, { one: 'do dia anterior', other: `dos ${before} dias anteriores` })}, e a linha de baixo fica ${minutes} ${plural(minutes, { one: 'minuto', other: 'minutos' })} abaixo dela.`,
    notes: 'Observações',
    caption: (signal) => `${signal} por noite`,
  },
  es: {
    heading: 'Señales de recuperación',
    signal: 'Señal',
    hrv: 'HRV',
    restingHr: 'Frecuencia cardíaca en reposo',
    sleep: 'Sueño',
    months: (count) =>
      `${count} ${plural(count, { one: 'mes', other: 'meses' })}`,
    nightShown: 'Noche mostrada',
    nightShownInChart: 'Noche mostrada en el gráfico',
    backToNewest: 'Volver a la noche más reciente',
    day: 'Día',
    average: (days) =>
      `Media de ${days} ${plural(days, { one: 'día', other: 'días' })}`,
    usualRange: 'Tu rango habitual',
    shortUnder: 'Sueño corto por debajo de',
    notRecorded: 'Sin registro',
    noneInPeriod: 'Ninguna noche de este periodo tiene esta señal.',
    rangeLines: (recent, before) =>
      `Cada punto es una noche, la línea es la media ${plural(recent, { one: 'del último día', other: `de los últimos ${recent} días` })}, y el área sombreada es tu rango habitual, a partir ${plural(before, { one: 'del día anterior', other: `de los ${before} días anteriores` })}.`,
    sleepLines: (before, minutes) =>
      `Cada punto es una noche, la línea de arriba es tu media ${plural(before, { one: 'del día anterior', other: `de los ${before} días anteriores` })}, y la línea de abajo queda ${minutes} ${plural(minutes, { one: 'minuto', other: 'minutos' })} por debajo de ella.`,
    notes: 'Notas',
    caption: (signal) => `${signal} por noche`,
  },
})
