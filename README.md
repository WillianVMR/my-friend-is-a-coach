# my-friend-is-a-coach

Tool to help nerd Athletes get faster.

It reads your training from Intervals.icu, works out where your fitness stands, and
plans your next week of bike, run and swim sessions under the methodology you
choose, in the time you say you have. Then it compares what you did with what was
planned, and proposes the week after from it.

![The Planning screen with a generated week: its phase, target and planned load, the time and load of each sport, then its first three days, each session with its sport, start, length, load and why it is there](docs/images/planning-week.png)

## What you get

Every screenshot on this page shows invented training from the built-in demo, which
marks some of its invented text "Made-up". None of it is a real athlete's.

**Planning.** Generate makes the coming week for you (above): its target load, the
time and load of each sport, and the sessions day by day, each with its start,
length, load and why it is there. You can change any session by hand, and see what
a change does to the week before you apply it.

The outline of the plan shows its phases and their weeks, from now to your goal.

![The outline of the plan: its phases and their weeks toward the goal](docs/images/planning-outline.png)

**The weekly report.** At the end of each week a report says what was planned and
what was done, and proposes the next week: what its load builds on, and the level
of each key session. It names a threshold your training proposes, an FTP, a run pace
or a swim CSS, which only you confirm.
Every change it proposes names the rule behind it. Generate from the report makes
the next week from it once you confirm. During the week, **Adapt the rest of this
week** looks for a day you no longer have time on, a red readiness or a key session
not done, and proposes one change at a time, which you preview and apply or leave.

**The coach.** A panel on every screen where you talk about your training. It reads
your data and explains it, and when you ask, it drafts a week's brief or writes the
week's sessions for you to accept. Ask it in plain words to move or change a
session, and it drafts the change for you to preview and apply. It reads the weekly
report and sums it up, and knows which sessions you did. You can attach a planned
session or a done activity to your message to ask about that one, and of a done one it
reads how you said it went.

![Planning with the coach's panel open beside the week: the athlete's message with a planned run attached, and the coach's card of sessions for the week, with its reason, what it takes away, the session it wrote and the week's totals](docs/images/coach-draft.png)

**The Calendar.** What you planned next to what you did, a month at a time, with
each week's planned time and load beside the done. Each planned session is paired
with the activity that carried it out and says how it went: done as planned,
partial, exceeded or missed; an activity nothing planned says unplanned. When the
Calendar shows today, one line above it gives your readiness from HRV, resting
heart rate and sleep against your own usual range, or says there is not enough
data yet. It is decision support, not a medical judgment, and it changes nothing
by itself. Your events stand on their days, and the page of one still to come gives
the range to hold in each leg of the race and the warm-up before it.

![The Calendar showing a month: done activities with their time and load, a copy set aside, flagged recordings, and this week's planned sessions in dashed boxes beside what was done, one of them done as planned and a run that nothing planned. Beside each week, its time, load, fitness, fatigue and form, and for the planned week its planned totals and its intensity against the methodology's aim](docs/images/calendar-month.png)

**A session's page.** The steps of a planned session with their targets, in watts,
pace or heart rate, and the workout text that is sent to Intervals.icu. Once it is
done, the activity that carried it out, its time and load against the plan, and for
a key ride or run how much of the work was inside its target range, and whether
its heart rate ceiling held when it has one. **Fuel** says how much carbohydrate to
take on a ride or a run, by its length and intensity. It is a starting point from
published guidance, the same for every athlete, and not advice made for you.

![The page of a planned ride, Long intervals: its length, planned load and key-session mark, the FTP and LTHR behind its targets, and its steps with watts and percent of FTP](docs/images/planned-session.png)

**An activity's page.** What your devices recorded, as charts of power, pace, heart
rate and altitude. When it carried out a key ride or run, the planned repeats stand on
the charts, and a table says what you held in each against its target. On a ride or a
run outdoors, the altitude is drawn over distance too, with the gradient, and each
climb is listed with its length, height gained and time. Press **Show the route** and
the route is drawn on a map you can zoom and move. Your positions are asked of
Intervals.icu at that press, go to your own browser and are not stored. The map's
pictures come from OpenStreetMap, which sees the area you look at. A ride or a run on a
virtual road such as Zwift's is drawn as a line, with no map.

![The recording of a long ride outdoors: power, heart rate and altitude over time, the altitude again over distance, the one climb shaded on both altitude charts, and a table with its length, height gained, gradient, time, heart rate and power](docs/images/activity-recording.png)

**How it went.** After a workout you say in a few taps how hard it was, from 1 to 10,
how it felt, and why when it went badly. You can add the carbohydrate you took and how
your gut felt. One answer touches the plan: a key session you rate 9 or 10 does not
count toward its next level. The page also shows the temperature and the altitude, and
you can mark a workout as hot or at altitude, which changes no number.

**Statistics.** What your training adds up to:

- **Fitness, fatigue and form** over time, all sports together or one at a time, and
  your thresholds over time.
- **Volume** by sport, week by week, beside what was planned. Strength is shown there as
  a log of what you did.
- **Intensity**: the time you trained at low, moderate and high intensity, against the
  aim of your methodology in the weeks it planned.
- **Sessions done as planned**, all of them or the key ones alone.
- **Benchmark rides**: an easy hour on the trainer at the same watts each time, so your
  heart rate can be compared over months. Start a series on Settings, and Generate
  plans the ride in your recovery weeks when there is room for it.
- **Power curve and pace curve**, over the last 90 days, the 90 before them and all
  time, each with a critical power or speed read from your best efforts. It is a
  reading, and changes no threshold and no plan.
- **Recovery signals**: HRV, resting heart rate and sleep against your usual range.
- **Heat and altitude**: the workouts marked hot or at altitude.

![The Statistics screen with fitness, fatigue and form over six months, with a choice of sport and period and today's values](docs/images/statistics-fitness.png)

![Intensity on Statistics: a bar for each of twelve weeks, split into low, moderate and high, with short lines where the methodology's aim divides it, and above them the shares done and planned this week, the aim and its range](docs/images/statistics-intensity.png)

**Your methodology.** You choose how you train, and can open what the methodology
holds: the shares of the week, the sessions, the progression, the rules, the phases,
and the published sources behind its numbers.

**In your language.** English, Brazilian Portuguese or Spanish, chosen on Settings.
Sessions sent to your watch take their names in the language you save.

**On a phone.** The screens fit a phone. The Calendar shows one week there.

<img src="docs/images/phone-planning.png" alt="The Planning screen at phone width, with the tab bar at the bottom" width="300">

## How it works

1. **Your history comes in from Intervals.icu.** Activities, their streams and your
   wellness days, which Intervals.icu already collects from Garmin, Zwift and Polar.
   A sync runs when you press Sync now, and a scheduled one can run every three
   hours. A workout that did not arrive can be added from its FIT file, the one your
   watch recorded. For the owner's account alone, that of whoever hosts the application,
   a scheduled fetch can also ask Garmin for the workouts, sleep, HRV and resting heart
   rate that Intervals.icu did not pass on, and for a workout that arrived without its
   recording.
2. **It works out where you stand.** Each activity's load, and from the loads your
   fitness, fatigue and form. It proposes an FTP from your rides, a threshold pace from
   your runs and a CSS from your pool swims. You confirm each threshold yourself: FTP,
   run threshold pace, swim CSS, and the threshold and maximum heart rate of each sport.
3. **It builds your next week.** Under the methodology you chose, in the windows of
   time you said you have on each day, toward your goal: an A, B or C event, a test
   of a threshold, a season of several, or a base when you have none.
4. **You change it.** By hand on Planning, or by asking the coach. Every change is
   previewed first and kept in the week's history, and can be undone while its days
   are still to come.
5. **It compares what you did with what was planned.** Each session is paired with
   the activity that carried it out. A scheduled job writes the weekly report at the
   week's end, and Planning can write it again. The next week you generate follows
   the weekly rules; the job itself generates no week and changes none.
6. **Publish sends it to your Intervals.icu calendar.** From there Intervals.icu
   passes bike workouts to Zwift and planned workouts to Garmin Connect and the
   watch, and Google Calendar can subscribe to it. A scheduled publish can also send
   the next 14 days once a day.

What has been seen so far: a trainer ride published this way appeared in Zwift and
in the Garmin Connect calendar. Garmin's upload reaches about one week ahead. Runs,
swims, bricks and Google Calendar have not been checked yet, and a range of paces
may show on some Garmin watches as a note rather than a target.

Some of what is newest has not been checked in real use. One real route, of a run, has
been seen, drawn as a line. Nobody has yet seen one on the map, a real FIT file uploaded, a workout fetched from Garmin or a
benchmark ride on Zwift. The numbers behind Fuel and the benchmark ride are defaults,
still marked as proposed. The Spanish and much of the Portuguese have not been read
through by a person.

## Why trust it

- **The numbers come from code.** Every derived number, the watts, paces and heart
  rates of a session, its load, the week's totals, your fitness, fatigue and form,
  is worked out by formulas that are tested.
- **They are compared with Intervals.icu's own.** The Statistics screen sets its
  loads, fitness, fatigue, normalized power and power curve next to what
  Intervals.icu computed for the same days and activities, and shows where they
  differ.
- **Every week is checked.** A generated week is checked against written rules
  before it is stored. A change you or the coach make that breaks a rule is shown
  with a warning, and you have the final say.
- **The rules propose; you confirm.** Every change of the weekly report names its
  rule, and so does every change Adapt the rest of this week proposes. Nothing
  changes until you confirm it, and no threshold is ever confirmed but by you.
  Readiness is decision support, not a medical judgment.
- **The coach explains and drafts; you decide.** The coach is a language model that
  reads your data through tools. It may draft a week's brief, choose a week's
  sessions, their days and their steps, or draft a change with the same commands as
  the editor, only inside limits the code checks, and the code works out every
  watt, pace, load and total in the draft. Nothing changes until you accept the
  draft. A number in its reply that the application did not give it is flagged beside
  the reply.
- **Four methodologies**, each a file with the published sources behind it:
  Polarized 80/20, Pyramidal, Norwegian and Long distance.
- **Bike, run and swim**, and bricks: two or three sessions in a row, on the days
  you pick.

The whole specification, with every decision and its reason, is public:
[docs/SPEC.md](docs/SPEC.md).

## What you need

- **An Intervals.icu account** with your training in it, and its personal API key.
- **Somewhere to run it.** A computer with Docker, or the free tiers of a host and a
  database, as [docs/deploy.md](docs/deploy.md) describes. The free host sleeps
  after 15 minutes without a visit, and the next visit waits about a minute while
  it wakes.
- **For the coach, optional:** an API key of the model provider, Anthropic, which
  you pay for by use. When you use the coach, your messages and the training data
  its tools read are sent to the model provider, what you said of a workout among it.
  The planner works without the coach.
- **For the fetch from Garmin, optional:** a personal API key from Garmin Connect, set
  on the server by whoever hosts the application. It works for the owner's account
  alone, as [docs/deploy.md](docs/deploy.md#the-fetch-from-garmin) explains.

## Try it in a minute

The demo shows every screen with a year of invented training. It needs no account,
no database and no login, only Node 24 and pnpm 10.

```bash
cd frontend
pnpm install
pnpm dev:mock
```

Then open <http://localhost:5174>.

## Run it for real

1. **Run it on your computer** with Docker:
   [docs/running-locally.md](docs/running-locally.md).
2. **Or deploy it** on the free tiers of Render and Neon:
   [docs/deploy.md](docs/deploy.md).
3. **Connect Intervals.icu** with your API key, on Settings or on the server, import
   your history, and set your thresholds, goal, availability and methodology:
   [docs/using-it.md](docs/using-it.md).
4. **Connect the coach**, if you want it: whoever hosts the application sets the
   provider and its key on the server, as [docs/coach.md](docs/coach.md) explains.
5. **Turn on the scheduled sync, publish and adaptation**, and the fetch from Garmin if
   you have its key, so your data comes in,
   your plan goes out and the weekly report is written with nobody pressing a
   button:
   [docs/deploy.md](docs/deploy.md#the-scheduled-sync).

## What it does not do yet

- **No sign-up.** Whoever hosts a copy can give other people an account
  ([docs/deploy.md](docs/deploy.md#more-than-one-account)), and each connects their own
  Intervals.icu with its API key. Nobody can make an account for themselves.
- **No threshold set by itself.** It proposes an FTP from your rides, a threshold pace
  from your runs and a CSS from your pool swims; only you confirm one.
- **No Garmin for every account.** The fetch from Garmin is the owner's alone. Anyone
  with an account can upload a FIT file.
- **No strength plan.** Strength is logged and never planned.
- **No calories.** Fuel is carbohydrate during a session and nothing more: no food
  diary, no deficit and no weight goal, now or later.
- **No map of virtual worlds.** The route of a ride on Zwift is a line alone.
- **No Google Calendar of its own.** Google Calendar can subscribe to your Intervals.icu
  calendar instead.

## For developers

- [docs/running-locally.md](docs/running-locally.md): run it locally.
- [docs/development.md](docs/development.md): the checks, the demo and its scenes,
  database migrations, the layout and the rules of this repository.
- [docs/using-it.md](docs/using-it.md): Intervals.icu, the history, files, duplicates,
  an activity's page, its numbers against Intervals.icu's, the profile, language,
  thresholds, goal, planning, fuel, publishing, what was done against what was planned,
  and Statistics.
- [docs/coach.md](docs/coach.md): the coach, turning it on, what it costs and what
  it sends.
- [docs/deploy.md](docs/deploy.md): the production image, Render and Neon, and the
  scheduled sync, publish, adaptation and fetch from Garmin.
- [docs/glossary.md](docs/glossary.md): the terms of the application in English,
  Brazilian Portuguese and Spanish.
- [docs/SPEC.md](docs/SPEC.md): the specification, the source of truth.

## Licence

Source available under the [PolyForm Noncommercial License 1.0.0](LICENSE.md): free
to run, change and share for personal, noncommercial use. Not for commercial use.
