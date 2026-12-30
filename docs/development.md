# Development

## Checks

These are the commands CI runs. The backend needs [uv](https://docs.astral.sh/uv/);
the frontend needs Node 24 and pnpm 10.

Backend, from `backend/`. The tests need PostgreSQL: `docker compose up -d db`.

```bash
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
```

Frontend, from `frontend/`.

```bash
pnpm install
pnpm lint
pnpm format:check
pnpm typecheck
pnpm test
```

The database tests drop and recreate a database named `coach_test` on the server in
`TEST_DATABASE_URL` (default: the Compose database). Tests that need no database run
with `uv run pytest -m "not db"`.

### Before a push

The whole backend suite takes about an hour of one processor core, and a machine that
several branches are built on runs one such suite at a time. So it is CI's to run, on the
pull request, and nobody runs it whole before a push (the athlete's decision of 2026-12-29).
Before a push, run:

- lint, format check and type check of the side that changed;
- the tests of the files the change touched, and of what reads them;
- for a backend test file added or changed, the same files once more with no database to
  reach (`TEST_DATABASE_URL` naming a port nothing listens on), since a test that needs a
  database and lacks the `db` mark passes wherever one is running and fails in CI;
- the frontend's whole suite when the frontend changed: it takes under two minutes.

A change of documents alone needs no test run. After `development` is merged into a
branch, run again only what the merged changes can affect. A pull request is ready to
merge when its CI is green, not before: CI is the only run of the whole suite.

### Where a pull request goes

A pull request is opened against `development`, never against `main`, and `main` gets one
merge for each delivery (the athlete's decision of 2026-12-29). Production deploys a commit
of `main` once its checks have passed, a run of them takes about 35 minutes, and a newer
push to a branch cancels that branch's run in progress: with every pull request merged
into `main`, merges less than a run apart left production about two and a half hours behind it.

- A branch is cut from `origin/development`, and takes `origin/development` in whenever it
  moves, until it is merged. GitHub offers `main` as the base of a new pull request: look
  at the base before opening one.
- A pull request is opened only when its head is the one to merge, since it may be merged
  within minutes.
- Only one pull request with a database migration is open at a time, and its migration
  revises the newest one on `development` at that moment.
- Merged into `development` is not live. Until the delivery a change is looked at in the
  mock, and nobody is sent to a screen of the live application for it.
- A delivery is one pull request to `main`, opened on the athlete's word and merged by the
  athlete, with a merge commit. It waits for a green run on `development`, which comes once
  merges into it pause, and for every line of work to have nothing on `development` it says
  is not fit to go out. Its migrations run in order at the one start.
- A delivery is opened from a branch cut for it at `development`'s green head,
  `delivery/<date>`, not from `development` itself. The repository deletes the head branch
  of a merged pull request, and GitHub then moves every pull request open against that
  branch to `main`: the first delivery, on 2026-12-29, was opened from `development` and
  deleted it. Cut apart, a merge into `development` while the delivery is open changes
  nothing of what goes out.
- Fit to go out is judged by what would harm in production: a migration on tables that
  hold rows, a screen that breaks. A default not yet accepted and a translation not yet
  read are named, and do not hold a delivery.
- After a delivery `development` takes `main`'s merge commit in, and every open branch
  takes `development` in.
- Nothing else is merged into `main`, but the repair of a delivery that went out red: one
  pull request against `main` that holds the repair alone, after which `development` is
  moved forward to `main`. Nothing is deployed from a red `main`, so such a delivery is not
  live until its repair is green.
- Two pull requests that pass apart can fail together: on 2026-12-29 a test that walks
  every screen and a page's new read were merged seconds apart, and neither had the other.
  The run on `development` after the last merge is what a delivery waits for.

### Documents that several branches change

Branches built side by side all write in `docs/SPEC.md`, `docs/glossary.md` and
`CLAUDE.md`, and every line two of them change is a conflict for whichever merges second.
To keep those few (the athlete's decisions of 2026-12-29):

- Write no running count of what a document or the code holds ("59 in all", "It holds 509
  terms"). The list or the table is the count, and a number every branch must raise is a
  conflict at every merge.
- A branch's risks take numbers from a range set aside for it before it starts, and are
  written in the file of its line of work under `docs/risks/`
  ([how](risks/README.md)), never in the table of section 18 of the spec, which takes no
  new row.
- A row added to a table or a list that other branches add to goes in its alphabetical
  place by its first column where the table is kept in that order, and otherwise beside
  the rows it belongs with: the same module in the table of `Sentence` fields of the
  spec's section 16, the same heading in the glossary, the same group in a test's list of
  every tool or route. Never last for being the newest: two rows added at the same last
  line are a conflict, and two added at different places are not.
- The note at the top of `docs/glossary.md` takes no more lines. Who has read which rows
  is said in the pull request, and in the risk that names the translations nobody has
  read.
- A branch's changes to `CLAUDE.md` go in together, as one commit at its end.

### Checking the reader of FIT files

```bash
uv run python -m app.ingestion.fit_check --env-file PATH   # from backend/
```

This asks Intervals.icu for the original file of each activity of the last 90 days
(`--days` says another number), reads it with our own reader and counts what agrees with
Intervals.icu, by sport. It is a real check of real training, so a person runs it, and no
test or CI run does. `PATH` is a file that sets `INTERVALS_API_KEY`; nothing else in it is
used. It only reads, opens no database and prints counts, never a value. What it found is
in `docs/SPEC.md` 7.6.

### Checking whether workouts carry a rating

```bash
uv run python -m app.ingestion.rating_check --env-file PATH   # from backend/
```

This asks Intervals.icu for the activities of the last 90 days (`--days` says another
number) and counts how many carry a rating given on the watch or there, and in which form.
It too is a check of real training, so a person runs it, and no test or CI run does. `PATH`
is as above. It only reads, opens no database and prints counts, never a value. What its
counts decide is in `docs/SPEC.md` 17, pull request 3 of the check-in, and so is what the
athlete decided on them on 2026-12-29 (the rating is not read).

### Looking at the screens without real data

```bash
cd frontend
pnpm dev:mock
```

This serves the frontend on <http://localhost:5174> with no backend behind it. A
stand-in answers with a year of invented training, so a screen can be looked at, at
phone width too, without a database, a login or anybody's real numbers. Use it for
screenshots and for anything shown to someone else.

On any page, `?server=slow` makes every read take 8 seconds, `?server=failing` fails every
read but who is logged in, and `?server=away` fails them all; a link to another screen ends
it. On the login page every password is accepted but `wrong`.

`?language=pt`, `?language=es` or `?language=en` in the address starts the mock in that language.

`?version=new` on any page shows the notice that a new version is out. The mock never looks for
one, and Reload with the same address shows the notice again.

What the rides show on **Settings** has a scene for each state, chosen in the
address: <http://localhost:5174/settings?rides=below>. Without one, a new FTP is
proposed.

| Scene         | What it shows                                                        |
| ------------- | -------------------------------------------------------------------- |
| `proposed`    | A new FTP proposed; confirmed, it is in line                         |
| `unsupported` | An estimate above the FTP that the shorter efforts do not support    |
| `below`       | An estimate more than 2% under the FTP, and too few shorter efforts  |
| `in-line`     | An estimate within 2% of the FTP                                     |
| `none`        | No ride reaches 20 minutes, and one ride still waits                 |
| `first`       | No FTP confirmed yet: the estimate is a candidate for the first one  |
| `unnamed`     | The ride of the best 20 minutes has no name, and two rides wait      |

A confirmation on the screen is kept for its scene until the stand-in restarts.

The connection on **Settings** has scenes of the history too, chosen with `history=`:
<http://localhost:5174/settings?history=first>. The two can be combined in one
address, as in `/settings?history=first&rides=below`. Without one, the history was
imported two days ago.

| Scene          | What it shows                                                       |
| -------------- | ------------------------------------------------------------------- |
| (none)         | An import finds late history, then three batches of what waits      |
| `first`        | Nothing has come in, no thresholds; an import brings 269 activities |
| `cut`          | An import, after which every batch of streams fails                 |
| `gone`         | An import finds 12 of 269 stored activities missing, and asks       |
| `sync-refused` | The last sync was refused; an import asks about 11 and lifts it     |

Each scene keeps its own state until the stand-in restarts.

The goal, the availability and the preferences on **Settings** have scenes of their
own, chosen with `inputs=`, which combines with the other two, as in
`/settings?inputs=first&rides=below`. Without one, an event is in force. The profile
goes by the same scenes: with an athlete, the bike alone in an invented time zone,
unless `sports=` (below) says otherwise.

| Scene         | What it shows                                                                                              |
| ------------- | ---------------------------------------------------------------------------------------------------------- |
| (none), `set` | An event in force, one past and one set aside; a week with limits; three days that differ; preferences set |
| `first`       | An athlete and nothing set: the base, an empty week, no day that differs, the defaults                     |
| `earlier`     | No event in force, one past and one set aside that can be taken back; one day that differs                 |
| `none`        | No athlete yet: each of the four sections says to import the history first                                 |

Each scene keeps what is saved on the screen until the stand-in restarts.

The run's and the swim's thresholds on **Settings** have scenes of their own, chosen
with `sports=`: <http://localhost:5174/settings?sports=all>. It combines with
`rides=`, `history=` and `inputs=`, as in `/settings?sports=confirmed&rides=first`;
the bike's thresholds go by `rides=`. Without one, the athlete practices the bike
alone. In every scene Intervals.icu holds a value for each of the nine.

| Scene       | What it shows                                                                                                                  |
| ----------- | ------------------------------------------------------------------------------------------------------------------------------ |
| (none)      | The bike alone: the bike's group, and a sentence on where the run's and the swim's are                                         |
| `all`       | Bike, run and swim practiced; the run's and the swim's thresholds not set                                                      |
| `confirmed` | As `all`, with the run's three, the swim's CSS and LTHR confirmed, the CSS on a half second, and a heart-rate weighting chosen |

Each scene keeps the sports saved under Profile, and the run's and the swim's
thresholds, until the stand-in restarts. With the run practiced, `all` or
`confirmed`, the Preferences section shows the day of the long run too: Thursday
with `inputs=set` or none, none with `inputs=earlier` or `inputs=first`, as in
`/settings?sports=all&inputs=first#preferences`.

The methodology on **Settings** has scenes of its own, chosen with `methodology=`,
which combines with all the others, as in `/settings?methodology=chosen#methodology`.
Five methodologies are installed. Three say what an installed file says, with a few of
its sources and invented numbers: Polarized 80/20, Norwegian and Long distance. The
other two are invented whole. Without a scene, none is chosen, but the plan scene
`double` has Norwegian chosen and `long-distance` Long distance.

| Scene          | What it shows                                                       |
| -------------- | ------------------------------------------------------------------- |
| (none), `none` | Nothing chosen yet                                                  |
| `chosen`       | Polarized 80/20 chosen, and what it holds under it                  |
| `gone`         | A methodology chosen before that is no longer installed             |
| `not-meant`    | Long distance chosen for a goal it is not meant for                 |

With no athlete (`inputs=none`, or `history=first` before an import) nothing is
chosen and a choice is refused in the server's sentence. Each scene keeps its choice
until the stand-in restarts.

The plan on **Planning** has scenes of its own, chosen with `plan=`, as in
<http://localhost:5174/planning?plan=marked>. Settings reads them too, for what is
still missing: `/settings?plan=missing`. Without one, the scene is `planned`.

| Scene             | What it shows                                                                       |
| ----------------- | ----------------------------------------------------------------------------------- |
| (none), `planned` | A plan whose week is next week: Generate again asks before it replaces it           |
| `ready`           | Nothing missing and no plan: Generate makes one                                     |
| `missing`         | A sync too old and no FTP, and no methodology while the methodology scene has none  |
| `refused`         | Nothing missing and no plan; Generate is refused with the sentence of a failed week |
| `marked`          | A week above its target, a phase with no possible week, thresholds and file changed |
| `begun`           | The plan's week is the running one, with no event; next week is not planned         |
| `no-athlete`      | Nothing has come in yet                                                             |
| `under-way`       | This week under way: Adapt the rest of this week, and a History with its reasons    |

Each scene keeps its plan until the stand-in restarts.

The **Calendar** reads the same scenes for what is planned on it, as in
<http://localhost:5174/calendar?plan=marked>; under `ready` nothing is generated.
Every planned session that it or Planning shows has a page. The Over-unders of the
`marked` scene's own week has targets of two kinds, and so no workout text.

Readiness, the line above the Calendar's today, has scenes of its own, chosen with
`readiness=`, which combines with the others, as in
<http://localhost:5174/calendar?readiness=red>. Planning's weekly report reads it
too. Without one, the scene is `green`.

| Scene           | What it shows                                |
| --------------- | -------------------------------------------- |
| (none), `green` | No signal outside the usual range            |
| `amber`         | Resting heart rate flagged                   |
| `red`           | HRV and resting heart rate flagged           |
| `not-enough`    | Not enough data yet: no signal can be judged |
| `no-recent`     | No wellness data for today or yesterday      |
| `yesterday`     | Amber, judged on yesterday: sleep flagged    |

Publishing has scenes of its own, chosen with `publish=`, which combines with the
plan scenes, as in <http://localhost:5174/planning?publish=replaced>. The page of a
planned session reads it from its own address,
`/calendar/planned/<id>?publish=other-length`. Without one, the scene is `on`.

| Scene          | What it shows                                                                      |
| -------------- | ---------------------------------------------------------------------------------- |
| (none), `on`   | Writes on and nothing published: Publish sends the window, then nothing is left    |
| `off`          | Writes off: no button, and a publish is refused with the server's sentence         |
| `replaced`     | This week published, one session changed since; two events of a replaced week      |
| `other-length` | Everything published; Intervals.icu read each Long intervals as 5 minutes shorter  |

What a publish sent is kept for its scenes until the stand-in restarts.

The weekly report on **Planning** has scenes of its own, chosen with `report=`, which
combines with the plan scenes and with `readiness=`, as in
<http://localhost:5174/planning?report=made>. Without one, the scene is `generates`.

| Scene               | What it shows                                                                                       |
| ------------------- | --------------------------------------------------------------------------------------------------- |
| (none), `generates` | The week judged above its target, a template advancing, an FTP proposed; "Generate from the report" |
| `made`              | The week after it was generated from this report; Made from says what the rules changed             |
| `begun`             | The week after it is planned and has begun                                                          |
| `passed`            | The week after it is under way and was never generated                                              |
| `no-methodology`    | No report: no methodology chosen                                                                    |
| `not-generated`     | No report: the week to judge was not generated                                                      |
| `not-written`       | No report yet: "Write it now" writes one                                                            |
| `changing`          | The run stores a newer report at the press, and Generate waits for a second press                   |

A Generate sent the report shown makes its week from it, and the scene then says
`made`. Each scene keeps its report until the stand-in restarts.

**Adapt the rest of this week** has scenes of its own, chosen with `adapt=`, beside
the plan scene whose week is under way, as in
<http://localhost:5174/planning?plan=under-way&adapt=red-move>. Without one, the
scene is `nothing`.

| Scene             | What it shows                                                          |
| ----------------- | ---------------------------------------------------------------------- |
| (none), `nothing` | Nothing found, nothing to adapt                                        |
| `closed-day`      | Today's session stands on a day with no window: the week made again    |
| `red-move`        | Readiness red: today's key session moves; yesterday's, not done, waits |
| `red-ease`        | Readiness red: the next key session becomes an easy ride               |
| `made-up`         | Yesterday's key session not done: marked skipped and made up           |
| `dropped`         | Yesterday's key session not done, and dropped: no day can take it      |
| `refused`         | As `red-move`, and Apply is refused: the week is not as previewed      |

Under `red-move`, `red-ease` and `refused` readiness is red on every screen that
says it, whatever `readiness=` says. The stand-in's rules are its own and thinner
than the server's, and its sentences are the server's. A change applied under one
scene stays under the others until the stand-in restarts.

## The README's screenshots

The images under `docs/images/` are made from the mock, never from real data, by
`frontend/scripts/screenshots.mjs`. From `frontend/`:

```bash
pnpm screenshots                                    # every image
SHOTS=coach-draft,calendar-month pnpm screenshots   # only those named
```

It needs Google Chrome installed; `CHROME` names another path to it. It starts the
mock on port 5179 by itself and writes `docs/images/`. The mock follows the clock,
so the images show the day they are made.

## Database migrations

From `backend/`, with `DATABASE_URL` set or a `.env` at the repository root:

```bash
uv run alembic upgrade head
uv run alembic revision --autogenerate -m "describe the change"
```

A test fails when the models and the migrations describe different schemas.

## Layout

```text
backend/        FastAPI application, tests, migrations (backend/app/db/migrations),
                and the methodology files (backend/app/methodology/files)
frontend/       React and TypeScript application
docs/SPEC.md    the specification: source of truth
```

## Rules for this repository

- This repository is public. Never commit secrets, personal data or health data.
- Every training number comes from deterministic, tested code (decisions D1 and D2).
- No paid services. The one paid thing is the coach's model API, from the athlete's
  own credits (spec 1.4).
