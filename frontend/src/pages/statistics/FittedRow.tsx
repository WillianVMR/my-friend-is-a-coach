import { useWords } from '../../words/useLanguage'
import { FIT_COLOR } from './fittedCurve'
import { fittedCurveWords } from './fittedCurveWords'
import styles from './statistics.module.css'

/**
 * The fitted curve's row under the three periods of a readout: its key and
 * its value, already written; null at a length of time it does not reach.
 */
export function FittedRow({ value }: { value: string | null }) {
  const words = useWords(fittedCurveWords)
  return (
    <tr role="row">
      <th role="rowheader" scope="row">
        <span
          className={styles.dots}
          style={{ color: FIT_COLOR }}
          aria-hidden="true"
        />
        {words.fitted}
      </th>
      {value === null ? (
        // Over both columns, so that it widens neither.
        <td role="cell" colSpan={2}>
          {words.outside}
        </td>
      ) : (
        <>
          <td role="cell">{value}</td>
          <td role="cell" />
        </>
      )}
    </tr>
  )
}
