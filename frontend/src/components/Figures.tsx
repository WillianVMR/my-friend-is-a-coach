import styles from './Figures.module.css'

export interface Figure {
  name: string
  value: string
  /** The color of this figure's line in the chart beside it, if it has one. */
  color?: string
  /** What the chart draws it as, when that is not a line: dots alone, or a shaded range. */
  mark?: 'dot' | 'range'
}

/**
 * A few named numbers in a row.
 *
 * Next to a chart this is both its key and its readout: each name carries a
 * stroke in the color of its line, or the mark it is drawn as, and the values are those of the day the
 * chart shows. The text stays in the ink color; only the mark is colored.
 */
export function Figures({
  label,
  figures,
}: {
  label: string
  figures: Figure[]
}) {
  return (
    <div role="group" aria-label={label}>
      <dl className={styles.figures}>
        {figures.map((figure) => (
          <div key={figure.name} className={styles.figure}>
            <dt>
              {figure.color && (
                <span
                  className={styles[figure.mark ?? 'key']}
                  style={{ background: figure.color }}
                  aria-hidden="true"
                />
              )}
              {figure.name}
            </dt>
            <dd>{figure.value}</dd>
          </div>
        ))}
      </dl>
    </div>
  )
}
