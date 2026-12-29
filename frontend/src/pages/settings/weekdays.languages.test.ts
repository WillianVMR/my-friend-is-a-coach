import { expect, it } from 'vitest'
import { availabilityExample } from '../../test/examples'
import { speaking } from '../../test/language'
import { standingAlone, weekdayNow } from '../planning/words'
import { WEEKDAYS } from './weekdays'

/** The weekdays of Settings: their order, by id, and how one is said. */

it('stand in the order the server gives them, Monday first, whatever is spoken', () => {
  speaking('pt')
  expect(WEEKDAYS).toEqual(availabilityExample.week.map(({ day }) => day))
})

it.each([
  ['en', 'Monday', 'Monday'],
  ['pt', 'segunda-feira', 'Segunda-feira'],
  ['es', 'lunes', 'Lunes'],
] as const)(
  'are said in %s inside a line and at its start',
  (language, inLine, alone) => {
    speaking(language)
    expect(weekdayNow('mon')).toBe(inLine)
    expect(standingAlone(weekdayNow('mon'))).toBe(alone)
  },
)
