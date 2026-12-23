import { catalog } from '../../words/catalog'

/** The athlete's word on a recording and its copies. */
export const whichCountsWords = catalog({
  en: {
    whichCounts: 'Which recording counts',
    countThis: 'Count this one instead',
    notACopy: 'It is not a copy',
    letTheRules: 'Let the rules decide',
    /** Where things stand: said to be no copy; chosen; chosen, and another after it; nothing said. */
    alone:
      'You said this recording is no copy of anything, so it counts on its own.',
    chosen: 'You chose this recording as the one that counts.',
    chosenBefore:
      'You chose this recording, and after it another one, which counts.',
    byTheRules:
      'The rules count another recording of this workout. You can overrule them.',
  },
  pt: {
    whichCounts: 'Qual registro conta',
    countThis: 'Contar este em vez do outro',
    notACopy: 'Não é uma cópia',
    letTheRules: 'Deixar as regras decidirem',
    alone:
      'Você disse que este registro não é cópia de nada, por isso ele conta por si só.',
    chosen: 'Você escolheu este registro como o que conta.',
    chosenBefore:
      'Você escolheu este registro e, depois dele, outro, que é o que conta.',
    byTheRules:
      'As regras contam outro registro deste treino. Você pode anular a decisão delas.',
  },
  es: {
    whichCounts: 'Qué registro cuenta',
    countThis: 'Contar este en lugar del otro',
    notACopy: 'No es una copia',
    letTheRules: 'Dejar que decidan las reglas',
    alone:
      'Dijiste que este registro no es copia de nada, por eso cuenta por sí solo.',
    chosen: 'Elegiste este registro como el que cuenta.',
    chosenBefore:
      'Elegiste este registro y, después de él, otro, que es el que cuenta.',
    byTheRules:
      'Las reglas cuentan otro registro de este entrenamiento. Puedes anular su decisión.',
  },
})
