# The benchmark ride

One YAML file, `benchmarks.yaml`: a fixed easy session on the trainer, ridden every few
weeks at the same watts, so that heart rate at one power can be compared over months
(step B2). `../benchmark_rides.py` is its schema and its loader.

It lives here, apart from the methodology files in `../files/`, the threshold tests in
`../tests/`, the race day's numbers in `../race/` and the fuelling numbers in `../fuel/`, so
that none of them changes for it: a byte changed in a methodology file changes its hash,
and every plan made with it loses its target and its edits (R58).

**Proposed, not yet accepted by the athlete.** Every number says its source beside it, or
that no published source gives it (R9). The file is pinned by its SHA-256 in
`tests/methodology/test_shipped_benchmarks.py`, so a change to it is made on purpose:
reviewed against its source and accepted by the athlete.

Two things follow from how the file is used:

- a series is started on the ride as it is that day. After a number of the ride changes
  (or its sport, its environment or its steps), an open series takes no new ride, and the
  athlete has to start a new one (`app/athlete/benchmark_series.py`). The header, the
  comments, the sources and the name may change freely;
- a stored session is known as a benchmark by its id alone, so **an id is never removed
  or renamed**.

## Its form

The YAML is read as strictly as a methodology file's: no tag, anchor, alias, merge key or
key written twice, and a field the models do not know is refused. Besides a `version` and
its `sources`, in the form a methodology file writes them, the file holds `benchmarks`, each
with an `id`, a `name`, its `sport`, its `environment` and its `steps`, written exactly as a
key template's steps (see `../files/README.md`). The file is checked for:

- the bike on the trainer, the only place for now, and no id twice;
- no levels: a duration and a count are written as they are;
- steps by duration, every target against `ftp`;
- exactly one step of type `work`, both ends of whose range are the same: that is what
  makes the watts of a series one number.

The application reads the file when it starts, and a file that fails stops the start with
a message naming the file and the field at fault. So does a benchmark whose id is that of
a threshold test or of a template of an installed methodology.
