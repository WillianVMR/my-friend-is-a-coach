import type { ReactNode } from 'react'
import { formatDay } from '../../format'
import { catalog } from '../../words/catalog'

/**
 * The words of the Generate block, beside the brief's (`briefWords.tsx`) and
 * the question before a week is replaced (`replaceWords.ts`). The section's
 * name is `sectionWords`'.
 */

/** The button that makes the week, by what it does now. */
export const generateButtonWords = catalog({
  en: {
    sending: 'Generating…',
    fromReport: 'Generate from the report',
    again: 'Generate again',
    first: 'Generate',
  },
  pt: {
    sending: 'Gerando…',
    fromReport: 'Gerar a partir do relatório',
    again: 'Gerar de novo',
    first: 'Gerar',
  },
  es: {
    sending: 'Generando…',
    fromReport: 'Generar a partir del informe',
    again: 'Generar de nuevo',
    first: 'Generar',
  },
})

export const generateWords = catalog({
  en: {
    /** Which week Generate makes, by its first and last day, "2026-12-07". */
    makes: (first: string, last: string) =>
      `Generate makes the week of ${formatDay(first)} to ${formatDay(last)}.`,
    /** The server's sentence that the methodology is not meant for the goal, and the link after it. */
    notMeantForGoal: (sentence: string, link: ReactNode) => (
      <>
        {sentence} {link}.
      </>
    ),
    /** That link; `settings` is the name of the screen. */
    changeGoal: (settings: string) => `Change the goal in ${settings}`,
    /** Before the list of what is missing, each in the server's sentence. */
    before: 'Before a week can be generated:',
    alreadyPlanned: 'That week is already planned.',
    /**
     * When the report written again at the press is a newer one. It takes the
     * button as it reads, for a language that names it.
     */
    reportChanged: (_button: string) =>
      'The report changed when it was written again. Read it above, then press Generate again.',
  },
  pt: {
    makes: (first, last) =>
      `“Gerar” cria a semana de ${formatDay(first)} a ${formatDay(last)}.`,
    notMeantForGoal: (sentence, link) => (
      <>
        {sentence} {link}.
      </>
    ),
    changeGoal: (settings) => `Altere o objetivo em ${settings}`,
    before: 'Antes de poder gerar uma semana:',
    alreadyPlanned: 'Essa semana já está planejada.',
    reportChanged: (button) =>
      `O relatório mudou quando foi escrito de novo. Leia-o acima e depois pressione outra vez “${button}”.`,
  },
  es: {
    makes: (first, last) =>
      `«Generar» crea la semana del ${formatDay(first)} al ${formatDay(last)}.`,
    notMeantForGoal: (sentence, link) => (
      <>
        {sentence} {link}.
      </>
    ),
    changeGoal: (settings) => `Modifica el objetivo en ${settings}`,
    before: 'Antes de poder generar una semana:',
    alreadyPlanned: 'Esa semana ya está planificada.',
    reportChanged: (button) =>
      `El informe cambió cuando se escribió de nuevo. Léelo arriba y después pulsa otra vez «${button}».`,
  },
})
