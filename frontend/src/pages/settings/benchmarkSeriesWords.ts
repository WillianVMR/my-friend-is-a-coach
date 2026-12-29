import { formatDay } from '../../format'
import { catalog } from '../../words/catalog'

/**
 * The words of the benchmark ride's series, at the end of Settings' Thresholds.
 * Watts come already written and a day as the server sends it. What there is
 * to know of a series, and why one cannot start, are the server's sentences.
 */
export const benchmarkSeriesWords = catalog({
  en: {
    heading: 'Benchmark series',
    explained:
      'A series is the same benchmark ride every few weeks, always at the same watts, so your heart rate at that power can be compared over months.',
    none: 'No benchmark series is running.',
    running: (day: string, steady: string, ftp: string) =>
      `Running since ${formatDay(day)}, at ${steady}, from an FTP of ${ftp}.`,
    /** Where a ride of the open series is added: the screen's name and the button's. */
    addItsRide: (planning: string, addSession: string) =>
      `Add its ride to a week on ${planning}, with “${addSession}”.`,
    start: 'Start a series',
    startNew: 'Start a new series',
    end: 'End the series',
    /** Announced once the server has answered a start and an end. */
    started: 'The series is running.',
    ended: 'The series has ended.',
    earlier: 'Earlier series',
    before: (first: string, last: string, steady: string, ftp: string) =>
      `${formatDay(first)} to ${formatDay(last)}, at ${steady}, from an FTP of ${ftp}`,
  },
  pt: {
    heading: 'Série de referência',
    explained:
      'Uma série é o mesmo pedal de referência a cada poucas semanas, sempre com os mesmos watts, para que sua frequência cardíaca nessa potência possa ser comparada ao longo dos meses.',
    none: 'Nenhuma série de referência em andamento.',
    running: (day, steady, ftp) =>
      `Em andamento desde ${formatDay(day)}, a ${steady}, a partir de um FTP de ${ftp}.`,
    addItsRide: (planning, addSession) =>
      `Adicione o pedal da série a uma semana em ${planning}, com “${addSession}”.`,
    start: 'Iniciar uma série',
    startNew: 'Iniciar uma nova série',
    end: 'Encerrar a série',
    started: 'A série está em andamento.',
    ended: 'A série foi encerrada.',
    earlier: 'Séries anteriores',
    before: (first, last, steady, ftp) =>
      `${formatDay(first)} a ${formatDay(last)}, a ${steady}, a partir de um FTP de ${ftp}`,
  },
  es: {
    heading: 'Serie de referencia',
    explained:
      'Una serie es la misma sesión de referencia en bici cada pocas semanas, siempre a los mismos vatios, para poder comparar tu frecuencia cardíaca a esa potencia a lo largo de los meses.',
    none: 'No hay ninguna serie de referencia en curso.',
    running: (day, steady, ftp) =>
      `En curso desde el ${formatDay(day)}, a ${steady}, a partir de un FTP de ${ftp}.`,
    addItsRide: (planning, addSession) =>
      `Añade la sesión de la serie a una semana en ${planning}, con “${addSession}”.`,
    start: 'Empezar una serie',
    startNew: 'Empezar una serie nueva',
    end: 'Terminar la serie',
    started: 'La serie está en curso.',
    ended: 'La serie ha terminado.',
    earlier: 'Series anteriores',
    before: (first, last, steady, ftp) =>
      `Del ${formatDay(first)} al ${formatDay(last)}, a ${steady}, a partir de un FTP de ${ftp}`,
  },
})
