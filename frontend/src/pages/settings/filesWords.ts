import { catalog } from '../../words/catalog'

/**
 * The words of the Files section. Why a file is refused is the server's
 * sentence, and "Try again" is `sharedWords`'.
 */
export const filesWords = catalog({
  en: {
    lede: 'Add a workout from a FIT file, such as one exported from Garmin Connect. The file itself is not kept, and neither is where you were.',
    /** The button that opens the browser's chooser. */
    choose: 'Choose FIT files',
    /** How a file goes: behind the others, then being read. */
    waiting: 'Waiting.',
    reading: 'Reading…',
    numbersFollow: 'Some numbers follow at the next sync.',
  },
  pt: {
    lede: 'Adicione um treino a partir de um arquivo FIT, como um exportado do Garmin Connect. O arquivo em si não é salvo, e os lugares onde você esteve também não.',
    choose: 'Escolher arquivos FIT',
    waiting: 'Aguardando.',
    reading: 'Lendo…',
    numbersFollow: 'Alguns números chegam na próxima sincronização.',
  },
  es: {
    lede: 'Añade un entrenamiento a partir de un archivo FIT, como uno exportado de Garmin Connect. El archivo en sí no se guarda, y tampoco los lugares donde estuviste.',
    choose: 'Elegir archivos FIT',
    waiting: 'En espera.',
    reading: 'Leyendo…',
    numbersFollow: 'Algunos números llegan en la próxima sincronización.',
  },
})

/**
 * What became of one activity of a file, by what the server says of it. Its
 * link follows. In the other languages they agree with the workout added
 * ("treino", "entrenamiento").
 */
export const becameWords = catalog({
  en: {
    alreadyHere: 'Already here.',
    added: 'Added.',
    notCounted: 'Added, not counted: another recording of this workout is.',
  },
  pt: {
    alreadyHere: 'Já está aqui.',
    added: 'Adicionado.',
    notCounted: 'Adicionado, mas não conta: outro registro deste treino conta.',
  },
  es: {
    alreadyHere: 'Ya está aquí.',
    added: 'Añadido.',
    notCounted:
      'Añadido, pero no cuenta: cuenta otro registro de este entrenamiento.',
  },
})
