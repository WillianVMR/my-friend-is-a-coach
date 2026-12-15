# my-friend-is-a-coach

Tool to help nerd Athletes get faster.

It reads your training from Intervals.icu, works out where your fitness stands, and
plans your next week of bike, run and swim sessions under the methodology you
choose, in the time you say you have.

![The Planning screen with a generated week: its phase, target and planned load, the time and load of each sport, then the sessions day by day, each with its sport, start, length, load and why it is there](docs/images/planning-week.png)

## What you get

Every screenshot on this page shows invented training from the built-in demo, which
marks some of its invented text "Made-up". None of it is a real athlete's.

**Planning.** Generate makes the coming week for you (above): its target load, the
time and load of each sport, and the sessions day by day, each with its start,
length, load and why it is there. You can change any session by hand, and see what
a change does to the week before you apply it.

The outline of the plan shows its phases and their weeks, from now to your goal.

![The outline of the plan: its phases and their weeks toward the goal](docs/images/planning-outline.png)

**The coach.** A panel on every screen where you talk about your training. It reads
your data and explains it, and when you ask, it drafts a week's brief or writes the
week's sessions for you to accept. You can attach a planned session or a done
activity to your message to ask about that one.

![Planning with the coach's panel open beside the week: the athlete's message with a planned run attached, and the coach's card of sessions for the week, with its reason, what it takes away, the session it wrote and the week's totals](docs/images/coach-draft.png)

**The Calendar.** What you planned next to what you did, a month at a time, with
each week's planned time and load beside the done.

![The Calendar showing a month: done activities with their time and load, a copy set aside, flagged recordings, and the coming week's planned sessions in dashed boxes. Beside each week, its time, load, fitness, fatigue and form, and for the planned week its intensity against the methodology's aim](docs/images/calendar-month.png)

**A session's page.** The steps of a planned session with their targets, in watts,
pace or heart rate, and the workout text that is sent to Intervals.icu.

![The page of a planned ride, Long intervals: its length, planned load and key-session mark, the FTP and LTHR behind its targets, and its steps with watts and percent of FTP](docs/images/planned-session.png)

**Statistics.** Fitness, fatigue and form over time, all sports together or one at a
time; your thresholds over time; your power curve over the last 90 days, the 90
before them and all time.

![The Statistics screen with fitness, fatigue and form over six months, with a choice of sport and period and today's values](docs/images/statistics-fitness.png)

**Your methodology.** You choose how you train, and can open what the methodology
holds: the shares of the week, the sessions, the progression, the rules, the phases,
and the published sources behind its numbers.

**On a phone.** The screens fit a phone. The Calendar shows one week there.

<img src="docs/images/phone-planning.png" alt="The Planning screen at phone width, with the tab bar at the bottom" width="300">

## How it works

1. **Your history comes in from Intervals.icu.** Activities, their streams and your
   wellness days, which Intervals.icu already collects from Garmin, Zwift and Polar.
   A sync runs when you press Sync now, and a scheduled one can run every three
   hours.
2. **It works out where you stand.** Each activity's load, and from the loads your
   fitness, fatigue and form. It proposes an FTP from your rides. You confirm each
   threshold yourself: FTP, run threshold pace, swim CSS, and the threshold and
   maximum heart rate of each sport.
3. **It builds your next week.** Under the methodology you chose, in the windows of
   time you said you have on each day, toward your goal: an A, B or C event, a test
   of a threshold, a season of several, or a base when you have none.
4. **You change it.** By hand on Planning, or by asking the coach. Every change is
   previewed first and kept in the week's history, and can be undone while its days
   are still to come.
5. **Publish sends it to your Intervals.icu calendar.** From there Intervals.icu
   passes bike workouts to Zwift and planned workouts to Garmin Connect and the
   watch, and Google Calendar can subscribe to it. A scheduled publish can also send
   the next 14 days once a day.

What has been seen so far: a trainer ride published this way appeared in Zwift and
in the Garmin Connect calendar. Garmin's upload reaches about one week ahead. Runs,
swims, bricks and Google Calendar have not been checked yet, and a range of paces
may show on some Garmin watches as a note rather than a target.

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
- **The coach explains and drafts; you decide.** The coach is a language model that
  reads your data through tools. It may draft a week's brief, or choose a week's
  sessions, their days and their steps, only inside limits the code checks, and the
  code works out every watt, pace, load and total in the draft. Nothing changes
  until you accept the draft. A number in its reply that the application did not
  give it is flagged beside the reply.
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
  its tools read are sent to the model provider. The planner works without the
  coach.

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
3. **Connect Intervals.icu** with your API key, import your history, and set your
   thresholds, goal, availability and methodology:
   [docs/using-it.md](docs/using-it.md).
4. **Connect the coach**, if you want it: whoever hosts the application sets the
   provider and its key on the server, as [docs/coach.md](docs/coach.md) explains.
5. **Turn on the scheduled sync and publish**, so your data comes in and your plan
   goes out with nobody pressing a button:
   [docs/deploy.md](docs/deploy.md#the-scheduled-sync).

## What it does not do yet

- **One athlete per copy.** There is one login and no sign-up: each athlete runs a
  copy of their own.
- **It does not yet compare what you did with what was planned,** or adjust the
  next week from it. That is planned for the next stage.
- **It does not yet read your recovery,** sleep, HRV and resting heart rate, into
  the plan. That is planned for the next stage too.
- **Later:** finding your thresholds from your training by itself, a race-day plan,
  and a Google Calendar of its own.

## For developers

- [docs/running-locally.md](docs/running-locally.md): run it locally.
- [docs/development.md](docs/development.md): the checks, the demo and its scenes,
  database migrations, the layout and the rules of this repository.
- [docs/using-it.md](docs/using-it.md): Intervals.icu, the history, duplicates, its
  numbers against Intervals.icu's, the profile, thresholds, goal, planning and
  publishing.
- [docs/coach.md](docs/coach.md): the coach, turning it on, what it costs and what
  it sends.
- [docs/deploy.md](docs/deploy.md): the production image, Render and Neon, and the
  scheduled sync and publish.
- [docs/SPEC.md](docs/SPEC.md): the specification, the source of truth.

## Licence

Source available under the [PolyForm Noncommercial License 1.0.0](LICENSE.md): free
to run, change and share for personal, noncommercial use. Not for commercial use.
