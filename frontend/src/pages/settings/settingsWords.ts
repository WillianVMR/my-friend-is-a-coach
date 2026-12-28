import { catalog } from '../../words/catalog'
import { editorWords } from '../planning/editorWords'
import { previewWords } from '../planning/previewWords'

/**
 * The words that several sections of Settings share. A section's own are in a
 * file of its own; the names of the sections are `sectionWords`'. "Cancel" and
 * "Change" are Planning's, so that a button reads the same on both screens.
 */
export const settingsWords = catalog({
  en: {
    save: 'Save',
    /** What a section announces once the server has stored what its form held. */
    saved: 'Saved.',
    cancel: previewWords.en.cancel,
    /** The button that opens a form, where no name follows it. */
    change: editorWords.en.change,
  },
  pt: {
    save: 'Salvar',
    saved: 'Salvo.',
    cancel: previewWords.pt.cancel,
    change: editorWords.pt.change,
  },
  es: {
    save: 'Guardar',
    saved: 'Guardado.',
    cancel: previewWords.es.cancel,
    change: editorWords.es.change,
  },
})
