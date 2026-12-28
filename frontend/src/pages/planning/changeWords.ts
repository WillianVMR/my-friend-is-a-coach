import { catalog } from '../../words/catalog'

/**
 * The words that the parts of a week's changes share: the editor, the preview
 * of a change, the history, and Adapt the rest of this week. The editor's own
 * are in `editorWords.ts`.
 */
export const changeWords = catalog({
  en: {
    /** On the button pressed, while its preview is asked for. */
    previewing: 'Previewing…',
    /** The button that closes what a button of the week opened. */
    close: 'Close',
    /** The two sides of a change: over its sessions, figures, thresholds and zones. */
    now: 'Now',
    after: 'After',
  },
  pt: {
    previewing: 'Pré-visualizando…',
    close: 'Fechar',
    now: 'Agora',
    after: 'Depois',
  },
  es: {
    previewing: 'Previsualizando…',
    close: 'Cerrar',
    now: 'Ahora',
    after: 'Después',
  },
})
