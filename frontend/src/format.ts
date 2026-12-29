/**
 * How numbers and days are written on screen.
 *
 * Formatting only: the numbers themselves come from the backend, and nothing
 * here or anywhere else in the frontend computes one (decisions D1 and D2).
 *
 * Everything is written in the current language (`src/words`). The examples
 * below are the English. Portuguese and Spanish follow the browser's own
 * patterns for them, also where English joins two parts by hand: a weekday
 * and its day, and a range of days. Units are the same in every language.
 */

import { activityTypeWords } from './activityTypeWords'
import { wordsNow } from './words/catalog'
import { formatWords } from './words/formatWords'
import { decimalMark, inEachLanguage } from './words/intl'
import { currentLanguage } from './words/language'

const dayFormat = inEachLanguage(
  (locale) =>
    new Intl.DateTimeFormat(locale, {
      day: 'numeric',
      month: 'short',
      year: 'numeric',
      timeZone: 'UTC',
    }),
)

const oneDecimal = inEachLanguage(
  (locale) =>
    new Intl.NumberFormat(locale, {
      minimumFractionDigits: 1,
      maximumFractionDigits: 1,
      // No sign on a value that rounds to zero.
      signDisplay: 'negative',
    }),
)

const signedOneDecimal = inEachLanguage(
  (locale) =>
    new Intl.NumberFormat(locale, {
      minimumFractionDigits: 1,
      maximumFractionDigits: 1,
      signDisplay: 'exceptZero',
    }),
)

/** A real minus sign instead of the hyphen the formatter writes. */
const withMinus = (text: string) => text.replace('-', '\u2212')

/** Whether two parts are joined as English joins them, instead of by the language's own pattern. */
const inEnglish = () => currentLanguage() === 'en'

/** A number with the digits it has, ungrouped, and the language's decimal mark: 2, 2.5, 1200. */
export function formatAsItIs(value: number): string {
  return String(value).replace('.', decimalMark())
}

/** The moment a calendar day (YYYY-MM-DD) starts, in UTC, so it never shifts with the viewer's time zone. */
export function dayToDate(day: string): Date {
  return new Date(`${day}T00:00:00Z`)
}

/** "2026-11-30" as "30 Nov 2026". */
export function formatDay(day: string): string {
  return dayFormat().format(dayToDate(day))
}

/** A training number with one decimal: 43.2, \u22127.8. */
export function formatNumber(value: number): string {
  return withMinus(oneDecimal().format(value))
}

const upToOneDecimal = inEachLanguage(
  (locale) => new Intl.NumberFormat(locale, { maximumFractionDigits: 1 }),
)

/** A number with a decimal only where it has one: 63, 57.3. For what a watch measures. */
export function formatUpToOneDecimal(value: number): string {
  return withMinus(upToOneDecimal().format(value))
}

/** A change, with its direction: +2.1, \u22120.4, 0.0. */
export function formatChange(value: number): string {
  return withMinus(signedOneDecimal().format(value))
}

const whole = inEachLanguage(
  (locale) => new Intl.NumberFormat(locale, { maximumFractionDigits: 0 }),
)

/** A whole number: 600, 1,200. For a count of things, or a tick of an axis. */
export function formatWhole(value: number): string {
  return withMinus(whole().format(value))
}

const withDecimals = inEachLanguage((locale) => {
  const byDecimals = new Map<number, Intl.NumberFormat>()
  return (decimals: number) => {
    let format = byDecimals.get(decimals)
    if (!format) {
      format = new Intl.NumberFormat(locale, {
        minimumFractionDigits: decimals,
        maximumFractionDigits: decimals,
        signDisplay: 'negative',
      })
      byDecimals.set(decimals, format)
    }
    return format
  }
})

/**
 * A tick of a chart whose caller writes none: 1,000, 250.5, −0.5. `english`
 * is the tick as d3 writes it, which knows how many decimals the axis needs.
 * English keeps it as it is; the others write the same decimals with their own
 * marks.
 */
export function formatDefaultTick(value: number, english: string): string {
  if (inEnglish()) return english
  const decimals = english.split('.')[1]?.length ?? 0
  return withMinus(withDecimals()(decimals).format(value))
}

/** Power in whole watts: 262 W. */
export function formatWatts(watts: number): string {
  return `${whole().format(watts)} W`
}

/** A temperature in whole degrees Celsius: 24 °C, −5 °C. */
export function formatDegrees(celsius: number): string {
  return `${formatWhole(celsius)} °C`
}

/** Work the server gives in joules, in kilojoules to one decimal: 17.5 kJ. */
export function formatKilojoules(joules: number): string {
  return `${formatNumber(joules / 1000)} kJ`
}

/** A heart rate in whole beats per minute: 165 bpm. */
export function formatHeartRate(beatsPerMinute: number): string {
  return `${whole().format(beatsPerMinute)} bpm`
}

/** A length of time the way it is said: 45 s, 1 min 15 s, 20 min, 1 h 15 min, 3 h. */
export function formatDuration(seconds: number): string {
  if (seconds < 60) return `${formatAsItIs(seconds)} s`
  if (seconds < 3600) {
    const rest = seconds % 60
    const minutes = `${Math.floor(seconds / 60)} min`
    return rest === 0 ? minutes : `${minutes} ${formatAsItIs(rest)} s`
  }
  const rest = Math.floor((seconds % 3600) / 60)
  const hours = `${Math.floor(seconds / 3600)} h`
  return rest === 0 ? hours : `${hours} ${rest} min`
}

/**
 * A length of time to the second, whatever its length, each part only when
 * it is there: 0 s, 48 s, 20 min 36 s, 24 min, 1 h, 1 h 5 s, 1 h 2 min 5 s.
 * For seconds measured against a plan, where a minute rounded away would be
 * a minute claimed.
 */
export function formatDurationToTheSecond(seconds: number): string {
  if (seconds === 0) return '0 s'
  const parts = [
    [Math.floor(seconds / 3600), 'h'],
    [Math.floor((seconds % 3600) / 60), 'min'],
    [seconds % 60, 's'],
  ] as const
  return parts
    .filter(([count]) => count !== 0)
    .map(([count, unit]) => `${formatAsItIs(count)} ${unit}`)
    .join(' ')
}

/** A moment in a recording, counted from its start: 0:10:15, 1:02:05. */
export function formatClock(seconds: number): string {
  const passed = Math.floor(seconds)
  const twoDigits = (value: number) => String(value).padStart(2, '0')
  const minutes = twoDigits(Math.floor((passed % 3600) / 60))
  return `${Math.floor(passed / 3600)}:${minutes}:${twoDigits(passed % 60)}`
}

const signedWhole = inEachLanguage(
  (locale) =>
    new Intl.NumberFormat(locale, {
      maximumFractionDigits: 0,
      signDisplay: 'exceptZero',
    }),
)

/**
 * Two whole numbers the server gives as a range, low end first, with their
 * unit once: 240\u2013265 W, 112\u2013133 bpm, 96\u2013106%. Both ends the same: 250 W.
 * `unit` carries its own space where it takes one; a percent sign takes the
 * space the language gives it.
 */
export function formatRange(low: number, high: number, unit: string): string {
  const written = unit === '%' ? percentSign() : unit
  return low === high
    ? `${whole().format(low)}${written}`
    : `${whole().format(low)}–${whole().format(high)}${written}`
}

/** A difference in whole watts, with its direction: +3 W, \u22122 W, 0 W. */
export function formatWattsChange(watts: number): string {
  return `${withMinus(signedWhole().format(watts))} W`
}

/** A difference in whole beats per minute, with its direction: +5 bpm, −2 bpm, 0 bpm. */
export function formatHeartRateChange(beatsPerMinute: number): string {
  return `${withMinus(signedWhole().format(beatsPerMinute))} bpm`
}

const percent = inEachLanguage(
  (locale) =>
    new Intl.NumberFormat(locale, {
      style: 'percent',
      maximumFractionDigits: 1,
    }),
)

/** A share as a percentage: 0.95 as 95%. */
export function formatShare(share: number): string {
  return percent().format(share)
}

// Spanish puts a space, a part of its own, between the number and the sign.
const ofTheSign = (part: Intl.NumberFormatPart) =>
  part.type === 'percentSign' || part.type === 'literal'

/** The percent sign, with the space the language puts before it. */
const percentSign = () =>
  percent()
    .formatToParts(1)
    .filter(ofTheSign)
    .map((part) => part.value)
    .join('')

/**
 * A whole number of percent as the server gives it or takes it: 35 as 35%,
 * −3 as −3%, with the sign as `formatShare` writes it in the same language.
 */
export function formatPercent(percentage: number): string {
  return `${withMinus(whole().format(percentage))}${percentSign()}`
}

/** A percentage the server gives to one decimal, always with it: 3.2 as 3.2%, 2 as 2.0%. */
export function formatPercentToTenth(percentage: number): string {
  return `${formatNumber(percentage)}${percentSign()}`
}

/** A share as a percentage without its sign: 0.97 as 97. */
const percentNumber = (share: number) =>
  percent()
    .formatToParts(share)
    .filter((part) => !ofTheSign(part))
    .map((part) => part.value)
    .join('')

/**
 * Two shares the server gives as a range, the smaller first, as percentages
 * with the sign once: 0.97 and 1.02 as 97–102%. Both ends the same: 92%.
 */
export function formatShareRange(low: number, high: number): string {
  return low === high
    ? formatShare(low)
    : `${percentNumber(low)}–${formatShare(high)}`
}

const signedSeconds = inEachLanguage(
  (locale) =>
    new Intl.NumberFormat(locale, {
      maximumFractionDigits: 1,
      signDisplay: 'exceptZero',
    }),
)

/**
 * Two numbers of seconds the server gives as a range, the smaller first, each
 * with its direction and the unit once: +2 to +6 s, −3 to +1.5 s. Both ends
 * the same: +4 s.
 */
export function formatSecondsChangeRange(low: number, high: number): string {
  const signed = (seconds: number) => withMinus(signedSeconds().format(seconds))
  return low === high
    ? `${signed(low)} s`
    : `${signed(low)} ${wordsNow(formatWords).to} ${signed(high)} s`
}

const signedPercent = inEachLanguage(
  (locale) =>
    new Intl.NumberFormat(locale, {
      style: 'percent',
      maximumFractionDigits: 1,
      signDisplay: 'exceptZero',
    }),
)

/** A share with its direction: 0.048 as +4.8%, −0.016 as −1.6%, 0 as 0%. */
export function formatShareChange(share: number): string {
  return withMinus(signedPercent().format(share))
}

const dateTimeFormat = inEachLanguage(
  (locale) =>
    new Intl.DateTimeFormat(locale, {
      day: 'numeric',
      month: 'short',
      year: 'numeric',
      hour: '2-digit',
      minute: '2-digit',
      hourCycle: 'h23',
    }),
)

/** An instant, in the viewer's own time zone: 30 Nov 2026, 19:55. */
export function formatDateTime(instant: string): string {
  return dateTimeFormat().format(new Date(instant))
}

/** A number of things, with the word in its right form: 1 day, 2 days. */
export function countOf(count: number, one: string, many: string): string {
  return `${count} ${count === 1 ? one : many}`
}

const weekdayShort = inEachLanguage(
  (locale) =>
    new Intl.DateTimeFormat(locale, {
      weekday: 'short',
      timeZone: 'UTC',
    }),
)

const weekdayLong = inEachLanguage(
  (locale) =>
    new Intl.DateTimeFormat(locale, {
      weekday: 'long',
      timeZone: 'UTC',
    }),
)

const dayLong = inEachLanguage(
  (locale) =>
    new Intl.DateTimeFormat(locale, {
      day: 'numeric',
      month: 'long',
      year: 'numeric',
      timeZone: 'UTC',
    }),
)

const dayAndMonth = inEachLanguage(
  (locale) =>
    new Intl.DateTimeFormat(locale, {
      day: 'numeric',
      month: 'short',
      timeZone: 'UTC',
    }),
)

// A weekday with its day in one pattern, for the languages that have their own.
const weekdayAndDayLong = inEachLanguage(
  (locale) =>
    new Intl.DateTimeFormat(locale, {
      weekday: 'long',
      day: 'numeric',
      month: 'long',
      year: 'numeric',
      timeZone: 'UTC',
    }),
)

const weekdayLongAndDay = inEachLanguage(
  (locale) =>
    new Intl.DateTimeFormat(locale, {
      weekday: 'long',
      day: 'numeric',
      month: 'short',
      timeZone: 'UTC',
    }),
)

const weekdayShortAndDay = inEachLanguage(
  (locale) =>
    new Intl.DateTimeFormat(locale, {
      weekday: 'short',
      day: 'numeric',
      month: 'short',
      timeZone: 'UTC',
    }),
)

const weekdayShortAndDayInFull = inEachLanguage(
  (locale) =>
    new Intl.DateTimeFormat(locale, {
      weekday: 'short',
      day: 'numeric',
      month: 'short',
      year: 'numeric',
      timeZone: 'UTC',
    }),
)

const monthFormat = inEachLanguage(
  (locale) =>
    new Intl.DateTimeFormat(locale, {
      month: 'long',
      year: 'numeric',
      timeZone: 'UTC',
    }),
)

/** The weekday of "2026-11-23", short: Mon. */
export function formatWeekday(day: string): string {
  return weekdayShort().format(dayToDate(day))
}

/** The weekday of "2026-11-23" in full: Monday. */
export function formatWeekdayInFull(day: string): string {
  return weekdayLong().format(dayToDate(day))
}

/**
 * The weekday of "2026-11-23" as it is said inside a phrase: Monday, and in
 * Portuguese "segunda", without the "-feira" of the full name.
 */
export function formatWeekdayAsSaid(day: string): string {
  return formatWeekdayInFull(day).replace(/-feira$/, '')
}

/** "2026-11-23" in full: Monday 23 November 2026. */
export function formatDayInFull(day: string): string {
  const date = dayToDate(day)
  if (!inEnglish()) return weekdayAndDayLong().format(date)
  return `${weekdayLong().format(date)} ${dayLong().format(date)}`
}

/** "2026-11-23" with its weekday in full and no year: Monday 23 Nov. */
export function formatWeekdayAndDay(day: string): string {
  const date = dayToDate(day)
  if (!inEnglish()) return weekdayLongAndDay().format(date)
  return `${weekdayLong().format(date)} ${dayAndMonth().format(date)}`
}

/** "2026-11-23" as it heads a day in a list: Mon 23 Nov. */
export function formatDayOfWeek(day: string): string {
  const date = dayToDate(day)
  if (!inEnglish()) return weekdayShortAndDay().format(date)
  return `${weekdayShort().format(date)} ${dayAndMonth().format(date)}`
}

/** "2026-11-24" with its weekday, short, and its year: Tue 24 Nov 2026. */
export function formatWeekdayAndDate(day: string): string {
  const date = dayToDate(day)
  if (!inEnglish()) return weekdayShortAndDayInFull().format(date)
  return `${weekdayShort().format(date)} ${dayFormat().format(date)}`
}

/** The day of the month alone: 23. */
export function formatDayNumber(day: string): string {
  return String(Number(day.slice(8, 10)))
}

/** The month a day is in: November 2026. */
export function formatMonth(day: string): string {
  return monthFormat().format(dayToDate(day))
}

/**
 * The days from one to another, saying no more than is needed:
 * 23 – 29 Nov 2026, 30 Nov – 6 Dec 2026, 28 Dec 2026 – 3 Jan 2027.
 */
export function formatDays(first: string, last: string): string {
  if (!inEnglish()) {
    return dayFormat().formatRange(dayToDate(first), dayToDate(last))
  }
  const sameYear = first.slice(0, 4) === last.slice(0, 4)
  const sameMonth = sameYear && first.slice(5, 7) === last.slice(5, 7)
  const from = sameMonth
    ? formatDayNumber(first)
    : sameYear
      ? dayAndMonth().format(dayToDate(first))
      : formatDay(first)
  return `${from} – ${formatDay(last)}`
}

const dayOfInstant = inEachLanguage(
  (locale) =>
    new Intl.DateTimeFormat(locale, {
      day: 'numeric',
      month: 'short',
      year: 'numeric',
    }),
)

/**
 * The day an instant fell on, in the viewer's zone, as a day is written:
 * "2026-11-10T21:14:00Z" as 10 Nov 2026 where the viewer is.
 */
export function formatDayOfInstant(instant: string): string {
  return dayOfInstant().format(new Date(instant))
}

// For each language, a format for each time zone asked for.
const timesOfDay = inEachLanguage((locale) => ({
  locale,
  byZone: new Map<string, Intl.DateTimeFormat>(),
}))

/** The time of day of an instant in a time zone: 07:30. */
export function formatTimeOfDay(instant: string, timeZone: string): string {
  const { locale, byZone } = timesOfDay()
  let format = byZone.get(timeZone)
  if (!format) {
    format = new Intl.DateTimeFormat(locale, {
      hour: '2-digit',
      minute: '2-digit',
      hourCycle: 'h23',
      timeZone,
    })
    byZone.set(timeZone, format)
  }
  return format.format(new Date(instant))
}

/** A total of time in hours and whole minutes: 3 h 5 min, 45 min, 0 min. */
export function formatHours(seconds: number): string {
  const minutes = Math.floor(seconds / 60)
  const rest = `${minutes % 60} min`
  return minutes < 60 ? rest : `${Math.floor(minutes / 60)} h ${rest}`
}

const kilometres = inEachLanguage(
  (locale) =>
    new Intl.NumberFormat(locale, {
      minimumFractionDigits: 1,
      maximumFractionDigits: 1,
    }),
)

/** A distance as its sport measures it: a swim in metres, the rest in kilometres. */
export function formatDistance(metres: number, sport: string): string {
  return sport === 'swim'
    ? `${whole().format(metres)} m`
    : `${kilometres().format(metres / 1000)} km`
}

/**
 * A distance in whole metres, whatever its sport: 920 m, 7,400 m. For a
 * best effort of a run, where a tenth of a kilometre would make two apart
 * look the same.
 */
export function formatMetres(metres: number): string {
  return `${whole().format(metres)} m`
}

/** The length of a stretch of road: 850 m, and from a kilometre up 2.1 km. */
export function formatRoadLength(metres: number): string {
  return metres < 1000 ? formatMetres(metres) : formatDistance(metres, 'bike')
}

const upToTwoDecimals = inEachLanguage(
  (locale) => new Intl.NumberFormat(locale, { maximumFractionDigits: 2 }),
)

/**
 * A distance along the bottom of a chart, with no digit it does not need:
 * 500 m, 1.5 km, 20 km. Beside distances in kilometres, all in kilometres: 0 km.
 */
export function formatDistanceTick(
  metres: number,
  inKilometres = metres >= 1000,
): string {
  return inKilometres
    ? `${upToTwoDecimals().format(metres / 1000)} km`
    : formatMetres(metres)
}

/** Whole metres climbed in an hour: 934 m/h, 1,050 m/h. */
export function formatClimbRate(metresPerHour: number): string {
  return `${whole().format(metresPerHour)} m/h`
}

const kilometresAsSent = inEachLanguage(
  (locale) =>
    new Intl.NumberFormat(locale, {
      maximumFractionDigits: 3,
    }),
)

/** A distance the server gives in kilometres, to the metre it keeps: 120.5 km, 42.195 km. */
export function formatKilometres(km: number): string {
  return `${kilometresAsSent().format(km)} km`
}

/**
 * Intervals.icu's name for a kind of activity, in words: VirtualRide as
 * Virtual ride. A kind `activityTypeWords` does not hold is said in English,
 * from its code, in every language.
 */
export function formatActivityType(type: string): string {
  const known = wordsNow(activityTypeWords)
  if (Object.hasOwn(known, type)) return known[type as keyof typeof known]
  const words = type.replace(/([a-z0-9])([A-Z])/g, '$1 $2').toLowerCase()
  return words.charAt(0).toUpperCase() + words.slice(1)
}

const factor = inEachLanguage(
  (locale) =>
    new Intl.NumberFormat(locale, {
      minimumFractionDigits: 2,
      maximumFractionDigits: 3,
    }),
)

/** A factor the server gives, such as a run's grade factor: 1.04, 0.985, 1.00. */
export function formatFactor(value: number): string {
  return factor().format(value)
}

const hoursAsSent = inEachLanguage(
  (locale) =>
    new Intl.NumberFormat(locale, {
      maximumFractionDigits: 2,
    }),
)

/** A number of hours as the server gives it, with its word: 1 hour, 7.5 hours, 40 hours. */
export function formatHoursAsSent(hours: number): string {
  return `${hoursAsSent().format(hours)} ${wordsNow(formatWords).hours(hours)}`
}

/**
 * A pace the server gives in seconds, written as the athlete writes one:
 * 245 as 4:05, 100.5 as 1:40.5, 600 as 10:00, 50 as 0:50, and in Portuguese
 * and Spanish 100.5 as 1:40,5. For the screen alone: a request takes
 * `formatPaceForRequest`. The unit, per kilometre or per 100 m, is the
 * caller's to add.
 *
 * Formatting only: the seconds are split into minutes and seconds to be
 * shown, and nothing reads a pace from text here (decisions D1 and D2). A
 * pace finer than a half second, as the threshold pace Intervals.icu records
 * as a speed, is written to the nearest half second: 95.24 as 1:35.
 */
export function formatPace(seconds: number): string {
  return paceWith(decimalMark(), seconds)
}

/**
 * The same pace as a request holds it, with a point in every language: the
 * shape of the server's own (`write_pace` in the backend's pace.py), which
 * reads no comma. A field is filled from it by `asTyped` (`words/typed.ts`),
 * and what stands in the field is sent by `asSent`.
 */
export function formatPaceForRequest(seconds: number): string {
  return paceWith('.', seconds)
}

function paceWith(mark: string, seconds: number): string {
  const halves = Math.round(seconds * 2)
  const minutes = Math.floor(halves / 120)
  const rest = halves - minutes * 120
  const written = `${minutes}:${String(Math.floor(rest / 2)).padStart(2, '0')}`
  return rest % 2 === 0 ? written : `${written}${mark}5`
}
