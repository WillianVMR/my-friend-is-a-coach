# The race day's numbers

One YAML file, `race_day.yaml`: for an event of each discipline, the range each leg is
raced at, the run's heart rate ceiling where it has one, and the warm-up before the
start (step B1 of stage 5, spec 10.6). `numbers.py` beside it is its schema and its
loader; `app/planner/race.py` works out an event's race day from it.

It lives here, apart from the methodology files in `../files/` and the threshold tests in
`../tests/`, so that no methodology file changes for it: a byte changed in a methodology
file changes its hash, and every plan made with it loses its target and its edits (R58).

**Accepted by the athlete on 2026-12-18, as built** ("Accept as built"), with the
checker's eight rulings. Every number says its source beside it, or that no published
source gives it (R9), a default no source backs, accepted as such. The file is pinned by its
SHA-256 in `tests/methodology/test_shipped_race_day.py`, so a change to it is made on
purpose: reviewed against its sources and accepted by the athlete.

## Its form

The YAML is read as strictly as a methodology file's: no tag, anchor, alias, merge key
or key written twice, and a field the models do not know is refused. Besides a `version`
and its `sources`, in the form a methodology file writes them, the file holds a table for
each discipline:

| Table | Rows hold | Bands, by |
|---|---|---|
| `triathlon` | `swim`, `bike`, `run`, `hr_ceiling` (some), `warmup` by sport | the named formats; a custom format's legs each by its own length (`bands.swim`, `bands.bike`, `bands.run`, in metres) |
| `running` | `run`, `hr_ceiling` (some), `warmup` | `by_distance` (metres), `by_duration` |
| `cycling` | `bike`, `warmup` | `by_duration` |
| `swimming` | `swim`, `warmup` | `by_distance` (metres) |

- A ride's range is a share of the bike's LTHR, with `power_equivalent` the share of FTP
  it stands for: a race's ride is outdoors, by heart rate (D3). A run's range is a share
  of threshold speed; a swim's an offset from the CSS in seconds per 100 m, the smaller
  first. A run's `hr_ceiling` is a share of the run's LTHR, below 1.
- A band says which row a length takes: `at_least_m` and `under_m` in whole metres, or
  `at_least` and `under` as durations (`30m`, `1h30m`). A band's lower end is in it, its
  upper end in the next.
- A warm-up's steps are steps by time, `warmup`, `work` or `recovery`, or a `repeat` of
  them. Each has a `target` of its sport, or `race: true`, the leg's own race range.

## What the loader checks

- A table's rows have ids of their own; a triathlon's are `sprint`, `olympic`, `half`
  and `full`, in that order.
- A table's bands name its rows, each once, in order; the first has no lower end, the
  last no upper end, and each starts where the one before ends: so the bands cover every
  length, with no gap and no overlap.
- A longer event is never harder than a shorter one: down a table neither end of a share
  rises, neither end of a CSS offset falls, and a run's ceiling, once a row has one, is
  there in every longer row and never higher.
- A range's low end is never above its high end.
- A warm-up's targets are its sport's; a triathlon's warm-up has no ride and no sport
  twice.
