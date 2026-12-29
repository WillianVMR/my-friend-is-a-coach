import { describe, expect, it } from 'vitest'
import type { WindowSport } from '../../api/types'
import { speaking } from '../../test/language'
import { windowInWords } from './windows'

/**
 * A window in words, as Settings and Planning's editor both say it. The
 * editor's hint is held whole by `planning/weekEditor.languages.test.tsx`.
 */
describe.each([
  {
    language: 'en',
    any: '06:00 to 07:15, any sport',
    one: '06:00 to 07:15, swim only',
    two: '06:00 to 07:15, bike and run',
    three: '06:00 to 07:15, bike, run and swim',
  },
  {
    language: 'pt',
    any: '06:00 a 07:15, qualquer esporte',
    one: '06:00 a 07:15, só natação',
    two: '06:00 a 07:15, bike e corrida',
    three: '06:00 a 07:15, bike, corrida e natação',
  },
  {
    language: 'es',
    any: '06:00 a 07:15, cualquier deporte',
    one: '06:00 a 07:15, solo natación',
    two: '06:00 a 07:15, bici y carrera',
    three: '06:00 a 07:15, bici, carrera y natación',
  },
] as const)('a window in $language', ({ language, any, one, two, three }) => {
  const said = (sports: WindowSport[] | null) =>
    windowInWords({ start: '06:00', end: '07:15', sports })

  it('says its times and the sports it is for', () => {
    speaking(language)
    expect(said(null)).toBe(any)
    expect(said(['swim'])).toBe(one)
    expect(said(['bike', 'run'])).toBe(two)
    expect(said(['bike', 'run', 'swim'])).toBe(three)
  })

  it('is for any sport when it names none', () => {
    speaking(language)
    expect(said([])).toBe(any)
  })
})
