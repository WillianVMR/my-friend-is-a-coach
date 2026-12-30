# CLAUDE.md

## The specification

`docs/SPEC.md` is the source of truth. Read it before changing behavior.

- Section 2 is the decision log (D1 to D26).
- Section 17 defines the stages and their acceptance criteria.
- Section 18 lists risks and open items.

`README.md` is the product's page for athletes and holds no developer material. That
lives in `docs/`: `running-locally.md`, `development.md`, `using-it.md`, `coach.md`
and `deploy.md`. The screenshots under `docs/images/` are made from the mock by
`frontend/scripts/screenshots.mjs` (`pnpm screenshots`) and are never taken from
real data.

## Project rules

- Every derived training number comes from deterministic, tested code: targets in
  watts, paces and beats, lengths, loads, zones, categories, a week's totals, fitness
  and the checks. The coach may choose a session's structure (sessions, days, times,
  sports, steps, intensities as shares of the thresholds, titles and purposes) and,
  inside limits the code checks, a brief's numbers; the model's arithmetic is never
  trusted, and every number it is given back is the code's (decisions D1 and D2, as
  rewritten in step C4 of the coach, 2026-12-11).
- This is a public repository with a zero budget for its infrastructure. Never
  commit secrets, personal data or health data. Do not add paid services. The one
  paid thing is the coach's model API, paid from the athlete's own credits, which
  the athlete decided on 2026-12-08 (spec 1.4, D10).
- The libraries in spec section 5.2 are proposals. If you want something different,
  or need a dependency that is not listed, say why and ask first.
- Statements marked **Verify** in the spec are unconfirmed. Do not build on one
  without testing it. When you confirm or disprove one, update `docs/SPEC.md`.
- If the spec is ambiguous or you think it is wrong, stop and ask instead of guessing.
  If a decision changes, update the spec in the same commit.
- Write tests with the code, not after.

## Commands

### Run

```bash
docker compose up            # db :5433, backend :8000, frontend :5173
```

Needs a `.env` at the repository root (copy `.env.example`;
`docs/running-locally.md` explains the two secrets). Open <http://localhost:5173>.
The backend container runs `python -m app.db.migrate` on start, as production does.

### Backend (run from `backend/`)

```bash
uv run pytest                      # all tests; needs PostgreSQL: docker compose up -d db
uv run pytest -m "not db"          # tests that need no database
uv run ruff check .                # lint
uv run ruff format .               # format (CI runs: ruff format --check .)
uv run mypy                        # type check, strict
uv run alembic upgrade head        # apply migrations
uv run alembic revision --autogenerate -m "message"   # new migration
uv run python -m app.auth.cli      # print a PASSWORD_HASH line (NAME: an ACCOUNTS entry)
uv run python -m app.ingestion.check  # real calls to Intervals.icu; prints no personal values
uv run python -m app.ingestion.check --positions --env-file PATH  # real reads of Intervals.icu: whether positions come, counts only
uv run python -m app.ingestion.fit_check --env-file PATH  # real reads of Intervals.icu: our FIT reader against it, counts only
uv run python -m app.ingestion.garmin_check --env-file PATH  # real reads of Garmin and Intervals.icu, counts only; the owner's Mac alone
uv run python -m app.ingestion.rating_check --env-file PATH  # real reads of Intervals.icu: whether workouts carry a rating, counts only
uv run python -m app.publishing.probe # real reads of Intervals.icu: the preview of spec 14.2
uv run python -m app.publishing.look  # real reads of Intervals.icu: our events' form, counts only
uv run python -m app.words.export  # writes frontend/mock/words.json from the catalogs of words
uv run python -m tests.planner.reference --show   # the sixteen athletes' reference weeks, for a person to read
uv run python -m tests.planner.reference --write  # writes the sixteen fixtures anew (spec 11.3)
```

The probe writes on the athlete's own calendar when it is given `--send`, with a
run or with `--clean`: see its rule under "How the code is organized". The look
never writes; it is run by a person, like the probe's preview (same place).

The history backfill of a development database runs through Compose, which pins the
local database, and prints counts only:

```bash
docker compose exec backend python -m app.ingestion.backfill
docker compose exec backend python -m app.athlete.check    # ours against Intervals.icu's, as counts
docker compose exec backend python -m app.athlete.grade_check  # grade factor variants, read-only, counts
docker compose exec backend python -m app.athlete.speed_check  # critical speed's two ways, read-only, counts
docker compose exec backend python -m app.athlete.css_check   # the CSS from laps, read-only, counts; needs laps
docker compose exec backend python -m app.athlete.zones_check  # the ways to count the time in each zone, read-only, counts
docker compose exec backend python -m app.athlete.climbs_check  # what the rule of the climbs finds, read-only, counts
docker compose exec backend python -m app.ingestion.conditions_check  # which fields hold a temperature or an altitude, read-only, counts
```

The real-call check of the coach's provider, which prints no key and no reply (spec
15.5). It asks three made-up questions, each only when the one before held: the
first a fixed tool; the second the coach's real instructions with the coach notes of
the first installed methodology that has them, a puzzle to make the model think and
a made-up week tool; the third the same instructions and the real tools, asking for
a draft of a week's brief, `get_brief_options` and `propose_brief` answered with
made-up results and nothing run. It prints counts, timings, stop reasons, model
names, the names of a draft's parts and yes or no, never text or an argument's
value, and exits 0 when all three held, 1 when any did not, 2 when no provider or
key is set. It is a real, paid call: run it only on the athlete's yes for that run.
`--sessions` asks the sessions questions in place of the second and third,
`--changes` (step 9 of stage 4) a change of a made-up week through the editor's
commands, and `--activity` (pull request 4 of the check-in) what a made-up activity
with a check-in says, answered by `get_activity` alone.

```bash
docker compose exec backend python -m app.chat.check
```

### Frontend (run from `frontend/`)

```bash
pnpm test                          # Vitest, single run
pnpm lint                          # oxlint, warnings fail
pnpm format                        # Prettier (CI runs: pnpm format:check)
pnpm typecheck                     # tsc -b
pnpm build                         # type check and production build
pnpm dev:mock                      # :5174, no backend: a stand-in answers with invented data
```

CI (`.github/workflows/ci.yml`) runs lint, format check, type check and tests for
both sides on every push.

## How the code is organized

- `backend/app/` follows spec 5.3: one package per area. `main.py` holds
  `create_app()`; run it with `uvicorn app.main:create_app --factory`.
- Settings come from environment variables only (`app/settings.py`). Secrets are
  `SecretStr`; do not log them or echo them in errors.
- SQLAlchemy 2, synchronous, with psycopg 3. Primary keys are UUIDv7 generated by the
  application. Every table carries `athlete_id` directly or through its parent
  (spec 6).
- Database tests use a real PostgreSQL, never SQLite. A run drops and recreates the
  database in `TEST_DATABASE_URL`, whose name must end in `_test`, migrates it once
  and empties every table before each test (`migrated_database`). A test that
  upgrades or downgrades is marked `fresh_schema`: it gets a schema migrated for it
  alone, and the next test migrates again; unmarked, a migration fails the test.
  `tests/db/test_migrations.py` fails when models and migrations drift apart.
- When two sessions build in parallel, each runs its tests on a database of its
  own, named on the command line by `TEST_DATABASE_URL` (the name must end in
  `_test`), because a run of the suite drops and recreates its database. Never set
  it in `.env`. No test has a test database's name written in it: it reads the
  name from that URL.
- Host-side commands that touch a database (`uv run alembic ...`, scripts) use
  `DATABASE_URL` from `.env`. Check which host it names before running one, or run
  it through Compose, which pins the local database. Production changes only by a
  merge to `main`; never run a migration or a write against it from a working tree.
  The settings refuse a remote database unless `ALLOW_REMOTE_DATABASE=true`, which
  only the production image sets. Do not set it in a working tree to get past that.
- The sync (`app/ingestion/sync.py`) must stay idempotent: the same data twice writes
  nothing. "Changed" means a stored field differs, not the raw record.
- A sync asks from 14 days before the last sync that succeeded, so a late one loses
  nothing (spec 7.2). Over more than 14 days it is held to its own guard on
  deletions (more than 10 and more than a quarter of what is stored for its
  window), and a refused sync is remembered as the last failed attempt, in words
  (`last_error`) and as data (`last_refusal`). Do not give the sync a way to accept
  deletions: that is the history import's.
- Garmin is reached only through `app/ingestion/garmin.py` (spec 7.5, 7.8). The Garmin job
  asks for the day's token and fetches with it.
  - Garmin's data is read only through `GarminReads`: the fields it names and nothing else
    of an answer, one request a second, never sent again.
  - `app/ingestion/garmin_tries.py` alone writes `garmin_try`: at most one request in 23
    hours, the row committed before the request.
  - The key is the owner's. On the server it is `GARMIN_API_KEY`, from the environment
    only. Never set it in a working tree. Never work around a refusal of Garmin's.
  - `python -m app.ingestion.garmin_check` reads the key from the owner's Mac keychain
    (`app/ingestion/keychain.py`) and from nowhere else. It asks for real training: a person
    runs it, never a test, CI or you.
  - The Garmin job answers 204 whatever Garmin answered, and 500 for a fault of ours. The
    sync job asks Garmin nothing.
  - Only `app/ingestion/garmin_token.py` reads or writes `garmin_connection`: the day's
    token, sealed under its own purpose (`garmin_token`).
  - Only `app/ingestion/garmin_fetch.py` writes `garmin_fetch`, and a run erases and hides
    nothing and marks nothing as gone. But for a file too large, or one that came and cannot
    be read, no workout is given up on Garmin's first answer, whatever it was: only once runs
    stopped at it on three different UTC dates and at least 48 hours from the first to the
    last. A fault of our own storing never counts toward it.
  - The kept token is thrown away the moment Garmin answers with a limit or a refusal, before
    anything else of the run, and nothing asks Garmin before the next day's request.
  - A test that calls the Garmin job replaces `app.state.ask_garmin` and
    `app.state.open_garmin` with a stand-in (`tests/ingestion/fake_garmin.py`); without that
    the call, and then the test, fails.
- FIT files are read only through `app/ingestion/fit.py` (spec 7.6), the one module that
  imports `fitdecode`.
  - Positions are never read from a file.
  - The files of the tests are written by `tests/ingestion/fit_files.py`, never taken from a
    real recording.
  - The check, `python -m app.ingestion.fit_check`, asks for real training: a person runs
    it, never a test, CI or you.
- An activity has an origin, `intervals`, `file` or `garmin` (`app/ingestion/origin.py`,
  spec 7.7, 7.8).
  - Whatever asks Intervals.icu about activities, or marks them as gone, takes only
    `Activity.origin == INTERVALS`.
  - A file's recordings are stored only through `store_recording`
    (`app/ingestion/recordings.py`). The file, its name and its positions are never kept.
  - The laps of an upload are stored and never read for the CSS (R457).
  - Only an upload can be erased, by `DELETE /activities/{id}`. An activity of
    Intervals.icu never is.
  - A Garmin workout is stored only through `garmin_take.take_file`, and only one `wanted`
    answered: a workout that stored training already covers is never downloaded. Training
    known to hold no recording covers nothing.
  - A Garmin workout is hidden, never erased, so a fetch does not bring it back. A stored
    activity marked deleted covers nothing: a workout deleted at Intervals.icu comes back
    from Garmin.
  - Whether stored training covers a Garmin workout is `garmin_take.sort_out`'s alone: it is
    not known to hold no recording, and it shares enough time (`dedup.share_enough`) or starts
    within 5 minutes and shares some. Change the rule for copies and you change what is
    downloaded.
  - "Known to hold no recording" is `streams.without_recording` alone: its streams were
    refused, or were read and none is stored. A recording not asked for yet is not known to
    hold none. What is downloaded from Garmin and which copy counts both read it, so
    whatever writes `streams_error`, `streams_fetched_at` or a channel changes both.
  - A file is read, for an upload and for a fetch, through `reading.read_file`
    (`app/ingestion/reading.py`), under its one lock and limit.
- `wellness_day.from_garmin` says which values Garmin filled. Only `garmin_days.fill_days`
  writes a value of Garmin's, never over one of Intervals.icu's, and only the kinds in
  `FILLED`. A sync takes a kind back whenever Intervals.icu sends a value for it.
- The history backfill (`run_backfill`) is the sync's reconciliation over a longer
  window. Old activities never get an upsert of their own. It marks as deleted only
  as many as it was told to accept (`accept_deletions`; `confirm_deletions` on the
  route, `--accept-deletions` on the command), and from the screen that count is
  the one the athlete saw and accepted: only the question's accept button sends
  `confirm_deletions`. Do not give the import a way to accept without a count.
- An empty record (a Strava stub) still names its activity: a stored one it names
  is left exactly as it is, deleted or not, and is not missing.
- A refusal over deletions answers with a code and its counts: `RefusedOverDeletions`
  and its handler, registered in `main.py`. The other 409s of the sync routes stay
  a sentence. The job answers with a status and no body because it catches the
  exception before the handler does.
- `POST /sync/backfill` rebuilds the loads and then the daily series before it
  answers, and computes no numbers: those stay with `POST /sync/streams`.
- Streams (`app/ingestion/streams.py`) are fetched one activity per transaction, in
  batches bounded in number and time: the host may cut a long request, and nothing
  runs in the background. There is no cursor; `activity.streams_fetched_at` being
  empty is what "still to fetch" means. Only the channels in `CHANNELS` are stored,
  and positions never are. A channel's bytes are written and read by
  `app/ingestion/encoding.py` (float64, NaN for a missing sample).
- A pool swim's laps (`app/ingestion/laps.py`, spec 7.2) are fetched as the streams
  are: one swim per transaction, a bounded batch, no cursor; `activity.laps_fetched_at`
  and `activity.laps_error` both empty is what "still to fetch" means. Only pool swims
  that count, by the one rule in `app/ingestion/sport.py` (`POOL_SWIM`) that the
  probe `check --laps` reads too. They run wherever the streams' pass runs, and in
  `POST /sync/streams` only in what the streams left of the batch's time. They are
  stored as Intervals.icu gives them (`activity_lap`): its sets and rests, never its
  lengths, a distance sometimes missing. The same laps twice write nothing; laps
  that differ replace the swim's rows whole. The CSS proposed from laps reads them (`app/athlete/css_laps.py`).
- Copies of one workout (`app/ingestion/dedup.py`, spec 7.3): the rules are a pure
  function of stored fields, applied to the athlete's whole history at the end of
  every reconciliation, and they write only what differs.
  After the athlete's choice, a copy that holds a recording comes before one known to hold
  none (`streams.without_recording`); one not asked for yet ranks as holding one.
  Anything that sums or
  ranks activities filters on `Activity.counts` (canonical and not deleted), never on
  `deleted_at` alone.
- The athlete's choices about copies (`dedup_choice`) are an input to those rules,
  not an exception around them. The pass reads them and never writes them; only
  `POST /activities/{id}/dedup` does. Whatever marks copies outside a
  reconciliation takes `hold_the_sync_lock` first, and rebuilds `daily_load`
  afterwards.
- The athlete model (`app/athlete/`, spec 8): formulas are pure functions in plain
  Python (`power.py`), and each choice the spec left open is marked next to the code
  with the measurement that settled it. Change what normalized power, the power
  curve, a stream check, the time at each heart rate (`heart.time_at_heart_rate`),
  the time at each power or at each speed (`zone_time.time_at_power`,
  `time_at_speed`, their two windows included), the grade factor (`grade.py`) or a
  run's best efforts (`run_curve.py`) returns and you must raise `MODEL_VERSION` in
  `compute.py`, which makes every activity due again (it is 7). The load is not
  among them: a changed load formula needs no new version, because the rebuild of
  the loads brings every stored load in line. A run's and a swim's load are pure
  functions in `paced.py` and read no stream; a run's distance there is the one
  `load.load_distance` gives, times its grade factor where it holds one of the
  current formulas (`load.factor_used`), so a factor of older formulas is never
  read. The heart-rate load is
  `heart.py`: the pass stores the seconds at each whole heart rate
  (`activity.hr_time`, packed by `encode_hr_time`) for every activity with a time
  and a heart-rate stream, whatever its sport, and every heart-rate load is worked
  out from that (`hr_load`), never from the streams again. Its weighting is one of
  the two published constants (`WEIGHTINGS`), chosen in the profile; no test,
  comment, commit or document may say which one is the athlete's or that one fits.
  A run's grade factor (`grade.py`, spec 8.3) is stored by the same pass
  (`activity.grade_factor`) for a run outdoors with a time, a distance and an
  altitude stream. How a descent counts and the window (`DESCENTS`, `WINDOW_M`)
  were settled by the measurement `python -m app.athlete.grade_check` and accepted
  by the athlete, with the counts next to them: read-only, counts only, and it
  names only columns every revision since 0006 has, reading Intervals.icu's fields
  from `raw`, since the copy it is run on may be far behind. Intervals.icu's `gap`
  is kept as sent (`activity.intervals_gap`) and read as metres per second (R349).
  What reads the factor goes through `factor_used`: a run's load, its pace and
  grade-adjusted pace (`load.run_paces`, on its page and the coach's
  `get_activity`), the data check (`check.grade_adjusted_comparisons`) and a key
  run's work, whose speed is multiplied by `grade.cost_ratios` second by second
  (`app/adaptation/reads.py`).
  A run's best efforts from 3 to 30 minutes (`run_curve.py`, spec 8.3) are stored
  by the same pass as curves of kinds `run_distance` and `run_distance_flat`, as
  recorded and flat-equivalent, for a run outdoors; on the clock, a pause counting
  as time. The threshold pace proposed from critical speed (`critical_speed.py`)
  takes which efforts feed it as an argument, proposes only a faster pace, and
  reads the athlete's way (`WAY`, the flat-equivalent efforts of every outdoor run,
  decided by the athlete). `critical_speed.evidence` and
  `thresholds.threshold_pace_assessed` read it from the stored curves, as
  `ftp_assessed` does the FTP; the proposals' route and taking it as `estimated`
  both go through it, and a pace is taken only under `MAY_BE_TAKEN`. `stored_runs` is
  the one read of the runs' stored curves, for the proposal and for `GET /stats/pace-curve`,
  and `pace_over` the one place a distance over a time becomes a pace. The route
  sends paces in whole seconds per km, never the critical speed. The fit's limits,
  the 2% margin and a first pace taken with none in force were accepted by the
  athlete on 2026-12-21, as built; the local history could not try them, so the
  first real proposals come from production. The band of the way not chosen and
  the stream's hole and fall stay proposed. `python -m app.athlete.speed_check`,
  built like `grade_check`, measures them.
  The swim's CSS proposed from laps (`css_laps.py`, spec 8.4) is the CSS test's
  formula on the fastest work laps of exactly 400 m and 200 m of the pool swims,
  worked out by `pace.css_from_test_times` and nowhere else, behind guards on how
  far apart the two paces are. `css_laps.evidence` and `thresholds.css_assessed`
  read it from the stored laps; the route and taking it as `estimated` go through
  it, under `css_laps.MAY_BE_TAKEN`. Its guards (2% and 12%) and its 2% margin
  were accepted by the athlete on 2026-12-21, as built; they are still the writer's
  own arithmetic, not sourced, and nothing real was measured before the deploy.
  `python -m app.athlete.css_check` measures them on a database that holds laps
  (the local copy holds none).
  Numbers are computed by a bounded pass like the streams, never inside a request
  for something else. A read may work out what follows at once from stored numbers
  and cannot be stored for good: ramp, a difference, the athlete's power curve
  (`curve.py`), which is the best of the rides' stored curves over periods that end
  today, and the data check's loads and days on Intervals.icu's FTP, threshold
  pace and heart rates.
- The time at each power and at each speed (`app/athlete/zone_time.py`, spec 8.1) is stored
  by the same pass: `activity.power_time` for a ride with measured power, at any recording
  rate, and `activity.speed_time` for a run with a speed stream, packed by `encode_samples`.
  `GET /stats/distribution` reads the two columns, and nothing else does; no load reads them.
  - Which seconds of a recording count is `heart.counted_seconds` alone, for these two and
    the time at each heart rate.
  - No threshold is stored in them. The zones are worked out when read, by
    `app/adaptation/intensity.py`, which asks the planner's `zone_of` and writes no boundary.
  - Power's 30-second window was kept by the measurement `python -m app.athlete.zones_check`
    (read-only, counts only, a person runs it), with the counts next to it. Pace's, none, is
    unmeasured (R520).
- Readiness (`app/athlete/recovery.py`, spec 8.7) is one pure function of the
  wellness days, worked out when the Calendar is read and stored nowhere. Its
  numbers and its sentences live there and nowhere else. The frontend shows the
  server's state, sentence and label and works out none. Since step 10 of stage 4
  `get_week` copies the Calendar's readiness for the week that holds today, the
  verdict and which signals are flagged, never a value (the athlete's pick 1a).
  - A day's lines are functions of their own there, `lines_on`, and `states_of` judges from
    them alone. The Calendar's readiness and `GET /stats/wellness` both read them, so a flag and
    its lines cannot disagree: never work a line or a flag out anywhere else.
  - The sentences Statistics says of any night live there too (`SLEEP_FLAGGED_ON_A_NIGHT`,
    `TOO_FEW_RECENT`).
- The load of an activity (`app/athlete/activity_load.py`, spec 8.5) is derived:
  a ride's from the stored normalized power, the moving time and the FTP of its
  day; a run's or a swim's from the moving time, the distance and the threshold
  pace of its day, the run's threshold pace or the swim's CSS; a heart-rate load
  from the stored time at each heart rate, the LTHR and maximum heart rate of its
  day, the resting heart rate of its day's wellness record and the athlete's
  weighting. One load of ours per activity: a ride with power
  (`a_ride_with_power`: measured power or a normalized power of ours) has its load
  from power or none; any other activity takes, of a load from pace and a
  heart-rate load in that order, the first on the athlete's own thresholds, else
  the first on Intervals.icu's (`_worked_out`). It is rebuilt whole, for every
  activity, and written only where one of `_COLUMNS` differs (the load, the FTP,
  the threshold pace or the three heart rates behind it, and whose); never set
  anywhere else, and the pass in `compute.py` no longer sets it. A row holds at
  most one of `load_ftp`, `load_pace` and `load_hr_source`. Which threshold a load
  uses is decided in `app/athlete/load.py` (`load_ftp`, `load_pace`,
  `load_heart_rates` with `heart_rate_sport`) and nowhere else: the athlete's own
  as it holds on the activity's day, else the one Intervals.icu recorded on the
  activity (`intervals_ftp`, `intervals_threshold_pace`, a speed in m/s, spec R49
  keeping the run's unit **Verify**; `intervals_lthr` and `intervals_max_hr`, a
  pair used whole, never one of each). Heart rates are the bike's for an outdoor
  ride and any other sport, the run's for a run, the swim's for a swim. No
  weighting, or no resting heart rate that day, means no heart-rate load of ours.
  The order is
  numbers, loads, daily series. Whatever changes an input of a load runs the
  rebuild, then the daily series; a changed threshold, ours or Intervals.icu's,
  makes no activity due again (`_MODEL_INPUT_FIELDS` in `app/ingestion/sync.py`). The
  rebuild waits for one that is running and reads the thresholds once it holds
  the lock: do not make it skip like the daily series does.
- The stream checks (`app/athlete/quality.py`, spec 7.4) are pure functions of one
  recording's samples. Each limit is a default with the count that settled it next
  to it. The pass in `compute.py` runs them on every activity that has streams and
  is the only thing that writes `activity_flag`, and only where it differs.
  - Only a power spike changes a number: it counts as zero watts in the power
    curve (`without_spikes`). Normalized power and load keep the samples as
    recorded, because the load is what spec 8.8 holds against Intervals.icu's.
  - A heart-rate dropout and a gap only mark. The heart-rate load leaves out a
    sample missing or below 30 by its own rule (`heart.py`), flagged or not; do
    not make a flag change a number.
  - A heart rate that stays on one value is not a dropout: the data cannot tell a
    stuck sensor from a steady heart.
  - What a kind of flag is left out of is said in `LEFT_OUT_OF`, and the screens
    repeat it; they decide nothing about a flag.
- `daily_load` (`app/athlete/daily.py`, spec 8.9) is derived and never updated piece
  by piece: it is rebuilt whole from the activities that count and written only
  where it differs. Do not add code that edits a day on its own. A ride brings
  our load when the current formulas produced one, Intervals.icu's otherwise; ours
  uses the FTP of its day, which may be the athlete's own. A run or a swim brings
  ours whatever the formulas' version, but only when it was worked out with the
  athlete's own threshold (`load_pace_source` is `ours`), and Intervals.icu's
  otherwise: one on Intervals.icu's threshold is stored, compared and shown, never
  counted (the athlete's decision of 2026-12-07, spec 8.5). A heart-rate load of
  ours is brought only on the athlete's own LTHR and maximum heart rate
  (`load_hr_source` is `ours`) and from a time at each heart rate of the current
  `MODEL_VERSION`. That choice is made in `app/athlete/load.py` (`load_brought`,
  which takes `pace_source` and `hr_source`) and nowhere else: whatever shows, sums
  or counts a load asks it (`count_load_sources` repeats its condition in SQL, so
  change both), so a week on the Calendar is the days behind its fitness.
- The Calendar's route (`app/api/calendar.py`, spec 4.1 and 16) reads a few columns
  and writes nothing. It answers a period in whole weeks, and where a week starts
  is decided in `app/athlete/week.py` alone: the frontend asks for a month or a day
  and never works out a week. The one place a screen lists days is a generated
  week on Planning (`src/pages/planning/WeekSection.tsx`), which steps a day at a
  time from the first to the last day the server gives: it decides no start. What a week adds up to is worked out when read, from
  the activities in the same answer that count, and is not stored. A copy set
  aside is listed, marked, and left out of the sums.
- An event's race day (`app/api/race_day.py`, spec 10.6, step B2 of stage 5) is
  worked out when read by `app/planner/race.py` against the thresholds in force on
  the athlete's today, and stored nowhere; it is no session of the week. Only an event
  in force has one; anything else is not found with one sentence. Its fields carry
  their units in their names, and `race_day_answer` is the one place that turns the
  planner's `RaceDay` into words: the route and the coach's `get_race_day` both use it,
  and the examples are made by it. The Calendar's days list their events (`state`
  says whether one has a race day), so the frontend compares no dates.
- A race day's legs are published from the read (spec 14.2, step B2 of stage 5, part
  2): the Publish there is works each race day in the window out as the route does
  (`app/publishing/legs.py`), decides in `decide_race.py`, pure, and sends the legs
  after the sessions under the same lock and switch. `race_leg_published` holds what
  was SENT of each leg (the event's id, `external_id`, day, sport, names, hash, when),
  never the race day's numbers, and only the publisher writes it. Nothing that reads
  planned sessions reads it.
- The Calendar carries what is planned too (spec 4.1, step 12): the generated weeks
  only, read through `store.generated_weeks`, each as its newest plan stored it. A
  week's planned figures are worked out when read from the sessions that stand in
  the same answer; a skipped one is listed, marked and left out. Its intensity is
  set against the target of the methodology file the plan was made with when the
  installed file has the same hash; otherwise the shares come alone with the reason
  (`NO_TARGET`). The verdict is the server's (`verdict`): the frontend puts it in
  words and compares nothing. Nothing pairs a session with an activity.
  `PlanSession` lives in `app/api/planned.py` because the plan's routes read the
  Calendar's period rules (`app/api/calendar.py`), so the Calendar cannot import
  `app/api/plan.py` back. A Generate changes the Calendar, so `showGenerated`
  (`src/api/plan.ts`) asks for every period of it again, for every planned session,
  and for what a publish would do.
- A leg of a brick on the screens (spec 4.1, 4.2): the card says "Brick 1 of 2",
  a generated week on Planning holds a brick's legs under one line naming it and
  says each brick left out with the server's sentence, and a leg's page says its
  place. Each reads the server's `brick` and `left_out` alone, never a start or a
  sport, and numbers nothing itself.
- A double threshold day on the screens (spec 4.1, 4.2): the card says "Double
  threshold 1 of 2" (its own class, `doublePlace`, which wraps inside a month's
  card), a generated week on Planning holds its two sessions under one line,
  "Double threshold day", and says each double day left out after the bricks'
  with the server's sentence, and a session's page says its place. Each reads
  the server's `double` and `doubles_left_out` alone, never a category, a start
  or a sport; the words are `planWords.doubleDay` and `doubleDayWords`, said through
  `planning/words.ts` (`doublePlaceNow`, `doubleSentenceNow`,
  `doublesLeftOutSentenceNow`). The Calendar says
  no double day left out. `double` is worked out when read by `double_of`
  (`app/api/planned.py`) over the key sessions of its day that stand, by the
  planner's `double_days`, only when the plan's file is installed with its hash
  (`installed_phase`); a History entry's session answers null, as its `brick`.
- A heart rate ceiling on the page of a planned session (spec 4.1, 9.5) is said
  under its step, once under a repeat when its steps share it, from the
  server's `hr_ceiling` alone: with beats, "Heart rate at or below 155 bpm (5
  beats below LTHR)."; without, "Heart rate at least 5 beats below your LTHR."
  and a link to confirm the sport's LTHR in Settings. The page works out no
  beats.
- A week's shares of time in the zones are judged in `app/planner/shares.py` alone:
  `W-DIST` and the Calendar both ask `shares_against`, so the validator and the
  screen cannot disagree. Change the rule there.
- The workout text (`app/publishing/text.py`, spec 14.3) is a pure function of a
  planned session. `percents` is shared with the route of a planned session
  (`GET /plan/sessions/{id}`), so the page and the text never round apart. A
  template added to a shipped file fails `tests/publishing/test_text.py` until
  its text is written there. A run's step is `- 3m 3:54/km-4:05/km Pace`, a swim's
  `- 400mtr 1:33/100m-1:38/100m Pace` (or a duration in place of the distance), the
  faster end first; `percents` refuses a step against `css`. A ride's text must
  stay as it was. That route answers steps against every anchor: a pace's target
  in whole seconds, the faster end first, `percent` null against `css`, and
  `metres` for a swim step by distance; a ride answers as before. A heart rate
  ceiling adds nothing to the text or to the event (spec 14.2, 14.3): the
  route gives it as the step's `hr_ceiling`, and the page says it under the
  step.
- Matching planned with done (`app/adaptation/`, spec 13.1) is a pure function of
  stored fields (`matching.py`), worked out when read and stored nowhere: no table,
  no pass, nothing to keep in step with an edit, a copy or a load. The read
  (`reads.py`) takes the standing sessions of each generated week's newest plan
  and the bike, run and swim activities that count, widens the period by three
  days on each side (`REACH_DAYS`: a session's answer can turn on a day three
  away), matches it whole and answers only the period, so a week read alone is
  that week cut out of a month. An activity's load is `load_brought`'s, never
  chosen here. The tolerances, 0.80 and 1.20, live in `matching.py` alone.
  The match reaches the screens through one module, `app/api/matched.py`: the
  Calendar, the page of a planned session and the page of an activity read it
  there, with the route's clock for today, and nothing else works out a ratio or a
  class (a ratio is rounded where the answer is made). The frontend shows the class
  in one fixed word and works out none. Since step 10 of stage 4 the coach's tools
  copy the match from the same answers: `get_week` from the Calendar's, and
  `get_planned_session` and `get_activity` from the pages' reads, called with the
  clock. The coach also meets it in the editor: `read_week` reads the week's trained
  sessions once (`Editing.trained`), and only `WriteSessions` refuses to remove
  one (`trained_session`, R265).
  The work of a key session is measured by one pure function,
  `app/adaptation/measured.py` (no database, no clock; its rules and constants,
  `PAUSE_OVER` and `CEILING_OVER_SHARE`, are there), when the session's page is read
  (`session_done` in `matched.py`) and when its activity's recording is read
  (`recording_work`, there too), besides the weekly rules' own read: not on the
  Calendar, not with the activity's detail, not in a pass. Nothing of it is stored. Its
  channels are read in one query (`reads.channels`), and for the session's page only
  once every case before them has passed. Whether and how a session is measured is
  decided in one place, `reads._decided`, behind two doors: `key_work`, which reads the
  channels, for the page and the weekly rules, and `key_work_laid`, which takes channels
  already read, for the recording; the cases' fixed
  sentences live in `matched.py` (`WORK_UNMEASURED`, `CEILING_UNCHECKED`), and the
  shares are rounded there. The frontend shows the server's seconds, shares and
  verdict and works out none. Since step 10 of stage 4 `get_planned_session` copies
  it from the page's read with the clock, the page's `rest` named `missing_seconds`.
  The weekly rules (spec 13.2) are pure functions in one module,
  `app/adaptation/weekly.py`, which holds every number of them (`BELOW`, `ABOVE`,
  `BELOW_RANGE_HOLDS`, `RUN_WEEKS`) and each rule's id with its one fixed sentence;
  a sentence holds no number of the athlete's. Their read (`reads.adaptation`)
  writes nothing and reads each input as what reads it already does
  (`key_sessions_planned`, `reference_inputs`, `matches`, `key_work`,
  `ftp_assessed`, and since step A6 of stage 5 `threshold_pace_assessed` and
  `css_assessed`). Generate reads them since step 7 of stage 4 (below).
- The detail of an activity (`app/api/activities.py`) reads stored columns and
  never the payload. It leaves out what would mislead: power that was not
  measured, a normalized power or an FTP that is not behind a number of ours.
  Its FTP is the one stored with the load (`load_ftp`), and `ftp_source` says
  whose it was; both are null without a load of ours. Do not answer the FTP
  Intervals.icu recorded on the ride in its place. A run or a swim gives its
  stored load of ours as `pace_load` with `threshold_pace` and
  `threshold_pace_source`, counted or not, and Intervals.icu's load from pace as
  `intervals_pace_load`; the page never sets Intervals.icu's training load, a
  heart-rate load for those, beside our load from pace. A heart-rate load of ours
  is `hr_load`, counted or not, with `load_lthr`, `load_max_hr`, `load_rest_hr`,
  `hr_source` and `hr_load_counts`, and Intervals.icu's heart-rate load
  (`intervals_hr_load`) only beside it; `pace_load` is given only when the load of
  ours is from pace.
  An activity gone from Intervals.icu is not found, like one never stored.
- An activity's recording (`GET /activities/{id}/recording`, `app/api/recording.py`, spec
  4.1 and 16) is read for the charts of its page, stored nowhere, and read by no tool of
  the coach.
  - Thinning lives in `app/adaptation/thinned.py` and nowhere else: pure, at most `POINTS`
    (600) points, each with its mean, its highest and its last reading. It lays the samples
    on seconds with `measured.py`'s own functions.
  - There is one clock, the time channel's own seconds, pauses included (`moments`), which
    the flags count on too. Do not draw anything on moving time.
  - `drawn` is all the arithmetic after the thinning, pure: which channel is drawn for which
    sport, the rounding, the paces and where two axes end (`axis_highest`, `axis_slowest`).
    A flag changes no number there.
  - Of the four states, `refused` and `none` have their sentences there (`REFUSED`,
    `NO_RECORDING`, listed in `tests/words/recording.py`), and `not_fetched` has
    `matched.py`'s (`WORK_UNMEASURED`). A changed activity's old recording is not drawn.
  - `flagged_stretches` (`app/api/activities.py`) gives the flags to the detail and to it.
  - `work` is the planned work of the key session it carried out, built by
    `matched.recording_work`; null for any other. The recording's read reads the channels
    once, for the charts, the work and the climbs, and hands them on: do not read them again.
  - Its rows are `app/adaptation/repeats.py`'s, pure. `HR_END_SECONDS` and
    `HR_RISE_MIN_SECONDS` were accepted by the athlete and rest on no study; tests read
    them by name. The rise is not judged.
  - The table is `RepeatsTable.tsx`, one order of columns at both widths. It works out
    nothing, and compares one thing: a repeat's `seconds` with `hr_rise_min_seconds`, to
    choose a note.
  - Its example has no repeat with a rise (R537): cover one in each side's own tests.
  - The climbs of a ride or a run outdoors (spec 13.1, "The climbs of a recording") are found by
    `app/adaptation/ascents.py` alone: pure, worked out when the recording is read, stored
    nowhere. A climb of the road is an `Ascent` there; `Climb` in `weekly.py` is a template's
    levels.
    - Only the walk reads the smoothed heights. Every end and every number of a climb is the
      road's as recorded: do not work one out from a smoothed height.
    - `DIP_SHARE`, `FLAT_SHARE` and `TRIM_GRADIENT` have no source and are defaults until the
      athlete has run `python -m app.athlete.climbs_check` and accepted them (R616). The check is
      read-only and prints counts only; it reads real training: a person runs it, never a test,
      CI or you.
    - A stop within `GRID_M` of a climb's foot or summit is outside its time; a pause further up
      counts. What a pause is, is `measured.PAUSE_OVER` alone.
    - The profile is `grade.py`'s (`rises_of`, `profile_of`, `height_at`, `WINDOW_M`): a change
      there changes the climbs too.
    - `recording_climbs` (`app/api/recording.py`) rounds each number once and takes the channels
      the recording's read already read: give the climbs no statement of their own. Null is not
      looked for; an empty list is a road with none.
    - `ClimbsTable.tsx` works out nothing. It shows a column of power or of pace when a climb has
      one, never by the sport, and says the server's two least numbers.
    - No tool of the coach returns anything of them: `tests/chat/tools/test_no_climbs.py` says so.
    - The mock has its own copy of the rule, `frontend/mock/climbs.ts`, for its invented roads:
      change the rule and you change the copy (R625).
  - The gradient of each point (`gradient_percent`, with `gradient_window_m`) is `gradients` in
    `app/api/recording.py`, pure: `grade.py`'s own slope over `WINDOW_M` centred on the distance
    the point reached, whole percent, held to no limit. It is answered only where the altitude
    is drawn and there is a profile, and the page shows the altitude profile exactly when it is
    not null. A climb's `start_distance_m` and `end_distance_m` place its box there. Nothing of
    it is stored, and no tool of the coach returns it (`tests/chat/tools/test_no_climbs.py`).
  - Its example is `activity-recording.json`. On the frontend it is kept under its
    activity's key, so `forgetUpload` drops both.
- The decoupling of a steady ride on the trainer (`app/athlete/decoupling.py`, spec 8.10) is one
  pure function, `assess`. Its six limits stand there as `DEFAULTS` and nowhere else, and are
  defaults no source gives, not accepted by the athlete yet (R666).
  - It is worked out when read and stored nowhere: it needs no `MODEL_VERSION`, no pass and no
    migration. Never add a line at 5%, a band or a verdict without the athlete's decision.
  - It lays the recording on seconds with `measured.py`'s and `thinned.py`'s own functions, and
    leaves out the first 600 seconds recorded, not 600 of the clock.
  - `GET /activities/{id}/steady` (`app/api/steady.py`) answers `none`, `not_measured` with one
    sentence, or `measured`; it alone rounds, and says the direction, so the page compares
    nothing. Its sentences are in `steady.yaml` and `tests/words/steady.py`.
  - Two ask `assess` with other limits than `DEFAULTS`: the check, and the steady hour of a
    benchmark ride (`steady_hour`, below), whose warm-up and cool-down are what lies before and
    after it. A mean over the whole stretch is `Steady.whole`: never work it out anywhere else.
  - No tool of the coach returns it; a test holds that.
  - `python -m app.athlete.decoupling_check` holds the limits, and Intervals.icu's own value,
    against real rides: read-only, counts only, on columns of migration 0006. A person runs it,
    never a test, CI or you. Intervals.icu's value is read there and nowhere else.
- An activity's route (`GET /activities/{id}/route`, `app/api/route.py`, spec 4.1, 16, D26) is a
  line made from positions asked of Intervals.icu at the athlete's press.
  - Its positions come through `IntervalsClient.get_activity_positions`, inside
    `intervals_client`, once a press: nothing asks a second time. They and the shape are never
    stored, logged or given to a tool of the coach, and tests hold each
    (`test_the_read_writes_nothing_and_logs_nothing_of_a_position_or_of_the_shape` in
    `tests/api/test_activity_route.py`, and `tests/chat/tools/test_no_route.py`). Storing any of
    it is the athlete's decision (D26).
  - Positions become the line in `app/adaptation/route_shape.py` alone, pure, on the points of the
    charts (`thinned.thin`): metres, and since D26 changed on 2026-12-30 each point's own degrees
    too. Nothing else may say where the route is, no bounds and no centre, and of a virtual road the
    route answers no degrees. Its width and height in metres are the plane's.
  - Which half is the latitude is `POSITION_ORDER` in `route.py` alone, unconfirmed until the
    athlete has looked at a route on its map (R797): a line in another part of the world means the
    other value, there alone. A position of exactly 0 and 0 is no fix, a default the athlete has
    not reviewed (R801).
  - Only `src/pages/calendar/RouteMap.tsx` imports Leaflet, and it is itself only imported with
    `import()`, so nothing of the map loads before a route is asked for. When it does not come, as
    on a tab older than a deploy, the line alone is drawn.
  - The tiles' address is in `src/pages/calendar/tiles.ts` alone, under OpenStreetMap's tile
    policy (spec 5.2): the credit always on the map, the `Referer` left as browsers send it (no
    `Referrer-Policy` header of ours, and each tile names the browsers' own default), no
    prefetching, no proxy.
  - No test and no look at the mock may ask OpenStreetMap for anything: `tilesIn` gives both the
    mock's grid. A map whose pictures do not come is the mock's `?route=no-tiles`.
  - `no_route` (`app/api/recording.py`) alone decides which activity may have one, for the offer
    and for the route's own read, and `offers_route` adds a stored distance above 0
    (`route_offered` on the recording). The screen shows the button from that field and decides
    nothing. A recording with no positions is still offered one, and the press answers the
    server's sentence (`NO_ROUTE`).
  - `shares_the_points` is the server's: only then is point k of the line point k of the charts,
    and only then are the dot and the climbs there. The climbs are `recording_climbs`' own.
  - The screen (`src/pages/calendar/RouteLine.tsx`) asks only on a press: `useActivityRoute` is
    not enabled, and nothing else may ask. It is kept under its activity's key.
  - Its example is `activity-route.json`.
  - No test, CI run or assistant asks for the positions of real training.
- The check-in (`app/athlete/check_in.py`, spec 4.1 and 16) is what the athlete says of a
  completed workout: an effort from `EFFORT_MIN` to `EFFORT_MAX`, a feel, which is a word and
  never a number, and reasons. It is one row an activity at most (`activity_check_in`), written
  by `save` and `remove` alone, behind `GET`, `PUT` and `DELETE /activities/{id}/check-in`
  (`app/api/check_in.py`), which stand apart from the detail of an activity.
  - It is health data. No value of an answer stands in a log, an error or a refusal, the
    framework's own 422 included (`_ShowsNoAnswer`); every answer of a test, an example or the
    mock is made up.
  - An answer belongs to the workout, not to the recording. A copy set aside takes none
    (`SET_ASIDE`, a 409), and the recording that counts answers its own row, else the newest
    given on another recording of its group (`held_by`). A new reader goes through `answers_of`
    or `check_in_of`, never through the table.
  - A write takes `lock_athlete`, never the sync lock, and writes only where the row differs:
    the same answer twice writes nothing and keeps `answered_at`. No load reads an answer, so a
    write rebuilds nothing.
  - The refusals are fixed sentences in the order `check` holds them, listed in
    `tests/words/check_in.py`.
  - A workout's state (`asked`, `given`, `none`, `set_aside`) is `check_in_state`'s, worked out
    when read and stored nowhere. `ASK_DAYS` is the athlete's pick; `ASKED_SPORTS` is the
    checker's ruling, which the athlete has not reviewed. The Calendar's activities carry
    `check_in` (`asked`, `given` or null) from the same function.
  - One rule of the plan reads it: a key session whose workout was rated at or above
    `EFFORT_HOLDS` (`app/adaptation/weekly.py`, the athlete's pick, on no source) has the outcome
    `rated_hard` and does not count towards its template's next level. `reads.adaptation` reads
    the efforts through `answers_of`, and `reads.effort_holds_a_level` says the same of one
    workout for its page (`changes`, `EFFORT_SENTENCE`). `HOLDING_EFFORTS` is right only while
    the efforts that hold are the scale's last two. No other rule of the plan and no load
    reads an answer. Two things show one and judge nothing by it: a workout's conditions,
    which read whether heat is among the reasons (their bullet), and Statistics' benchmarks,
    which say the effort of a ride beside it (`app/api/stats_benchmarks.py`).
  - The coach is sent the effort, the feel and the reasons of one workout, by `get_activity`
    alone, and learns from a weekly report that a session was `rated_hard`.
    `tests/chat/tools/test_check_in.py` and `test_check_in_rule.py` name what no tool may
    return; sending more is a decision of the athlete's.
  - Intervals.icu's own rating (`icu_rpe`, `feel`) is not read: the athlete's decision of
    2026-12-29 (spec 17), taken after `python -m app.ingestion.rating_check`. That check asks
    for real training: a person runs it, never a test, CI or you.
  - On the screens it is the section "How it went" of an activity's page
    (`src/pages/calendar/CheckIn.tsx`, words in `checkInWords.ts`). The form checks nothing and
    compares nothing: what it offers, the state and the sentences (`not_asked`, `changes`) are
    the server's. It is kept under its activity's key (`checkInKey`), so `forgetUpload` drops
    it with the activity; a save shows the answer (`setQueryData`) and asks again the Calendar,
    the activity and the plan's key. A card of the Calendar links to it only on the server's
    `asked`.
  - A test that opens the page of an activity answers its read with `besideAnActivity`
    (`src/test/activityPage.ts`); the states are in `src/test/checkIn.ts`, and its example is
    `activity-check-in.json`.
- How much carbohydrate a planned session takes (spec 9.9, 10.7) is a file and one pure rule.
  - The numbers are `app/methodology/fuel/fuelling.yaml`, apart from the methodology files so that
    no plan's hash moves (R58), and pinned by their SHA-256. They are proposed, not accepted by
    the athlete yet (R656), and the file's header says so. A number changed is reviewed against
    its sources, accepted by the athlete, and the day written in the header. Each says its
    `sources`, or `our_reading`, or both: the loader refuses one with none.
  - A range of the table never reaches above 90 g an hour, and an intake with practice
    (`practised_up_to_g_per_hour`) never above 120. Both limits are in the code too
    (`RANGE_MOST_G_PER_HOUR`, `PRACTISED_MOST_G_PER_HOUR`): do not raise one without the athlete's
    decision, and do not call either a ceiling, which is the load's and the heart rate's word.
  - The 120 is said beside a range and is no part of it or of its totals: for the `key` column
    from 2 h 30 alone, never where the lower end is enough. No study read shows it makes anyone
    faster than 90, and the page says so: keep the two sentences together, and name no ratio of
    the sugars.
  - The rule is `target` in `app/planner/fuel.py` alone. The column is the session's category, not
    whether it is a key one; a brick is read whole, its totals by the leg's own time; a swim has
    no target.
  - It is worked out when the page of a planned session is read, and stored nowhere. It does not
    follow what was done or taken.
  - Nothing published says it: `app/publishing` imports nothing of it, and a test holds the pinned
    event hashes. No tool of the coach returns it, though `get_planned_session` reads the same
    read: naming it in one is the athlete's decision.
  - The page's part (`src/pages/calendar/Fuel.tsx`, `fuelWords.ts`) chooses its sentences by the
    server's `kind`, its two flags, the intake with practice when there is one, and `by_brick`,
    and works out nothing. The mock's table is invented and is not the rule.
  - What nutrition may never become here is D24's list (spec 2): read it before adding to this.
- What the athlete took during a workout (`activity_check_in.carbs_g` and `.gut`, spec 4.1, 10.7,
  16) is health data, stored with the check-in and written by `check_in.save` and `remove` alone.
  - It is no answer to how the workout went. A row with neither an effort nor a feel is read as no
    row wherever a rating is read: a new reader goes through `held_by` or `answers_of`, never
    through the table.
  - The rating and what was taken are chosen apart among a workout's copies (`held_by`,
    `fuel_held_by`). A save writes the whole check-in and clears a group not sent, so whatever
    saves a rating sends what was taken too.
  - The grams an hour are `fuel.taken_an_hour`'s alone, over the activity's moving time, and the
    target beside them is `fuel_said`'s (`app/api/plan.py`), which the page of the planned session
    asks too. Nothing compares the two: do not add a verdict or a color without the athlete's
    decision (D24).
  - `GET /plan/sessions/{id}` and `GET /activities/{id}` never hold it, since the coach's tools
    read them; the page of a planned session reads the check-in of the activity paired with it. A
    test that draws that page with `done` set answers that read.
    `tests/chat/tools/test_fuel_log.py` names what no tool may return.
- A workout's conditions (`app/athlete/conditions.py`, spec 4.1, 6, 7.1) are its temperature, its
  mean altitude and two marks, hot and at altitude. `conditions_of` alone says what is shown: one
  temperature in whole degrees with whose it is (typed, else the weather's, else the device's), and
  the altitude in whole metres. The frontend shows the server's codes and compares nothing.
  - `activity.average_temp`, `average_weather_temp` and `average_altitude` are kept as sent, by the
    sync and by `store_recording`, which never sets the weather's. A changed one makes no activity
    due again: keep them out of `_MODEL_INPUT_FIELDS`.
  - Of an activity known to be indoors neither the weather's temperature nor the altitude is read:
    an indoor ride's altitude is a virtual course's.
  - What the athlete says (`activity_conditions`) belongs to the workout, as a check-in does, and
    follows its rules for copies: change the two together. Only `conditions.save` writes it, under
    `lock_athlete`, only where it differs. A mark changes no number, so nothing is rebuilt.
  - A mark comes from the athlete's hand, both ways; else, for heat, from heat among the reasons
    of the check-in; else from the athlete's own two numbers (`Lines`, `athlete.hot_from_c` and
    `altitude_from_m`, saved with the profile by `save_conditions_lines`). A temperature marks
    only a ride or a run not known to be indoors (`HOT_BY_NUMBER`); the mean altitude any sport.
    A mark by a number is worked out when read and stored nowhere: do not store one. Of a
    check-in's reasons the conditions read only whether heat is among them.
  - The bounds of a typed temperature and of the two numbers are defaults no source backs, held
    by the tables too. `PUT /athlete` requires the two numbers, a number or null, and refuses
    one in a fixed sentence.
  - No tool of the coach returns any of it, a mark by the check-in included: `get_activity`
    gives the check-in's reasons themselves and never the mark
    (`tests/chat/tools/test_conditions.py`).
  - Whether Intervals.icu ever fills the weather's temperature is a **Verify** (R653).
  - Look at it in the mock with `?conditions=weather|typed|marked|number|indoors|none` on an
    activity's page (the list is above `CONDITIONS_SCENES` in `frontend/mock/backend.ts`).
- The athlete's thresholds (`app/athlete/thresholds.py`, spec 3.1 and 6): a row is
  one value the athlete confirmed, and rows are only ever added. Which value holds
  on a day is worked out from the rows, so do not add code that edits or removes
  one: a correction is one more confirmation. Only `POST /athlete/thresholds`
  writes a threshold, through `thresholds.confirm`, which is the one way a row is
  added and the guard of the source `estimated`: it works the estimate out again
  in the same transaction and raises `NotOurEstimate` unless the value is the
  estimate now, and `Refused` for any other refusal, an estimate claimed for
  another threshold included. The route answers the first with 409 and the second
  with 422, both having written nothing. What Intervals.icu holds is a candidate
  to confirm and is never stored or taken over. "Today" is today on the athlete's
  calendar. A refusal is a fixed sentence with no value of the athlete's in it.
  There are nine, keyed by sport and kind (`THRESHOLDS`): the bike's FTP, LTHR
  and maximum heart rate, the run's threshold pace, LTHR and maximum heart rate,
  and the swim's CSS, LTHR and maximum heart rate. Whatever reads "the FTP" or
  "the LTHR" for a plan or a ride's load from power names the bike (`BIKE`) when
  it calls `confirmed`, and tests hold that a plan and a ride's load read nothing
  of another sport's. Every threshold is read by the loads (spec 8.5): the FTP,
  the run's threshold pace and the swim's CSS by the loads from power and pace,
  every LTHR and maximum heart rate by the heart-rate loads of its sport
  (`heart_rate_sport`). Generate reads, as they hold on the Monday of the week it
  makes, the thresholds of the planned sports: the bike's FTP and LTHR, the run's
  threshold pace, the swim's CSS, each only when its sport is planned (so a bike
  plan's snapshot is as before); no plan reads a maximum heart rate nor the
  swim's heart rates. The run's LTHR is read only for a plan with the run whose
  file has a heart rate ceiling on a run key template the plan's distance takes
  (`reads_run_lthr` in `reads.py`, spec 9.5); it is never missing, and without
  it the ceiling has no beats.
- A pace is text on the way in (`4:05`) and seconds when stored and answered:
  whole seconds per kilometre for a threshold pace, seconds per 100 m for a CSS,
  whole or half. Reading a text into seconds is `app/athlete/pace.py`'s alone;
  it takes a decimal point whatever the language. The frontend formats seconds into a
  pace (`formatPace`, `formatPaceForRequest`) and never reads a text into a number (D1,
  D2). `held_at_intervals` reads Intervals.icu's threshold pace
  as a speed in metres per second, a unit settled for the swim on 2026-12-07 and
  still **Verify** for the run (spec 7.1, R49), leaves out a pace outside its
  bounds, and offers the swim's LTHR and maximum heart rate from the swims' group.
  `POST /athlete/thresholds/css-from-test` writes nothing and is safe to send
  twice. Settings shows the run's or the swim's group only when the profile
  names the sport; the bike's always.
- `POST /athlete/thresholds` (`confirm_threshold`) rebuilds the loads and then the
  daily series after any of the nine (`_LOAD_THRESHOLDS`), before it answers, and says how many loads changed
  (`loads_changed`). It does so also when the value already held, so a retry
  finishes a first attempt that was cut. It takes no sync lock, so a running sync
  never refuses it: a sync writes nothing that depends on a threshold but these
  two rebuilds, which read committed rows. So both rebuilds wait for one that is
  running (`rebuild_daily_load(..., wait=True)`) rather than skip, or a rebuild
  that read before the confirmation would leave its value out. Only a refusal
  rebuilds nothing. `PUT /athlete` does the same two rebuilds after every save,
  for the weighting.
- The FTP estimate (`app/athlete/ftp.py`, spec 8.2): the rules are pure functions
  behind `assess`, and each choice stands next to its constant with the count that
  settled it. `evidence` reads what they stand on from the stored curves of the
  rides that count and carry the current `MODEL_VERSION`; a curve of older formulas
  is not used. The estimate and its verdict are worked out when read and stored
  nowhere: no table, and no dismissal. Only an estimate above the FTP in force is a
  proposal, so do not add a rule that proposes lowering one; lowering is the
  athlete's, from the estimate shown with its evidence. What still waits is the
  sync's own two conditions (`streams.to_fetch`, `compute.to_compute`), not a
  third.
- Since step A5 of stage 5 there are two estimates: the 20-minute one and one from
  shorter efforts (`shorter_estimate`, a share of the cross-check's own fit, standing
  only when `stands_alone`). The 20-minute one leads wherever it exists; the other
  speaks only where there is none, or where that one is not above the FTP in force.
  `Assessment.basis` says which a verdict rests on, and `Assessment.value` is what
  taking it stores: `_hold_to_the_estimate` and the weekly report read those, never
  `estimate.value` alone. The numbers of the second (`SHORTER_*`) were accepted by the
  athlete on 2026-12-21, as built; tests read them, never their values. The stored row
  says `estimated` only (R379). `python -m app.athlete.ftp_check` measures them on a
  copy, counts only, read-only, on the columns of migration 0006 alone; never run it
  yourself against a database with real training.
- Critical power as a reading (`ftp.critical_power_of`, spec 8.2) is that same fit, standing only
  when `stands_alone`, else `NO_CRITICAL_POWER`. `GET /stats/power-curve` reads it from
  `ftp.evidence`, so it is the number the proposals' route answers, which a test holds. It is
  never a threshold, and no plan reads it.
- The route `GET /athlete/threshold-proposals` (`app/api/athlete.py`) works out
  nothing: every number in its answer is a field of the evidence or of the
  assessment, or a constant of `ftp.py`.
- The athlete's profile (spec 3.1): the routes are `GET/PUT /athlete` in
  `app/api/athlete.py`, and the rule is `app/athlete/profile.py`. The sports
  practiced are any of bike, run and swim, at least one, the bike alone to start
  with; they are stored and answered in the order bike, run, swim (`in_order`), and
  `save_sports` takes `lock_athlete` and writes them only where they differ, so the
  same set twice writes nothing. The time zone is the sync's to write, copied from
  Intervals.icu's profile; no route sets it, and `PUT` refuses a body that names
  it. Units are metric and are not collected. The pure planner takes the sports
  as an input (`WeekInputs.sports`, `PlanInputs.sports`, the bike alone by
  default) and never reads the profile itself; Generate passes the profile's
  sports (`sports_of` in `week_reading`), whatever the event, and the base names
  them. The profile also holds the heart-rate weighting (`hr_weighting`, 1.67,
  1.92 or null, `save_hr_weighting`), always sent with the sports; a save rebuilds
  the loads and the daily series before it answers, on every save. It holds the athlete's two
  numbers for a workout's conditions too (`hot_from_c`, `altitude_from_m`, above), always sent
  with the sports and the weighting; no load reads them. On
  Settings the Profile section
  (`src/pages/settings/ProfileSection.tsx`) disables Save while no box is ticked,
  the one thing the form checks; everything else is the server's to refuse.
- The athlete's inputs (spec 3.2 to 3.4) live in `app/athlete/goals.py`,
  `availability.py` and `preferences.py`, with what they share in `inputs.py`:
  `lock_athlete`, which every write takes first, and `Refused`
  (goals has its own, with `NotNow` and `NoSuchGoal`). The routes
  (`app/api/goals.py`, `availability.py`, `preferences.py`) only turn those into
  answers: 422 for what cannot be, 409 for what cannot be now, 404 for what is not
  there. "Today" is `today_of`, the athlete's day. None takes the sync lock. A
  goal is an event or, since step 16 of stage 3, a marker goal; the two are sent
  as two bodies told apart by `type`.
- A refusal is a fixed sentence next to the rule that raises it, with no full stop
  and no value the athlete typed. The order they are checked in is tested and
  written in spec 3; add a rule in its place in that order, not at the end.
- The base is never stored, and "past" is never written: both are worked out when
  read (`state_of`, `all_in_force`, `can_take_back`). What may be in force together
  is the application's rule, not the table's: since step 17 of stage 3, part 1, any
  number of events and marker goals, the one refusal a second event on a day an
  event in force holds (`ALREADY_AN_EVENT_THAT_DAY`, asked by `set_event` after the
  same event sent again, by `change_event` when the status sent is `active`, and by
  `can_take_back` for an event; spec 3.2, "Seasons of several goals, as built (part
  1)"). Do not bring back a rule of one goal in force, nor refuse a marker goal for
  another goal. `all_in_force` answers the goals in force earliest day first, of one
  day earliest made first; the same goal sent again writes nothing when any goal in
  force of its kind is the same. Nothing deletes a goal: there is no `DELETE /goals/{id}`, and do
  not add one; a goal of either kind is set aside instead.
- An event (`app/athlete/goals.py`, spec 3.2) is of one of four disciplines,
  `cycling`, `running`, `swimming` and `triathlon`, whose sports the server sets
  (`SPORTS`, in the order bike, run, swim). A triathlon has a format: a named one,
  whose legs are `FORMATS` (a default until the athlete has reviewed it, R9), or
  `custom` with the athlete's legs; its distance is the legs added up, in
  `goal.format`, `swim_m`, `bike_m` and `run_m` (migration 0026), whose checks the
  table holds. A swimming event's distance and a custom swim leg are held to 0.1
  to 100 km. The new refusals come after the day and before the duration: a
  triathlon's format, a custom leg missing, then the swim, the ride and the run
  out of bounds; else the size, then a swim's distance or another's; the tests
  hold the order pair by pair. Since part 2 of step 15 a B event has 3, 4 or 5
  lighter days before its day (`goal.light_days`, migration 0027, the table's
  `ck_goal_light_days`: null, or a B event's 3 to 5; `LIGHT_DAYS_MIN`, `_MAX`,
  `_DEFAULT` of 3), none said being 3, and an A or a C event stores none, what is
  sent for one not being read; its refusal, "A B event has 3, 4 or 5 lighter
  days before it", is checked last. `light_days_of` answers a stored B event's,
  3 for one stored before with none. What a discipline does not have is not read (a
  triathlon's distance, its legs unless custom, a single sport's format and legs);
  do not read it. `not_practiced` (`app/api/goals.py`), the goal's sports the
  profile does not name, is worked out when read and stored nowhere; an event or
  a marker goal of a sport not practiced is allowed, and Generate is not refused
  for it. Since piece 8 of step 17 of stage 3, part 1, each goal of `in_force`
  answers `not_planned_yet` (null for an earlier goal and the base): why a plan of
  the week Generate makes now does not plan it yet, one of two fixed sentences
  with their full stop (`WAITS_FOR_AN_A_EVENT`, also said since part 2 by a marker
  goal whose test week is after the week of the plan's own A event, and
  `WAITS_FOR_A_MARKER_GOAL`), decided by `store.not_planned_yet` alone, which asks
  `_own_event`, `goal_read`, `focus.read_for` and `focus.read_beside_event` and
  nothing else. Since step 17 of stage 3, part 2, each goal also answers
  `test_week_note`: for the one marker goal the plan of the week Generate makes now
  reads beside its own A event, with the methodology chosen as installed,
  `store.TEST_WEEK_IN_LAST_WEEKS` or `store.TEST_WEEK_NOT_RECOVERY`, else null,
  decided by `store.test_week_note` alone over the pure `store.test_week_note_of`
  (`outline.cycle_week`, `focus.asks_test`; the goal is `_goal_chosen`'s, the rule
  `goal_read` is written as); it does not know the week after an A event (R214).
  `read_goals` takes the threshold tests and the installed methodologies by
  keyword, and without them (the coach's read) every goal answers both null.
- A marker goal (`app/athlete/goals.py`, spec 3.2, "Marker goals as built"; step
  16 of stage 3, parts 1 and 2) is a row of `goal` with `type` `marker` (migration 0030:
  `marker`, `target_value`, `focus_weeks`, and five checks the table holds; its
  downgrade is refused while one is stored). It names one threshold to raise,
  `MARKERS` (`ftp` the bike, `threshold_pace` the run, `css` the swim, the same
  pairs as `thresholds.THRESHOLDS`, which a test holds; `Marker` and `MARKERS`
  live in the pure `app/athlete/markers.py`, which `goals.py` exports, so the
  planner and the threshold tests read them with no database code), its sport set by the
  server; its day, in `event_date`, names its test week; its block is 6, 7 or 8
  weeks ending with that week (`FOCUS_WEEKS_MIN`, `_MAX`, `_DEFAULT` of 8,
  defaults no source backs, R162); it has no name (the empty text stored, null
  answered). Its refusals stand in `check_marker` in this order: the day passed,
  the day too far ahead, the block's length, a pace's text (`pace.read_pace`), a
  number that is not finite (`thresholds.form_sentence`), then `thresholds.check`.
  A marker goal's target is checked by the threshold's own rule, bounds and
  sentences alone: do not write a bound or a sentence of a target here. `goals()`
  is the one read of both kinds (`set_marker`, `read_goals` and the list it hands
  `can_take_back`); `events()` stays the read of events alone, which `set_event`,
  `change_event` and the planner ask, and the plan reads a marker goal only through
  `store.goal_read` (below, "A plan with a marker goal"). Since step 17 of stage 3
  nothing in force stands in a marker goal's way (`in_force`, `_in_the_way`,
  `_hold_to_one_in_force`, `ALREADY_AN_EVENT` and `ALREADY_A_MARKER` are gone, and
  `_hold_the_day_free` holds an event's day). A goal never changes its kind: `change_marker` answers
  `NoSuchGoal` for an event's id, and `change_event` for a marker goal's. The
  block's first day and the test week (`block_first_day`, `week_of`), the days the
  form starts from (`form_test_days`, `block_last_day_from`, from the week after
  the one that holds today), `threshold_now` and `reached` (an FTP at or above
  its target, a pace at or below; null without a target or a value of the
  athlete's own in force today) are worked out when read and stored nowhere, the
  week's rules in `app/athlete/week.py` alone. On `POST` and `PUT /goals` an FTP's
  target is `target`, a strict number, and a pace's `target_pace`, text; the
  wrong field is the framework's 422.
- The week is written whole (`save_week`) and only where it differs: a window is
  known by its weekday and start. What its answer adds up (`windows_seconds`)
  comes from the server. A single day (`set_override`, `clear_override`) is
  listed from today on; one that has passed stays stored and cannot be changed.
  Nothing but the athlete's `DELETE` removes one.
- `planning_setting` holds the limits of the week and the preferences: two routes
  share the row, each writes only its own columns through `set_planning`, and no
  row is made while what is sent is the defaults.
- The long run's day (`long_run_day`, spec 3.4) is a preference since step 8 of
  stage 3. Its refusals stand in `check` (`preferences.py`) after the long ride's,
  in the order of spec 3.4. `PUT /preferences` takes it as optional, absent being
  none, so the Preferences section always sends it: the stored day when the line
  is hidden, which it is unless the profile names the run. The week builder
  reads it only for a week planned with the run (the key sessions' first pass
  leaves it free, and the long run's slot goes there), and `parameters` writes it
  only then, so a bike plan's copy is unchanged.
- The brick days (`Preferences.bricks`, spec 3.4) are a preference since the
  brick step of stage 3: weekday and kind pairs in weekday order, a day at most
  once, kept as `planning_setting.bricks` (a JSONB object, migration 0021) and
  written only where they differ. Their three refusals stand in `check` after the
  long run's four, in this order, each rule on every brick before the next: on the
  rest day, on the long ride's day with no ride, on the long run's day unless swim
  then run. `check` does not read the sports practiced. `PUT /preferences` takes
  them as optional, absent being none, so the Preferences section always sends
  them: the stored ones when the part is hidden, which it is unless the profile
  names two sports or more. The form offers for each weekday the kinds whose
  sports are all practiced, plus the kind stored for that day; it checks nothing.
  The kinds in words are `brickWords` (`src/pages/planning/sessionWords.ts`), read by
  the plan's screens and Settings; inside a line, as on the coach's cards, they are
  `brickInLineWords` (`planWords.ts`).
- A split by sport has one rule, `app/athlete/split.py` (spec 3.4, 10.2): `fault`
  answers the first of its three faults (off the steps of `STEP_PERCENT`, a share
  not whole or not finite included; below `LEAST_PERCENT`; not adding up to 100)
  and `SENTENCES` its fixed sentences, and `names_exactly` says whether a split
  names exactly some sports. The week brief and the athlete's own split both read
  it; do not write the rule again in either.
- The athlete's own split (`Preferences.split`, spec 3.4) is a preference since
  step 15 of stage 3: sport and whole percent pairs in the order bike, run, swim,
  kept as `planning_setting.split` (a JSONB object or null, migration 0026, the
  column `none_as_null` so its check holds) and written only where it differs.
  Its refusal stands in `check` after the bricks' three, with the rule's
  sentences, and `check` reads no sports practiced. `split_read` on
  `GET /preferences` asks `names_exactly` against the profile's sports, worked out
  when read. `PUT /preferences` takes it as optional, absent or null being none,
  so the Preferences section always sends it: the stored split, as stored, while
  the part is hidden (unless the profile names two sports or more) or untouched.
  A save never changes a split the athlete did not touch (a ruling of the
  checker).
- The athlete's double threshold days (`Preferences.doubles`, spec 3.4) are a
  preference since the double-threshold-days step of stage 3: weekdays in weekday
  order, each once (`doubles_in_order`, a day named twice being that day once),
  kept as `planning_setting.double_days` (a JSONB array, migration 0028, which
  revises 0027) and written only where they differ. Their four refusals stand in
  `check` after the bricks' three and before the split, each rule on every day
  before the next: on the rest day, on the long ride's day, on the long run's day,
  on a brick's day. `check` reads neither the sports practiced nor the methodology
  chosen: the days are kept whatever file is chosen. `GET /preferences` answers
  `doubles` and `doubles_offered` (`_doubles_offered`: the methodology chosen, as
  installed, has a `double_days` block in its base; false with none chosen, one
  not installed or no athlete). `PUT /preferences` takes them as optional, absent
  being none, so the Preferences section always sends them: the stored days, as
  stored, while the part is hidden, which it is unless the server offers them.
  The form checks nothing.
- An event's race day (`app/planner/race.py`, spec 10.6) is pure and stands apart from
  the planned sessions: no `PlannedSession`, nothing the validator reads, nothing
  stored. Its numbers are `app/methodology/race/race_day.yaml` (spec 9.8), pinned by its
  SHA-256 like the threshold tests and kept out of `methodology/files/` so no plan's hash
  moves; the athlete accepted them on 2026-12-18. A range becomes whole
  numbers through `targets.resolve` only. Change a number and you change the pinned hash
  and the reference race days (`tests/planner/race_days.py --write`), with the athlete's
  acceptance.
- Real rides never go into a test or a fixture. Formula tests use made-up rides with
  expected values worked out from the definition; agreement with Intervals.icu is
  measured by `app.athlete.check`, which prints counts only (spec 8.8).
- The methodologies (`app/methodology/`, spec 9) are YAML files of data in
  `app/methodology/files/`, one `<id>.yaml` each, with its coach notes
  `<id>.coach.md` where it has them (below), beside a README, and nothing else goes
  there. They are read once, in `create_app`, and kept on
  `app.state.methodologies`, where a test may put others; a file that fails stops
  the start, naming the file and the field. Loading stays strict: plain YAML with
  no tag, anchor, alias, merge key or key written twice, frozen models that refuse
  an unknown field, durations as text with units, and every problem listed at
  once. Behaviour lives in primitives (`primitives.py`), never in a file: a new one
  comes with its parameter model, a docstring, a `describe()` sentence, its place
  in the registry and tests worked out by hand, and a constraint names the
  invariant of spec 11.1 it bounds. A phase is laid over the base by
  `phases.merge` alone, and the merged phase passes the same model and
  cross-checks. A change to a shipped file is reviewed against the sources it
  lists, and a number added or changed in it is a default until the athlete has
  reviewed it (R9). Four files ship, `polarized_80_20.yaml`, `pyramidal.yaml`,
  `norwegian.yaml` and `long_distance.yaml`, each pinned by its SHA-256 in its own
  test (`test_shipped.py`, `test_pyramidal.py`, `test_norwegian.py`,
  `test_long_distance_file.py`). A file's order
  of key templates is part of its behaviour: the week builder takes each sport's
  in turn in that order (R75), and tests hold Pyramidal's and Norwegian's on the
  reference triathlete (`test_pyramidal_weeks.py`, `test_norwegian_weeks.py`).
  `key_sessions` may hold `double_days: {per_week_max, hours_between_min}`
  (`DoubleDays`, spec 9.2, 9.5): the most double threshold days a week, a whole
  number from 1, and the whole hours, 1 to 12, from the end of a double day's first
  session to the start of its second; absent where a file plans none, `null`
  refused as empty, carried by a merged phase unless it writes its own. Its
  cross-checks: `per_week_max` no more than `per_week.max`, two key templates of
  category `moderate` in each sport of the file, no `max_sessions_per_day` of 1,
  and `min_hours_between_key_sessions` named, at least 24
  (`DOUBLE_DAYS_SPACING_MIN`), which is what keeps a week with no day wished as on
  the same file without the block: do not loosen it. What is not a number (build
  weeks only, first level, longer work step first) is fixed in code, not in a file.
  `norwegian.yaml` is version 2 and the only shipped file with the block, `{2, 6}`
  (accepted by the athlete on 2026-12-09); its hash changed on purpose, and a test
  holds that the other two carry none. Tests that need the shipped Norwegian file
  without the block take it off with `without_double_days`.
  Since step 20 of stage 3 three more optional fields, each absent from the three
  files of before and refused as empty when written `null` (spec 9.2, "Built in
  step 20 of stage 3"): `meant_for: {discipline, formats}` at the file's top
  (`MeantFor`, a phase cannot write it; formats are named triathlon formats, only
  for a triathlon, each once; `describe()` says them in the order sprint, olympic,
  half, full); a key template's `distance`, a format the file's `meant_for` names;
  and a key template's `long: true`, its sport's long session in a week that takes
  it, written only `true`, never on a swim. `Discipline`, `NamedFormat` and
  `NAMED_FORMATS` are written in `schema.py` and a test holds them equal to
  `app/athlete/goals.py`'s: the package does not import the athlete's. Which key
  templates a plan takes from a phase's list is `key_templates_for` alone: the
  family of the plan's distance when the list holds one, else the templates with
  no distance. Every group a plan can take is checked (`_groups`,
  `_check_groups`): the one of no distance never empty, at most one template a
  sport marked long, and the double days' two threshold templates a sport in each;
  in a file or a phase with `double_days` no `moderate` template is marked long
  (`LONG_BESIDE_DOUBLE_DAYS`). `LoadedMethodology.distances` and
  `reads_a_distance` say which formats a file's key templates carry.
  `long_distance.yaml` is the only shipped file with the three; its coach notes,
  `long_distance.coach.md`, ship beside it, accepted by the athlete on 2026-12-10,
  and its race-specific templates
  stand in its peak and taper, each phase writing its own list.
  A key template of the bike or the run may carry a heart rate ceiling,
  `hr_ceiling: {below_lthr: N}` (`HrCeiling`, spec 9.5), held on every work
  step; `null` is refused as empty, and a swim, a template whose targets are
  heart rates and a template with no work step are refused by the cross-checks.
  A fill template has no such field. Call it a heart rate ceiling, never a bare
  "ceiling": `app/planner/ceiling.py` is the load's. `Sport`, `ENVIRONMENTS` and `ANCHORS` in `schema.py` are the
  one place that says which environments and anchors a sport has; the plan's
  model and the strategies read them. A target against `css` is an offset in
  seconds per 100 m, not a fraction, and only a swim step may be by `distance_m`.
  The methodologies are not the only file `create_app` reads: see the threshold
  tests, below.
- The threshold tests (`app/methodology/threshold_tests.py`, spec 9.7; step 16 of
  stage 3, part 1) are one YAML file, `app/methodology/tests/threshold_tests.yaml`,
  beside a README, and nothing else goes in that directory. They live apart so
  that no methodology file changes for them (R58), which
  `test_shipped_threshold_tests.py` holds, beside the file's own SHA-256 and every
  step against the proposal worked out by hand. `create_app` reads the file once,
  after the methodologies, and keeps it on `app.state.threshold_tests`; a test may
  name another through `threshold_tests_file`, and a file that fails stops the
  start, naming the file and the field. It is read with the methodologies'
  strictness (`read_yaml`) and their `Source`, `Step`, `Repeat` and targets, and
  `cross_checks` lists every problem at once: one test for each of `MARKERS`, no
  id twice, the marker's sport, an environment of that sport, no levels, only a
  swim step by distance, every target against the test's own marker, at least one
  work step. Every number in it says its source or that none gives it, and was
  accepted by the athlete on 2026-12-09 (R9, R164): a number changed is reviewed
  against its sources and accepted again, with the day in the file's header.
  Since part 2 of step 16 the planner reads them: a marker goal's test week holds
  its marker's test (`sessions.test_session`), a plan's copy keeps the file's
  `tests_sha256`, and the editor holds the file as it holds the methodology's.
  `create_app` also refuses a test whose id is a key or fill template's id of an
  installed methodology (`apart_from_templates`, `A_TEMPLATES_ID`), since a
  session is known as a test by its template id alone. An outdoor bike test with
  power targets is still not refused (R164, kept by ruling 9 of part 2).
- The benchmark ride (spec 9.10, 10.8) is one fixed easy session on the trainer, ridden every few
  weeks at the same watts.
  - Its numbers are `app/methodology/benchmarks/benchmarks.yaml`, loaded by
    `app/methodology/benchmark_rides.py`, apart from the methodology files so that no plan's hash
    moves (R58). They are proposed, not accepted by the athlete yet (R681).
  - Two hashes are pinned: the file's, and the ride's own (`ride_sha256`), which a series keeps.
    The header and the sources may change freely; a step changed ends no series but stops it
    taking a ride.
  - Never remove or rename an id of the file: a stored session is known as a benchmark by its
    template id alone (`is_benchmark`), and no column marks it (R683).
  - `app/athlete/benchmark_series.py` alone writes `benchmark_series`: a row is added and ended,
    never changed otherwise nor deleted. Its watts (`steady_w`) are stored once, by `start`: never
    work them out again from the file. A changed FTP ends no series, it is only said.
  - A benchmark is made by `sessions.benchmark_session` on the week's thresholds with the series'
    FTP, and keeps that snapshot. Nothing reads the series again for a ride already in a week: do
    not make anything do so.
  - The athlete puts one in a week by hand, and Generate in a recovery week while a series runs
    (the bullet on the benchmark ride in a recovery week, below). `read_week` fills
    `Editing.benchmark` only when it is given `benchmarks`, which the commands' routes alone do:
    do not pass it for the coach or the engine.
  - "Make again" keeps one, "Apply thresholds" passes it over, and the rules inside the week never
    replace one. A benchmark must never be in an `ApplyThreshold` change: the week's thresholds
    are read from the first session of its `after` (`history.applied_thresholds`).
  - Its text is in watts, every other session's as before (`app/publishing/text.py`, and its copy
    in `look.py`). Whether Intervals.icu reads it is **Verify** (R682).
  - No tool of the coach has a field, a model or a description of a benchmark or of a series, which
    a test holds. It reads one in a week as any session: its title, and its reason's sentence.
  - Settings' series (`src/pages/settings/BenchmarkSeries.tsx`) and the page's sentences say the
    server's numbers, notes and verdicts and compare nothing.
  - A benchmark done is compared along its series by `app/adaptation/benchmarks.py` alone, pure;
    `app/api/stats_benchmarks.py` (`GET /stats/benchmarks`) reads, writes nothing and stores
    nothing. Nothing is judged: add no trend, arrow, color or word of better or worse.
  - Which are done is the matching's pair, never paired there. Its series is `series_of`'s, by the
    stored FTP, watts and day, since no column ties the two (R834).
  - Where the steady hour lies, and what is measured of it, is `steady_hour` alone, which the page
    of the activity (`app/api/steady.py`) and Statistics both ask, so the two say one number. It
    places the hour with `measured.measure` and measures it with `decoupling.assess`: write no
    second way of either.
  - On the line is `ridden`'s to say: each half within `HELD_WITHIN` of the session's watts, a
    default no source gives, accepted by the athlete on 2026-12-29 as built (R833). The server
    sends the number and the sentence; the screen compares nothing.
  - No tool of the coach returns any of it (`tests/chat/tools/test_benchmark_points.py`).
  - On the screen it is `BenchmarksSection.tsx`. A write that changes a benchmark's effort,
    temperature or series asks it again: `askBenchmarksAgain`, or `askMarksAgain` for the
    conditions (`src/api/stats.ts`). A test of another thing that opens Statistics answers its
    read through `weekBarsRoutes` (`src/test/statistics.ts`).
- The methodologies' routes (`app/api/methodologies.py`) read
  `request.app.state.methodologies`, never the directory. The choice is
  `planning_setting.methodology_id`, written by `app/athlete/methodology.py` alone,
  only where it differs and holding the athlete's row; nothing clears it, and an id
  no longer installed counts as none chosen and is answered as `gone`. A share
  goes out as a fraction and a duration as seconds, and a primitive speaks through
  its own sentence. Since step 20 of stage 3 they answer a file's `meant_for` (with
  its sentence), each template's `distance` and `long`, a phase's own
  `key_templates` (null when the base's), and `not_meant_for_goal`: the fixed
  sentence `store.NOT_MEANT_FOR_GOAL` when the methodology chosen is not meant for
  the goal of the week Generate makes now (`store.not_meant_for_goal`, over the
  pure `meant_for_goal`, the one place that decides it), which `GET /plan` answers
  too and nothing refuses; `PUT /methodologies/chosen` reads it with the route's
  clock, and a read without a clock, as the coach's, answers it null.
- A phase's length (spec 9.2): a build or a peak says `weeks` in the file, the base
  takes what remains and the taper lasts its progression's `weeks`. How long a
  phase lasts in a plan is `LoadedMethodology.weeks`, which the outline asks; do
  not work it out again. `weeks` is not a block and is never merged. A taper's last factor
  (`Taper.last_factor`) is what a lighter day before a B event weighs in its
  week's target (spec 9.4, 10.2); a file whose taper keeps the step cycle has
  none, and a lighter day then weighs 1. One cycle of
  build and recovery weeks runs through base, build and peak: their load
  progression is a `step_cycle` with the file's `build_weeks` and
  `recovery_weeks`, and a `taper` belongs to the taper phase alone. The outline
  counts on both, so do not loosen either cross-check.
- The plan in memory (`app/planner/model.py`, spec 10) is frozen dataclasses with
  no behaviour beyond sums. Their constructors refuse what no plan can hold, with
  a `ValueError` and a test for each refusal, so the validator never meets it: a
  fault a plan can have is an invariant, not a refusal. A session's end is seconds
  from its day's midnight and is never wrapped. A session is held to its sport's
  environments and anchors by its constructor. A step's target is `range` (stored
  as `fraction`, or as `offset` against `css`), and a swim step by distance keeps
  its `metres` beside its seconds. The snapshot holds five thresholds: `ftp` in
  watts, `lthr` in beats per minute, `threshold_pace` in seconds per kilometre,
  `css` in seconds per 100 m and `run_lthr`, the run's LTHR, in beats per
  minute. A step's heart rate ceiling is `PlannedStep.hr_ceiling`
  (`PlannedHrCeiling`: `below_lthr`, a whole number from 1, and `beats`, whole
  or None), None for a step without one. An event as the planner reads it is
  `EventDay` (`day`, `priority` A, B or C, `light_days`, 3 to 5 for a B event and
  0 otherwise), refused by its constructor otherwise; `WeekInputs.events`,
  `PlanInputs.events`, `OutlineInputs.events` and `WeekContext.events` are tuples
  of it, empty by default. Every rule of events is `app/planner/events.py`
  (`event_days`, `closed_days`, `light_days`, `keys_given_up`, `day_weights`),
  pure, which the validator, the outline and the builder ask: never write one
  again.
- The zone of a step is decided in `app/planner/zones.py` alone, by the middle of
  its range against its own anchor's boundaries of spec 8.1, and a target is
  resolved in `app/planner/targets.py` alone (`resolve`, a half going up). The week
  builder and `S-TARGET` call the same function; do not round a target anywhere
  else. A resolved pace has its faster end, the smaller number, first.
  `seconds_by_distance` (`targets.py`) is the only place a distance becomes time,
  and the validator calls it too. `hr_ceiling_beats` (`targets.py`) is the only
  place a heart rate ceiling's beats are worked out: the LTHR of the session's
  sport less `below_lthr`, None without that LTHR. The boundaries are defaults the athlete has not
  reviewed (R9). A stored session is set on other thresholds by `on_thresholds`
  (`sessions.py`, "Apply thresholds"), which calls those three and
  `planned_load`, and nothing else: a field added to the snapshot or to a step is
  added there by hand (spec R126), and `can_set` says whether it can.
- The validators (`app/validation/`, spec 11.1) return every violation and never
  raise on what the constructors accepted; whether one is hard or a warning is the
  caller's. Every case is a row of `CASES` in `violation.py`, with its unit and a
  fixed sentence that holds no number and nothing of the athlete's: a new way to
  fail is a new case there, never a number or a value in a sentence. `in_order`
  sorts by the table of 11.1, then by where, then by case; keep every check going
  through it. A float is compared with its bound allowing `ON_THE_BOUND` (1e-9).
  Each week reads the bounds of its own phase, merged, and a rule that phase does
  not name is not checked. The sane bounds of `S-TARGET` by anchor are
  `_TARGET_BOUNDS` (`week.py`): a new anchor needs its row there and its cases in
  `CASES`. `S-TARGET` also judges a heart rate ceiling: beats other than the
  snapshot's (`hr_ceiling_not_derived`) or outside 30 to 250 bpm
  (`hr_ceiling_below_min`, `hr_ceiling_above_max`). `W-CROSS` is checked on every week with the defaults of spec 10.4 in
  code (`KEY_RUN_AFTER_KEY_RIDE_HOURS_MIN`), not read from a file, and looks back
  on the week before like `W-SPACING` and `W-HARDROW`, reporting only the week's
  sessions. A day with a ride and a run is reported unless all of them are legs
  of its brick; `long_run_after_long_ride` reads only a long run, and has no
  brick exception: since step 20 of stage 3 a long ride and a long run are
  `is_long` (`app/validation/week.py`), reason `long` or a key session of a
  template the phase marks long (`long_key_ids`, over the phase's whole list).
  The week builder reads two of its rules from `app/validation/week.py`,
  `NEVER_ON_ONE_DAY` and `after_a_long_ride`: change
  them there, for both.
  Since part 2 of step 15 a week is checked against the events near it
  (`WeekContext.events`): `W-KEYS` counts each B and C event of its days as a key
  session overall, never per sport, and reports `above_max` only when the week
  holds a key session; `W-HARDROW` reads every event's day as a hard day, reports
  a run once by its three rules, and a run that holds an event's day as
  `too_many_beside_event`; and `W-EVENT`, after `W-LONG`, holds
  the lighter days before a B event to no key session, no brick and no session
  longer than `easy_least` (`key_on_light_day`, `brick_on_light_day`,
  `longer_than_least`). Since the double-threshold-days step, on a phase whose
  file has a `double_days` block alone: `W-DOUBLE`, after `W-SPACING` (nineteen
  invariants with `W-EVENT`; twenty since part 2 of step 16 with the outline's
  `B-FOCUS`, after `B-TAPER`, in `app/validation/outline.py`), judges every day of the week of two key sessions or
  more, never one of the week before, in five cases (`more_than_two`,
  `not_threshold`, `above_first_level`, `too_soon_after_first`, measured from the
  end of the first session to the start of the second, and `too_many_days`);
  `W-SPACING` takes the second session of every double day, of the week and of
  the week before, out of the pairs, so a double day is one unit measured from the
  start of its first session both ways; and `W-KEYS` counts a double day once in
  the week and once for each sport it holds. A phase without the block is judged
  exactly as before, which properties hold. `easy_least` and `STEP` live in `app/validation/week.py`,
  and `fill.py` reads them, so the builder and the check cannot differ. With no
  event every check answers as before, which properties hold. `W-SPACING` and
  `W-CROSS` read no event.
  Since part 1 of step 17, a week after an A event (`after_an_a_event`, below)
  holds no key session whatever its kind, a taper week included: `W-KEYS` holds it
  to no least (no `below_min`; the most and the per sport counts hold), and
  `W-EVENT` reports each key session in it, a test included, as
  `key_after_a_event`, after its three cases; the invariant's text names it, and
  the count of invariants stays twenty. `B-TAPER` does not compare a taper week
  with a recovery week before it (met only after an A event; the athlete's answer
  of 2026-12-10, "Recovery, then taper"); every other pair is compared as before.
  Since part 2 of step 17, `P-PHASES` lets one phase name stand twice in a row when
  exactly one of the two has a marker goal's focus (`_split_by_focus`), and
  `B-FOCUS` checks its two cases only on an outline with no event; with an event it
  checks one, `holds_event` (a phase with a focus holds the event's day), by the
  checker's ruling R-a, since `PlanPhase` already refuses a focus on a peak or a
  taper; its invariant's text says so, and the count stays twenty.
- Bricks (spec 3.4, 10.2 "Bricks as built", 11.1): the four kinds in race order
  (`BRICKS`), the main leg (`main_leg`: the bike when there is one, else the run)
  and `kind_of` live in `app/athlete/bricks.py` alone. A session's place among its
  day's brick's legs is `PlannedSession.brick`, from 1 to 3, None for no leg, the
  last field and None by default. `S-BRICK` (after `S-WINDOW`, six cases) judges
  a day's legs: numbered 1 to n with n at least two, of a kind, back to back with
  no transition, no key leg, in one window, alone on the day. Three checks make
  room for a brick and for nothing else: `S-WINDOW`'s `window_shared` lets a leg
  after only legs share its window, `W-CROSS`'s `ride_and_run_same_day` passes a
  day whose rides and runs are all legs, and `S-DAYMAX` counts a day's brick as
  one session. A week with no leg is judged exactly as before. A brick missing its
  main leg is `legs_misnumbered`, and the week builder relies on that refusal to
  keep a held brick whole: do not loosen it.
- The outline (`app/planner/outline.py`, spec 10.2) is pure: no table, no clock, the
  same inputs give an equal outline. It reads the methodology through its
  primitives (`StepCycle`, `Taper`) and `LoadedMethodology.weeks`, and projects
  fitness with `app.athlete.fitness.averaged`, the step the daily series uses; it
  does none of their arithmetic again. A rule of the cycle or the taper belongs in
  the primitive, a rule of weeks and phases here. How a week's load is spread for
  the ramp (`spread`) is shared with `W-RAMP` of the outline: change it in one
  place. Its own checks (`validate_outline`) must find nothing in any outline it
  makes, which a property holds. It takes a ceiling by phase (`ceilings`), which
  `app/planner/ceiling.py` works out with the week builder itself. Since part 2
  of step 15 it takes the events near its weeks (`OutlineInputs.events`): a week
  whose days do not all weigh 1 (`day_weights`) has `weights`, and aims at the
  target the same week would have without its B and C events times
  `events_ratio` (its weights added up over its planned days, `_weighed`), and
  is spread by its weights for the ramp (`spread_week`), which `W-RAMP` and
  `B-TAPER` (`_compared`) read too. A week with no weights is worked out exactly
  as before.
  The week after the week of an A event (the athlete's pick 3 of step 17, spec
  10.2, "A season of several goals, as built (part 1)") is decided by
  `after_an_a_event` in `app/planner/events.py` alone (an A event among the week's
  events in the seven days before its Monday), which the outline,
  `first_position`, the week builder's `_counts`, the brief's limits, `W-KEYS` and
  `W-EVENT` ask: never decide it again. The outline makes its first week a
  recovery week when it comes after an A event and is not a taper week, whatever
  its counted place, with or without an event or a goal (`_progression`); the
  weeks after keep their places. A plan with no event and no goal takes the
  cycle's last place there (`plan.first_position`), whatever the week before's
  copy keeps. Its one week is a default no source backs (R201). The week builder
  tries only the count of none in such a week (no key session, no double day, no
  focus, no test, which is left out by step 16's rule), and a brief of the week
  names none (`BriefLimits.after_a_event`); `W-DIST` is not loosened, so on
  Polarized it stops just under 4 h, short of its recovery load (the athlete,
  2026-12-10, "Accept the lighter week"), and the next week's rotation starts
  again from the first template ("Accept the restart"). A week that comes after
  no A event is built exactly as before.
  Since part 2 of step 17 (spec 10.2, "A marker goal beside an A event, as built
  (part 2)") it takes a marker goal beside an A event (`OutlineInputs` with both
  `event_day` and `goal`, refusing only a goal whose test week is after the
  event's week): the weeks, their phases, places, kinds, targets and `set_by` are
  the event's, exactly the outline without the goal (`weeks_counted` and
  `_progression` take the goal's own counting only with no event), and the event's
  phases are split where the focus begins and ends (`_phases` grouping by name and
  focus, `focus.focus_beside_event`), so a base or a build may come twice or three
  times in a row; `PlanPhase` takes a focus on a base or a build. The counting back
  from the event is written once (`_phase_counted_back`, `_place_counted_back`) and
  shared with `cycle_week`, which answers a week's phase and kind in an event's
  cycle without an outline (`CycleWeek`) and does not know the week after an A
  event: a caller that needs that asks `after_an_a_event` itself.
- The week builder (`app/planner/week.py`, spec 10.2, 10.3) is pure, like the
  outline, and puts together parts that each own their rules: a session from a
  template (`sessions.py`), its planned load (`load.py`), where the key sessions go
  (`schedule.py`), where the easy rides go and how long each is (`fill.py`). The
  validator judges every placement and every amount of easy riding; the builder
  writes none of its rules again. What the two share is read from
  `app/validation/week.py` (`sessions_per_day_max`, `long_session_sessions_min`,
  `ON_THE_BOUND`), and `allocate` makes `W-LONG`'s own comparison, share x total
  with that allowance (`_longest_allowed`): change one and you change the other.
  A week of the bike alone, the default, must stay byte for byte what it was:
  the cyclist's fixture, the tests of stage 2 and the oracle of stage 2's slots
  in `test_week_sports_properties.py` hold it. Across sports each rule has one
  place: the split in `SHARES` and `furthest_behind` (`fill.py`), defaults the
  athlete has not reviewed (R9); the easy slots of every sport in
  `slots_by_sport` alone (`fill_slots` is its bike); the key templates a week
  takes in `key_cycle`, `_first_after` and `_choose` (`week.py`); the states of
  the easy training in the walk of `_Easy`. A ride and a run never share a day
  but as legs of one brick. Sentences by sport are `reason_sentence` (`model.py`) and
  `limited_by_sentence` (`week.py`), and the API says every week's limit through
  them, and every reason through `benchmarks.session_reason_sentence`, which asks the
  first (the benchmark ride's is its own), the plan's sports read from its stored copy
  (`sports_planned` in `stored.py`, the bike alone when it names none);
  `REASONS` and `LIMITED_BY` stay the bike's. Open water is never planned (spec
  R51): a swim goes to the pool alone.
  Since step 14 of stage 3 it builds around kept sessions (`WeekInputs.kept`, a
  tuple of sessions on days of the week, spec 10.2 "A week built around kept
  sessions, as built"), which is how "Make again" is made: a kept session counts
  wherever a placed key session does, a window its time overlaps is taken
  (`free_windows`), a day with a kept leg of a brick is closed, and a violation
  counts only when its invariant, case and where are not among those the kept
  sessions break alone (the baseline, `finding`, `_baseline`), for the week's
  rules too. On a day that holds kept sessions `place_keys` checks the day's most
  and `NEVER_ON_ONE_DAY` itself (`room_beside_kept`), because the baseline would
  hide a session added on a day the kept ones already overfill: keep that check.
  Each count of key sessions includes the kept ones, and a sport whose kept
  sessions hold its long one gets no second (`long_kept`, `kept_easy`). A week
  with nothing kept must stay byte for byte what it was: checked on 4,000 drawn
  weeks against `main` before the step and held by a property in
  `test_week_kept_properties.py`.
  Since part 2 of step 15 it takes the events near the week (`WeekInputs.events`):
  each B or C event of the week's days gives up one key session at the most and
  the least (`_counts`, `keys_given_up`), `W-EVENT` judges every placement
  (`JUDGED`), a slot on a lighter day lasts its least (`slots_by_sport`'s
  `lighter`), a lighter day is never the long session's day (`_long_one`), and a
  sport whose first slot is on one has no session called long that week. A week
  with no event near it, or only far ones, must stay byte for byte what it was:
  held by properties in `test_week_events_properties.py`, with the validator's
  (`tests/validation/test_week_events_properties.py`) and the outline's
  (`test_outline_events_properties.py`).
- Where a week's bricks go is `app/planner/bricks.py`: `asked` (a brick on a
  planned day that is not the rest day, every sport of its kind planned; any
  other is not looked at, so a brick of a sport not practiced is kept and not
  planned), `brick_slots` (the window of its day where the main leg may last
  most, by `_fit`, the other legs their sport's first easy template's least),
  `legs` (the legs that are not the main one, back to back around it) and
  `left_out` with its one sentence `LEFT_OUT`; since part 2 of step 15 a brick
  on an event's day or a lighter day is not asked (`asked` with the events,
  `on_an_events_days`) and is said by `left_out_sentence` with
  `LEFT_OUT_FOR_AN_EVENT`, `left_out` keeping its shape. The main leg is a `Slot` with
  `after` (seconds after its window's start) and `brick` (its place); every other
  slot has 0 and None. In `slots_by_sport` a held brick's day is closed to every
  other session, its main slot is a candidate of the main sport alone, taken by
  the long ride's or the long run's rule when it is on that day, else right after
  them, and its other legs are time of their sport (`_Taking`) but not sessions of
  the day. `_Easy` keeps those legs outside the states, like key sessions that are
  not key, and asks `allocate` for at least the slots that reach the main slot
  (`at_least`), so a held brick is whole in every week built. The brick days are
  wishes to the key sessions in four passes (`_passes`: the long days give way
  before a brick day does); a brick whose day took a key session is left out of
  that count's week; and when no count has a week, `weeks_by_count` drops the
  earliest brick and works the week again, the last try being the week without
  bricks, so Generate never refuses because of a brick. A week with no brick
  asked must stay byte for byte what it was: checked on 3,000 drawn weeks
  (`week_inputs` and `sports_week_inputs`, `build_week` and `ceiling.heaviest`)
  against `main` before the step, and held by a property in
  `test_week_bricks_properties.py`.
- Double threshold days (spec 9.5, 10.2 "Double threshold days as built", 11.1;
  R77): what a double day is has one definition, `double_days` in
  `app/planner/doubles.py`, pure, which the validator, the week builder, the
  plan's store and the routes all ask: on a phase whose file has a `double_days`
  block, a day of exactly two key sessions, both threshold (`is_threshold`: key
  and category `moderate`). No session carries a mark and no column says it: do
  not add one. The level, the hours, the sports and the weekday are faults
  `W-DOUBLE` reports, not part of the definition. Call it a double day, a double
  threshold day or `double_days`/`doubles`, never a bare "double", and never a
  brick: a brick is `app/athlete/bricks.py`'s. `WeekInputs.doubles` and
  `PlanInputs.doubles` are weekdays in weekday order, each once, none by default,
  else a `ValueError`. The builder's rules each have one
  place in `doubles.py`: which weeks wish them (`wished`: the athlete's days in a
  `build` week, none otherwise; the plan, the copy's readers, "Make again" and the
  reference weeks ask it); which wished days a week tries (`asked_days`, R1:
  planned, not the rest day, no kept session, no brick asked, not an event's day
  nor a lighter day before a B event, none when the brief names key sessions or a
  day may hold one session, then the first `per_week_max`); what each holds
  (`planned_doubles`, R2: window pairs earlier first, then `SPORT_PAIRS`, a later
  day preferring pairs without an earlier day's land sport, threshold templates
  only, one sport twice the longer work step first, two sports carried on from the
  week before, each at its first level from its window's start, the second at
  least `hours_between_min` after the first ends; never a ride and a run); and
  which were left out, with one fixed sentence (`left_out`, `LEFT_OUT`).
  `weeks_by_count` (`week.py`) tries all of them, then without the earliest, down
  to none (R3); a try with double days is answered only with a week within its
  target (a ruling of the checker), and the last try is exactly the week without
  them, so Generate never refuses because of one. In a try a count is of key days
  (`_counts_beside`, `_choose_beside`, the first single session of category
  `high`), with the events' `keys_given_up` taken first. The double days' sessions
  go in with the kept sessions but are judged (`JUDGED` holds `W-DOUBLE`), their
  days hold nothing else, and on a phase with the block the search puts no key
  session on a day that holds one (`one_key_a_day` in `schedule.py`, R4). The
  ceilings read none. A week with no day wished must stay byte for byte what it
  was: checked on 3,000 drawn weeks each of `sports_week_inputs` and
  `bricks_week_inputs` (with `ceiling.heaviest`), `brief_week_inputs` and
  `kept_week_inputs` against the commit before, and against `main` after the
  merge of step 15 (with `events=True` too), and held by properties in
  `test_week_doubles_properties.py`. Rule A is the athlete's decision of
  2026-12-09: the builder's rule of choice (`_chosen`) stays, so a week with two
  double days holds no high session where the week without it is nearer the
  file's aims (R145). Do not add a rule that takes the high session beside them
  without the athlete's decision.
- A plan with a marker goal (spec 10.2, "A plan with a marker goal, as built",
  11.1; step 16 of stage 3, part 2): every rule of the goal for the planner is in
  `app/planner/focus.py`, pure, which the outline, the builder, the plan, the
  store, the editing and the routes ask: the test week and the block's first day
  (`test_week`, `block_first_day`, by `app/athlete/week.py`'s weeks), whether a
  goal is read for a week (`read_for`), a week's focus and whether it holds the
  test (`focus_of`, `holds_test`), the cycle's place of a week counted back from
  the test week (`place_of`), how many key sessions the focus sport takes
  (`focus_counts`: half rounded up, within its most, a default no source backs,
  R171), the two rotations taken in turn (`alternated`), whether a week holds its
  test (`test_held`) and the fixed sentences `TEST_LEFT_OUT` and `AFTER_TEST`,
  which hold no number. A goal as the planner reads it is `MarkerGoalRead`
  (`model.py`). The outline with a goal and no A event (`OutlineInputs.goal`) is
  all base, a plain base then a base with `PlanPhase.focus`, to the test week, the
  cycle counted back so the test week takes the last place (R170); `B-FOCUS` holds
  that the focus phase is last and ends on a recovery week, and `P-PHASES` lets a
  base with a focus follow a plain base. Beside an A event the outline is the
  event's, split by the focus (the outline's bullet, above). The builder's focus (`WeekInputs.focus`) is
  `_focus_chosen` and `_templates_of` in `week.py`, and changes nothing for one
  sport, a phase with no key template of the focus sport, a brief that names key
  sessions or a try with double days; a `first` given with a focus is a
  `ValueError`. Its test (`WeekInputs.test`) is tried first as the week's one key
  session (`sessions.test_session`, category `TEST_CATEGORY`, `high`, no level, no
  heart rate ceiling; `can_make_test`) placed latest first (`place_keys` with
  `latest_first`), answered when it has a week, above its target or not, else the
  week is built without it; a kept session that is the test is the week's test.
  The day before the test is light (`_eve`, `_lighter`: its easy sessions at their
  least, no long session, no brick; the athlete's decision of 2026-12-10, R175),
  the builder's rule alone and no invariant: each try goes light eve, then as
  before, then without the test. In a test week the brief's `keys_least` and
  `keys_most` are 0 (`BriefLimits.test`). `PlanInputs.goal`, `.test` and
  `.tests_sha256` come all three or none (`_hold_goal`); with a goal the first
  position is 0, the ceilings read none, and a session is titled by `title_of`
  with the tests. The copy writes `"marker"` (marker, day, block weeks, test id,
  `tests_sha256`, place) only for a plan that read a goal, read back strictly by
  `marker_planned` (`MarkerPlanned`), so a plan with none keeps its copy byte for
  byte and `PARAMETERS_VERSION` stays 1; `week_before` takes the copy's place.
  Which goal Generate reads is `store.goal_read` alone, its rule written once in
  `_goal_chosen`: among goals not set aside those `read_for` reads, the earliest
  test week, a tie going to the newest stored; a goal of a sport not planned is
  not read. Since part 2 of step 17 an A event no longer stops it: beside the
  plan's own A event (`_own_event`, below) only a goal whose test week is not
  after the event's week is a candidate (`focus.read_beside_event`), a later one
  waiting for the event; a B or a C event changes nothing. `PlanInputs`
  (`_hold_goal`) and `OutlineInputs` refuse only a goal `read_beside_event`
  rejects. Beside an A event the focus is `focus.focus_beside_event` (the block's
  weeks that are a base or a build week of the event's outline, never the event's
  own week) and the test is asked only by `focus.asks_test` (the test week when it
  has that focus), both with the week's phase, the plan's in `_week_focus` and
  `_test_asked` (the one place for the week built and `BriefLimits.test`); with
  no event they are `focus_of` and `holds_test` exactly. A test week in a peak or
  a taper week or the event's week asks none and says `focus.TEST_IN_LAST_WEEKS`.
  The copy of a plan with an A event and a goal writes `"place": null` beside its
  `"event"`, which `marker_planned` reads strictly (`MarkerPlanned.place` None
  exactly when the copy holds an event), and `week_before` asks the copy's event
  first. Generate stores each phase's focus (`plan_phase.focus`, migration 0031,
  on a base or a build phase since migration 0032). A stored week's goal, focus
  and test are read in one place, `stored.focus_read(copy, week, phase)`
  (`FocusRead`), with the week's stored phase and the copy's A event; the routes'
  `_week_focus` and `_week_test`, `store.test_left_out_of` and the editing's
  `_rebuild` ask it. `stored.test_left_out` (pure, with the week's phase, false
  where no test was asked) and `store.test_left_out_of` (false for an edited week
  or a file not installed as it was) say a test left out, and
  `stored.test_sentence` the week's sentence (`TEST_IN_LAST_WEEKS` whatever its
  sessions, else `TEST_LEFT_OUT`); `goal_changed` (`app/api/plan.py`)
  compares by marker, day and block weeks, a test week gone by being no change.
  Names of these that start with `test_` carry `__test__ = False`, or pytest
  collects them. A week with no focus and no test must stay byte for byte what it
  was: checked on 11,000 drawn weeks against `eecf4e7` and held by properties in
  `test_week_focus_properties.py`, `test_outline_focus_properties.py` and
  `test_plan_properties.py`. A plan with an A event and no goal, and a plan with a
  goal and no event, must stay byte for byte what they were before part 2 of step
  17: checked on 12,500 drawn outlines and 2,000 drawn plans against `origin/main`
  (the writers' claims) and held by properties in
  `test_outline_focus_event_properties.py` and
  `test_plan_focus_event_properties.py`.
  A distance comes only from the plan's own A event (`own_distance`): a plan with
  a marker goal and no A event is a plan of no distance, so on a file with
  distances it takes the key templates with none and `not_meant_for_goal` warns;
  a plan with an A event and a goal beside it takes the event's distance, as
  without the goal. A test's id is refused at the start when it
  is any template's id in any merged phase (`apart_from_templates`), so a test is
  never long; in `weeks_by_count` the test's try comes before the double days'
  tries, and each try goes through `_with_bricks` with the long key session's L3
  and L4 (merge of part 2 of step 16 into step 20 of stage 3).
- The benchmark ride in a recovery week (spec 10.2, "The benchmark ride in a recovery week, as
  built (part 1)" and "(part 2)", 10.8, 12.1): every rule of it for the planner is in
  `app/planner/benchmarks.py`, pure, which the builder and the plan ask: which weeks wish it
  (`wished`), which days are tried and when it starts (`days_tried`, the latest first), the ride
  itself (`ride_of`, as the editor makes it), whether a week holds it rightly (`held`) and whether
  it was left out, with one fixed sentence (`left_out`, `LEFT_OUT`). Never write one again.
  - `WeekInputs.benchmark` and `PlanInputs.benchmark` are the ride and the FTP of its series, none
    by default, else a `ValueError` (never beside a `test`, never without the bike). The builder
    takes it as given; which week is asked is `plan.benchmark_asked` alone. The ceilings read
    none.
  - Its try in `weeks_by_count` is outside every other: the ride's day, then the double days, the
    bricks, each count, L4. The week without the ride is worked first and is the very answer when
    no day has one, so Generate never refuses because of a benchmark.
  - A day's try is the answer only within the week's target, held rightly and with no fewer key
    sessions than the week without the ride. The ride is judged by the validator with nothing
    excused: do not take it into the baseline, and do not loosen a check for it.
  - Its day holds nothing else, and the day before it no key session (`place_keys`'
    `closed_days`). It counts as an easy ride the week holds and is never called long.
  - Rulings A, B, D and E are the checker's, not reviewed by the athlete (R851 to R853, R855).
    That a long ride may stand the day before is the athlete's choice of 2026-12-30: do not keep
    it off (R856).
  - A week with the ride may come out lighter than the week without it, by the athlete's decision
    of 2026-12-30: do not add a floor (R854).
  - No session carries a mark or a new field: a ride is known by its template's id.
  - A week not asked for one must stay byte for byte what it was: checked against
    `origin/development` on drawn weeks and plans, and held by properties in
    `test_week_benchmark_properties.py` and `test_plan_benchmark_properties.py`.
  - Generate reads the series in one place, `store.own_benchmark` (none for a plan without the
    bike or a series that takes no ride). The routes hand the installed rides
    (`app.state.benchmarks`); `store.benchmarks_read` alone says that None reads the file that
    ships, and only the coach's tools and the reads of a week for the coach or the engine hand
    none, so that `app/chat` did not change (R871). A new caller under `app/api` hands them.
  - The plan's copy writes `"benchmark"` (`id`, `ftp`, `ride_sha256`) only for a plan whose week
    was asked for the ride, held or not, read back strictly by `benchmark_planned`, and it is
    compared; `PARAMETERS_VERSION` stays 1. Whether a ride is the same one is
    `benchmark_rides.sha256_of` alone, for a series and a copy alike.
  - A ride left out is worked out when read, `stored.benchmark_left_out` (pure) and
    `store.benchmark_left_out_of` (none for an edited week), and answered as `benchmark_left_out`,
    a `Sentence`, by a generated week and a week made. Planning says it as given.
  - What "Make again" does with the ride is `_benchmark_rebuilt` alone (`app/editing/store.py`): a
    standing one is kept, a deleted or replaced one planned again from the copy, a skipped one
    not. It does not read the series again, and reads the events as they are now (R872, R873).
    Generate again drops a skip like any edit, and plans the ride anew.
  - No rule holds a week to one ride: one may be added by hand beside the one Generate planned. Do
    not refuse or warn of a second without the athlete's decision (R878).
  - A benchmark ride's reason is `fill`, stored and in `reason.case`; its sentence alone is its
    own (`REASON`), chosen when read from the template id by `benchmarks.session_reason_sentence`.
    `_reason` (`app/api/planned.py`) alone asks it, the one place a `SessionReason` is made, for a
    stored and a made session alike. `tests/planner/test_benchmark_reason.py` fails when another
    module names either function or makes a `SessionReason`: take the answer's reason and never call
    `reason_sentence` yourself. Add no value to `Reason`, and ask `is_benchmark`, never the case, to
    know the ride (spec 10.1, R879).
  - No tool of the coach names `benchmark_left_out`, nor anything of a series: the wall test is
    `tests/chat/tools/test_benchmark.py`. A drafted recovery week lists the ride as any session,
    with its own reason. Naming it in a tool or in the prompt is the athlete's decision, with
    their real-call check (R876).
- The plan's distance (spec 10.2, "The plan's distance as built"; step 20 of stage
  3): a named triathlon format or None, held by `PlanInputs.distance`,
  `WeekInputs.distance` and `Editing.distance` (`hold_distance` in
  `app/planner/distance.py`, else a `ValueError`). It is decided in one place,
  `store.own_distance`: the format of the plan's own A event (`_own_event`, the
  event `event_and_closed` reads, since step 17 the next A event by its day) when it is a triathlon of a named format that some
  key template of the plan's file carries; None otherwise, a file that reads no
  distance reading no event for it (`distance_read`). The phase a plan reads is
  `planned_phase` (`distance.py`): the merged phase with its key templates
  replaced by `key_templates_for`'s group, the same object when the group is the
  whole list. Every reader of a phase's key templates for a plan reads it (the
  builder in `weeks_by_count`, the focus's rotations `_focus_chosen` included, and
  `_hold_to_the_week`, every function of
  `ceiling.py`, the brief's limits in `plan._held`, `ready.missing`,
  `reads_run_lthr`, `snapshot_in_force`, the templates a command may name in
  `_Applying.keys`); whatever finds a stored session's template by its id, and the
  validator, read the phase's whole list. "Make again" and every edit take the
  distance of the plan as made (`distance_planned` of the copy). A plan of no
  distance must stay byte for byte what it was, held by properties on files with a
  family laid on (`distances_laid`, `test_week_distance_properties.py`).
- The long key session (spec 10.2, "The long key session as built", L1 to L6; step
  20 of stage 3): a key session of a template marked `long` is its sport's long
  session. One reading, `long_key_ids`, `is_long` and `long_sports` in
  `app/validation/week.py`, read by `W-CROSS`, `slots_by_sport` (`long_ids`),
  `_Easy` and `_count_week`. It wishes its sport's long day, one pass before the
  passes with it pinned there (`_long_days`, `_Search.pinned` in `schedule.py`),
  and is placed as any key session where that fails (L1); its sport gets no easy
  session called long (L2); a sport whose long session the kept sessions, the
  try's double days, a brief's `long` or a brick of the try on its long day holds
  (`_said_by_bricks`), or whose earlier template in the count is long, takes the
  next template not marked long instead (`_instead_of_long`, `_next_not_long`, L3);
  a count that has no week with one is worked again with every long one given way
  (`_with_bricks`, L4), so Generate never refuses only for it. The tries nest:
  double days, then bricks, then counts, then L4. A week whose phase marks no
  template must stay byte for byte what it was: checked on 4,800 drawn weeks
  against the commit before and held by properties (`long_laid`,
  `test_week_long_properties.py`).
- The week brief (`app/planner/brief.py`, spec 10.2 "The week brief as built"):
  what the athlete may set for the one week Generate makes, every field optional
  (`load`, `split`, `bricks`, `days`, `keys` of `KeyChoice`, `long`). It is pure:
  `limits_of` works out `BriefLimits` from the plan's own reading, and `check`
  answers the first case of `SENTENCES` the brief breaks, or None; a new way to
  fail is a new case there, in its place in the order of checks, which the tests
  hold. Each sentence is fixed, with no number and nothing of the athlete's; the
  three brick sentences of the rest day and the long days are the preferences'
  own. A brief chooses only within the limits: every target and step stays the
  code's (D1). What the form offers is worked out by the same module
  (`allowed`, `kinds_allowed`, `keys_least`, `keys_most`, each one fewer for each
  B or C event of the week (`BriefLimits.keys_given_up`), `long_bounds`, `long_lengths`,
  `long_planned`, `on_the_steps`), never again elsewhere. Since step 20 of stage 3
  the last case is `long_key_and_length` (`long_key_sports`): key sessions naming
  a template marked long beside a `long` length of the same sport, which the
  `WeekInputs` constructor refuses too; `long_planned` takes the phase's
  `long_key_ids` and answers None for a sport whose long session is a key one.
  `STEP_PERCENT` and
  `LEAST_PERCENT` (since step 15 of stage 3 in `app/athlete/split.py`, which the
  brief still offers under their names), the bricks' cadence and the 500
  characters of a reason are defaults no source backs (R65).
- The split a week is planned with is decided in one place, `_count_week`
  (`week.py`): a brief's split, else the athlete's own (`WeekInputs.shares`, exact
  fractions, None by default), else None for `SHARES`; the slots and the walk read
  that one value. `PlanInputs.split` holds the athlete's split as whole percents
  and its constructor refuses one not in sport order, not exactly the plan's
  sports or faulted by the rule; `shares_of` gives it to every week the plan
  builds, the ceilings (`ceiling.py`) and `why_empty` included, which never read
  a brief's split. `BriefReading.shares` and `shares_by` say what the week aims at
  with no brief, and whose. A week with no split of the athlete's must stay byte
  for byte what it was, which properties hold. A format changes no split (the
  athlete's decision of 2026-12-08, spec 10.2): do not make the split read
  `goal.format` or the legs. Since step 20 of stage 3 the format reaches the
  planner only as the plan's distance (`own_distance`), which chooses key
  templates and nothing else.
- A brief's load reaches the outline as `first_target` (`outline.py`), and
  `first_week` says what the methodology would fill in that week and the most
  it may carry; `set_by` is then `brief`. A load the athlete types above it is
  taken as typed (decided by the athlete on 2026-12-11, spec 10.2 "A load taken as
  typed"), refused only in a week that aims at nothing, and of its week only
  `W-RAMP` becomes a warning (`BuiltWeek.warnings`, stored in the plan's copy);
  every other rule stays hard. Since step C4 of the coach a brief the coach drafts
  is taken above the most the same way (spec 10.2, "The coach's brief above the
  most", closing R240). The reference load's look-back stops at
  the nearest build week whose load was set in a brief, that week included
  (`set_in_a_brief` of `reference_load` in `reads.py`, fed by
  `store._set_in_a_brief`). The builder reads each field of the brief in one
  place: the sports by day in `_windows_of`, the bricks in `_bricks_wished`, the
  key sessions in `_asked_keys`, the split through the shares `furthest_behind`
  and `slots_by_sport` read, the long sessions through `allocate`'s `first` and
  `_Easy`'s start. The `WeekInputs` constructor refuses what no checked brief can
  ask. A week with no brief, or an empty one, must stay byte for byte what it
  was, held by properties in `test_week_brief_properties.py` and
  `test_plan_properties.py`. A level is the template's `level_of` (`week.py`).
- `make_plan` (`plan.py`) checks a brief first and answers a `BriefRefusal`
  before any week is built; with a load it builds the outline again with
  `first_target`. `week_brief` is the one place a week's bricks are decided when
  its brief sets none (`bricks_by_default`: asked unless the generated week just
  before holds a standing leg of a brick, none with no week before), and the
  reference weeks call it too. `brief_reading` answers everything the brief's
  form shows, for `GET /plan/brief`.
- The numbers of a planned week come from `planned_load` and the templates of the
  methodology file, never from the frontend or a model (D1, D2). The load is by
  sport (`planned_load(sport, items, snapshot)`) and never reads a resolved
  target: a ride's and a run's read no threshold, so they do not follow the FTP's
  value; a swim's reads the snapshot's CSS, and so follows it.
- The week builder answers a week that passes every check or a `Refusal`, and never
  raises on inputs its constructors accepted, which a property holds. A refusal is
  a case of `SENTENCES` with its fixed sentence, which holds no number and nothing
  of the athlete's: a new way to fail is a new case there. The thresholds refuse
  in the order `no_ftp`, `no_lthr` (both only when the bike is planned),
  `no_threshold_pace` (runs), `no_css` (swims), each only for a template the week
  needs (`needed_templates`, by sport).
- The reference weeks (`tests/planner/reference.py`, spec 11.3) are sixteen fixtures
  that tests compare with the plans built anew. Three are planned with the
  Polarized file: the made-up cyclist's, `tests/planner/reference_weeks.json`, the
  made-up triathlete's, `tests/planner/reference_triathlon_weeks.json`, and the
  triathlete with a brick of bike then run on Saturday's,
  `tests/planner/reference_brick_weeks.json`, where a leg writes its place
  (`brick`) and a session that is no leg writes nothing of it. Two are the
  cyclist and the triathlete planned with the Pyramidal file, with no levels so
  every key template at its first: `tests/planner/reference_pyramidal_weeks.json`
  and `tests/planner/reference_pyramidal_triathlon_weeks.json`. Two are the
  same two planned with the Norwegian file, with no levels, the triathlete with
  a made-up run's LTHR of 170 bpm (`NORWEGIAN_CYCLIST`, `NORWEGIAN_TRIATHLETE`):
  `tests/planner/reference_norwegian_weeks.json` and
  `tests/planner/reference_norwegian_triathlon_weeks.json`, where a step with a
  heart rate ceiling writes `hr_ceiling` and one without writes nothing of it.
  The eighth is the triathlete on the Polarized file with a C event on Sunday
  2027-02-07 and a B event with 3 lighter days on Saturday 2027-03-06 before her
  A event (`EVENTS_TRIATHLETE`, `Athlete.events`, none for the others):
  `tests/planner/reference_events_weeks.json`, her three reference weeks and her
  two weeks with events (`which: "events"`), a week weighed by its events writing
  its `weights` and any other nothing of them. In the application an event could
  not stand beside an A event in force until part 1 of step 17; the planner takes
  a list.
  The ninth and tenth, since the double-threshold-days step, are the two on
  Norwegian naming double threshold days on Tuesday and Thursday
  (`Athlete.doubles`, `DOUBLE_DAYS`, none for the others), each week wishing them
  as `wished(athlete.doubles, kind)`: `NORWEGIAN_DOUBLE_CYCLIST`, the cyclist on
  Norwegian with a second window 17:30 to 19:00 on those days, in
  `tests/planner/reference_norwegian_double_weeks.json`, and
  `NORWEGIAN_DOUBLE_TRIATHLETE`, the triathlete on Norwegian exactly, in
  `tests/planner/reference_norwegian_double_triathlon_weeks.json`; a session
  writes nothing new for a double day. In `ATHLETES` they stand after the two on
  Norwegian, and the triathlete with events after them.
  The eleventh and twelfth, since step 20 of stage 3, are the triathlete on the
  Long distance file with no levels, for a half distance A event
  (`LONG_DISTANCE_HALF_TRIATHLETE`) and for a full one with her Wednesday window
  06:00 to 08:00 (`LONG_DISTANCE_FULL_TRIATHLETE`), each naming her distance
  (`Athlete.distance`, none for the others), which the ceilings and every week of
  her plan read, and starting on `LONG_DISTANCE_FIRST_MONDAY`, 2026-11-09
  (`Athlete.first_monday`, `first_monday_of`), so the file's 4-week build, 8-week
  peak and 2-week taper are whole:
  `tests/planner/reference_long_distance_half_weeks.json` and
  `tests/planner/reference_long_distance_full_weeks.json`, seven weeks each
  (the build's last build week, the peak's first four, `which: "peak"` after the
  recovery week, the taper's first, `which: "taper"`, and the event's), a week
  writing its `distance` and a session nothing new. In `ATHLETES` they stand after
  the two with double days and before the triathlete with events.
  The thirteenth, since part 2 of step 16, is `MARKER_TRIATHLETE`, the triathlete
  on the Polarized file with a marker goal for the FTP on 2027-02-28, a block of 8
  weeks (`Athlete.goal`, none for the others but the fifteenth), thirteenth in
  `ATHLETES`:
  `tests/planner/reference_marker_weeks.json`, her three weeks `focus`,
  `focus_recovery` and `test` (`_goal_which`), a week of the block writing its
  `focus` and the test week its `test`, any other week nothing of them. The
  athlete accepted all three of the triathlete's weeks on 2026-12-10, the test
  week as rebuilt with the light eve ("Accept, light day", then "Accept the test
  week").
  The fourteenth, since part 1 of step 17, is `SEASON_TRIATHLETE`, the triathlete
  on the Polarized file exactly with one more A event, already run on Sunday
  2027-01-03 (`SEASON_EVENTS`, `Athlete.events`), the day before her plan's first
  week, so that week comes after an A event; fourteenth in `ATHLETES`, after the
  triathlete with a marker goal: `tests/planner/reference_season_weeks.json`, the
  week after the event (`which: "after_event"`) and the next (`"next"`) before the
  three every athlete has, writing nothing new. The athlete accepted her five
  weeks on 2026-12-10 as rebuilt with no key session in her first week and the
  rotation started again ("Accept her weeks").
  The fifteenth, since part 2 of step 17, is `MARKER_EVENT_TRIATHLETE`, the
  triathlete on the Polarized file exactly with her A event on `EVENT_DAY` and
  beside it (`Athlete.beside_event`, `event_day_of`) a marker goal for the FTP on
  Sunday 2027-02-21 with a block of 6 weeks (`MARKER_EVENT_GOAL`), its test week a
  recovery week of her build phase; fifteenth in `ATHLETES`, after the triathlete with a
  season: `tests/planner/reference_marker_event_weeks.json`, her weeks `build` (a
  focus week), `recovery` (her test week), `after_block` (the week after the
  test week) and `event`, a week of the block writing its `focus` and the test
  week its `test`. Her targets are the triathlete's in every week. The athlete
  accepted her weeks on 2026-12-11 as built ("Accept it").
  The sixteenth, since step B4 of the benchmark rides, is `BENCHMARK_TRIATHLETE`, the triathlete
  on the Polarized file exactly but for a reference load of 150, with a benchmark series on her
  own FTP (`Athlete.benchmark`, none for the others); last in `ATHLETES`:
  `tests/planner/reference_benchmark_weeks.json`, her first recovery week (`which:
  "first_recovery"`), which holds the ride, before the three every athlete has, whose recovery
  week leaves it out. A week asked for the ride writes its `benchmark` (`ftp`, `held`), any other
  nothing of it. Her weeks change only when what the builder makes of the ride, or of the
  triathlete, is meant to change. The athlete accepted them on 2026-12-30 ("Yes, they read
  right").
  Which file an
  athlete is planned with is `Athlete.file`, the Polarized file by default, read
  through `methodology_of`. Change them only on purpose, made anew with
  `uv run python -m tests.planner.reference --write` from `backend/`, which writes
  all sixteen, and give the reason in the commit message; the cyclist's must come
  out unchanged unless the bike alone is meant to change, the triathlete's
  unless her weeks without a brick are, and the two on Pyramidal unless the
  Pyramidal file or what the builder makes of it is meant to change, nor the
  two on Norwegian unless the Norwegian file or what the builder makes of it
  is, nor the two with double days unless what the builder makes of double days,
  or of those two, is (the athlete accepted their weeks with rule A on
  2026-12-09), nor the two on Long distance unless the Long distance file or what
  the builder makes of a distance or a long key session is (the athlete accepted
  their weeks on 2026-12-10). The brick athlete's weeks follow the
  default cadence of `week_brief`: her Saturday brick is asked in weeks 2, 4, 6,
  8, 10 and 12. A change to what the builder answers for
  any of them means the athlete reviews those weeks again (`--show`, which prints
  all sixteen, for a week that wishes double days which it holds and which it
  left out, and for an athlete with a distance that distance and which key
  session is its sport's long one); the triathlete with events' weeks change
  only when what the
  builder makes of events, or of the triathlete, is meant to change, and the
  triathlete with a marker goal's only when what it makes of a goal, or of the
  triathlete, is, and the triathlete with a season's only when what it makes of
  a week after an A event, or of the triathlete, is, and the triathlete with an A
  event and a marker goal's only when what it makes of a marker goal beside an A
  event, or of the triathlete, is.
- The plan stored (spec 10.2, "The plan as built"): the rules of what Generate
  reads (`app/planner/reads.py`), what it still misses (`ready.py`), the plan made
  from them (`make_plan` in `plan.py`) and its stored form (`stored.py`) are pure
  and read no table and no clock. `app/planner/store.py` alone reads their inputs
  from the tables (`week_reading`, for a given week; `what_generate_reads` for the
  week Generate makes now) and stores what is made; it writes none of their rules
  again. Fitness and the reference load come from the series of the plan's
  sports added up (R31, 2026-12-07): the pure rules are `loads_done` and
  `fitness_of` (`reads.py`), which `store.py` feeds with the planned sports'
  series (`loads_by_sport`, `fitness_by_sport`) up to `series_last_day`, the
  last day of the series of all sports, which every sport's series shares.
  Since part 2 of step 15 Generate reads every event not set aside, of any
  priority, passed or not, by its day (`store.events_near`), from the Monday
  before the plan's first week to the Sunday after its last (`events_span`,
  `week_span` for one week, in `reads.py`); `event_and_closed` closes a B or C
  event's day from that reading; every week the plan builds takes them with the
  plan's own A event (`events_of`, `with_own_event`). Since step 17 of stage 3,
  part 1, the plan's own A event is `store._own_event` alone: of the A events not
  set aside whose day is not before the week's Monday, the earliest, read by its
  day and not by today (an A event passed inside the plan's own week is still its
  event, R202); `event_and_closed`, `goal_read`, `distance_read`,
  `not_meant_for_goal` and `not_planned_yet` ask it, and no reader of the planner
  asks the goals in force today. The plan's answer names the A events after its
  own whose day has not passed (`later_events`, `store.later_events`, beside
  `events_near`), worked out when read and stored nowhere, empty for a plan with
  no A event of its own. The copy writes
  `"events"`, `[day, priority, light_days]` sorted, its own A event left out,
  only when there is one, read back by `events_planned` (`events_built` adds the
  A event back), and `event_changed` compares the events near the generated week
  too, even once the plan's own event has passed.
  The stored form of a ride (`steps_to_json`, `snapshot_to_json`) keeps the six
  keys and the `{"ftp", "lthr"}` of stage 2, byte for byte, and tests pin that
  JSON. A step against `css` is stored with `offset` in place of `fraction`, and
  `metres` only when by distance; `threshold_pace` and `css` are written in a
  snapshot only when it holds them, so `PARAMETERS_VERSION` stays 1. `parameters`
  writes `sports` only when they are not the bike alone, and the long run's day
  only when the run is planned, the only plan that reads it, for the same
  reason: a bike plan's copy stays byte for byte as it was. So does `bricks` in
  its `preferences`: `[weekday, kind]` pairs in weekday order, only the bricks
  whose sports are all planned and only when there is one, read back by
  `bricks_planned`. A step's `hr_ceiling` (`below_lthr`, `beats`), the
  snapshot's `run_lthr` and the copy's `"reads_run_lthr": true` are each
  written only when there is one, read back by `stored.reads_run_lthr`, so a
  plan on a file with no heart rate ceiling keeps its JSON byte for byte;
  `store._snapshot` takes the methodology to know whether to read the run's
  LTHR. `planned_session`
  holds the bike, the run and the swim in the five environments (migration
  0019, whose downgrade the database refuses while a run or swim is stored),
  and a leg's place in `brick_leg` (migration 0022, null or 1 to 3), which
  Generate writes with the row and `session_values` reads back as
  `PlannedSession.brick`, so the week before's legs reach the next week's checks
  as legs; it is not one of the publisher's five. `parameters` writes `brief`,
  `brief_by` and `brief_why` only for a brief that sets something, and
  `bricks_asked` only when the preferences hold a brick the plan reads or one
  was asked, so a plan with neither keeps its copy byte for byte; `brief_by`
  and `brief_why` are in `NOT_COMPARED`. The readers `brief_planned`,
  `brief_filled` and `bricks_asked` refuse every shape they do not write, and
  `bricks_asked` falls back to `bricks_planned` for a copy stored before.
  `left_out` reads `bricks_asked`. The levels of the copy are
  `store.levels_last_planned`: the level each key template was last planned at
  among the key sessions that stand of the generated weeks before, a level of 0
  or none left out, so a plan with no level raised compares as before; with a
  plan's file that has a `double_days` block, the key sessions of every double
  day (`double_days` over whole rows) are left out too, since they stand at their
  first level and move no level. The athlete's double threshold days are read by
  Generate only when the file has the block in its base (`store.own_doubles`, the
  one place that decides it) and reach every week as `wished(doubles, kind)`;
  `parameters` writes `"doubles"` in `"preferences"` only for a plan that read
  one, read back by `doubles_planned`, which refuses every other shape, so a plan
  with none keeps its copy byte for byte and `PARAMETERS_VERSION` stays 1. "Make
  again" takes the plan's days as made, `wished(doubles_planned(copy), kind)`
  with the plan week's stored kind. The days a generated week was wished and does
  not hold are `stored.doubles_left_out` (pure) and `store.doubles_left_out_of`
  (none for an edited week or a file not installed as it was).
- A Generate request names the Monday of its week (`week_start`), and the server
  makes that week or refuses (`asked_week` in `reads.py`, spec 10.2): so the same
  request means the same week before and after it was carried out. The frontend
  sends `next.week_start` as `GET /plan` gave it and never works a Monday out.
- `generate` (`store.py`) is the one writer of `plan`, `plan_phase`, `plan_week`
  and new `planned_session` rows. It takes `lock_athlete` first, never the sync
  lock, and never changes or deletes a row of an earlier plan: generating a week
  again stores a new plan, and the week belongs to the newest plan of it. Since
  step 11 of stage 3 a session of the newest plan of a week is changed in place,
  and sessions are added to its week, by `app/editing/store.py` alone (spec 12.1,
  "Commands as built"); the five columns of what was published stay the
  publisher's (below). Nothing else writes a stored session, nothing deletes one
  (a deleted session is a status), and do not add code that does.
- "The same plan" is `same_inputs` over the copy of the inputs (`parameters` in
  `stored.py`), with the same methodology id and file hash: equal in every field
  but `NOT_COMPARED`. A new input of the plan must be added to `parameters`, or
  two plans that differ by it compare equal and the second Generate writes nothing.
  `parameters` writes `"split"` only for a plan made with the athlete's own split,
  so a plan with none keeps its copy byte for byte and `PARAMETERS_VERSION` stays
  1; `split_planned` reads it back and refuses every other shape. So does
  `"distance"`, written only for a plan made with one and read back by
  `distance_planned` (step 20 of stage 3).
- Generate reads the athlete's own split through `week_reading`:
  `store.own_split` gives it when it names exactly the profile's sports, else
  None, and the plan is made as with none. `own_split` (on `MadeFrom` and on a
  generated week, from the copy) and `event_changed` (`app/api/plan.py`: the
  copy's event, its name and day or none, is not the event `event_and_closed`
  reads now for the plan's week, or since step 20 of stage 3 the copy's distance is
  not `store.distance_read` now with the plan's file as installed, else the
  distance as made; one whose day has passed is no change) are worked out when
  read, like `thresholds_changed`; nothing stored changes when the
  event does. `BriefSplit.source` on `GET /plan/brief` is the reading's
  `shares_by`.
- What a generated week adds up to (`load`, `seconds` and `by_sport` of
  `GET /plan/weeks`) is worked out when read from its stored sessions that stand,
  and is not stored. `thresholds_changed` compares every threshold the plan is made with,
  by its sports, and the run's LTHR for a plan that read it, as in force on the
  week's last day by what is confirmed now, with the week's thresholds
  (`week_thresholds_read`, spec R13), not the plan's snapshot: after "Apply
  thresholds" it is false. `MadeFrom`'s five thresholds (`ftp`, `lthr`,
  `threshold_pace`, `css`, `run_lthr`) answer those week's thresholds from the
  same reading, and `thresholds_applied` is true exactly when they are an apply's
  that stands, which `history.applied_thresholds` says from the stored changes
  and never by comparing values; Planning's Made from says one sentence then
  (`MadeFromSection.tsx`), comparing nothing. So are a week's bricks left out (`left_out`, by the planner's
  `left_out` over the copy's `bricks_planned` and the stored sessions, each with
  `LEFT_OUT`; none for an edited week, `GeneratedWeek.edited`) and a session's
  `brick` (kind, leg, legs): `brick_of` (`app/api/planned.py`) works it out from the
  listed legs of its day in its plan week, None on legs an edit leaves that make no
  brick, which is why `session_fields` and `plan_session` take the rows that hold
  the session's day, and `GET /plan/sessions/{id}` reads its day's other legs.
- A refusal of the plan is a fixed sentence beside the code that refuses: what is
  missing in `MISSING` (`ready.py`), the week builder's `SENTENCES` and
  `LIMITED_BY` (`week.py`), `NOTHING_FITS_SENTENCE` (`plan.py`), and
  `NOT_THE_WEEK`, `ALREADY_BEGUN`, `HOLDS_LOCKED` and `ALREADY_PLANNED`
  (`store.py`), the last three in that order. A 409 of Generate drops the last
  full stop, as the other refusals do; the frontend repeats the sentences through
  `explain` and writes none of its own.
- A Generate with a brief (spec 16): `store.asked_reading` names the week and
  refuses in Generate's order, `NOT_THE_WEEK` then what is missing, for Generate
  and for `GET /plan/brief` alike. `generate` raises `BriefRefused` after what is
  missing and before a refused week; the route answers it 422 with the case's
  sentence, storing nothing. Before that, `_brief_of` (`app/api/plan.py`) refuses
  in this order, each a 422 with a fixed sentence: a day with no sport
  (`DAY_WITHOUT_SPORT`), a share of the split not finite or not whole, then
  anything the constructors refuse (`NOT_A_BRIEF`), a reason over `WHY_MOST`
  characters (`WHY_TOO_LONG`). `BriefSent` refuses an unknown field. A brief that
  sets nothing is taken as none. `GET /plan/brief` writes nothing and works out
  nothing itself: every figure is the planner's.
- `HOLDS_LOCKED` (spec 10.2): Generate again refuses a week whose newest plan
  holds a session that is locked and listed (`_holds_locked`), whatever
  `replace` says. Since step 14 of stage 3 it still does, and its sentence names
  the way that keeps what is locked: "That week holds a locked session. Make it
  again around what is locked, or unlock it first." (`RegenerateWeek`, a change
  of the week, not a Generate). The mock's copy of the sentence follows it. A
  deleted locked session does not refuse; a skipped one does. A Generate whose
  inputs are the stored plan's answers that plan and writes nothing only when its
  week is not edited (`GeneratedWeek.edited`; a lock alone is no edit). An edited
  week is made anew even from the same inputs, after the same refusals in their
  order (`ALREADY_BEGUN`, `HOLDS_LOCKED`, `ALREADY_PLANNED`), so a week removed by
  hand comes back (decided by the athlete on 2026-12-08, step 12 of stage 3). The
  same request sent twice still stores one plan: the first stores a week that is
  not edited, which the second answers. Do not drop the check of `edited`.
- A planned session stands when its status is `planned` and is listed unless it
  is `deleted` (`PlannedSession.stands`, `.listed`, hybrid properties like
  `Activity.counts`). Whatever sums, checks, projects or publishes planned
  sessions asks `stands` (`GeneratedWeek.standing`, `planned_loads`,
  `week_before`, the publisher); whatever shows them asks `listed`
  (`GeneratedWeek.rows`) and marks a skipped one (`skipped` on `PlanSession`).
  Never compare the status column yourself. A deleted session is not found
  (`GET /plan/sessions/{id}` answers 404). A week is edited when any session,
  deleted ones included, is `manual` or does not stand; a lock alone is no edit.
- The commands (`app/editing/commands.py`, spec 12.1) are pure: `apply` takes
  every stored session of the week (`Held`), deleted ones included, the commands
  and `Editing` (the week, today, the plan's methodology and phase, the plan's
  snapshot and sports), and answers every session given in its order, then those
  added (id None), or a `Refusal` at the first command that cannot be. A refusal
  is a case of `SENTENCES`, a fixed sentence with no number, nothing of the
  athlete's and no full stop: a new way to fail is a new case there, in its place
  in the order of checks, which the tests hold. Only what cannot be at all is
  refused; a broken rule is the validator's warning. Every session is made by the
  planner's `key_session` and `fill_session` with the plan's snapshot (the
  thresholds the week was made with), never by arithmetic here. Moving, swapping,
  replacing, resizing and changing a level make a session `manual` and locked;
  skip, delete, lock and unlock change only their own field. The eleventh,
  `RevertChange` (spec 12.4, "Undo as built"), names a stored change by its id
  and reads only that change as stored (`Change`, from `change_of` or
  `change_from_json`), which `Editing.changes` holds by id: it stands alone in its
  list (`revert_not_alone`, checked before any command), sets every session of the
  change's `before` back to exactly that value, origin, lock and status included,
  and makes every session it added `deleted`. It makes nothing anew, no template
  and no snapshot, and locks nothing. Its refusals stand after `not_a_length` and
  before `changes_nothing`: `revert_not_alone`, `no_such_change`,
  `already_as_before`, `past_change` (a session it would set is on a day that has
  passed, or would be put on one: the change is not reverted, whole).
  Since step 14 of stage 3 two more stand alone in their list, checked with the
  revert's in the order revert, regenerate, apply (`_ALONE`), their six cases after
  `past_change` and before `changes_nothing` (spec 12.1, "A week made again and
  thresholds applied, as built"). `RegenerateWeek` keeps every session of a day
  gone by, every standing locked one from today on, the standing legs of a brick
  with a locked leg, skipped and deleted ones, and asks `build_week` with
  `Editing.rebuild` changed in three things only (the kept as its kept, no window
  before today, the target less the skipped load of days gone by); a window a
  skipped session from today on overlaps is not handed over, so it is not
  brought back. A built session equal to a replaced one is that session; others
  are added as the engine's, not locked; the rest replaced become `deleted`.
  `ApplyThreshold` sets every standing session from today on, locked ones
  included, on `Editing.thresholds` by `on_thresholds`. A builder's refusal rides
  on `Refusal.builder` and is said by `sentence_of` in the builder's own sentence:
  the routes say every command's refusal through `sentence_of`, never
  `SENTENCES[...]`. `Editing.rebuild` and `Editing.thresholds` are None by default
  and filled by `read_week` alone; a command that needs one without it raises.
  `Editing.snapshot` is the week's thresholds, which every edit makes sessions
  with. `Editing.tests` (since part 2 of step 16) is the installed threshold
  tests, by which a test a command makes is titled. A test session takes what a
  key session of no template of its phase takes (move, swap, replace, skip,
  delete, lock, unlock): no resize, no level, and it is never among the templates
  to add (R182).
- What a week's history says of a change is `app/editing/history.py`, pure:
  `reverts` (the change a list of one revert names), `reverted` (a revert of it
  stands that was not itself reverted, worked out from the newest back),
  `changed_later` (a session of its `after` is not that now, also true of a change
  whose own revert set it back, so the screen says it only beside a revert
  offered) and `takes_revert`, which asks `apply` itself: never decide a second
  way whether a change takes a revert. No column says reverted, and rows of
  `plan_change` are only ever added: do not add `reverted_by`, nor a route that
  reverts (a revert goes through the commands' preview and apply).
  `week_thresholds` is the week's thresholds (spec R12): the snapshot of the newest
  change of one `ApplyThreshold` that is not `reverted`, else the plan's. No
  column says it; it is worked out from the stored changes each time.
- The preview and its token (`app/editing/preview.py`, spec 12.1) are pure. A
  side adds up the sessions that stand alone, as `GET /plan/weeks` and the
  Calendar do, projects the Sunday's fitness and fatigue with `averaged`, and
  asks `validate_week`; a violation is new by invariant, case and where. The
  token hashes the plan, its newest change, every session after the change in
  its stored form (`held_to_json`, which the history stores too) and each
  violation's invariant, case and where, and never a measured number, a fitness
  or a sum, so it holds while only the training done moves. Change what the
  token covers and every preview open in a browser is refused once at its apply
  (`NOT_AS_PREVIEWED`), which is harmless; say so in the commit.
- The editing store (`app/editing/store.py`) is the only code that changes a
  stored session in place, adds a session to a stored week, or writes
  `plan_change`; it never sets the publisher's five columns and never deletes a
  row. It reads what a week is judged against as stored now, through Generate's
  own readers (`week_before`, `fitness_before`, `fatigue_before`,
  `event_and_closed`, `overrides_between` for all seven days, and since part 2 of
  step 15 `events_near` over `week_span`), with the plan's own methodology file;
  a week made again is built with those same events (`checked.context.events`)
  and keeps its stored target, so a brief asking the most key sessions with an
  event added since is refused (`no_week_passes`). An apply takes `lock_athlete` first, never the sync lock,
  answers the newest change when its token and commands are the ones sent (the
  same apply twice stores one change), and writes only the rows that differ. Its
  refusals are `NOT_GENERATED`, `FILE_CHANGED` and `NOT_AS_PREVIEWED`, a 409 on
  the routes (`app/api/commands.py`), where a command's refusal is a 422. The
  stored shapes (`app/editing/stored.py`) read back only what they write, which
  properties hold. An edit sends nothing to Intervals.icu. A plan's changes are
  read by one reader, `_changes_of` (oldest first, so the last is the newest), and
  `read_week` gives `Editing` all of them. What an apply stores as touched is the
  commands' `change_of`, the one meaning of "touched" for the store, the revert
  and the properties; a revert is stored by that same path. `read_history`
  (spec 12.4) reads a week's plans, newest first, in four queries, writes nothing
  and takes no lock; an earlier plan's changes take no revert, and a file not
  installed as it was still has its history read, with no change taking a revert.
  `read_week` fills `Editing.rebuild` (`_rebuild`: from the plan as stored its
  file, the plan week's row, sports, the copy's levels, brief with the bricks it
  was asked (`_rebuild_brief`) and own split, its double days as the plan week's
  stored kind wishes them, the week's thresholds; as stored
  now the windows, limits, preferences, fitness and week before, read once with
  what the week is judged against) and `Editing.thresholds` (the thresholds in
  force today, by Generate's own `store.snapshot_in_force` with the plan's file).
  A session a week made again adds is written as the engine's, not locked.
  Since part 2 of step 16 `read_week`, `preview_change`, `apply_change` and
  `read_history` take the installed threshold tests: `_methodology` answers
  `FILE_CHANGED` too for a plan that read a marker goal when the tests' hash is
  not the copy's `tests_sha256`; `_rebuild` reads the week's focus from the copy,
  and its test is `_test_rebuilt`'s alone (the checker's ruling 15): none outside
  the test week or when a test of the week is skipped (R177), a standing test
  kept, a deleted or a replaced one planned again. Since part 2 of step 17 both
  are `stored.focus_read`'s, with the week's stored phase and the copy's A event:
  the focus beside an A event only in a base or a build week, and a test only in
  a week whose test was asked (`FocusRead.test_asked`), none in a test week in the
  last weeks before the event.
- What an edit of a week may hold (`options` in `app/editing/options.py`, spec
  12.3, "The editor's reading as built") is pure: the days open with their
  windows, each listed session's commands (`takes`), lengths and levels, the
  templates, `adds`, and since step 14 of stage 3 `regenerates` and
  `applies_thresholds`, whether `[RegenerateWeek()]` and `[ApplyThreshold()]` are
  applied now, asked of `apply` itself. Each condition is the commands' own check, asked of
  `_Applying` itself, and `tests/editing/test_options_properties.py` holds that a
  kind listed is applied and one not listed is refused. Never decide in a second
  place what a session takes: change the command's check and the options follow.
  An easy session's lengths are `lengths_of`, on the week builder's `STEP` with
  its own rounding. `GET /commands/options` (`app/api/commands.py`) reads the week
  through `read_week`, writes nothing, takes no lock, and answers `refused` (the
  sentence of `FILE_CHANGED`) with nothing offered for a file not installed as it
  was; no athlete and a week not generated are its 409s. The screen offers only
  what it lists.
- A preview's sessions say whether the change touches them (`changed` in
  `app/editing/preview.py`, by `held_to_json`), worked out when answered and not
  in the token. A generated week's `warnings` are the violations stored with its
  plan's newest change, read by `store.warnings_of` (`app/planner/store.py`, which
  the editing store imports, so it stands there) in one query for a period, into
  `GeneratedWeek.warnings`, or for a plan with no change the warnings Generate
  stored in its copy (a load taken as typed); they are never judged again at a
  read (spec R80). A
  session's `warned` is matched by the server, a warning naming its day and start
  (`warned` in `app/api/planned.py`); a preview's side is warned by its own
  violations. `edited` is `GeneratedWeek.edited`, on a week of `GET /plan/weeks`,
  the Calendar's week and `next` of `GET /plan`. `EditViolation` lives in
  `app/api/planned.py`, since the plan's, the Calendar's and the commands' routes
  all answer it and `app/api/commands.py` imports the plan's routes, not the
  other way. For the same reason `held_row` (a held session as a row in memory,
  never added to the session) and `change_violations` live there: the commands'
  routes and the history's both use them. `GET /changes` (`app/api/changes.py`,
  spec 16) answers `read_history` and works out nothing: every field is the
  store's read, a stored value or a fixed sentence; a session of an entry is
  described by `session_fields` alone, so its `brick` is null and `warned` false.
- What is still missing before a week can be generated is `ready.missing`, and
  nothing else: Generate refuses by it, and `GET /plan` lists it for Planning and
  for Settings (`StillMissing.tsx`). It takes the plan's sports: `no_ftp`,
  `no_lthr` and `no_window` only when the bike is planned, `no_threshold_pace`,
  `no_css`, `no_run_window` and `no_swim_window` by their sport, in the order of
  `MISSING`. Where each case is put right on Settings is
  `WHERE` in `src/pages/settings/sections.ts`, for both screens. A write that can
  change the list asks the plan again (`askPlanAgain` in `src/api/plan.ts`).
- Property tests use Hypothesis under one profile, registered and loaded in
  `tests/conftest.py`: derandomized, no example database, no deadline. Do not add a
  profile or a per-test seed. Strategies live in `tests/strategies.py`, with every
  number of a file drawn from a grid a person would write. Draw loads as 0 or at
  least 1, never between, or the 1e-9 allowances fail on noise. A property never
  takes `tmp_path`: one fixture is shared by every example, so a strategy writes
  its files to a temporary directory of its own. `sessions` and `checked_weeks`
  take `sports=` (all three by default) and `every=` (a snapshot with every
  threshold); draw rides only where a test needs them, and say why beside it.
  `week_inputs` draws a week of the bike alone, as before; `sports_week_inputs`
  draws it first, so its examples are drawn as they were, and then one of
  `SETS_OF_SPORTS` (the bike alone first), windows naming sports, every
  threshold and a long run's day. `sessions` and `checked_weeks` take `bricks=`
  too (off by default), which draws a place in a brick last, and `checked_weeks`
  then may add a whole brick (`a_brick`); without it every value is drawn as
  before. `bricks_week_inputs` draws `sports_week_inputs` first, then one or two
  brick days the preferences accept. `taken_changes` draws `edit_cases` first, its
  commands set aside, then a change of one or two commands the week's options
  offer, so a property of the revert discards only a week that offers nothing;
  `revert_cases` adds the day of the revert and whether it names the change. The
  drawing of a command from the options (`session_command`, `addable`,
  `add_command`) is shared by the options' and the revert's properties: change it
  for both. `snapshots` takes `run_lthr=`, and `steps`,
  `items`, `sessions`, `checked_weeks`, `sports_week_inputs` and `edit_cases`
  take `hr_ceiling=` (off by default), the last two through `hr_ceilinged`, a
  file with a heart rate ceiling laid on; `shown_norwegian` is the shipped
  Norwegian file. Without them every value is drawn as before.
  `checked_weeks`, `week_inputs`, `sports_week_inputs`, `bricks_week_inputs`,
  `kept_week_inputs`, `outline_inputs` and `plan_inputs` take `events=` (off by
  default, drawn last: near the week, or far for the properties that far events
  change nothing). `checked_weeks` takes `doubles=` too (off by default, drawn
  last), which may add one or two days of two threshold sessions
  (`a_double_day`, faults included). `double_days_laid` lays a `double_days`
  block of two given numbers on a methodology's base and every merged phase, and
  `without_double_days` takes it off (the shipped Norwegian file as before its
  version 2), so one week is judged with and without it; `doubles_week_inputs`
  draws `bricks_week_inputs` or `sports_week_inputs` first, then mostly the
  shipped Norwegian file, a block laid on, two sessions a day and one to three
  wished weekdays, often with a morning and an evening window.
  `kept_week_inputs` draws `brief_week_inputs`, builds it and keeps part of the
  week, with sessions of `sessions` added and one kept session moved at times;
  `redo_cases` draws a generated week as the builder makes it (its inputs the
  editing's `rebuild`), each session's flags, a today and thresholds in force,
  for the properties of "Make again" and "Apply thresholds", which run on 300
  examples each.
  `outline_inputs` and `plan_inputs` take `goal=` (off by default, drawn last), a
  marker goal from `a_marker_goal`; `shipped_threshold_tests` is the shipped
  tests' file; `focus_week_inputs` draws `sports_week_inputs` or
  `bricks_week_inputs` first, then a focus among the week's sports or none, and
  with a focus at times the shipped test of that sport in a recovery week.
  Since part 1 of step 17 `focus_week_inputs` takes `events=` (off by default,
  drawn last: one to three events of any priority near the week, a B or C event's
  day closed), and `plan_inputs` takes `goal=` and `events=` together, drawing
  the plan without events, then the goal, then the events, so that `"far"` falls
  after the goal's test week; an A event among those events is only a hard day
  to the plan. Two properties of the outline's events leave out by `assume` the
  examples whose first week comes after an A event (R206).
  Since part 2 of step 17 `outline_inputs` and `plan_inputs` take `beside_event=`
  (off by default, drawn last; with `goal=` a `ValueError`): a marker goal beside
  the A event, its test week from the first week to the event's week, the event
  drawn first when there was none (from the first Monday to 40 weeks on for the
  outline, from the week's Monday to 20 weeks on for the plan), and with
  `events=` the plan drawn without events, then the event and the goal, then the
  events, `"far"` falling after the event's week. Without it every value is drawn
  as before.
  `benchmark_week_inputs` draws one of the week strategies with the bike first, then a recovery
  week with no test asked for the shipped ride on a drawn FTP; `plan_inputs` takes `benchmark=`
  (off by default, drawn last of all), and `edit_cases` takes it for the editor's offer. Without
  it every value is drawn as before.
  Whether a new option leaves the old examples byte for byte is best checked by
  pickling drawn inputs and building them with the old code taken out by `git
  archive` into a directory of its own, not by drawing twice.
- `GET /health` must never touch the database (spec 16).
- A route behind the login works for its session's athlete (spec 5.6): it depends on
  `app.auth.accounts.session_athlete`, or, where it opens its own database sessions or
  holds none while it works, asks `app.api.intervals.athlete_id_of(request)`, or
  `work_of_the_session(request)` when it needs the account's Intervals.icu key too. Its
  router depends on `app.auth.session.require_session` too. Never look for "the only
  athlete" or the oldest. `tests/api/test_whose_athlete.py` walks every route and fails
  by name for one that does none of these; a route that needs no athlete is an exception on
  its list, with its guard and the reason.
- A read or a write by an id from the caller is held to the session's athlete, and
  another athlete's row answers "not found", as one never stored does. Test it with
  two accounts: `tests/accounts.py` (the fixtures `two` and `make_two`).
- What has no session: a job walks the accounts (`app/api/jobs.py`), but for the Garmin job,
  which works for the owner's alone, and a command works for the owner's athlete
  (`app.auth.accounts.owner_athlete_id`), which no route uses.
  Below the routes nothing finds an athlete: it is handed one.
- Locks are an athlete's own: take them through `app/db/locks.py`, with the work's
  name and the athlete's id, never by an advisory lock of your own.
- Each account has its own Intervals.icu key (spec 5.6). It is a `SecretStr` from the
  body to the seal (`app/auth/seal.py`) and appears in no log, error or answer, a 422
  included. Keys are stored, removed and read only through `app/auth/credentials.py`,
  which decides the one an account uses (`key_in_use`). The environment's
  `INTERVALS_API_KEY` is the owner's: no other account uses it, and it is never copied to
  the table. Commands and probes use it and never a stored key.
- The application's client is made in one place, `intervals_client(request, key)`, with
  the key of the account the work is for: the session's (`work_of_the_session`) or the
  one a job walks (`Work`).
- A sync is told its account. The first one makes the athlete, binds it to that account in
  the same transaction and locks by the account's id. A sync whose key answers with
  another athlete's profile writes no training data (`AnotherAthletesKey`).
- Accounts (spec 5.6) are declared in the environment: `PASSWORD_HASH` and
  `OWNER_NAME` for the owner, `ACCOUNTS` for the others. The login and the session
  check them in memory and touch no database; the session holds the account's name
  and nothing else. `app.auth.accounts` alone writes the `account` table, brought in
  on the first need, never in `create_app`.
- The server is English inside (D23). Only `app/api` and `app/main.py` may import
  `app.words` beyond `app.words.languages`; `tests/words/test_only_the_door.py` says
  so. Nothing that compares, stores, plans, publishes or speaks to the coach asks for
  the request's language.
- A text is worded as it leaves, in two ways only (`app/words/door.py`): an
  `HTTPException`'s `detail`, and a field of an answer typed `Sentence`. Give a
  `Sentence` field no default text (R440). An exception with a handler of its own, like
  `RefusedOverDeletions`, is worded only through a `Sentence` field of its body.
  A field that carries a sentence of the server to a screen is typed `Sentence`, and its
  sentence has an entry, a fixed one where the mock must show it: the mock fits no
  template (R450) but one placeholder around a list of entries (below).
  Nothing under `app/chat` is ever typed `Sentence`: a route that shows a stored draft
  answers its own `Shown*` models (`app/api/coach.py`), whose parts extend the tools'
  and are built after the draft is found under English. A new sentence of a tool's model needs its
  type there too, or it leaves in English and only some names are tested (R734).
- The server's words live in `app/words/catalogs`, the three languages side by side, and
  are found by their English: change an English sentence and you change its entry in the
  same commit. A catalog that fails stops the start. After changing one, run
  `python -m app.words.export`: a test holds `frontend/mock/words.json` to the catalogs.
- A sentence is one entry of the catalogs, written as its constant is, and is found with or
  without its last full stop, since a refusal drops it (spec 16). Two entries never differ
  only by that stop: the loader refuses them. A text that ends in line breaks, as a
  methodology's summary does, is found without them and keeps them; `frontend/mock/words.ts`
  has the same rule in its own code: change both together (R689).
- A template's value that is wholly entries joined by "; " is worded entry by entry
  (`Catalogs._listed`, spec 16), and `frontend/mock/words.ts` does the same for an entry
  with one placeholder: change both together. Never give an entry an English that is a
  piece of a check between two "; " (R503).
- A rule a week can break has its sentence and its check in
  `app/words/catalogs/rules.yaml`: a new case, or a new invariant of a week, fails
  `tests/words/test_real_catalogs.py` until it has words. The outline's rules (`B-*`,
  `P-*`) have none, on purpose, since no route sends them (R504).
- The sentences of the editor, of "Adapt the rest of this week" and of the weekly report
  are in `editor.yaml`, `adapt.yaml` and `report.yaml`, listed in
  `tests/words/planning_rest.py`. The coach's are in `coach.yaml`, listed in
  `tests/words/coach.py`. Its cards know a newer draft and a changed week by the
  refusal's text in the language spoken: change either side and
  `draftWords.languages.test.ts` fails, once the words are exported (R732). Never reword the English of
  a sentence the report stores for a translation's sake: `same_report` compares it (R437).
- `ChangeEntry.why` is a `Sentence` that may hold the coach's free text: it is worded when
  it is exactly an entry's English, and stays as written otherwise (R541). So is a session's
  title, and a template's or a methodology's name, in `app/api`; in `app/chat` they are plain.
  Never hash, compare, sort or key on one from an answer: the server works from the stored
  title or name (R686).
- A sentence the code builds from its own tables, like a threshold's bounds, is a fixed
  entry all the same: the step's list produces it by calling the code
  (`tests/words/settings_one.py`), so a changed bound fails until its entry follows (R577).
  A refusal built from a tuple of faults, like `DAY_FAULTS`, is an entry for each thing it
  can name, a weekday or a single day, listed from that tuple (`settings_two.py`, R591).
- A methodology's file is never touched for its words: they are entries of
  `methodologies.yaml` and `templates.yaml`, and a sentence built from a file's values is a
  fixed entry of today's. The list is made from the installed files
  (`tests/words/methodologies.py`), so a file that changes a text or a value needs its entry
  in the same commit (R687). A number written as a word in English is a word in a
  translation (R693). A source's title and author are never worded. What it backs is an entry of
  `sources.yaml`, but a note of only field paths has none (`tests/words/sources.py`, R712); a
  path, an id and a quotation in it stay to the letter (R710). The mock's Polarized 80/20,
  Norwegian and Long distance say the same texts and some of the sources by copy, their
  numbers invented: change the copy too (R695, R714).
- The events of a coach's turn are worded one by one as they are encoded
  (`encode_in_the_requests_language`), never inside the run, which stays English. A `text`
  event is never worded (R733).
- A stored text that may hold technical English (`SyncStatus.last_error`) is typed
  `Sentence`, and what no catalog knows leaves as stored (R567). A screen shows it after a
  colon or at the end of a sentence, never inside a clause.
- A translation never changes a number or a verdict, and never carries a number of its
  own. The loader refuses an entry whose digits differ from the English.
- Translate with the terms of `docs/glossary.md`; a term changed there is changed in
  every catalog in the same commit.
- A sentence the server words has a name where it is raised, and is listed in a module
  under `tests/words` (`frame.py` is the first) that `test_real_catalogs.py` reads: it
  fails for a listed sentence no catalog words and for an entry no list holds. A step that
  words more adds its list to `LISTED`. A list pinned at a count by a test in English grows
  only with a new case of a table it lists: any other new sentence gets a list of its own
  (`activity.py`).
- A sentence whose English starts with "Intervals.icu" starts so in every language: the
  frontend repeats a 502 or a 503 by that start (R448).
- A test that needs a sentence no catalog knows gives the application catalogs of its own
  (`create_app(..., catalogs_dir=...)`); it does not lean on the real ones.
- The language of an answer is the request's `Accept-Language`, never the one stored for
  the account (`app/api/language.py`). That one is read by the frontend and by what
  publishes, for the names of the sessions sent (`names_in` in `app/api/publish.py`), which
  are worded there and not at the door.
- The coach's side is English whatever language the request asks for (spec 16, R461). Its
  turn runs inside a statement of English of its own (`TurnStream._work` in
  `app/api/coach_stream.py`), and the readers of stored drafts are called only through
  `_found` in `app/api/coach.py`; `tests/words/test_drafts_in_english.py` says so. What the
  coach reads, tool results and the request to the provider, stays byte for byte in every
  language: hold each tool that returns a sentence in `tests/chat/tools/test_language.py`.
  So never strip or change a text inside `read_methodology`, `title_of`, `template_name` or a
  `describe()`: the coach reads them (`test_methodologies_in_english.py`). The coach's
  `get_methodology` sends what each source backs from a model of its own: never type that
  field `Sentence` (`test_sources_in_english.py`, R713).
- Job routes (`app/api/jobs.py`, spec 5.5) depend on
  `app.auth.job.require_job_secret` instead, never on the session, and the job
  secret opens nothing else. A job works inside the request and answers with a
  status and no body, on failure too: its caller's log is public. The Garmin job walks no
  accounts and works for the owner's alone. Any other job walks the declared
  accounts one after the other, the one synced longest ago first, and starts no further
  one after `WALK_SECONDS`; one account's failure does not stop the next, and the answer
  is the first failure's status, 204 without one. Keep `WALK_SECONDS` well under
  `JOB_SECONDS` of `call-job.sh`. The sync job and
  `POST /sync/run` share `sync_once`, so change what a sync does there. The
  publish job and `POST /publish/run` share `publish_once`, so change what a
  publish does there; the job answers 204 when a publish was already running, as
  the sync job does. Since step 21 of stage 3 `publish_once` runs the check for
  outside edits after the publish, so the job checks too, with no job of its own
  (`drift` is not built) and its statuses unchanged: a check that fails leaves the
  publish answered (`looked` false, `look_failed` true).
- The scheduled sync is `.github/workflows/sync.yml` and the scheduled publish
  `.github/workflows/publish.yml`; both run `.github/scripts/call-job.sh`, with the
  job's name. Their log is public: the script prints one sentence
  at the end, nothing the service or curl says, and takes the same time whatever
  the job did, to within a second. Keep it so. Its sentences are one set for every job but the `409`'s,
  which gives the job's own reason. `backend/tests/scripts` runs it against a
  stand-in and against the application, and reads both workflows
  (`test_workflows.py`); it has to work in the bash of macOS (3.2) too. No file
  under `.github` may name the write switch, in a comment either (below).
- The caller's address comes from `app.auth.client.client_address`, which trusts
  only `TRUSTED_PROXY_HOPS` entries of `X-Forwarded-For`. Do not read that header or
  `request.client` directly.
- Intervals.icu is reached only through `app.ingestion.intervals.IntervalsClient`.
  Its errors never carry response bodies, and test payloads are made up
  (`tests/ingestion/payloads.py`): real responses are health data and are never
  committed or logged.
- Positions (`latlng`) are asked only by `IntervalsClient.get_activity_positions`, which only the
  probe `check --positions` and the route of an activity (`app/api/route.py`) call. The sync and
  `ActivityStream` never ask for or keep them. Two tests in
  `tests/ingestion/test_check_positions.py` hold it: `test_only_the_probe_asks_for_positions`,
  that only the client, the model of its answer and the probe name the stream, and
  `test_only_the_probe_and_the_route_ask_the_client_for_positions`. The probe prints counts
  only, never a coordinate or anything worked out from one, not even which half is the latitude;
  among them how many pairs are exactly 0 and 0, in all and by source (R801). It reads real
  training: a person runs it, never a test, CI or you.
- `python -m app.ingestion.check` takes `--env-file PATH` for the check and both probes: the key is
  then read as the probe of spec 14.2 reads it and no setting or database URL is used. Without it
  the command is as before.
- Writes to Intervals.icu (spec 14.2) stop at a wall in the client: a client not
  built with `allow_writes=True` refuses every request that is not a GET before it
  is sent (`IntervalsWritesOff`). The application builds its client from
  `ALLOW_INTERVALS_WRITES` (`IntervalsClient.with_key`, whatever the account), which is
  off unless set to true. Only production may have it on: `render.yaml` sets it once, to
  `"true"`, for the Render service (the existing service took it from there,
  confirmed in spec 5.6; a service that does not gets it typed into Render's
  Environment page, outside the repository), and
  `test_only_the_production_service_turns_writes_to_intervals_on`
  (`tests/test_settings.py`) fails if it is set otherwise there or if the
  Dockerfile, `docker-compose.yml`, a file under `.github` or an uncommented line
  of `.env.example` names it. Never set it in a working tree, a shell, Compose or a
  workflow: a development machine never sends a write.
- A write is sent once: the client never sends one again, not after a 429, a
  timeout or a 5xx. A write that failed after it was sent may have landed, so
  whatever would send it again makes that harmless: the publisher sends creates
  and updates only as the upsert matched on `external_id`, which does not copy an
  event; anything else reads the calendar first. Reads keep their one retry
  on a short 429. An event id must be a positive whole number before it goes into
  a path: the calls over a period are the paths of one event without the id.
- The path of an update or a delete of one event holds that event's id, and so do
  the errors of those calls. Whatever prints or logs such an error masks the id, as
  the probe does (`_without_event_ids`).
- Whatever writes events and reads them back is tested against the stand-in
  calendar, `tests/ingestion/fake_calendar.py`, not against canned replies: it
  keeps events, has a switch for each point the API's description leaves open and
  faults on demand, by the number of a request or by its call. A call the
  application must never make (a delete or change over a period, a query on the
  delete of one event, a bulk call without its three flags) is a violation that
  fails the test. The client's own tests of the shape of a request replay canned
  replies (`tests/ingestion/fake.py`).
- The probe (`app/publishing/probe.py`, spec 14.2) is a command run by hand. It
  reads only `INTERVALS_API_KEY`, from the environment or from a file named with
  `--env-file`: no database, none of the application's settings, no `.env` unless
  named. Its client can write only when `--send` was given. A run writes only on a
  day 60 to 90 days ahead that a read finds empty; `--clean --send` deletes the
  probe's own events on any day. Once a run has begun (its day was read and found
  empty) its cleanup runs after the last step, a failure or Ctrl-C. Both delete by
  id only the probe's own events: ids from its answers about its own events, the
  `external_id`s and `uid`s it makes for the day, or a workout named with its
  marker. It prints nothing personal; an event id is masked. Its tests run it only
  against the stand-in calendar (`tests/publishing`), and a test fails if one of
  them could build a real client. No test, check or script may reach the real
  Intervals.icu with a write, and nothing but a person runs the probe with
  `--send`, after the athlete saw the preview and said yes for that run; a new run
  needs a new yes.
- The look (`app/publishing/look.py`, spec 14.2 point 6, step 21 of stage 3) is a
  command run by hand that only reads: the athlete and the events of the 14 days
  from the athlete's today, with a client that cannot write. It reads its key as
  the probe does (`probe.key_from`) and reaches the service only through
  `probe.connect_to_intervals`, so the same test refusals hold it; it loads no
  database code, so it keeps its own copies of the event types and the parts of
  the workout text, and `tests/publishing/test_look.py` holds each equal to the
  original (change both). It prints counts, field names and yes or no, never
  anything of the athlete's. Its tests run it against the stand-in calendar only.
  It was run once, by the athlete, on 2026-12-09 (spec 14.2).
- "Only the publisher writes, and only with the switch on" is held by tests: the
  switch is set in `render.yaml` alone (`tests/test_settings.py`); the client the
  application hands out writes only with the switch on; and besides
  `app/ingestion/intervals.py` and `app/publishing/probe.py`, only
  `app/publishing/publish.py` names a write call or `allow_writes`, and it names
  two, `upsert_events` and `delete_events_by_id`
  (`tests/publishing/test_probe_isolation.py`). Only `app/api/publish.py` imports
  the run, and only it and `app/api/jobs.py`, the publish job, name `publish_once`;
  step 14 changed that test on purpose. Only `app/api/publish.py` imports the
  check and the answers (`app/publishing/check.py`, `answers.py`), and the look is
  held to everything the probe is held to there but writing; step 21 of stage 3
  widened the tests for that and for nothing else: the check names no write.
- The publisher (`app/publishing/`, spec 14.2, "The publisher as built"):
  `events.py` (what an event says, `event_for`, and `sent_hash`) and `decide.py`
  (`what_to_publish`: create, update, unchanged, cannot, remove) are pure, with no
  table, no client and no clock. `publish.py` is the run, and the only code that
  writes the five published columns of `planned_session`; it writes nothing else of
  a session. What is published is every session of the newest plan of its week
  (`store.sessions_to_publish`) whose day is in the window, today to today + 13 on
  the athlete's clock, and that stands; a published session of an earlier plan, or
  one that does not stand (skipped or deleted, `StoredSession.stands`), is removed,
  whatever its day. An edited session keeps its id, so its event is updated under
  the same `external_id`. A run takes the athlete's own lock (`intervals-publish`), removes
  first, by id, in one bulk delete, and commits that; then creates and updates in
  one upsert matched on `external_id`, and stores each event's id, hash, time,
  length and load from the answer. It never reads the calendar before a write, and
  builds no client when there is nothing to do. The status and the run both count
  what `what_to_publish` answers, so they cannot disagree. Since step 21 of stage
  3 a published session in the window with the stored hash is listed to update
  when the athlete asked for an overwrite (`StoredSession.overwrite`, read by
  `runs.stored_sessions` from `planned_session_drift`); with none asked the
  answer is exactly what it was, which a property holds. The transaction that
  stores an event's answer on a session drops its drift row, and so does the one
  that clears the columns of removed sessions. The lock (`one_at_a_time`) and the
  read of the stored sessions live in `app/publishing/runs.py`, shared with the
  check so the check does not import the run. Whether a publish would send a
  session (newest plan of its week, standing, a day of the window) is
  `decide.sent_by_a_publish` alone: `what_to_publish`, the answers and a
  session's `takes_answer` all ask it.
- `sent_hash` covers the whole payload of an event. Change what an event says
  (`event_for`, the workout text, or the payload's form) and every published
  session in the window has another hash: the next publish sends them all again.
  Do that on purpose, and say so in the commit. A ride's event must stay byte for
  byte as it was: tests pin two event hashes. The event's `type` (`Ride`, `Run`,
  `Swim`, `OpenWaterSwim`) and `indoor` (the trainer and the treadmill) by sport
  and environment are still to verify (spec 14.2). A brick's legs are published as
  any session, one event a leg, and nothing in an event says it is a leg. Nothing
  in an event says a heart rate ceiling either, so a ceiling changes no hash.
- A planned session is published under its title in the language stored for the account,
  null being English, never the request's: the daily job's request has none. A title that is
  no entry, as one the coach wrote, goes as stored. `app/api` hands the naming to
  `app/publishing`, which imports nothing of the words. Whatever works out the hash of a
  session's event is handed the same naming and takes `StoredSession.event`; a new
  caller of `publish()` or `check()` that hands none works with the titles as stored (R830).
  A change of language sends the coming sessions it renames
  again at the next publish, over edits made by hand there (R827).
- The publisher's routes (`app/api/publish.py`): `GET /publish/status` reads our
  database alone and never asks Intervals.icu; `POST /publish/run` refuses with
  fixed sentences, writes off (`WRITES_OFF`, before the lock and before anything is
  read) and another publish running (`ALREADY_RUNNING`), and every failure of
  Intervals.icu goes through `intervals_client`. `publish_once` is shared with the
  publish job (`app/api/jobs.py`), as the sync job shares `sync_once`: change what a
  publish does there. Since step 21 of stage 3 the status also answers
  `checked_at`, `outside` (the sessions with a drift row a publish looks at now),
  `edited_outside` and `warning`, still from our database alone, reading the
  stored sessions once (`WhatNow.sessions`); `POST /publish/run` answers `looked`
  and `look_failed`; `POST /publish/check` runs the check through
  `intervals_client`, not refused with writes off, `ALREADY_RUNNING` while a
  publish or a check holds the lock; `POST /publish/outside/{session_id}` takes
  `acknowledged` or `overwrite` and answers the session's `edited_outside`,
  refusing in order 404 (`NO_SUCH_SESSION` of `app/api/plan.py`, not copied), 409
  `NOT_EDITED_OUTSIDE` and 409 `NOT_SENT_FROM_HERE`.
- The check for outside edits (spec 14.4, "The drift check as built"; step 21 of
  stage 3). `app/publishing/drift.py` is pure: an event is written back as our
  payload from the seven fields we send (`as_sent`) and hashed with `sent_hash`;
  equal to the stored hash it is as sent, else `differs` with the fields of
  `FIELDS` that are not our event's, in that order; no event in the days read is
  `missing`; of two with one `external_id`, the stored id's, else the first. Only
  the seven fields count: do not compare anything else of an event. The sessions
  looked at are exactly `unchanged` of `what_to_publish` (`looked_at`): a change of
  ours waiting, an overwrite asked, a day gone by, a skipped or deleted session
  and an earlier plan's are not looked at, and their rows stay as they are.
  `answer_kept` keeps an acknowledgement while the kind and the remote hash stay
  as they were, an overwrite until the session is sent. `app/publishing/check.py`
  is the run and the only writer of what was found: under the publisher's lock, no
  client when nothing is to look at, one read of today to today + 13, then one
  transaction that removes the row of a session found as sent and adds or changes
  the others only where a column differs, and stores `publish_check.checked_at`.
  It names no write and writes none of the five published columns.
  `app/publishing/answers.py` (`give`) is the only writer of `answer` and
  `answered_at`, under `lock_athlete`, only where the answer differs; a session a
  publish no longer sends takes neither answer. Two tables, migration 0029:
  `planned_session_drift` (one row a session, only while not as sent) and
  `publish_check`. A session says what was found as `edited_outside` (kind,
  fields, answer, `takes_answer`), read for a period in one query with the
  generated weeks (`store.drifts_of` into `GeneratedWeek.outside`, as the
  warnings are) and null for a session described from a row in memory, for
  `MadeSession` and for the coach's two reads, which pass no day. Remote changes
  are never imported. The check is tested against the stand-in calendar, whose
  two helpers change or delete an event as the athlete would there.
- Deployment: `render.yaml` describes the Render service; the database is on Neon
  (spec 5.4). The production image runs the migrations each time it starts,
  through `python -m app.db.migrate`. A version that finds the database at a
  revision it does not know runs no migration and serves anyway, so a migration that
  removes or renames something waits until the code that used it is gone (R425). A
  migration waits at most 30 seconds for a lock, and one that fails or cannot get it
  stops the container, so the version running is kept; why two starts hung on
  2026-12-21 is not found (R426).
- The frontend calls the API on its own origin. In development Vite proxies `/api`
  and `/health` to the backend; in production the API serves the built frontend
  (D21). Do not add CORS.
- Frontend tests render the whole app with a stubbed `fetch`
  (`src/test/backend.ts`, `src/test/render.tsx`). A request the test gave no route
  for fails that test. A test that opens the page of an activity answers the reads
  beside its detail with `besideAnActivity` (`src/test/activityPage.ts`): a new read of
  that page is added there.
- The frontend formats numbers and computes none (decisions D1 and D2). A verdict,
  such as whether a day is within tolerance, comes from the API too. So does
  whether a typed value can be: a form checks nothing itself, and shows the
  server's sentence when a value is refused.
- The frontend's languages live in `src/words` (D23). `offered.ts` alone says which are
  offered: all three, everywhere but in the tests, whose set-up offers English alone.
  - Words are defined with `catalog` (`catalog.ts`), the three languages in one file, and
    read with `useWords`, or `wordsNow` outside a component. A text on the screen is an entry
    of a words file: outside `*Words.tsx` and the tests the linter refuses a literal in JSX,
    and a plain string in `aria-label`, `aria-valuetext`, `title`, `placeholder`, `alt` and
    `label`, but for the few that `.oxlintrc.json` allows.
    It does not see one in a condition, a constant, a call or an object (R744).
  - A formatter never names a locale: it asks `inEachLanguage` (`intl.ts`). Do not
    keep a formatted text or a word in a module's constant: it would keep its language.
  - `formatPace` shows a pace with the language's decimal mark and is for the screen;
    `formatPaceForRequest` always writes a point. A typed decimal crosses the API in one
    form, with a point: a field is filled by `asTyped` and sent by `asSent`
    (`src/words/typed.ts`), and nothing judges it here. Its hint names the mark, and is an
    entry (`decimalHintWords.ts`). A number field takes the browser's mark, not the
    language's: do not give one a decimal to show. The brief's load is the one that can hold
    one (R592, R593).
  - `formatPercent` writes a real minus sign below 0, and a distance under a chart is
    `formatDistanceTick`.
  - Every request carries `Accept-Language`, from `src/api/http.ts`; send none around it.
  - An account's language is saved through `useAccount().saveLanguage`, which also
    speaks it. A change mounts the tree again, and the login's query client goes with it;
    anything with words ever read outside a login must be dropped in `LanguageProvider`.
  - A test is in English with only English offered unless it calls `speaking()` or
    `offerEveryLanguage()` (`src/test/language.ts`). Look at a language in the mock with
    `?language=pt` or `?language=es`.
  - An area's words are in `<area>Words.ts` beside its code (`.tsx` when an entry takes a
    link), in one `catalog` or a few. No text stands in a module's constant: a constant
    keeps ids or keys (`screens`, Planning's `SECTIONS`), and the words are read when a
    component renders. A React key is a code, never a word.
  - A sentence is one entry, never joined from pieces by code. A list in it goes through
    `listOf` and a count through `plural`, in English too, but for an English entry that an
    English export reads: it uses neither, since both follow the language spoken. `countOf`
    is English only: a worded part does not use it. One
    English word with two uses is two entries: in the history a kind of change agrees with
    the session ("Movido"), and the mark "Reverted" names the change. The report's line of
    what was done is three whole clauses and an entry that orders them (`doneLineWords` in
    `reportBlockWords.tsx`). Before a line joined from pieces is worded, a test in English
    holds every form it has and passes on the old code.
  - What happened after a button (saved, set aside, taken back) is a code in the state, and
    is worded when it is drawn.
  - The end of a name that only a screen reader says is `unseen(end)`
    (`src/pages/settings/unseen.tsx`), inside the entry that holds the name. In Portuguese
    and Spanish it follows a colon or a comma, never a preposition that would have to agree.
  - A weekday is `weekdayNow(id)` inside a line and `standingAlone(weekdayNow(id))` where it
    opens one or is a label, in the order of `WEEKDAYS`.
  - A page not yet worded stays English. What it shares with a worded page keeps its
    exported name and its English, taken from the catalog's English (`PHASE_NAMES`),
    and a worded page reads the catalog, or the way beside the export whose
    name ends in `Now` (`briefLinesNow`). A component shown on a worded page reads its words
    when it renders, so it is worded wherever it stands.
  - A sentence the frontend says in the server's words is held to `mock/words.json` by a test
    ("Publishing is turned off on this service."), so export the words after a catalog of the
    server changes.
  - The words around a list of broken rules are `violationWords.ts` in `src/pages/planning`,
    read when `ViolationList` and `Rules` render, so they are worded wherever they stand.
    The day and time before a rule are an entry of it, never joined by code. Its "New" and
    "None." agree with a rule: do not use them for another thing.
  - A threshold is named by the catalogs of `src/pages/settings/thresholdWords.ts`, by
    sport and kind (`thresholdKey`), in the form its place needs: never a possessive or an
    article built by code.
  - A window is said in one place, `windowInWords` in `src/pages/settings/windows.ts`, which
    Planning's editor reads too.
  - Tests of another language sit beside the code as `*.languages.test.ts(x)` and prove
    the switch with a few exact texts. Never edit a test that runs in English for a
    translation.
  - `src/walk.languages.test.tsx` walks every screen in the three languages and fails on a
    text left in English. Add a new screen or address to it, and a new read of a screen it
    walks. Its list of allowed texts takes an item only with its reason, and a field only
    when its text is not the application's. It words any entry, typed `Sentence` or not (R743).
  - A rule of the stylesheet for a longer language hangs on `:not(:lang(en))`, or on
    `:lang()` of the languages it is for, and never reaches English: do not touch an English layout rule for another language. English keeps
    its elements too, where another language needs one phrase in place of two.
  - The month's narrow cell takes short forms of the marks and the classes, catalogs of their
    own beside the long ones (`sessionMarkShortWords`, `matchClassShortWords`).
  - In the mock, `?server=slow|failing|away` shows a server that is slow, failing or away,
    and the password `wrong` a login refused.
- The weekly adaptation report (spec 13.3) is built by a pure function
  (`app/adaptation/report.py`) from the week's matching and the weekly rules, and
  adds no number or sentence of its own. Reports are kept as plans are: a run adds
  one only when it differs from the week's newest, and none is changed in place or
  deleted. The job and `POST /adaptation/run` share `adapt_once`
  (`app/api/adaptation.py`), so change what a run does there. Which week a report
  judges is decided in `week_judged` alone, from the athlete's today, never from the
  hour of the schedule. Its changes end with the threshold proposals that stand, in
  this order: the bike's FTP (`proposal`), the run's threshold pace (`run_proposal`)
  and the swim's CSS (`swim_proposal`, step A6 of stage 5). Each is named only when
  it stands against a threshold in force (verdict `proposed` or `faster`), never a
  first one with none in force, and there is no "no proposal" change. A part or a
  rule a report does not know is refused (`UnknownShape`), so a new one needs its
  reader in `report_from_json` in the same commit.
- Generate follows the weekly rules (spec 13.2, step 7 of stage 4). They enter in
  one place, `week_reading` in `app/planner/store.py` with `rules=True`, reached
  through `asked_reading` by Generate, the coach's drafts and the brief's options:
  the levels are `Adaptation.levels()` and `PlanInputs.raise_held` holds the first
  build week's raise. Do not read the weekly rules anywhere else (the rules inside a
  week, below, are others), and keep `GET /plan` and `GET /plan/weeks` on the
  reading without them, which is cheaper. What the rules
  changed is written beside the copy (`rules_changed`, and `adaptation_report` when
  Generate was sent one), never compared by `same_inputs`, so a plan stored before
  still answers for the same inputs; `raise_held` is compared. A brief's load or
  key level wins over the rules and is then not listed. Planning reads the report
  through `GET /adaptation/planning`, which writes nothing and reads no rule.
- The weekly report's block on Planning (`src/pages/planning/ReportBlock.tsx`,
  words in `reportBlockWords.tsx`, read by code in `reportWords.ts`) stands above
  Generate and shows the server's report,
  verdicts and sentences; a template is named by the server's `name`, else its id.
  "Generate from the report" writes the report again and sends its id only when the
  run answers the report shown. A test of Planning about something else answers the
  block's read with `noReportRoutes` (`src/test/report.ts`).
- Adapting the week under way (spec 13.2, "Inside the week as built") is three pure
  rules in `app/adaptation/inweek.py` that propose one change of the editor's
  commands at a press; the editor is their only judge (applied with no refusal, no
  violation marked new), so never copy a spacing rule into them. Their read
  (`app/adaptation/inweek_reads.py`) writes nothing, and it alone fills
  `Editing.not_done`, the only way a skip may name a session of a day gone by. The
  apply stores the change through `use_engine` (`app/editing/store.py`), drafted by
  the engine, with the rule's sentence as its `why`; no job runs the rules. Who
  drafted a change and why is stored by the store alone (`plan_change.drafted_by`
  and `.why`), and a change made by hand has neither. On Planning the button and
  its panel (`src/pages/planning/AdaptWeek.tsx`) are one of the week editor's kinds
  (`adapt`), shown only where the options say `adapts`; they repeat the server's
  sentences and preview, and word only their own labels.
- The read routes of the Statistics screen (`app/api/stats.py`) read what the passes
  after a sync stored and write nothing. The screen asks the two of the data checks
  only once their group is first opened (`src/pages/statistics/DataChecks.tsx`),
  since one of them asks Intervals.icu. Every answer under `/api`, and `/health`,
  carries `Cache-Control: no-store` (`app/api/no_store.py`).
- Statistics' three sections of a bar a week (spec 4.3, 16) read `GET /stats/volume`,
  `GET /stats/distribution` (Intensity) and `GET /stats/compliance`
  (`app/api/stats_weeks.py`), which write nothing and store nothing.
  - The weeks answered end with the week of the athlete's today (`weeks_ending`), and three
    more are read for the four-week figures (`FOUR` in `app/athlete/volume.py`). The
    frontend asks for a number of weeks and works out no week and no sum.
  - `app/athlete/volume.py` is pure. A week's sums are `week.summarize`'s, so a week there is
    the Calendar's, which a test holds; a load is `load_brought`'s. What was planned is
    `store.planned_totals`.
  - Strength (D25, a log and no plan) is `sport.is_strength` alone, the type `WeightTraining`. It is
    told apart in Volume only (`Done.strength`), out of `other`: the stored sport stays `other`,
    and no load, series, matching or plan reads it. `FITNESS_SHARE` keeps its own constant, and a
    test holds that every type it names is strength.
  - `app/adaptation/compliance.py` is pure and judges nothing: it counts `SessionMatch.kind`.
    Change a class in `matching.py`, never there. The share is done as planned over those
    judged, and an exceeded session is not done as planned (the athlete, 2026-12-23).
  - `app/adaptation/distribution.py` is pure (spec 8.1, "The time done, read by week"). Its two
    views, by power and pace and by heart rate, are never added together, and nothing is
    judged: do not ask `shares_against` for what was done without the athlete's decision.
    Change where a zone lies in `app/planner/zones.py`, never there.
  - A time in the zones is read against `load_ftp`'s, `load_pace`'s or `zone_lthr`'s threshold,
    and a stored time only at the current `MODEL_VERSION`. A pool swim is read from its laps, at
    any version, and an upload's laps are not read (R457).
  - `why_unread` repeats the sync's two conditions (`streams.to_fetch`, `compute.to_compute`),
    and `laps_to_fetch` the laps' (`laps.to_fetch`): change both sides; a test for each holds
    them equal.
  - A week's aim follows the Calendar's rule and its sentences (`NO_TARGET`), beside the view by
    power and pace with all sports alone. Four weeks have one only when all four share it.
    `THIN_UNDER` is unreviewed (R553).
  - The three sections share `weeksWords.ts`; the names of the classes are
    `matchingWords.ts`'s and those of the zones `intensityWords.ts`'s, as on the Calendar.
  - `askBesideThePlanAgain` asks the three again, since a change of the plan changes them all.
  - A test that opens Statistics answers the three routes, and the recovery signals', with
    `weekBarsRoutes` (`src/test/statistics.ts`). The mock answers them with an invented year, the
    last ten weeks generated (`PLANNED_WEEKS` in `frontend/mock/backend.ts`), whatever the scene;
    the states of Intensity are in that year (`LEFT_OUT_WEEKS`, `aimIn`), with no address of
    their own.
- Statistics' Recovery signals (`RecoverySection.tsx`, spec 4.3, 8.7) read `GET /stats/wellness`
  (`app/api/stats_wellness.py`), which writes nothing and answers every calendar day.
  - What is said of a day, a flag or a missing line, is the server's sentence as sent; the
    screen words and compares nothing. It says one for a missing line from the null, never from
    the state.
  - Readiness's verdict is not charted, and no color of it is on the chart (R579).
  - None of it goes to the coach: a test holds that no tool returns a model or a field of it.
  - The mock's days of each state are listed above `FIRST_NIGHT`.
- Statistics' Heat and altitude (`HeatAltitudeSection.tsx`, spec 4.3) reads
  `GET /stats/conditions` (`app/api/stats_conditions.py`), which writes nothing: the workouts
  marked, newest first, and how many in the last `SHORT_DAYS` and `LONG_DAYS`
  (`app/athlete/conditions_log.py`). No chart, no score, no target and no advice, and do not add
  one without the athlete's decision.
  - Which workouts are marked is one read, `marked_workouts` in `app/api/marked.py`, which asks
    `conditions_of` and nothing else. The log, `marked` on a week of volume, distribution and
    compliance, and `after_altitude` on a day of the recovery signals all go through it: never
    count a mark a second way.
  - `app/athlete/conditions_log.py` is pure and holds its sentences. A mark changes no number:
    a test holds every field the other sections answered before equal with workouts marked and
    with none (`tests/api/test_stats_conditions.py`).
  - The line of the marks beside a week's chart is `marked.ts` with whole entries in
    `weeksWords.ts`; the server's sentences (`note`, `heart_rate_note`, `after_altitude`) are
    shown as sent.
  - After the conditions of a workout are saved, `askMarksAgain` (`src/api/stats.ts`) asks again
    the reads a mark changes (`SAY_MARKS`).
  - None of it goes to the coach (`tests/chat/tools/test_conditions_log.py`).
  - A test of another thing that opens Statistics answers the log through `weekBarsRoutes`. The
    mock's marked workouts are one list; `/statistics?conditions-log=none` has none, and
    `?conditions=number` on an activity's page marks it by both numbers.
- Statistics' Pace curve (`PaceCurveSection.tsx`, spec 4.3, 8.3) and the Power curve's critical
  power show the server's readings and its fitted points, and compute none.
  - The fitted curve is drawn by `fittedSeries` (`fittedCurve.ts`) with the chart's existing
    options, over the hill-corrected form alone on the runs. Its shape and its name tell it
    apart, never its color alone (R641).
  - None of it goes to the coach: a test holds that no tool returns a model or a field of it.
  - A test that opens Statistics answers the pace curve through `weekBarsRoutes`. The mock's
    states go by `?runs=none|unread` and `?rides=below` on `/statistics`.
- A route that asks Intervals.icu does it inside `intervals_client`
  (`app/api/intervals.py`), which turns every way the call can fail into an HTTP
  error with a fixed sentence, and holds no database connection meanwhile. The
  frontend repeats those sentences, and only those, to the user.
- The comparison with Intervals.icu (`app/athlete/check.py`) is built from records
  that know their own difference and verdict. The command and the routes use the
  same ones, so a tolerance is changed in one place. A ride with a flagged power
  spike is set aside in the power curve's comparison (`not_set_aside`): it is
  counted neither way, and neither side's best is taken from it. On the screen the
  data checks share `checksWords.ts`, and a tolerance or a count in a text is always the
  server's number.
  - It tests the formulas, so it works each ride's load out with the FTP
    Intervals.icu used when it is read (`comparison_load`), and compares the days
    on a series built from those loads (`compare_series`). Do not hold a stored
    load or the stored series against Intervals.icu's: they follow the athlete's
    own FTP. How many rides compared have a stored load on another FTP is
    counted (`count_rides_on_another_ftp`) and judged against nothing.
  - Runs and swims are held against Intervals.icu's load from pace
    (`intervals_pace_load`), never its training load, which is a heart-rate load
    for them; ours is worked out with Intervals.icu's threshold pace
    (`paced_comparison_load`). They are counted per sport and reported, and never
    change whether the check is met. How many have a stored load on another
    threshold (half a second or more apart, `SAME_PACE_SECONDS`) is counted. The
    day comparison keeps Intervals.icu's own load for runs and swims.
  - Every activity with Intervals.icu's heart-rate load (`intervals_hr_load`) is
    held against ours worked out with the LTHR, maximum and resting heart rate
    Intervals.icu recorded on it and the athlete's weighting
    (`hr_comparison_load`), counted in five groups (`HEART_RATE_GROUPS`) and
    reported. How many have a stored load on other heart rates of the athlete's
    is counted, compared exactly. In the day comparison an outdoor ride and
    another sport bring that load. With no weighting nothing is compared, and
    neither the command nor a route ever says which weighting is set.
- The coach (`app/chat/`, spec 15) reads, explains, drafts a week's brief and, since
  step C4 of the coach, writes a week's sessions as a draft, and changes nothing
  itself: the athlete generates a drafted brief's week, or uses a draft of
  sessions, from its card. Its instructions
  name Planning's Make again and Apply thresholds (step 14 of stage 3), and the
  coach runs neither. Its
  loop, its tools and its number check are ours; a provider is behind the neutral
  contract of `app/chat/contract.py`, and only `app/chat/providers/` imports
  `anthropic` (a test says so).
  - No test, check or CI run reaches a model: tests use the stand-in
    (`tests/chat/standin.py`) or the real adapter over a mock transport. The one
    real call is `app.chat.check`, on the athlete's yes.
  - No tool is sent `strict` (since 2026-12-12, spec 15.5): the provider refuses
    the grammar of all the tools strict together. The guard is the loop's own strict
    check of a call's arguments, which answers BAD_ARGUMENTS (R263). A change to a
    tool's schema or to what the adapter sends is not checked until the athlete
    runs `python -m app.chat.check` against the real provider; no test or CI does.
    So a change to a tool's schema, a tool added or the prompt needs that
    real-call check, the athlete's, before the push (`--changes` asks the question
    of `propose_changes`, `--report` that of `get_adaptation_report`, `--activity`
    that of `get_activity`).
  - The coach is told to write a session's title and purpose and a draft's reason in the
    language the athlete writes in, in the prompt and in the texts of those fields; a new
    field a person reads says the same in its text. The prompt names no button of a card. No
    check looks at the language the model writes in, so nothing holds it (R821).
  - `propose_sessions` writes into the week Generate makes or, by its argument
    `week`, the week under way once that week is made (`week_asked`, spec 15.3,
    since 2026-12-15); `next_week` stays Generate's rule alone, so do not widen it
    for the coach. The coach's reply is read for paragraphs, lists and `**bold**`
    only (`blocks.ts`, `runsOf`), never as HTML, and a draft's `under_way` is the
    server's, worked out when read: the card only says it.
  - A tool reads through the screens' own reads (`read_*`) and works out no number.
    Whatever a tool returns leaves the machine for the provider, so a new field is
    a decision: `GET /coach` lists what is sent, tool by tool (`sent_to_provider`),
    and a test names what no tool may return. `get_plan` gives the brief of the
    generated week through `read_generated_week`, Planning's own read of that week.
    A tool builds its models field by field, so a field a screen's read gains
    leaves the machine only when a tool names it: since step 15 of stage 3
    `get_athlete_state` names the event's `discipline`, `format` and `legs`, and
    `get_plan`'s `made_from` its `own_split` and `event_changed`, both listed by
    `GET /coach`; since its part 2 `get_athlete_state` names a B event's
    `light_days` and `get_plan` the plan's other `events` and its generated
    week's `week_events`; since the double-threshold-days step `get_methodology`
    names `double_days` (null or `per_week_max`, `hours_between_min`, `sentence`)
    on the key sessions and each phase, `get_week`, `get_planned_session` and
    `propose_brief`'s sessions a session's `double` (`session`, `sessions`, or
    null), and `get_plan`'s generated week and `propose_brief`'s week their
    `doubles_left_out` (`day`, `sentence`). Since step 16 of stage 3, part 1,
    `get_athlete_state` names the marker goal in force as `marker_goal` (its
    marker and sport, test week, block, target in the field of its unit,
    `reached`, `not_practiced` and `read_by_the_plan`), never its
    `threshold_now`, id, state or day, and `event` stays null while one is in
    force. Since its part 2 `read_by_the_plan` is whether the goal's sport is
    practiced (`MARKER_GOAL_READ_BY_THE_PLAN` is gone), and `get_plan` names a
    phase's `focus` and its generated week's `week_focus` and `week_test`, never
    `goal_changed` nor the plan's `marker` block; `get_planned_session` gives no
    `test`, its read being called without the tests. The tools that read what
    Generate reads take the installed tests from `ToolContext.threshold_tests`, a
    required field (the checker's ruling 17); a draft gains no field, its week's
    `focus` and `test` named by none of its models. Since step 20 of stage 3
    `get_methodology` names `meant_for` (null, or `discipline`, `formats`,
    `sentence`), each template's `distance` and `long`, and each phase's own
    `key_templates`; no tool names a plan's `distance`, the brief options'
    `long` or `not_meant_for_goal` (R198), nor a goal's `not_planned_yet` or the
    plan's `later_events` (piece 8 of step 17). Since step 17 of stage 3, part 1,
    `get_athlete_state` sends every goal in force (the athlete's pick 6), from
    `read_goals`' list alone: `events` and `marker_goals`, earliest first, each
    with the fields sent for the one; `event` is the first A event, null without
    one (a B or a C event alone is in `events` only), and `marker_goal` the first
    marker goal, its `read_by_the_plan` true only when its sport is practiced and,
    since part 2 of step 17, with an A event in force its test week is not after
    the week of the first A event in force (`_beside`, asking
    `focus.read_beside_event`; before, only when no A event was in force), false
    for any later one; the tool's description says the rule. No tool names a
    goal's `test_week_note`, and `get_plan`'s `week_test` may carry
    `TEST_IN_LAST_WEEKS`, a fixed sentence. It takes the list's first
    marker goal, not `store.goal_read`'s tie rule (R211), and "in force" is by
    today, not by the plan's week (R212). What a tool sends is said in
    three places that move together: `SENT_BY_TOOL`,
    `frontend/src/test/examples/coach.json` and the
    mock's `SENT_TO_PROVIDER`. The draft's models gain no field: `drafts_of`
    reads them strictly, so a field added makes every stored draft no draft. The
    one way past that is the double days': `double` and `doubles_left_out` are
    left out of a stored draft's result when there is none (`exclude_if`), so a
    draft stored before reads exactly as written, which tests hold with an older
    draft written out by hand and a none written out being no draft. No
    tool gives the preferences. No tool names a session's
    `edited_outside` either (step 21 of stage 3, pick 7), though
    `get_planned_session` reads the page with the clock since step 10 of stage 4;
    naming it in a tool is a decision of the athlete's. Since step 10 of stage 4
    `get_adaptation_report` answers the stored weekly
    report as `GET /adaptation/report` does, and since step B2 of stage 5 there are
    thirteen tools, with `get_race_day` (spec 15.3). Since step 10 too the number
    check reads a field named `ratio` or ending in `_ratio` as a percent whatever its size. Since
    pull request 4 of the check-in `get_activity` names `check_in` (null, or `effort`,
    `effort_min`, `effort_max`, `feel`, `reasons`), and no other tool names a field of what the
    athlete said of a workout (`tests/chat/tools/test_check_in.py`). The effort's scale comes
    from the tool: the prompt writes no digit of it, since a number of the instructions supports
    the same number in every reply (`test_the_numbers_of_the_prompt_are_the_few_it_means_to_hold`).
    No value of
    sleep, HRV or resting heart rate is sent, only readiness's verdict. The prompt says what they mean
    since step C3 of the coach, within its ceiling of 7,500 words (raised from
    6,000 with the plan of stage 4; from 4,000 by the athlete's pick of
    2026-12-11, step C4; from 2,900 on
    2026-12-10); a test holds the ceiling, and raising it is the athlete's ruling.
    Since step C4 `get_methodology` gives each template's steps in the shape of a
    step the coach writes, its first and last level as lists of a name and a
    value (a name the file gives is never a key of a result), and a fill
    template's `fill`, a repeated template once; `get_week` and
    `get_planned_session` name `written`, and `get_planned_session` `purpose`.
  - The prompt (`app/chat/prompts/coach.md`) is byte-stable and holds nothing of
    the athlete, and a conversation is shown to the provider the same way every
    time (`shown.py`): requests are append-only, so the cache and the thinking
    blocks hold. Do not put the day, a count or anything that changes in them.
    A workout a message points at (`about`, spec 15.5) is stored with the message
    when it is sent, its kind, id, day and title, and its line (`about_line`) is
    built from that alone: never read the workout again to write the line. A
    replayed `client_id` keeps its stored `about`, and is not resolved again.
  - A provider's error carries nothing of the provider: it is mapped to a contract
    error and logged by class and status only. What the athlete reads is one of the
    fixed sentences of `app/chat/sentences.py` and the route's own; the coach's
    panel repeats only those, and its one sentence of its own, for a cut stream,
    is in `explain.ts`.
  - A turn streams from one worker thread and holds no database connection while
    the provider is asked (`app/api/coach_stream.py`). One turn at a time per
    conversation is a lock in the process's memory, which rests on the production
    image starting one process; a test fails if its command names `--workers`.
  - The number check (`numbers.py`) is the promise of D2's warning: change what it
    accepts and you change that promise, in the spec in the same commit.
  - The instructions of a turn are worked out per turn, `coach.md` and the coach
    notes of the methodology chosen in Settings at that turn (`turn_instructions`
    in `app/api/coach.py`), read in the route's short session before the stream, so
    the athlete's choice reaches the next turn. They stay the same bytes for the
    same notes, since the cache and the thinking blocks rest on that, and the same
    instructions go to the provider and to the number check.
  - The coach is not told which screen is open (decided by the athlete): the panel
    sends what the athlete wrote and the workouts the athlete attached, and nothing
    else.
  - A tool of the coach reads; two draft, `propose_brief` and, since step C4,
    `propose_sessions`; none stores. The brief's draft
    (`app/planner/store.draft_week`) reads and makes the week as Generate does,
    takes no lock and writes nothing, and a test holds every row of every table
    the same after each tool. Both run once an answer (`once_an_answer`): the loop
    answers a second call of `propose_brief` "One brief at a time".
  - A draft of sessions (`propose_sessions`) previews `WriteSessions` on the week
    as the editor reads it, or on the week Generate would make when it is not
    planned yet, and stores nothing. What cannot exist is refused, as a result the
    coach reads (`refused`: case, fixed sentence, `where`), never an error; every
    week rule the week breaks is a warning. Do not turn a week rule into a refusal,
    nor a refusal into a warning: the cases and their sentences are
    `app/planner/written.py`'s `SENTENCES` (spec 10.2, "A session the coach
    wrote").
  - A draft of sessions carries `read`, `reading_of` of the week's listed sessions
    as `held_to_json` writes them (or `unmade:` and that of the week Generate would
    make). `use_written` writes the draft only while the week still reads so, else
    "The week changed since this draft. Ask the coach for a new one.", and the use
    route answers a draft already used with the plan again, writing nothing. Never
    show `read` to the athlete, and change what `held_to_json` writes knowing it
    changes every reading.
  - Drafts of both kinds are found strictly by their tools' current models
    (`drafts_of`, `sessions_drafts_of`, `changes_drafts_of`), and their standings
    come from one ordering of all three: only the newest draft of any kind is
    offered. Each kind
    has its example (`coach-conversation.json` for a brief's,
    `coach-conversation-sessions.json` and
    `coach-conversation-sessions-change.json` for sessions), and a written session
    its (`plan-session-written.json`, `plan-weeks-written.json`).
  - A draft is the stored `propose_brief` call and its result, and nothing else is
    stored: no table, no migration. `drafts_of` (`app/chat/drafts.py`) finds them,
    strictly by the tool's current models, for the conversation's read and the
    route alike; a stored draft has no version, so changing those models makes
    older drafts no drafts. The route that generates a draft's week reads the
    brief and the reason from the stored arguments, never from the request.
  - The coach's reason holds no number (`holds_a_number` in `numbers.py`, the
    number check's own reading): it is stored with the plan and shown on Planning,
    where no warning stands beside it. The instructions never write a zone as Z and
    a digit: the number check's support reads that digit as a number.
- The coach's third draft (`propose_changes`, step 9 of stage 4, spec 15.3) is a
  change through the editor's own commands, the ten that change sessions, found as
  the other drafts are (`changes_drafts_of`). Its arguments are the preview route's
  own command models (`SessionCommandSent` in `app/api/commands.py`), it is
  previewed by the editor's own functions (`read_week`, `apply`, `preview`) and its
  sides made by the route's (`preview_sides`), so it equals `POST /commands/preview`
  field for field; applied, it goes through the editor's one path of a change
  (`use_commands`, `_stored`), `drafted_by` `coach`. Do not give it a shape or a
  preview of its own. A command naming a session already trained is refused at the
  draft and at use by one function (`names_trained`); the editor by hand is not.
  The three drafting tools are counted together by `once_an_answer`.
- A session the coach wrote (`PlannedSession.written`, origin `coach`, migration
  0033, spec 10.2) has no template and no level: exactly one of `template_id` and
  `written` is set, and nothing may assume a template. What reads one (the
  validator's lookups, the week builder's rotation, kept keys and double days, the
  levels last planned, a test's detection) passes a written session over; a new
  reader of `template_id` must too. Its category is the highest zone a work step
  reaches (`category_of`), key is a category above low, and its reason key, else
  long, else fill; the coach gives only `long`. It is written into a week only by
  `WriteSessions`, alone in its change, through `use_written`, and the change says
  `drafted_by` `coach`. Resize and change level refuse it (`written_session`).
- A brief's shape is judged in one place (`brief_of`, `app/api/plan.py`), and what
  Generate answers for a plan made in one place (`what_generate_answers`,
  `app/planner/store.py`). `POST /plan/generate` and the coach's route both go
  through `generate_week`, which holds the transaction and maps the refusals, so
  the two cannot store or refuse apart. Who filled a brief (`brief_by`, `athlete`
  or `coach`) and why stay out of the comparison, so an equal brief writes nothing.
- A week made and not stored (`made_week`) is described by the same functions as a
  stored week (`planned_week`); `tests/api/test_made_week.py` holds the two equal
  field by field. A field added to one is added to the other.
- Coach notes (`app/methodology/notes.py`, `app/chat/notes.py`, spec 9.2) are
  `<id>.coach.md` beside a methodology file, and the rules keep what the coach says
  as reviewed as the file's numbers.
  - Never commit notes without the athlete's acceptance in their first line, the
    fixed comment with its day: the loader refuses notes without it, and a changed
    notes file is reviewed and accepted again, with a new day.
  - A number may stand in them only where `get_methodology` returns it for that
    file, since every number of the instructions supports the same number in a
    reply. `create_app` refuses to start otherwise, naming the file and the
    numbers, and a study's own figures are written in words.
  - A citation is a source's id in square brackets, or `[file]`. The ids are
    derived by the loader from the first author and the year
    (`app/methodology/citation.py`), per file, and pinned by hand for every shipped
    file (`SOURCE_IDS` in `test_shipped.py`): never write an id into a YAML file.
  - Never touch a methodology file's YAML for the notes or their ids: a byte
    changed changes its hash, and every plan made with it loses its target and its
    edits (R58). The notes are not in the hash; the fuller account goes there.
  - The notes say nothing about the screens or what the coach can do, which
    `coach.md` owns, and stay within 2,500 words, which a test holds.
- The frontend's types (`src/api/types.ts`) are written by hand after the response
  models. The made-up answers in `frontend/src/test/examples` hold the two together:
  `backend/tests/api/test_examples.py` checks each against its response model, and
  the frontend's type check against its type. Change a response model, and you
  change its example and its type in the same commit. Every route a screen reads
  has an example; a test says so.
- A read from the API goes through `whenAwake` (`src/api/wake.ts`), which waits for
  a sleeping server by asking `/health` (spec 5.4). So does a write that is safe to
  send twice, like a sync, a choice about copies, a history import, with or
  without a count, a save of the sports practiced, Generate, which names its
  week, and so the week of a coach's draft, a publish, which one lock and the
  stored hashes make send nothing the second time, a check for outside edits
  (`checkOutside`), which writes only what it found and only where it differs, an
  answer to a session edited outside (`answerOutside`), which the same answer twice
  writes once and which sends nothing, a preview of commands, which writes nothing, an apply, whose
  token and commands make the same apply twice store one change, or a turn of the
  coach until its stream begins, which its `client_id` makes safe; nothing else
  may be sent again by itself. A week's History (`GET /changes`) is a read and
  goes through it too; a revert is a preview and an apply like any change.
- A new version of the application is told by `src/api/version.ts` alone (spec 4): the entry
  script `/` names now against the page's own. It looks only when somebody comes back to the
  tab, never on a timer, since a request wakes the host, and a failure says nothing. Change how
  the build names its entry and you change `ENTRY_SCRIPT`: no test would say (R888).
  - The notice (`src/layout/NewVersion.tsx`) lies in the blank band above a screen's title
    (`--space-above` in `AppShell.module.css`): put nothing else there. Never reload by itself.
  - A test's page has no such script, so nothing is asked; `setup.ts` forgets what was seen.
    Look at it in the mock with `?version=new`.
- What went wrong is put into words in one place, `src/api/explain.ts`. It repeats
  the server's fixed sentences for a refusal (409), for what is not there (404),
  for a value that cannot be (422) and for Intervals.icu, and nothing else a
  failing server says. A route that refuses with a 422 of its own gives it a
  fixed sentence; the framework's own 422 is a list and is not shown. How a turn of
  the coach ended is put into words there too (`explainTurnEnding`): the server's
  sentence for an error or a stop, with a rate limit's wait, and one sentence of
  ours for a cut stream.
- The coach's panel (`src/layout/coach`, spec 4.6) lives in the frame
  (`AppShell.tsx`), opened from the header on every screen and kept on the page
  once opened, so a turn goes on across screens and while it is closed.
  - One turn at a time: nothing more is sent while one runs.
  - The stored conversation is the truth, and the running turn only a view of the
    stream, in the stored turn's order, so nothing moves when the stored turn
    replaces it after every end.
  - A turn is sent again only by the athlete's Try again, with the same text and
    `client_id`, which the server continues or replays; never by itself once its
    stream has begun.
  - Stop aborts the request, which closes the connection; there is no route for
    it. The panel then reads the conversation again for about fifteen seconds
    (`READS_AFTER_STOP_MS`) and shows the turn as stored.
  - The stream is read by `sendTurn` (`src/api/coach.ts`) with a `fetch` whose body
    is parsed as it comes (`src/api/eventStream.ts`), not by `EventSource`, which
    cannot POST and reconnects by itself. Every sentence about how a turn ended
    comes from `explain.ts`.
  - A reply is plain text read for paragraphs, simple lists and, since 2026-12-15,
    bold between two `**` (`blocks.ts`); no Markdown library, and nothing of a
    reply is ever put in as HTML.
  - A draft's card (`DraftCard.tsx`) is drawn from the stored turn only, under the
    last reply of its turn, never from the stream, so a running turn shows none.
    It judges nothing: its standing, and whether its week is planned or changed by
    hand, are the server's at each read. `generateFromDraft` (`src/api/coach.ts`)
    sends only whether to replace and goes through `whenAwake`. The question
    before a week is replaced is one component (`ReplaceQuestion.tsx`), which takes the
    week's two days and is worded here too, and a brief in lines one function
    (`briefLines.ts`), both shared with Planning.
  - `askBesideThePlanAgain` (`src/api/plan.ts`) also asks every conversation
    again (`['coach', 'conversation']`), so a draft's standing follows Planning's
    Generate and an applied edit.
  - A screen asks for the coach through `useAskCoach`
    (`src/layout/coach/askCoach.ts`), which the frame provides: `ask` opens the
    panel with a sentence in the box, unsent, only while the box is empty and no
    turn runs; `attach` opens it with a workout attached to the next message, once
    and three at most, even while a turn runs. A screen attaches only through
    `attach` (`AskAboutThis.tsx`); the attached workouts belong to the box, as its
    text does. Planning's closed brief, Planning's rows and the pages of a planned
    session and of an activity read `GET /coach`, so their tests answer it
    (`src/test/coach.ts`).
  - `about` is on every `ShownMessage` and every `CoachSaid` (`ShownAbout`,
    `CoachAbout` in `types.ts`): every message of every coach conversation example
    carries it, filled on one athlete message of `coach-conversation.json`. The
    chips of a stored message show what the server stored, not what the box held;
    only the running turn's message shows the chips it was sent with.
- A screen recognizes a refusal over deletions by `ApiError.deletions` (the code),
  never by the sentence; `explain.ts` still only repeats sentences. Every count and
  day in the question and in the refused sync's warning is the server's.
- Sync now (`src/api/sync.ts`) reads what is still waiting from `GET /sync/status`,
  not from the answer of the sync, and stops when a batch moves nothing. Import
  history shares that loop (`fetchWhatWaits`) and what is asked again afterwards
  (`askAgainAfterSync`). Only one of the two runs at a time, and starting one
  clears what the other last said. The History block stands under Sync now and
  never moves: only its lines change.
- The Publish block on Planning (`src/pages/planning/PublishBlock.tsx`) reads
  `GET /publish/status` (`src/api/publish.ts`) and computes nothing: the window,
  the counts, whether anything is pending, whether writes are on and the sentence
  of sessions that cannot be sent are the server's. After a publish, whether it
  answered or failed in any way, `askAgainAfterPublish` asks again for the status
  and every planned session, because a failed publish may have removed or sent
  part of its work; a Generate asks for the status again (`showGenerated`), and
  so does an edit (`askAgainAfterEdit`), whose skipped and deleted sessions'
  events are to remove. Since step 21 of stage 3 it also says when Intervals.icu
  was last looked at, offers "Check for outside edits" once a session is sent
  (the server's `unchanged` or `to_update`), writes on or off, one of Publish and
  the check at a time, says what a check found from its counts, says that
  Intervals.icu could not be looked at after a publish only on the server's
  `look_failed` (never on `looked`), and lists the server's `outside`, those
  acknowledged under a quieter line. Each session's answers are
  `OutsideAnswers.tsx`, shared with the page of a planned session: the sentence of
  what was found (`outsideSentence` in `words.ts`, over `outsideWords` and
  `driftFieldWords` of `sessionWords.ts`), what was
  answered, and "Overwrite at the next publish" and "Acknowledge", the given one
  left out, neither when the server's `takes_answer` is false; one request at a
  time. After a check or an answer, answered or failed, `askAgainAfterOutside`
  asks again the status, the generated weeks, every planned session and the
  Calendar, and `askAgainAfterPublish` calls it too, since a publish checks after
  its writes. After a check the focus goes to the block's heading; after an answer
  to the button left for that session, else its sentence, through
  `useAnswerFocus` (`answerFocus.ts`), which wraps `useReturnFocus` and renders its
  owner once when the places are stored: without that render the focus was lost
  in a browser though the tests passed, so look at it in the mock after a change.
- What the rides show (`src/pages/settings/WhatRidesShow.tsx`) chooses its
  sentences by the server's verdict and by what is there, never by the numbers.
  "Use this" only fills the FTP's form with the source `estimated`; typing over the
  value makes it `manual`. A sync and a choice about copies change what the rides
  show, so both ask for it again (`thresholdProposalsKey`), and so does every
  confirmation, refused ones too. Look at each state in the mock with its scene,
  `/settings?rides=...` (the list is in `frontend/mock/backend.ts`).
- After any threshold is confirmed (`src/pages/settings/ThresholdsSection.tsx`),
  and after the profile is saved (`ProfileSection.tsx`), the screens that show
  loads are asked for again (`askLoadsAgain` in `src/api/athlete.ts`): the
  Statistics screen, the Calendar and the pages of activities. How
  many loads changed is the server's `loads_changed`, said inside the
  announcement of "Confirmed."; the screen counts nothing itself.
- The sections of Settings are listed once, by id, in `src/pages/settings/sections.ts`:
  the links under the title come from it, a name is `sectionName(id)`, and `useArrival`
  (`src/components/arrival.ts`) brings
  the section an address names (`/settings#goal`) into view and focuses its
  heading once nothing is still being fetched. It acts when the page is opened,
  not when the part after `#` changes, so following a link inside Settings moves
  no focus (spec R45, open). The series of benchmark rides, a part of Thresholds, has
  an address too (`BENCHMARK_SERIES`, `/settings#benchmark-series`) and no link in "On
  this page". The last section is Destinations, the
  checklist of spec 14.5 as text: it asks the server nothing and stores nothing.
- "On this page" (`src/components/OnThisPage.tsx`) and `useArrival` are shared by
  Settings and Planning; a section they lead to has an `id` and an `h2` with
  `tabIndex={-1}`. Planning's ids are in `src/pages/planning/sections.ts`, their names in
  `sectionWords.ts`, read through `sectionName` as a component renders,
  and there a link moves the focus too (`SectionLink`). Planning's order depends on
  whether a week is generated for this week or the next (spec 4.2): `PlanningPage`
  draws its sections and their links from one list, by key, so that a change of the
  order loses nothing a section holds. Add a section to that list.
- The forms of the goal, the week, a single day and the preferences check nothing:
  they send what was typed (`eventDraft.ts`, `markerDraft.ts`, `weekDraft.ts`) and
  show the server's sentence. Save is held only while a day or a time is empty
  (for a marker goal, while its day is empty), or, in the
  preferences, while the athlete's own split is on and a share is empty. After a write the
  section shows the answer (`setQueryData`); it does not ask again. `WindowRows`
  is shared by the week and a single day and knows nothing of either. When a form
  closes or the button pressed is gone, `useReturnFocus` puts the focus back.
- The Goal form (`EventForm.tsx`, `eventDraft.ts`) offers every discipline, a
  triathlon's formats from the server's `formats` plus Custom with three legs,
  and no distance for a triathlon. `sent` sends a single sport with `format` and
  `legs` null and a triathlon with `distance_km` null and legs only for Custom (a
  leg not a number as 0, an empty one as null); `givenBack` sends an event as the
  server gave it, to set it aside or take it back. The words of disciplines and
  formats live in `eventWords.ts`, which the Calendar's pages read too; `goalWords.ts` has
  what the goal's section and forms share, legs and `notPracticedSentence` among it,
  `goalSectionWords.tsx` the section's own and `goalFormWords.ts` the forms'; a leg is
  written through `Legs.tsx`; the sports missing from the profile are the server's
  `not_practiced`, never compared on the screen. A B event offers "Lighter days
  before", from the server's `bounds.light_days`, starting at the event's own or
  the default (`lighterDaysWords`).
- A marker goal's form (`MarkerForm.tsx`, `markerDraft.ts`, step 16 of stage 3,
  part 1) offers the thresholds of the server's `bounds.markers`, the lengths of
  `bounds.focus_weeks`, and the day the server's `test_days` give for the length
  chosen, which follows the length until the athlete types a day (`dateTyped`);
  `markerSent` sends an FTP's target as `target`, the number typed (0 when it
  cannot be read as one, for the server to refuse), a pace's as `target_pace`, the
  text typed, and an empty one as none; `markerGivenBack` sends a marker goal as
  the server gave it. The Goal section (`GoalSection.tsx`) lists, since part 1 of
  step 17, every goal of the server's `in_force` in the order given, each with its
  own Change and Set aside, Set an event and Set a marker goal always under them
  and the base's sentence only when the server answers `base`; one form is open
  at a time for the whole section, and when one closes the focus goes to the
  Change of the goal concerned, else the button of its kind, else the heading. It
  orders nothing and decides no Take back (the server's `can_take_back`). Under a
  goal in force it says the server's `not_planned_yet` as given, after the
  sentence of the sports not practiced, comparing nothing, and since part 2 of
  step 17 the server's `test_week_note` after it, as given. It says a
  marker goal in force from the server's fields alone: its test week, block, target, value now
  and "Reached." only on the server's `reached`, never compared on the screen. Its
  words live in `goalSectionWords.tsx`, its name in `goalWords.ts` (`markerName`) and its
  form's in `goalFormWords.ts`; Planning has whole sentences of its own (`planWords.ts`).
  `MARKER_NOT_PLANNED`, part 1's sentence that no plan reads a marker goal, is
  gone since part 2. "Earlier goals" holds both kinds.
- The athlete's own split on Settings (`PreferencesSection.tsx`) is shown, like
  the bricks, only for two sports or more: a box and a share a sport of the
  profile, the hint from the server's `split_rules`, the fields starting from the
  stored split when `split_read`, else `split_start`. The draft knows whether the
  part was touched; hidden or untouched, the stored split goes back as stored, and
  one the plan does not read opens off and says so. The double threshold days
  there are shown only when the server's `doubles_offered` is true, a box a
  weekday, after the split, and the stored days go back as stored while the part
  is hidden; Settings' Methodology says a file's block in the server's sentence
  (`double_days.sentence`) beside the key sessions a week and on each phase.
- What a methodology is meant for (step 20 of stage 3) is said from the server
  alone: Settings' Methodology (`MethodologySection.tsx`) gives
  `meant_for.sentence` under the summary and in the choice, each key template's distance
  and "The sport's long session", a phase's
  own `key_templates` under its name, and `not_meant_for_goal` with a link to
  Goal. The section's words are `methodologyWords.tsx`: a caption that names a phase is an
  entry for each phase, never a name lower-cased by code. A source
  is keyed by its place, since what it backs is worded. A goal saved asks the methodologies again (`GoalSection.tsx`). Planning's
  Generate block (`GenerateBlock.tsx`) says `not_meant_for_goal` with "Change the
  goal in Settings" and holds nothing back; Made from says `made_from.distance`
  (`madeForDistanceWords` in `planning/planWords.ts`); the brief's key choices name a
  template marked long with `keyTemplateNameNow`, "(long session)". The screens
  compare no goal with a file.
- The week brief on Planning (`src/pages/planning/BriefPart.tsx`,
  `briefDraft.ts`) checks nothing and works out nothing: its fields start from
  `GET /plan/brief`, Generate is held only while a field of a group that is on
  is empty, and a refusal shows the server's sentence. It is read by
  `useWeekBrief` (`src/api/plan.ts`) under `['plan', 'brief']`, so
  `askPlanAgain` and `showGenerated` ask it again. A generated week says what its
  brief set from the server's `brief` and `set_by` alone. Its Split group says
  the shares are the athlete's own, with a link to Settings, from the server's
  `split.source` alone; a generated week says "Planned with your own split" from
  `own_split`, and the newest plan's week warns from `made_from.event_changed`,
  after the thresholds' warning. A generated week says each of its `events` in
  one line (`weekEventSentence`, `src/pages/planning/words.ts`), and the outline
  the plan's other `events` (`planEventInWords`) and then, one line each, its
  `later_events` (`laterEventInWords`: "Later: <name>, <day>, not planned yet."),
  from the server's fields alone;
  the Calendar says no event yet. Since part 2 of step 16 the outline says the
  plan's `marker` (`planMarkerSentence`) and a phase with its `focus`
  (`phaseInWords`), a generated week its `focus` (`weekFocusSentence`) and, for
  a planned test, its test week (`testWeekLine`, `TEST_NAMES`), and a test left
  out the server's `sentence`, all in `planning/words.ts` from the server's
  fields alone, Planning calling the form of each whose name ends in `Now`; the
  newest plan's week warns from `made_from.goal_changed`
  (`GoalChanged` in `WeekSection.tsx`). Since part 2 of step 17 a plan with both
  an A event and a marker goal says on its outline the event's line and then the
  goal's (`planMarkerBesideEventSentence`, by the checker's ruling R-b; R222), a
  phase with a focus may be a build ("Build, focus on the bike"), and a test week
  in the last weeks before the event says the server's sentence
  (`TEST_IN_LAST_WEEKS`) as a test left out does. The brief's key group says
  `briefWords.noKeyToSet` ("A brief sets no key session in this week.") whenever the
  server's most is 0, and `briefDraft` starts that group off. The page of a test
  session says the server's `test.after` and a link "Thresholds in Settings"
  (`PlannedSessionPage.tsx`); the Calendar says nothing of a goal (R180).
- Planning shows this week and next week, each when generated, from one request
  from `today` to `next.week_end` as `GET /plan` gave them (`usePlanningWeeks`
  in `src/api/plan.ts`), which the brief's form reads too: it works out no day and
  no week (spec 4.2, "The week editor as built"). The editor of a week
  (`weekEditor.ts`, `SessionActions.tsx`, `AddSession.tsx`, `RemoveWeek.tsx`,
  `ImpactPanel.tsx`, `editFields.tsx`, `editDraft.ts`, `violations.tsx` in
  `src/pages/planning/`, the requests in `src/api/commands.ts`) offers only what
  `GET /commands/options` lists, checks nothing, previews every action and applies
  with the preview's token; one change at a time per week. The impact panel shows
  both sides as the server answers them, `changed` and `new` included, and
  compares nothing. After an apply, answered or failed, `askAgainAfterEdit` asks
  again the plan's key (the plan, the weeks, the sessions, the brief, the options)
  and the Calendar and the publish status (`askBesideThePlanAgain`). "Remove this
  week" is one change of a delete for every session the options say takes one.
  The marks' words are one list, `sessionMarkWords` in
  `src/pages/planning/sessionWords.ts` (and `sessionMarkShortWords` for the month), read
  through `sessionMarksNow` (`words.ts`) by the Calendar's card and a planned session's
  page, by code (`sessionMarkCodes`) by a generated week, the preview of a change and the
  history (the coach's card of sessions says one alone, `written`), from the
  server's `origin`, `locked`, `skipped` and
  `warned`, and since step 21 of stage 3 a fifth, "Edited outside", from
  `edited_outside` not being null, kept whole in the month (it fits at 60rem with
  little to spare; "Edited out" if it ever does not). A violation's sentence keeps its own full stop, and the screens add
  none. Under each generated week, the History (`HistoryPart.tsx`, spec 4.2, "The
  history as built") is read once first opened by `useWeekHistory` under the
  plan's key (`['plan', 'changes', weekStart]`), so `askAgainAfterEdit` and
  `showGenerated` ask it again. Its Undo and Revert are one more thing the week's
  editor opens (`revert` in `weekEditor.ts`): the one `revert_change` previewed in
  the impact panel and applied with its token, one action at a time. The screen
  offers a revert only where the server says one is taken (`takes_revert`) and
  says the sentence of a later change only beside it; it decides nothing by date,
  place or status. What a change did in words is `changeKindWords`, in
  `historyWords.ts`. "Make again" (`MakeAgain.tsx`, between "Add a
  session" and "Remove this week") and "Apply thresholds", in the thresholds
  notice of `WeekSection.tsx`, stand where the options say `regenerates` and
  `applies_thresholds`, and nowhere else; each is one more thing the editor opens
  (`regenerate`, `applyThresholds` in `weekEditor.ts`), its one command previewed
  at once and applied with its token, one action at a time. The impact panel
  names its heading by the command and shows the preview's `thresholds` in
  Settings' words (`thresholdWords.ts`), comparing nothing. When the event changed
  too, its sentence stands inside the thresholds notice.
- Charts are our own SVG (`src/charts`), with d3-scale, d3-shape and d3-array for
  the arithmetic and nothing else (spec 5.2). One chart draws lines over days or
  over lengths of time on a logarithmic axis. Each off unless asked, it can also
  hold a value until the next point and step there, mark every point (or those a
  test passes), leave 0 out of the values' axis, and turn that axis upside down with
  ticks the caller formats. For a recording it can also run over a `clock` axis, or over a
  `distance` axis, the metres of a road, where a point without a distance is not drawn and not
  chosen and `boxes` are read in metres (`stretches` stay the clock's), take
  its `height`, its `left` edge, the `highEnd` of its values and the `tickSteps` they
  count in, draw `boxes` behind the lines (the planned work of a recording, and its climbs
  behind the altitude), hatch
  `stretches`, give a series a fainter `edge`, and be `drawnOnly`, a picture with no
  slider. In a stack of charts, as an activity's Recording section
  (`src/pages/calendar/Recording.tsx`), the first is the slider of them all and the
  others are drawn only, the altitude profile over distance among them. It can also shade a
  `range` that changes from point to point, and draw
  a series as `dotsAlone`. Both charts measure their width with `useWidth.ts`. A chart shows the
  numbers of one point
  as text beside it, can be stepped through from the keyboard, and has a table of
  the same numbers. A series keeps its color on every chart (`--series-N` in
  `src/styles/global.css`); a new color is checked with the others before it is used.
  With no `formatTick` a chart writes its ticks through `formatDefaultTick`
  (`src/format.ts`): d3's own in English, the language's marks otherwise. So plain numbers
  need none. The names of one chart's lines, and of one set of figures, are keys and differ
  from one another in every language: a new one needs a languages test that says so (R718).
  A second chart, `BarChart` (`src/charts/BarChart.tsx`), draws one stacked bar a week and
  promises the same; its callers pass a `formatTick` and a `tickValues` that stay the same
  function from one render to the next. Each off unless asked, it can draw `marks`, short lines
  across a bar, and `faint` bars, and end its axis at `highest`; the caller says in words what a
  mark and a fainter bar mean. The zones' colors, `--zone-low`, `--zone-moderate` and
  `--zone-high`, are one hue from light to dark and are no sport's.
- Statistics' thresholds over time (`src/pages/statistics/ThresholdsSection.tsx`)
  read `GET /athlete/thresholds` and draw the server's values, computing none: not
  which value holds on a day. A threshold's names, sources and written values are
  in `src/pages/settings/thresholdWords.ts`, which Settings reads too (a source that stands
  alone is Statistics' own, `thresholdSourceAloneWords`); so, since
  step 16 of stage 3, are a value's unit as its field says it (`thresholdUnitWords`) and
  the hint under its field (`typingHintNow`), read by the Thresholds section and a marker
  goal's target alike.
- Look at a screen with `pnpm dev:mock`, never against a database that holds real
  training: screenshots and page dumps are output like any other. Everything in
  `frontend/mock` is invented. Look at phone width too: the tests have no layout,
  and every screen so far had a fault only looking at it showed. Settings has
  scenes of the history, `/settings?history=...`, next to those of the rides, and
  the two combine in one address (the list is above `HISTORIES` in
  `frontend/mock/backend.ts`). The tries at
  Garmin's door and the last fetch go by
  `/settings?garmin=waiting|tries|wrong-key|fetched|fetch-stopped|key-ends`, which combines
  with the others (the list is above `GARMIN_SCENES`). A recording that is not drawn goes by
  `?recording=not-fetched|refused|none` on the page of an activity, as in
  `/calendar/activity/<id>?recording=refused` (the list is above `RECORDING_SCENES`).
  The planned work on a recording goes by `/calendar/activity/key-ride`, `key-run`,
  `cut-short` (a repeat not found) and `key-swim` (not measured), and by
  `key-ride?recording=short|flagged` (the same list).
  The climbs of a recording go by `/calendar/activity/long-ride`, a ride's long climb, with
  `?recording=flagged` (the climb flagged), `?recording=flat` (a road with none) or
  `?sports=confirmed` (no power), and by `/calendar/activity/key-run`, a run's (the same list).
  The altitude profile over distance is on those two, and `steady-ride`, `key-ride` and
  `key-swim` have none.
  The route goes by `/calendar/activity/long-ride` and `/calendar/activity/key-run`, after a press
  of "Show the route", with `?route=none|away|apart|no-tiles` (the same list; the scenes are
  `ROUTE_SCENES`).
  The check-in goes by `?check-in=asked|given|badly|hard|aside|none|fuel|fuel-alone` on the
  page of an activity, with any other scene (the list is above `CHECK_IN_SCENES`); what is
  saved or removed is kept by scene while the mock runs.
  The steady work of a ride on the trainer goes by
  `?steady=measured|rose|too-short|not-steady|holes|no-heart-rate|no-power|not-fetched` on its
  page, best at `/calendar/activity/steady-ride`, with any other scene (the list is above
  `STEADY_SCENES`). The series of benchmark rides goes by
  `?benchmark=none|running|moved|changed|no-ftp` on Settings, on Statistics, whose rides follow
  it, and on Planning, where it says whether the ride is offered, as in
  `/planning?plan=triathlon&benchmark=running` (the list is above `BENCHMARK_SCENES`).
  The goal, the availability and the preferences go
  by `/settings?inputs=set|first|earlier|none|triathlon|b-event|marker|season|marker-event`, which combines with
  both (the list is above `INPUTS`): `triathlon` holds an Olympic triathlon in
  force, a custom one set aside and a past run, and `earlier` with `sports=all`
  a split of the bike and the run that is not read, and `b-event` a B event in
  force with 4 lighter days, and `marker` a marker goal for the FTP in force and
  not reached, with a past marker goal for the CSS that reached its target and
  an event set aside under it; the mock takes a marker goal's `POST` and `PUT` as
  the server would, and `season` (best as `/settings?inputs=season#goal`) a B
  event, an A event after it, a later A event and a marker goal for the CSS, all
  in force, with an event set aside on the first A event's day, which cannot be
  taken back while that one is in force, and a past event, the later A event
  saying `not_planned_yet`'s first sentence and, under `sports=all`, the CSS goal
  its second until part 2 of step 17; since then, under `sports=all`, the CSS goal
  is read beside the first A event and says the shorter `test_week_note` (its test
  week not a recovery week); and `marker-event` (best as
  `/settings?inputs=marker-event&sports=all#goal`) an A event about ten weeks
  ahead, an FTP goal before it whose test week is in the last weeks, saying the
  longer note, and a CSS goal after it, saying `not_planned_yet`'s first sentence.
  The mock's `notPlannedYet` follows the server's rule roughly, and a scene's
  `test_week_note` is data, answered only for the goal read beside an A event and
  dropped when its day or block is changed (R221); the mock holds several
  goals in force as the server does, its one refusal an event on a day an event
  in force holds. The methodology goes by
  `/settings?methodology=none|chosen|gone|not-meant`, which combines with all of
  them (the list is above `METHODOLOGY_SCENES`); `not-meant` chooses Long
  distance for a goal it is not meant for, so Settings' Methodology and
  Planning's Generate say the server's warning (best as
  `/settings?methodology=not-meant` and `/planning?methodology=not-meant`).
  The plan goes by `?plan=...` on Planning,
  on Settings and on the Calendar, as in `/planning?plan=marked`, and on a planned
  session's page; the default scene (`planned`) names a later A event on its
  outline, every other none; `?plan=triathlon` is a plan of rides, runs and swims made with
  the athlete's own split, its brief starting from it, `?plan=marked` shows the
  changed event beside the changed thresholds, and
  `?plan=brick` the same plan with a ride then run brick on Saturday and a swim
  then run brick left out, `?plan=brief` the brick scene's week made with a brief
  that sets every field, `?plan=brief-refused` the triathlon scene whose
  week aims at nothing, so Generate with a load above 0 is refused,
  `?plan=brief-typed` its week made from a load typed above the most, with the
  `W-RAMP` warning and no change, `?plan=edited` the triathlon week changed by
  hand with warnings, `?plan=two-weeks` this week under way beside next week,
  `?plan=file-changed` the edited week whose file is no longer installed,
  `?plan=removed` a week after "Remove this week", `?plan=history` a week
  changed four times with an earlier plan, its History showing every state at
  once, `?plan=b-event` and `?plan=c-event` a week of the triathlon scene's sports
  with a B event and its lighter days, or a C event, and no A event,
  `?plan=thresholds` the triathlon scene's week made with thresholds that
  no longer hold, offering "Apply thresholds" until applied, its Made from then
  saying the thresholds applied until the apply is undone, and `?plan=norwegian` the
  triathlon scene's week made with the mock's Norwegian, with a key ride of
  Threshold 8-minute repeats whose work steps stay at or below 160 bpm and a
  key run of Threshold 6-minute run repeats whose ceiling has no beats, and
  `?plan=double` the `norwegian` scene's week with a double threshold day on
  Tuesday (the 8-minute repeats at 06:30, a swim at 18:30) and Thursday's left
  out, under which Settings offers the double days with Tuesday and Thursday
  stored and Norwegian chosen when the address names no methodology;
  it keeps the `norwegian` week's key run on the Wednesday, which the engine would
  not plan (R149), and `?plan=long-distance` the triathlon scene's sports in the
  peak's first week of a plan towards a half on the mock's Long distance
  (half race-pace ride Tuesday, run Wednesday, swim Thursday, the half's long key
  ride Saturday), Made from saying the half distance, its brief offering the
  half's five key templates alone, the two long ones marked, and Settings
  choosing that file with no warning when the address names no methodology, and
  `?plan=focus` a plan of the triathlon scene's sports that
  read a marker goal for the FTP, its outline naming the goal and its base's focus
  on the bike and its week a focus week of a key ride and a key run, and
  `?plan=test-week` the same goal in its test week, its one key session the FTP
  test on Sunday, whose page says what to do after it; under either Settings'
  goal is the `marker` inputs scene's, whose goal is the `focus` scene's and not
  the test week's, a known small fault, and `?plan=test-last-weeks` the
  `test-week` scene's goal read beside an A event of the plan's own, its test week
  a taper week that holds no test and says the server's `TEST_IN_LAST_WEEKS`, its
  outline saying the event's line and then the goal's, under which Settings'
  goals are the `marker-event` inputs scene's, whose days are not the plan scene's,
  and `?plan=benchmark` the triathlon scene's plan with a benchmark ride the athlete added by hand
  on Saturday, locked, on the `moved` series, and `?plan=benchmark-planned` a recovery week with
  the benchmark ride the engine planned on Sunday, and `?plan=benchmark-left-out` one that says it
  had no room for it, both on the `running` series
  (the list is above `PLAN_SCENES`); its Generate refuses any week but its scene's next, with the
  sentence of `NOT_THE_WEEK`. Every generated week of the scenes can be edited,
  and an apply is kept per scene while the mock runs. "Make again" is offered on a
  week changed since it was generated or last made again: at first under
  `edited`, `removed`, `history` and `thresholds`, never under `file-changed`. Publishing goes by
  `?publish=off|replaced|other-length|outside` on Planning, which combines with the plan scenes, and on the page of a planned
  session's own address, as in `/calendar/planned/<id>?publish=other-length` (the
  list is above `PUBLISH_SCENES`); a session that cannot be sent is the one of
  `?plan=marked`. What a publish sent is kept per scene while the mock runs.
  `outside` (best as `/planning?plan=triathlon&publish=outside`, and so on the
  Calendar and a session's page) has three sessions sent and found edited outside,
  one changed in its start and text, one missing, one changed in its title and
  acknowledged; an answer is kept per scene, and an overwrite is sent at the next
  Publish, which drops its mark. The
  coach is connected on the mock, with invented names, and `?coach=off` in the
  address makes it not connected; a word of a message chooses how its turn goes
  (`refuse`, `ceiling`, `cut`, `busy`, `limit`, `numbers`, `long`, and the drafts
  of a week's brief `draft`, `replace`, `refused` and `older`; the list above
  `COACH_SAYS` in `frontend/mock/backend.ts`), so the panel is looked at without a
  provider. These words are English in every language, but for Planning's own message
  (`mock/draftIt.ts`). The mock reads `mock/words.json` when it starts: start it again
  after an export. Look at the panel at both widths: it is a column from 80rem and a
  sheet below.
- The Calendar (`src/pages/calendar`) shows a month on a wide screen and one week
  on a phone. Which one is asked in code (`useWide`), because the two are different
  requests, and the stylesheet uses the same width. A test is on a wide screen
  unless it calls `onAPhone()` (`src/test/viewport.ts`), and sets the day with
  `itIs()` (`src/test/clock.ts`) when the address names none. The address names a
  day, never a month or a week, so it is right at both widths. The page of an
  activity (`/calendar/activity/{id}`) leads back to its day for the same reason,
  and so does the page of a planned session (`/calendar/planned/{id}`).
- The phone's week (`WeekList.tsx`, spec 4.1) opens on today: readiness, the rule the
  week breaks, the Today block, the seven days, the week's totals last. Today's cards
  are in the block only, its entry in the list says "Shown above."; a week without
  today has no block. Whether a day is past, today or to come is the server's `when`
  on each day, so the screen compares no dates, and only a day that is over says "No
  activity". A test finds what a day holds with `shown()` and its entry in the list
  with `listed()` (`src/test/read.ts`).
