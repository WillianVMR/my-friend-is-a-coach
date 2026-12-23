import { describe, expect, it } from 'vitest'
import { activityTypeWords } from './activityTypeWords'
import { formatActivityType } from './format'
import { speaking } from './test/language'
import { LANGUAGES } from './words/language'

/** Each code of Intervals.icu that has words, in English, Portuguese and Spanish. */
const TYPES = [
  ['Ride', 'Ride', 'Pedal', 'Bici'],
  ['VirtualRide', 'Virtual ride', 'Pedal virtual', 'Bici virtual'],
  [
    'MountainBikeRide',
    'Mountain bike ride',
    'Pedal de mountain bike',
    'Bici de montaña',
  ],
  ['GravelRide', 'Gravel ride', 'Pedal de gravel', 'Bici de gravel'],
  ['TrackRide', 'Track ride', 'Pedal em pista', 'Bici en pista'],
  ['Cyclocross', 'Cyclocross', 'Ciclocross', 'Ciclocross'],
  ['Run', 'Run', 'Corrida', 'Carrera'],
  ['VirtualRun', 'Virtual run', 'Corrida virtual', 'Carrera virtual'],
  ['TrailRun', 'Trail run', 'Corrida em trilha', 'Carrera de trail'],
  ['Swim', 'Swim', 'Natação', 'Natación'],
  [
    'OpenWaterSwim',
    'Open water swim',
    'Natação em águas abertas',
    'Natación en aguas abiertas',
  ],
  ['Yoga', 'Yoga', 'Yoga', 'Yoga'],
  ['Pilates', 'Pilates', 'Pilates', 'Pilates'],
  ['WeightTraining', 'Weight training', 'Musculação', 'Musculación'],
] as const

describe('the kinds of activity', () => {
  it.each(TYPES)('%s', (type, en, pt, es) => {
    speaking('en')
    expect(formatActivityType(type)).toBe(en)
    speaking('pt')
    expect(formatActivityType(type)).toBe(pt)
    speaking('es')
    expect(formatActivityType(type)).toBe(es)
  })

  it('are all held above', () => {
    expect(Object.keys(activityTypeWords.en)).toEqual(
      TYPES.map(([type]) => type),
    )
  })

  it.each(LANGUAGES)(
    'that have no words are said from their code in %s',
    (language) => {
      speaking(language)
      expect(formatActivityType('AlpineSki')).toBe('Alpine ski')
      // A name every object has is no kind of activity.
      expect(formatActivityType('constructor')).toBe('Constructor')
    },
  )
})
