# Threshold tests

One YAML file, `threshold_tests.yaml`: the three test sessions a marker goal ends with
(step 16 of stage 3), one for each threshold a marker goal may raise.

| Test | Marker | Sport | Environment |
|---|---|---|---|
| `bike_ftp_test_20` | `ftp` | `bike` | `trainer` |
| `run_threshold_test_30` | `threshold_pace` | `run` | `outdoor` |
| `swim_css_test` | `css` | `swim` | `pool` |

They live here, apart from the methodology files in `../files/`, so that no methodology
file changes for them: a byte changed in a methodology file changes its hash, and every
plan made with it loses its target and its edits (R58).

The application reads and checks the file when it starts, with the methodology files, and
a file that fails stops the start with a message naming the file and the field at fault.
The YAML is read as strictly as a methodology file's: no tag, anchor, alias, merge key or
key written twice. Besides a `version` and its `sources`, in the form a methodology file
writes them, the file holds `tests`, each with an `id`, a `name`, its `marker`, its
`sport`, its `environment` and its `steps`, written exactly as a key template's steps
(see `../files/README.md`). The file is checked for:

- exactly one test for each marker, `ftp`, `threshold_pace` and `css`, and no id twice;
- a test's sport is its marker's: the bike for `ftp`, the run for `threshold_pace`, the
  swim for `css`; its environment is one of that sport's;
- every target of a test is against its own marker, so a test needs no threshold but the
  one it tests;
- only a swim step is measured by distance;
- no levels: a duration and a count are written as they are;
- at least one step of type `work`.

Every number in the file says its source beside it, or that no published source gives
it. The athlete accepted them on 2026-12-09. The file is pinned by its SHA-256 in a test,
so a change to it is made on purpose: reviewed against its sources and accepted by the
athlete again.
