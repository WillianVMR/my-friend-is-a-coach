import { catalog } from '../../words/catalog'

/** What only the page of an uploaded activity says (spec 4.1 and 7.7). */
export const uploadWords = catalog({
  en: {
    fromAFile: 'From a file you uploaded',
    noLoad:
      "No load yet. An uploaded recording needs your own thresholds. A load from heart rate also needs your weighting and the day's resting heart rate.",
    removeUpload: 'Remove this upload',
    question:
      'Remove this upload? It is erased here. You can upload the file again.',
    remove: 'Remove',
    keep: 'Keep it',
  },
  pt: {
    fromAFile: 'De um arquivo que você enviou',
    noLoad:
      'Ainda sem carga. Um registro enviado por você precisa dos seus próprios limiares. Uma carga por frequência cardíaca também precisa da sua ponderação e da frequência cardíaca em repouso do dia.',
    removeUpload: 'Excluir este envio',
    question:
      'Excluir este envio? Ele será apagado daqui. Você pode enviar o arquivo de novo.',
    remove: 'Excluir',
    keep: 'Manter',
  },
  es: {
    fromAFile: 'De un archivo que subiste',
    noLoad:
      'Todavía sin carga. Un registro subido por ti necesita tus propios umbrales. Una carga por frecuencia cardíaca también necesita tu ponderación y la frecuencia cardíaca en reposo del día.',
    removeUpload: 'Eliminar este registro subido',
    question:
      '¿Eliminar este registro subido? Se borrará de aquí. Puedes volver a subir el archivo.',
    remove: 'Eliminar',
    keep: 'Conservar',
  },
})
