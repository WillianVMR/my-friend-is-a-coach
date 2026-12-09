# Methodologies

One YAML file per methodology, named after the id it holds (`polarized_80_20.yaml`
holds `id: polarized_80_20`). The application reads and checks every file here when
it starts (spec 9), and a file that fails stops the start with a message naming the
file and the field at fault.

Three files ship: `polarized_80_20.yaml`, the first and the example of the format,
`pyramidal.yaml` (spec 9.3, 9.6) and `norwegian.yaml` (spec 9.5), an approximation of
the Norwegian method without lactate control, which plans double threshold days on the
weekdays the athlete names (the only shipped file with `double_days`, below). Each is
pinned by its SHA-256 in a test of its own, so a change to a shipped file is made on
purpose.

The order of the key templates matters. The week builder takes each sport's key
templates in turn, in the order the file writes them, so that order decides which
sessions a week takes (spec 10.2, R75). Reorder them, or add one, and check what the
weeks hold again.

A file names its sports, from `bike`, `run` and `swim`. Each template, key or fill,
is of one of them, and its environment and its targets are that sport's own:

| Sport | Environments | Anchors |
|---|---|---|
| `bike` | `trainer`, `outdoor` | `ftp`, `lthr` |
| `run` | `outdoor`, `treadmill` | `threshold_pace` |
| `swim` | `pool`, `open_water` | `css` |

A template whose steps are against two anchors is refused, so a bike template is all
`ftp` or all `lthr`.

A target against `ftp` or `threshold_pace` is a range of fractions, the low end first:
`{anchor: threshold_pace, range: [0.95, 1.0]}` is 95 to 100 percent of threshold speed.
A target against `lthr` is a range of fractions of LTHR, with the range of FTP it
stands for as `power_equivalent`. A target against `css` is an offset from the CSS
pace in seconds per 100 m, the smaller number first: `{anchor: css, range: [2, 6]}`
is from CSS + 2 s to CSS + 6 s per 100 m. An end may be 0, CSS itself, or below 0,
faster than CSS, as in `[-3, 0]`.

A step has a `duration`, written with units as `15m` or `1h30m`. A step of a swim may
instead have a `distance_m`, a whole number of metres such as `400`; a step has one of
the two, never both. A fill template has a `duration` from `min` to `max` in every
sport.

A key template of a ride or a run may carry a heart rate ceiling, as
`hr_ceiling: {below_lthr: 5}`: on every step of type `work`, inside a repeat or not,
heart rate stays at or below the LTHR less that many beats, a whole number from 1.
The plan gives it in beats from the LTHR of the template's own sport, the bike's for
a ride and the run's for a run. A swim template cannot carry one, nor can a template
whose targets are against `lthr` or one with no work step, and a fill template has
no such field. A template that leaves it out writes nothing, never `null`.

A file may plan double threshold days, two threshold sessions (key templates of
category `moderate`) on one day, with `double_days` under `key_sessions`, as
`double_days: {per_week_max: 2, hours_between_min: 6}`: `per_week_max` is the most
double days a week, a whole number from 1 and no more than `per_week.max`, and
`hours_between_min` the whole hours, 1 to 12, from the end of the day's first session
to the start of its second. The athlete names the weekdays. What is not a number is
fixed in code: each session is at its template's first level, a double day is planned
in build weeks only, and in a day of one sport the template with the longer work step
comes first. A file with the block has at least two key templates of category
`moderate` in each of its sports, does not limit a day to one session, and names
`min_hours_between_key_sessions` with at least 24 hours, since a double day is
measured as one unit against those hours and only that rule keeps two key sessions
off one day where no double day was named. A phase
keeps the file's block unless it writes its own, and cannot remove it. A file that
plans none leaves the block out, never `null`.

## Coach notes

A methodology file may have coach notes beside it, named after it with `.coach.md`
(`polarized_80_20.coach.md` beside `polarized_80_20.yaml`). They are prose for the coach,
written from the file's sources, and are sent to the model after its instructions when
the athlete has chosen that methodology. They are not part of the file's hash, so
changing them changes no stored plan. Notes with no methodology file of their name are
refused, and so is any other file here.

Three notes files ship, one beside each file: `polarized_80_20.coach.md`, accepted by
the athlete on 2026-12-08, `norwegian.coach.md`, accepted on 2026-12-09, and
`pyramidal.coach.md`, accepted on 2026-12-09.

The application checks the notes when it starts, with the file:

- The first line is the record of the athlete's acceptance, exactly
  `<!-- Reviewed and accepted by the athlete on YYYY-MM-DD. -->`, with a real day. It is
  not sent. Notes without it are refused, so no notes ship that the athlete did not
  review. No other HTML comment is allowed.
- After it, every line that is not blank is a heading starting `## `, a list item
  starting `- `, or a paragraph. A paragraph and an item are each one line. The notes
  start with a heading.
- Every paragraph and every item ends with at least one citation, one space before
  each: a source's id in square brackets, or `[file]` for what this file itself sets. A
  source's id is worked out from the first author's family name and the year, never
  written in the file: `[seiler-2010]`, with a letter after the year where two sources
  would share one, and `nd` for a source with no year. `get_methodology` gives each id.
  A citation may also stand inside a line. An id the file does not give is refused.
- A square bracket opens only a citation. No link, footnote, table, bold or code.
- At most 2,500 words, counted on white space, the record left out.
- A number may stand in the notes only where the coach's number check finds it in what
  `get_methodology` returns for this file, citations left out: a share may be written as
  a percent and seconds as minutes, as in a reply of the coach. A study's own figures,
  such as how many weeks or subjects, are written in words or left out.
