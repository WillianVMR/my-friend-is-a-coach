import { keepPreviousData } from '@tanstack/react-query'
import { useId, useState } from 'react'
import {
  useDistribution,
  type Distribution,
  type DistributionScope,
  type DistributionScopeName,
  type DistributionShares,
  type DistributionWeek,
  type ZoneBoundaries,
  type ZonedSport,
} from '../../api/stats'
import { BarChart } from '../../charts/BarChart'
import { useShown } from '../../charts/useShown'
import { Choice } from '../../components/Choice'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import {
  formatDay,
  formatDuration,
  formatHours,
  formatShare,
  formatShareRange,
} from '../../format'
import { wordsNow } from '../../words/catalog'
import { listOf } from '../../words/intl'
import { useWords } from '../../words/useLanguage'
import { zoneWords } from '../calendar/intensityWords'
import { summaryWords } from '../calendar/summaryWords'
import {
  countedByWords,
  distributionWords,
  leftOutWords,
} from './distributionWords'
import { markedLine } from './marked'
import styles from './statistics.module.css'
import { volumeWords } from './volumeWords'
import { weeksWords } from './weeksWords'

/** The zones in the order they are stacked, from the baseline up. */
const ZONES = [
  { zone: 'low', color: 'var(--zone-low)' },
  { zone: 'moderate', color: 'var(--zone-moderate)' },
  { zone: 'high', color: 'var(--zone-high)' },
] as const

/** How many weeks are asked for. */
type Period = '12' | '26' | '52'
/** Which of the two ways of counting is shown. */
type View = 'power_pace' | 'heart_rate'
/** What a bar stands for: a week, or four added up. */
type Bars = 'week' | 'fourWeeks'

/** What the controls choose of each week. */
interface Chosen {
  view: View
  scope: DistributionScopeName
  bars: Bars
}

/** Shown in the table where there is no share. */
const NO_SHARE = '–'

const quarters = () => [0, 0.25, 0.5, 0.75, 1]

/** The time of each week in the three zones, beside the plan and its aim (spec 4.3). */
export function IntensitySection() {
  const words = useWords(distributionWords)
  const { nothingYet } = useWords(volumeWords)
  const headingId = useId()
  const [period, setPeriod] = useState<Period>('12')
  // While another period is on its way, the weeks on screen stay.
  const distribution = useDistribution(Number(period), {
    placeholderData: keepPreviousData,
  })

  return (
    <section
      aria-labelledby={headingId}
      aria-busy={distribution.isPlaceholderData}
      className={styles.section}
    >
      <h2 id={headingId} className={styles.heading}>
        {words.heading}
      </h2>
      {distribution.isPending ? (
        <Pending />
      ) : distribution.isError ? (
        <Problem
          error={distribution.error}
          retrying={distribution.isFetching}
          onRetry={() => void distribution.refetch()}
        />
      ) : distribution.data.weeks.length === 0 ? (
        <p className={styles.empty}>{nothingYet}</p>
      ) : (
        <Weeks
          distribution={distribution.data}
          period={period}
          onPeriod={setPeriod}
          waiting={distribution.isPlaceholderData}
        />
      )}
    </section>
  )
}

function Weeks({
  distribution,
  period,
  onPeriod,
  waiting,
}: {
  distribution: Distribution
  period: Period
  onPeriod: (period: Period) => void
  waiting: boolean
}) {
  const words = useWords(distributionWords)
  const shared = useWords(weeksWords)
  const sportNames = useWords(volumeWords)
  const [view, setView] = useState<View>('power_pace')
  const [sport, setSport] = useState<DistributionScopeName>('all')
  const [bars, setBars] = useState<Bars>('week')

  const { sports, weeks } = distribution
  const shownWeek = useShown(weeks.length)
  const trained = sports.length > 0
  // A sport chosen in one period may be missing from another.
  const scope = sports.some((one) => one === sport) ? sport : 'all'

  return (
    <div className={waiting ? styles.waiting : undefined}>
      <div className={styles.controls}>
        {trained && (
          <Choice
            label={words.countedBy}
            value={view}
            onChange={setView}
            options={[
              { value: 'power_pace', label: words.powerAndPace },
              { value: 'heart_rate', label: words.heartRate },
            ]}
          />
        )}
        {sports.length > 1 && (
          <Choice
            label={words.sport}
            value={scope}
            onChange={setSport}
            options={[
              { value: 'all', label: words.allSports },
              ...sports.map((one) => ({ value: one, label: sportNames[one] })),
            ]}
          />
        )}
        {/* Kept with no activity in the period too: a longer one may hold some. */}
        <Choice
          label={shared.period}
          value={period}
          onChange={(value) => {
            onPeriod(value)
            shownWeek.goHome()
          }}
          options={[
            { value: '12', label: shared.weeks(12) },
            { value: '26', label: shared.weeks(26) },
            { value: '52', label: shared.years(1) },
          ]}
        />
        {trained && (
          <Choice
            label={shared.bars}
            value={bars}
            onChange={setBars}
            options={[
              { value: 'week', label: shared.eachWeek },
              { value: 'fourWeeks', label: shared.fourWeeks },
            ]}
          />
        )}
      </div>
      {trained ? (
        <WeekBars
          distribution={distribution}
          chosen={{ view, scope, bars }}
          shownWeek={shownWeek}
        />
      ) : (
        <p className={styles.empty}>{words.noSportInPeriod}</p>
      )}
    </div>
  )
}

/** The week shown in words, the chart of every week, and the same as a table. */
function WeekBars({
  distribution,
  chosen,
  shownWeek: { shown, canGoBack, choose, goHome },
}: {
  distribution: Distribution
  chosen: Chosen
  shownWeek: ReturnType<typeof useShown>
}) {
  const words = useWords(distributionWords)
  const shared = useWords(weeksWords)
  const zones = useWords(zoneWords)
  const [tableOpen, setTableOpen] = useState(false)
  const tableId = useId()

  const { weeks, sports, boundaries } = distribution
  const byHeartRate = chosen.view === 'heart_rate'
  const done = weeks.map((week) => doneOf(week, chosen))
  // Where the readout gives an aim, on a bar there is.
  const marks = weeks.map((week, index) =>
    done[index]!.shares === null ? [] : (aimOf(week, chosen)?.marks ?? []),
  )

  const week = weeks[shown]!
  const rows = rowsOf(week, chosen)
  const { shares, counted_seconds } = done[shown]!

  return (
    <>
      {done.every((one) => one.shares === null) && (
        <p className={styles.lede}>{words.nothingInPeriod}</p>
      )}
      <div className={styles.readout}>
        <div
          role="group"
          aria-label={shared.weekShown}
          className={styles.intensity}
        >
          <p>{shownBy(week, sports, chosen)}</p>
          {rows.length > 0 && (
            <table className={styles.sides}>
              <thead>
                <tr>
                  <td />
                  {ZONES.map(({ zone, color }) => (
                    <th key={zone} scope="col">
                      <span
                        className={styles.key}
                        style={{ background: color }}
                        aria-hidden="true"
                      />
                      {zones[zone]}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.name}>
                    <th scope="row">{row.name}</th>
                    {ZONES.map(({ zone }) => (
                      <td key={zone}>{row.of[zone]}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          {shares !== null && (
            <p className={styles.soft}>
              {words.timeCountedIs(formatHours(counted_seconds))}
            </p>
          )}
          {notesOf(week, chosen).map((note) => (
            <p key={note} className={styles.soft}>
              {note}
            </p>
          ))}
          {byHeartRate && (
            <p className={styles.soft}>{distribution.heart_rate_no_aim}</p>
          )}
        </div>
        {canGoBack && (
          <button type="button" className={styles.quiet} onClick={goHome}>
            {shared.backToThisWeek}
          </button>
        )}
      </div>

      <BarChart
        label={shared.weekShownInChart}
        weeks={weeks.map((one) => one.first_day)}
        series={ZONES.map(({ zone, color }) => ({
          name: zones[zone],
          color,
          values: done.map((one) => one.shares?.[zone] ?? 0),
        }))}
        shown={shown}
        onChoose={choose}
        describe={(index) => inWords(weeks[index]!, sports, chosen)}
        formatTick={formatShare}
        tickValues={quarters}
        highest={1}
        marks={marks}
        faint={done.map((one) => one.thin)}
      />

      {marks.some((one) => one.length > 0) && (
        <p className={styles.note}>{words.marks}</p>
      )}
      {chosen.bars === 'fourWeeks' && (
        <p className={styles.note}>{words.fourWeekSum}</p>
      )}
      <p className={styles.note}>{linesOf(boundaries, chosen.view)}</p>
      {!byHeartRate && <p className={styles.note}>{words.secondBySecond}</p>}

      <button
        type="button"
        className={styles.quiet}
        aria-expanded={tableOpen}
        aria-controls={tableId}
        onClick={() => setTableOpen(!tableOpen)}
      >
        {tableOpen ? shared.hideTable : shared.showTable}
      </button>
      <div id={tableId} className={styles.tableFrame}>
        {tableOpen && <WeekTable weeks={weeks} chosen={chosen} />}
      </div>
    </>
  )
}

/** The week alone, or with the three before it, as the server adds them up. */
const heldBy = (week: DistributionWeek, bars: Bars) =>
  bars === 'week' ? week : week.four_weeks

/** What the way of counting chosen gives of the sports chosen. Every scope is answered. */
const doneOf = (
  week: DistributionWeek,
  { view, scope, bars }: Chosen,
): DistributionScope =>
  heldBy(week, bars)[view].scopes.find((one) => one.scope === scope)!

/** Whether an aim, or why there is none, stands beside what was done. */
const besideAnAim = ({ view, scope }: Chosen) =>
  view === 'power_pace' && scope === 'all'

const aimOf = (week: DistributionWeek, chosen: Chosen) =>
  besideAnAim(chosen) ? heldBy(week, chosen.bars).aim : null

const plannedOf = (week: DistributionWeek, { view, scope, bars }: Chosen) =>
  view === 'power_pace'
    ? heldBy(week, bars).planned.find((one) => one.scope === scope)
    : undefined

/** A week's name, marked when the server says it is the one under way. */
function withUnderWay(week: DistributionWeek, name: string): string {
  return week.under_way ? wordsNow(weeksWords).underWay(name) : name
}

/** What a bar stands for and how it is counted, naming only the sports there are. */
function shownBy(
  week: DistributionWeek,
  sports: ZonedSport[],
  { view, scope, bars }: Chosen,
): string {
  const words = wordsNow(distributionWords)
  const name = withUnderWay(
    week,
    bars === 'week'
      ? wordsNow(summaryWords).weekOf(formatDay(week.first_day))
      : words.fourWeeksTo(formatDay(week.last_day)),
  )
  if (view === 'heart_rate') return words.shownByHeartRate(name)
  const ways = wordsNow(countedByWords)
  const named = scope === 'all' ? sports : [scope]
  return words.shownBy(name, listOf(named.map((sport) => ways[sport])))
}

/** A line of three numbers, one a zone, already written. */
interface Row {
  name: string
  of: Record<keyof DistributionShares, string>
}

const written = ({ low, moderate, high }: DistributionShares): Row['of'] => ({
  low: formatShare(low),
  moderate: formatShare(moderate),
  high: formatShare(high),
})

/** What was done, what was planned and the aim, each only where the server gives it. */
function rowsOf(week: DistributionWeek, chosen: Chosen): Row[] {
  const words = wordsNow(distributionWords)
  const { shares } = doneOf(week, chosen)
  const planned = plannedOf(week, chosen)
  const aim = aimOf(week, chosen)
  const rows: Row[] = []
  if (shares !== null) rows.push({ name: words.done, of: written(shares) })
  if (planned !== undefined) {
    rows.push({
      name: wordsNow(volumeWords).planned,
      of: written(planned.shares),
    })
  }
  if (aim !== null) {
    rows.push(
      {
        name: words.aim,
        of: ofZones(aim.zones, (one) => formatShare(one.target)),
      },
      {
        name: words.range,
        of: ofZones(aim.zones, (one) => formatShareRange(one.min, one.max)),
      },
    )
  }
  return rows
}

type AimZone = NonNullable<DistributionWeek['aim']>['zones'][number]

/** Each zone of an aim as text. The server gives all three. */
function ofZones(zones: AimZone[], write: (one: AimZone) => string): Row['of'] {
  const of = (zone: AimZone['zone']) =>
    write(zones.find((one) => one.zone === zone)!)
  return { low: of('low'), moderate: of('moderate'), high: of('high') }
}

/** What there is to say of a bar beside its numbers, a sentence each. */
function notesOf(week: DistributionWeek, chosen: Chosen): string[] {
  const words = wordsNow(distributionWords)
  const reasons = wordsNow(leftOutWords)
  const done = doneOf(week, chosen)
  const ofTheWeek = chosen.bars === 'week'
  const notes: string[] = []
  if (done.shares === null) {
    notes.push(ofTheWeek ? words.nothingThisWeek : words.nothingInFourWeeks)
  } else if (done.thin) {
    notes.push(words.thin)
  }
  if (done.left_out.length > 0) {
    notes.push(
      words.leftOut(
        listOf(
          done.left_out.map(({ reason, activities, seconds }) =>
            reasons[reason](activities, formatHours(seconds)),
          ),
        ),
      ),
    )
  }
  if (done.on_intervals > 0) {
    notes.push(words.onIntervals(done.on_intervals, done.activities))
  }
  const { no_aim } = heldBy(week, chosen.bars)
  if (besideAnAim(chosen) && no_aim !== null) notes.push(no_aim.sentence)
  // The server gives the other sports of a week, not of four.
  if (chosen.scope === 'all' && ofTheWeek && week.other.activities > 0) {
    notes.push(
      words.otherSports(week.other.activities, formatHours(week.other.seconds)),
    )
  }
  const held = heldBy(week, chosen.bars)
  const marked = markedLine(held.marked)
  if (marked !== null) notes.push(marked)
  // Of heat and altitude, which raise the heart rate alone: the server's words.
  if (chosen.view === 'heart_rate' && held.heart_rate_note !== null) {
    notes.push(held.heart_rate_note)
  }
  return notes
}

/** What one bar stands for, read out by a screen reader. */
function inWords(
  week: DistributionWeek,
  sports: ZonedSport[],
  chosen: Chosen,
): string {
  const zones = wordsNow(zoneWords)
  const { shares, counted_seconds } = doneOf(week, chosen)
  const time = wordsNow(distributionWords).timeCountedIs(
    formatHours(counted_seconds),
  )
  return [
    shownBy(week, sports, chosen),
    ...rowsOf(week, chosen).map(
      ({ name, of }) =>
        `${name}: ${ZONES.map(({ zone }) => `${zones[zone]} ${of[zone]}`).join(', ')}`,
    ),
    ...(shares === null ? [] : [time]),
    notesOf(week, chosen).join(' '),
  ]
    .filter((part) => part !== '')
    .join('. ')
}

/** Where the zones meet, from the server's own lines. */
function linesOf(boundaries: ZoneBoundaries, view: View): string {
  const words = wordsNow(distributionWords)
  return view === 'heart_rate'
    ? words.heartRateLines(
        formatShare(boundaries.lthr_low_under),
        formatShare(boundaries.lthr_moderate_under),
      )
    : words.powerAndPaceLines(
        {
          ftp: formatShare(boundaries.ftp_low_up_to),
          speed: formatShare(boundaries.pace_low_up_to),
          seconds: formatDuration(boundaries.css_low_above_seconds),
        },
        {
          ftp: formatShare(boundaries.ftp_moderate_up_to),
          speed: formatShare(boundaries.pace_moderate_up_to),
          seconds: formatDuration(boundaries.css_high_under_seconds),
        },
      )
}

/** The weeks of the chart as a table, newest first. */
function WeekTable({
  weeks,
  chosen,
}: {
  weeks: DistributionWeek[]
  chosen: Chosen
}) {
  const words = useWords(distributionWords)
  const shared = useWords(weeksWords)
  const zones = useWords(zoneWords)
  const { planned } = useWords(volumeWords)
  const groups = [
    words.done,
    ...(chosen.view === 'power_pace' ? [planned] : []),
    ...(besideAnAim(chosen) ? [words.aim, words.range] : []),
  ]
  return (
    <table className={styles.table}>
      <caption>{words.caption}</caption>
      <thead>
        <tr>
          <th scope="col" rowSpan={2}>
            {shared.week}
          </th>
          {groups.map((group) => (
            <th key={group} scope="colgroup" colSpan={ZONES.length}>
              {group}
            </th>
          ))}
          <th scope="col" rowSpan={2}>
            {words.timeCounted}
          </th>
          <th scope="col" rowSpan={2} className={styles.name}>
            {words.notes}
          </th>
        </tr>
        <tr>
          {groups.flatMap((group) =>
            ZONES.map(({ zone }) => (
              <th key={`${group} ${zone}`} scope="col">
                {zones[zone]}
              </th>
            )),
          )}
        </tr>
      </thead>
      <tbody>
        {weeks.toReversed().map((week) => {
          const rows = rowsOf(week, chosen)
          return (
            <tr key={week.first_day}>
              <th scope="row">
                {withUnderWay(week, formatDay(week.first_day))}
              </th>
              {groups.flatMap((group) => {
                const row = rows.find((one) => one.name === group)
                return ZONES.map(({ zone }) => (
                  <td key={`${group} ${zone}`}>{row?.of[zone] ?? NO_SHARE}</td>
                ))
              })}
              <td>{formatHours(doneOf(week, chosen).counted_seconds)}</td>
              <td className={`${styles.name} ${styles.notes}`}>
                {notesOf(week, chosen).join(' ')}
              </td>
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}
