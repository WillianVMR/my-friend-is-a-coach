# Intervals.icu

The application reads training data through the Intervals.icu API, with a personal API
key. You find it in Intervals.icu under Settings, then Developer Settings. There are two
ways to give it: save it on the **Settings** screen ([below](#your-own-api-key)), or, for
the owner's account, put it in `.env` as `INTERVALS_API_KEY`. The commands of this page
read only the second. To check that one, from `backend/`:

```bash
uv run python -m app.ingestion.check
```

It calls each endpoint the application uses and reports what came back as counts and
names of things. It prints no names and no measurements.

To log in, type your password; the owner can leave the name empty, and anyone else types
the name of their account ([more than one account](deploy.md#more-than-one-account)).
The key in `.env` is the owner's, and only the owner's account syncs with it.

## Your own API key

Every account can connect its own Intervals.icu, if whoever hosts the application has
[set it up to store keys](deploy.md#intervalsicu-keys-saved-on-settings).

1. In Intervals.icu, open Settings and copy the API key under Developer Settings.
2. Here, log in, open **Settings**, and paste it under **API key** in the Intervals.icu
   section. Press **Save key**. The key is tried with Intervals.icu first, and one that
   does not work, or is another athlete's than the one you already have here, is not
   stored.
3. Press **Import history** there to bring your training in.

The key is stored encrypted and never shown again. **Replace key** puts another in its
place. **Remove key** forgets it: what has come in stays, and nothing more comes in or is
published until there is a key again. The owner's account goes back to the key set on the
server, if there is one.

If Settings says that you are not connected though you saved a key, the server's
encryption key was changed: save yours again.

## Sync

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

## History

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

## A workout from a file

You can also add a workout from its own file, the one your watch recorded. It is useful when
a workout did not arrive through Intervals.icu.

**Get the file from Garmin Connect.** On a computer, open the activity in Garmin Connect on
the web and look in the menu of its page, a gear or three dots, for **Export Original** or a
similar name. It downloads a ZIP file. Leave it as it is: there is no need to open it. An
export as GPX or TCX does not work here.

**Add it here.** Open **Settings**, go to **Files**, press **Choose FIT files** and choose
one or several. They are read one after another, and a long one takes a while. Each then says
what became of it:

- **Added.** The workout is in and counts.
- **Added, not counted: another recording of this workout is.** You already have this workout,
  usually from Intervals.icu. Both are kept, and only one counts, so your totals stay right.
  To count the other one, open its page ([below](#duplicates)).
- **Already here.** You added this very file before. Nothing changed.

The day beside it leads to the workout. The file is not kept, and neither is where you were. A
file has no name for the workout, so it shows as "Untitled". Files over 10 MB are not taken.

**Its load.** An added workout needs your own thresholds for a load. A load from heart rate
also needs your heart-rate weighting and that day's resting heart rate.

**Remove one.** Open its page and press **Remove this upload**. It is erased here, and you can
add the file again. To be rid of a workout that is also in Intervals.icu, delete it there too:
otherwise the one that is left counts.

## Duplicates

The same workout can arrive twice: a trainer ride recorded by Zwift and by the watch,
for one. Both are stored, and one is set aside so that it is not counted twice. This
happens at the end of every sync and every backfill. `duplicates` in the replies and in
`GET /api/v1/sync/status` says how many activities are set aside.

The rules can be overruled. On the Calendar both recordings are shown, the one set
aside marked as not counted. Its page offers to count it instead, or to say that it
is no copy of anything, and either can be taken back. A choice holds through every
later sync. Two recordings the rules did not link cannot be joined by hand: delete
the extra one at Intervals.icu, and the next sync stops counting it.

## The conditions of a workout

The page of a workout has a part **Conditions**, under its numbers. It says the temperature and
whose it is, and for a workout outdoors its mean altitude. A temperature by the device is the
warmth of the device itself, so a watch on your wrist or a computer in the sun reads high. If you
know better, type yours under **Temperature you measured, °C**, in whole degrees, and it is shown
in place of the other.

**Mark as hot** and **Mark as at altitude** keep a note on the workout. If you gave heat as a
reason under **How it went**, it is marked hot already. So is a ride or a run outdoors whose
temperature reaches the number you set under [Profile](#profile), and any workout whose mean altitude
reaches yours is marked at altitude. You can remove a mark, and what you say wins. A mark changes no
number of your training. Statistics [lists the workouts marked](#heat-and-altitude-on-statistics).

## What an activity's recording shows

Open a workout from the **Calendar**. Under its numbers, **Recording** draws what your
devices recorded, from the start to the end, pauses included:

- **Power**, for a ride with a power meter or a smart trainer;
- **Pace**, for a run, as recorded: hills are not taken out. Faster is higher;
- **Heart rate**, for any workout. A swim shows this alone;
- **Altitude**, for a workout outdoors, but not for a swim;
- **Altitude profile**, under it: the same altitude over distance in place of time, so the
  line is steeper where the road is steeper.

Move the mouse or a finger along a chart, or use the arrow keys on the first one. The line
moves on all of them, and the numbers of that moment stand above, with the distance so
far and, where there is a profile, the **gradient** of the road there: how steep it is over
about 100 m around that point, below zero when it goes down. **Show as table** lists every point.

**How to read the lines.** A long workout has more seconds than fit on a chart, so each
point stands for several, and the page says how many. The line is their average, and the
fainter line their highest, or for a run's pace their fastest: that is where a short
sprint shows. A break in a line is a pause, or a stretch where nothing was read. A hatched
stretch is one the checks [below](#what-a-recording-cannot-be-trusted-on) do not trust. A
stop, or a false peak of power, may lie flat along the edge of its chart: the numbers
above still say what was recorded.

With nothing to draw, one sentence says why. If the recording is not fetched yet, press
**Sync now** in **Settings**.

**When the workout carried out a key session**, its planned work is on the recording too.
The shaded boxes on a chart are the repeats of the plan, each as tall as its target range
and placed where the application found the work. A table, **Repeats**, then has one row for
each:

- **Repeat:** which one it is, as in "1 of 4";
- **Held:** the average of the whole repeat, in watts, pace or heart rate, and whether that
  is below or above the range. Inside the range it says nothing more;
- **Heart rate since the first:** how many beats higher, or lower, the heart rate at the end
  was than in the first repeat;
- **Heart rate at the end:** the average of the repeat's last 30 seconds;
- **Target:** the range the plan asked for;
- **Start and end:** where the repeat is on the recording, pauses included.

A heart rate takes a while to follow the effort, so a repeat shorter than 4 minutes shows its
heart rate at the end and no change since the first. That change is given and not judged:
the application does not say whether it is good or bad.

A run outdoors with altitude is read as if on the flat, and a note under the table says so.
Its chart shows the pace as recorded, so on a hill the line may leave a box whose repeat was
in range.

"Not found on the recording." means that the recording had no room left for that repeat, as
when a workout was cut short. **Flagged** means that a check does not trust part of that
repeat: its numbers are still as recorded. When the work cannot be measured, as in a swim,
one sentence says why in place of the table.

**The climbs of a ride or a run outdoors** are found on its altitude. A climb here is a
stretch of road at least 500 m long that rises 3% or more on average; a small dip or a short
flat on the way up is part of it. Each one is a shaded box on the two altitude charts, from its
start to its top. A table, **Climbs**, says where it is on the recording, its length, the
height you gained, how steep it was, how long it took and how much height that is per hour,
with your average heart rate and your power, on a ride with a power meter, or your pace, on a
run. The time leaves out a stop at the foot or at the top, and counts a pause on the way up.
**Flagged** means here what it means for a repeat. Nothing is judged: the application does not
say whether a climb went well. When the road has no such climb, one sentence says so.

**The route of a workout outdoors, or on a virtual road.** Press **Show the route** under the charts to see the line
you followed on a map, with north at the top, where you started and finished, and the climbs as
thicker, darker stretches. A dot on it is the moment shown in the charts: move along a chart and the
dot moves, or move the mouse along the line, or tap it, and the charts follow.

Zoom with the two buttons, with two fingers or with a double click, and drag to move the map. The
mouse wheel zooms after you click on the map; before that it scrolls the page. On a phone, scroll the
page with the strip beside the map. If the map cannot be loaded you see the line alone, and
reloading the page may bring the map.

The application asks Intervals.icu for your positions when you press. They go to your own browser and
are not kept. The map's pictures come from OpenStreetMap, which sees the area shown, and only once you
have pressed.

A ride or a run on a virtual road, such as one on Zwift, has the button too. The line is then the
road of that world, with no map, and a sentence under it says that it is not where you were. It shows no
climbs when the workout is recorded as indoors.

Only a workout that came through Intervals.icu has the button, as one your watch or Zwift sent
there. Any other workout indoors, one in a pool, and a file you uploaded, have none. If the recording holds no
positions, or Intervals.icu cannot be reached, one sentence says so.

## Steady work

The page of a ride on the trainer has one part more, **Steady work**, under the recording. In a
long ride at an even power the heart rate slowly climbs. This part says by how much your power
for each heartbeat changed between the first half and the second, as in "Power to heart rate
fell by 3.2% from the first half to the second." This is called decoupling. Under it are the
stretch of the recording it was measured on, and the average power and heart rate of each half.

The first 10 minutes recorded are left out as a warm-up. The rest is measured to the end, so a
cool-down counts too. Of a planned benchmark ride only its steady hour is measured, when the
recording holds all of it.

The number is given and not judged. Heat, a fan, how much you drank or a coffee can move it as
much as fitness does, so compare only rides done in the same way. It may also differ from the
one Intervals.icu shows, which is made a little differently.

One sentence says why when it is not measured: the ride has no measured power or no heart rate,
its recording is not there yet, too much of the recording is missing or flagged, there are
under 40 minutes after the warm-up, or the power was not steady enough, as in intervals.

A ride outdoors, a run and a swim have no such part.

## What a recording cannot be trusted on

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

## Our numbers against Intervals.icu's

After a sync or a stream batch, the application computes its own normalized power
and power curve for every ride with trainer power, then each ride's load from its
normalized power, its moving time and the FTP of its day, each run's and swim's from
its moving time, its distance and the threshold pace or CSS of its day (a run outdoors
on the distance it would have covered on the flat, from the slopes of its recording),
a load from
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

A run outdoors is also compared by its grade-adjusted pace, the pace it would have
held on the flat, with Intervals.icu's, within 2%; and where Intervals.icu gives a
load from pace, with ours on the recorded distance and on the distance on the flat.
The command reports the counts; the Statistics screen lists the runs.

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

The **Statistics** screen shows the same comparison at its end, under **Data checks**,
closed until you open it, on whatever database the
application runs on, the deployed one included: how many days and rides agree, how
far apart the two sides are, and the days, rides, runs, swims and loads from heart
rate outside a tolerance. Unlike the
command it shows the numbers themselves, because it shows them only to you, behind
the login. Its part on the power curve asks Intervals.icu when you open the checks,
so it needs your API key and says so when Intervals.icu cannot be reached.

The decoupling of steady rides on the trainer has a comparison of its own:

```bash
docker compose exec backend python -m app.athlete.decoupling_check
```

It prints counts only: how many rides are measured and why the others are not, how many each
limit would let in or leave out, and how far ours is from the value Intervals.icu keeps with
the ride, where it keeps one. It never prints a date, a name, a watt, a heart rate or the
number of one ride. It asks Intervals.icu nothing and writes nothing.

## Profile

The second section of **Settings**, under the connection, is your profile. Tick the
sports you practice, any of bike, run and swim, at least one, and press Save; the
bike alone is ticked until you change it. Your time zone is shown and not set here:
it comes from Intervals.icu at each sync, so change it there. The **heart-rate weighting** is the constant of the load
from heart rate: choose one of the two published ones, 1.67 or 1.92, or none, which
is where it starts. No load from heart rate of ours is worked out until one is
chosen, and saving works every load out again before the screen says "Saved.". **Count a session as
hot from** and **Count a session as at altitude from** are two numbers of your own, in °C and in
metres, both empty until you set them: a workout that reaches one is
[marked](#the-conditions-of-a-workout). They change no number of your training. Units are metric. Before anything has come in there is no
athlete, and the section says to import the history first.

## Language

The application speaks English, Brazilian Portuguese and Spanish. Choose one in **Settings**, under
**Language**, and press Save: the page starts again in it, and what you typed elsewhere and did not
save is lost. The language belongs to your account and follows it to every device you log in on.
Before you log in, and for as long as your account has never chosen, it is your browser's language,
or the one that browser used here last, and English when it is none of the three.

Published sessions take their names in Intervals.icu, and so on the watch, in the language saved
here. An account that has never saved one keeps English names there, whatever the screen speaks. After
you save another language, the coming sessions whose names change are sent again at the next publish,
the daily one included, over anything you edited by hand on them in Intervals.icu.

## A new version

When a newer version of the application is out, a tab left open says so above the title of the screen the
next time you come back to it: press **Reload** when nothing you typed is still unsaved.

## Thresholds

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
with, and the CSS a swim's, as the FTP is for a ride (below).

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

Under the run's thresholds, **What your runs show** gives a threshold pace from your
best efforts of 3 to 30 minutes on outdoor runs of the last 90 days, hills corrected,
with the efforts behind it. Under the swim's, **What your swims show** gives a CSS from
your fastest 400 m and fastest 200 m laps in the pool of the last 90 days, with the two
laps. When there is none, each says why.

- A pace or a CSS is proposed only when it is more than 2% faster than yours, or offered
  as your first when none is set. One in line or slower is shown, and cannot be taken.
- Both say what they assume: that you went as hard as you could hold.
- **Use this** puts the value into its form, where you confirm it. The server checks that
  it is still what your runs or swims propose.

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

## Goal, availability, preferences and methodology

The **Settings** screen also holds what plans are made from, and each of its sections
says that the plan generated on **Planning** reads it.

- **Goal.** Events and marker goals, several at once; without any, the plan follows
  a base. An event has its day, up to two years ahead, a discipline, cycling,
  running, swimming or a triathlon of a named format or legs you give, a distance,
  a duration or both, and a priority, A, B or C; a B event has 3 to 5 lighter days
  before it. Two events in force cannot share a day. A marker goal is a threshold
  to raise, the FTP, the run's threshold pace or the CSS, with the day of its test,
  a focus block of 6 to 8 weeks ending with the test's week, and a target if you
  want one. The plan trains the sports you practice, whatever the event. A goal can
  be changed, or set aside and taken back while its day is still to come, an event
  only when no other in force is on its day. Nothing is deleted.
- **Availability.** Windows of time on each day of the week, on your own clock,
  each for any sport or for the sports you tick; at most one or two sessions a day
  and, if you want, a most of hours in a week. Under the week, a single day from
  today to 365 days ahead can have other windows, or none.
- **Preferences.** The day of the long ride, a rest day, which the plan keeps when
  the week allows, and whether easy rides go on the trainer or outdoors. If you run
  (ticked under Profile), also the day of the long run, which cannot be the rest
  day, the long ride's day or the day after it.
- **Methodology.** One of the methodologies installed, chosen by name. Under the one
  chosen, what it holds opens on request: the shares of the week, the sessions, the
  progression, the rules, the phases with the length of a build or a peak, and the
  published sources behind the numbers. Four ship: Polarized 80/20, Pyramidal,
  Norwegian and Long distance. Polarized 80/20's numbers are proposed from those
  sources, and the athlete reviewed and accepted them on 2026-12-02. The length of
  its build, 7 weeks, was added on 2026-12-03, and the athlete reviewed and accepted
  it, and that the file has no peak, the same day (spec 9.3, R9). A methodology chosen and since removed counts
  as none chosen, and the screen says so.

The server checks what you type and says what cannot be, and the form keeps it.
Write decimals with a point, like 120.5.

## Planning

**Planning** generates a week of training from what Settings holds. Above the
sections of Settings, and on Planning where the button would be, a list says what
is still missing before a week can be generated, each item leading to where it is
put right: a sync of today or yesterday, an FTP, an LTHR when a session needs one,
a window that allows the bike, and a methodology. A goal is not needed: without an
event the plan is eight weeks of base.

The page opens on the week: this week and next, each when it was generated, then
**Publish**, the weekly report, **Generate**, the outline and what the plan was made
from. While neither week is generated it opens on the weekly report and **Generate**
instead. **On this page**, under the title, links to each section, and an address may
name one, such as `/planning#publish`.

- **Generate** makes the week from the coming Monday, or this week on a Monday when
  it is not planned yet, with its outline to your event or eight weeks of base.
  It follows the weekly rules ([below](#the-weekly-report)): what the week's load
  builds on and the level of each key session, unless the week's brief sets them.
- The screen shows that week day by day, with each session's time, length, load
  and why it is there; the outline as a table; and what the plan was made from. A
  week above its target says so. A session's title leads to its page.
- **Generate again** asks first, and replaces the week only while it has not
  begun. The week it replaces stays on record, and so does every earlier plan.
  Generating the same week again with nothing changed writes nothing, unless you
  changed the week by hand: then it is made anew, and the question says that your
  changes are dropped.
- Planning shows this week and next week and lets you change their sessions by
  hand, each change previewed with what it does to the week before it is applied.
  Under each week, **History** lists the changes made to it, newest first: **Undo**
  takes back the newest and **Revert** an older one, each previewed and applied
  like any change; a change that reaches a day that has passed cannot be taken
  back. A change the coach drafted says "Drafted by the coach.", one the rules of
  the week proposed says "Proposed by the rules.", each with its reason; a plan made
  with a brief says whether it was yours or the coach's.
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
- While a benchmark series runs, Generate plans its ride in a recovery week by itself, on
  the latest day that fits. A recovery week with no room for it is planned without it and
  says so. You can still add the ride to a week by hand, with **Add a session**; look first
  whether the week already has one, since nothing stops a second. If you skip the ride,
  **Make again** leaves it out, but **Generate again** plans it anew, as it does when you
  removed it.
- When no week can be built, Generate stores nothing and says why in one sentence.

The **Calendar** shows each week generated, as its newest plan has it: every
planned session on its day, before what was done, and the week's planned sessions,
time and load beside the done ones, with its planned time in the three zones
against the methodology's aim, or alone when the methodology file has changed or is
gone since the plan was made. A week never generated shows nothing planned. Each
planned session is paired with what was done
([below](#what-was-done-against-what-was-planned)). A planned session's page,
`/calendar/planned/<id>`, shows its steps with their targets in watts or beats per
minute and the workout text that would be sent, marked "Not published", or
"Published on" and when it was last sent once Publish has sent it (below).

On a phone the Calendar shows one week and opens on today: today's events, planned
sessions and activities first, then the seven days, then what the week adds up to. If the
week breaks a rule, one line above says so and leads to Planning. A day that is over with
nothing recorded says "No activity"; today and the days to come say "Nothing planned" when
the week was generated and holds nothing for them.

The Calendar also shows each event on its day, A events first, a past one marked as
past and one set aside not at all. An event still to come, or on its day, has a race
day: each leg in race order with the range to hold, by heart rate on the bike with the
power it stands for beside it, by pace on the run and in the water, a run's heart rate
ceiling where it has one, how long a swim or a run takes at the two ends of its range,
and the warm-up before the start. The numbers are worked out from the thresholds in
force today, so a threshold you confirm shows at once; a threshold not set leaves its
range as shares of it and says so. They are ranges to hold, not a target time. The
coach reads the same race day when you ask how to race an event. The race day is not
a session of the week and is not published.

## What to take during a session

The page of a planned session has a part called **Fuel**: how much carbohydrate to take
while you train, by the session's planned length and its intensity.

- A short session needs none. A hard one of about an hour may be helped by a small
  amount, or by a mouth rinse.
- A longer one gives a range in grams an hour, and what that makes over the whole
  session. At a low intensity the lower end is enough, and the page says so: a key session
  can be one, like a long ride by heart rate. When the range goes above 60 g an hour, the
  page says that you need a mix of glucose and fructose.
- A hard session of 2 h 30 or more also says that, with practice in training, some athletes
  take up to 120 g an hour of such a mix, and that studies so far have not shown it makes
  you faster than 90. It is not a target: the range and its total stay as they are. The
  application cannot know whether you have practised, so that is for you to judge.
- A leg of a brick goes by the whole brick's length, and its total is for that leg alone.
- A swim has no target, since nothing is taken in the water.

It is a starting point from published guidance, the same for every athlete, and not advice
made for you. It does not know your weight, your stomach or the weather. It is on that page
only: it is not sent to Intervals.icu, so it is not on your watch, and the coach does not
read it.

The application will never count calories or what you burn, set a deficit or a weight goal,
keep a food diary, or tell you to train without eating.

## Publishing

**Publish**, on Planning directly under the week, sends the planned sessions to your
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
  scheduled publish ([Deploy](deploy.md#the-scheduled-publish)) does what Publish would at 09:27 UTC each day, where
  writes are on and something is to be sent or removed.

Only the production service may write. A development machine never sends a write:
the client refuses every request that is not a read, before sending it, unless
`ALLOW_INTERVALS_WRITES` is `true`, and only `render.yaml` sets it, for the Render
service. A service that already exists takes it from there: the production
service did, with nothing typed by hand, as seen on 2026-12-05 (spec 5.6). If one
does not, see the deploy steps in [Deploy](deploy.md#deploy-render-and-neon-free-tiers). Nothing else in the repository may name it,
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

## What was done against what was planned

Once you train, the **Calendar** pairs each planned session of a generated week, as
its newest plan has it, with the activity that carried it out: one of the same
sport, bike, run or swim, on the same day, the nearest start first. Once a
session's day is over and nothing of its sport was done on it, the session may take
an activity of the day before or the day after that no session of its own day took.
Each pair says how it went, from the activity's time and load against the
session's planned ones:

- **Done as planned:** time and load both from 80% to 120% of the planned ones.
- **Partial:** either below 80%.
- **Exceeded:** either above 120%, and neither below 80%.

A session with no activity is **Missed** once the day after its day is over. An
activity that no session took, on a day of a generated week, is **Unplanned**. A
session you skipped or deleted is never paired and never missed. A pair is worked
out each time it is read, so it can change: an activity that went to the session
of the day before may go, a day or two later, to the session of the day after, once
that one's day is over and it is the nearer. A pair cannot be set by hand.

The page of a planned session says **What was done**: the activity, with its day
and start, how it went, and its time and load against the planned ones; done on
the day before or after, it says so. The page of an activity says **Planned as**,
the session it carried out, or that nothing planned it.

For a key ride or run the session's page also measures the work, once the
activity's recording is in:

- **Work in range:** how much of the planned work time was inside its target
  range, read by power as a 30-second mean, by pace or by heart rate, as the
  session's targets are set; and how much was below it, above it, and not done or
  not read. Only power from a meter is read. A run outdoors whose recording has an
  altitude is read by grade-adjusted pace, each second's pace as it would be on the
  flat, so a climb run at the right effort counts as in range; the page says by
  which pace the work was read.
- **Heart rate ceiling**, for a session that has one: Held, or Over when your heart
  rate was above it for more than 5% of the work time.

Where it cannot measure, the page says "Not measured." or "Not checked." and why.
The work of a swim's key session is not measured.

## Volume and sessions done as planned on Statistics

Two parts of the **Statistics** screen show your weeks as bars, one a week, for the last
**12 weeks**, **26 weeks** or **1 year**. This week is the last bar, marked "(under
way)". The numbers of one week stand above the chart: choose another with a finger, a
mouse or the arrow keys. **Show as table** lists them all.

- **Volume:** your hours or your load, by sport. **Other** is any sport that is not a
  swim, a ride, a run or strength. A week that was generated also says what was **Planned**.
- **Sessions done as planned:** the planned sessions of each generated week, **All** or
  **Key sessions**, by how each went: Done as planned, Exceeded, Partial, Missed or Not
  judged yet. The percent is those done as planned out of those judged, so a session you
  exceeded is not one of them.

**Four weeks** makes each bar stand for that week and the three before it: in Volume
their average per week, in Sessions done as planned their sessions added up.

**Not judged yet** is a session with no activity whose next day is not over, or one whose
activity has neither a time nor a load to judge it by. It is not in the percent.

**Strength** has a part and a color of its own in Volume, once a week shown, or one of the three
before them, holds a session. It is any activity that Intervals.icu files as **Weight Training**,
or that comes as strength training from a file you upload; anything else, such as Pilates, stays in
**Other**. It is a record of what you did and changes nothing: not your load, not your fitness, not
your plan. The application plans no strength. Elsewhere on Statistics, in Fitness, fatigue and form
and under Intensity, **Other** still includes it.

Nothing there judges a week: the two parts show what you did beside what was planned, and
give no share to aim at.

## Intensity on Statistics

**Intensity**, between Volume and Sessions done as planned, shows how the time you trained
was spread over the three zones: **Low**, **Moderate** and **High**. Each bar is a week's
time in percent, for the last **12 weeks**, **26 weeks** or **1 year**, and you choose a week
as in the two parts beside it. **Four weeks** makes each bar the time of that week and the
three before it added up.

It counts your rides, runs and swims, all together or one sport alone, in two ways that are
never mixed:

- **Power and pace:** rides by power, runs by pace and pool swims by their laps. It is the
  nearest to how a plan counts, so read it to see a week beside its plan. A run outdoors
  whose recording has an altitude is read by its grade-adjusted pace.
- **Heart rate:** every ride, run and swim with a heart rate. Read it for what the other
  cannot count, such as a ride outdoors with no power meter or a swim in open water. The plan
  and its aim are not shown there, since a plan counts time by the targets of its steps.

Each is read against your own threshold of that day, or against the one Intervals.icu
recorded when you had confirmed none; the text says how many were.

By power and pace, beside what was **Done**, a week that was generated shows what was
**Planned**, and with all sports together the **Aim** of its methodology and its **Range**.
Short lines across the bar show where the aim divides it. The aim is that of the week's own
plan, so a week with no plan has none, and neither has one whose methodology file has changed
since. Four weeks show an aim only when they all share one.

- **Not counted this way** lists the activities the way you chose cannot read, how long they
  took, and why: no power recorded, no laps to read, no threshold on that day, or not worked
  out yet, which the next syncs put right. They are in no percent.
- **A fainter bar** is a week in which less than four fifths of the time you trained was
  counted this way. Its percents say little about the week.

Done and planned can differ a little in a week you did as planned: what you did is counted
second by second, a pool swim lap by lap, while a plan counts a whole step by its target. The
week under way shows what you have done so far beside the plan of the whole week. Nothing
there judges you.

## Benchmark rides on Statistics

**Benchmarks**, right after Sessions done as planned, compares the benchmark rides you planned and
did, the same easy hour at the same watts every few weeks, one series at a time. One chart shows your
heart rate at those watts and another how far power to heart rate fell in the hour. The table lists
every ride of the series, with the temperature and the effort you gave it, and says why when one is
left off the line, as when you did not hold the series' watts. Fewer heartbeats at the same watts are
good news only when the ride did not feel harder. Nothing there judges a ride. You start a series in
**Settings**, under **Thresholds**. While it runs, **Generate** plans its ride in your recovery weeks,
and you can add it to any week by hand on **Planning**.

## The pace curve and critical power on Statistics

**Pace curve**, right after **Power curve**, shows the fastest pace you held for each length of time
from 3 to 30 minutes on your outdoor runs, as Power curve shows the highest power you held on the
trainer. Both draw three lines: the last 90 days, the 90 days before and all time. The numbers of
one length of time stand above the chart: choose another with a finger, a mouse or the arrow keys.
A faster pace stands higher.

**Pace** chooses between two forms of the same runs:

- **Hill-corrected:** what the same effort would have given on the flat.
- **As recorded:** the pace as you ran it, with the hills left in.

Only runs with an altitude profile are read, in both forms; a treadmill run never is.

Under each chart is a reading of your best efforts of the last 90 days. A curve is fitted to them,
from 3 to 15 minutes on the bike and from 3 to 30 minutes on the run, and gives:

- **Critical power**, in watts, and the work above it, in kilojoules.
- **Critical speed**, said as a pace, and the distance above it, in metres.

The thin line with dots is that **fitted curve**. Its dots are not efforts you made: they show what
the reading rests on, and how near your efforts lie to it. On the runs it is drawn over the
hill-corrected form alone.

It is a reading, not a threshold. It changes no plan and no target, and it does not say how much you
have left in a session. It rests on what you happened to ride and run: if your hardest efforts were
not as hard as you could go, it can be too high or too low. An FTP or a threshold pace is still
[yours to confirm](#thresholds) on Settings.

Where there are too few efforts, or none long or short enough, a sentence says so in place of the
reading, and the lines still show what there is. **Pace curve** also says how many runs still wait
for a sync: once read, they may bring a reading or change it.

## Recovery signals on Statistics

**Recovery signals**, right after Pace curve, shows your nights over time: **HRV**,
**Resting heart rate** or **Sleep**, one at a time, for the last **3 months**, **6 months** or
**1 year**. Each dot is a night. The numbers of one night stand above the chart, the newest
recorded to start with: choose another with a finger, a mouse or the arrow keys. **Show as
table** lists them all.

- **HRV** and **Resting heart rate:** the line is your average of the last 7 days, and the
  shaded area is your usual range, worked out from the 60 days before.
- **Sleep:** the upper line is your average of the 30 days before, and the lower one, **Short
  under**, is 90 minutes under it.

A day is flagged when your HRV average is below your usual range, your resting heart rate
average is above it, or the night's sleep is under the lower line. The text then says so. It is
the same judgment as the [readiness](#readiness) line on the Calendar, for each signal alone:
green, amber and red are only there. A day with nothing recorded can be flagged too, since the
average needs only 4 of its 7 days.

Where a line is missing the text says why: **Not enough data yet** when fewer than 21 of the days
before have a value, and **Not enough nights for an average** when fewer than 4 of the last 7 do.

All of it is decision support, not a medical judgment. The coach is given none of these values.

## Heat and altitude on Statistics

**Heat and altitude**, between Recovery signals and Data checks, lists the workouts
[marked](#the-conditions-of-a-workout) hot or at altitude in the last **12 weeks**, **26 weeks** or
**1 year**, newest first: what marked each, its temperature and whose it is, and its mean altitude.
Above the list it says how many were marked in the last 14 days and in the last 28. A workout with
both marks is in both counts, and two workouts on one day count two.

Two numbers of yours, set under [Profile](#profile), mark workouts by themselves: a temperature marks
rides and runs outdoors, and an altitude marks any workout outdoors. Change one and past workouts are
marked by the new number; what you marked or removed by hand stays.

**Volume**, **Intensity** and **Sessions done as planned** say under a week's numbers how many of its
workouts are marked. Intensity adds, by heart rate, that heart rate reads higher in heat and at
altitude. **Recovery signals** says when the day before a night held a workout marked at altitude.

It is a record. It changes none of those numbers, sets no target and gives no advice on training in
heat or at altitude, and the coach is not told of it.

## Readiness

When the Calendar shows today, a line above it gives your readiness: green, amber,
red, not enough data, or no recent data. It is worked out from the wellness days
Intervals.icu holds, each signal against your own usual range:

- **HRV:** its mean over the last 7 days below your usual range, the mean of the 60
  days before less one standard deviation, both of its logarithm.
- **Resting heart rate:** its mean over the last 7 days above your usual range, the
  mean of the 60 days before plus one standard deviation.
- **Sleep:** last night more than 90 minutes below your mean of the 30 days before.

Green is no signal flagged, red is HRV and resting heart rate both flagged, and
amber any other day with a flag. A signal with fewer than 21 days behind it is not
enough data yet and flags nothing. The day judged is today, or yesterday when today
has no wellness record yet, and the line then says so; with neither, there is no
recent data.

The line always ends "Decision support, not a medical judgment." Readiness changes
nothing by itself. Of what changes a week, only **Adapt the rest of this week** reads
it, when you press it ([below](#adapt-the-rest-of-this-week)); the weekly rules do
not. The weekly report on Planning shows it too, and the coach reads it, never its
values.

## The weekly report

At the end of each week a report judges the week that ended: on a Sunday the week
that holds that day, from Monday to Saturday the week before. A scheduled job
writes it at 00:27 UTC on Monday and again at 09:37 UTC on Monday and Tuesday, so
that a ride synced late is in it ([Deploy](deploy.md#the-scheduled-adaptation)); it
changes no week and generates none. A week that was never generated has no report.

**Weekly report** stands on **Planning** directly above Generate: under Publish, or
first while no week is generated for this week or the next. It says:

- the week judged, and its load done of its target: below it under 85%, above it
  over 115%, within it between, or why it is not judged;
- **Planned and done**: each planned session with how it went and the activity that
  carried it out, then **Not planned**, the activities no session took;
- **Changes for next week**, each with the sentence of the rule behind it: the
  load the next week's starts from; each key session's level, and how many of the
  sessions it needs to move up count so far; and an FTP your rides propose, with
  **Look at it in Settings**;
- what the report is to the week after it, your readiness, and when it was
  written, with **Write it again now**.

The rules behind the changes:

- **Load below 85% of its target:** the next week is built from the load done. No
  catching up.
- **Load above 115% of its target:** a build week right after it aims at the load
  already done, with no raise for that one week.
- **Load within:** the next week's load is worked out as usual.
- **A key session's level** moves up once enough sessions at that level, as the
  methodology asks, were done as planned or exceeded. A session that was missed or
  partial, that had more than half of its work below its range, or that went over
  its heart rate ceiling does not count. A level never goes down.
- **An FTP proposal** is only named. Confirming the report never confirms a
  threshold: that is always yours, in Settings.

When the report's next week is the week Generate makes now, the button reads
**Generate from the report**. Pressed, it writes the report again first; if that
gives a newer report, Planning shows it and asks you to press again. Otherwise the
week is made from the report, and **Made from** lists, under **The weekly rules**,
the report it was confirmed from and each change it made. A load typed or a key
session's level chosen in the week's brief wins over the rules. The report changes
nothing in a week that has begun, and says so.

## Adapt the rest of this week

On the week under way, **Adapt the rest of this week** stands among the week's
buttons on Planning. Pressed, it looks for one change, the first of these that
applies:

1. **A session on a day you have no window**, from today on, such as a single day
   you closed or a day a B or C event closes: the rest of the week is made again
   around what you keep. A locked session, or one already trained, stays.
2. **Readiness red:** the next key session, today's or tomorrow's, moves a day or
   two later in the week; when it cannot, it becomes an easy session of the same
   sport and length.
3. **A key session not done**, from the morning after its day, with no activity: it
   is marked skipped and made up later in the week, on a free day with a window or
   in the place of an easy session of the same sport. The week's long session is
   never replaced. One key session is made up in a week; any other is dropped, and
   the panel says so.

A locked session, or one already trained, is never changed. A key session the coach
wrote is never eased and never made up, and is left when it cannot move.

The panel says what was found, why the change is proposed, and what it does to the
week, previewed as any change. **Apply** makes it, and the History shows it as
"Proposed by the rules." with its reason; **Cancel** changes nothing. When something
else was found, the panel says to apply this change, then adapt the week again.
When nothing needs adapting, it says so. A make-up marks a session of a day gone by
skipped, so, like any change that reaches a day that has passed, it cannot be
undone. No job adapts a week under way: only the button does, when you press it.
