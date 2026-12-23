import { describe, expect, it } from 'vitest'
import { speaking } from '../test/language'
import { CUT_OFF, explain, explainTurnEnding } from './explain'
import { ApiError, NetworkError } from './http'

/** What went wrong, in each language. The server's sentences here are made up. */

describe('what went wrong', () => {
  it.each([
    [
      'en',
      "Can't reach the server. It may still be waking up.",
      'The server answered with an error.',
      'The answer was cut off before it finished.',
    ],
    [
      'pt',
      'Não foi possível conectar ao servidor. Ele ainda pode estar iniciando.',
      'O servidor respondeu com um erro.',
      'A resposta foi interrompida antes de terminar.',
    ],
    [
      'es',
      'No se puede conectar con el servidor. Es posible que todavía se esté iniciando.',
      'El servidor respondió con un error.',
      'La respuesta se interrumpió antes de terminar.',
    ],
  ] as const)('is said in %s', (language, unreachable, failed, cut) => {
    speaking(language)
    expect(explain(new NetworkError())).toBe(unreachable)
    expect(explain(new ApiError(500, null, 'Something inside'))).toBe(failed)
    expect(explainTurnEnding({ how: 'cut' })).toBe(cut)
    // The name of the sentence in the code stays the English one.
    expect(CUT_OFF).toBe('The answer was cut off before it finished.')
  })

  it.each([
    [
      'en',
      'Intervals.icu took too long',
      ' Try again in 1 minute.',
      ' Try again in 2 minutes.',
    ],
    [
      'pt',
      'Intervals.icu demorou demais',
      ' Tente de novo em 1 minuto.',
      ' Tente de novo em 2 minutos.',
    ],
    [
      'es',
      'Intervals.icu tardó demasiado',
      ' Inténtalo de nuevo en 1 minuto.',
      ' Inténtalo de nuevo en 2 minutos.',
    ],
  ] as const)(
    'repeats the server and words the wait in %s',
    (language, detail, one, more) => {
      speaking(language)
      const said = (wait: number | null) =>
        explain(new ApiError(502, wait, detail))
      expect(said(null)).toBe(`${detail}.`)
      expect(said(60)).toBe(`${detail}.${one}`)
      expect(said(61)).toBe(`${detail}.${more}`)
      expect(
        explainTurnEnding({
          how: 'error',
          data: { kind: 'rate_limited', detail, retry_after_seconds: 90 },
        }),
      ).toBe(`${detail}.${more}`)
    },
  )
})
