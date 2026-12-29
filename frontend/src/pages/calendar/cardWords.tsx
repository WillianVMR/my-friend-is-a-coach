import { formatWeekday, formatWeekdayAsSaid } from '../../format'
import { catalog } from '../../words/catalog'
import { onItsWeekday } from '../../words/portuguese'
import styles from './calendar.module.css'

/** The cards of a day, in the month and in the week: an event, a planned session, an activity. */
export const cardWords = catalog({
  en: {
    event: 'Event',
    /**
     * The phrase of `plannedSportWords` on a card. English sets its two words
     * apart; the others keep one phrase, which may take two lines.
     */
    planned: (phrase: string) => {
      const [planned, sport] = phrase.split(' ')
      return (
        <>
          <span className={styles.plannedWord}>{planned}</span>
          <span className={styles.plannedSport}>{sport}</span>
        </>
      )
    },
    brickLeg: (leg: number, legs: number) => `Brick ${leg} of ${legs}`,
    /**
     * A mark of a planned session done on the day before or after. It is given
     * the day, "2026-11-24", as each language says a weekday its own way.
     */
    doneOn: (day: string) => `Done on ${formatWeekday(day)}`,
    /** A mark of an activity whose session was for the day before or after, given that day. */
    plannedFor: (day: string) => `Planned for ${formatWeekday(day)}`,
    /** The planned session an activity carried out, by its title. */
    plannedAs: (title: string) => `Planned as ${title}`,
    flagged: 'Part of the recording is flagged',
    copy: 'Copy, not counted',
    /** The link to a check-in not given yet; the short one is for the month's narrow cell. */
    howDidItGo: 'How did it go?',
    howDidItGoShort: 'Rate it',
  },
  pt: {
    event: 'Prova',
    planned: (phrase) => <span className={styles.plannedWord}>{phrase}</span>,
    brickLeg: (leg, legs) => `Brick ${leg} de ${legs}`,
    doneOn: (day) => `Feito ${onItsWeekday(day)} ${formatWeekdayAsSaid(day)}`,
    plannedFor: (day) => `Planejado para ${formatWeekdayAsSaid(day)}`,
    plannedAs: (title) => `Planejado como ${title}`,
    flagged: 'Parte do registro está sinalizada',
    copy: 'Cópia, não conta',
    howDidItGo: 'Como foi?',
    howDidItGoShort: 'Como foi?',
  },
  es: {
    event: 'Prueba',
    planned: (phrase) => <span className={styles.plannedWord}>{phrase}</span>,
    brickLeg: (leg, legs) => `Brick ${leg} de ${legs}`,
    doneOn: (day) => `Hecha el ${formatWeekdayAsSaid(day)}`,
    plannedFor: (day) => `Planificada para el ${formatWeekdayAsSaid(day)}`,
    plannedAs: (title) => `Planificada como ${title}`,
    flagged: 'Parte del registro está señalada',
    copy: 'Copia, no cuenta',
    howDidItGo: '¿Cómo fue?',
    howDidItGoShort: '¿Cómo fue?',
  },
})
