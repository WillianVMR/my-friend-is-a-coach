# The fuelling numbers

One YAML file, `fuelling.yaml`: how much carbohydrate to take during a planned session,
by its length and by whether it is easy or hard (step F1). `numbers.py` beside it is its
schema and its loader; `app/planner/fuel.py` works out a session's target from it.

It lives here, apart from the methodology files in `../files/`, the threshold tests in
`../tests/` and the race day's numbers in `../race/`, so that none of them changes for
it: a byte changed in a methodology file changes its hash, and every plan made with it
loses its target and its edits (R58).

**Proposed, not yet accepted by the athlete.** Every number names its sources beside it,
or says that no published source gives it (R9), or both where a number is our reading of
a source. The file is pinned by its SHA-256 in
`tests/methodology/test_shipped_fuelling.py`, so a change to it is made on purpose:
reviewed against its sources and accepted by the athlete.

## Its form

The YAML is read as strictly as a methodology file's: no tag, anchor, alias, merge key
or key written twice, and a field the models do not know is refused. Besides a `version`
and its `sources`, in the form a methodology file writes them, the file holds:

| Field | Holds |
|---|---|
| `range_most_g_per_hour` | `value`, the most a range of the table may reach |
| `mix_above_g_per_hour` | `value`: a range that reaches above it needs a mix of glucose and fructose |
| `bands` | from the shortest session to the longest, each with `easy` and `key` |

- A band starts at its `at_least`, a duration (`45m`, `1h15m`), included, and ends where
  the next one starts. The first has no `at_least`: it starts at nothing.
- `easy` is what a session of category low takes, `key` one of category moderate or
  high. Each has a `kind`: `none`, `optional` (a small amount or a mouth rinse, with no
  number) or `range`, with `low_g_per_hour` and `high_g_per_hour` in whole grams.
- A `key` range may have `practised_up_to_g_per_hour` too, a `value` with sources of its
  own: how much some athletes take with practice, above the range and no part of it. The
  shipped file has it once, 120 in the longest band. None of its sources shows that 120 g
  an hour makes anyone faster than 90.
- Each number, each `at_least` and each `easy` and `key` has `sources`, the ids of the
  file's sources, or `our_reading`, the words that say what no source gives, or both. An
  id is the first author's family name and the year, like `thomas-2016`, worked out from
  the source as a methodology file's are (`../citation.py`), never written on the source.

## What the loader checks

- The first band has no `at_least`, every other has one, and they rise.
- A range has both ends, its low end at least 1 and not above its high end, and neither
  is above `range_most_g_per_hour`. `none` and `optional` carry no number.
- `range_most_g_per_hour` is not above 90, a limit held in code (`RANGE_MOST_G_PER_HOUR`),
  so that a range above it takes a change of code.
- `mix_above_g_per_hour` is below `range_most_g_per_hour`.
- `practised_up_to_g_per_hour` is on no `easy` session, whose lower end is enough. It is
  above its range's high end, which is itself above `mix_above_g_per_hour`, and not above
  120, a limit held in code too (`PRACTISED_MOST_G_PER_HOUR`).
- Every source named is listed, every source listed is named, and nothing stands with
  neither a source nor our reading.
