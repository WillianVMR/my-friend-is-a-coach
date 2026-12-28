import { useWords } from '../../words/useLanguage'
import styles from './settings.module.css'
import { thresholdsSectionWords } from './thresholdsSectionWords'
import { thresholdOnButtonWords, type ThresholdKey } from './thresholdWords'

/** The words of a button that takes a value shown: "Use this", and for a screen reader as which threshold. */
export function UseThis({ which }: { which: ThresholdKey }) {
  const words = useWords(thresholdsSectionWords)
  const onButton = useWords(thresholdOnButtonWords)
  return words.useThis(onButton[which], (text) => (
    <span className={styles.unseen}>{text}</span>
  ))
}
