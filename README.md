# my-friend-is-a-coach

Tool to help nerd Athletes get faster.

A training engine for triathletes and single-sport endurance athletes. It reads your
data from Intervals.icu, estimates current fitness in each sport, and plans the next
week of workouts under a methodology you choose. The full specification is in
[docs/SPEC.md](docs/SPEC.md).

**Status:** stage 1 (data) is built and deployed, and waits for its last checks on
the deployed data; stage 2 (the first methodology, bike only) is built. The
Calendar shows completed activities, Statistics shows thresholds over time (since
step 5 of stage 3), fitness, fatigue and form, the power curve and a data check
against Intervals.icu, and Settings holds the sync, the
history import, the thresholds, the goal, the availability, the preferences and the
methodology, the last built in step 8 of stage 2. Step 9 built the outline of a plan
and the checks every plan must pass, and step 10 the week: key sessions and easy
rides placed in your windows, with their targets and planned loads. Step 11 stores
the plan: **Planning** generates the coming week and shows it with its outline, and
Settings lists what is still missing before a week can be generated. Since step 12
the Calendar shows the weeks generated next to what was done, and each planned
session has a page with its steps and the workout text that would be sent. Since
step 13, **Publish** on Planning sends the planned sessions of the next 14 days to
your Intervals.icu calendar, and Settings ends with the setup that carries them on
to Zwift, the watch and Google Calendar. Since step 14, a scheduled workflow also
publishes once a day what Publish would. The athlete accepted stage 2 on
2026-12-05; spec 14.5 records what was seen of the sessions sent, and spec 17
lists what stays open. Stage 3 (full triathlon) has begun: since its step 1,
Settings also holds your profile, the sports you practice and your time zone, and
since its step 2 the run's threshold pace, LTHR and maximum heart rate and the
swim's CSS, for the sports you practice. Since its step 3 runs and swims have a load
of our own from pace, and since its step 4 every activity can have a load of our own
from heart rate, with the swim's LTHR and maximum heart rate on Settings and a
heart-rate weighting in your profile. Since its step 5 **Statistics** opens on your
thresholds over time: one at a time, each value you confirmed from the first to
today, with a table of them. Step C1 of the coach built its engine: a model that
reads your data through tools and explains it. Since step C2 it has a screen: the
header's **Coach** opens its panel on every screen, and Settings has a Coach
section. Since step C3 it drafts a week's brief, and since step C4 it writes a
week's sessions for you to use (see "The coach" below).

## Run it locally

You need Docker with Compose.

1. Create your environment file. It is git-ignored; never commit it.

   ```bash
   cp .env.example .env
   ```

2. Fill in the two secrets in `.env`.

   `SESSION_SECRET`, the key that signs the session cookie:

   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(48))"
   ```

   `PASSWORD_HASH`, the hash of your login password. This asks for a password of at
   least 12 characters and prints the whole line to paste. Keep its single quotes: the
   hash contains `$` characters.

   ```bash
   docker compose run --rm --no-deps backend python -m app.auth.cli
   ```

3. Start everything.

   ```bash
   docker compose up
   ```

4. Open <http://localhost:5173> and log in with your password.

| Service  | Address                 | Notes                                              |
| -------- | ----------------------- | -------------------------------------------------- |
| Frontend | <http://localhost:5173> | Vite dev server; forwards `/api` to the backend    |
| Backend  | <http://localhost:8000> | Reloads on change; `/health`, `/api/docs`          |
| Database | `localhost:5433`        | PostgreSQL 18; user, password and database `coach` |

The backend container applies database migrations each time it starts.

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

### Looking at the screens without real data

```bash
cd frontend
pnpm dev:mock
```

This serves the frontend on <http://localhost:5174> with no backend behind it. A
stand-in answers with a year of invented training, so a screen can be looked at, at
phone width too, without a database, a login or anybody's real numbers. Use it for
screenshots and for anything shown to someone else.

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
Five invented methodologies are installed. Without a scene, none is chosen.

| Scene          | What it shows                                                       |
| -------------- | ------------------------------------------------------------------- |
| (none), `none` | Nothing chosen yet                                                  |
| `chosen`       | Made-up polarized chosen, and what it holds under it                |
| `gone`         | A methodology chosen before that is no longer installed             |
| `not-meant`    | Made-up long distance chosen for a goal it is not meant for         |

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

Each scene keeps its plan until the stand-in restarts.

The **Calendar** reads the same scenes for what is planned on it, as in
<http://localhost:5174/calendar?plan=marked>; under `ready` nothing is generated.
Every planned session that it or Planning shows has a page. The Over-unders of the
`marked` scene's own week has targets of two kinds, and so no workout text.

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

## Intervals.icu

The application reads training data through the Intervals.icu API. Generate a
personal API key in Intervals.icu under Settings, then Developer Settings, and put it
in `.env` as `INTERVALS_API_KEY`. Then check the connection from `backend/`:

```bash
uv run python -m app.ingestion.check
```

It calls each endpoint the application uses and reports what came back as counts and
names of things. It prints no names and no measurements.

To bring in what is new, log in, open **Settings** and press **Sync now**. A sync asks
Intervals.icu about every day since two weeks before the last sync: the last 14 days
when you sync often, more after a pause. The card there shows how the last sync
went, from which day it asked and what is still waiting.
A sync also fetches the streams (power, heart rate and so on, sample by sample) of
the activities it brings in and works out their numbers; when more is waiting than
one batch gets through, the button keeps going until nothing is. Running a sync
again on the same data changes nothing.

Behind the button are `POST /api/v1/sync/run`, `POST /api/v1/sync/streams` and
`GET /api/v1/sync/status`, which the page at `/api/docs` can also send for you.

### History

The history backfill brings in the last 24 months, or as many as you ask for:
activities, wellness days, and then the streams of every activity. It is safe to run
again, and running it again picks up history that reached Intervals.icu later.

**On a development database**, with Compose running:

```bash
docker compose exec backend python -m app.ingestion.backfill
```

It says which database it works on, then reports counts only, never a name or a
measurement: among them how many activities had their load written, between our
numbers and the daily series. Add `--months 6` for a shorter period.

If stored activities are missing from Intervals.icu, the command stops before it
changes anything and prints, for example, `Backfill stopped: 3 of 269 stored
activities are missing from the reply. Nothing was changed. If they really are gone,
run it again with --accept-deletions 3.` Run it again with that option if they
really were deleted there: it then marks up to that many as deleted, and stops
again if more are missing. `--accept-deletions N` replaced `--confirm-deletions`.

**On the deployed service**, log in, open **Settings** and press **Import history**,
under Sync now. It asks Intervals.icu about the last 24 months, says what came in,
and then fetches the streams and works out the numbers of what waits, a batch at a
time, saying how much is left. You can leave the page meanwhile: what is fetched
stays, and every sync carries on with what waits. Only one of Sync now and Import
history runs at a time. Before anything has come in, Settings says to start here.

Behind the button are two calls, which `/api/docs` can also send:

1. `POST /api/v1/sync/backfill` brings in activities and wellness, brings every
   activity's load and the daily series up to date, and answers with what it did
   and `streams_pending`. Add `?months=` for a period other than 24 months.
2. `POST /api/v1/sync/streams` fetches one batch of streams, at most 50 activities or
   about 20 seconds, then computes our own numbers (normalized power, power curve)
   for the activities that have streams, and then every activity's load and the
   daily series. It answers with `pending` and `model.pending`. Repeat it until
   both are 0, or until a batch moves nothing.

Every activity is stored on its own, so a batch that fails loses nothing fetched
before it. `GET /api/v1/sync/status` shows how many activities still wait for streams
and for their numbers.

An import marks nothing as deleted that you did not accept. If any stored activity of
the period is missing from Intervals.icu, it changes nothing and answers 409 with the
code `deletions` and what it found: how many are missing of how many, the period,
and the days of the first and the last one missing. On Settings this is a question,
with those days as links to the Calendar. Accept sends the import again with
`?confirm_deletions=<count>`, the count that was on the screen; with more missing by
then, it asks again. Leave sends nothing, and the next import asks again. A record
that comes back empty, such as a Strava stub, does not count as missing: the stored
activity is left as it is.

A sync that comes after a pause asks about more than 14 days, and is held to a guard
of its own: if it would mark more than 10 activities and more than a quarter of those
stored for its period as deleted, it changes nothing. It has nobody to ask, so every
sync is refused until the reply is whole again or an import accepts the deletions.
Settings shows the refusal with its period and days, and leads to Import history.

### Duplicates

The same workout can arrive twice: a trainer ride recorded by Zwift and by the watch,
for one. Both are stored, and one is set aside so that it is not counted twice. This
happens at the end of every sync and every backfill. `duplicates` in the replies and in
`GET /api/v1/sync/status` says how many activities are set aside.

The rules can be overruled. On the Calendar both recordings are shown, the one set
aside marked as not counted. Its page offers to count it instead, or to say that it
is no copy of anything, and either can be taken back. A choice holds through every
later sync. Two recordings the rules did not link cannot be joined by hand: delete
the extra one at Intervals.icu, and the next sync stops counting it.

### What a recording cannot be trusted on

A device can record what did not happen. After a sync, three checks run on the
streams of every activity (spec 7.4) and flag the stretches they do not trust:

- power above 2,000 W, on power that was measured;
- no heart rate, or one under 30, for ten seconds or more between the first reading
  and the last;
- a jump in time across which the distance went on, which is a hole in the
  recording and not a pause.

A flagged activity carries a mark on the **Calendar**, and its page lists each
stretch, from when to when. A power spike is left out of the ride's power curve,
where it counts as no power. A heart-rate dropout and a gap are only marked. The
load from heart rate has its own rule: a sample with no heart rate, or one under 30,
counts nothing there, flagged or not.

### Our numbers against Intervals.icu's

After a sync or a stream batch, the application computes its own normalized power
and power curve for every ride with trainer power, then each ride's load from its
normalized power, its moving time and the FTP of its day, each run's and swim's from
its moving time, its distance and the threshold pace or CSS of its day, a load from
heart rate for every other activity, and from the loads its daily fitness, fatigue
and form. To see how they compare with what Intervals.icu
computed for the same rides and the same days, on a development database:

```bash
docker compose exec backend python -m app.athlete.check
```

It reports counts only: how many rides and how many days agree within the tolerances
of spec 8.8, never a watt or a load. It makes one read-only call to Intervals.icu and
writes nothing. A ride with a flagged power spike is set aside in the comparison of
the power curve, where the two sides differ on purpose, and the command says how
many are.

The loads you see elsewhere use your own FTP where one holds, and would differ from
Intervals.icu's wherever the two FTPs do. So the comparison works each ride's load
out again with the FTP Intervals.icu used, and builds the fitness and fatigue it
compares from those loads: what it tests is the formulas, not your FTP. It also
says how many of the rides compared have a load worked out with another FTP than
Intervals.icu's, and judges nothing by that count.

Runs and swims are compared with Intervals.icu's load from pace, ours worked out with
the threshold pace Intervals.icu recorded on each, and counted apart: the command
reports how many agree and judges nothing by it. Intervals.icu's training load for a
run or a swim comes from heart rate, a different formula, so it is not what is
compared.

Every activity with a load from heart rate at Intervals.icu is compared with ours,
worked out with the LTHR, maximum and resting heart rate Intervals.icu recorded on
it and your heart-rate weighting, counted apart for rides with power, outdoor rides,
runs, swims and other activities, and judged against nothing. The command also says
how many have a load of ours on other heart rates of yours. Until you choose a
weighting it compares none, and it never prints which weighting you chose. In the
daily fitness and fatigue the check builds, outdoor rides and other activities bring
that load of ours.

An activity without a load of our own brings Intervals.icu's into the daily series.
So does a run or a swim whose load of ours is not worked out with your own threshold
pace or CSS: it counts only from the first day of yours on (spec 8.5). So does an
activity whose load from heart rate is not worked out with your own LTHR and maximum
heart rate. The command says how many activities bring ours.

The **Statistics** screen shows the same comparison, on whatever database the
application runs on, the deployed one included: how many days and rides agree, how
far apart the two sides are, and the days, rides, runs, swims and loads from heart
rate outside a tolerance. Unlike the
command it shows the numbers themselves, because it shows them only to you, behind
the login. Its part on the power curve asks Intervals.icu when you open the screen,
so it needs `INTERVALS_API_KEY` and says so when Intervals.icu cannot be reached.

### Profile

The second section of **Settings**, under the connection, is your profile. Tick the
sports you practice, any of bike, run and swim, at least one, and press Save; the
bike alone is ticked until you change it. Plans still train the bike alone: run and
swim sessions come later in stage 3, with the triathlon weeks, and the section says
so. Your time zone is shown and not set here: it comes from Intervals.icu at each
sync, so change it there. The **heart-rate weighting** is the constant of the load
from heart rate: choose one of the two published ones, 1.67 or 1.92, or none, which
is where it starts. No load from heart rate of ours is worked out until one is
chosen, and saving works every load out again before the screen says "Saved.". Units are metric. Before anything has come in there is no
athlete, and the section says to import the history first.

### Thresholds

The **Settings** screen keeps your thresholds, a group per sport: the bike's FTP,
LTHR and maximum heart rate, always; the run's threshold pace, LTHR and maximum
heart rate, once Run is ticked under Profile; the swim's CSS, LTHR and maximum heart
rate, once Swim is. A sport
you untick keeps its values, and they show again when you tick it. A value holds
only once you confirm it there, from today or from an earlier day you name, and
what held before stays on record. You can type a value, or look up what
Intervals.icu holds and confirm that; nothing is taken over from Intervals.icu by
itself. The FTP is the trainer's, because power is only prescribed there: where
Intervals.icu keeps an indoor FTP apart, that is the one it is asked for.

A pace is typed as minutes and seconds, `4:05` for a threshold pace per kilometre
and `1:40` for a CSS per 100 m, which may end in a half second, `1:40.5`; the
server reads it, and says how it is written when it cannot. Units are metric. The
CSS's form can also work it out from an all-out 400 m and 200 m timed on the same
day: **Work out the CSS** puts the answer into the form, where you confirm it like
any value, and the times are not kept. The run's LTHR and maximum heart rate are
its own, apart from the bike's, and so are the swim's. There is no estimate of ours
for them. The threshold pace is what a run's load of our own is worked out
with, and the CSS a swim's, as the FTP is for a ride (below); their sessions come
later in stage 3.

Under the thresholds, **What your rides show** gives the application's own estimate
of the FTP: 95% of the best 20 minutes of the last 90 days, with the ride it comes
from. A second reading checks it, the critical power of the best efforts from 3 to
15 minutes. Nothing about it is stored: it is worked out each time the screen asks,
from the rides that are in.

- An estimate is proposed only when it is more than 2% above the FTP that holds,
  and the second reading is not more than 3% below it. An estimate below the FTP is
  shown and never proposed: a best effort shows what you rode, not what you could
  have.
- With no FTP confirmed yet, the estimate is offered as a first one: your rides
  show at least that much.
- **Use this** puts the estimate into the FTP's form, where it is confirmed like
  any other value, in every case, below the FTP too. The server checks that it is
  still the estimate at that moment.

The FTP is what a ride's load of our own is worked out with: the one that holds on
the ride's day, and the one Intervals.icu recorded on the ride for the days before
your first (spec 8.5). Confirming an FTP works out again the load of every ride from
its first day on, and then the daily fitness, fatigue and form, before the screen
says "Confirmed."; it then says how many rides had their load worked out again, and
the Calendar and Statistics show the new numbers. A threshold pace or a CSS does the
same for runs or swims. A run's or a swim's load of our own counts only from the
first day of your own threshold pace or CSS on: before it, Intervals.icu's own load
counts, and the activity's page shows ours as not counted. A week generated on
Planning reads the FTP and the LTHR that hold on its Monday; a week already
generated keeps the ones it was made with, and Planning says so.

A load from heart rate reads the LTHR and maximum heart rate of its sport: the
bike's for a ride without measured power and for any other activity, the run's for
a run, the swim's for a swim, with the resting heart rate of that day's wellness
record and your heart-rate weighting. It is the load of our own for an activity with
no load from power, and no load from pace on your own threshold. It counts only once
both of your heart rates hold on the activity's day; before, Intervals.icu's load
counts, and the activity's page shows ours as not counted. Confirming any LTHR or
maximum heart rate works the loads out again, as an FTP does, and says how many
changed.

When you confirm an FTP, set the same value in Zwift and in Intervals.icu: the
application changes neither.

**Keep `DATABASE_URL` in `.env` on the local database.** Commands run on your machine
(`uv run alembic ...`, scripts) use whatever database that line names. The production
connection string belongs only in the host's settings. As a safeguard, the
application refuses a database on another machine unless `ALLOW_REMOTE_DATABASE=true`
is set, which only the production image does.

### Goal, availability, preferences and methodology

The **Settings** screen also holds what plans are made from, and each of its sections
says that the plan generated on **Planning** reads it.

- **Goal.** One cycling event at a time, with its day, a distance, a duration or
  both, and a priority, A, B or C. Without one, the plan follows a base. An event
  can be changed, or set aside, and taken back while its day is still to come and
  no other is in force. Nothing is deleted.
- **Availability.** Windows of time on each day of the week, on your own clock,
  each for any sport or for the sports you tick; at most one or two sessions a day
  and, if you want, a most of hours in a week. Under the week, a single day from
  today to 365 days ahead can have other windows, or none.
- **Preferences.** The day of the long ride, a rest day, which the plan keeps when
  the week allows, and whether easy rides go on the trainer or outdoors. If you run
  (ticked under Profile), also the day of the long run, which cannot be the rest
  day, the long ride's day or the day after it; plans train the bike alone for now,
  so nothing plans by it yet.
- **Methodology.** One of the methodologies installed, chosen by name. Under the one
  chosen, what it holds opens on request: the shares of the week, the sessions, the
  progression, the rules, the phases with the length of a build or a peak, and the
  published sources behind the numbers. One ships so far, Polarized 80/20, for the
  bike only. Its numbers are proposed from those sources, and the athlete reviewed
  and accepted them on 2026-12-02. The length of its build, 7 weeks, was added on
  2026-12-03, and the athlete reviewed and accepted it, and that the file has no
  peak, the same day (spec 9.3, R9). A methodology chosen and since removed counts
  as none chosen, and the screen says so.

The server checks what you type and says what cannot be, and the form keeps it.
Write decimals with a point, like 120.5.

### Planning

**Planning** generates a week of bike training from what Settings holds. Above the
sections of Settings, and on Planning where the button would be, a list says what
is still missing before a week can be generated, each item leading to where it is
put right: a sync of today or yesterday, an FTP, an LTHR when a session needs one,
a window that allows the bike, and a methodology. A goal is not needed: without an
event the plan is eight weeks of base.

- **Generate** makes the week from the coming Monday, or this week on a Monday when
  it is not planned yet, with its outline to your event or eight weeks of base.
  Every key session is at its first level for now.
- The screen shows that week day by day, with each session's time, length, load
  and why it is there; the outline as a table; and what the plan was made from. A
  week above its target says so. A session's title leads to its page.
- **Generate again** asks first, and replaces the week only while it has not
  begun. The week it replaces stays on record, and so does every earlier plan.
  Generating the same week again with nothing changed writes nothing, unless you
  changed the week by hand: then it is made anew, and the question says that your
  changes are dropped.
- Since stage 3, Planning shows this week and next week and lets you change their
  sessions by hand, each change previewed with what it does to the week before it
  is applied. Under each week, **History** lists the changes made to it, newest
  first: **Undo** takes back the newest and **Revert** an older one, each
  previewed and applied like any change; a change that reaches a day that has
  passed cannot be taken back.
- **Make again** makes a generated week again around what you keep: the days gone
  by, the locked sessions, the skipped ones and a brick with a locked leg stay as
  they are, and the rest is planned anew with the brief the week was made with. It
  is a change like any other, previewed, in the History and undoable, and it works
  on a week under way. Generate again still refuses a week that holds a locked
  session, and says to make it again or unlock it.
- **Apply thresholds** stands in the notice of a week made with thresholds that no
  longer hold: it sets every session of the week from today on, locked ones
  included, on the thresholds in force, as one change, previewed with the
  thresholds before and after, and undoable.
- When no week can be built, Generate stores nothing and says why in one sentence.

The **Calendar** shows each week generated, as its newest plan has it: every
planned session on its day, before what was done, and the week's planned sessions,
time and load beside the done ones, with its planned time in the three zones
against the methodology's aim, or alone when the methodology file has changed or is
gone since the plan was made. A week never generated shows nothing planned, and
nothing pairs a planned session with an activity yet. A planned session's page,
`/calendar/planned/<id>`, shows its steps with their targets in watts or beats per
minute and the workout text that would be sent, marked "Not published", or
"Published on" and when it was last sent once Publish has sent it (below).

### Publishing

**Publish**, on Planning under the week, sends the planned sessions to your
Intervals.icu calendar as workouts (spec 14.2). Intervals.icu then passes them on
to Zwift, the watch and Google Calendar, once the setup listed at the end of
Settings, under **Destinations**, is done: connect Garmin Connect and Zwift to
Intervals.icu directly, turn on its "Upload planned workouts", subscribe Google
Calendar to its export address, and keep the FTP the same in Zwift, Intervals.icu
and here.

- **What it sends:** the sessions of each generated week, as the newest plan of
  that week has them, from today to 13 days ahead. Sessions on days gone by, and
  those further ahead, are not sent. Each is a ride, indoor on the trainer, named
  after the session, with its workout text, its day and start time, and the
  session's id as its `external_id`.
- **Before you press it,** the block says how many sessions it would send, send
  again because they changed, and leave as already sent, and how many events it
  would remove. A session whose steps have targets of two kinds cannot be sent,
  and the block says so. Publish is there only when writes are on and something is
  to be sent or removed.
- **Twice is safe:** what was sent and has not changed is not sent again, and two
  publishes never run at once.
- **Replacing a week:** the events of a published week that is generated again
  are removed from Intervals.icu at the next Publish, whatever their days, and
  those of its new sessions that are in the next 14 days are sent. Generate itself
  sends nothing; its question says that if the week was published, its events are
  removed from Intervals.icu at the next Publish.
- **Changes made in Intervals.icu** are not looked at: an event you change or
  delete there stays as it is.
- **Once a day by itself:** Publish is not the only way a write is sent. The
  scheduled publish (below) does what Publish would at 09:27 UTC each day, where
  writes are on and something is to be sent or removed.

Only the production service may write. A development machine never sends a write:
the client refuses every request that is not a read, before sending it, unless
`ALLOW_INTERVALS_WRITES` is `true`, and only `render.yaml` sets it, for the Render
service. A service that already exists takes it from there: the production
service did, with nothing typed by hand, as seen on 2026-12-05 (spec 5.6). If one
does not, see the deploy steps below. Nothing else in the repository may name it,
and a test says so. Do not
set it on your machine; there, Publish says that publishing is turned off on this
service.

**The probe.** Before the publisher was built, the probe,
`backend/app/publishing/probe.py`, found out whether Intervals.icu matches and
deletes events written with a personal API key (spec 14.2, R2), by writing two
made-up test events on one day 60 to 90 days ahead and deleting them again. Its
preview was run once, on 2026-12-02, and its one run that writes on 2026-12-04:
events written with the personal key are matched and deleted by `external_id`, and
the day was left as empty as it was found (spec 14.2, "How it is tried", point 4).
It writes on the athlete's own calendar, so
it writes only when it is given `--send`, and `--send` is used only after the
athlete has read the preview and said yes for that run. A new run needs a new yes.
No test, check or script sends a write to Intervals.icu: the tests run the probe
against a stand-in calendar. The script of the scheduled workflows sends nothing
to Intervals.icu itself either: the production service it calls publishes, as
Publish does, and the script's tests run with writes off.

The preview, from `backend/`, makes real reads of Intervals.icu and writes nothing;
its client cannot write:

```bash
uv run python -m app.publishing.probe
```

It needs `INTERVALS_API_KEY`, from the environment or from a file named with
`--env-file PATH`; the environment wins. No `.env` is read unless it is named, only
that key is taken from it, and no database is touched. The preview prints:

- the athlete's time zone and today's date there;
- how many events lie between 90 days back and 30 ahead, per category, and which
  field names they carry: they are read whole to see that real events can be read;
- how many days of the window, 60 to 90 days ahead, hold an event, and the day it
  chose, the first in the window that holds none;
- every request a run on that day would send, in order and with its body, the
  steps a run may leave out, the requests of the cleanup, and the command for that
  run.

When it cannot read what it needs, or no day of the window is free, it says so and
offers no run. Whatever the mode, the probe prints counts, in all and per category
under the API's own category names, field names, days, the time zone, yes or no,
its own made-up events and ids, and what went wrong: the client's error sentence
(method, path, HTTP status) with an event's id masked, a sentence of its own, or
only the kind of an unexpected error. It prints no name, text, id or time of the
athlete's, so its output can be shown to someone else.

| Command, after `uv run python -m app.publishing.probe` | What it does                                                                    |
| ------------------------------------------------------ | ------------------------------------------------------------------------------- |
| (nothing)                                              | The preview. Reads only                                                         |
| `--clean --day YYYY-MM-DD`                             | Counts what of the probe's is on that day, from any run. Reads only             |
| `--send --day YYYY-MM-DD`                              | A run. Writes: only after the athlete's yes for that run                        |
| `--clean --send --day YYYY-MM-DD`                      | Deletes what of the probe's is on that day. Writes: only after a yes for it too |

`--attempt N`, from 1 to 99, gives the preview and a run another set of the probe's
own ids for the same day; it is 1 when left out. It does not go with `--clean`,
which looks for every attempt.

A run writes only on a day of the window that a read finds empty, and otherwise
writes nothing. It takes at most ten steps of one write each, reads the day after
each, and gives yes, no or not tried for each question. A run has begun once its
day was read and found empty; from then on its cleanup runs after the last step,
after a failed step and after Ctrl-C. A run refused or stopped before that wrote
nothing and has no cleanup. The cleanup deletes by id only what the probe
knows as its own: an event whose id an answer of the run gave for one of its events,
one whose `external_id` or `uid` the probe makes for that day, or a workout whose
name begins with `TEST my-friend-is-a-coach probe`. An event an answer gave that no
read of the day showed is deleted by id all the same, and the run says that this
cannot be confirmed from the day. Nothing else is changed or deleted.

Its exit status says how it ended:

- **0**: the preview chose a day; a run took or left out each step and left nothing
  of the probe's on the day; or `--clean` found nothing of the probe's on the day,
  or deleted all of it.
- **1**: nothing was written, or what a run wrote is gone. There was no key or no
  readable `--env-file`; the preview chose no day; the run refused, or was stopped,
  before its first write; or a step failed or Ctrl-C stopped the run, and the
  cleanup left nothing of the probe's on the day.
- **2**: the command line was mistyped, or holds options that do not go together.
  Nothing was asked.
- **3**: something of the probe's is, or may be, on the calendar, and the last lines
  say which day and what to do. The cleanup could not delete everything; the day
  could not be read at the end, or Ctrl-C stopped the cleanup; an event an answer
  gave never showed in a read of the day; a run found an earlier run's events on
  its day, and wrote nothing; or `--clean` could not read the day or, without
  `--send`, found events of the probe's.

## The coach

Since step C1 of the coach (spec 15) the application has a coach's engine: a model
that reads your data through tools of ours and explains it. It changes nothing itself, and
it is asked to work out no number: it reads the numbers the application shows, and
since step C4 it may choose a session's structure while every number derived from it
is the application's. A number in its
reply that nothing it was shown supports is marked with a warning.

Since step C2 it has a screen (spec 4.6). **Coach**, in the header of every screen,
opens a panel: a column beside the screen on a wide window, a sheet from the bottom
on a narrower one. It stays open with its conversation from one screen to the next.
You write a message, the reply comes in as it is written, with what the coach read,
and Stop ends a turn. Conversations are kept until you delete them. The coach is not
told which screen is open. The **Coach** section of Settings says whether the coach
is connected, the provider and the model, the turns of the day, and what talking to
it sends. When the chosen methodology has coach notes, prose written from its
sources and accepted by the athlete (spec 9.2), the coach is sent them with its
instructions.

Since step C3 it can draft a week's brief when you ask it to (spec 15). It reads what
the brief of the week Generate makes now may set, chooses the parts it has a reason
for, and the engine builds the week from them and checks it, storing nothing. Under
its reply a card shows the brief, what it did not set, its reason and the week it
makes, every number the engine's. **Generate this week** on the card generates that
week, asking first, as Planning does, when the week is already planned; the server
reads the brief from the stored draft, and Planning then says "Set by the coach in
this week’s brief". The coach never generates a week itself. On Planning, **Ask the
coach to draft it** opens the panel with a request in the message box, unsent.

Since step C4 it can write the week's sessions itself when you ask (spec 10.2, 15).
It chooses the sessions, their days and times, sports, steps and intensities as
shares of your thresholds, with a title and a purpose for each, for the week
Generate makes now: a whole week, or a change of some of its sessions. The engine
turns them into watts, paces and beats, works out every load and total, and checks
the week, storing nothing. Only what cannot exist is refused; every rule the week
breaks is a warning, listed on the card. The card shows the coach's reason, the
sessions it takes away, the week it makes with each written session's purpose and
steps, and the rules it breaks. **Use this week** writes it into the week as one
change, which the History calls "Used the coach's sessions" and which Undo takes
back; it is refused if the week changed since the draft. A session the coach wrote
says "Written by the coach"; to change its length or level, ask the coach.

**Turning it on.** The coach is off until two settings are set:

- `COACH_PROVIDER=anthropic`, the only provider so far.
- `ANTHROPIC_API_KEY`, a key from Anthropic's console.
  It is a secret like the others: it goes in `.env`, never in the repository.

Locally both go in `.env` (`.env.example` lists them empty). On Render, type them
into the service's Environment page: `render.yaml` does not list them, so a Blueprint
does not ask for them.

**What it costs.** The infrastructure stays free; the model's API is the one paid
thing, paid by the token from the athlete's own Anthropic credits (spec 1.4). Nothing
is spent unless you send the coach a message. The application bounds each day and
each turn, with these settings (`.env.example` has them with their defaults):

| Variable                  | Meaning                                                                                   |
| ------------------------- | ----------------------------------------------------------------------------------------- |
| `COACH_MODEL`             | The model asked. Default `claude-fable-5-2`                                               |
| `COACH_EFFORT`            | `low`, `medium`, `high`, `xhigh` or `max`. Default `high`                                 |
| `COACH_FALLBACKS`         | Let Anthropic answer with another model when it must. Default `true`                      |
| `COACH_TURNS_PER_DAY`     | Messages to the coach a day, 1 to 1000. Default 50                                        |
| `COACH_TOOL_ROUNDS`       | Rounds of tools in one turn, 1 to 20. Default 12                                          |
| `COACH_TURN_SECONDS`      | How long the coach may work on one message before it stops, 10 to 600 seconds. Default 90 |
| `COACH_MAX_OUTPUT_TOKENS` | Longest answer, 1000 to 64000 tokens. Default 32000                                       |

A conversation is kept with the model that started it: after `COACH_MODEL` changes,
an older one can be read but not continued. For a hard limit on what is spent, set a
spend limit on the key in Anthropic's console as well.

The default model, Claude Fable 5.2, costs twice as much per token as Opus 5.5, and
high effort thinks more than medium. It needs the Anthropic organization's data
retention of 30 days: under zero data retention every turn fails, and setting
`COACH_MODEL=claude-opus-5-5` brings the coach back. The default applies only where
`COACH_MODEL` and `COACH_EFFORT` are not set: a value typed on Render's Environment
page wins over it.

**What leaves the application.** Each turn sends Anthropic your message, the
conversation so far, the coach's instructions with the coach notes of the methodology
you chose (public text of this repository, nothing about you), and what the coach's
tools read: where you stand (thresholds,
fitness, fatigue and form, the methodology, your next event), your weeks, planned
sessions, plan with the brief of its generated week, who filled it and the reason
given, activities with their names and devices, training load, the methodology's
file with its templates' steps, what a week's brief may set, and the coach's drafts
with the week each builds, the sessions it wrote included.
Never sent: activity streams, GPS positions, your name, Intervals.icu's ids, your
password or your Intervals.icu API key. Sleep, HRV, resting heart rate and the
heart-rate weighting are not read at all. `GET /api/v1/coach` says the same, tool by
tool, and the Coach section of Settings shows it.

**Checking the connection.** Three made-up questions through the configured provider
(spec 15.5). It is a real call and spends a little of the credits, so run it only
when you mean to:

```bash
docker compose exec backend python -m app.chat.check
```

The first question has short instructions and a made-up tool that always gives 42;
it prints, for each call, the model that answered, the stop reason, the token
counts, the pieces of text and whether the tool call arrived, then whether the
answer holds 42. The second, asked only when the first held, sends the coach's real
instructions, with the coach notes of the first installed methodology that has them,
a small puzzle about invented riders to make the model think, and a made-up week
tool. Besides the same, it prints the instructions' words, each call's first event,
longest silence and wall time, the thinking blocks of the first answer, whether an
answer with thinking was accepted when sent back, and whether the answer holds the
puzzle's answer and the tool's fact. The third, asked only when the second held,
sends the same instructions and the real tools and asks for a draft of a week's
brief; the command answers `get_brief_options` and `propose_brief` itself with an
invented week and runs nothing. The draft's answer is always the same invented
week, whatever the model asked: it does not echo the model's arguments, so read the
run for whether the arguments were valid, not for the week. Besides each call's
figures, it prints the calls made, the drafts, whether the options were read before
the first draft, whether the first and the last draft's arguments were valid, which
parts the last draft set, whether its reason holds a number and how many characters
it has, and whether a tool was called twice in one answer. It prints no key, no
header, no text of the model and no value of a draft. It exits 0 when all three
questions held, 2 when the coach is not connected, and 1 otherwise.

**Looking at the panel without a provider.** The mock (`pnpm dev:mock`, above) plays
the coach with invented conversations and a scripted stream, connected by default;
<http://localhost:5174/calendar?coach=off> shows it not connected. A word in a
message chooses how its turn goes:

| Word      | What the turn does                                                      |
| --------- | ----------------------------------------------------------------------- |
| `refuse`  | Refused before any stream, as when a turn still runs; nothing is stored |
| `ceiling` | The day's ceiling; nothing is stored                                    |
| `cut`     | Some text, then the stream ends; Try again finishes it                  |
| `busy`    | The provider's rate limit, with a wait; Try again follows               |
| `limit`   | The reply stops at the length limit                                     |
| `numbers` | A reply with numbers nothing supports, and its warning                  |
| `long`    | A long reply in slow pieces, to scroll and to stop                      |
| `draft`   | A draft of the week's brief, offered on a week not planned              |
| `replace` | A draft offered on a week planned and changed by hand                   |
| `refused` | A draft whose Generate is refused, a load above the most                |
| `older`   | Two drafts in one turn, the first replaced by the second                |
| (other)   | A short reply after a pause, with one reading line                      |

Stop is stored about two seconds later, as the server stores it. Everything is
kept in memory while the mock runs.

## Database migrations

From `backend/`, with `DATABASE_URL` set or a `.env` at the repository root:

```bash
uv run alembic upgrade head
uv run alembic revision --autogenerate -m "describe the change"
```

A test fails when the models and the migrations describe different schemas.

## Production image

One container serves the API and the built frontend (decision D21).

```bash
docker build -t my-friend-is-a-coach .
```

On start it applies the database migrations, then listens on `$PORT` (default 8000).
It reads its settings from the environment:

| Variable                           | Meaning                                                                                     |
| ---------------------------------- | ------------------------------------------------------------------------------------------- |
| `DATABASE_URL`                     | PostgreSQL connection string. Required                                                      |
| `SESSION_SECRET`                   | Key that signs the session cookie, 32 characters or more. Required                          |
| `PASSWORD_HASH`                    | Argon2id hash of the login password. Required                                               |
| `SESSION_COOKIE_SECURE`            | Leave unset anywhere but localhost; `false` only for plain HTTP                             |
| `TRUSTED_PROXY_HOPS`               | Reverse proxies in front that append to `X-Forwarded-For`. Default 0: header ignored        |
| `DATABASE_CONNECT_TIMEOUT_SECONDS` | Give up on a database that does not answer. Default 10                                      |
| `ALLOW_REMOTE_DATABASE`            | Must be `true` to use a database on another machine. The image sets it; elsewhere it is off |
| `INTERVALS_API_KEY`                | Personal Intervals.icu API key. Optional: without it the sync answers 409                   |
| `JOB_SECRET`                       | What a scheduled job sends to be let in, 32 characters or more. Optional: see below         |
| `ALLOW_INTERVALS_WRITES`           | Must be `true` for Publish to write to Intervals.icu. `render.yaml` sets it; elsewhere off  |
| `COACH_PROVIDER`                   | `anthropic` turns the coach on. Optional: without it a message to the coach is refused, 409 |
| `ANTHROPIC_API_KEY`                | The coach's key at Anthropic. Optional, with `COACH_PROVIDER`; see "The coach"              |
| `COACH_*`                          | The coach's model and bounds, each with a default: see "The coach"                          |

## Deploy (Render and Neon, free tiers)

The service is described in [render.yaml](render.yaml); spec section 5.4 has the
limits of both free tiers.

1. **Database.** Create a project at [neon.com](https://neon.com): PostgreSQL 18,
   region AWS US East 2 (Ohio). Copy the **direct** connection string, not the
   pooled one (its host name has no `-pooler`).
2. **Password.** Choose the production password and hash it. Do not reuse the
   development one.

   ```bash
   docker compose run --rm --no-deps backend python -m app.auth.cli
   ```

3. **Service.** In [Render](https://dashboard.render.com), choose New, then
   Blueprint, and pick this repository. Render reads `render.yaml` and asks for four
   values:
   - `DATABASE_URL`: the Neon connection string.
   - `PASSWORD_HASH`: the hash from step 2, **without** the surrounding quotes and
     without the `PASSWORD_HASH=` prefix.
   - `INTERVALS_API_KEY`: your Intervals.icu API key. The service runs without it
     and cannot sync.
   - `JOB_SECRET`: see "The scheduled sync" below. The service runs without it.

   `SESSION_SECRET` is generated by Render, and `render.yaml` sets
   `ALLOW_INTERVALS_WRITES` to `true`, so that Publish can write (see
   "Publishing"). The production service took it from there with nothing typed
   (spec 5.6). If after a deploy the Publish block on Planning still says
   "Publishing is turned off on this service.", the service did not take it: type
   `ALLOW_INTERVALS_WRITES` with the value `true` into the service's Environment
   page. Render asks for these values only when
   it first creates the service. Later, a value is typed into the service's
   Environment page, which restarts it.

4. **Check.** Open `https://<service>.onrender.com/health`, then the site itself, and
   log in.
5. **Proxy count.** `render.yaml` sets `TRUSTED_PROXY_HOPS` to 3, the chain seen on
   Render on 2026-11-30. To check it again, enter a wrong password once. The service
   log then shows `Login failed: wrong password (client=... forwarded_for='...')`,
   and `client` must be your own public address. If it is not, count the addresses
   in `forwarded_for` from the right until you reach yours, and set that count.

A push to `main` deploys once its CI checks pass. The free service sleeps after 15
idle minutes, and the next visit waits about a minute.

### The scheduled sync

A GitHub Actions workflow, [sync.yml](.github/workflows/sync.yml), syncs every three
hours, at minute 17 in UTC, so that data arrives without anyone pressing **Sync
now** (spec 5.5). It calls `POST /api/internal/jobs/sync`, which does what the first
press of that button does, for a caller that sends the job secret instead of
logging in.

Set it up in this order. A run that starts before both sides have the secret fails.

1. Make a secret. It can start a job, a sync or a publish, and read nothing.

   ```bash
   python3 -c "import secrets; print(secrets.token_urlsafe(48))"
   ```

2. In Render, open the service's Environment page and add it as `JOB_SECRET`. The
   service restarts. Until then every job call answers 403.
3. In the repository on GitHub, open Settings, then Secrets and variables, then
   Actions, and add two repository secrets:
   - `JOB_SECRET`: the same value.
   - `SERVICE_URL`: the address of the service, `https://<service>.onrender.com`.
     It is a secret so that it stays out of the logs.
4. Try it: in the Actions tab choose **Scheduled sync**, then **Run workflow**. Settings
   then shows a sync of that moment.

What to expect of a run:

- It takes four minutes, always, and prints one sentence at the end. The log of a
  workflow in a public repository is public, and a sync that brings in a new
  activity takes longer than one that finds nothing. So the run says neither what
  the sync found nor how long it took.
- A run that fails says in its sentence which side to look at: the secret, the
  service, or Intervals.icu. Why a sync failed is on the Settings screen.
- GitHub runs a schedule as best it can: a run can start late or be dropped. A sync
  that comes late loses nothing, because it asks from 14 days before the last one.
- GitHub turns a schedule off after 60 days without activity in the repository.
  Turn it on again in the Actions tab, under the workflow, with **Enable workflow**.

You can also call the job yourself: open `/api/docs` on the service, press
Authorize, paste the secret, and send `POST /api/internal/jobs/sync`. It answers
with a status and no body:

| Status | Meaning                                                                         |
| ------ | ------------------------------------------------------------------------------- |
| 204    | The sync ran, or one was already running                                        |
| 401    | The secret sent is missing or wrong                                             |
| 403    | No `JOB_SECRET` is set on the service                                           |
| 409    | The service cannot sync as things stand. Settings says why                      |
| 502    | Intervals.icu refused the key or could not be reached                           |
| 503    | Intervals.icu limits the calls. `Retry-After` says for how many seconds         |

### The scheduled publish

A second workflow, [publish.yml](.github/workflows/publish.yml), publishes once a
day at 09:27 UTC, ten minutes after the sync's run of 09:17, so that the next 14
days reach your Intervals.icu calendar without anyone pressing **Publish** (spec
5.5). It calls `POST /api/internal/jobs/publish`, which does what Publish on
Planning does, for a caller that sends the job secret instead of logging in.

It needs nothing new: the same two Actions secrets as the scheduled sync,
`JOB_SECRET` and `SERVICE_URL`, and the same `JOB_SECRET` on the service. To try
it, choose **Scheduled publish** in the Actions tab, then **Run workflow**.

What to expect of a run:

- It publishes only what Publish would at that moment. With writes on and nothing
  to send or remove, or before the first sync, it sends nothing and the run
  passes. A run that starts late, a second run, or one after you pressed Publish
  sends nothing that was sent and has not changed.
- It publishes only where writes are on, which only the production service may
  have (see "Publishing"). Where they are off, or where no API key is set and
  there is something to send or remove, the run fails with "The service cannot
  publish as things stand (409). Publishing is turned off there, or no API key is
  set: Planning and Settings say which." Planning says whether publishing is
  turned off, and Settings whether an API key is set. Put right whichever it is,
  as in deploy step 3 above, then run the workflow by hand.
- Like the sync's, a run takes four minutes and prints one sentence, which says
  which side to look at when it fails. No screen records why a run of the publish
  failed. Planning's "Last published on" is when a session that is published now
  was last sent, whether the job or you sent it.
- GitHub may start it late, drop it, or turn its schedule off after 60 days without
  activity in the repository; turn it on again with **Enable workflow**. Publish
  on Planning works meanwhile.
- If Intervals.icu refused to delete an event that you had already deleted there
  (spec R47, not tried so far), every run with such a removal to make would fail
  with 502, and so would Publish.

You can also call the job yourself from `/api/docs`, as the sync's, with
`POST /api/internal/jobs/publish`. It answers with a status and no body:

| Status | Meaning                                                                                                      |
| ------ | ------------------------------------------------------------------------------------------------------------ |
| 204    | The publish ran, whatever it sent, nothing included; or one was already running                              |
| 401    | The secret sent is missing or wrong                                                                          |
| 403    | No `JOB_SECRET` is set on the service                                                                        |
| 409    | Writes are off, or no API key is set and something is to be sent or removed. Planning and Settings say which |
| 502    | Intervals.icu refused the key or could not be reached, or answered without an event sent                     |
| 503    | Intervals.icu limits the calls. `Retry-After` says for how many seconds                                      |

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
