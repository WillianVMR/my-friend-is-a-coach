import { catalog } from '../../words/catalog'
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
    /** A mark of a planned session done on the day before or after. */
    doneOn: (weekday: string) => `Done on ${weekday}`,
    /** A mark of an activity whose session was for the day before or after. */
    plannedFor: (weekday: string) => `Planned for ${weekday}`,
    /** The planned session an activity carried out, by its title. */
    plannedAs: (title: string) => `Planned as ${title}`,
    flagged: 'Part of the recording is flagged',
    copy: 'Copy, not counted',
  },
  pt: {
    event: 'Prova',
    planned: (phrase) => <span className={styles.plannedWord}>{phrase}</span>,
    brickLeg: (leg, legs) => `Brick ${leg} de ${legs}`,
    doneOn: (weekday) => `Feito em ${weekday}`,
    plannedFor: (weekday) => `Planejado para ${weekday}`,
    plannedAs: (title) => `Planejado como ${title}`,
    flagged: 'Parte do registro está sinalizada',
    copy: 'Cópia, não conta',
  },
  es: {
    event: 'Prueba',
    planned: (phrase) => <span className={styles.plannedWord}>{phrase}</span>,
    brickLeg: (leg, legs) => `Brick ${leg} de ${legs}`,
    doneOn: (weekday) => `Hecha el ${weekday}`,
    plannedFor: (weekday) => `Planificada para el ${weekday}`,
    plannedAs: (title) => `Planificada como ${title}`,
    flagged: 'Parte del registro está señalada',
    copy: 'Copia, no cuenta',
  },
})
