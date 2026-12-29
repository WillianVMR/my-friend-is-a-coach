import { keepPreviousData } from '@tanstack/react-query'
import { ticks } from 'd3-array'
import { useId, useState } from 'react'
import {
  useCompliance,
  type Compliance,
  type ComplianceWeek,
  type SessionCounts,
} from '../../api/stats'
import { BarChart } from '../../charts/BarChart'
import { useShown } from '../../charts/useShown'
import { Choice } from '../../components/Choice'
import { Figures, type Figure } from '../../components/Figures'
import { Pending } from '../../components/Pending'
import { Problem } from '../../components/Problem'
import { formatDay, formatShare, formatWhole } from '../../format'
import { wordsNow } from '../../words/catalog'
import { useWords } from '../../words/useLanguage'
import { matchClassWords, unpairedWords } from '../calendar/matchingWords'
import { summaryWords } from '../calendar/summaryWords'
import { complianceWords } from './complianceWords'
import { markedLine } from './marked'
import styles from './statistics.module.css'
import { weeksWords } from './weeksWords'

/** The classes in the order they are stacked, from the baseline up. */
const STACK = [
  { of: 'done_as_planned', color: 'var(--series-3)' },
  { of: 'exceeded', color: 'var(--series-1)' },
  { of: 'partial', color: 'var(--series-2)' },
  { of: 'missed', color: 'var(--series-reference)' },
  { of: 'open', color: 'var(--line)' },
] as const

type SessionClass = (typeof STACK)[number]['of']

/** How many weeks are asked for. */
type Period = '12' | '26' | '52'
/** Which sessions are counted. */
type Which = 'sessions' | 'key'
/** What a bar stands for: a week, or four added up. */
type Bars = 'week' | 'fourWeeks'

/** Shown in the table for a share of no session judged. */
const NONE_JUDGED = '–'

/** Whole sessions only, however short the axis is. */
const wholeTicks = (end: number) => ticks(0, end, 5).filter(Number.isInteger)

/** How many of each week's planned sessions were done as planned (spec 4.3). */
export function ComplianceSection() {
  const words = useWords(complianceWords)
  const headingId = useId()
  const [period, setPeriod] = useState<Period>('12')
  // While another period is on its way, the weeks on screen stay.
  const compliance = useCompliance(Number(period), {
    placeholderData: keepPreviousData,
  })

  return (
    <section
      aria-labelledby={headingId}
      aria-busy={compliance.isPlaceholderData}
      className={styles.section}
    >
      <h2 id={headingId} className={styles.heading}>
        {words.heading}
      </h2>
      {compliance.isPending ? (
        <Pending />
      ) : compliance.isError ? (
        <Problem
          error={compliance.error}
          retrying={compliance.isFetching}
          onRetry={() => void compliance.refetch()}
        />
      ) : compliance.data.weeks.length === 0 ? (
        <p className={styles.empty}>{words.nothingYet}</p>
      ) : (
        <Weeks
          compliance={compliance.data}
          period={period}
          onPeriod={setPeriod}
          waiting={compliance.isPlaceholderData}
        />
      )}
    </section>
  )
}

function Weeks({
  compliance,
  period,
  onPeriod,
  waiting,
}: {
  compliance: Compliance
  period: Period
  onPeriod: (period: Period) => void
  waiting: boolean
}) {
  const words = useWords(complianceWords)
  const shared = useWords(weeksWords)
  const [which, setWhich] = useState<Which>('sessions')
  const [bars, setBars] = useState<Bars>('week')

  const { weeks } = compliance
  const shownWeek = useShown(weeks.length)
  const planned = weeks.some((week) => week.sessions !== null)

  return (
    <div className={waiting ? styles.waiting : undefined}>
      <div className={styles.controls}>
        {planned && (
          <Choice
            label={words.sessions}
            value={which}
            onChange={setWhich}
            options={[
              { value: 'sessions', label: words.all },
              { value: 'key', label: words.key },
            ]}
          />
        )}
        {/* Kept with no plan in the period too: another one may hold some. */}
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
        {planned && (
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
      {planned ? (
        <WeekBars
          weeks={weeks}
          which={which}
          bars={bars}
          shownWeek={shownWeek}
        />
      ) : (
        <p className={styles.empty}>{words.noPlanInPeriod}</p>
      )}
    </div>
  )
}

/** The week shown in words, the chart of every week, and the same as a table. */
function WeekBars({
  weeks,
  which,
  bars,
  shownWeek: { shown, canGoBack, choose, goHome },
}: {
  weeks: ComplianceWeek[]
  which: Which
  bars: Bars
  shownWeek: ReturnType<typeof useShown>
}) {
  const words = useWords(complianceWords)
  const shared = useWords(weeksWords)
  const { weekOf } = useWords(summaryWords)
  const [tableOpen, setTableOpen] = useState(false)
  const tableId = useId()

  const week = weeks[shown]!
  const counts = countsOf(week, which, bars)
  const marked = markedOf(week, bars)

  return (
    <>
      <div className={styles.readout}>
        <div className={styles.week}>
          <p>{counts === null ? words.noPlan : doneOf(counts)}</p>
          <Figures
            label={shared.weekShown}
            figures={[
              {
                name: shared.week,
                value: withUnderWay(week, formatDay(week.first_day)),
              },
              ...(counts === null ? [] : figuresOf(counts)),
            ]}
          />
          {counts !== null && (
            <p className={styles.soft}>
              {words.unplannedActivities(unplannedOf(week, bars))}
            </p>
          )}
          {marked !== null && <p className={styles.soft}>{marked}</p>}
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
        series={STACK.map(({ of, color }) => ({
          name: nameOf(of),
          color,
          values: weeks.map((one) => countsOf(one, which, bars)?.[of] ?? 0),
        }))}
        shown={shown}
        onChoose={choose}
        describe={(index) => {
          const one = weeks[index]!
          const name = withUnderWay(one, weekOf(formatDay(one.first_day)))
          return `${name}: ${inWords(one, which, bars)}`
        }}
        formatTick={formatWhole}
        tickValues={wholeTicks}
      />

      {bars === 'fourWeeks' && (
        <p className={styles.note}>{words.fourWeekSum}</p>
      )}
      <p className={styles.note}>{words.classes}</p>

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
        {tableOpen && <WeekTable weeks={weeks} which={which} bars={bars} />}
      </div>
    </>
  )
}

/** A week's name, marked when the server says it is the one under way. */
function withUnderWay(week: ComplianceWeek, name: string): string {
  return week.under_way ? wordsNow(weeksWords).underWay(name) : name
}

/** The server's counts of a week, or of its four; null when no plan generated any. */
function countsOf(
  week: ComplianceWeek,
  which: Which,
  bars: Bars,
): SessionCounts | null {
  return (bars === 'week' ? week : week.four_weeks)[which]
}

const unplannedOf = (week: ComplianceWeek, bars: Bars) =>
  (bars === 'week' ? week : week.four_weeks).unplanned

const markedOf = (week: ComplianceWeek, bars: Bars) =>
  markedLine((bars === 'week' ? week : week.four_weeks).marked)

/** A class by the name the Calendar gives it. */
function nameOf(one: SessionClass): string {
  if (one === 'open') return wordsNow(complianceWords).open
  if (one === 'missed') return wordsNow(unpairedWords).missed
  return wordsNow(matchClassWords)[one]
}

const figuresOf = (counts: SessionCounts): Figure[] =>
  STACK.map(({ of, color }) => ({
    name: nameOf(of),
    value: formatWhole(counts[of]),
    color,
  }))

/** Those done as planned of those judged, with the server's share. */
function doneOf({ done_as_planned, judged, share }: SessionCounts): string {
  const words = wordsNow(complianceWords)
  return share === null
    ? words.noneJudged
    : words.doneOfJudged(done_as_planned, judged, formatShare(share))
}

/** What one bar stands for, read out by a screen reader. */
function inWords(week: ComplianceWeek, which: Which, bars: Bars): string {
  const words = wordsNow(complianceWords)
  const counts = countsOf(week, which, bars)
  const marked = markedOf(week, bars)
  if (counts === null) {
    return marked === null ? words.noPlan : `${words.noPlan} ${marked}`
  }
  const said = [
    doneOf(counts),
    ...figuresOf(counts).map((figure) => `${figure.name} ${figure.value}`),
    words.unplannedActivities(unplannedOf(week, bars)),
  ].join(', ')
  return marked === null ? said : `${said}. ${marked}`
}

/** The weeks of the chart as a table, newest first. */
function WeekTable({
  weeks,
  which,
  bars,
}: {
  weeks: ComplianceWeek[]
  which: Which
  bars: Bars
}) {
  const words = useWords(complianceWords)
  const shared = useWords(weeksWords)
  const { unplanned } = useWords(unpairedWords)
  const columns = [
    words.planned,
    ...STACK.map(({ of }) => nameOf(of)),
    words.share,
    unplanned,
  ]
  return (
    <table className={styles.table}>
      <caption>{which === 'key' ? words.keyCaption : words.caption}</caption>
      <thead>
        <tr>
          <th scope="col">{shared.week}</th>
          {columns.map((name) => (
            <th key={name} scope="col">
              {name}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {weeks.toReversed().map((week) => {
          const counts = countsOf(week, which, bars)
          return (
            <tr key={week.first_day}>
              <th scope="row">
                {withUnderWay(week, formatDay(week.first_day))}
              </th>
              {counts === null ? (
                <td colSpan={columns.length} className={styles.name}>
                  {words.noPlan}
                </td>
              ) : (
                <>
                  <td>{formatWhole(counts.planned)}</td>
                  {STACK.map(({ of }) => (
                    <td key={of}>{formatWhole(counts[of])}</td>
                  ))}
                  <td>
                    {counts.share === null
                      ? NONE_JUDGED
                      : formatShare(counts.share)}
                  </td>
                  <td>{formatWhole(unplannedOf(week, bars))}</td>
                </>
              )}
            </tr>
          )
        })}
      </tbody>
    </table>
  )
}
