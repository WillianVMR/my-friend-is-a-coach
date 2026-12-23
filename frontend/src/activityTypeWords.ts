import { catalog } from './words/catalog'

/**
 * Intervals.icu's kinds of activity in words, by its code: the eleven the
 * server knows as a bike, a run or a swim, and three others. The list of codes
 * is not ours and is open: `formatActivityType` (`format.ts`) says any other
 * in English, from the code itself, as each English word here is too.
 */
export const activityTypeWords = catalog({
  en: {
    Ride: 'Ride',
    VirtualRide: 'Virtual ride',
    MountainBikeRide: 'Mountain bike ride',
    GravelRide: 'Gravel ride',
    TrackRide: 'Track ride',
    Cyclocross: 'Cyclocross',
    Run: 'Run',
    VirtualRun: 'Virtual run',
    TrailRun: 'Trail run',
    Swim: 'Swim',
    OpenWaterSwim: 'Open water swim',
    Yoga: 'Yoga',
    Pilates: 'Pilates',
    WeightTraining: 'Weight training',
  },
  pt: {
    Ride: 'Pedal',
    VirtualRide: 'Pedal virtual',
    MountainBikeRide: 'Pedal de mountain bike',
    GravelRide: 'Pedal de gravel',
    TrackRide: 'Pedal em pista',
    Cyclocross: 'Ciclocross',
    Run: 'Corrida',
    VirtualRun: 'Corrida virtual',
    TrailRun: 'Corrida em trilha',
    Swim: 'Natação',
    OpenWaterSwim: 'Natação em águas abertas',
    Yoga: 'Yoga',
    Pilates: 'Pilates',
    WeightTraining: 'Musculação',
  },
  es: {
    Ride: 'Bici',
    VirtualRide: 'Bici virtual',
    MountainBikeRide: 'Bici de montaña',
    GravelRide: 'Bici de gravel',
    TrackRide: 'Bici en pista',
    Cyclocross: 'Ciclocross',
    Run: 'Carrera',
    VirtualRun: 'Carrera virtual',
    TrailRun: 'Carrera de trail',
    Swim: 'Natación',
    OpenWaterSwim: 'Natación en aguas abiertas',
    Yoga: 'Yoga',
    Pilates: 'Pilates',
    WeightTraining: 'Musculación',
  },
})
