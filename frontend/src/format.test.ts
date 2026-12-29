import { describe, expect, it } from 'vitest'
import {
  formatClimbRate,
  formatDistanceTick,
  formatDayOfInstant,
  formatDurationToTheSecond,
  formatFactor,
  formatUpToOneDecimal,
  formatKilometres,
  formatMetres,
  formatPace,
  formatPercent,
  formatPercentToTenth,
  formatRange,
  formatRoadLength,
  formatSecondsChangeRange,
  formatShareChange,
  formatShareRange,
  formatWeekdayAndDay,
  formatWeekdayInFull,
  formatWhole,
} from './format'

describe('a length of time to the second', () => {
  it('writes seconds alone under a minute, never as minutes', () => {
    expect(formatDurationToTheSecond(48)).toBe('48 s')
    expect(formatDurationToTheSecond(0)).toBe('0 s')
  })

  it('writes minutes and seconds, leaving out the seconds when there are none', () => {
    expect(formatDurationToTheSecond(1236)).toBe('20 min 36 s')
    expect(formatDurationToTheSecond(1440)).toBe('24 min')
  })

  it('keeps the seconds of an hour or more, and leaves out each part that is zero', () => {
    expect(formatDurationToTheSecond(3725)).toBe('1 h 2 min 5 s')
    expect(formatDurationToTheSecond(3605)).toBe('1 h 5 s')
    expect(formatDurationToTheSecond(3600)).toBe('1 h')
    expect(formatDurationToTheSecond(7320)).toBe('2 h 2 min')
  })
})

describe('a whole number', () => {
  it('writes no decimal, and groups the thousands', () => {
    expect(formatWhole(600)).toBe('600')
    expect(formatWhole(0)).toBe('0')
    expect(formatWhole(1200)).toBe('1,200')
  })

  it('writes a real minus sign below zero', () => {
    expect(formatWhole(-20)).toBe('−20')
  })
})

describe('a number with a decimal only where it has one', () => {
  it('rounds to one decimal, and leaves a zero out', () => {
    expect(formatUpToOneDecimal(57.34)).toBe('57.3')
    expect(formatUpToOneDecimal(61.98)).toBe('62')
    expect(formatUpToOneDecimal(63)).toBe('63')
  })
})

describe('a share with its direction', () => {
  it('writes a plus sign above zero', () => {
    expect(formatShareChange(0.048)).toBe('+4.8%')
  })

  it('writes a real minus sign below zero', () => {
    expect(formatShareChange(-0.016018306636155565)).toBe('−1.6%')
  })

  it('writes no sign at zero, nor on a value that rounds to it', () => {
    expect(formatShareChange(0)).toBe('0%')
    expect(formatShareChange(-0.00001)).toBe('0%')
  })

  it('writes no decimal where there is none', () => {
    expect(formatShareChange(0.1)).toBe('+10%')
  })
})

describe('a percentage to one decimal, as the server gives it', () => {
  it('keeps its decimal when that is 0', () => {
    expect(formatPercentToTenth(3.2)).toBe('3.2%')
    expect(formatPercentToTenth(2)).toBe('2.0%')
    expect(formatPercentToTenth(0)).toBe('0.0%')
  })
})

describe('a distance in kilometres, as the server gives it', () => {
  it('writes every decimal it has, up to the metre', () => {
    expect(formatKilometres(120.5)).toBe('120.5 km')
    expect(formatKilometres(42.195)).toBe('42.195 km')
  })

  it('writes no decimal where there is none', () => {
    expect(formatKilometres(100)).toBe('100 km')
  })

  it('groups the thousands', () => {
    expect(formatKilometres(1000)).toBe('1,000 km')
  })
})

describe('a factor, as the server gives it', () => {
  it('keeps two decimals at least and three at most', () => {
    expect(formatFactor(1.04)).toBe('1.04')
    expect(formatFactor(1)).toBe('1.00')
    expect(formatFactor(0.9851)).toBe('0.985')
  })
})

describe('a range of whole numbers, as the server gives it', () => {
  it('writes the low end first, an en dash between, and the unit once', () => {
    expect(formatRange(240, 265, ' W')).toBe('240–265 W')
    expect(formatRange(112, 133, ' bpm')).toBe('112–133 bpm')
    expect(formatRange(96, 106, '%')).toBe('96–106%')
  })

  it('writes one number when both ends are the same', () => {
    expect(formatRange(250, 250, ' W')).toBe('250 W')
    expect(formatRange(75, 75, '%')).toBe('75%')
  })

  it('groups the thousands', () => {
    expect(formatRange(1000, 1200, ' W')).toBe('1,000–1,200 W')
  })
})

describe('a pace, as the server gives it in seconds', () => {
  // Written as the server writes one back (`write_pace` in the backend's
  // pace.py): the whole minutes, a colon, two digits of seconds, and `.5` on
  // a half second. 245 is 4 × 60 + 5, so 4:05.
  it('writes whole seconds as minutes and two digits of seconds', () => {
    expect(formatPace(245)).toBe('4:05')
    expect(formatPace(100)).toBe('1:40')
  })

  it('writes a half second after the seconds', () => {
    // 100.5 is 1 × 60 + 40 and a half.
    expect(formatPace(100.5)).toBe('1:40.5')
    expect(formatPace(98.5)).toBe('1:38.5')
  })

  it('writes ten minutes and more with two digits of minutes', () => {
    expect(formatPace(600)).toBe('10:00')
  })

  it('writes no minute as a zero before the colon', () => {
    expect(formatPace(50)).toBe('0:50')
    expect(formatPace(9.5)).toBe('0:09.5')
  })

  it('writes a pace finer than a half second to the nearest half second', () => {
    // 100 / 1.05 = 95.238..., nearest 95; 1000 / 3.9 = 256.41..., nearest 256.5.
    expect(formatPace(100 / 1.05)).toBe('1:35')
    expect(formatPace(1000 / 3.9)).toBe('4:16.5')
    // 59.8 is nearer a whole minute than 59.5.
    expect(formatPace(59.8)).toBe('1:00')
  })
})

describe('a weekday in full', () => {
  it('names the weekday of the day, and nothing else', () => {
    expect(formatWeekdayInFull('2026-12-19')).toBe('Saturday')
    expect(formatWeekdayInFull('2026-12-14')).toBe('Monday')
  })
})

describe('a weekday in full with its day', () => {
  it('names the weekday in full, the day and the month, and no year', () => {
    expect(formatWeekdayAndDay('2026-12-15')).toBe('Tuesday 15 Dec')
    expect(formatWeekdayAndDay('2027-01-03')).toBe('Sunday 3 Jan')
  })
})

describe('the day of an instant', () => {
  // The tests are in UTC (vite.config.ts).
  it('writes the day it fell on in the viewer’s zone, as a day is written', () => {
    expect(formatDayOfInstant('2026-11-10T21:14:00Z')).toBe('10 Nov 2026')
    expect(formatDayOfInstant('2026-09-01T23:59:00Z')).toBe('1 Sept 2026')
  })
})

describe('a range of shares, as the server gives it (step B2 of stage 5)', () => {
  it('writes the smaller first as percentages, with the sign once', () => {
    expect(formatShareRange(0.97, 1.02)).toBe('97–102%')
    expect(formatShareRange(0.81, 0.88)).toBe('81–88%')
  })

  it('keeps a tenth where the share has one', () => {
    expect(formatShareRange(0.725, 0.8)).toBe('72.5–80%')
  })

  it('writes one percentage when both ends are the same', () => {
    expect(formatShareRange(0.92, 0.92)).toBe('92%')
  })
})

describe('a range of seconds added, as the server gives it (step B2 of stage 5)', () => {
  it('writes each end with its direction, and the unit once', () => {
    expect(formatSecondsChangeRange(2, 6)).toBe('+2 to +6 s')
    expect(formatSecondsChangeRange(-3, 1.5)).toBe('\u22123 to +1.5 s')
  })

  it('writes no sign on zero, and one number when both ends are the same', () => {
    expect(formatSecondsChangeRange(0, 4)).toBe('0 to +4 s')
    expect(formatSecondsChangeRange(4, 4)).toBe('+4 s')
  })
})

describe('a distance in whole metres', () => {
  it('writes the metres rounded, with a separator for thousands', () => {
    expect(formatMetres(920)).toBe('920 m')
    expect(formatMetres(7400.4)).toBe('7,400 m')
  })
})

describe('the numbers of a climb', () => {
  it('writes a length under a kilometre in metres, and from there in kilometres', () => {
    expect(formatRoadLength(500)).toBe('500 m')
    expect(formatRoadLength(999)).toBe('999 m')
    expect(formatRoadLength(1000)).toBe('1.0 km')
    expect(formatRoadLength(12_340)).toBe('12.3 km')
  })

  it('writes a descent with a real minus sign', () => {
    expect(formatPercent(-3)).toBe('−3%')
    expect(formatPercent(0)).toBe('0%')
  })

  it('writes a distance along a chart with no digit it does not need', () => {
    expect(
      [0, 500, 1000, 1050, 1500, 20_000].map((one) => formatDistanceTick(one)),
    ).toEqual(['0 m', '500 m', '1 km', '1.05 km', '1.5 km', '20 km'])
    expect([0, 500].map((one) => formatDistanceTick(one, true))).toEqual([
      '0 km',
      '0.5 km',
    ])
  })

  it('writes the metres climbed in an hour', () => {
    expect(formatClimbRate(934)).toBe('934 m/h')
    expect(formatClimbRate(1050)).toBe('1,050 m/h')
  })
})
