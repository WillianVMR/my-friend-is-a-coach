# My Friend Is a Coach — Application Specification

| | |
|---|---|
| **Status** | Draft v0.1 |
| **Date** | 2026-11-29 |
| **Scope** | Single-athlete version (v1), built to grow into multi-user |

This document specifies a training engine for triathletes and single-sport endurance
athletes. It reads the athlete's data, estimates current fitness in each sport, and
generates the next week of workouts under a training methodology the athlete chooses.

Statements about third-party services (Intervals.icu, Garmin, Google, hosting providers)
were checked on 2026-11-29. Where the source was a forum post or a third-party
comparison, the statement is marked **Verify** and must be confirmed by a real test
before the code depends on it. Sources are listed in [Appendix B](#appendix-b-references).

## Contents

1. [Overview and scope](#1-overview-and-scope)
2. [Decision log](#2-decision-log)
3. [User inputs](#3-user-inputs)
4. [The application: screens and flows](#4-the-application-screens-and-flows)
5. [Architecture and infrastructure](#5-architecture-and-infrastructure)
6. [Data model](#6-data-model)
7. [Ingestion](#7-ingestion)
8. [Athlete model](#8-athlete-model)
9. [Methodologies](#9-methodologies)
10. [Planner](#10-planner)
11. [Plan validation](#11-plan-validation)
12. [Plan editing and history](#12-plan-editing-and-history)
13. [Weekly adaptation](#13-weekly-adaptation)
14. [Publishing and destinations](#14-publishing-and-destinations)
15. [Conversation layer](#15-conversation-layer)
16. [API](#16-api)
17. [Stages and acceptance criteria](#17-stages-and-acceptance-criteria)
18. [Risks and open items](#18-risks-and-open-items)

- [Appendix A. Glossary](#appendix-a-glossary)
- [Appendix B. References](#appendix-b-references)

---

## 1. Overview and scope

### 1.1 What the system does

1. **Ingests** activities and health data from Intervals.icu, which already aggregates
   Garmin, Zwift and Polar.
2. **Models the athlete**: thresholds per sport (bike FTP, run threshold pace, swim
   CSS), training load, fitness, fatigue, form and recovery signals.
3. **Plans** training from the athlete's goals, availability and chosen methodology:
   a periodized outline, then a detailed week with per-step targets.
4. **Validates** every plan against the methodology's rules.
5. **Adapts** each week by comparing planned with executed training.
6. **Publishes** workouts to the Intervals.icu calendar, from where they reach Zwift,
   the Garmin watch and Google Calendar.
7. **Presents** all of this in a web application: calendar, planning with manual and
   chat-based editing, statistics, and settings.

### 1.2 Who it is for

Version 1 has exactly one user: the author, a developer and triathlete with a long
competitive swimming background and more recent cycling and running. Every record is
tied to an athlete from day one so that multi-user support later is an addition, not
a rewrite.

### 1.3 Project goals

- Learn by building: LLMs, backend, data, frontend.
- Possibly become a product or a portfolio piece.

### 1.4 Constraints

- **Zero budget for the infrastructure.** No hardware purchases and no paid hosting,
  database or other service. The one paid thing is the model's API for the coach
  (15), paid from the athlete's own credits, asked only when the athlete sends the
  coach a message, and under a daily ceiling of turns (decided by the athlete on
  2026-12-08: the zero budget was meant for the infrastructure).
- **Available equipment:** Garmin Fenix 6 (GPS pace, swim splits and strokes, sleep,
  resting HR, overnight HRV), Elite Direto smart trainer with built-in power meter
  (used with Zwift), Polar arm HR sensor (used on Zwift). No power meter on the road
  bike, no lactate meter.
- **Public repository.** No secrets, personal data or health data may be committed.

### 1.5 Non-goals for v1

- Sending workouts directly to Garmin. Direct push requires Garmin's business developer
  program; workouts reach the watch through Intervals.icu instead (section 14).
- User registration and multiple accounts.
- Lactate-based prescription. The Norwegian methodology is approximated with power,
  pace and heart rate.
- Two-way sync with the Intervals.icu calendar. The application is the source of truth
  for the plan.
- A native mobile app. The web application is responsive.
- Strength training, nutrition and race-day fueling plans.
- Medical advice. Recovery signals are decision support only.

---

## 2. Decision log

| # | Topic | Decision | Rationale |
|---|---|---|---|
| D1 | Where numbers come from | Deterministic code (rules and formulas). Since the week brief of stage 3 (decided by the athlete on 2026-12-08), a week's brief may choose, inside limits the code checks, the week's load, the split between the sports, the bricks, the sports by day, the key sessions and their levels and the long sessions' lengths; every target and every step stays the code's (10.2, "The week brief as built") | Testable, auditable, reproducible |
| D2 | Role of the LLM | Conversation only: explain, negotiate changes, summarize | The LLM never writes a training number; a number in a reply that nothing the model was shown supports is shown with a warning (15.2, 15.4) |
| D3 | Bike prescription | Key power sessions on the trainer; outdoor rides by HR zone | Only the trainer measures power |
| D4 | Data hub | Intervals.icu for both input and output | One integration covers Garmin, Zwift and Polar |
| D5 | Users | Single user, all data athlete-scoped | Simple now, cheap to extend |
| D6 | Languages | Python backend; TypeScript + React frontend | Best data and LLM ecosystem; chosen by the author |
| D7 | Backend libraries | FastAPI, SQLAlchemy, Alembic, Pydantic, pytest, Hypothesis; `anthropic` for the coach's provider (5.2, step C1 of the coach) | *Proposed, open to change*; `anthropic` approved by the athlete on 2026-12-08 |
| D8 | Hosting | Free cloud tier from the start | Always reachable, can receive webhooks |
| D9 | Database | PostgreSQL from the start | Closer to a real product backend |
| D10 | LLM provider | Provider-neutral contract and a loop of our own, with a thin adapter per provider on its official library; Claude's API first, `claude-opus-5-5` at medium effort, both settings (15.5). Chosen by the athlete on 2026-12-08 | The quality of the reasoning matters more than the cost for a coach asked a few times a day; the API is paid from the athlete's own credits, since the zero budget is for the infrastructure (1.4); the contract keeps another provider possible, since options change quickly |
| D11 | Goals | User-defined; all four types supported (section 3.2) | Nothing about the target is hard-coded |
| D12 | Availability | Time windows per weekday, plus date overrides | Needed for scheduling and calendar events |
| D13 | Methodology format | YAML data validated by schema + named Python primitives | Files stay declarative and comparable |
| D14 | Plan validation | Invariants + property-based tests + reviewed reference weeks | Broad coverage plus regression safety |
| D15 | Edits that break a rule | Warn and allow | The athlete has the final say |
| D16 | Source of truth | The application; one-way publish; outside edits flagged | Avoids conflict resolution |
| D17 | Chat-driven changes | Preview, then explicit confirmation | No silent changes to the plan |
| D18 | Layout | Responsive: full calendar on desktop, week view on phone | Used on both |
| D19 | Google Calendar | Intervals.icu calendar export now; own API integration later | Works without code in stage 2 |
| D20 | Garmin watch | Intervals.icu "Upload planned workouts" | No Garmin business program needed |
| D21 | Deployable unit | One service: the API also serves the built frontend | Same origin, one deploy, simple auth |
| D22 | Spec language | English | Chosen by the author |

---

## 3. User inputs

Nothing about the athlete's target is fixed in code. Everything in this section is
entered in the application (Settings screen, section 4.4).

### 3.1 Athlete profile

- Time zone (default `America/Sao_Paulo`) and units (metric).
- Sports practiced: any subset of bike, run, swim.
- Thresholds per sport. Each can be entered by hand, imported from Intervals.icu, or
  accepted from an estimate proposed by the athlete model (section 8). A threshold
  never changes without the athlete confirming it.
- Heart-rate anchors: maximum HR and lactate-threshold HR (LTHR) per sport.

**Built so far** (stage 2): the bike's FTP, LTHR and maximum heart rate.

- **The FTP is the trainer's.** Power is only prescribed on the trainer (D3), so
  the bike has one FTP here and it is the one for indoor rides. Intervals.icu
  keeps an FTP for the trainer apart from the one for the road; where it holds
  one, that is the one it is asked for.
- **Where a value comes from.** It is typed, taken from what Intervals.icu's
  sport settings hold at that moment (7.1), or, for the FTP alone, the estimate
  of the athlete model (8.2). Whatever the source, a value holds only once the
  athlete confirms it: what Intervals.icu holds and what the model estimates are
  shown as something to confirm and are stored nowhere.
- **A value claimed as our estimate is held to it.** The server works the
  estimate out again in the same transaction, and refuses the value unless it is
  the estimate at that moment, in whole watts (16). The claim says "this is our
  estimate now", whatever the estimate makes of the FTP in force. A value typed
  over the estimate counts as typed.
  - The first day is the athlete's statement, like for any value: an estimate may
    be confirmed to hold from an earlier day. It is always the estimate of the 90
    days that end today, whatever that day is.
- **A candidate, or a proposal.** While no FTP is confirmed, the estimate is a
  candidate for the first one, next to what Intervals.icu holds and a value typed
  by hand. Nothing is called proposed then, because nothing holds to measure
  against. Once an FTP holds, the estimate is proposed only when it stands above
  it (8.2).
- **From a day.** A confirmed value holds from a day on the athlete's calendar:
  today, or an earlier day the athlete names, never a day to come. The value
  that holds on a day is the one with the latest first day not after it.
- **Nothing is edited.** Every confirmation is kept (6). A correction is one more
  confirmation for the same first day, and of several for one day the one
  confirmed last holds. A value that already holds on its first day would change
  no day, so confirming it again writes nothing, and the value keeps the source
  it was first confirmed with.
- **What a value can be.** A whole number inside wide bounds, which are defaults:
  50 to 600 W for the FTP, 80 to 220 beats per minute for the LTHR, 100 to 240
  for the maximum heart rate. They catch a slip of the finger and judge nobody's
  fitness. The LTHR has to be below the maximum heart rate as the two hold on
  that day. A value that cannot be is refused in a fixed sentence, which holds
  no value of the athlete's.
- **What reads them.** The FTP is read by the load of a ride, which is worked
  out with the FTP that holds on the ride's day (8.5). A confirmed FTP reaches
  the loads and the daily series before the confirmation answers (16). Since
  step 11 of stage 2 the plan reads the FTP and the LTHR that hold on the Monday
  of the week it generates (10.2, "The plan as built"); a plan already stored
  keeps the ones it was made with (12.1). Nothing reads the maximum heart rate
  before stage 3, and no load reads the LTHR before heart-rate load is built
  there. Since step 4 of stage 3 (2026-12-07) the heart-rate load of an outdoor
  ride and of any activity of another sport reads the bike's LTHR and maximum
  heart rate, and confirming either rebuilds the loads (below, 8.5).

**Built in step 1 of stage 3** (2026-12-05): the rest of the profile, read and set
with `GET/PUT /athlete` (16) and shown in the Profile section of Settings (4.4). The
four points below were decided by the athlete on 2026-12-05 (step 1 of stage 3),
and closed R27 and R28.

- **The time zone is shown, not set here.** The sync copies it from Intervals.icu's
  profile at each sync, as before, and an athlete a sync creates from a profile
  without one gets the default above. No route sets it: `PUT /athlete` refuses a
  body that names it. Settings shows it and says that it is changed in
  Intervals.icu.
- **Units are metric and are not collected.** No field, no column, no setting.
- **The sports practiced** are any of bike, run and swim, at least one. They start
  as the bike alone, for the athlete stored before the step and for one a sync
  creates. A save takes effect at once and is just the new set: no history is
  kept. A sync leaves them as they are. They are stored and answered in the order
  bike, run, swim, and the same set sent again, in any order, writes nothing (a
  ruling of step 1 of stage 3).
- **Generate plans the sports practiced.** Since step 9 of stage 3 (17) the
  planner can plan any set of the three sports, given as an input of a week and of
  a plan (`WeekInputs.sports`, `PlanInputs.sports`, the bike alone by default), and
  it never reads the profile itself. Since step 10 of stage 3 Generate passes the
  profile's sports, whatever the event, and the base names them (3.2; decided by
  the athlete on 2026-12-07). A sport practiced that no window of the week allows
  is missing, and Generate refuses (4.4, 10.2). Settings says "Generate plans the
  sports ticked here." under the boxes of the sports.

**Built in step 2 of stage 3** (2026-12-06): the run's and the swim's thresholds,
confirmed like the bike's, by the same rules as above: from a day, never edited, a
source on each, a fixed sentence for a refusal. Read and confirmed with the routes
of 16 and shown on Settings (4.4). The points below were decided by the athlete on
2026-12-06 (step 2 of stage 3) unless they say they are a ruling of step 2 of
stage 3.

- **Seven thresholds,** each a sport and a kind, in this order: the bike's FTP,
  LTHR and maximum heart rate; the run's threshold pace, LTHR and maximum heart
  rate; the swim's CSS. Nothing else is a threshold: the run has no FTP, and the
  swim has no heart rates, because a swim is prescribed by pace only (8.4).
  Step 4 of stage 3 gave the swim an LTHR and a maximum heart rate, for the
  heart-rate load of a swim: nine thresholds since (below).
- **Units.** The run's threshold pace is stored in whole seconds per kilometre
  (4:05/km is 245), the swim's CSS in seconds per 100 m, whole or on a half second
  (1:40.5/100 m is 100.5), because test times can give a half (8.4). Metric only.
  These are the units of the plan's snapshot (10.2), so Generate reads them as
  they are stored (since step 10 of stage 3).
- **A pace is typed as text,** like `4:05`, and read by the server, never by the
  screen. Minutes, a colon and two digits of seconds; a CSS may end in `.5`. A
  leading zero on the minutes is taken (`04:05`), spaces around the text are left
  out, and anything else is refused in a fixed sentence that says how a pace is
  written (rulings of step 2 of stage 3, 16).
- **What a value can be.** A threshold pace from 2:30 to 10:00 per kilometre (150
  to 600 seconds), a CSS from 0:50 to 5:00 per 100 m (50 to 300), the run's LTHR
  from 80 to 220 beats per minute and its maximum heart rate from 100 to 240, as
  the bike's. Wide, like the bike's bounds: they catch a slip of the finger.
- **The run's heart rates are its own.** They start empty, and the run's LTHR has
  to be below the run's maximum heart rate as the two hold on that day; neither is
  held against the bike's. The bike's are untouched, and everything that reads
  "the LTHR" or "the FTP", the plan and the loads, still reads the bike's. A test
  holds that a plan and a ride's load read nothing confirmed for another sport.
  Since step 4 of stage 3 the heart-rate load of a run reads the run's LTHR and
  maximum heart rate (8.5); the plan still reads the bike's LTHR alone.
- **Where a run or swim value comes from.** It is typed, taken from what
  Intervals.icu's sport settings hold (7.1), or, for the CSS, worked out from a
  400 m and a 200 m test time (8.4). The CSS of test times is put into the form
  and confirmed with its day like a value typed, and is stored with the source
  `manual` (a ruling of step 2 of stage 3). The test times are not kept. There is
  no estimate of ours for the run or the swim: the source `estimated` stays the
  bike's FTP's alone, and the proposal from critical speed (8.3) is not built.
- **A sport not practiced keeps its values.** Settings shows the run's and the
  swim's thresholds only for a sport the profile names; the bike's always (a
  ruling of step 2 of stage 3, kept when Generate came to read the profile's
  sports in step 10).
- **What reads them.** As built in step 2, a run or swim confirmation rebuilt no
  load (`loads_changed` was 0): their loads were step 3 of stage 3, and reading
  them into a plan step 10. Only the bike's FTP rebuilt the loads.
  - **Since step 3 of stage 3** (2026-12-07) the run's threshold pace and the
    swim's CSS are what a run's and a swim's load of ours are worked out with
    (8.5), and confirming either rebuilds the loads and the daily series before
    the answer, as the bike's FTP does (16; decided by the athlete with the
    step's plan on 2026-12-07). A run's or a swim's load of ours is brought to
    the daily series only from the first day of the athlete's own value on
    (8.9). The run's LTHR and maximum heart rate still rebuilt nothing then.
  - **Since step 10 of stage 3** (2026-12-07) Generate reads the run's threshold
    pace for a plan with the run and the swim's CSS for a plan with the swim, as
    they hold on the Monday of the week it makes, into the plan's snapshot (10.2).
    No run heart rate is read into a plan, and no maximum heart rate.
  - **Since step 4 of stage 3** (2026-12-07) every LTHR and maximum heart rate is
    read by the heart-rate loads, and confirming any of them rebuilds the loads
    (below).
- **No migration.** The `threshold` table already took these sports and kinds (6).

**Built in step 4 of stage 3** (2026-12-07): the swim's heart rates and the
weighting of the heart-rate load, for our own heart-rate load (8.5). The points
below were decided by the athlete with the step's plan on 2026-12-07 (step 4 of
stage 3) unless they say they are a ruling of step 4 of stage 3.

- **Nine thresholds,** in this order: the bike's FTP, LTHR and maximum heart rate;
  the run's threshold pace, LTHR and maximum heart rate; the swim's CSS, LTHR and
  maximum heart rate. This reverses step 2's "the swim has no heart rates" (above):
  a swim is still prescribed by pace only, and its heart rates are for its
  heart-rate load. The run and the swim have no FTP.
- **The swim's heart rates are confirmed as the run's are:** they start empty, take
  the same bounds, an LTHR from 80 to 220 beats per minute and a maximum heart rate
  from 100 to 240, and the swim's LTHR has to be below the swim's maximum heart rate
  as the two hold on that day, held against each other alone, never against the
  bike's or the run's. They are offered from Intervals.icu's group of swims (7.1).
  No plan reads them.
- **What reads the heart rates.** The heart-rate load (8.5): an outdoor ride (a ride
  without measured power) and any activity of another sport read the bike's LTHR
  and maximum heart rate, a run the run's, a swim the swim's. A heart-rate load of
  ours counts only once both of the athlete's hold on the activity's day. The
  plan's reading is unchanged: the bike's LTHR, and no maximum heart rate.
- **Confirming any threshold reaches the loads.** An LTHR or a maximum heart rate,
  of any sport, rebuilds the loads and then the daily series before the answer,
  which counts them in `loads_changed` (16), as an FTP does. This reverses what
  step 2 and step 3 left, that a heart rate rebuilds nothing.
- **The heart-rate weighting** is part of the profile (`hr_weighting`): one of the
  two published constants of the heart-rate load, 1.67 and 1.92, or none, which it
  starts as. It is stored in the database, on the athlete's row (6), set with
  `PUT /athlete` and shown in the Profile section of Settings (4.4, 16). Until it is
  set, no heart-rate load of ours is worked out (8.5).
- **Saving the profile reaches the loads.** A save rebuilds the loads and then the
  daily series before it answers, on every save, whether the weighting changed or
  not, so sending it again finishes a first attempt that was cut after the
  weighting was stored (a ruling of step 4 of stage 3). The answer says nothing of
  the loads.
- **The weighting is always sent** with the sports, null for none, as a number and
  never as text; anything but the two constants or null is refused with the
  framework's 422, whose entry says "the heart-rate weighting is 1.67, 1.92 or
  none" (rulings of step 4 of stage 3, 16).
- **Migration 0020** adds `hr_weighting` to the athlete's row (6). The `threshold`
  table already took the swim's two kinds, with no change.

### 3.2 Goals

| Type | Fields | Example |
|---|---|---|
| `event` | discipline, distances, date, priority (A/B/C), optional target time | Olympic triathlon on 2027-04-18, priority A |
| `marker` | sport, marker (FTP, run threshold pace, CSS), optional target value, optional deadline | Raise FTP, no deadline |
| `base` | sports, no date | Structured training with no event in sight |

- **Disciplines for `event`:** triathlon (sprint, Olympic, 70.3, full distance, or
  custom distances per leg), or a single sport (cycling, running, swimming) with a
  distance or duration.
- **Season:** any number of `event` goals may coexist. Priority decides how the plan
  treats each one: A events get a full taper, B events a short one, C events are
  trained through.
- **Conflicts** are reported, not silently resolved. Example: two A events closer
  together than the minimum taper-plus-rebuild span.
- A plan always has at least one goal. With no goal set, the default is `base` on all
  practiced sports.

**Built so far** (stage 2, decided and built on 2026-12-02): an `event` of one
discipline, cycling, and the `base`.

- **What an event is.** A name, a day, a distance, a duration or both, and a
  priority, A, B or C, which is A when none is said. A cycling event trains the
  bike; the server says so, the athlete does not. Triathlon, the other single
  sports and `marker` goals are not built. No target time is asked for: the
  column is kept for later (6).
- **One event at a time.** In stage 2 at most one event is in force; seasons of
  several events are stage 3 (17). While one is in force, another is refused with
  a sentence that says to change it or set it aside first. The event in force
  sent again, the same in every field (the name without the spaces around it, the
  day, the distance to the metre, the duration to the minute, the priority), is
  not another: it writes nothing, so sending it twice is safe.
- **The base is worked out when read.** With no event in force the goal is the
  base: structured training with no event in sight. It is never stored and has no
  row. In stage 2 its sport was the bike, the one sport of stage 2. Since step 10
  of stage 3 it names the sports of the athlete's profile (3.1), in the order
  bike, run, swim, which are the sports Generate plans (decided by the athlete on
  2026-12-07).
- **In force, past or set aside.** What is stored is one of two statuses, active
  or set aside. Whether an event is past is the server's verdict when read, from
  its day and today on the athlete's calendar: an active event is past from the
  day after its day. On its own day it is still in force, because that is the day
  it was trained for. A set-aside event is said to be set aside whether its day
  has passed or not. Nothing has to write "past" at midnight, so nothing can
  forget to.
- **Nothing deletes a goal.** An event that no longer holds is set aside, and
  stays on record. It can be taken back while its day is still to come, today
  included, and no other event is in force. Once its day has passed, an event,
  set aside or not, can be neither changed nor taken back.
- **Changed in place.** An event is changed where it is stored, and no earlier
  version of it is kept. So a plan cannot learn afterwards what the goal was when
  it was made: it keeps a copy of the inputs it read (6, `plan.parameters`).
- **What an event can be.** Bounds that catch a slip of the finger and judge
  nobody's plans: a name of 1 to 80 characters, not counting the spaces around
  it; a day from today to 730 days ahead, both included; a distance from 1 to
  1,000 km as sent, before it is kept in whole metres; a duration written as
  hours and minutes, like 5:30, from 0:10 to 48:00. Today is the athlete's: the
  day where the athlete lives, whatever the date in UTC. The first fault in this
  order is refused with its fixed sentence, which holds no value of the athlete's
  (16):
  1. "An event needs a name"; "An event's name can have at most 80 characters".
  2. "An event cannot be on a day that has passed".
  3. "An event can be at most two years ahead".
  4. "An event needs a distance or a duration".
  5. "The distance has to be between 1 and 1,000 km", also for a distance that is
     not a number.
  6. "A duration is written as hours and minutes, like 5:30".
  7. "The duration has to be between 0:10 and 48:00".
- **What reads it.** Generate, since step 11 of stage 2 (10.2, "The plan as
  built"). It reads the event in force today. An A event whose day is not before
  the Monday of the week generated is the event the outline counts back from;
  one whose day is before that Monday, such as an event later this week when
  Generate makes the next, counts as none (a ruling of step 11, to review). A
  past event and one set aside are not in force, so they count as none too. The
  base needs no row: without an event the plan is eight weeks of base. A goal is
  never among what Generate misses (4.4).
- **B and C events** (decided by the athlete on 2026-12-03) are not handled before
  stage 3: no short taper and no key session given up. In stage 2 the event's day
  gets no session, because whatever builds the week gives that day no windows, and
  nothing else changes (10.2). As built in step 11: when the day of the B or C
  event in force falls in the week generated, Generate gives that day no windows,
  and the plan has no event (a ruling of step 11, to review).
- **How long the taper is** (decided by the athlete on 2026-12-03, step 9 of
  stage 2, R26): the methodology file's taper rules, two weeks in the Polarized
  file (9.3). The event's duration is not read. When the plan has fewer weeks
  than the taper, the event's own week counted, the taper takes them all and
  keeps its last weeks (10.2).

### 3.3 Availability

Availability is a weekly template of time windows, with overrides for specific dates.

```json
{
  "weekly_template": {
    "mon": [{"start": "06:00", "end": "07:15", "sports": ["swim"]}],
    "tue": [{"start": "06:00", "end": "07:30"}, {"start": "18:30", "end": "19:30"}],
    "wed": [{"start": "06:00", "end": "07:15", "sports": ["swim"]}],
    "thu": [{"start": "18:30", "end": "20:00"}],
    "fri": [],
    "sat": [{"start": "07:00", "end": "11:00"}],
    "sun": [{"start": "07:00", "end": "09:30"}]
  },
  "overrides": [
    {"date": "2027-01-14", "windows": []},
    {"date": "2027-01-16", "windows": [{"start": "08:00", "end": "09:00"}]}
  ],
  "max_sessions_per_day": 2,
  "weekly_hours": {"min": 6, "max": 10}
}
```

The example shows the design, not the API. What is built is below, and the bodies
of its routes are in 16: the week and the single days have routes of their own, and
the weekly hours have a most and no least.

- A window may restrict which sports fit in it (pool opening hours, for example). A
  window with no `sports` field accepts any sport.
- An override with an empty list marks the day as unavailable.
- A window holds one session (decided on 2026-12-02). So two sessions on one day
  need two windows, and how many sessions a day holds is also bound by the limits
  below. The one exception is the legs of one brick, which share their window back
  to back (3.4, 10.3; the brick step of stage 3, as the athlete decided on
  2026-12-07).
- `weekly_hours` is optional. Without it, the sum of the windows is the upper limit.

**Built so far** (stage 2, decided and built on 2026-12-02): the weekly template, its
limits and the single days.

- **A window** is a stretch of one day on the athlete's own clock, to the minute.
  Its times are kept without a time zone and never converted: the athlete's week
  is told in the hours of their own day. It ends after it starts, on the same day,
  so a window across midnight is refused, and the latest it can end is 23:59. It
  is at least 15 minutes long, 15 included. It may touch another, one ending when
  the next starts, and not overlap it; two with the same start overlap. A day has
  at most 4 windows. A window may name sports out of bike, run and swim, each once,
  and is answered with them in that order; naming none means any sport, and a list
  that names none is refused.
- **The week is saved whole.** One write holds the seven days and the limits, and
  replaces what is stored: a window stored and not sent is removed. Only what
  differs is written. A window is known by its day and its start, so one whose end
  or sports changed is changed in place, and the same week twice writes nothing.
- **The limits.** At most 1 or 2 sessions a day, 2 until the athlete says
  otherwise. Optionally, a most of weekly hours, in half hours from 1 to 40; without
  it the windows are the limit. A least of weekly hours is not collected (R29).
- **What a week can be.** The days are judged from Monday on, and the first fault
  is refused with a fixed sentence that names its day ("On Tuesday, two windows
  overlap"). Within a day, in this order: "a day can have at most 4 windows"; then
  each window in the order sent, "a window has to end after it starts", "a window
  has to be at least 15 minutes long", "a window that names sports has to name at
  least one"; then "two windows overlap", judged on the windows by start. After
  the seven days: "The weekly hours have to be between 1 and 40, in half hours",
  also for hours that are not a number.
- **What the windows add up to** in a week is the server's, in its answer: the
  screen adds nothing up.
- **Single days** (the overrides above). A day of the calendar may have windows of
  its own in place of its weekday's, set one day at a time, from today to 365 days
  ahead, both included. Its windows follow the rules of the template's, and no
  window means the athlete is not available that day. Setting a day replaces what
  it had, and the same windows again, in any order, write nothing. A day is given
  back to the week by removing it. A day that has passed is on record: it stays
  stored, is no longer listed, and can be neither set nor given back. Nothing but
  the athlete removes a day: no sync, job or read does.
  - Setting a day is refused, in this order: "A day that has passed cannot be
    changed" for a day before today; "A day can be set at most 365 days ahead"
    after the last day; then the window rules above, said on their own ("Two
    windows overlap").
  - Giving a day back is refused only for a day before today, with the same first
    sentence. Any other day without windows of its own, past the last day
    included, has nothing to give back: it changes nothing and is no fault, so
    giving a day back twice is safe.
- **For the planner** (decided on 2026-12-02, for steps 9 and 10 of stage 2):
  - A window holds one session (above), but for the legs of one brick (since the
    brick step of stage 3).
  - Of the three limits on the sessions of a day, the athlete's here, the
    methodology's (`max_sessions_per_day`, 9.3) and the default of 10.4, the
    lowest holds.
  - The rest day is a wish, not an invariant (3.4).
  - As built in step 10 (10.2, 10.3): a session starts when its window starts, and
    a window that holds a key session holds nothing else. A day holds at most the
    lowest of the three limits, key sessions and easy rides together. Only the
    windows of the days the week plans are read: the event's day and the days
    after it are not planned in the event's week (10.2). The day of a B or C event
    gets no windows from whatever builds the week (3.2).
- **What reads it.** Generate, since step 11 of stage 2 (10.2, "The plan as
  built"). The ceilings of the phases read the weekly template. The week
  generated reads, for each of its seven days, the windows that hold on it: the
  day's own when it is a single day stored from today on, none meaning
  unavailable, and otherwise its weekday's in the template (`windows_on`); the
  day of a B or C event gets none (3.2). That Generate reads them so is a ruling
  of step 11, to review, on rules the athlete decided on 2026-12-03. The limits
  are read as stored, the defaults included. Whether any window of the template
  allows the bike is one of the things Generate misses (4.4).

### 3.4 Methodology and preferences

- One methodology per plan, chosen from the installed files (section 9).
- Preferences: preferred day for the long ride and the long run, preferred rest day,
  whether easy rides default to the trainer or outdoors, and the days of the bricks.

**Built so far** (stage 2, decided and built on 2026-12-02): three preferences,
and the methodology chosen (below). Step 8 of stage 3 added a fourth, the day of
the long run, and the brick step of stage 3 a fifth, the brick days.

- The day of the long ride and the rest day, each a weekday or no preference, which
  is how both start. The two cannot be the same day, which is refused with the
  fixed sentence "The long ride and the rest day cannot be the same day".
- Where easy rides are done, on the trainer or outdoors: on the trainer until the
  athlete says otherwise (10.5).
- **The day of the long run** (step 8 of stage 3, built on 2026-12-07; the athlete
  approved the step's plan as written that day): a weekday or no preference, which
  is how it starts, kept as `planning_setting.long_run_day` (6). The days are
  checked in this order, and the first that fails is refused with its fixed
  sentence: the long ride and the rest day on one day, "The long ride and the rest
  day cannot be the same day"; the long run on the rest day, "The long run and the
  rest day cannot be the same day"; the long run on the long ride's day, "The long
  run and the long ride cannot be the same day"; and the long run on the day after
  the long ride, "The long run cannot be the day after the long ride", Sunday's day
  after being Monday (10.4). No preference is never refused. `PUT /preferences`
  takes the long run's day as optional, a body without it meaning none (16).
  Settings shows and changes it only when the profile names the run, and its form
  always sends it, the stored day when the line is not shown, so a save never
  clears it (4.4).
- **The brick days** (the brick step of stage 3, built on 2026-12-07; the athlete
  approved the step's plan as written that day, "Approve as written"). A brick is
  two or three sessions of different sports back to back in one window, in race
  order, of one of four kinds: bike then run (`bike_run`), swim then bike
  (`swim_bike`), swim then run (`swim_run`), and swim then bike then run
  (`swim_bike_run`) (`app/athlete/bricks.py`). As the athlete decided: the athlete
  picks a kind for a weekday, at most one brick a day, every week, never on the
  rest day; a brick's day holds the brick alone; and a brick that cannot be held is
  left out and the week says so, Generate never refusing because of it (10.2,
  "Bricks as built"). The brick days start empty and are kept as
  `planning_setting.bricks`, a JSON object of weekday to kind (6), in weekday order
  with Monday first. They are checked after the long run's four rules, in this
  order, each rule on every brick before the next rule, and the first that fails is
  refused with its fixed sentence: a brick on the rest day, "A brick cannot be on
  the rest day"; a brick on the long ride's day with no ride in it, "A brick on the
  long ride's day must have a ride in it"; and a brick on the long run's day that is
  not swim then run, "A brick on the long run's day must be a swim and then a run".
  The last two are rulings approved with the plan. The rules do not read the sports
  practiced (a ruling): a brick of a sport not ticked is kept, and not planned
  (`asked`, 10.2). `PUT /preferences` takes `bricks` as optional, a body without it
  meaning none, and `GET` and `PUT` answer it (16). Settings offers a kind for each
  weekday, only to an athlete of two sports or more, of the kinds whose sports are
  all practiced, plus the kind stored for that day even when it is not among them;
  its form always sends the stored bricks, so a save never clears them (4.4).
  Since the week brief of stage 3 a brick day is a day a brick may go on, not a
  brick every week: with no brief a week holds its bricks every second week, and
  none in a week with no generated week before it, and a week's brief decides
  otherwise, a brick or none and which kind on each brick day (decided by the
  athlete on 2026-12-08; 10.2, "The week brief as built"). The three rules above
  are held against the kind a brief asks too.
- **The rest day is a wish** (decided on 2026-12-02): the plan keeps it when the
  week allows, and it is not an invariant (10.3, 11.1). The screen says so.
- **Where they are kept.** The preferences and the limits on the week (3.3) share
  one row per athlete, which is made by the first save that says something other
  than the defaults; until then the defaults hold. Each is saved by a route of its
  own, which writes its own columns and leaves the other's as they are. The same
  preferences twice write nothing.
- **How the week builder keeps each wish** (step 10 of stage 2, 10.2, 10.3), as the
  athlete decided on 2026-12-03; a point marked "a ruling" is the step's planner's.
  - **The key sessions** are placed in passes: first on the planned days other than
    the rest day and the long ride's day, then on those other than the rest day,
    then on any planned day. The first pass that places them all is kept. A
    preference of none leaves no day out, and a pass that would allow the same days
    as the one before is not run again.
  - **The rest day** gives way only to a key session, in the last pass. An easy
    ride never goes on it.
  - **The long ride's day.** The long ride goes in the window of that day that can
    hold the longest easy ride, when the day is planned and has a window that can
    take one (10.2, the slots). Otherwise it goes in the window of the week that
    can hold the longest; among equal ones a day without a key session comes first,
    then the earliest day and start (a ruling). A window that can hold a longer
    ride on a day with a key session still comes before one that holds less on a
    free day. A week's only easy ride goes there too.
  - **Where easy rides are done.** An easy ride takes the fill template of the
    athlete's environment wherever the window holds that template's least, rounded
    up to five minutes, and the other environment's only where it does not (10.5).
    A template by heart rate is not used without an LTHR; when it is the template
    of the athlete's own environment, the week is refused instead (10.2).
- **What reads them.** Generate, since step 11 of stage 2, as stored, the
  defaults included (10.2, "The plan as built"). Where easy rides are done also
  decides whether a week needs an LTHR, so it changes what Generate misses (4.4).
  The long run's day is stored and answered. Since step 9 of stage 3 the week
  builder reads it, only for a week planned with the run: key sessions leave it
  free in their first pass, and the long run goes there (10.2, "The week as
  built"). The copy of a plan's inputs (`parameters`, 10.2) holds it only when the
  run is among the plan's sports, the only plan that reads it, so a bike plan's
  copy is byte for byte as before and changing the day alone makes no new bike
  plan. Since step 10 of stage 3 Generate plans the profile's sports, so a plan
  of an athlete who practices the run reads it. Since the brick step of stage 3
  the week builder reads the brick days whose kind's sports are all planned (10.2,
  "Bricks as built"), and the copy of a plan's inputs holds those, only when there
  is one, so a bike plan's copy is byte for byte as before. Since the week brief of
  stage 3 the week builder reads the bricks a week is asked to hold: its brief's
  when the brief sets them, the brick days every second week otherwise (10.2,
  "The week brief as built").
- **The methodology** (step 8 of stage 2, built on 2026-12-02) is chosen on
  Settings (4.4) from the installed files (9.1), by its id, and kept as
  `planning_setting.methodology_id`, on the row the preferences and the limits
  share (6). Until a choice, none is chosen. Choosing makes that row when there is
  none, writes only that column and leaves the others as they are, and the same
  choice twice writes nothing. Nothing clears a choice: choosing another replaces
  it.
- **A methodology no longer installed.** The files are not in the database, so a
  stored id can name a file that has since been removed. It then counts as none
  chosen, and the answer says which id it was (16), as does the screen. The row
  keeps it: installed again, it is the one chosen.
- **What reads it.** Generate, since step 11 of stage 2 (10.2, "The plan as
  built"): the methodology chosen when it is installed. None chosen, or one no
  longer installed, is one of the things Generate misses (4.4). A plan keeps the
  id and the hash of the file it was made with (6), and Planning says when that
  file has changed since or is no longer installed (4.2).

---

## 4. The application: screens and flows

Four screens behind a single login. Navigation is a top bar on desktop and a bottom
bar on phones.

### 4.1 Calendar

**Purpose:** monitor training. Planned against completed, and the load picture.

| | Desktop | Phone |
|---|---|---|
| Default view | Month grid | One week as a vertical list |
| Each day | Session cards with planned and completed side by side | Same cards, stacked |
| Week summary | Cell at the end of each week's row | Card at the top of the week |

- **Session card:** sport, title, planned duration and load, completed duration and
  load, and a compliance mark (done as planned, partial, exceeded, missed, unplanned).
- **Week summary:** planned and completed hours and load, fitness, fatigue and form at
  the end of the week, and intensity distribution against the methodology target.
- **Session detail** (click or tap): the step-by-step structure with targets, the
  completed activity's key numbers, and the reason the engine scheduled it.
- **Markers:** goals, phase boundaries, sessions edited by hand, sessions edited
  outside the application (section 14.4).
- Read-mostly. Editing lives on the Planning screen; a session card links there.

**Built so far:** completed activities since stage 1, and the marks of the stream
checks (7.4) since stage 2. Weeks are generated on Planning since step 11 of stage
2 (4.2), and the Calendar shows them since step 12, with the page of a planned
session (below). Since step 12 of stage 3 a planned card carries its marks in
words, a session changed by hand among them (below, "Edits"). Still not built: the
compliance mark, which comes with matching in stage 4 (13.1); the other markers
(goals, phase boundaries, sessions edited outside the application); a link from a
card to Planning, left out by the athlete on 2026-12-04 (step 12 of stage 2): the
page of a planned session leads there instead; and readiness (8.7), which comes in
stage 4 (17).

**Decided for stage 2** (on 2026-12-01, R21), before matching exists:

- A day shows what is planned and what was done as two groups, the planned one
  first. Nothing pairs a session with an activity, and there is no compliance
  mark: both come with matching in stage 4 (13.1). A planned session whose day
  has passed stays "planned". **Built.**
- The week shows planned and completed hours and load side by side, and the
  planned distribution against the methodology's target. **Built.**
- An activity with a flagged stream segment (7.4) carries a mark on its card,
  explained once under the month and said in words in the week list. What was
  flagged, from when to when, is on the activity's page. **Built.**
- Where readiness is shown is still open, until stage 4.

- **A week** runs from Monday to Sunday: the training week, at whose end the weekly
  adaptation runs (5.5). The backend decides it. A period is answered in whole
  weeks, so the frontend never works out where a week starts.
- **A card** says what the activity was, in Intervals.icu's name for it, its title,
  how long it took and its load. The title leads to the activity's own page. In
  the week list, where there is room, it also says when the activity started, in
  the athlete's time zone, and how far it went.
- **Whose load.** The load on a card is the one the daily series counts (8.9): ours
  where the current formulas produced one, Intervals.icu's otherwise. A load that is
  Intervals.icu's carries a mark in the month, explained once under the calendar,
  and says so in words in the week list and to a screen reader.
- **Copies** (7.3). A copy that is set aside is shown right after the one that
  counts, drawn apart from it, and says that it is not counted. It is left out of
  everything the week adds up to. An activity that is gone from Intervals.icu is
  not shown.
- **The week summary** holds how many activities count, their time and their load,
  how many of those loads are ours, and fitness, fatigue and form of all sports
  together on the week's last day. In a week that is not over they are those of the
  last day the daily series reaches, which is the day of the last sync, and that
  day is named. A week with no activity that the series does not reach, one to come
  or one from before the history, says only that.
- **Month and week.** From 60rem of width the screen shows a month, with the days of
  the neighbouring months that complete its first and last week; below that, one
  week as a list. The address names a day, `/calendar?day=2026-11-24`, and means
  the month or the week that day is in, so the same address is right on both.
  Without a day it is today where the screen is. The month or week before, the one
  after and today are links, so going back in the browser goes back a month.
- **Today** is marked, and is today on the athlete's calendar, as the backend says.
- What is on screen stays while another month or week is on its way.

**As built in step 12 of stage 2** (approved on 2026-12-04, built the same day).
What the Calendar shows of the plan was decided by the athlete on 2026-12-04 (step
12 of stage 2), and one request, `GET /calendar`, carries both sides (16). Where
the athlete's decisions were silent, the step's planner ruled; a point marked "a
ruling of step 12" is the planner's.

- **Which weeks show a plan.** Only the weeks that were generated, each as the
  newest plan that generated it stored it, the rule of `GET /plan/weeks`. A week
  of the outline that was never generated shows nothing planned, and shows what
  it showed before anything could be planned.
- **A planned card** says "Planned" in words, not only by its look, and is drawn
  apart from an activity's card: dashed and unfilled where an activity's is filled.
  Its title leads to the session's page; it gives the planned length and load, and
  "Key session" for a key one. In the week list, where there is room, it also says
  when the session starts, on the athlete's clock; the month's cell has no room
  for it, as for an activity's start (a ruling of step 12). A day's planned cards
  come before its activities. A day with planned sessions and no activity still
  says "No activity" in the week list: what was done is said as before (a ruling
  of step 12).
- **The week's planned figures**, in a generated week only: how many sessions,
  their time and their load, sums of its sessions worked out when read. They stand
  beside the done side's activities, time and load, as two named sides, Planned
  and Done: side by side in the week list, one under the other in the month's
  cell. Fitness, fatigue and form stand under both. A generated week with no
  activity that the series does not reach, such as one to come, says "No
  activity" on its Done side alone.
- **Planned intensity**, under them: the week's planned time in each of the three
  zones as a share, beside the target, the least and the most of the week's phase
  in the methodology file the plan was made with, and the server's verdict in
  words: within, under its least, or over its most. The verdict is `W-DIST`'s rule
  (11.1), the short week's tolerance included, judged by the server; the screen
  compares no number. When that file has changed since the plan was made, or is no
  longer installed, the shares come alone with the server's sentence why (16). A
  week with no planned time shows no intensity. It is text, with no chart, at both
  widths.
- **Runs and swims** (step 10 of stage 3, 2026-12-07). A planned card says its
  sport beside Planned, "Planned ride", "Planned run" or "Planned swim", in the
  month and in the week, with its title and its length as before; the paces are
  on the session's page, not on the card (decided by the athlete on 2026-12-07,
  in place of the line of 17 that had the Calendar show the paces). The week's
  planned figures and intensity add up every sport of the week.
- **Bricks** (the brick step of stage 3, 2026-12-07; the words are rulings of the
  step). A planned card that is a leg of a brick says "Brick 1 of 2" (its place
  and the brick's number of legs, as the server numbers them, `brick`, 16) beside
  "Planned ride" and "Key session", in the month and in the week. Each leg is a
  card of its own, as it is a session of its own.
- **Edits** (step 11 of stage 3, 2026-12-07). Step 11 built the server side of
  editing alone (12.1, "Commands as built"), and the Calendar shows nothing new. A
  planned session's answer now says `origin`, `locked` and `skipped` (16); the
  week's planned figures and intensity add up only the sessions that stand, a
  skipped one being listed and adding nothing; and a deleted session is not
  listed. Step 11 left the three fields unread by the screen; step 12 reads them
  (below). The history, built in step 13 of stage 3, is on Planning alone (4.2,
  "The history as built"); the Calendar shows nothing of it, and a session a
  revert set back shows as the revert left it.
- **Marks and warnings** (step 12 of stage 3, 2026-12-08). A planned card says its
  marks in words, not by colour alone (a ruling approved with the plan), each read
  from the server's own field: "Changed by hand" (`origin` `manual`), "Locked"
  (`locked`), "Skipped" (`skipped`) and "Breaks a rule" (`warned`, 16), in that
  order, in the month and in the week. A skipped card has its title struck
  through. The month's cell is too narrow for "Changed by hand", so there the mark
  says "By hand", the others as they are (a ruling of step 12 of stage 3, from
  looking at it at 60rem). The words are one list, `SESSION_MARKS` in
  `src/pages/planning/words.ts`, which Planning and the page of a planned session
  read too. A generated week whose newest change left rules broken (`warnings`,
  16) says "This week breaks a rule." under its planned intensity, with a link,
  "See it on Planning", where the rules are listed (4.2); it counts and lists
  nothing itself. A week never changed shows no warning (R80).

**The page of an activity** (`/calendar/activity/{id}`) is the session detail of
a completed activity: the activity alone, with no structure, no targets and no
reason from the engine, since nothing pairs it with a planned session before
stage 4 (13.1); a planned session has its own page (below). It is a page, not a
panel over the month, and the Calendar stays marked in the navigation.

- It is named after the activity and says what it was, the day and the start in
  the athlete's time zone, indoor or outdoor where Intervals.icu says, and the
  device.
- **Its numbers**, each only where it was recorded: moving time and the time from
  start to finish, distance, average heart rate, average power, normalized power,
  load, and the FTP the load was worked out with. They are the stored ones; the
  page works nothing out.
  - Power is shown only where it was measured (D3).
  - A number of ours has Intervals.icu's beside it where both exist. Whether the
    two agree is said on the Statistics screen (8.8), not here.
  - No normalized power is shown that is not ours. A load that is Intervals.icu's
    says so, and the FTP is shown only with a load of ours: Intervals.icu holds
    one for every ride, used for it or not.
  - The FTP is the one stored with the load of ours (8.5), and the page says
    whose it was: the athlete's own, or the one Intervals.icu recorded on the
    ride. When it is the athlete's and Intervals.icu's load stands beside ours,
    a sentence under the numbers says that Intervals.icu worked its load out
    with its own FTP, so the two loads differ where the FTPs do.
  - **A run or a swim** (since step 3 of stage 3, 2026-12-07). Its load of ours
    is worked out from pace (8.5), so what stands beside it is Intervals.icu's
    load from pace (`pace_load`), never Intervals.icu's training load, which
    for a run or a swim comes from heart rate: set beside ours it would mislead
    (a ruling of step 3 of stage 3). The threshold pace or CSS the load used is
    shown as a pace, to the nearest half second, with whose it was, as the FTP
    is. A load of ours worked out with Intervals.icu's threshold is shown as
    "Our load from pace" with Intervals.icu's load from pace beside it, and a
    sentence says that it is not counted until the athlete's own threshold
    pace, or CSS, holds on that day, and to set it under Settings; the load
    above it is then Intervals.icu's, which counts, and says so (8.9). When
    the load of ours is on the athlete's own and Intervals.icu's load from pace
    stands beside it, a sentence says that Intervals.icu worked its load from
    pace out with its own threshold pace, or CSS, so the two differ where those
    do.
  - **A heart-rate load** (since step 4 of stage 3, 2026-12-07). Where the load
    of ours is a heart-rate load (8.5), the page shows it once, with
    Intervals.icu's heart-rate load beside it ("Intervals.icu’s load from heart
    rate"), or nothing beside it when Intervals.icu has none: when it counts, as
    "Load"; when it does not (`hr_load_counts` false), as "Our load from heart
    rate", under the load that counts. Under the numbers it shows
    "LTHR used" and "Maximum heart rate used", each with whose it was, ", yours"
    or ", from Intervals.icu", and "Resting heart rate used", always ", from the
    day’s wellness". When it is not counted, a sentence says: "Our load from
    heart rate is not counted until your own LTHR and maximum heart rate hold on
    this day. Set them under Settings."; the load above it is then
    Intervals.icu's, which counts, and says so (8.9). Decided by the athlete
    with the step's plan; Intervals.icu's heart-rate load is given only beside a
    heart-rate load of ours, and the sentences, are rulings of step 4 of stage 3.
    Step 4 showed the row "Our load from heart rate" whether it counted or not,
    so a counted one stood twice, as "Load" with nothing beside it and on its own
    row; since step 5 of stage 3 (2026-12-07, decided by the athlete with that
    step's plan) a counted one is shown once, as "Load", as a counted load from
    pace is, and the row of its own stands only when it is not counted. A load
    of ours from pace still never has Intervals.icu's heart-rate load beside it.
- **What a stream check flagged** (7.4) is listed under the numbers, where there
  is something: each stretch says what was wrong, from when to when, and what it
  was left out of.
  - Times are counted from the start of the recording, as its streams count them.
  - A power spike is left out of the power curve. A heart-rate dropout and a gap
    are left out of nothing yet, and the page says that they are only marked.
  - What a stretch is left out of is the server's to say; the words are the
    screen's.
- **The other recordings of the same workout** (7.3) are named, each saying
  whether it is the one counted and leading to its own page. A copy that is set
  aside says so before its numbers.
- The way back names the activity's day, so it returns to the month on a wide
  screen and to the week on a phone. Another link leads to the same activity at
  Intervals.icu.
- An activity that is gone from Intervals.icu has no page: asking for it says
  that there is no such activity.

**Which recording counts** (7.3) is said on that page.

- A recording that is set aside offers two choices: count this one instead, or
  say that it is no copy of anything.
- A recording the athlete has spoken about says what was said, and offers to let
  the rules decide again. Because every choice can be taken back, nothing asks
  for a confirmation.
- A recording that counts by the rules alone has nothing to choose.
- The page then shows the activity as the server gives it back, and the Calendar,
  Statistics and Settings ask for their numbers again. While a sync runs the
  server refuses, in its own sentence, and the choice can be made afterwards.

**The page of a planned session** (`/calendar/planned/{id}`) is the session detail
of a planned session, built in step 12 of stage 2; what it shows was decided by
the athlete on 2026-12-04 (step 12 of stage 2). Like the page of an activity it is
a page, and the Calendar stays marked in the navigation. A planned card on the
Calendar and a session on Planning lead to it (4.2). Every number, percentage and
sentence on it is the server's (`GET /plan/sessions/{id}`, 16), only formatted.

- It is named after the session. The line under the title says "Planned", the
  weekday, day and start, and "On the trainer" or "Outdoors". Then its length,
  its planned load, "Key session" for a key one, and its reason's sentence (10.1).
- **Steps.** First, under "Targets worked out from", the FTP and the LTHR the
  targets were worked out from, the session's snapshot, or None for one it had
  none of. Then the steps in the order they are ridden: each step's kind in words
  (Warm-up, Work, Recovery, Cool-down), its length, its target in watts or beats
  per minute, and beside it the same target as a percentage of FTP or LTHR. A
  repeat is shown once, under its count written "5 ×", with its steps. The steps
  are nested ordered lists, a repeat an item that holds its own list, because a
  screen reader then says how many steps there are and hears a repeat's steps as
  inside it (a ruling of step 12). The percentages are the ones the workout text
  writes (14.3), so the page and the text never disagree (a ruling of step 12).
- **Runs and swims** (step 10 of stage 3, rulings of the step's planner approved
  by the athlete with its plan on 2026-12-07). The line under the title names the
  sport, "Planned ride", "Planned run" or "Planned swim", and the environment,
  "On the trainer", "Outdoors", "On the treadmill" or "In the pool". Under
  "Targets worked out from" stand the thresholds of the session's own sport: the
  bike's FTP and LTHR for a ride, the threshold pace for a run, the CSS for a
  swim, or None for one the snapshot does not hold. A run's target is a range of
  paces per kilometre and a swim's per 100 m, written as the other screens write
  a pace (4:05/km, 1:40/100 m), the faster end first. A run's step has its
  percentage of threshold speed beside it, as the workout text works it out
  (`percents`, 14.3); a swim's step has none, since its target is an offset from
  the CSS. A swim's step by distance gives its metres in place of its length.
- **A leg of a brick** (the brick step of stage 3; the words are a ruling of the
  step). Under the line under the title the page says the leg's place and the
  brick's kind, from the server's `brick`, as in "Leg 1 of 2 of a brick: bike, then
  run. Each leg starts when the one before it ends." Everything else on the page is
  as for any session of its sport: a leg has its own steps, load and workout text.
- **Marks** (step 12 of stage 3, 2026-12-08). Under that line the page says the
  session's marks in words, as its card does: "Changed by hand", "Locked",
  "Skipped" and "Breaks a rule", from `origin`, `locked`, `skipped` and `warned`
  (16), and nothing when it has none. Under them a link, "Change it on Planning",
  stands on every planned session's page, since editing lives on Planning (4.2);
  it leads to `/planning`, which shows the session's week when it is this week or
  next.
- **To be sent.** The workout text of 14.3, kept line by line, with "Not
  published" between the heading and the text. A session the publisher has sent
  (14.2) says "Published on" and the time it was last sent instead (decided by the
  athlete on 2026-12-04, step 13 of stage 2; the words are a ruling of step 13).
  The heading stays "To be sent", since the text is what a publish sends, now or
  again (a ruling of step 13). When the server's verdict (`length_agrees`, 16) is
  that Intervals.icu answered another length for the event than the session's
  own, a sentence under it says so, "Intervals.icu read this workout as another
  length:", with the two lengths, theirs there and ours here (that it says so was
  decided by the athlete on 2026-12-04, step 13 of stage 2; the words are a ruling
  of step 13). With no verdict, because the session is not published or
  Intervals.icu gave no length, there is no such sentence. A session whose steps
  have both target kinds has no text, and the page says so in a sentence of its
  own (a ruling of step 12).
- The way back names the session's day, so it returns to the month on a wide
  screen and to the week on a phone; while the session is on its way, or when it
  could not be read, it leads to `/calendar` alone (a ruling of step 12). A second
  link, "Open Planning", leads to Planning.
- A session that is not there, a session of a week generated again since (decided
  by the athlete on 2026-12-04, step 12 of stage 2) or an id no session has (a
  ruling of step 12), says the server's sentence, "There is no such planned
  session.", and offers Try again, as the page of an activity does (a ruling of
  step 12). Since step 11 of stage 3 a deleted session answers the same, and a
  skipped one is answered as any other (16).
- After a Generate the screen asks again for the Calendar, every period of it,
  and for every planned session it has read, as well as for the weeks Planning
  shows, so a week generated or replaced is on the Calendar at once and the page of
  a session of a replaced week says that it is not there (a ruling of step 12,
  from a finding of its check).

### 4.2 Planning

**Purpose:** shape future training, by hand or by chat.

- **Outline:** the periodized timeline (phases, target load per week, goals).
- **Week editor:** upcoming weeks with sessions placed inside availability windows.
  Manual actions: move, swap, replace with another session type, change duration,
  change intensity level, skip, add, delete, lock or unlock, regenerate the week.
- **Impact panel:** before any change is applied, shows the week's load, hours,
  intensity distribution and every rule the change would break (section 12).
- **Chat panel**: since step C2 of the coach it is not Planning's but the frame's: the
  header opens it on every screen, a column beside the screen on a wide one and a
  sheet from the bottom below that, and the coach in it reads and explains and
  changes nothing (4.6, 15.1, 17). Requests such as "move Thursday's intervals to
  Saturday" produce the same preview as a manual edit and need the same
  confirmation (stage 4).
- **History:** every change with who made it (engine, athlete, chat), when, and why.
  Any change can be undone. What stands since step 13 of stage 3 ("The history as
  built", below): the athlete is the only one who makes changes yet, so the history
  names no one, and a change made by hand stores no reason, so it says no "why"
  (R105); a change is undone by its revert, and one that reaches a day that has
  passed is not (12.4, R102).

Until stage 4 this screen works with manual editing only.

**As built in step 11 of stage 2** (approved on 2026-12-04, built the same day).
What the screen shows was decided by the athlete on 2026-12-04 (step 11 of stage
2): the Generate block, the week, the outline as a table, and what the plan was
made from. A session's steps are on the page of a planned session (4.1), to which
its title leads since step 12 (decided by the athlete on 2026-12-04, step 12 of
stage 2), and there is no chart. The week editor, the impact panel and the
history stay stage 3's (17); the screen edits nothing. Since step 12 of stage 3 it
shows this week and next and edits them ("The week editor as built", below), and
since step 13 of stage 3 each week has its history, with Undo and Revert ("The
history as built", below).

- **Generate.** It says which week Generate makes, from its Monday to its Sunday,
  as the server gives it (10.2, "The plan as built"). When something is missing
  it says "Before a week can be generated:" and lists the server's sentences
  (4.4, 16), each a link to the section of Settings where it is put right, and
  there is no button. Otherwise the button says Generate, or Generate again when
  that week is already planned, which the block also says. Generate sends the
  Monday of that week as the server gave it (`next.week_start`), never a day the
  screen works out, and the server makes that week or refuses (16). While the
  request runs the button says "Generating…" and cannot be pressed again. Once
  the answer is on the screen the focus goes to the heading of the week.
- **Replacing a week.** Generate again first asks in place whether to replace the
  week, naming its days, and says that the week planned now stays on record and
  is no longer shown. Replace it sends Generate with `replace`; Keep it sends
  nothing and gives the focus back to the button. The question takes the keyboard
  when it appears. That a week is replaced only after this confirmation was
  decided by the athlete on 2026-12-04 (step 11 of stage 2); what it reads into
  "edits nothing before stage 3" is in 12.1. Since step 13 the question also says
  "If this week was published, its events are removed from Intervals.icu at the
  next Publish." It says so whether or not the week was published: the screen
  looks nothing up (that it says so was decided by the athlete on 2026-12-04, step
  13 of stage 2, R41; the words are a ruling of step 13).
- **A refusal** is the server's one sentence (16), as an alert under the button,
  and nothing is stored. A refusal of the week names the rules in the way by their
  fixed texts (10.2). Among the refusals are a week Generate does not make now, as
  from a page left open since an earlier week, and a planned week that has begun.
  After a refusal, and only a refusal (409), the screen asks for the plan again,
  so the block names the week Generate makes now; the sentence stays until the
  next attempt, unless the plan asked again lists something missing, which then
  takes the button's place.
- **The week.** The week the newest plan generated, read by its Monday from
  `GET /plan/weeks`: its days, its phase and kind in words, its target and planned
  load, its time, and the server's sentence of what limited the easy riding. A
  week above its target says so in words instead of that sentence (a ruling of
  step 11, to review: the API still sends both, and beside "above its target" the
  sentence mostly says that the target stopped it, which reads as a
  contradiction). A week made with thresholds that no longer hold says so, that
  its targets stay as they were made, and, while that week is still the one
  Generate makes, to generate again to plan it with the ones in force (12.1). Then
  its seven days, each with its sessions, or "No session": a session's title,
  which leads to its page (4.1), start, length, load, "Key session" in words for
  a key one, and its reason's sentence (10.1). With no plan it says that no week
  has been generated yet. The screen lists the seven days itself, from the first
  to the last day the server gives, a day at a time: it decides no week start
  (4.1, a ruling of step 11, to review). Since step 12 of stage 3 Planning shows
  this week and next week, each when it was generated, in place of the newest
  plan's week alone ("The week editor as built", below).
- **Publish** (built in step 13 of stage 2). A block under the week, before the
  outline, there only once a plan is stored; with none it asks nothing. That
  Planning has it, with its counts and its button, was decided by the athlete on
  2026-12-04 (step 13 of stage 2); its words, its layout and which counts are
  left out are rulings of step 13. It reads `GET /publish/status` (16) and works
  nothing out:
  - "Publish sends the sessions from" the first day "to" the last day of the
    window "to your Intervals.icu calendar." (14.2), said only when the server
    gives the window.
  - A group "What Publish would do", a list of counts: "To send", "Changed, to
    send again", "Already sent" and "Events to remove". The second and the fourth
    are left out at 0; the other two are always there. With events to remove it
    says "The events to remove are those of a week that was generated again."
    (since step 12 of stage 3, "The events to remove are those of a week that was
    generated again, and of sessions skipped or deleted.", below). The sessions
    that cannot be sent (R46) are not counted on the screen: the server's
    sentence for them is shown instead, as a warning.
  - "Last published on" and the latest time a session that is published now was
    sent, when there is one.
  - Where writes are off (14.2) it says "Publishing is turned off on this
    service." and there is no button, whatever is pending. With writes on and
    nothing pending it says "There is nothing to send." and there is no button.
    Otherwise the button says Publish, and "Publishing…" while the request runs,
    when it cannot be pressed again.
  - After a publish that answered, a status region says "Published:", the
    sessions sent, those changed and sent again, and the events removed. A
    refusal or a failure is the sentence of `explain` (16) as an alert, until the
    next attempt. Either way the focus then goes to the block's heading, and the
    screen asks again for the status and for every planned session it has read:
    a publish that failed may have removed or sent part of its work (14.2). After
    a Generate it asks for the status again too.
- **The outline.** The goal, the A event and its day, or that the plan is eight
  weeks of base; the phases with their days, a phase in which no week can be built
  marked "Warning:" in words with the server's sentence (10.2); and a table of the
  weeks: Monday, phase, kind, days planned, target load, what set the target, and
  which week was generated. A table wider than the screen scrolls inside its
  frame.
- **Made from.** The day the plan was made; the methodology by its name, with a
  sentence when its file has changed since, or by its id once it is no longer
  installed; the FTP and the LTHR it used, or None for no LTHR; the reference load;
  "Fitness before the week", the fitness on the Sunday before the plan's week,
  alone; and "Bike series up to", the last day of the bike's series when the plan
  was made, or "No series" (10.2). The two are on rows of their own because the
  fitness is carried past the series' last day when the series ends before that
  Sunday.
- **Runs and swims** (step 10 of stage 3, 2026-12-07). A generated week of more
  than one sport shows, as a group "The week by sport", each of the plan's sports
  with its time, its planned load and its share of the week's time, the server's
  (`by_sport`, 16; decided by the athlete on 2026-12-07); a week of one sport
  shows nothing more, since its own figures say it (a ruling of step 10). Each
  session says its sport in a word (Ride, Run, Swim) unless the week is the bike
  alone, so a cyclist's Planning is as it was (a ruling of step 10). Reasons and
  what limited the week are said of the plan's sports (10.1, 10.2). Made from
  shows the FTP and the LTHR when the plan has an FTP, the threshold pace and the
  CSS when the plan holds them, and "Series up to", the last day of the series of
  the plan's sports, in place of "Bike series up to" when the plan holds a
  threshold pace or a CSS (rulings of step 10). The mock's plan scene `triathlon`
  shows such a plan, and was looked at on 2026-12-07 at desktop and phone width.
- **Bricks** (the brick step of stage 3, 2026-12-07; the words and the layout are
  rulings of the step). In a generated week a brick's legs are held together
  under one line naming the brick, "Brick: bike, then run" (the kinds in words are
  "Bike, then run", "Swim, then bike", "Swim, then run" and "Swim, bike, then
  run", one list that Settings and the plan's screens read, `BRICK_NAMES`), and
  each leg says its place, "Brick, leg 1 of 2", beside its start, length and load.
  The screen finds a leg by the server's `brick` alone, never by its start or its
  sport. Each brick the week left out (`left_out`, 16) is said under the week's
  other sentences, its day and kind in words and then the server's sentence:
  "Saturday’s brick (bike, then run) is not in this week." followed by "This brick
  was left out: no window of its day allows all its sports with room for them, a
  key session took the day, or the week had no room for it." The mock's plan scene
  `brick` shows a ride then run brick on Saturday and a swim then run brick left
  out, and was looked at in the mock at desktop and phone width.
- **Edits** (step 11 of stage 3, 2026-12-07). The commands are built on the server
  alone (12.1, "Commands as built"). The week lists the sessions `GET /plan/weeks`
  gives, a skipped one among them, and its figures are of the sessions that stand
  (16). A week that was edited says no brick left out (10.2). Generate again of a
  week that holds a locked session is refused, and the screen shows the server's
  sentence as any refusal (10.2, 16). What step 11 left to step 12, the editor,
  the marks and the Publish block's words, is built below.
- **The week brief** (the week brief of stage 3, 2026-12-08). That the athlete
  changes a week's brief on Planning was decided by the athlete on 2026-12-08;
  the words, the layout and how the form starts are rulings of the week brief
  step, but for the split starting from the server's `suggested` (a ruling
  approved with the plan). The part stands in the Generate block, above the
  button, under a heading "This week’s brief" (`BriefPart.tsx`,
  `briefDraft.ts` in `src/pages/planning/`):
  - Closed at first, it asks the server nothing and says "Generate fills the week
    as the methodology does, unless the brief says otherwise." with a button
    "Fill in this week’s brief". Opened, it asks `GET /plan/brief` (16) for the
    Monday the server named (`next.week_start`), says "A part left off is filled
    by the methodology, as with no brief.", and, when the week with no brief is
    refused, "With no brief, this week is refused:" and the server's sentence.
    "Close the brief" closes it and drops what was set; a week the server names
    anew closes it too.
  - A group a thing a brief may set, each a fieldset with a box that turns it on,
    off at first and then showing what the methodology fills: **Load** ("Set the
    load"; off, the target and what set it in the Outline's words; on, a field
    starting from the server's figure as it is, with "At most" and the most when
    there is one); **Split**, only for a plan of two sports or more ("Set the
    split"; off, the shares the week aims at; on, a field a sport in whole
    percents, starting from `suggested`, with "Each share in steps of 5%, at
    least 10%, all adding up to 100%." in the server's figures); **Bricks**, only
    with a brick day on a planned day ("Set the bricks"; off, each brick day's
    kind this week or "no brick this week"; on, a choice of "No brick" or the
    kinds the server allows that day); **Sports by day**, only with a planned day
    that allows a sport ("Set the sports by day"; on, a box for each sport each
    such day allows); **Key sessions** ("Set the key sessions"; off, the week's
    key sessions by name and level, or "No key session this week."; on, how many
    the week takes, a row a key session with its template and its level ("Level
    1" for the first), Remove, and "Add a key session"); and **Long ride** and
    **Long run**, for each sport the server lists ("Set the long ride"; off, its
    length or "This week has no long ride."; on, a choice of the server's
    lengths). Once any group is on, a field "Why (optional)".
  - The form works out nothing and checks nothing: every list, bound and starting
    value is the server's, and Generate, Generate again and "Replace it" send what
    is set as the body's `brief`, a group that is off left out, and no brief while
    every group is off, so the body is then as before. Generate waits only while
    the Load field or a Split field of a group that is on is empty. A number goes
    as typed, a day with no sport ticked goes with none, and the reason only when
    it is not empty. A brief refused is a 422 with the server's sentence, shown as
    any refusal, and the plan is not asked again; a 409 asks it again as before.
    After a week is generated the part closes, every group off.
  - A week already planned with a brief, when it is the plan's own week, starts
    the groups from that brief, each it set on, so one thing can be changed and
    the week generated again. A key session of a template this week's phase does
    not have is dropped, a long session's length not among this week's lengths
    leaves its group off, a key session the brief left to the engine starts at
    the level the server says it would be planned at, a brick day the brief did
    not name starts at "No brick", and a day it did not name with every sport it
    allows ticked.
  - A generated week shows "Set by" after "Target load", what set the target in
    the Outline's words, "The week’s brief" when its brief set it; and a week made
    with a brief lists, under "Set by you in this week’s brief", one line for each
    field the brief set (Load, Split, Bricks, Sports by day, Key sessions, Long
    ride, Long run) and "Why" when a reason was given, all from the server's
    `brief` (16).
  - Settings says what a brick day is now (4.4). The mock's plan scenes `brief`,
    the brick scene's plan with its week generated with a brief that sets every
    field and gives a reason, and `brief-refused`, the triathlon scene, whose
    Generate with any brief is refused with the sentence of `load_above_most`
    (10.2), show the part; `GET /plan/brief` answers in every scene where
    Generate can run.
- **The week editor as built** (step 12 of stage 3, 2026-12-08). The athlete
  approved the step's plan as written on 2026-12-08 ("Approve as written") with
  five picks, marked "decided by the athlete on 2026-12-08, step 12 of stage 3"; a
  point marked "a ruling approved with the plan" is the step's planner's and was
  approved with it, and one marked "a ruling of step 12 of stage 3" was made while
  building. The editor previews and applies through the commands of step 11
  (12.1, "Commands as built"; 16), and offers only what `GET /commands/options`
  lists: it decides nothing by a date, a status or a key flag itself (a ruling
  approved with the plan). Every number, day and sentence is the server's.
  - **Which weeks** (decided by the athlete on 2026-12-08, step 12 of stage 3).
    Planning shows this week and next week, each when it was generated, each in a
    section of its own headed "Week of" its Monday "to" its Sunday, oldest first,
    under the Generate block. They come from one request, `GET /plan/weeks` from
    `today` to `next.week_end` as `GET /plan` gave them, which the week brief's
    form reads too (`usePlanningWeeks`); the server answers every generated week
    that shares a day with that period, so the screen works out no day and no
    week. A newest plan whose week is older than this week shows no week here,
    the Calendar having it (a ruling approved with the plan). The sentences about
    the newest plan, thresholds that no longer hold and to generate again, stand
    only in the section of the week that plan generated. After a Generate the
    focus goes to the heading of the week it made, by the Monday the answer gives.
    While no week of the two was generated, or they are on their way or cannot be
    read, a section headed "This week and next" holds the place (a ruling of step
    12 of stage 3), and says "No week has been generated for this week or the next
    yet." when there is none.
  - **Marks and warnings** (rulings approved with the plan). A session says its
    marks in words under its title, as on the Calendar (4.1): "Changed by hand",
    "Locked", "Skipped" and "Breaks a rule", a skipped one with its title struck
    through. A week that was changed by hand (`edited`, 16) says "This week was
    changed by hand." A week with warnings, the rules its newest change left
    broken as that change stored them (`warnings`, 16, not judged again when read;
    R80), lists them under "Rules this week breaks", one line a rule: where it is,
    the day and the start, the day alone, or nothing for a rule of the whole week,
    then the server's sentence, which ends with its own full stop. Under the list:
    "A broken rule is a warning: the week stays as you changed it." A broken rule
    warns and never blocks (decided in step 11 of stage 3).
  - **Change.** Each session that takes a command (`takes`, 16) has a button
    "Change", named for a screen reader with the session's weekday, title and
    start ("Change Tuesday's Endurance ride at 18:00"). Pressed, it opens under the
    session's line the actions it takes now, as buttons in the server's order:
    "Move", "Swap with…", "Replace", "Change length", "Change level", "Skip",
    "Delete", "Lock" and "Unlock", and "Close", which puts the focus back on
    "Change". "Skip", "Delete", "Lock" and "Unlock" need no form: pressing one is
    its preview. The others open a small form, each field a list of what the
    options give that starts at a choice of nothing, and "Preview", held while a
    field shown is empty; the form checks nothing else. A move offers the days
    open ("Day", "Choose a day") and a start typed as a window's is ("Start"),
    which starts at the session's own start (a ruling of step 12 of stage 3: a
    session is mostly moved to another day at the same time), with the windows
    of the day chosen as stored now beside it ("Windows that day:", or "No window
    that day."); they inform, and the form refuses nothing. A swap offers the
    week's other sessions that take a swap ("Swap with", "Choose a session"). A
    replace offers the templates ("Template", "Choose a template", each named with
    its sport, "Short intervals, bike"), a level for one with levels ("Level",
    "Choose a level", "Level 1" for the first), and says "An easy session keeps
    this one’s length; a key session’s length is set by its template and level."
    A change of length offers the session's lengths ("Length", "Choose a length";
    R83), a change of level its template's levels. No drag and drop: buttons and
    small forms in place (a ruling approved with the plan).
  - **One action at a time** (decided by the athlete on 2026-12-08, step 12 of
    stage 3). A preview shows one change. While a preview is shown or a request is
    out, no other session's "Change", no "Add a session" and no "Remove this week"
    can be pressed, and each says why to a screen reader: "One change at a time:
    apply or cancel the change previewed first.", a sentence read only as such a
    button's description; the button pressed says "Previewing…".
  - **The impact panel** (spec 12.2), under the week, headed "What this changes",
    which takes the focus when a preview answers. It shows the preview's two
    sides as the server answers them and computes and compares nothing (a ruling
    approved with the plan): "Sessions", the sessions the change touches "Now" and
    "After" (the server's `changed`, 16), each with its title, marks, weekday and
    day, start, length and load, or "None."; a table, "The week now and after the
    change", of "Load", "Time", each sport's time and share in a week of two sports
    or more, "Fitness on Sunday", "Fatigue on Sunday" and "Form on Sunday"; "Time in
    the zones", each side's planned time in the three zones as the Calendar shows
    a planned week's, or "No planned time."; "Rules broken after the change", a
    rule the server says is new marked "New" in words, or "None.", and, when there
    are any, "Rules broken now"; and "A broken rule is a warning. You can apply the
    change anyway." Then "Apply" ("Applying…" while it runs) and "Cancel", which
    closes the panel and puts the focus back on the button that asked.
  - **Apply** sends the commands with the preview's token. Once applied, the week
    shows the server's answer at once, the actions close, a status region says
    "Changed." and the focus goes to the week's heading. Answered or failed in any
    way, since a failed apply may have landed (a ruling approved with the plan):
    the plan, every generated week, every planned session, what a brief may hold,
    what an edit of each week may hold, the Calendar and the publish status are
    asked again (`askAgainAfterEdit`).
  - **Refusals.** A preview the server refuses, a command's 422 or a 409, is said
    as an alert in the form or under the actions, in the words of `explain` (16),
    and the form stays as typed. An apply refused is said in the panel; after any
    409 the panel offers "Preview again", which previews the same commands anew
    and shows the new answer (R84). A week the options refuse, one made with a
    methodology file no longer installed as it was, says the server's sentence in
    place, "This week was made with a methodology file that is no longer
    installed. It cannot be edited.", and offers nothing.
  - **Add a session**, under the week when the options say a session can be added
    (`adds`): a form of a day open, a start, a template, and then a level for a
    template with levels or a length for an easy one, from the template's own
    lengths, with "Preview" and "Close".
  - **Remove this week** (decided by the athlete on 2026-12-08, step 12 of stage
    3: every session from today on is removed, as one change, previewed and
    confirmed like any other; sessions of days that have passed stay, and the
    question says so). Beside "Add a session", there when at least one session
    takes a delete. Pressed, it asks in place, taking the keyboard: "Remove the
    sessions of the week of" its Monday "to" its Sunday "?", "Every session from
    today on is deleted, as one change. You see what it changes before it is
    applied.", "Sessions of days that have passed stay." when a listed session
    takes no delete, and always "If a session was published, its event is removed
    from Intervals.icu at the next Publish.", with "Preview the removal" and "Keep
    the week", which puts the focus back on the button. The preview sends a delete
    for every session of the options that takes one, in their order, and shows
    the impact panel; its apply is one change like any other (decided by the
    athlete on 2026-12-08, step 12 of stage 3). Which sessions go is the server's.
  - **A week with no session listed**, however it came to have none, says where
    its days were "No session is planned in this week." and how to plan it again,
    by whether `GET /plan` names it as the week Generate makes: "To plan it again,
    generate this week again." when it does, "This week has begun, so it cannot be
    generated again. Add sessions by hand." when it does not (on a Monday whose
    week is generated, `next` names the following week and a Generate of this
    Monday is refused as begun, so the second is true of every generated week
    `next` does not name). It still offers "Add a session" (R81).
  - **Replacing an edited week** (decided by the athlete on 2026-12-08, step 12 of
    stage 3). A skip or a delete still does not lock. When the week Generate makes
    was changed by hand (`next.edited`, 16), the question before it is replaced
    says, after its first sentence, "This week holds changes made by hand.
    Replacing it drops them." Generate again of an edited week makes it anew even
    from the same inputs (10.2, "An edited week").
  - **Publish.** With events to remove the block says "The events to remove are
    those of a week that was generated again, and of sessions skipped or
    deleted." (a ruling approved with the plan; 14.2).
  - **Still to come:** `RegenerateWeek`, which would make a week again around its
    locked sessions, and `ApplyThreshold` (step 14). The history of changes, undo
    and revert, written here as still to come, were built in step 13 of stage 3
    ("The history as built", below). The mock's plan scenes `edited` (the
    triathlon scene's week changed by hand, with a session moved and locked, one
    skipped and two warnings), `two-weeks` (this week under way, an earlier plan's,
    beside next week), `file-changed` (the edited scene with its file no longer
    installed) and `removed` (the triathlon scene's next week after "Remove this
    week") show the editor; every generated week of the scenes can be edited.
- **The history as built** (step 13 of stage 3, 2026-12-08). The athlete approved
  the step's plan as written on 2026-12-08 ("Approve as written") with four picks,
  marked "decided by the athlete on 2026-12-08, step 13 of stage 3"; a point marked
  "a ruling approved with the plan" is the step's planner's and was approved with
  it, and one marked "a ruling of step 13 of stage 3" was made while building. What
  a revert does, its refusals and how the history is read are in 12.4 ("Undo as
  built"), the route in 16. Every verdict is the server's: which change is the
  newest, whether it takes a revert and why not, whether a later change also
  changed its sessions, whether it was reverted and which change a revert reverts.
  The screen decides nothing by place, date or status, and pairs nothing itself.
  - **Where** (a ruling approved with the plan). Under each generated week, in the
    row of the week's buttons after "Add a session" and "Remove this week", whether
    or not the week takes an edit, a button "History", closed until opened. Nothing
    is asked until it is first opened; then `GET /changes` for that week (16),
    read once and kept while the page stands, under the plan's key
    (`['plan', 'changes', week_start]`, `useWeekHistory` in `src/api/commands.ts`),
    so that an apply, answered or failed, and a Generate ask it again. Each of the
    two weeks asks for its own.
  - **What it lists** (decided by the athlete on 2026-12-08, step 13 of stage 3:
    every change of the week's current plan, newest first, and each earlier plan of
    that week with the changes it had, to read only). When the week has more than
    one plan, each has a line, "Generated on" its instant for the current plan and
    "Generated on" its instant ", replaced since." for an earlier one, with its
    changes under it; with one plan no line is said, and the list is named
    "Changes" for a screen reader (a ruling of step 13 of stage 3). A current plan
    nobody changed says "Nothing was changed in this week." A week whose
    methodology file is no longer installed as it was says the server's sentence
    once at the top, with its full stop, and no change offers a revert or says why.
  - **An entry** says its instant, written in the viewer's own time zone (a ruling
    of step 13 of stage 3; 12.4); what it did, a word for each kind of command it
    holds, each kind once, in the order first sent, joined by a comma
    (`CHANGE_KINDS` in `src/pages/planning/words.ts`: "Moved", "Swapped",
    "Replaced", "Resized", "Changed the level", "Skipped", "Deleted", "Locked",
    "Unlocked" and "Added"), or, for a revert, "Reverted the change of" the instant
    of the change it reverts; "Reverted" as a mark in words when a revert of it
    stands; under "Sessions", each session it touched, then each it added, "Before"
    and "After", each side written as the impact panel writes a session
    (`SessionLine`), "Not there" before a session it added and "Deleted" for a
    deleted side, neither with a full stop; and, when there are any, "Rules broken
    after this change", as the change stored them (the words are rulings of step 13
    of stage 3). A session of the history carries no "Breaks a rule" mark and no
    place in a brick: the entry lists its rules (a ruling of step 13 of stage 3;
    12.4; R105).
  - **Undo and Revert** (rulings approved with the plan). An entry that takes a
    revert now (`takes_revert`) has a button, "Undo" on the newest change and
    "Revert" on another, named for a screen reader "Undo the change of" or "Revert
    the change of" and its instant. Beside it, when a later change also changed
    the change's sessions (`changed_later`): "A later change also changed these
    sessions. Reverting this one sets them back to how they were before it, so that
    later change to them is lost too." (decided by the athlete on 2026-12-08, step
    13 of stage 3: the history says so; R101), which also describes the button. It
    is said only beside a revert offered (a ruling of step 13 of stage 3), because
    the server's `changed_later` is also true of a change whose own revert set its
    sessions back. An entry of the current plan that takes no revert says the
    server's sentence of why, with its full stop (12.4), as "A change that reaches
    a day that has passed is not reverted." (R102); an earlier plan's entries say
    nothing of it. An entry that is reverted and already as it was says both
    "Reverted" and "The sessions of that change are already as they were before
    it." (R105).
  - **Through the editor** (a ruling approved with the plan). Undo and Revert are
    one more thing the week's editor opens: pressed, the revert of that one change
    is previewed at once with no question first, the impact panel being the
    confirmation as for a skip, and applied with the preview's token like any
    change ("The week editor as built", above). The button pressed says
    "Previewing…" while its preview is out. One action at a time: while any change
    of the week is previewed or a request is out, the History's Undo and Revert
    wait, their own included, and say why as the editor's buttons do, while the
    button "History" never waits; while a revert is previewed, "Change", "Add a
    session" and "Remove this week" wait. The impact panel stands under the whole
    open History (R105). Once applied, "Changed." is said, the focus goes to the
    week's heading, and everything an apply asks again is asked again, the History
    included (`askAgainAfterEdit`), so it stays open with the revert listed first.
    A revert the server refuses at its preview says the sentence by its entry, as
    an alert, and the History is asked again, so that what it says of the change
    is the server's now.
  - **No "why".** A change made by hand stores no reason, so an entry gives none,
    and it names no one, the athlete being the only one who makes changes yet
    (R105).
  - **The mock** has a plan scene, `?plan=history`: the triathlon scene's next week
    changed by hand four times, with an earlier plan of the week that was changed
    once. Its History holds, newest first, a revert of the move (Undo), a skip the
    server refuses to revert because its day has passed, the move of the session
    added, reverted, and the add, whose session that later move also changed
    (Revert, with the sentence of a later change). The scene is invented to show
    every state at once, and two of its entries are states the server would not
    give that week together: a refusal over a day that has passed on a day still
    ahead, and a later change on an add whose session is again as the add left it
    (R105). Every generated week of the mock's scenes answers its History; an
    apply adds its change, a revert sets its change's sessions back, a Generate
    that replaces a week keeps its plans as earlier ones, and of a revert's
    refusals only an unknown change is modelled.
  - **Looked at** on the mock only, never against a database: `?plan=history` at
    1280 and at 375 wide, the History opened, Undo pressed, the impact panel shown
    with every other button waiting and the focus on "What this changes", applied,
    "Changed." announced, the focus on the week's heading and the History still
    open with the new revert first; at 1440 with the coach's panel open, nothing of
    the History reaching past the screen's column; and `?plan=edited`,
    `?plan=two-weeks` and `?plan=file-changed` at 375, nothing wider than the
    screen. `?plan=removed` and `?plan=triathlon` were looked at by the piece's
    subagent alone.
- **The coach** (step C1 of the coach, 2026-12-08). The coach's engine is built on
  the server alone (15). Since step C2 of the coach (2026-12-08) its panel is built,
  and it is the frame's, not Planning's: Planning shows nothing of the coach of its
  own, and the header's Coach opens the panel beside it or over it, as on every screen (4.6).
- Every number, day and sentence is the server's, only formatted (D1, D2). Before
  the first sync there is no athlete, and the screen says to import the history
  first, with a link to it on Settings. When the server fails, the screen says so
  in the words of `explain` (16) and offers to ask again, as the other screens do;
  the week asks and fails apart from the rest.

### 4.3 Statistics and progress

**Purpose:** long-term trends, with no planning controls.

- Thresholds over time: FTP, run threshold pace, CSS, with a mark at each change
  (since step 5 of stage 3 every threshold of 3.1 with a value, below).
- Power curve: last 90 days against the previous 90 days and all-time.
- Fitness, fatigue and form over time, combined and per sport.
- Weekly volume by sport, in hours and in load.
- Intensity distribution, actual against the methodology's target, per week and per
  four-week block.
- Compliance: share of planned sessions completed as planned.
- Recovery: overnight HRV with its baseline band, resting HR, sleep duration.
- **Data check** (from stage 1): our numbers next to Intervals.icu's for each activity
  and each day, with differences highlighted (section 8.8).

Thresholds over time came in stage 3 (moved there on 2026-12-01). No stage owned
them before, and they belong with the run threshold pace and the CSS, which arrive
there. Step 5 of stage 3 built them (below, 2026-12-07). The Settings screen keeps
listing, under each threshold, the values that held before the one in force (4.4;
decided by the athlete with the plan of step 5 of stage 3).

**Built so far** (stage 1):

- Fitness, fatigue and form, with all sports together or one of them and a choice
  of period.
- The power curve: the last 90 days, the 90 before them and all time, opening on the
  best twenty minutes.
- The data check of the days: how many agree, how far apart the two sides are on
  each day, and the days outside the tolerance.
- The data check of the rides: how many agree on load and on normalized power, the
  rides outside a tolerance with every ride on request, and the power curve next to
  Intervals.icu's at the five durations of 8.8. A ride is named by its day and
  title and leads to the same ride at Intervals.icu.
- Since stage 2, under the power curve of the data check: how many rides are set
  aside because part of their power is flagged (7.4, 8.8), and those rides with
  both sides' values. No difference is marked there, since none is a fault.
- Since stage 2, the data check works each load it compares out with the FTP
  Intervals.icu used, and builds the fitness and fatigue it compares from those
  loads (8.8). The screen says so in both parts, and that the chart of fitness
  follows the athlete's own FTP where one holds, so the two can differ. The
  rides' part also says how many of the rides compared use another FTP of the
  athlete's on the other screens, from the server's count, and judges nothing
  by it.
- Since step 3 of stage 3 (2026-12-07), a section "Data check: runs and swims",
  after the rides' part: how many runs and how many swims agree with
  Intervals.icu's load from pace, each counted apart and judged against
  nothing, in the tolerance the server gives; how many of those compared use
  another threshold pace or CSS of the athlete's on the other screens, from the
  server's count; and the runs and swims outside the tolerance, with every one
  on request, each named by its day and title and leading to the same activity
  at Intervals.icu (8.8). The section says that ours is worked out with the
  threshold Intervals.icu recorded, so that what is compared is the formula,
  and that Intervals.icu's training load for runs and swims comes from heart
  rate, a different formula, and is not what is compared. In its table the
  difference stands right after the activity, in bold where the server says it
  is outside the tolerance, and the sport last. The section's sentences and
  layout are rulings of step 3 of stage 3.
- Since step 4 of stage 3 (2026-12-07), a section "Data check: heart-rate load",
  after the runs and swims. It says: "Each activity with a heart-rate load of
  Intervals.icu's is compared with ours, our formula worked out with the LTHR,
  maximum and resting heart rate Intervals.icu recorded on it, so that what is
  compared is the formula. Load agrees within 3% or 2 points of Intervals.icu's,
  whichever is more. It is counted, and nothing is asked of it.", the tolerance
  written from the server's numbers. Then, for rides with power, outdoor rides,
  runs, swims and other activities, each counted apart and judged against
  nothing, how many agree of how many compared, or that none of the group was
  compared; how many of those compared use another LTHR or maximum heart rate of
  the athlete's on the other screens, from the server's count; and the
  activities outside the tolerance, with every one on request, each named by its
  day and title and leading to the same activity at Intervals.icu (8.8). In its
  table the difference stands right after the activity, in bold where the server
  says it is outside the tolerance, then our load, Intervals.icu's ("Intervals.icu,
  from heart rate"), and the kind last. Until the athlete has chosen a weighting
  it says "Nothing is compared until the heart-rate weighting is set under
  Settings." and shows no count. The weighting itself is never shown there. That
  the section exists, with its groups, was decided by the athlete with the step's
  plan; its sentences and layout are rulings of step 4 of stage 3.
- Since step 5 of stage 3 (2026-12-07), a section "Thresholds over time", first on
  the screen, above fitness, fatigue and form. It reads `GET /athlete/thresholds`
  (16) and draws the server's values, computing none: no value, difference, or
  value that holds on a day is worked out on the screen.
  - **Decided by the athlete** with the step's plan: it offers, in the route's
    order, those of the nine thresholds that have a value (`in_force` not null),
    and opens on the bike's FTP when it has one, otherwise on the first offered;
    one threshold at a time, on one chart, so watts, beats per minute and paces
    never share an axis; from the threshold's first value to the route's `today`,
    with no choice of period; a mark at every value the route lists, one that
    repeats the number of the value before it on a later day included; and a
    threshold pace or a CSS on an axis turned upside down, so a faster pace stands
    higher, as a higher FTP does, its ticks written as paces.
  - **Rulings of step 5 of stage 3:** the choice is labelled "Threshold" and names
    each threshold by its sport and Settings' name (Bike FTP, Run threshold pace,
    Swim CSS); a threshold's names, sources and written values are in one module
    that Settings and Statistics read, so the two say them the same way. The
    points are each value on its first day, oldest first, and the value in force
    once more on today unless it starts today; the line holds each value until the
    next point and steps there; the point on today carries the value in force to
    today and has no mark, so it does not read as another confirmed value. The axis
    of values spans the values alone, without 0, and a pace's ticks are written as
    Settings writes a pace (4:05/km, 1:40/100 m). The line takes the first series
    color, whichever threshold is shown. A sentence above the chart says that each
    value holds from its first day until the next one; under a pace's chart a note
    says that a faster pace stands higher up, as a higher FTP does.
  - Beside the chart (rulings of step 5): the point shown, on today to start with,
    as Day ("<day>, today" on the point at today), the value, "Holds from" its
    first day and Source ("Typed by hand", "From Intervals.icu", "From our
    estimate"), and a "Back to today" button once a finger or a key has chosen
    another point. The table, on request, lists every value newest first with the
    columns Holds from, Value, Source and Confirmed on, the last the day of the
    value's `confirmed_at` in the viewer's time zone.
  - With nothing to draw (rulings of step 5): before the first sync it says
    "Nothing to show yet. Import your history from Intervals.icu first, then set
    your thresholds on the Settings screen."; with no threshold confirmed, "No
    threshold confirmed yet. Thresholds are set on the Settings screen."; both
    link to Settings. A read that fails says so in the words of the other parts,
    and offers to try again.

How the screen behaves:

- An activity that counts and brings no load of ours brings Intervals.icu's
  (8.9), and the screen says how many activities bring a load of ours. Since
  step 3 of stage 3 that includes a run or a swim whose load of ours is not on
  the athlete's own threshold, and since step 4 an activity whose heart-rate
  load of ours is not on the athlete's own LTHR and maximum heart rate.
- The series ends on the day of the last sync, and the screen says which day that
  is. It is not carried forward to today: a fitness that fades over days nobody
  synced would change again as soon as the sync runs.
- Every chart shows the numbers of one point as text beside it, can be stepped
  through from the keyboard, and has its numbers as a table. On a phone the charts
  take the full width, and a finger moving sideways chooses the point.
- In a table that is wider than a phone, the differences stand before the values
  they come from: what scrolls out of sight is the detail, not the finding.
- Each part loads and fails by itself. The power curve of the data check is the one
  part that needs Intervals.icu at that moment (8.8), and says so when it cannot be
  reached.

### 4.4 Settings

Athlete profile, goals, availability, methodology and preferences (section 3); the
Intervals.icu connection status and last sync time; and the destination checklist
(section 14.5).

**Built so far** (stage 1): the Intervals.icu connection.

- Whether an API key is set, when data last came in and what that sync found, what
  still waits for its streams or its numbers, how far the daily series goes, how
  many copies are set aside (7.3), and when the history was last imported.
- From which day the last sync asked (7.2). It is the server that says so: after
  a silence it is more than 14 days back.
- The warning of 7.4 when Intervals.icu holds activities that came through Strava,
  and the reason of the last failed attempt, until a sync or a history import
  succeeds.
- **Sync now.** It runs a sync (7.2) and then fetches what is still waiting, a batch
  at a time, saying how much is left; the notes of the section follow each batch.
  It stops when nothing waits or when a batch moves nothing, and then says that not
  everything could be finished. A failure is said in the server's own fixed
  sentence.
- After a sync the Statistics screen asks for its numbers again, and its note on
  the day of the last sync leads here.

**Built so far** (stage 2, decided and built on 2026-12-02): importing the history,
in the same section.

- The figures say when the history was last imported, or Never, and the notes
  from which day the last import asked.
- **History.** A block under Sync now with one button, Import history. It is there
  whenever an API key is set, and never changes place: only its lines change. It
  asks for the last 24 months, a number fixed on the screen; `months` stays a
  parameter of the call and of the command (7.2).
- **How it runs.** Like Sync now, and through the same loop: the import's own call
  (16), then what waits is fetched a batch at a time, until nothing waits or a
  batch moves nothing. It says that it is asking Intervals.icu for the last 24
  months; then what came in (new, changed and unchanged activities, how many are no
  longer there when the import accepted some, and new wellness days), how many
  activities still wait for their streams and for their numbers, and that the page
  can be left: what is fetched stays, and every sync carries on with what waits. It
  ends "Imported.", or says that not everything could be finished and that Sync now
  carries on. A failure is said in the server's fixed sentence: the import's own,
  or, when a batch failed after the import went through, that it was imported but
  what was left could not be finished, why, and that Sync now carries on.
- The import's call, plain or with a count accepted, is safe to send twice, so a
  sleeping server is waited for and the call is sent once more, as for a read
  (5.4).
- **One at a time.** Only one of Sync now and Import history runs at a time: each
  button is held while the other runs, and when one starts, what the other last
  said is cleared, except an open question, which stays through a sync (below).
  While batches run, the notes of the section say what the last
  batch left waiting.
- **What is asked again.** Everything Sync now asks for again: the state, the
  Statistics screen, the Calendar, the pages of activities, the thresholds and what
  the rides show, and not what Intervals.icu holds. Once as soon as the import's
  own call has answered, and again at the end, whatever happened: also after a
  refusal or a failure.
- **The question.** When the import is refused because stored activities are
  missing from Intervals.icu (7.2), the block asks instead of failing. It gives the
  server's sentence, which says how many are missing of how many, then the days the
  import asked about, then the day of the first and of the last one missing, or of
  the only one, each a link to that day on the Calendar (4.1). It says what
  accepting means: they are marked as deleted here and leave the Calendar, the loads
  and the fitness, and one that returns at Intervals.icu comes back with the next
  import. And what leaving means: nothing changes, and the next import asks again.
  - Accept sends the import again with the count that was on the screen. If more
    are missing by then, it is refused again and asks with the new counts.
  - Leave sends nothing, and the block says that nothing was changed.
  - The question takes the keyboard when it appears. It cannot be accepted while a
    sync runs, and stays open through one.
- **A refused sync.** While the status holds a sync refused over deletions (7.2,
  16), one warning says when the sync was refused, the server's sentence, the days
  it asked about, the days of the first and the last one missing, or of the only
  one, as links to the Calendar, that every sync is refused while they are missing,
  and to start Import history, which asks before it accepts that they are gone. It
  replaces the warning of a failed attempt, which would repeat the sentence. An
  import that accepted the deletions lifts it, and so does a sync whose reply is
  whole again. A sync or an import that then fails on an error of Intervals.icu's
  replaces it with the warning of a failed attempt (7.2).
- **The first run** (4.5). With a key set and nothing come in yet, no sync and no
  import having succeeded, the section says to start with Import history, because
  a sync asks only about the last two weeks. With no key set there is no History
  block and no such sentence: the section says to set the key on the server (5.6).
  The thresholds' section says to import the history first whenever nothing has
  come in, with a key set or not.
- Every count and day in the block, the question and the warning is the server's.

**Built so far** (stage 2): the athlete's thresholds (3.1), in a section of their
own under the connection. Since step 1 of stage 3 the Profile section stands
between the two (below).

- Each of the bike's FTP, LTHR and maximum heart rate says the value that holds,
  since which day and where it came from, or that it is not set. What held before
  is listed under it.
- **Confirming a value.** One form, for a value that was typed and for one taken
  from Intervals.icu alike. It starts from the value that holds, and holds from
  today unless an earlier day is chosen. Today is the server's: today where the
  athlete lives. The form checks nothing itself: the server says whether a value
  can be, in its own sentence, and the form keeps what was typed.
- **What Intervals.icu holds** is asked for when the athlete wants to see it, not
  whenever the screen opens: answering, the server asks Intervals.icu. A value
  from there is put into the form, to be confirmed like any other. Typed over,
  it counts as typed.
- **What your rides show** (8.2), under the thresholds: the best 20 minutes of
  the last 90 days, the day and a link to the page of its ride (4.1), 95% of it,
  which is the estimate, and the period and how many rides it comes from. Then
  the cross-check, its critical power against the estimate and whether it
  supports it, with the efforts behind it as a table; how many rides of the
  period still wait for their numbers; and a sentence for the verdict. With no
  ride of the 90 days reaching 20 minutes, it says that there is no estimate.
  - **Use this** puts the estimate into the FTP's form, to be confirmed there
    with the source `estimated`. It is there in every state that has an
    estimate, so lowering the FTP to it is the athlete's to choose.
  - With no FTP confirmed, the sentence words the estimate as a floor: the rides
    show at least this much, so it can be the first FTP.
  - Every number and the verdict are the server's. The screen chooses its
    sentences by the verdict, and the block loads and fails by itself.
- **A note at the FTP** names the value when one is proposed, and leads to what
  the rides show.
- **What reads the thresholds,** and the section says so: the load of a ride is
  worked out with the FTP that holds on its day, and with the one Intervals.icu
  recorded on the days before the athlete's first (8.5). The plan generated on
  Planning reads the FTP and the LTHR (step 11 of stage 2, 3.1), and nothing
  reads the maximum heart rate yet (until step 4 of stage 3, below).
- **The first day of an FTP.** In the FTP's form, the day says that the load of
  every ride from it on is worked out again with that FTP. The form of a heart
  rate says nothing of loads (until step 4 of stage 3, below).
- **What a confirmed FTP changed.** The announcement of "Confirmed." also says
  how many rides had their load worked out again, from the server's count (16),
  or that no ride's load changed. After a heart rate it is "Confirmed." alone
  (until step 4 of stage 3, below).
- **The reminder of 14.3.** After an FTP is confirmed, the screen says under it
  that Zwift and Intervals.icu each keep an FTP of their own, that this
  application changes neither, and to set the same value there. It stands
  outside the announcement: it is advice, not what the confirmation did.
- After Sync now the thresholds and what the rides show are asked for again, and
  after a choice about copies (7.3) what the rides show is: both change it.
- After an FTP is confirmed the Calendar, Statistics and the pages of activities
  are asked for again: the server rebuilt the loads and the daily series before
  it answered (8.5). A heart rate changes none of them.
- Before anything has come in there is no athlete to hold a threshold, and the
  section says to import the history first.

**Built so far** (stage 2, decided and built on 2026-12-02): the goal, the
availability and the preferences (3.2 to 3.4), in three sections under the
thresholds.

- **On this page.** Under the title, links lead to the sections of the page, in
  their order: Intervals.icu, Profile since step 1 of stage 3, Thresholds, Goal,
  Availability, Preferences, Methodology since step 8, Coach since step C2 of the
  coach, and Destinations since step 13 (below). An address
  that names a section, such as `/settings#goal`, brings it into view with its
  heading focused when the page is opened; following one of these links once the
  page is open brings the section into view without moving the focus (R45). That is done
  once nothing the page asked for is still on its way, since the sections fill in
  as their answers come and the place would move.
- **Each section by itself.** Each loads and fails by itself, and the days that
  differ load and fail apart from the week above them. Before anything has come in
  there is no athlete to hold them, and each says to import the history first.
  Since step 11 of stage 2 each says that the plan generated on Planning reads it
  (the availability: the windows, the days that differ and the limits).
- **Goal.** The event in force, with its day, distance, duration and priority, or
  that the plan follows a base. Set an event, or Change, opens the form, which says
  that only cycling events can be set so far. Set aside sets the event in force
  aside. Earlier events are listed with their day and whether each is past or set
  aside, and Take back stands beside one the server says can be taken back. Only
  the event in force is changed on the screen.
- **Availability.** Each day of the week, Monday first, with its windows and the
  sports that fit in each, or that it has none; the time zone whose clock they are
  on; the limits; and what the windows add up to in a week. Change the week opens
  one form for the seven days and the limits: a row for each window, with its
  times and a box for each sport, where none ticked means any sport, a way to
  remove a row and one to add one, the sessions a day, and the weekly hours, empty
  for none.
  - **Days that differ**, under the week: each single day the server lists, with
    its windows or that it is not available, a button to change it and one to give
    it back to the usual week. Add a day opens the same form with a date field,
    which says so when the day chosen already differs, and that saving replaces
    what it has. A day's rows are the same as a weekday's.
- **Preferences.** The day of the long ride and the rest day, each or no
  preference, and where easy rides are done, changed in one form. The section says
  that the rest day is a wish, kept when the week allows.
  - **The long run's day** (step 8 of stage 3), a weekday or no preference, is shown
    and changed only when the profile names the run (decided by the athlete on
    2026-12-07), as the run's thresholds are. Until the profile is read, or when it
    cannot be, it is not shown. Shown, it stands after the rest day, in the list
    and in the form, the opening sentence names it, and the section says "Weeks
    with runs keep this day for the long run.", as the hint of its field too (since
    step 10 of stage 3; before, a sentence said plans trained the bike alone). The form always sends it: the day chosen
    when shown, and the stored day unchanged when not, so a save never clears it.
    It checks nothing, and the server's three refusals of the long run (3.4) stand
    under the form like the first. Where it stands and the sentences are rulings
    of step 8 of stage 3.
  - **The bricks** (the brick step of stage 3, 2026-12-07) are shown and changed
    only to an athlete whose profile names two sports or more; until the profile
    is read, or when it cannot be, they are not shown. Shown, the opening sentence
    names "the days of the bricks" last; the section lists the stored bricks under
    "Your bricks", each weekday with its kind in words ("Bike, then run"), or says
    "No day has a brick.", then "A brick is two or three sessions back to back in
    one window, in race order." In the form a group "Bricks" gives each weekday a
    choice of None or a kind, with three hints: "A brick is two or three sessions
    back to back in one window, in race order.", "A brick’s day holds the brick
    alone." and "A brick is planned when one window of its day allows all its
    sports and has room for them. Otherwise it is left out, and the week says so."
    The kinds offered for a day are those whose sports are all practiced, and the
    kind stored for that day even when it is not among them, so nothing stored is
    lost. The form always sends the bricks, the stored ones unchanged when they are
    not shown, so a save never clears them. It checks nothing, and the server's
    three refusals of a brick (3.4) stand under the form like the others. Where they
    stand and every sentence are rulings of the brick step. Since the week brief
    of stage 3 (2026-12-08) the section says, after "A brick is two or three
    sessions back to back in one window, in race order.", and the form as its
    second hint, "A brick day is a day a brick may go on. With no brief, a week
    holds its bricks every second week; a week’s brief on Planning decides
    otherwise." (3.4, 4.2; the words a ruling of the week brief step).
- **A form checks nothing itself.** The server says what cannot be, in its fixed
  sentence, which stands under the form, and what was typed stays. The one
  exception: Save stays disabled while the event's day, the date of a day being
  added, or a time of a window is empty, because the browser holds nothing to send
  for it. A distance and the weekly hours are typed into text fields and sent as
  the number typed, and an empty one as none. What cannot be read as a number is
  sent as 0, so the server refuses it in its sentence about that field rather than
  the form dropping it. A decimal comma is not read as a decimal point, since
  "1,000" would then be one kilometre: the hint of the distance says to write
  decimals with a point, and that of the weekly hours gives one, as in 7.5. A
  duration is sent as the text typed, and an empty one, or one of spaces only, as
  none.
- **Saving.** Nothing is saved before Save, and Cancel puts back what is stored.
  After a write the section shows the server's answer, without asking for it again,
  and announces it in a status region: "Saved.", "Set aside.", "Taken back.", or
  that a day follows the usual week again. A refusal puts nothing in the status
  region: its sentence stands as an alert under the form, or beside the event or
  the day. The same write sent again writes nothing the second time (16), which is
  why a sleeping server is waited for and the write sent again, as for a read
  (5.4).
- **No question.** Set aside, removing a window and then saving, and Back to the
  usual week on a single day ask nothing: the athlete's click is the
  confirmation. They change the athlete's own inputs, not training data. The
  question asked before activities are marked as deleted (7.2) is untouched.
- **Where the focus goes.** When a form closes, or the button pressed leaves the
  page, the focus goes to the button that opens the form again or stands in its
  place: Set an event once the event is set aside, Change once one is taken back.
  Failing that it goes to the heading above, as when a day is given back and its
  buttons go with it. A row removed sends it to the button that adds a window to
  the same day.
- What is still missing before a week can be generated is listed above the
  sections since step 11 of stage 2 (below).

**Built so far** (stage 2, step 8, decided and built on 2026-12-02): the
methodology (3.4, 9), in a section of its own after the preferences. It loads and
fails by itself, and says that the plan generated on Planning reads the
methodology (since step 11 of stage 2).

- **What stands.** The methodology chosen, by its name and summary; or that none is
  chosen yet; or, when the one chosen before is no longer installed, its id, and to
  choose another.
- **The form.** Choose a methodology, or Change the methodology once one is chosen,
  opens one form with a radio for each methodology installed, by name and summary,
  starting on the one chosen. Save stays disabled until one is picked, and Cancel
  closes the form. The form sends the id picked and checks nothing itself: a
  refusal is the server's sentence, as an alert under the form. After a save the
  section shows the server's answer, announces "Saved." in a status region, and the
  focus goes back to the button that opens the form.
- **What it holds.** Under the methodology chosen, a disclosure asks the server for
  what it holds only once it is opened, and keeps it from then on: the shares of the
  week as a table of aim, least and most for each zone; what a short week may miss
  by; the key sessions a week; the most of the week the long ride may take; the key
  sessions and the easy rides by name, each with its description; the progression
  and the rules, in the server's sentences; each phase the file has, with its
  shares, its key sessions and its progression; and the sources, with what each
  backs. Since step C2 of the coach every source has an id the coach notes cite it
  by (9.2); the route of this disclosure does not give the ids, and Settings shows
  none: only `get_methodology` gives them (15.3). Every number is the server's,
  only formatted (D1, D2). Since step 7 of
  stage 3 each template is listed with its sport, Bike, Run or Swim, under its
  name; the easy ones are headed "Easy sessions"; and a long run or a long swim the
  file names is said beside the long ride, as "The long run: at most 30% of the
  week." (rulings of step 7 of stage 3).
- **A phase's length** (step 9 of stage 2, 2026-12-03). A build or a peak phase
  says how long it lasts, as "Length: 7 weeks." ("1 week" for one). The base and
  the taper say none: the base takes the weeks that remain, and the taper's length
  is in its progression's sentence (9.2).
- Before anything has come in there is no athlete to choose, and the section says
  to import the history first.

**Built in step 11 of stage 2** (2026-12-04): what is still missing before a week
can be generated, in a block of its own, "Before a week can be generated",
between the links of "On this page" and the first section.

- **What it lists** is what Generate refuses before the week builder runs, decided
  by the athlete on 2026-12-04 (step 11 of stage 2), each case once, in this
  order, in the server's fixed sentence (`missing` in `app/planner/ready.py`, 16):
  1. A sync too old: no sync has succeeded, or the last one that did, as a day on
     the athlete's calendar, is before yesterday. "The last sync with
     Intervals.icu is too old to plan from. Sync first." Leads to Intervals.icu.
  2. No FTP holds on the Monday of the week Generate makes: the week builder's
     own sentence, "A week cannot be planned without an FTP." Leads to
     Thresholds.
  3. No LTHR holds then, while a methodology is chosen and, in some phase of it,
     a template a week needs has a target by heart rate (`needs_lthr`, the week
     builder's own rule, 10.2): its own sentence, "Easy rides outdoors and
     sessions by heart rate cannot be planned without an LTHR." Leads to
     Thresholds.
  4. No window of the weekly template allows the bike. "No window of the weekly
     template allows the bike." Leads to Availability. Only the template is read,
     not the single days.
  5. No methodology is chosen, or the one chosen is no longer installed. "No
     methodology is chosen." Leads to Methodology.

  A goal is not among them: without an event the plan is eight weeks of base
  (10.2). Each item is a link to its section of the page; where each leads is
  kept beside the sections (`WHERE`), for Planning and Settings both.
- **By sport** (step 10 of stage 3, decided by the athlete on 2026-12-07, its
  order and conditions rulings of the step's planner approved with the plan).
  The list follows the plan's sports, the profile's (3.1). Cases 2, 3 and 4 are
  asked only when the bike is planned. Two cases come after the LTHR, each only
  when its sport is planned, a methodology is chosen and, in some phase, a
  template a week needs has a target against that threshold (the week builder's
  own rule, `needed_templates`), each the week builder's own sentence leading to
  Thresholds: no threshold pace holds on that Monday, "A week with runs cannot be
  planned without a threshold pace."; no CSS holds then, "A week with swims cannot
  be planned without a CSS.". Two come after the bike's window, each when its
  sport is planned, leading to Availability: "No window of the weekly template
  allows the run." and "No window of the weekly template allows the swim.". The
  order is `stale_sync`, `no_ftp`, `no_lthr`, `no_threshold_pace`, `no_css`,
  `no_window`, `no_run_window`, `no_swim_window`, `no_methodology`.
- **Nothing missing.** The block says "Everything a week needs is here." with a
  link to Planning.
- Before anything has come in there is no athlete, and the block shows nothing:
  the Intervals.icu section already leads to the import. It loads and fails by
  itself, like a section.
- **It follows what changes it.** A sync or an import, a threshold confirmed, the
  week of windows saved, the preferences saved (easy rides outdoors need an LTHR)
  and the methodology chosen each ask the plan again, which says what is missing.
  A single day saved does not, since only the weekly template is read.

**Built in step 13 of stage 2** (2026-12-04): the destination checklist of 14.5, in
a last section, "Destinations" (`/settings#destinations`). That Settings shows the
four steps of the checklist as text, with a link to the thresholds for the FTP and
no ticks stored, was decided by the athlete on 2026-12-04 (step 13 of stage 2); the
section's name, its first sentence and the words of each step are rulings of step
13.

- It says that workouts go to Intervals.icu alone, and that Zwift, the watch and
  Google Calendar get them from there once this is set up. Then the four steps of
  14.5, in order, as a numbered list named "The setup": connect Garmin Connect and
  Zwift to Intervals.icu directly, not through Strava; in Intervals.icu, turn on
  "Upload planned workouts" and set its filter; subscribe Google Calendar to the
  export address of the Intervals.icu calendar, with where Intervals.icu keeps
  it; and make the FTP the same in Zwift, in Intervals.icu and here, with a link
  to Thresholds (`#thresholds`), because Zwift applies its own FTP to the
  percentages it is sent (14.3, R11).
- It asks the server nothing, stores nothing, and leads to no other site. It is
  the same before anything has come in.

**Built in step 1 of stage 3** (2026-12-05): the athlete's profile (3.1), in a
section of its own, "Profile" (`/settings#profile`), second on the page, between
the connection and the thresholds. That it sets the sports practiced, shows the
time zone and says it is changed in Intervals.icu, and says that plans train the
bike alone for now, was decided by the athlete on 2026-12-05 (step 1 of stage 3);
its place and its sentences are rulings of step 1 of stage 3.

- Under the heading: "The sports you practice, and your time zone."
- **The sports practiced.** Three boxes, Bike, Run and Swim, under "Sports you
  practice", ticked as stored. Under them: "Generate plans the sports ticked
  here." (since step 10 of stage 3; until then a sentence said plans trained the
  bike alone).
- **Saving.** Save sends the sports ticked, in the order bike, run, swim. With none
  ticked it is disabled and says "Choose at least one sport.": the one thing the
  form checks, because the server refuses an empty set too. With nothing changed
  it sends the same set, which the server stores as nothing new (16). After a save
  the section shows the server's answer without asking for it again and announces
  "Saved." in a status region. A refusal is the server's sentence, as an alert
  under the form. The focus goes back to Save, or else to the heading.
- **The time zone,** as text under "Time zone", and then: "It comes from
  Intervals.icu at each sync. Change it there." Nothing on the page sets it, and
  units are not mentioned: they are metric.
- After Sync now and after an import the profile is asked for again
  (`askAgainAfterSync`): a sync copies the time zone, and the first one makes the
  athlete.
- It loads and fails by itself. Before anything has come in there is no athlete,
  and the section says: "Import the history first, under Intervals.icu above: the
  profile belongs to an athlete, and there is none before anything has come in."

**Built in step 2 of stage 3** (2026-12-06): the Thresholds section holds a group
per sport (3.1). That the bike's group shows always and the run's and the swim's
only for a sport practiced, that a pace is typed as text and the screen formats
and computes nothing, and that the CSS from test times fills the form to be
confirmed, were decided by the athlete on 2026-12-06 (step 2 of stage 3). The
section's sentences, the hidden names of its buttons and the rest of its layout
are rulings of step 2 of stage 3. What it said in stage 2 stands unless changed
below.

- Under the heading: "Your thresholds, for each sport you practice. The bike’s
  FTP is the trainer’s: power is only prescribed there. A value changes only when
  you confirm one here." Then: "The load of a ride is worked out with the FTP that
  holds on its day, and with the one Intervals.icu recorded on the days before
  your first. The plan generated on Planning reads the bike’s FTP and LTHR.
  Nothing reads its maximum heart rate yet, nor the run’s and the swim’s
  thresholds: their loads and sessions come later, with the triathlon weeks."
- **A group per sport,** in the order Bike, Run, Swim, each under a sub-heading
  with its sport's name and its thresholds under it: the bike's FTP, LTHR and
  maximum heart rate as before, the run's threshold pace, LTHR and maximum heart
  rate, the swim's CSS. The bike's group shows always; the run's and the swim's
  only when the profile (`GET /athlete`) names the sport, and a box ticked and
  saved under Profile shows its group at once. **What your rides show** is part of
  the bike's group, under its thresholds.
- **Where the others are.** At the end of the section, for a sport not practiced:
  "The run’s and the swim’s thresholds show here once you tick Run or Swim under
  Profile above.", "The run’s thresholds show here once you tick Run under Profile
  above." or "The swim’s CSS shows here once you tick Swim under Profile above."
  When the profile cannot be read the bike's group still shows, and the section
  ends with the page's problem and "Try again" in place of that sentence. Before
  anything has come in the section shows no group, and says to import the history
  first, as before.
- **A pace** is shown as the athlete writes one, with its unit: 4:05/km for a
  threshold pace, 1:40/100 m or 1:40.5/100 m for a CSS. In the form it is a text
  field, "Threshold pace, per kilometre" or "CSS, per 100 m", that starts from the
  value that holds written as a pace and is sent as typed. Its hint says how it is
  written and the bounds, written as paces from the server's numbers: "Minutes and
  two digits of seconds, like 4:05, from 2:30 to 10:00." and "Minutes and two
  digits of seconds, like 1:40, or with a half second, like 1:40.5, from 0:50 to
  5:00." A pace refused is said in the server's sentence, and the form keeps what
  was typed. A watt or a heart rate is still a number field.
- **The CSS from test times,** inside the CSS's form, under "Or work it out from
  test times": "An all-out 400 m and an all-out 200 m, timed on the same day.",
  two text fields, "400 m time" and "200 m time", and a button, "Work out the
  CSS", disabled only while a time is blank. Enter in a time field works the CSS
  out instead of confirming the form. The server works it out
  (`POST /athlete/thresholds/css-from-test`, 16); the answer is put into the CSS
  field as a pace, the focus moves to that field, and nothing holds until the
  athlete confirms it with its day. A refusal is the server's sentence, as an
  alert under the button, and the CSS field is left as it was. The call writes
  nothing, so a sleeping server is waited for and the call sent once more, as
  for a read (5.4).
- **What Intervals.icu holds** lists, for each sport whose group is shown, its
  values under a sub-heading with the sport's name: the bike's as before, the
  run's threshold pace, LTHR and maximum heart rate, the swim's CSS, each in its
  unit, with "Use this", which puts it into its threshold's form, a pace as a
  pace. Nothing is listed for a sport not shown. With nothing listed it says
  "Intervals.icu holds none of these."
- **The hidden names of the buttons** say whose threshold it is for the run and
  the swim, as "Change the run’s LTHR" or "Use this as the run’s threshold pace";
  the bike's keep the names they had. One form is open at a time across the three
  groups, told apart by sport and kind, since the bike and the run each have an
  LTHR.
- **After a confirmation** of a run or swim value the section says "Confirmed."
  alone, like after a heart rate: no count of loads and no reminder of Zwift. As
  after a heart rate, the plan and what the rides show are asked for again, and
  the Calendar, Statistics and the pages of activities are not: only the bike's
  FTP rebuilds the loads (16).

**Built in step 3 of stage 3** (2026-12-07): the run's threshold pace and the
swim's CSS reach the loads (8.5), so the section treats them as it treats the FTP.
That a confirmation of either rebuilds the loads, and that a run's or a swim's
load of ours counts only on the athlete's own threshold, were decided by the
athlete on 2026-12-07 (step 3 of stage 3); the sentences are rulings of the step.
What step 2 said above stands unless changed here.

- The second sentence under the heading is now: "The load of a ride is worked out
  with the FTP that holds on its day, of a run with the threshold pace and of a
  swim with the CSS, and with the one Intervals.icu recorded on the days before
  your first. A run’s or a swim’s load counts towards your fitness only from the
  first day of yours on: before it, Intervals.icu’s own load counts. The plan
  generated on Planning reads the bike’s FTP and LTHR, the run’s threshold pace
  and the swim’s CSS, for the sports it plans. Nothing reads a maximum heart
  rate yet, nor the run’s LTHR." Its last two sentences are those of step 10 of
  stage 3 (2026-12-07); before, they said the plan read the bike’s FTP and LTHR
  alone and that run and swim sessions came later.
- **The first day** of a threshold pace or a CSS says, as the FTP's does, that the
  load of every run, or swim, from that day on is worked out again with it.
- **After a confirmation** of a threshold pace or a CSS, "Confirmed." also says
  how many runs, or swims, had their load worked out again, from the server's
  `loads_changed`, or that none did; and the Calendar, Statistics and the pages
  of activities are asked for again, as after an FTP. A heart rate, the run's
  included, is still "Confirmed." alone and asks for none of them (until step 4
  of stage 3, below). The reminder of Zwift stays the FTP's alone.

**Built in step 4 of stage 3** (2026-12-07): every LTHR and maximum heart rate
reaches the heart-rate loads (8.5), so the section treats every threshold as it
treats the FTP; the swim has its heart rates; and the profile sets the weighting
of the heart-rate load (3.1). That the swim has an LTHR and a maximum heart rate,
that every heart rate rebuilds the loads, and that the weighting is chosen in the
profile, the two constants on equal terms with none, were decided by the athlete
with the step's plan on 2026-12-07; the sentences and the layout are rulings of
step 4 of stage 3. What steps 2 and 3 said above stands unless changed here.

- **The swim's group** holds the CSS, the LTHR and the maximum heart rate, in that
  order, the two heart rates as the run's: number fields, the same bounds, and
  hidden names that say whose they are, as "Change the swim’s LTHR". One form is
  open at a time across the three groups, three LTHRs being on the page. **What
  Intervals.icu holds** lists the swim's LTHR and maximum heart rate too, under
  the swim. For a sport not practiced the last sentence for the swim is now "The
  swim’s thresholds show here once you tick Swim under Profile above."
- **The second sentence under the heading** now ends: "A heart-rate load reads the
  LTHR and maximum heart rate of its sport, the bike’s for a ride without measured
  power and for any other activity, and counts only once both of yours hold." in
  place of "Nothing reads a maximum heart rate yet, nor the run’s LTHR." The rest
  of it is as step 3 and step 10 left it.
- **The first day of every threshold** says what it reaches. For an FTP, a
  threshold pace and a CSS as before; for a heart rate of the run or the swim,
  "The heart-rate load of every run (or swim) from this day on is worked out
  again with this LTHR (or maximum heart rate)."; for one of the bike's, "The
  heart-rate load of every ride without measured power and of every activity of
  another sport from this day on is worked out again with this LTHR (or maximum
  heart rate)."
- **After any confirmation** "Confirmed." also says how many loads were worked out
  again, from the server's `loads_changed`, or that none was: for a heart rate of
  the run or the swim in runs or swims, for one of the bike's in activities ("The
  load of 3 activities was worked out again." or "No activity’s load changed.").
  After every confirmation the Calendar, Statistics and the pages of activities
  are asked for again (`askLoadsAgain`), as the plan and what the rides show
  already were. The reminder of Zwift stays the FTP's alone.
- **The Profile section** has, after the sentence under the boxes of the sports, a
  choice "Heart-rate weighting" of three, "1.67", "1.92" and "None", in that order,
  neither constant marked or preferred, checked as stored, and under it: "The
  constant of the heart-rate load (Banister’s TRIMP). Heart-rate loads of ours are
  worked out once it is set." Save sends the sports and the weighting together;
  after a save the section shows the server's answer as before, and the Calendar,
  Statistics and the pages of activities are asked for again, since the server
  rebuilt the loads before it answered. The lede of the section is unchanged.

**Built in step C2 of the coach** (2026-12-08): the Coach section
(`frontend/src/pages/settings/CoachSection.tsx`, `/settings#coach`), after
Methodology and before Destinations (a ruling of the checker, which the athlete may
overrule). It reads `GET /coach` (16) and writes nothing; the server says all of
it, and the section works nothing out.

- Its lede: "The coach reads your training and explains it, in the panel the header
  opens. It changes nothing."
- **Connected**, its figures: Connection, "Connected"; Provider and Model, as the
  server names them; and Turns today, written "N of M", the turns started today out
  of the day's ceiling, both the server's.
- **Not connected**, its figures: Connection, "Not connected", and Turns today; then
  "The coach is not connected: whoever hosts the application connects it on the
  server, as the README explains." The key is set on the server, never on a screen
  (5.6).
- **What talking to the coach sends**, a heading over the server's list
  (`sent_to_provider`, 15.5), one item per sentence, word for word, in its order.
  The list is the server's so that a new tool, which fails a test until it has its
  sentence, reaches the screen with no change to the frontend.
- It loads and fails by itself, like every section. The section and the panel are
  two regions, "Coach" and "Coach panel" (4.6).

### 4.5 Main flows

1. **First run:** log in → import the history → confirm the thresholds → set a goal,
   availability and methodology → generate the first week.
   The Intervals.icu API key is set on the server (5.6), not on a screen. With a key
   set and nothing come in yet, Settings leads to Import history (4.4). There is no
   stepper: since step 11 of stage 2 Settings lists what is still missing before a
   week can be generated, each item leading to its section, and says when
   everything is there, with a link to Planning (4.4). Planning lists the same
   items where Generate would be (4.2). A goal is not required.
   With no FTP confirmed there is nothing to propose against: the estimate of the
   rides, what Intervals.icu holds and a typed value are candidates to choose from
   (3.1). A proposal comes only once a value holds (8.2).
2. **Weekly cycle:** the adaptation job runs at the end of the week → the athlete
   reviews the report and next week's plan → edits if needed → the plan is published.
3. **Manual edit:** choose an action → preview → confirm → the affected workouts are
   republished.
4. **Chat edit** (stage 4): ask → preview → confirm → republish.
5. **Outside edit detected:** the session is flagged → the athlete chooses to
   overwrite the remote copy or to acknowledge the difference.

### 4.6 The coach's panel

**Built in step C2 of the coach** (2026-12-08): where the athlete talks to the coach
(15). The code is `frontend/src/layout/coach/`, opened by the frame
(`frontend/src/layout/AppShell.tsx`), with the coach's client in
`frontend/src/api/coach.ts`, the stream's parser in `src/api/eventStream.ts` and
every sentence about how a turn ended in `src/api/explain.ts`. The coach reads and
explains and changes nothing: proposing a week's brief is step C3 of the coach, and
requests that change the plan are stage 4 (15.1).

- **Where it opens.** The header has a button, Coach, on every screen (decided by
  the athlete on 2026-12-08). It opens and closes the panel. The panel is put on the
  page the first time it opens and kept there, hidden while closed, so a
  conversation and a turn that runs go on while the panel is closed and from one
  screen to the next. Nothing of it is in the address: reloading the page closes it,
  and logging out ends a turn that runs, as closing the tab does. Opening it puts
  the focus in the message box; Escape or Close closes it and gives the focus back to
  the header's button.
- **Not told which screen is open.** The panel sends the coach what the athlete
  writes and nothing about the screen behind it (decided by the athlete on
  2026-12-08; telling it is a later step).
- **A column or a sheet.** From 80rem wide the panel is a column of 26rem beside the
  screen, as tall as the window under the header, and the header stays at the top of
  the window on every screen, the panel open or not, so the Coach button stays in
  reach. Below 80rem it is a sheet from the bottom, over the screen, above the bar of
  the screens on a phone. Not from 60rem, where the Calendar's month starts: there
  the month kept 34rem and could not be read, and from 80rem it keeps 54rem beside
  the column (rulings of the checker after looking at the mock, which the athlete
  may overrule). **Known limit:** below 80rem the header scrolls with the page, as
  before, so on a phone the coach is opened from the top of a screen.
- **Not connected.** "The coach is not connected." and a link, "See the Coach
  section in Settings", which closes the panel and leads to `/settings#coach`
  (4.4). There is no message box.
- **Connected, the conversations.** The newest conversation is shown first, with
  New conversation beside the heading. A new one, or no conversation at all, shows
  "Ask the coach about your training, your plan or the method. It reads and
  explains; it changes nothing." and, under "Earlier conversations", the
  conversations newest first, each by its title and the day it started. A title
  opens its conversation. Delete asks once, in place of the row, "Delete “...”? It
  cannot be undone." with Delete it and Keep it (a ruling of the checker); a
  failure is said in the server's words under the question. A conversation is
  stored until the athlete deletes it (15.1).
- **The messages,** turn by turn, as the server stored them (16): the athlete's
  message, then each reply of the coach as plain text, with the labels of what it
  read under it, as a list "What the coach read", and the warning of unsupported
  numbers (below); then, for a turn that did not end well, its sentence, and Try
  again for one that is unfinished.
- **Sending.** The box is "Message to the coach". Enter sends and Shift+Enter makes
  a new line. A message is at most 4,000 characters once trimmed, counted as the
  server counts them, and at the limit the box says "A message to the coach can be
  at most 4,000 characters." The first message of a new conversation starts one
  (`POST /coach/conversations`) and then its turn. One turn at a time: while one
  runs, nothing more is sent, New conversation is held, and Send becomes Stop.
- **While a turn runs,** in this order: the athlete's message; a status line, "The
  coach is thinking", until the first event (a ruling of the checker); then the
  replies in the order they arrive, as the stored turn will show them: text goes
  into the reply under way and the status line empties; a read puts its label under
  the reply under way, once, and the status line says "The coach is thinking"
  again; text after a read starts the next reply. When the turn ends, the
  conversation, the day's turns and the list are asked for again, and the turn is
  shown as stored. What ran was only a view: the stored conversation is the truth,
  and the view is in the same order so that nothing moves when it is replaced
  (rulings of the checker after looking at the mock).
- **Stop** closes the connection, which the server takes as the athlete's stop
  (15.5); there is no route for it. The status line says "Stopping". The server
  stores the stop when it notices, which waits for the model's next event, so the
  panel reads the conversation again after waits of 1, 2, 3, 4 and 5 seconds
  (`READS_AFTER_STOP_MS`, about fifteen seconds in all) until the stored turn says
  how it ended, and then shows the turn as the server has it: with "You stopped the
  coach." under it once stored, or unfinished, with Try again, if not yet (R89).
- **How a turn ends, and where it is said.**
  - The coach finished: nothing is said.
  - The server stopped it (a bound of rounds or of time, the length limit of an
    answer, a turn closed by a new message): the server's sentence (15.5).
  - It failed (not connected, the key refused, a rate limit, overloaded, the
    provider unreachable, the model declined, the day's ceiling, an error on the
    server): the server's sentence, ended by a full stop, and for a rate limit with
    a wait, "Try again in" the wait in whole minutes, rounded up.
  - The stream ended, or the connection failed, before its last event: "The answer
    was cut off before it finished.", the panel's own sentence.
  - The athlete stopped it: nothing of the panel's own; the server's sentence comes
    with the conversation read again.

  A turn the server stored says its sentence under that turn: the stored one when
  the server stored how it ended, otherwise the panel's. A turn the server stored
  nothing of, such as one over the day's ceiling, says it under the message box,
  where a refusal is said, as an alert, and nothing of it is drawn among the
  messages (a ruling of the checker after looking at the mock); one stopped before
  anything was sent says nothing. A refusal before any stream (409, 404 or 422, or
  no answer at all) is said under the box too, in the words of `explain` (16). In
  each of these cases the text the athlete sent is put back in the box when the box
  is empty.
- **Try again** is under an unfinished stored turn. It sends the same text with the
  same `client_id`, which the server continues from what it stored, or replays if
  the turn has finished meanwhile (15.5). While it runs, what arrives stands in for
  that stored turn, since the server sends its stored text first. Nothing is ever
  sent again by itself once a stream has begun: only the athlete's Try again.
- **The warning about numbers,** under a reply with numbers that nothing the
  application gave supports (15.4): "The application did not give this number:"
  and the number with a full stop, then "Check it before you rely on it."; for
  several, "The application did not give these numbers:" and the numbers,
  separated by commas, with a full stop, then "Check them before you rely on them."
  The numbers are as the server lists them.
- **Plain text.** A reply is read for three things only: a paragraph where a blank
  line stands, its line breaks kept; a list where lines start with "- "; and a
  numbered list where they start with a number and a point, its numbers as written.
  A list goes on across a blank line. Anything else, Markdown or HTML, stays the
  characters it is. No Markdown library (decided by the athlete on 2026-12-08, with
  the design of the coach's first two steps).
- **What a screen reader hears.** The panel is the region "Coach panel", its heading
  "Coach", so Settings keeps the one region named "Coach" (a ruling of the checker).
  Each message starts with "You:" or "The coach:", hidden from the eye. The status
  line is a status region. A reply is heard once, when it is complete, with how the
  turn ended, never piece by piece (a ruling of the checker), from a live region
  beside the panel, so it is heard even if the panel was closed meanwhile.

---

## 5. Architecture and infrastructure

### 5.1 Components

```mermaid
flowchart LR
  subgraph Sources
    GC["Garmin Connect"]
    ZW["Zwift"]
    PF["Polar Flow"]
  end
  ICU["Intervals.icu"]
  GC --> ICU
  ZW --> ICU
  PF --> ICU

  subgraph APP["Application (one service)"]
    ING["Ingestion"]
    DB[("PostgreSQL")]
    AM["Athlete model"]
    PL["Planner"]
    VAL["Validator"]
    ED["Edit commands"]
    AD["Adaptation"]
    PUB["Publisher"]
    CHAT["Chat layer"]
    API["REST API + static frontend"]
  end
  METH["Methodology YAML files"]
  UI["React app in the browser"]

  ICU -->|"activities, wellness"| ING
  ING --> DB
  DB --> AM
  AM --> PL
  METH --> PL
  PL --> VAL
  ED --> VAL
  AD --> ED
  CHAT --> ED
  VAL --> DB
  DB --> PUB
  PUB -->|"planned workouts"| ICU
  UI <--> API
  API <--> DB

  ICU --> OUT1["Zwift workouts"]
  ICU --> OUT2["Garmin Connect and watch"]
  ICU --> OUT3["Google Calendar"]
```

### 5.2 Stack

| Layer | Choice |
|---|---|
| Backend | Python 3.14, FastAPI on uvicorn, Pydantic and pydantic-settings, SQLAlchemy 2 (synchronous) with psycopg 3, Alembic, argon2-cffi, httpx2, PyYAML, anthropic |
| Backend tooling | uv, Ruff (lint and format), mypy (strict) with types-PyYAML |
| Tests | pytest, Hypothesis (property-based tests); database tests run against a real PostgreSQL |
| Frontend | TypeScript, React, Vite, React Router; data fetching with TanStack Query; charts drawn as our own SVG with d3-scale, d3-shape and d3-array |
| Frontend tooling | pnpm, oxlint, Prettier, tsc, Vitest with Testing Library |
| Database | PostgreSQL |
| Local development | Docker Compose: PostgreSQL, backend with reload, frontend dev server |
| CI | GitHub Actions: lint, type check, tests on every push |

NumPy was planned for the athlete model and is not installed. Measured on 2026-11-30,
normalized power, load and the power curve of a whole year of rides take about a
second in plain Python, so it would cost memory in a 512 MB service for nothing. It
arrives when a computation needs it; stored streams are already in the layout it
reads (section 6).

httpx2 is the continuation of httpx maintained by Pydantic; the only difference in use
is the import name. It replaced httpx on 2026-11-30 because Starlette's test client,
which every backend test goes through, now expects it and deprecates httpx. It checks
TLS certificates against the operating system's store, so the production image must
carry CA certificates.

PyYAML reads the methodology files, and types-PyYAML gives mypy its types. Both were
added in step 8 of stage 2, approved for that step. The files are read through a
loader of our own built on PyYAML's `SafeLoader`, which constructs plain data only
(9.2).

Hypothesis came in step 9 of stage 2, as a development dependency only, approved
for that step. It runs the property-based tests of 11.2. One profile, registered
and loaded in `backend/tests/conftest.py`, holds for every run: derandomized, so
the same examples are drawn on every run and CI cannot fail by chance; no database
of examples, so nothing is kept between runs; no deadline; and 100 examples a
property.

anthropic, Anthropic's official Python library, came in step C1 of the coach,
approved by the athlete on 2026-12-08 (D7, D10). It is the coach's adapter to
Claude's API (15.5): it builds the requests, streams the answers and raises typed
errors that the adapter maps to the contract's. Only `app/chat/providers/` imports
it, and a test walks `backend/app` and holds that. `pyproject.toml` pins it
`>=2.18.0`, and 2.18.0 is the version locked. It reaches the network through
httpx2, like the rest of the backend: httpx is nowhere in `uv.lock`, so no second
HTTP client came with it. It brought four packages into `uv.lock`: anthropic,
docstring-parser 0.18.0, jiter 0.19.0 and sniffio 1.3.1. The whole backend suite
stayed green with it (4,845 passed, the first piece of step C1).

**Charts** (chosen on 2026-11-30, in stage 1). The application draws its own SVG and
takes only the arithmetic of a chart from three small modules: d3-scale (axes and
ticks, including the logarithmic one the power curve needs), d3-shape (line, area and
stack paths) and d3-array. Together they add about 22 kB to the page, gzipped. Nine
candidates were compared on size, licence, accessibility and how they test:

- Libraries that draw on a canvas (Chart.js, uPlot, ECharts by default) leave nothing
  in the page for a test or a screen reader to read, and need a canvas stand-in to
  run in the test environment at all.
- Recharts is the strongest ready-made choice: SVG, every chart form declared, and
  keyboard navigation built in. It costs about 135 kB for a line and a bar chart,
  brings a state library with it, and needs fixed sizes and timer care in tests.
- Victory, Nivo and Observable Plot weigh about 100 kB for the same SVG, and visx
  saves little over writing the axes ourselves.

With our own SVG every value a chart shows is text in the page, tests need no
stand-in, and the reading aids are ours to write: each chart has its figures as text
beside it, a table of the same numbers, and can be stepped through day by day from
the keyboard. The price is the chart code itself, which later chart forms reuse.

### 5.3 Repository layout

```text
my-friend-is-a-coach/
├── backend/
│   ├── app/
│   │   ├── api/           # HTTP routes
│   │   ├── auth/          # password hash, session, login rate limit
│   │   ├── ingestion/     # Intervals.icu client, sync, deduplication
│   │   ├── athlete/       # thresholds, load, curves, recovery
│   │   ├── methodology/   # schema, loader, primitives, phases
│   │   │   └── files/     # one YAML file per methodology (9.1)
│   │   ├── planner/       # periodization, week builder, scheduler
│   │   ├── validation/    # invariants
│   │   ├── editing/       # commands, preview, history
│   │   ├── adaptation/    # planned vs completed, weekly rules
│   │   ├── publishing/    # workout text renderer, Intervals.icu events
│   │   ├── chat/          # the coach (15), step C1 of the coach:
│   │   │   ├── contract.py    # messages, parts, events, errors: no provider's import
│   │   │   ├── loop.py        # one turn: ask, run tools, store, bounds
│   │   │   ├── shown.py       # what a provider is shown of a conversation
│   │   │   ├── numbers.py     # the number check
│   │   │   ├── store.py       # the only writer of the conversation tables
│   │   │   ├── stored.py      # a message's parts as stored JSON
│   │   │   ├── tool.py        # a tool, its refusal, the registry
│   │   │   ├── sentences.py   # every fixed sentence of a turn
│   │   │   ├── check.py       # the one command that makes a real call
│   │   │   ├── prompts/       # coach.md, the stable instructions
│   │   │   ├── providers/     # one adapter per provider: anthropic.py
│   │   │   └── tools/         # the seven tools that read
│   │   └── db/            # models and migrations
│   └── tests/
├── frontend/              # React + TypeScript
├── docs/
│   └── SPEC.md
├── Dockerfile             # multi-stage: frontend build, then the API image (D21)
└── docker-compose.yml     # local development
```

### 5.4 Hosting

The Render and Neon rows were read on the providers' own pages on 2026-11-30
(Appendix B). The other rows still come from third-party comparisons and were not
re-checked, because they are not the chosen providers.

| Provider | What is free | Catch | Card needed |
|---|---|---|---|
| **Render** (web service) | 0.1 CPU and 512 MB; 750 instance-hours per workspace per month; 5 GB of outbound bandwidth per month for the workspace | Spins down after 15 minutes without inbound traffic; spinning up takes about a minute. If the hours or the bandwidth run out, every free service is suspended until the next month. May restart at any time, and local files are lost on every restart, redeploy and spin-down. No pre-deploy command, no shell access, no one-off jobs | No: none was asked for when the service was created on 2026-11-30 |
| **Neon** (PostgreSQL) | 1 GB of storage per project (20 GB per account); 100 CU-hours (compute-unit hours) per project per month, enough to run the smallest compute for 400 hours; 5 GB of egress per project per month. Not paused or deleted for inactivity | Compute scales to zero after 5 idle minutes, fixed on the free plan, and resumes within a few hundred milliseconds. If the CU-hours or the egress run out, compute is suspended until the next billing period. Over the storage limit, writes fail and reads still work | No |
| Render (PostgreSQL) | 1 GB | **Expires 30 days after creation**, deleted 14 days later | No |
| Google Cloud Run | 2M requests, 180k vCPU-seconds, 360k GiB-seconds per month | Usage above the free quota is billed | Yes |
| Koyeb | One 512 MB service | Reports conflict on whether new accounts still get it; card hold reported | Yes |
| Fly.io | No free tier since October 2024 | | |

**Choice:** the application on a **Render free web service** and the database on
**Neon Free**. Neon does not expire. Render's free PostgreSQL is ruled out because it
is deleted after 30 days.

- **Regions:** Neon's AWS US East 2 (Ohio), the US East region Neon offered when the
  project was created, and Render `ohio`, so the service sits next to its database.
  Render has no region in South America, and a Render service cannot change region
  after it is created.
- **PostgreSQL version:** 18, Neon's default for new projects. Development and CI run
  the same major version.
- **Connection string:** Neon's direct one, not the pooled one. Migrations need a
  direct connection, and one small instance stays far below the connection limit.
  It carries `sslmode=require` and `channel_binding=require`.
- **Blueprint:** `render.yaml` at the repository root describes the service. Secrets
  are typed into the Render dashboard, never committed.

The service is one container. A multi-stage Docker build compiles the frontend and
copies the static files into the Python image, which serves them next to the API.

Consequences the design must absorb:

- **Cold starts.** The first request after idle waits about a minute while Render
  spins the service up; a browser sees Render's own loading page meanwhile. The
  database resumes in well under a second. The frontend's "waking up" state covers
  calls from a page that was already open: when a read gets no answer from the
  application, the frontend asks `/health` until the service is up and then asks
  once more, and after two minutes it gives up and offers to try again. A write
  that is safe to send twice is waited for and sent once more in the same way: a
  sync, a batch of streams, a choice about copies, a confirmed threshold, a
  history import, with or without a count accepted, an event set or changed, set
  aside or taken back, the week of windows, a single day set or given back, the
  preferences, the methodology chosen (16), and Generate, which names its week
  (10.2, "Sent twice"). Nothing else is sent again by itself: neither the login
  nor the logout is. An error status while `/health` answers is reported at once,
  because the service is up and failing, not asleep. **Verify:** what such a call
  receives from a sleeping service has not been measured (no answer, an error
  status, the host's loading page, or a request held until the service is up); two
  attempts on 2026-11-30 found the service awake. The frontend handles all four.
  - A third attempt, on 2026-12-01, found it awake as well, twenty minutes after
    our own last request: the address is public, and something else had asked in
    between. From outside there is no telling whether the service sleeps without
    waking it, so catching it asleep is a matter of luck.
  - What is known: Render's page says only that it shows a loading page to
    connecting browsers while the service starts (Appendix B). And earlier on
    2026-12-01, in passing, a plain `GET /health` to the sleeping service had no
    answer within 60 seconds, while the next request, seconds later, was answered
    at once. That fits a request that is held, for a client that is not a
    browser. It is not the measurement of a page's own call.
  - On 2026-12-02, in passing, a plain unauthenticated `GET` to the sleeping
    service was held 58.5 seconds and then answered 200. It is again a client that
    is not a browser, so it does not settle what a page's own call receives.
- **Migrations at start.** With no pre-deploy command, the container runs the
  migrations each time it starts, before it serves. A failed migration stops the
  container, and Render keeps the previous deploy running.
- **A stalled database.** Connections give up after 10 seconds instead of hanging,
  and `/health` needs no worker thread, so it answers even then (section 16).
- **Behind proxies.** Cloudflare and Render's own proxies sit in front of the
  container; they terminate TLS and redirect HTTP to HTTPS. The connection the
  application sees comes from a proxy on the same machine. Three proxies append to
  `X-Forwarded-For`: Cloudflare adds the caller, Render's edge adds Cloudflare, and
  Render's internal proxy adds the edge. Whatever the caller puts in that header is
  passed along in front of those three, so only the last three entries can be
  trusted, and `render.yaml` sets `TRUSTED_PROXY_HOPS` to 3 (section 5.6). Render
  does not document this chain: it was read from the running service's security log
  on 2026-11-30, and that log is where to look if the login limit misbehaves.
- **No in-process scheduler.** A sleeping service cannot run its own cron. Scheduled
  work is triggered from outside (section 5.5).
- **512 MB of memory.** Activity streams are processed one activity at a time; no
  job loads the full history into memory.
- **1 GB of storage.** Streams are stored as one compressed array per activity and
  channel, not one row per second (section 6).
- **Nothing on local disk.** The container's filesystem does not survive a restart.
- **One process** (step C1 of the coach). The production image starts one uvicorn
  without `--workers`, and the coach rests on it: one turn at a time per
  conversation is held by a lock in the process's memory (`CoachTurns`, 15.5), which
  a second process would not see. A test reads the Dockerfile's command and fails if
  it names `--workers`. The lock dies with the process, so a restart cannot leave a
  conversation taken.
- **A long streamed request** (step C1 of the coach). A turn of the coach is answered
  as server-sent events for as long as the turn runs, 90 seconds by default and
  longer in the worst cases of 15.5: the first request of the application that is
  meant to last. The stream writes a keep-alive comment after every 10 seconds of
  silence, so a pause while the model thinks does not look idle to the proxies on
  the way, and its response says `X-Accel-Buffering: no`. How long the host lets a
  request run, and whether its proxies pass the events on at once or hold them,
  are not known (7.2, **Verify**). A turn the host cuts is not lost: what was
  stored stays, and the same message sent again continues it (15.5).

### 5.5 Scheduled jobs

A GitHub Actions scheduled workflow calls authenticated job endpoints on the service.
Nothing on the host can start them: a sleeping service cannot wake itself (5.4), and
Render has no free cron job (its cheapest costs at least $1 a month; read on
2026-12-01, Appendix B).

| Job | Frequency | Endpoint | From stage |
|---|---|---|---|
| Reconcile activities and wellness | Every 3 hours | `POST /api/internal/jobs/sync` | 1 |
| Publish the upcoming window | Daily | `POST /api/internal/jobs/publish` | 2 |
| Check for outside edits to published workouts | Daily | `POST /api/internal/jobs/drift` | 3 |
| Weekly adaptation | Sunday 20:00 athlete time | `POST /api/internal/jobs/adapt` | 4 |

**Built so far:** the sync job and the publish job. The sync job's endpoint is
`POST /api/internal/jobs/sync`, and
`.github/workflows/sync.yml` calls it every three hours, at minute 17 in UTC; the
workflow can also be started by hand. The sync job is part of stage 1 (17; decided
on 2026-12-01), because 7.2 makes the scheduled run the baseline that keeps the
data correct. A run every three hours does not replace the Sync now button (4.4)
right after a workout.

The publish job was built in step 14 of stage 2, on 2026-12-05. Its endpoint is
`POST /api/internal/jobs/publish`, and `.github/workflows/publish.yml`, "Scheduled
publish", calls it once a day at 09:27 UTC, ten minutes after the sync's run of
09:17; that workflow can also be started by hand. Both workflows run the same
script, `.github/scripts/call-job.sh`, with the same two Actions secrets, each in a
concurrency group of its own. Minute 27 of an hour in which the sync runs was
decided on 2026-12-01, with stage 2's plan (below); the hour, the run by hand, the
group of its own and the sync's two secrets are rulings of step 14. A run once a
day does not replace Planning's Publish (4.2) right after a Generate.

**Planned** (decided on 2026-12-01, with stage 2's plan). The first three points
were built in step 14 of stage 2:

- The publish job is the last step of stage 2. It follows the sync job in
  everything below: the job secret, work inside the request, `204` when it is done
  or has nothing to send, otherwise the status the screen's own button would get,
  no body, and a run of fixed length. It is step 14 of stage 2. What it does was
  built in step 13: `publish_once` in `app/api/publish.py`, the function behind
  Planning's Publish (`POST /publish/run`, 14.2, 16), which the job shares as the
  sync job shares `sync_once` (`app/api/jobs.py`).
- It runs once a day, at minute 27 of an hour in which the sync runs: the service
  is then still awake, so it costs no further hours (5.4). Built at 09:27 UTC.
- The script's sentences become one set per job. Built so: only the sentence for
  a `409` differs (rulings of step 14). The sync's is as it was, "The service
  cannot sync as things stand (409). Its Settings screen says why." The publish
  job's is "The service cannot publish as things stand (409). Publishing is turned
  off there, or no API key is set: Planning and Settings say which." A job of any
  other name gets "The service cannot run the `<job>` job as things stand (409).",
  which names no reason.
- The drift check comes in stage 3. Its two answers, overwrite and acknowledge
  (14.4), belong to the Planning screen that stage builds.

**What a job does.**

- It works inside the request and answers when it is done. Nothing is queued and
  nothing runs in the background: the host may restart the service or put it to
  sleep at any moment (5.4, 7.2). The work of one call is bounded, and what is left
  waits for the next run.
- The sync job does what the first call of Sync now does (7.2): the reconciliation
  in one transaction, one batch of streams, one batch of our own numbers, and the
  daily series.
- The publish job does what Planning's Publish does (`POST /publish/run`, 14.2),
  through the same function, `publish_once`: one publish of the window, from the
  athlete's today to 13 days ahead. Where writes are off it is refused before
  anything is read. With nothing to send or remove, or before the first sync made
  an athlete, it calls nothing and writes nothing.
- It is idempotent: called twice, the second call finds nothing to do.
- It answers with a status and no body, whether its work succeeded or not. The log
  of a workflow in a public repository is public, and even a count of new
  activities would say when the athlete trained. What a sync run found, and why
  one failed, is on the Settings screen, behind the login; for the publish job,
  see below. What stays public is when each run happened and whether it failed
  (see "What a run shows" below).
  - `204` when the work was done, and also when the same work was already being
    done: someone pressed Sync now at that moment.
  - When the work fails, the status Sync now would get. `409` when the service
    cannot sync as things stand: no API key is set, or much of what is stored is
    missing (7.2). `502` when Intervals.icu refused the key or could not be
    reached. `503` with `Retry-After` when it limits the calls.
  - The sentence that goes with such a status stays behind the login. One of them
    holds counts of activities.
  - The publish job answers `204` when the publish ran, whatever it sent, nothing
    included, and also when another publish was running: someone pressed Publish
    at that moment, or a run by hand. Otherwise it answers the status Publish
    would get: `409` where writes are off, or where no API key is set and there is
    something to send or remove (with nothing to do it answers `204`, key or no
    key); `502` when Intervals.icu refused the key or could not be reached, an
    answer that lacks an event sent included; `503` with `Retry-After` when it
    limits the calls (rulings of step 14). A failure can leave part of the work
    done, as a failed Publish does: a removal stored before a failed upsert stays
    stored (14.2).
  - Nothing behind the login records a run of the publish job or why one failed:
    no screen keeps its error as Settings keeps the sync's. Planning says whether
    writes are off and Settings whether an API key is set, the two causes of its
    `409`; and Planning's "Last published on" is the latest time a session that is
    published now was sent, whether the job or the button sent it (4.2).

**Who may call.** A job endpoint takes a shared secret in a header, and no session.
While no secret is set on the service, every job call is refused.

- The secret is sent as a bearer token, `Authorization: Bearer ...`, and compared
  in constant time. It has at least 32 characters, like the session's; a shorter
  one stops the service at start-up.
- A session does not open a job, and the job secret opens no route behind the login.
- While no secret is set on the service a call answers `403`; a missing or wrong
  secret answers `401`. The two differ because the status is all the caller's log
  shows: it has to say which side is not set up.
- A refused call is logged with the caller's address, like a refused login (5.6),
  and never with what it sent.

- The workflows need two values: the job secret, and the address of the service,
  which is deliberately not written in this repository. Both are GitHub Actions
  secrets of the repository, and the job secret is in the host's environment too
  (5.6). GitHub redacts secrets in logs and does not pass them to a workflow that
  was started from a fork.
- The job secret can start a job and nothing else. It reads no data.
- Each workflow first asks `/health` until the service is up, which takes about a
  minute from sleep (5.4), and only then calls the job. It gives up after five
  minutes.

**What a run shows.** The log of a run is public, and so are its times.

- The workflow's script prints one sentence, at the end, and nothing while it
  works. It never prints the address, the secret, or anything the service or
  curl says: an error of curl's names the host, and GitHub hides a secret only
  where its whole value appears.
- Every run takes the same time, four minutes. A sync that brings in a new
  activity takes longer than one that finds nothing, by the time it takes to fetch
  its streams, so the length of a run would say in which three hours the athlete
  trained. A run that asked nothing of the service, because a secret is missing,
  is not made longer.
- Any answer but `204` fails the run. The sentence says which side to look at: the
  two copies of the secret, the service, or Intervals.icu. A failed run is then a
  true record that no sync happened, which line 6 of stage 1's list (17) counts.
  A failed run of the publish job says that its publish did not finish: it did
  nothing, or part of its work (14.2).
- The script is tested against a stand-in for the service and against the
  application itself, with nothing real called.

**What the schedule promises** (GitHub's documentation, read on 2026-12-01;
Appendix B).

- It is free on GitHub's standard runners for a public repository.
- It is best effort. A run can start late, and under heavy load it can be dropped.
  The start of an hour is the busiest time, so the schedule names another minute.
- It runs the workflow as it stands on the default branch.
- **It stops after 60 days without activity in the repository.** This was marked
  Verify, and the documentation confirms it for public repositories. It does not
  say what counts as activity, or whether a warning comes first. Turning the
  workflow on again is one click in the Actions tab. Nothing is built to keep the
  schedule alive against that limit. Instead, a sync that runs late must lose
  nothing (7.2, R23). A publish that runs late, or twice, sends only what is new
  or changed by then (14.2); while its schedule is off, nothing is published
  unless Publish is pressed on Planning.
- A failed run is reported to whoever created the workflow or last changed its
  schedule, if they have notifications for Actions turned on.
- A schedule is in UTC unless it names a time zone: the workflow syntax has a
  `timezone` key next to `cron`. **Verify** before the weekly adaptation relies on
  it (R24).

**What it costs.** Each run keeps the service awake for about a quarter of an hour.
Eight a day come to some 70 of the month's 750 free hours (5.4), and to about half
an hour a day of GitHub's runners, which a public repository does not pay for. The
publish job adds one run a day, ten minutes after the sync's run of 09:17, while the
service is still awake from it, so no further hours on a day both start on time; a
run that starts late, or follows a dropped sync, may keep the service awake about a
quarter of an hour more. It adds a few minutes a day of runners.

### 5.6 Authentication and secrets

- **Login:** one account, password only (no username). The password's Argon2id hash
  is an environment secret. A successful login sets a signed session cookie
  (`HttpOnly`, `Secure`, `SameSite=Lax`) that lasts 30 days from login. `Secure` can be
  switched off by configuration for local development over plain HTTP and is on
  everywhere else. Because the API serves the frontend (D21), everything is
  same-origin and no CORS setup is needed.
- **Brute-force protection:** at most 5 login attempts per client address in any
  15 minutes; further attempts are answered `429` with `Retry-After`. A successful
  login clears the count. The count is held in memory, which is enough for the single
  instance the application runs on.
- **Client address:** by default, the address that opened the connection. Behind the
  host's reverse proxies that would be a proxy, so `TRUSTED_PROXY_HOPS` says how many
  proxies append to `X-Forwarded-For`; the caller is that many entries from the right.
  Entries further left come from the caller and are ignored, so a made-up header
  cannot dodge the limit. With the setting at 0 the header is never read.
- **Security log:** refused logins are logged with the client address and the raw
  forwarded chain. Passwords are never logged. Refused job calls (5.5) are logged
  with the client address, and never with the secret they sent.
- **Secrets** live in the host's environment settings: session signing key, password
  hash, Intervals.icu API key, job secret, webhook secret, database URL, and since
  step C1 of the coach the model provider's key. The repository carries only
  `.env.example`.
- **The coach's settings** (step C1 of the coach, 2026-12-08). The application
  starts without any of them: without a provider, or without its key, the coach is
  off, `GET /coach` says it is not connected, and starting a conversation or sending
  a message is refused with "The coach is not connected: no model provider is set"
  (16). An empty value means not set for the provider, the key, the model and the
  effort. Each number is held to its range when the application starts, and one out
  of it stops the start with a sentence that names the variable.
  - `COACH_PROVIDER`: `anthropic`, or not set (the coach is off). Any other value is
    refused at start.
  - `ANTHROPIC_API_KEY`: the key of Claude's API, a secret (`SecretStr`). It is paid
    from the athlete's own credits (1.4). It is never logged and never put in an
    error, and it is given only to the library's client, which sends it to Anthropic
    with each request.
  - `COACH_MODEL`: the model a new conversation is pinned to, `claude-opus-5-5` by
    default.
  - `COACH_EFFORT`: how hard the model thinks, `low`, `medium`, `high`, `xhigh` or
    `max`; `medium` by default.
  - `COACH_FALLBACKS`: whether a request the model refuses may be answered by
    another Claude model on Anthropic's side; true by default (15.5).
  - `COACH_TURN_SECONDS`: the time bound of one request of a turn, 90 by default,
    from 10 to 600. It also bounds how long the library's client waits for one read
    of an answer, so in the worst case a turn lasts longer than this (15.5).
  - `COACH_TOOL_ROUNDS`: the tool rounds of one turn, 8 by default, from 1 to 20.
  - `COACH_MAX_OUTPUT_TOKENS`: the most tokens one call of the provider may write,
    thinking included, 16000 by default, from 1000 to 64000.
  - `COACH_TURNS_PER_DAY`: the turns the athlete may start in a day of their
    calendar, 50 by default, from 1 to 1000. The spend limit the athlete can set on
    the key in Anthropic's console is the second guard, outside the application.
- **A provider's error carries nothing of the provider.** The contract's errors hold
  no response body and no text of the provider's, and none is chained to the
  library's error. The adapter logs a failure by the library error's class and its
  HTTP status only, and the athlete is told one fixed sentence of ours (15.5).
- **One secret is also kept outside the host** (decided on 2026-12-01): the job
  secret, which the scheduled workflows have to send, is a GitHub Actions secret as
  well, next to the address of the service (5.5). It can start a job and read
  nothing. No other secret leaves the host.
- **Multi-user later:** per-user credentials move into an encrypted database column
  and Intervals.icu access switches from a personal API key to OAuth.
- **Health data** stays in the database. It is never logged and never committed.
- **Local and production databases are kept apart.** The application refuses a
  database on another machine unless `ALLOW_REMOTE_DATABASE` is set, and only the
  production image sets it. A working tree whose `.env` names the production database
  therefore cannot migrate or write to it. Production changes only through a merge to
  `main`.
- **Writes to Intervals.icu are kept to production the same way** (14.2): the
  application's client refuses every request to Intervals.icu that is not a read
  unless `ALLOW_INTERVALS_WRITES` is set to true (7.1). Built on 2026-12-02. That
  writes are on in production and off everywhere else was decided by the athlete
  on 2026-12-04 (step 13 of stage 2). Since step 13, `render.yaml` sets it to true
  for the production service, and nothing else in the repository names it, not
  the Dockerfile, Compose, a workflow or the lines of `.env.example` that are not
  comments, and a test says so. Off, a publish is
  refused before anything is read or sent (14.2). The command of 14.2 does not
  read it: it can write only when it is given `--send`.
  - **Confirmed on 2026-12-05** (it was marked **Verify**): Render applies a
    variable added to `render.yaml` to the service that already exists. Render
    asks for a `sync: false` value only when it first creates a service
    (`render.yaml`, README); a variable with a `value`, as this one has, is a
    different case. After the deploy of step 13,
    Planning's Publish block says whether writes are on (`writes_allowed` of
    `GET /publish/status`, 4.2, 16). On 2026-12-05 the athlete looked: writes
    were on in production, its Publish block does not say that publishing is
    turned off, and no value was typed into Render's Environment page by hand.
    If a service ever says "Publishing is turned off on this
    service.", the variable did not reach the service, and the athlete types
    `ALLOW_INTERVALS_WRITES` with the value `true` into the service's Environment
    page on Render, which restarts it. That is outside the repository, and the
    test above still holds. Until it is typed, every run of the scheduled publish
    there fails with its `409` (5.5).

---

## 6. Data model

Every table carries `athlete_id` directly or through its parent. Timestamps are stored
in UTC; "local date" always means the date in the athlete's time zone.

Primary keys are UUIDv7 values generated by the application. Planned-session ids are
published to Intervals.icu as `external_id` (section 14.2); ids that never repeat stay
safe to match on even if the database is rebuilt from scratch (R5).

| Entity | Key fields | Notes |
|---|---|---|
| `athlete` | name, time zone, Intervals.icu athlete id, sports practiced (`sports`), the weighting of the heart-rate load (`hr_weighting`) | One row in v1. The name and the time zone are the sync's to write, from Intervals.icu's profile; no route sets them (3.1). `sports` came with migration 0016 (step 1 of stage 3): an array of text, never null, whose default is the bike alone, so the row already stored and one a sync creates start with it. Only `PUT /athlete` writes it, in the order bike, run, swim, and only where it differs (16). The table holds that each entry is bike, run or swim (`ck_athlete_sports_known`), that there is at least one (`ck_athlete_sports_not_empty`), and that none is there twice (`ck_athlete_sports_once`, which counts where each of the three stands, since a check cannot hold a subquery); the three checks, their form and their names are a ruling of step 1 of stage 3. The order is the application's, not the table's. `hr_weighting` came with migration 0020 (step 4 of stage 3, 2026-12-07): the weighting of the heart-rate load, a double, empty until the athlete chooses one of the two published constants (3.1, 8.5). Only `PUT /athlete` writes it, and only where it differs. The table holds that it is 1.67 or 1.92 (`ck_athlete_hr_weighting`; a ruling of step 4 of stage 3) |
| `threshold` | sport, kind (ftp, threshold_pace, css, lthr, max_hr), value, source (manual, imported, estimated), valid_from, confirmed at | Versioned: one row per value the athlete confirmed, and rows are only ever added (3.1). The value that holds on a day is worked out from them: the latest `valid_from` not after it, and of several for one day the one confirmed last. Plans read the value that holds on the plan date. The table takes every kind named here; which can be confirmed is the application's to say: since step 2 of stage 3 the seven of 3.1, the bike's FTP, LTHR and maximum heart rate, the run's threshold pace, LTHR and maximum heart rate, and the swim's CSS, with no migration; since step 4 of stage 3 nine, the swim's LTHR and maximum heart rate added, again with no change to the table. `value` is in the unit of its kind: watts for an FTP, beats per minute for a heart rate, whole seconds per kilometre for a threshold pace, and seconds per 100 m for a CSS, whole or half (decided by the athlete on 2026-12-06, step 2 of stage 3) |
| `activity` | Intervals.icu id, sport (bike, run, swim, other) and Intervals.icu's finer type, start time, local date, durations, distance, average power, average HR, indoor flag, measured-power flag, source, device, raw payload, deleted-at, when its streams were read and why a request for them was refused, duplicate group, canonical flag. Intervals.icu's own normalized power and load, and the FTP it used, are kept in `intervals_` columns, and since migration 0018 (step 3 of stage 3) the threshold pace it used and its load from pace (`intervals_threshold_pace`, `intervals_pace_load`). Our own normalized power sits next to them, with the version of the formulas that produced it, and our own load with the FTP it was worked out with and whose that FTP was (`load_ftp`, `load_ftp_source`: `ours` or `intervals`), or for a run or a swim the threshold pace and whose it was (`load_pace`, `load_pace_source`), or for a heart-rate load the LTHR, maximum and resting heart rate and whose the first two were (`load_lthr`, `load_max_hr`, `load_rest_hr`, `load_hr_source`). Since migration 0020 (step 4 of stage 3) Intervals.icu's heart-rate load and the LTHR, maximum and resting heart rate it recorded (`intervals_hr_load`, `intervals_lthr`, `intervals_max_hr`, `intervals_resting_hr`), and the time at each heart rate (`hr_time`) | Our normalized power is computed from the stored streams (section 8). Our load is derived: it follows from the stored normalized power, the moving time and the FTP of the activity's day, is rebuilt whole and written only where it differs (8.5, 8.9). The FTP and whose it was are set with it by the same rebuild, and are both empty when there is no load of ours. A run's or a swim's load follows instead from the moving time, the distance and the threshold pace of its day (8.5), and `load_pace`, in seconds per kilometre for a run and per 100 m for a swim, and `load_pace_source`, `ours` or `intervals`, are set with it in the same way. Migration 0018 (step 3 of stage 3, 2026-12-07) added the four columns: `intervals_threshold_pace`, a speed in metres per second as Intervals.icu sends it, and `intervals_pace_load` were filled from the stored payload where it holds them as JSON numbers, and the sync keeps them the same way, so the first sync after the migration writes nothing; `load_pace` and `load_pace_source` started empty. The table holds that `load_pace_source` is one of the two words (`ck_activity_load_pace_source`), that the two are set together (`ck_activity_load_pace_with_source`), that `load_pace` is above zero (`ck_activity_load_pace`), and that no row holds both `load_pace` and `load_ftp` (`ck_activity_load_pace_or_ftp`). Migration 0020 (`0020_activity_heart_rate_load`, step 4 of stage 3, 2026-12-07) added nine columns: `intervals_hr_load`, `intervals_lthr`, `intervals_max_hr` and `intervals_resting_hr`, doubles filled from the stored payload's `hr_load`, `lthr`, `athlete_max_hr` and `icu_resting_hr` where it holds them as JSON numbers, as they were sent, and kept by the sync the same way, so the first sync after the migration writes nothing (7.1); `hr_time`, bytes, empty until the pass that computes our numbers fills it (8.9); and `load_lthr`, `load_max_hr`, `load_rest_hr` (doubles, beats per minute) and `load_hr_source` (`ours` or `intervals`), empty until the rebuild of the loads sets them. A heart-rate load's resting heart rate is always the wellness record's of the day, so `load_hr_source` says whose the LTHR and the maximum were. `hr_time` holds the seconds spent at each whole heart rate, item b being the seconds at b beats a minute, from 0 to the highest heart rate with time, packed as a channel is (little-endian float64 compressed with zlib, `encode_hr_time`); an activity whose heart-rate stream has no sample that counts holds the empty list, which is not empty: empty means not worked out yet, or no time and heart-rate stream. The table holds that `load_hr_source` is one of the two words (`ck_activity_load_hr_source`), that the four are set together (`ck_activity_load_hr_with_source`), that the resting heart rate is above zero, below the LTHR, and the LTHR below the maximum (`ck_activity_load_hr_order`), and that no row holds `load_hr_source` beside `load_ftp` (`ck_activity_load_hr_or_ftp`) or beside `load_pace` (`ck_activity_load_hr_or_pace`); the columns' names and the checks, their form and their names are rulings of step 4 of stage 3, the columns themselves decided by the athlete with the step's plan. `dedup_group_id` is shared by the copies of one workout and `is_canonical` marks the one that counts (7.3); an activity counts when it is canonical and not deleted |
| `activity_stream` | activity, channel (time, power, heart rate, cadence, speed, distance, altitude), sample count, compressed array | One row per activity and channel. The array is little-endian float64 compressed with zlib; a missing sample is NaN, so every channel is as long as `time`. `time` is stored because sampling is uneven (7.1). Altitude is kept for the run model (8.3). Positions, torque and temperature are not stored: nothing uses them, and positions show where the athlete lives and trains |
| `activity_curve` | activity, kind (power, pace), durations, best values | Mean-maximal curve per activity |
| `activity_flag` | activity, kind (power_spike, hr_dropout, gap), start and end in seconds from the start of the recording | A stretch of the recording that a stream check does not trust (7.4). A stretch is flagged once for each kind. Derived from the stored streams: written only by the pass that computes our numbers (8.9), and only where it differs |
| `dedup_choice` | activity, choice (counts, alone), chosen at | The athlete's own word on a recording and its copies (7.3). One row per activity at most. Written only when the athlete chooses; the pass that marks copies reads it and never writes it |
| `wellness_day` | local date, resting HR, HRV, sleep duration, sleep score, Intervals.icu's own fitness and fatigue | From Intervals.icu wellness. The last two are kept for the data check (8.8) |
| `daily_load` | local date, sport or `all`, load, the part of it that counts toward fitness, fitness, fatigue, form | Derived from the activities that count; rebuilt whole and written only where it differs (8.9). Ramp is worked out when read |
| `goal` | type (event, marker, base), name, discipline (triathlon, cycling, running, swimming), sports, event day, distance in whole metres, duration in seconds, target in seconds, priority (A, B, C), status (active, set aside) | Section 3.2. The application writes only cycling events so far, and no target. The table holds that an event has a day, a priority, a discipline, and a distance or a duration. An event is changed in place and never deleted: it is set aside instead. Whether it is past or in force is worked out when read, and so is the rule of one event in force, which is the application's and not the table's: an active event whose day has passed stays active. The base has no row |
| `availability_window` | weekday, start, end, allowed sports (none: any sport) | The weekly template (3.3). Times are on the athlete's clock, with no time zone. The table holds that a window ends after it starts, and one window per weekday and start. Written only by saving the week, which replaces it whole and writes only where it differs |
| `availability_override` | local date, windows (start, end and allowed sports of each) | A single day (3.3): one row per day, and an empty list means unavailable. The windows are kept by start, their sports in the order bike, run, swim. A row whose day has passed stays; only the athlete removes one |
| `planning_setting` | most sessions a day (1 or 2, default 2), most minutes a week (none: the windows are the limit), long ride day, rest day, where easy rides go (trainer or outdoor, default trainer), long run day (`long_run_day`, none by default), the brick days (`bricks`, none by default), the methodology chosen (`methodology_id`, none by default) | The limits on the week (3.3), the preferences and the methodology chosen (3.4). One row per athlete, made by the first save that says something other than the defaults, which hold until then. The table holds that the long ride day and the rest day differ, and that the long run day is a weekday that is neither the rest day nor the long ride day; that it is not the day after the long ride is the rule's alone (3.4). Saving the week writes the two limits, saving the preferences the long ride day, the rest day, where easy rides go, the long run day and the brick days, and choosing a methodology its id, each leaving the rest as it is. `long_run_day` came with migration 0017 (step 8 of stage 3), nullable, with no row changed. `bricks` came with migration 0021 (`0021_planning_setting_bricks`, the brick step of stage 3), a JSONB object of weekday to the kind of brick picked for it (`bike_run`, `swim_bike`, `swim_run`, `swim_bike_run`), not null and `{}` by default, with no row changed; the table holds only that it is an object (`ck_planning_setting_bricks`), and which days and kinds go together is the rule's alone (3.4). `methodology_id` came with migration 0013, with no row changed. It has no foreign key, since the files are not in the database, and an id no longer installed counts as none chosen |
| `plan` | made at, the Monday of the week it generated (`week_start`), methodology id, methodology file hash, parameters | One row per Generate that stores a plan (10.2, "The plan as built"); earlier plans are kept and never deleted (decided by the athlete on 2026-12-04, step 11 of stage 2). The athlete's newest plan is the latest `made_at`, and of two at one instant the greater id; a week belongs to the newest plan that generated it. `made_at` is the application's clock. The table holds that `week_start` is a Monday and that the hash is 64 lowercase hex characters, the SHA-256 of the file's bytes, which makes the plan reproducible (9.1). `parameters` keeps a copy of the inputs the plan was made from, because the goal, the availability and the preferences are changed in place and keep no earlier version (3.2, 3.3; decided on 2026-12-02): its version, today, the week, the A event (name and day) or none, the weekly template, the seven days' windows, the limits, the preferences, the thresholds, the levels, the reference load, the fitness, the last day of the bike's series (since step 10 of stage 3, of the series of all sports, 10.2), the first place in the cycle, the ceilings by phase, and the plan the week before comes from with its place in the cycle, or none (`parameters` in `app/planner/stored.py`). Since step 6 of stage 3 the thresholds of the copy are written as a session's snapshot is (`planned_session`, below), `threshold_pace` and `css` only when it holds them, so a copy of stage 2 reads back unchanged and its version stays 1 (`PARAMETERS_VERSION`); two copies that differ by a threshold pace or a CSS are not the same plan (10.2; a ruling of step 6 of stage 3, approved by the athlete with the step's plan on 2026-12-06). Since step 9 of stage 3 the copy also holds the plan's sports (`sports`) only when they are not the bike alone, and the long run's day among the preferences only when the run is planned, so a bike plan's copy is byte for byte as before and the version stays 1 (10.2, "The week as built across sports"). Since the brick step of stage 3 the copy's preferences hold `bricks`, a list of `[weekday, kind]` pairs in weekday order, of the athlete's bricks whose kind's sports are all planned, only when there is one, so a bike plan's copy is byte for byte as before and the version stays 1 (10.2, "Bricks as built"). Since the week brief of stage 3 (2026-12-08) the copy holds `brief`, the week's brief with only the fields it sets, and beside it `brief_by` (`athlete`) and `brief_why` (text or null), all three only for a plan made with a brief that sets something; and `bricks_asked`, the `[weekday, kind]` pairs the week was asked to hold, in weekday order, the empty list for none, only when the preferences hold a brick the plan reads or one was asked. `brief_by` and `brief_why` change no number and are not compared (`NOT_COMPARED`). A copy stored before reads its bricks asked from `bricks` (`bricks_asked` in `stored.py`). Its `levels` hold, since the same step, the level each key template was last planned at, a level of 0 left out (10.2). So a plan with no brief, no brick day and no level set above the first has a copy byte for byte as before and the version stays 1 (10.2, "The week brief as built") |
| `plan_phase` | plan, name (base, build, peak, taper), first day, last day, why no week can be built (`no_week_case`, `no_week_broken`) | One row per phase of the plan's outline (10.2), one per first day. The table holds the four names and that the last day is not before the first. `no_week_case` is set for a phase whose ceiling is 0: one of the week builder's refusals or `nothing_fits`, a list the table does not hold since the cases are the planner's; `no_week_broken` the ids of the invariants in the way, empty unless the case has them, and set only with a case (10.2, R39). Both are null for a phase that has weeks |
| `plan_week` | plan, Monday (`week_start`), phase, kind (build, recovery, taper), planned days, target load, what set it (`set_by`: progression, ramp, ceiling, and since the week brief of stage 3 brief), what limited the easy riding (`limited_by`), above its target | One row per week of the plan's outline, one per Monday. The table holds the names, a Monday, planned days from 0 to 7 and a target that is a finite number from 0. `limited_by` and `above_target` are what the week builder answered, set on the week the plan generated and null together on every other. Migration 0024 (`0024_plan_week_set_by_brief`, the week brief of stage 3, 2026-12-08) widens `ck_plan_week_set_by`, keeping its name, to take `brief`, a week whose target its brief set (only the week a plan generates can be, 10.2); no row changed. Its downgrade puts the check of 0014 back, which the database refuses while a week set in a brief is stored: a stored plan is not removed to make room. That `set_by` takes `brief`, by migration 0024, is a ruling approved with the plan |
| `planned_session` | week (`plan_week_id`), local date, start time, sport, environment, template id, level, title, key flag, reason (key, long, fill), category (low, moderate, high), steps, duration in seconds, planned load, time per zone, threshold snapshot, place in a brick (`brick_leg`); who made it as it is (`origin`), whether it is locked (`locked`) and its status (`status`); what was published of it: Intervals.icu's id of its event (`remote_event_id`), the hash of what was last sent (`published_hash`), when it was sent (`published_at`), and the length in seconds and the load Intervals.icu answered (`remote_seconds`, `remote_load`) | One row per session of the week the plan generated; the outline's other weeks have none. The day and start are on the athlete's clock, with no zone. The title is the template's name in the methodology file, and the level an index from 0, null for a template without levels. The steps carry their resolved targets, and the snapshot the thresholds they were resolved against (`steps_to_json`, `snapshot_to_json`). Since step 6 of stage 3 the stored form holds a run's and a swim's steps too (a ruling of step 6 of stage 3, approved by the athlete with the step's plan on 2026-12-06): a step against `ftp`, `lthr` or `threshold_pace` is stored with exactly the six keys of stage 2, `kind`, `seconds`, `anchor`, `fraction`, `power_equivalent` and `resolved`; a step against `css` with `offset` in place of `fraction`, and with `metres` only when it is measured by distance. A snapshot is `{"ftp", "lthr"}` as in stage 2, with `threshold_pace` (seconds per kilometre) and `css` (seconds per 100 m) each written only when it holds one. So every row of stage 2 reads back unchanged. On the way back a stored step's anchor is read before its keys, which it decides, and a `"metres": null`, or a null `threshold_pace` or `css`, is refused: one left out is how none is written. No run or swim was stored before step 10 of stage 3, and until then the table held the bike as the only sport and the two environments. Migration 0019 (`0019_planned_session_every_sport`, step 10 of stage 3, 2026-12-07) widens the two checks, keeping their names: the sport is the bike, the run or the swim (`ck_planned_session_sport`), and the environment the trainer, outdoors, the treadmill, the pool or open water (`ck_planned_session_environment`), the environments of the methodology's schema (9.2). No row changed. Its downgrade puts the narrow checks back, which the database refuses while a run or a swim, or another environment, is stored: a stored plan is never deleted to make room (a ruling of step 10 of stage 3). The table holds a level from 0, a reason that is `key` exactly when the session is key, a duration above 0 and a planned load that is a finite number from 0. Its id is published as `external_id` (14.2). The five columns of what was published came with migration 0015 (step 13 of stage 2), nullable, with no row changed; only the publisher writes them (14.2). A session never published has all five null, and so does one whose event was removed because its week was replaced (R41). The table holds that the event id, the hash and the time are null together, that the event id is above 0, that a length and a load are from 0, and that there is no length or load without an event id; either is null for a published session whose answer gave none, or gave one outside 0 to 2^31 − 1, which the column cannot hold (a ruling of step 13). `brick_leg` came with migration 0022 (`0022_planned_session_brick_leg`, the brick step of stage 3), nullable, with no row changed: a session's place among the legs of its day's brick, from 1, or null for a session that is no leg. The table holds that it is null or from 1 to 3 (`ck_planned_session_brick_leg`); whether the legs of a day make a brick is the validator's (`S-BRICK`, 11.1). Generate writes it with the row, and it is not one of the publisher's five. `origin`, `locked` and `status` came with migration 0023 (`0023_plan_change`, step 11 of stage 3, 2026-12-07), each not null with a default, so every row stored before reads as Generate stored it: `origin` is `engine` for every session Generate stores and `manual` once a command changed it by hand; `locked` is false until a command locks it; `status` is `planned`, `skipped` (kept and marked, adding nothing to its week) or `deleted` (shown nowhere, its row kept) (decided by the athlete on 2026-12-07, step 11 of stage 3; 12.1, "Commands as built"). The table holds the two origins (`ck_planned_session_origin`) and the three statuses (`ck_planned_session_status`). Two questions are asked of a row, each in one place on the model, in a query or on a row: whether it stands (`PlannedSession.stands`: its status is `planned`) and whether it is listed (`PlannedSession.listed`: its status is not `deleted`). Whatever sums, checks, projects or publishes planned sessions reads those that stand; whatever shows them reads the listed ones and marks a skipped one (a ruling of step 11 of stage 3). Generate sets none of the three, the defaults standing; only `app/editing/store.py` changes them (below). The unit that is edited (12.1) and that is published |
| `session_match` | planned session, activity, duration ratio, load ratio, compliance class | Section 13.1 |
| `plan_change` | the plan (`plan_id`), when it was applied (`made_at`), actor, commands, before, after, violations, token | The history of 12.2: one row for each change applied to the sessions of the newest plan of a week, a change being a list of commands applied in order (12.1, "Commands as built"). It came with migration 0023 (`0023_plan_change`, step 11 of stage 3, 2026-12-07), empty. `made_at` is the application's clock. `actor` is `athlete`, the only actor the table takes (`ck_plan_change_actor`); the engine and the chat come with their stages. `commands` holds the list as it was sent, each command with its `type` and its fields; `before` every stored session the change touched, as it was, and `after` the same sessions as they became, then each session added, with its new id; `violations` the validator's violations of the week after the change, each with its invariant, case, where (week, day, start, step) and whether it was new, with no measured number and no sentence; and `token` the preview's (12.1), 64 lowercase hex characters (`ck_plan_change_token`). The shapes of the four JSON columns are `app/editing/stored.py`'s, which reads back only what it writes. A plan's changes are indexed in the order they were made (`ix_plan_change_plan_id_made_at`). It has a `created_at` like the other tables (a ruling of step 11 of stage 3). Only `app/editing/store.py` writes it, a row at a time, and no row is changed or deleted. Since step 13 of stage 3 a revert (12.4, "Undo as built") is a row like any other, whose `commands` hold the one `revert_change` naming, by its id, the change it reverts; its `before` and `after` are the sessions it set back, as they were and as they became, as for any change. `reverted_by` is not built and will not be (a ruling approved with the plan of step 13 of stage 3, 2026-12-08): rows are only ever added, and whether a change is reverted is worked out when read from the plan's changes (`reverted` in `app/editing/history.py`). No migration came with step 13 |
| `sync_state` | last success, last failure and its reason, what a sync refused over deletions found, counts from the last success and the first day it asked about, outcome of the last backfill | One row per athlete. There is no backfill cursor: what is left to fetch is read from the activities themselves (7.2). What a refused sync found (`last_refusal`: the two counts and the four days of 7.2) is cleared with the reason, and when a sync or an import fails on an error of Intervals.icu's |
| `webhook_event` | payload hash, received at, processed at | Idempotency |
| `conversation` | athlete, when it started (`started_at`), provider, model, title, when it was deleted (`deleted_at`) | One row for each conversation of the athlete with the coach (15). It came with migration 0025 (`0025_conversation`, step C1 of the coach, 2026-12-08), empty. It is pinned to the provider and the model that started it and is never continued on another, because its assistant messages keep the provider's own form of them (`native`, below), which only that provider takes back; a message to a conversation pinned to another provider or model is refused (16). `started_at` is the application's clock. The title is empty when the conversation starts and is set once, by its first message, to that message's first words cut on a word boundary to at most 60 characters, a cut ending in "…" (`title_of`); it is never changed afterwards. Deleting a conversation sets `deleted_at`, and from then on it is not found nor listed; its rows are kept, and a later step may purge them. The table holds that the provider and the model are not empty and that the title is at most 60 characters (`ck_conversation_provider`, `ck_conversation_model`, `ck_conversation_title`). An athlete's conversations are indexed newest first (`ix_conversation_athlete_id_started_at`). Deleting the athlete deletes them |
| `conversation_message` | conversation, its number in it (`seq`), role (user, assistant, tool), parts; of an assistant message the stop reason, the provider's own form (`native`), the model, the four token counts (`input_tokens`, `output_tokens`, `cache_read_tokens`, `cache_write_tokens`) and the unsupported numbers; of a user message the id its sender gave it (`client_id`) and how and when its turn ended (`turn_end`, `turn_ended_at`) | One row for each message, in the neutral form of the contract (15.5), migration 0025. Messages are numbered from 1 in the order they were stored, and a number is taken once in a conversation (`uq_conversation_message_conversation_id_seq`): a second writer that read the same last number fails instead of interleaving. `parts` is a JSON list of the message's text, tool calls and tool results, each an object with its `type`, the shapes `app/chat/stored.py` writes and alone reads back; a tool result keeps the JSON text the model was shown. `native` is the provider's own form of an assistant message, its content blocks as the library serializes them, kept so the same provider is handed its own blocks back unchanged, thinking blocks included, which Claude's API asks for; it is kept only on an answer that ended with text or asked for tools, and is null on any other message. The token counts are set on every assistant message the provider ended, and on no other. `unsupported_numbers`, a JSON list of the numbers as written, is set only on the last message of a turn the coach finished, by the number check (15.4), and is null elsewhere. A user message carries its `client_id`, taken once in a conversation (`uq_conversation_message_conversation_id_client_id`), letters, digits, `_` and `-`, at most 64. A turn is a user message and every message after it up to the next user message; its end is stored on that user message, null while it is unfinished: `end` (the coach finished), `rounds` or `time` (a bound), `max_tokens` (the length limit of one answer), `refused` (the model declined), `stopped` (the athlete stopped it or the connection closed) or `closed` (a new message came while it was unfinished). An end once stored is never changed. Named checks hold each column null where its role does not have it, the five stop reasons and the seven ends, a stopped message with no `native`, the four counts set together and from 0, and `turn_ended_at` set with `turn_end`. `created_at` is the application's clock, by which the turns of the athlete's day are counted (16). No message is changed once stored, but for its turn's end; only `app/chat/store.py` writes the two tables. Deleting the conversation deletes them |

**The plan's four tables** came with step 11 of stage 2 and migration 0014, which
only adds them. They hold only what the step writes (decided by the athlete on
2026-12-04, step 11 of stage 2). One Generate that stores a plan writes, in one
transaction, its `plan` row, a `plan_phase` row for each phase of the outline, a
`plan_week` row for each of its weeks and a `planned_session` row for each session
of the week it generated; a refusal, or a Generate whose plan is the one already
stored, writes nothing (10.2). No row of these tables is ever deleted by the
application, and until step 11 of stage 3 (below) none was changed but for the
five columns of what was published of a planned session, which the publisher
writes since step 13 of stage 2 (14.2): a week generated again is a new plan, and
the earlier one stays as it was, its sessions' published columns aside. They have
no `updated_at`. Deleting the athlete deletes them all.

Since step 11 of stage 3 (migration 0023) a session of the newest plan of a week
is also changed in place by a command, keeping its id, and sessions are added to
that plan's generated week as new rows of it (decided by the athlete on
2026-12-07, step 11 of stage 3; 12.1, "Commands as built"). `app/editing/store.py`
alone does that, writing only the rows whose session differs and storing one
`plan_change` row for the change; it never sets the five columns of what was
published, which stay the publisher's. Generate still changes nothing of an
earlier plan and stores a new plan each time (10.2). No row of these tables, nor
of `plan_change`, is ever deleted by the application: a deleted session is a
status (`planned_session.status`).

**Left for later steps.** The rows above once listed columns that step 11 of stage
2 did not build, because nothing wrote them yet; what is still not built:

- `plan`: a status. No step plans one yet.
- `plan_phase`: a focus, which belongs to marker goals (3.2, stage 3), and the
  names recovery and maintenance, which no planner phase has.
- `plan_week`: target hours and a recovery flag. The flag is replaced by the kind
  (build, recovery or taper); no step plans target hours.
- `planned_session`: the origin `chat`, with the conversation layer (stage 4, 15);
  a status of matching, with stage 4 (13.1); a rationale as text, for which the
  reason and its fixed sentence stand (10.1); and an external id, which needs no
  column of its own, since the external id published is the session's id (14.2).
  The remote event id and the published hash came with the publisher, step 13 of
  stage 2, in migration 0015 (above, 14.2, R2); the origin (`engine` or `manual`),
  the lock and the status (`planned`, `skipped`, `deleted`) with the commands, step
  11 of stage 3, in migration 0023 (above, 12.1).
- `plan_change`: the actors `engine` and `chat`, with the stages that make such
  changes. `reverted_by`, once listed here with undo, is not built and will not be
  (a ruling approved with the plan of step 13 of stage 3, 2026-12-08): rows of
  `plan_change` are only ever added, and whether a change is reverted is worked out
  when read (`app/editing/history.py`; 12.4, "Undo as built").

**Storage estimate.** Measured on real streams on 2026-11-30, the seven channels take
about 10 bytes per sample once compressed: 35 kB for an hour recorded once a second.
Ten hours a week is under 20 MB a year, which fits the 1 GB limit for decades. Float64
was chosen over smaller encodings because it keeps every number exactly as the API
sent it and the saving would be a few megabytes a year. Raw streams can always be
fetched again from Intervals.icu.

---

## 7. Ingestion

### 7.1 Intervals.icu API basics

Paths, parameters and field names below come from the API's OpenAPI document, read on
2026-11-30 (Appendix B), and were then checked with a real key the same day, against
an account holding a year of Zwift rides, wellness days from a Garmin watch, and
activities recorded by that watch (pool swims, runs and others). Every call answered
as described and every record was read without error. Strava imports were not in the
account, so that case stays marked **Verify**.

- Base URL `https://intervals.icu/api/v1`.
- **Auth for personal use:** HTTP Basic with the literal username `API_KEY` and the
  personal API key as the password. The key is generated under Settings → Developer
  Settings.
- Athlete id `0` in a path means "the athlete this key belongs to". One call found
  so far refuses it with a 403 and needs the athlete's own id: the activity power
  curves below. The events calls use `0` as well: the read answered with it on
  2026-12-02, and every write and the read of a single day on 2026-12-04, in the
  run of the command of 14.2.
- **Rate limits:** one per rolling 15 minutes and one per day (reset at midnight UTC),
  and a separate limit of 10 calls per second per address. Over a limit the API answers
  `429` with `Retry-After` in seconds.
- **Rate-limit headers:** the forum post on API access describes a pair on every
  response, `X-RateLimit-Limit: <15 min>,<day>` and `X-RateLimit-Remaining:
  <15 min>,<day>`. The replies to a personal key on 2026-11-30 carried neither header.
  The answers to the writes of the command of 14.2 on 2026-12-04 did carry them:
  2,500 calls in 15 minutes and 8,000 a day, nearly all of both left. The client
  reads them when they are there and does not depend on them.
- **How the client reads:** it records what the headers report, if anything. On a
  `429` to a read it waits and asks once more, and only when `Retry-After` is given
  and is at most a minute; otherwise it hands the wait to its caller. It repeats no
  read for any other reason, because the sync that uses it is idempotent and runs
  again on its own schedule.
- **How the client writes** (built on 2026-12-02, for the events of 14.2): a client
  sends nothing but reads unless it was built to write. The application builds its
  client from `ALLOW_INTERVALS_WRITES` (5.6), and with the setting off every request
  that is not a `GET` is refused before it is sent, with an error of its own
  (`IntervalsWritesOff`). A write is sent once and never sent again by the client:
  not after a `429`, whose wait goes to the caller at once, not after a timeout or a
  broken connection, not after a `5xx`. Only an answer from 200 to 299 is a success.
  A write that failed after it was sent may still have landed, so whoever would
  send it again has to make the second send harmless. The publisher (step 13 of
  stage 2, 14.2) is the only part of the application that writes; the command of
  14.2, run by hand, is the only other code that does. The publisher uses two of
  the writes: the delete of many by `id`, and the bulk upsert matched on
  `external_id`, which a second send does not copy, so it never reads the calendar
  before a write. Planning says a refused or failed publish in the sentences of
  `explain` (4.2, 16).
- **User agent:** Cloudflare sits in front of the API and may challenge a library's
  default user agent. The client sends a neutral one that names neither the athlete
  nor the project.
- **Errors** carry a path and a status, never a body, the reply's or the request's,
  since bodies are health data and errors end up in logs. A write's errors name the
  method as well. The path of an update or a delete of one event holds that event's
  id, so whatever prints or logs such an error masks the id, as the command of 14.2
  does.

| Data | Call | Notes |
|---|---|---|
| Athlete | `GET /athlete/0` | `id`, `name`, `timezone` |
| Activity list | `GET /athlete/0/activities?oldest=&newest=` | Local ISO dates; newest first. `start_date` is UTC, `start_date_local` is wall-clock time. Power as `icu_average_watts` and `icu_weighted_avg_watts` (normalized), load as `icu_training_load`, indoor as `trainer`. Two years can be asked for in one call. Activities without a power meter have no power fields but still carry a load. A run's or a swim's `icu_training_load` is its heart-rate load: measured on 2026-12-07 on the local copy of a year, it equals `hr_load` on all 7 runs and all 66 swims that count. A swim also carries the threshold pace Intervals.icu used, `threshold_pace`, a speed in metres per second (all 66; R49), and its load from pace, `pace_load` (65, with `pace_load_type` `SWIM`); no run in the copy carries either. Since step 3 of stage 3 the sync keeps the two, where they are JSON numbers, as `intervals_threshold_pace` and `intervals_pace_load` (6, 8.5). An activity also carries Intervals.icu's heart-rate load, `hr_load`, and the LTHR, maximum heart rate and resting heart rate it was worked out with, `lthr`, `athlete_max_hr` and `icu_resting_hr`; on the local copy read on 2026-12-07 all four are JSON numbers where present, and `hr_load_type` is `HRSS` on every activity with a heart-rate load. Since step 4 of stage 3 the sync keeps the four, where they are JSON numbers, as `intervals_hr_load`, `intervals_lthr`, `intervals_max_hr` and `intervals_resting_hr` (6, 8.5, 8.8); anything else there, text or nothing, is kept as nothing. Some derived fields (`icu_ctl`, `icu_atl`, `icu_rolling_ftp` and the like) change between two fetches of the same activity, so "has this activity changed" must look only at the fields that are stored. Every record names its streams in `stream_types`. **Verify** on Strava stubs |
| Activity streams | `GET /activity/{id}/streams?types=` | A list of `{type, data}`; `types` takes a comma-separated list, and only the named streams that exist come back. A Zwift ride has `time`, `watts`, `heartrate`, `cadence`, `velocity_smooth`, `distance`, `altitude`, `torque` and `latlng`; a pool swim has `time`, `heartrate`, `cadence`, `distance` and `velocity_smooth`. Every stream of an activity has the same number of samples. `time` holds each sample's offset from the start in elapsed seconds, and its last value is the activity's elapsed time. A pause shows as a jump in `time`, not as empty samples. **Sampling is not always one per second** (measured on 38 activities on 2026-11-30): Zwift rides, pool swims and runs have one sample per second, but the watch records other activities (outdoor rides, Pilates, strength work) at uneven steps, mostly 2 to 10 seconds. Nothing may assume a fixed rate without reading `time` |
| Original file | `GET /activity/{id}/file` | Gzipped FIT, GPX or TCX; fallback when streams are missing. Not available for Strava imports |
| Wellness | `GET /athlete/0/wellness?oldest=&newest=` | One record per local day, the day as its `id`. `restingHR`, `hrv`, `sleepSecs`, `sleepScore`, and Intervals.icu's own `ctl`, `atl`, `rampRate`, which are present on every day |
| Sport settings | `GET /athlete/0/sport-settings` | One entry per group of sports (`types`): `ftp`, `indoor_ftp`, `lthr`, `max_hr`, `threshold_pace`, `pace_units`, zones. A new account already has four groups (rides, runs, swims, other) with default values. A threshold pace is read as a speed in metres per second, whatever `pace_units` names, on the account of a thread on Intervals.icu's forum and because the read of 2026-12-06 fits it. Settled for the swim on 2026-12-07, by the swims' own threshold pace (below, R49); **Verify** for the run in our own account |
| Power curves | `GET /athlete/{id}/activity-power-curves?oldest=&newest=&type=Ride&secs=` | Each ride's best power at the durations asked for, in one reply: `secs`, and per ride an `id` and `watts` in step with it, null where the ride is too short. `type=Ride` includes virtual rides. For the data check (section 8.8). Needs the athlete's own id, not `0` |
| Events | `GET /athlete/0/events?oldest=&newest=` | The events on the athlete's calendar for the days asked for, both included; both days are always sent, `category` and `fields` only when asked for. The description lists `end_date_local`; how a real event over several days fills it, its last day or the day after, is not yet seen. The preview of 14.2 takes every day from an event's start to its end as taken, both included; if the end is the day after, that only makes it pass over a free day. A run does not rely on the preview's choice: it reads its day again and writes only when that read finds no event. Built on 2026-12-02 with the writes of 14.2. Read once with the real key on 2026-12-02, by the preview of 14.2, point 4, which says what it showed and what is still unseen; read again, a single day at a time, by the run of 2026-12-04. The publisher never reads it |

`uv run python -m app.ingestion.check` makes these calls with the configured key and
reports what came back as counts and names of things, with no personal values. It
reads no events. Of each group of sport settings it says whether the FTP, the
indoor FTP, the LTHR, the maximum heart rate and the threshold pace are set, the
name of `pace_units`, and the names of every field that came with a value; of a
threshold pace only yes or no facts about its form, from which its unit can be
told without the number being printed (step 2 of stage 3).

**The sport settings, read on 2026-12-06** with the real key, by that command, on
the athlete's yes, for step 2 of stage 3. Only names and yes or no facts were seen:

- Four groups, by their `types`: `Ride, VirtualRide, MountainBikeRide,
  GravelRide, TrackRide, Cyclocross`; `Run, VirtualRun, TrailRun`;
  `Swim, OpenWaterSwim`; and `Other`.
- `pace_units` is not set for the rides, `MINS_KM` for the runs and `SECS_100M`
  for the swims. The API's description lists `SECS_100M`, `SECS_100Y`, `MINS_KM`,
  `MINS_MILE`, `SECS_500M`, `SECS_400M`, `SECS_250M` and `NONE`, and gives
  `threshold_pace` as a number with no unit.
- No field is named for a CSS in any group: the swim's threshold is its
  `threshold_pace`. Every group holds an LTHR and a maximum heart rate, the swims'
  too. The runs' threshold pace was not set in the account; the swims' was.
- The swims' threshold pace is below 30; 100 over it and 1000 over it are whole
  numbers; and 60 times it is a whole number. So it is not in the unit
  `pace_units` names, seconds per 100 m: no CSS is below 30 seconds per 100 m.
  It fits a speed in metres per second made from a whole number of seconds per
  100 m, since 100 over it is whole. It also fits minutes per 100 m, whenever
  the seconds per 100 m divide 6000, as 100 or 120 do: then 60 times it is
  whole, and 100 over it and 1000 over it are too. Read as a speed, 60 times it
  being whole says the same of its seconds. So the read alone does not tell the
  two apart.
- A thread on Intervals.icu's forum,
  <https://forum.intervals.icu/t/not-a-bug-run-threshold-pace-units/123710>
  (March 2026), shows a run group of a user of the API whose `pace_units` is
  `MINS_KM` and whose `threshold_pace` is a speed in metres per second. The
  answer there says that Intervals.icu always stores SI units, metres per second
  here, and that `pace_units` only says how a pace is shown, for a client to
  convert by. It is a forum thread, not the API's description, and says nothing
  of our own account.
- So **a threshold pace is read as a speed in metres per second, whatever
  `pace_units` names**, for the run and for the swim, on the forum thread's
  account and because our read fits it.
- **Verify, for both sports** in our own account, as step 2 of stage 3 left it;
  for the swim it is settled since (next point). For the swim our read ruled
  out the unit `pace_units` names and fits a speed, without ruling out minutes
  per 100 m. For the run nothing was seen, because the account holds none (R49).
  It is settled by the athlete's eyes: "What Intervals.icu holds" on Settings
  (4.4) offers the pace as we read it, and it is right when it is the pace
  Intervals.icu's own settings page shows. When the athlete says it is, the
  statement is confirmed for that sport and this section is brought up to date.
  For the run, also the check command, once a run threshold pace is set.
- **Settled for the swim on 2026-12-07** (step 3 of stage 3), by a measurement on
  the local copy of a year, read only, counts only. Each swim's record carries
  the threshold pace Intervals.icu used for it (`threshold_pace`) and its load
  from pace (`pace_load`). Of the 65 swims with both, our swim load of 8.5 with
  that threshold read as a speed in metres per second agreed with `pace_load`
  within 3% or 2 points on 64; read as minutes or as seconds per 100 m, on at most
  1. So an activity's `threshold_pace` on a swim is a speed in metres per second,
  and no other reading agrees. The sport settings' field of the same name, the one
  Settings offers (above), is read in the same unit; the athlete seeing the CSS
  offered equal to the one Intervals.icu's settings page shows would confirm it
  for that field too. **The run's stays Verify**: no run in the copy carries a
  threshold pace or a load from pace.
- What stands between a wrong reading and a stored value: nothing is taken over
  until the athlete confirms it, having seen it; and a pace outside its
  threshold's bounds (3.1) is not offered. That leaves out a number kept in
  seconds, per kilometre or per 100 m, which read as a speed comes out at a few
  seconds; it does not leave out one kept in minutes, per kilometre or per
  100 m, which read as a speed can land inside the bounds as a wrong pace (R49).

Which group is read for each sport (`held_at_intervals`): for the bike, as in stage
2, the group virtual rides belong to, and without one the group of road rides, and
of it the indoor FTP where one is set, else the FTP; for the run the group of
`Run`, then of `VirtualRun`, then of `TrailRun`, for its threshold pace, LTHR and
maximum heart rate; for the swim the group of `Swim`, then of `OpenWaterSwim`,
for its threshold pace as the CSS and no heart rate, because the swim had none
here (3.1). Since step 4 of stage 3 (2026-12-07) the swim's group gives its LTHR
and maximum heart rate too, a value not set there, nothing or zero, being left
out as for the other sports: the swim has its heart rates since that step (3.1). A threshold pace becomes 1000 or 100 over the speed, in whole seconds
per kilometre or per 100 m, to the nearest whole second, a half going up. The
order of the run's and the swim's groups, the rounding, and leaving out a pace
outside its bounds are rulings of step 2 of stage 3.

### 7.2 Triggers

**Baseline: scheduled reconciliation.** Every run pulls activities and wellness for the
days since 14 days before the last run, and upserts them. This alone must keep the
system correct.

- **The window.** The first run asks about the last 14 days. Every later one asks
  from 14 days before the day of the last run that succeeded. That is the last 14
  days when runs follow each other, and more after a silence: a schedule that
  stopped (5.5), a holiday, a month's free hours used up (5.4).
  - A run on any day since the last one would have asked at least that far back.
    So a run that comes late finds what a run on time would have found: it delays
    data and loses none (R23).
  - Days are counted on the athlete's own calendar.
  - Only a run that succeeded counts as the last one: not a failed one, and not a
    history import.
  - No run asks further back than a history import does by default, 24 months.
    After a longer silence, import the history over more months, through the
    `months` of the call or of the command: the screen asks for 24 (4.4).
- The athlete row itself is created from the Intervals.icu profile on the first run
  and follows it afterwards: its name and its time zone. The sports practiced are
  the athlete's own, set on Settings since step 1 of stage 3, and a sync leaves
  them as they are (3.1).
- A second run on the same data writes nothing. An activity counts as changed only
  when a stored field differs, because Intervals.icu keeps recomputing other fields.
- An activity that is no longer in Intervals.icu is marked deleted and stops counting;
  it is not removed. This applies only inside the days that were asked about, and
  an activity that comes back is restored.
  - The usual 14 days are marked as they are found. A fortnight that a bad reply
    took away comes back with the next good one.
  - A run that asks about more than 14 days has a guard of its own: if it would
    mark more than 10 activities and more than a quarter of those stored for its
    window, it writes nothing. A history import is held to more than that (see
    Backfill below).
  - Nobody is asked to confirm a sync, and a sync has no way to accept deletions.
    So the refusal is kept as the reason of the last failed attempt, in its
    sentence and as what it found: how many stored activities are missing, of how
    many stored for the days asked about, the first and the last of those days, and
    the days of the first and the last activity missing (16). The Settings screen
    shows it and leads to the history import (4.4). A reply that is whole again
    lifts it, and so does a history import that accepted the deletions. A sync or
    an import that fails on an error of Intervals.icu's (the key refused, no
    answer, the rate limit) takes its place as the last failed attempt, and the
    counts and days go with it. Until then
    every run asks about the same days and brings nothing in.
- A record that comes back empty, such as a Strava stub (7.4), still names its
  activity, so the activity is not missing. A stored activity it names is left
  exactly as it is, deleted or not: it is neither marked deleted, nor restored, nor
  changed. One that is not deleted counts among those still there. A usable record
  still restores a deleted activity. Until 2026-12-02 an activity whose record came
  back empty counted as missing.
- Strava stubs (7.4) are counted in the result and not stored.
- One run at a time, in one transaction: a failed call leaves the data as it was.
- A run is started by the schedule, every three hours (5.5), and by hand: the Sync
  now button on the Settings screen (4.4) sends `POST /sync/run`, which answers
  with what it did.
- A run then fetches the streams of the activities it brought in (see Backfill
  below). If that part fails, the sync still stands and the streams stay pending.
- Last, it computes our own numbers for the activities that have streams, works
  out every activity's load again (8.5), and brings the daily series of load and
  fitness up to date (8.9), in that order: the series is made of the loads.

**Optimization: webhooks.** Intervals.icu can POST events such as `ACTIVITY_UPLOADED`,
`ACTIVITY_ANALYZED` (sent after a 60-second delay so several updates collapse into
one), `CALENDAR_UPDATED` and `SPORT_SETTINGS_UPDATED`. The body carries a `secret` to
check and an `events` array. A handler that does not answer `2xx` is retried with
exponential backoff.

- The handler verifies the secret, stores the event, answers `2xx` at once and
  processes it in the background.
- Processing is idempotent: the same event twice changes nothing.
- **Answered on 2026-11-30, by reading: a personal API key cannot register a
  webhook.** Webhooks belong to an OAuth application: they are set on the app's
  "Manage App" page, and the API itself has no call that registers one. An
  application is applied for through an online form and waits for approval. Asked
  on the forum for a webhook for API-key users, the developer answered on
  2026-10-13 that they are thinking about it, with no date (Appendix B).
- So webhooks wait until OAuth is adopted (stage 5), and the scheduled
  reconciliation is the only trigger until then. Look again if a webhook for API
  keys ships.
- Not stated anywhere, and only to be learned by applying: whether an application
  registered for one's own use is approved, and whether events for the owner's own
  account need the owner to authorize the application first.
- Read at the same time: a handler that fails is retried 8 times, the first after
  2 seconds and the last after 256, about eight and a half minutes in all, which a
  service that takes a minute to wake would still answer (R6).

**Backfill.** The history is imported when the athlete starts it from the Settings
screen (4.4), or with the command `python -m app.ingestion.backfill` on a development
database; nothing imports it by itself. 24 months by default; the `months` of the
call and of the command ask for more or fewer, while the screen always asks for 24.
Fitness needs at least 120 days of load to be meaningful.

- **Summaries.** The backfill is the reconciliation above over a longer window, in
  one transaction: activities and wellness go through the same upsert, stubs are
  counted and not stored, and a second run on the same data writes nothing. A year
  of activities is one reply of about 1 MB. Running it again is also how history
  that reached Intervals.icu late is picked up.
- **Deletions** (decided on 2026-12-02). Nothing else notices a deletion older than a
  sync's window, but one bad reply could mark a whole year. So an import marks as
  deleted only as many stored activities as it was told to accept. Told nothing, it
  accepts none: if any stored activity of the days it asked about is missing from
  the reply, it writes nothing and refuses, with the counts and days a refused sync
  keeps (above).
  - What it is told is a count, not a yes: `accept_deletions` in `run_backfill`,
    `confirm_deletions` on `POST /sync/backfill` (16), `--accept-deletions N` on
    the command. It goes ahead when at most that many are missing, and refuses
    again, with the new counts, when more are. So a repeat of the call, or a reply
    that has lost more by then, cannot accept more than the athlete saw.
  - Until 2026-12-02 an import refused only above 10 activities and above a
    quarter of those stored for its window, the guard a sync keeps. A plain import
    of 24 months could then mark up to a quarter of the history unasked, and lift
    a refused sync that way.
  - A refused import changes nothing and is not remembered: the athlete who started
    it is at the screen, and what the status says about the last sync stays. One
    that succeeds clears the reason of the last failed attempt, as a sync does.
- **Streams.** Fetched apart from the summaries, newest activity first, one
  activity per transaction, in batches bounded in number and in time (5.4). An
  activity whose streams were never read is still to be fetched: that is the whole
  record of progress, so a batch cut off by an error or a restart loses only the
  activity it was working on, and the next batch carries on.
- **Keeping streams current.** When a stored field that describes the recording
  changes (start, durations, distance, average or normalized power, average heart
  rate), the activity's streams are read again. A rename does not.
- **Refusals.** When Intervals.icu refuses the streams of one activity, the status
  is recorded on it and it is left alone until it changes. A failure that is not
  about one activity (network, key, rate limit) ends the batch.
- **On the host.** The free host may cut a long request short and may restart at
  any time (5.4), so no single call does the whole backfill and nothing runs in the
  background. `POST /sync/backfill` brings in the summaries, brings every
  activity's load and then the daily series up to date (8.9), and answers with the
  number of activities waiting for streams. It fetches no streams and computes none
  of our numbers. `POST /sync/streams` fetches one batch, at most 50 activities or
  about 20 seconds, then computes one batch of our own numbers and rebuilds the
  loads and the daily series (8.9). It answers with how many activities still wait
  for their streams and for their numbers. The caller repeats it until nothing is
  pending. How long the host lets a request run is not documented (**Verify**;
  Render's pages were read again on 2026-12-01 and still do not say); the batch is
  sized to stay far below any limit seen so far, and a batch that is cut off loses
  one activity's work.
  Since step C1 of the coach (2026-12-08) the application has its first request
  meant to last: a turn of the coach, streamed as server-sent events, 90 seconds by
  default (5.4, 15.5). It is not sized below a limit, since none is known: the
  stream sends a keep-alive after every 10 seconds of silence, and a turn the host
  cuts is continued by the same message sent again. How long the host lets such a
  request run, and whether its proxies pass the events on as they come, stay
  **Verify**. Step C2 of the coach built the panel without settling them: the
  athlete's own first turns on the deployed service after step C2 settle both
  (decided by the athlete on 2026-12-08). The athlete reports three things, whether
  the text arrived in pieces or all at once, whether a long answer finished, and any
  sentence the panel showed, and a documents follow-up records them here (R69).

### 7.3 Deduplication

The same workout can arrive twice, typically a Zwift ride that also reaches
Intervals.icu through Garmin Connect, or one that the watch recorded as well.

1. **Candidates:** two activities of the same athlete and sport family that share
   some time, and either share at least 80% of the longer one, or start within
   5 minutes of each other with durations within 5%.
   - A recording runs from its start for its elapsed time, pauses included, because
     devices pause differently.
   - The 80% is measured against the longer recording. Against the shorter, a
     warm-up file inside a long ride would be taken for a copy and dropped.
   - Recordings that share no time are never copies. Otherwise two short recordings
     made one after the other would pass the second rule.
   - Road and virtual rides are one family, and so are the kinds of run and of swim.
     Among all other activities, only two of the same Intervals.icu type are.
   - Copies of copies are one workout: everything that is linked forms one group.
   - A recording the athlete calls no copy (item 5) is linked to nothing, and does
     not link two others either.
2. **Canonical choice:** prefer, in order, the file with trainer power (recorded
   indoors with measured power), the file with heart rate, the longer recording, the
   earlier arrival at Intervals.icu. With nothing left to tell two copies apart, the
   one stored first. Before all of it comes the recording the athlete chose
   (item 5).
3. **Storage:** both rows are kept and share a `dedup_group_id`, which is the id of
   the copy stored first; among them only the canonical one has `is_canonical = true`.
   An activity with no copy is canonical and in no group. Load, curves and compliance
   use canonical rows only, through one shared definition of what counts: canonical
   and not deleted.
4. **When:** at the end of every reconciliation, sync or backfill, in the same
   transaction, so there is never a moment in which both copies count.
   - The rules are applied to the athlete's whole history each time, from a few
     stored fields. A copy and its original can sit either side of any window, and a
     group must never be left half updated.
   - A row is written only when its group or its flag changes, so a second run
     writes nothing.
   - A deleted activity leaves its group, and is judged again if it comes back.
   - Streams are fetched for every copy, because which one counts can change.
5. **Override:** the athlete has the last word, and says it about one recording at
   a time, on its page (4.1).
   - **Count this one.** It is the recording that counts in its group, whatever
     item 2 prefers. Between two recordings chosen in one group, the one chosen
     last counts.
   - **Not a copy.** It leaves every group and counts on its own. This is how two
     activities are marked as not duplicates: one of them is taken out. In a
     group of three the other two stay one workout.
   - **Taking it back.** Either can be undone, and then the rules decide again.
   - Choices are rows of their own (`dedup_choice`, section 6), which the pass
     reads and never writes, so no sync can undo one, and a sync after a choice
     still writes nothing. A choice stays with an activity that is gone from
     Intervals.icu and holds again if it comes back.
   - A choice takes effect at once: inside the request the copies are marked
     again over the whole history and the daily series is rebuilt (8.9). It runs
     under the lock of a reconciliation and is refused while one runs: a sync
     finishing at the same moment would mark the copies from what it read before
     the choice.
   - **Not built, on purpose:** marking as copies two recordings the rules did
     not link, the one case that needs both named. The remedy is to delete the
     extra recording at Intervals.icu, which also puts its fitness right; the
     next sync then stops counting it here.

**What Intervals.icu does itself.** When the same workout reaches it through two
direct connections, it is reported to keep both and to count both; it only replaces a
Strava copy with a direct one (**Verify**: forum reports, Appendix B; the account
used so far holds no duplicate at all). Where that holds, our fitness differs from
Intervals.icu's on those days by design, and the data check (8.8) has to allow for it.

Read again on 2026-12-01, and reading does not settle it:

- The developer's own posts, of 2020 and 2021, are about a Strava copy and a direct
  one: the two are matched by start, distance and elapsed time, and the Strava copy
  is removed.
- For two direct connections there is only a community FAQ, dated 2026-03-03: such
  pairs are not always removed, and the advice is to delete the extra recording by
  hand.
- Nothing says whether both copies count toward fitness.

The first real pair settles it (R17, R18). With one copy set aside here, the data
check of the days (8.8) says, as counts, whether the days after the pair still agree
with Intervals.icu's. If they do not, that points to both being counted there.

### 7.4 Data quality

- Activities imported into Intervals.icu from Strava come back from the API as empty
  stubs, and their webhooks are not sent. Garmin and Zwift must be connected to
  Intervals.icu directly. The Settings screen warns when a stub is seen:
  `GET /sync/status` reports how many the last sync and the last backfill counted.
  The account used so far holds none, so the warning has only been exercised with
  made-up records (**Verify**, 7.1). A stored activity whose record comes back as a
  stub is left as it is, and is not marked deleted (7.2).
- **Stream checks.** Three checks run on the stored streams of every activity, in
  the pass that computes our numbers (8.9), and each flags the stretches it does
  not trust. Built in stage 2, before the FTP proposal (8.2), which is the first
  number of ours that a bad stretch could reach and that the athlete then trains by.
  - The numbers below are defaults. Each was settled by a count on the local copy
    of a year of recordings, taken on 2026-12-01, as counts only.
  - **Power spike:** a run of samples above 2,000 W, on power that was measured.
    - No ride of 134 has a sample above 1,500 W. So the ceiling flags nothing
      today, and it cuts no real sprint.
  - **Heart-rate dropout:** no reading, or one under 30, for 10 seconds of
    recording or more, between the first reading and the last.
    - Before the first reading the sensor was not on yet, and after the last it
      was taken off. Neither is a dropout.
    - A pause inside the stretch does not make it longer.
    - Five stretches in 2 of 267 activities, and the same five at any limit from
      1 to 10 seconds.
    - A heart rate that stays on one value is not looked for. 118 activities hold
      one value for a minute or more, so on this data a stuck sensor cannot be
      told from a steady heart.
  - **Gap:** a jump in `time` across which `distance` went on, by 20 m or more and
    at 0.5 m/s or more.
    - A jump is a step of more than 10 seconds and of more than three of the
      recording's usual steps: a watch may record every few seconds (7.1).
    - Where the distance stood still it is a pause. A jump with no distance on
      one of its sides is called neither.
    - Of 349 jumps in 133 activities, 344 have a distance on both sides. In 331
      it moved under a metre, in 12 under ten metres, which is rolling to a stop,
      and in one it moved further. So a jump is a pause, nearly always.
    - The speed keeps out the drift of a position while a watch lies still
      through a long pause.
  - **What a flag changes.** Flagged power counts as zero watts in the power
    curve, as a pause does (8.2), and so it reaches no threshold estimate.
    Normalized power and load keep the samples as they were recorded: the load is
    what 8.8 holds against Intervals.icu's, which comes from the same samples.
    - Only the power ceiling can change a number in stage 2. The curve already
      counts time without samples as zero watts, so a gap lowers an effort and
      never raises one. Nothing of ours reads heart rate before stage 3. So a
      dropout and a gap only mark, and wait for the models that will read them.
      Since step 4 of stage 3 the heart-rate load reads heart rate, with rules of
      its own: a sample missing or below 30 counts nothing there, flagged or not
      (8.5). A flagged dropout still only marks (a ruling of step 4 of stage 3).
    - On the data of 2026-12-01 the checks mark three activities and change no
      number.
  - **Where they are kept:** `activity_flag` (6), one row for each stretch,
    written by the pass and only where it differs from what is stored. Streams
    that are read again take their flags with them.
  - **The data check** (8.8) sets a ride with a power spike aside. Our curve and
    Intervals.icu's differ there on purpose.
  - **On the screens** (4.1): a mark on the activity's card, and on the
    activity's page each stretch, from when to when, with what it was left out of.
- An activity with no usable stream still counts for load through its summary values.
- Text from devices is not clean: some device names arrive with stray control
  characters. Such characters are removed before text is stored or shown.

---

## 8. Athlete model

All formulas here are deterministic and unit-tested. A parameter value marked
"default" is a named constant next to the formula that uses it, in code, and where
this section left the value open the count that settled it stands beside it. The
application's settings, which come from the environment, hold none of them: changing
a default is a change to the code, with its tests.

### 8.1 Three-zone model

Methodologies describe intensity distribution in three physiological zones. Each
sport's own zones are used for workout targets and are mapped to the three zones for
distribution checks.

| Zone | Meaning | Bike (power) | Run (speed) | Swim (pace per 100 m) | Any sport (HR) |
|---|---|---|---|---|---|
| Low | Below the first threshold | ≤ 75% of FTP | ≤ 88% of threshold speed | Slower than CSS + 6 s | ≤ 89% of LTHR |
| Moderate | Between thresholds | 76–100% of FTP | 89–100% of threshold speed | CSS + 6 s to CSS | 90–99% of LTHR |
| High | Above the second threshold | > 100% of FTP | > 100% of threshold speed | Faster than CSS | ≥ 100% of LTHR |

These boundaries are **defaults** based on common threshold-anchored zone systems.
They approximate the first threshold, which this system cannot measure. They are
configurable and should be reviewed (item R9 in section 18).

**A week's shares count time by intensity.** The time of each planned step goes to
the zone of its target, so the warm-up, the recoveries and the cool-down of an
interval session are low time, and only its work above the second boundary is high.
The shares of the Polarized file (9.3) are set for this counting, which is why its
high share aims at 7% and not at the 20% of its name, a share of sessions. The
Pyramidal file's shares (9.6) are set for the same counting: its threshold work
lies between the two boundaries, so its moderate share comes from that work alone.
The validator applies it to `W-DIST` (11.1).

**The zone of a step** (decided by the athlete on 2026-12-03, step 9 of stage 2;
`app/planner/zones.py`). A target is a range, and a range may straddle a boundary.
A step's zone is that of the middle of its range, (low + high) / 2, against the
boundaries of its own anchor, so all of a step's time goes to one zone:

- `ftp`: low when the middle is at most 0.75; moderate when it is above that and
  at most 1.00; high above 1.00.
- `lthr`: low when the middle is under 0.90; moderate from 0.90 to under 1.00;
  high from 1.00. The step's fraction of LTHR is read, not the power it stands for
  (8.5).
- A middle within 1e-9 of a boundary counts as on it, so a middle that is on the
  boundary on paper is on it in floating point too. So `ftp` [0.74, 0.76] is low,
  and [0.95, 1.05] is moderate against `ftp` and high against `lthr`.

These boundaries are the defaults of the table above, still not reviewed by the
athlete (R9). None of the Polarized file's steps straddles one, nor any of the
Pyramidal file's.

**Built in step 6 of stage 3** (2026-12-06): a planned step of a run and of a swim
is zoned by the same rule, the middle of its range against its own anchor
(`zone_of` in `app/planner/zones.py`; a ruling of step 6 of stage 3, approved by the
athlete with the step's plan on 2026-12-06):

- `threshold_pace`: the range is fractions of threshold speed (9.2). Low when the
  middle is at most 0.88; moderate when it is above that and at most 1.00; high
  above 1.00.
- `css`: the range is an offset in seconds per 100 m from the CSS pace, a larger
  number being slower (9.2). Low when the middle is above 6 s; moderate from 6 s
  down to 0, both included; high below 0.
- A middle within 1e-9 of a boundary counts as on it, as for the bike.

These are the boundaries of the table above as written, and like the bike's they
are defaults the athlete has not reviewed (R9).

### 8.2 Bike

- **Power curve.** For each ride with trainer power, compute the best average power
  for a fixed set of 38 durations from 5 seconds to 4 hours, closer together where
  the curve bends most. The athlete's curve is the per-duration maximum over a
  rolling 90 days, and all-time.
  - It is worked out when it is read, from the stored curves of the rides, and not
    stored itself: the 90 days end today on the athlete's calendar, so a best effort
    leaves them as the days pass, whether or not anything was synced.
  - The last 90 days are today and the 89 days before it; the 90 before them end
    the day before those start.
  - When two rides tie at a duration, the later one holds the best.
- **Normalized power.** Take a 30-second rolling average of 1 Hz power, raise each
  value to the fourth power, average, take the fourth root. Streams have no samples
  for the seconds a recording was paused (section 7.1). Two choices were fixed by
  matching Intervals.icu on a year of trainer rides (8.8, measured 2026-11-30):
  - A pause is skipped, not counted as zero watts: the average runs over 30 samples
    in a row. This agreed within 1 W on 132 of 134 rides; counting pauses as zero
    agreed on 46.
  - Averages start at the 30th sample; the first 29 get no shorter window.
- **The power curve runs on the clock**, unlike normalized power: a pause counts as
  zero watts, so a rest in the middle of an effort is part of the effort, and a ride
  is as long as the time from its first sample to its last. Also fixed by matching
  Intervals.icu: with pauses skipped the 20-minute value agreed on 69 of 131 rides
  and the 60-minute one on 11 of 50; on the clock, on 130 and 49.
  - A power spike that a stream check flagged counts as zero watts as well (7.4).
    Like a pause, it lowers whatever effort holds it and can raise none.
- **FTP.** The working value is whatever the athlete confirmed (3.1). The model
  estimates one from the rides and holds it against the FTP in force; a proposal
  stands while the condition below holds. Built in stage 2, and decided on
  2026-12-01 after counts on the local copy of a year of recordings, taken that day
  as counts only. A year was simulated day by day, each day with its own 90 days.
  - **The estimate** is 95% of the best 20-minute power of the last 90 days.
    - The 90 days are the power curve's: today on the athlete's calendar and the
      89 days before.
    - It is read from the stored curves of the rides that count, and only from
      curves the current formulas produced. A curve of an older formula version
      waits to be computed again (8.9) and is not used meanwhile, as a load of an
      older version is not. How many rides of the 90 days still wait is part of
      the answer. The Statistics screen's power curve reads every stored curve,
      so while a recompute runs the two screens can differ.
    - It is worked out as watts × 19 / 20, because 0.95 × 230 is
      218.49999999999997 in floating point, and rounded to the nearest whole
      watt, a half going up: an FTP is a whole number (3.1). No day of the year
      landed on a half watt.
    - 134 rides have a stored curve and 131 of them reach 20 minutes. There is an
      estimate on 365 of 365 days.
  - **The cross-check** is the critical power of an ordinary least-squares fit of
    work (watts × seconds) on time, unweighted (`work = CP × t + W′`), over the
    best efforts of the same 90 days at the nine stored durations from 3 to 15
    minutes: 180, 240, 300, 360, 420, 480, 600, 720 and 900 seconds.
    - The 20-minute effort is left out, although this section said "between 3 and
      20 minutes". Among the ten durations it carries 57% of the fit's weight, so
      with it the cross-check largely repeats the estimate. The two agree within
      3% on 242 of 365 days with the ten durations, on 38 with the nine, and on
      127 with 3, 5 and 12 minutes alone.
    - It needs two durations. A ride that reaches 20 minutes has all nine: none of
      the 131 lacks one of the ten stored durations from 3 to 20 minutes. So "too
      few" has not been met in the data, and is tested with made-up rides.
    - Its difference is measured against the unrounded estimate:
      (critical power − estimate) / estimate.
  - **When there is a proposal.** Only an estimate above the FTP is ever proposed:
    its whole-watt value more than 2% above the FTP in force today, with the
    cross-check supporting it. The cross-check supports the estimate unless it is
    more than 3% below it; it may be higher by any amount.
    - **Why only upward.** A best effort shows what was ridden, never what could
      have been, so an estimate above the FTP is evidence and one below is not.
      And from stage 2 this application prescribes the trainer sessions from the
      FTP: a lowered FTP would lower the targets, and with them the next best
      efforts. Intervals.icu used one FTP all year, with no change, and the
      estimate is more than 10% below it on 365 of 365 days. The rule as this
      section first wrote it (agree within 3%, differ from the FTP by more than
      2%, either way), with the ten durations, holds a proposal on 242 days, every
      one to lower the FTP; with each confirmed on the day it appears, the FTP
      moves 8 times in the year, 4 up and 4 down. With upward proposals only,
      there is none in the year, with any of the three fits.
    - **Why the cross-check may be higher.** Twenty minutes ridden at an even
      pace give a nearly flat curve, whose fit is the 20-minute power itself,
      5.3% above 95% of it. Asking the two to agree both ways would keep the very
      test the 95% rule comes from from ever raising a proposal. This is settled
      by that argument, not by a count: on the year's data both readings raise
      nothing.
    - **The verdicts**, as the API names them (16):
      - `no_estimate`: no ride of the 90 days reaches 20 minutes.
      - `candidate`: no FTP is confirmed yet. Nothing is proposed, because nothing
        holds to measure against (3.1).
      - `proposed`: more than 2% above, and the cross-check supports it.
      - `unsupported`: more than 2% above, without the cross-check's support or
        with no cross-check.
      - `in_line`: within 2% either way, both ends included.
      - `below`: more than 2% below. Shown, never proposed.
    - Lowering stays the athlete's: the estimate is on the screen, with a way to
      confirm it, in every state that has one (4.4).
    - On the data of 2026-12-01 there is no proposal: the screen shows the
      evidence and says that the estimate is below the FTP.
  - **Nothing is stored.** The proposal is worked out when it is read, from the
    stored curves, the day and the FTP in force: the 90 days end today, and the
    verdict changes with every confirmation. There is no table for it.
    - There is no dismissal. A proposal shows on the Settings screen only. It
      ends when the FTP in force is one the estimate is no longer more than 2%
      above, the 2% being of that FTP: confirming the estimate itself brings this
      about, and so does confirming any higher value or one close enough below
      it. It also ends when the rides of the 90 days no longer give it: the best
      20 minutes leave the period, or the efforts from 3 to 15 minutes stop
      supporting the estimate. Until then the same evidence keeps proposing. A
      dismissal belongs with the first screen that announces a proposal somewhere
      else.
  - **Confirming it** is a confirmation like any other, with the source
    `estimated`, which the server holds to the estimate of that moment (3.1, 16).
    Rides that still wait do not block it.
- Outdoor rides have no power. They contribute to load through heart rate (8.5),
  from stage 3 on. Until then they bring Intervals.icu's own load (8.9).

### 8.3 Run

- **Threshold pace.** Confirmed by the athlete. Proposed from critical speed: a linear
  fit of distance against time for best efforts between 3 and 30 minutes on runs
  flagged as flat enough.
- **LTHR.** Entered by the athlete (for example, average HR of the last 20 minutes of
  a 30-minute time trial).

Built in step 2 of stage 3 (2026-12-06): the threshold pace is confirmed by the
athlete, typed or taken from Intervals.icu, in whole seconds per kilometre from
2:30 to 10:00 (3.1). The proposal from critical speed is not built: there is no
estimate of ours for the run (decided by the athlete on 2026-12-06), and which
step builds it is left to the plan of step 3 of stage 3. The run's LTHR and
maximum heart rate are its own, held against each other and never against the
bike's. The plan of step 3 of stage 3, approved by the athlete on 2026-12-07,
moved the proposal from critical speed to stage 5, with automatic threshold
detection (17). Since that step the threshold pace is what a run's load of ours
is worked out with (8.5).
- Pace is used as recorded. Grade-adjusted pace is a later improvement (R12).

### 8.4 Swim

- **Critical swim speed** from a 400 m and a 200 m best effort:

  ```text
  CSS (m/s) = (400 − 200) / (T400 − T200)        pace per 100 m = 100 / CSS
  ```

- Test times are entered by hand in v1. Detection from pool-swim lap data comes with
  automatic threshold detection in stage 5.
- Swim prescription and load use pace only. Since step 4 of stage 3 (2026-12-07) a
  swim whose load from pace is not on the athlete's own CSS takes a heart-rate load
  on the swim's own LTHR and maximum heart rate where those hold (8.5).

Built in step 2 of stage 3 (2026-12-06): `POST /athlete/thresholds/css-from-test`
(16) works the pace per 100 m out from the two test times as `(T400 − T200) / 2`
seconds, which is the formula above written for seconds:
100 × (T400 − T200) / 200. It is worked out in that exact form, never through a
rounded speed. The test times are whole seconds, so a CSS is whole or on a half
second, and it is stored so. Test times are refused when one is not above zero,
when the 400 m time is not slower than the 200 m time, and when they give a CSS
outside 0:50 to 5:00 per 100 m, the bounds of a CSS (3.1). Nothing is stored: the
CSS holds only once the athlete confirms it with its day, and the test times are
not kept (decided by the athlete on 2026-12-06, step 2 of stage 3).

### 8.5 Load per session

"Load" is a single number per session where one hour at threshold scores 100.

```text
intensity = session intensity / threshold intensity
load      = hours × intensity^k × 100
```

| Sport and data | Session intensity | Threshold | k |
|---|---|---|---|
| Bike with power | Normalized power | FTP | 2 |
| Run with pace | Average speed (later: grade-adjusted) | Threshold speed | 2 |
| Swim with pace | Average moving speed | CSS | 3 |
| Anything with HR only | See below | LTHR | – |

**HR-based load** is a heart-rate impulse: each second is weighted by an exponential
function of its HR reserve fraction, summed, and scaled so that one hour at LTHR
scores 100.

**Built in step 4 of stage 3** (2026-12-07; below, "Built in step 4 of stage 3").
It was moved from stage 1 to stage 3 on 2026-12-01, with the run and swim models
(R8). What stood until then, kept as history:

- It needed the LTHR and the maximum heart rate, which arrived with the `threshold`
  table in stage 2, and it has to weight each sample by the time it stands for: the
  watch does not record once a second (7.1).
- Until it was built every activity without trainer power brought Intervals.icu's
  own load (8.9). Measured on 2026-12-01 on the local copy of a year, that was 38%
  of all load: 11% of the bike's, from 9 outdoor rides, and all of the swims', the
  runs' and the other activities'. Every one of those activities has a heart-rate
  stream. From step 3 of stage 3 a run or a swim brought our load from pace on a
  day the athlete's own threshold pace or CSS holds, and Intervals.icu's own load
  otherwise (below, "Built in step 3 of stage 3"); outdoor rides and the other
  activities brought Intervals.icu's until heart-rate load, step 4 of stage 3.
- So through stage 2 the completed load of an outdoor ride was Intervals.icu's
  while its planned load was ours. The card says whose load it shows (4.1). Since
  step 4 of stage 3 the completed load of an outdoor ride is ours from heart rate
  once the athlete's own LTHR and maximum heart rate hold; its planned load is
  still worked out from the template's `power_equivalent` (below), unchanged.
- **The planned load of a session** (decided on 2026-12-01).
  - A trainer session gets the normalized power of 8.2 worked out over its planned
    steps, so planned and completed load share a formula.
  - An outdoor session is prescribed by heart rate (D3), for which there is no
    formula of ours before stage 3. Its template names, in the methodology file,
    the power range it stands for, and its planned load is worked out from that.
    It is data, reviewed with the file (R9), and no new formula.
  - Where it is written (built in step 8 of stage 2): `power_equivalent`, a
    fraction range of FTP, on the template's `lthr` target. Every `lthr` target
    must have one, and an `ftp` target cannot (9.2). In the Polarized file the
    outdoor endurance ride holds one, accepted by the athlete on 2026-12-02
    (9.3). The week builder of step 10 works the planned load out from it
    (below). The checks only read a session's planned load (`W-RAMP`, 11.1).
  - **As built** (step 10 of stage 2, decided by the athlete on 2026-12-03;
    `planned_load` in `app/planner/load.py`). Each second of the session, its
    steps in the order ridden and every repeat unrolled, counts as the middle of
    its step's range as a fraction of FTP; for a step by heart rate, the middle of
    its `power_equivalent`. That series goes through the normalized power of 8.2,
    and the load is hours × normalized power² × 100 with an FTP of 1, the hours
    being the session's planned time. So an hour of one step whose middle is m
    scores 100 × m².
  - It reads no resolved watts or beats, so it does not depend on the FTP's value:
    the same session has the same planned load for any athlete. Since step 6 of
    stage 3 that holds for a ride and a run, and not for a swim, whose planned load
    reads the CSS (below).
  - A session shorter than 30 seconds has no normalized power (8.2), and its
    planned load is 0 (a ruling).
  - An easy ride is one `work` step (a ruling), so every second of it counts the
    same and its planned load grows in proportion to its length.
  - **A run and a swim** (built in step 6 of stage 3, 2026-12-06;
    `planned_load(sport, items, snapshot)` in `app/planner/load.py`). Both follow
    the table above as written; they are rulings of step 6 of stage 3, approved by
    the athlete with the step's plan on 2026-12-06, and the signature and the load
    of no steps are rulings of step 6 of stage 3 made after that approval.
    - A run: hours × m² × 100, m being the mean of its steps' middles, each a
      fraction of threshold speed (9.2), weighted by their seconds. It reads no
      threshold, so the same run has the same planned load for any athlete. There
      is no 30-second rule.
    - A swim: hours × (average speed / CSS speed)³ × 100, so an hour at CSS scores
      100. A step by distance covers its metres, and a step by time covers
      100 × seconds / (CSS + the middle of its offsets) metres. It reads the CSS of
      the session's snapshot: the one planned load that follows a threshold,
      because an offset in seconds is a different share of a fast and of a slow
      CSS.
    - A session of no steps has no load, in every sport.
    - Should step 3 of stage 3 fix the completed load of a run or a swim on
      another variant, by matching Intervals.icu (8.8, below), the planned load is
      to follow it, so that planned and completed load share a formula. It did
      not: step 3 of stage 3 kept the table's variant for the swim, measured
      (below), and for the run, not measured, so the planned load of a run and
      of a swim is unchanged.

Source priority within a session: power, then pace, then heart rate. The exact
variants (for example, moving time against elapsed time for swims) are fixed by
matching Intervals.icu (8.8) as each model arrives: for rides with power in stage 1,
for runs and swims with pace in step 3 of stage 3, and for heart rate in step 4 of
stage 3. Fixed so far, for rides with power: the hours are moving time. With it the
load agreed within tolerance on 133 of 134 rides; with the time from start to
finish, on 67. For swims: moving time and distance ÷ moving time (below, "Built in
step 3 of stage 3"). For runs nothing could be measured, and the table is followed
as written, as for the swim. For heart rate: each sample stands for the time to the
next one, capped at 10 seconds, and only samples where the distance rose count
when a distance stream is stored (below, "Built in step 4 of stage 3").

The threshold of a session is the one valid on its day. Thresholds are kept in this
application since stage 2 (3.1). The load of a ride reads the FTP, and since step 3
of stage 3 that of a run the threshold pace and that of a swim the CSS; since step 4
a heart-rate load reads the LTHR and the maximum heart rate of its sport.

**A ride's load by the athlete's own FTP.** Built in stage 2 (decided on
2026-12-01, after counts taken that day on the local copy of a year, read-only).

- **Which FTP.** The athlete's own, as it holds on the ride's day (3.1), and the
  FTP Intervals.icu recorded on the ride on a day where none of the athlete's
  holds. It goes by the first day a value holds from, not by the moment it was
  confirmed: a value confirmed today to hold from an earlier day is the FTP of
  every ride from that day on. An FTP of zero or less from Intervals.icu is no
  FTP. A ride with no FTP from either side has no load of ours.
- **Why not stay with Intervals.icu's.** An FTP changed at Intervals.icu would
  change our loads with nobody confirming it here, and targets and completed
  load could use different FTPs unnoticed.
- **The load is derived.** It follows from three stored things: the normalized
  power, the moving time and the FTP of the ride's day. So it is rebuilt like
  the daily series (8.9): every activity's load is worked out again and written
  only where it differs, after every batch that computes numbers and before the
  daily series, and right after an FTP is confirmed. The pass that reads the
  streams keeps normalized power, the power curve and the flags, and no longer
  sets the load.
  - What makes this safe: worked out again from the stored normalized power, the
    stored moving time and the FTP Intervals.icu used, the load is exactly the
    stored one on 134 of the 134 rides with a load of ours, and none of them
    lacks one of the three numbers. So where no FTP of the athlete's differs,
    the rebuild writes nothing.
  - So the formulas' version was not raised for this, and no ride waits because
    of it. A changed load formula would need nothing but the rebuild (8.9).
  - An FTP changed at Intervals.icu no longer sends a ride back through its
    streams: on a day where none of the athlete's holds, its load follows at the
    rebuild in the same sync.
- **What is kept.** Each activity keeps the FTP its load of ours was worked out
  with, and whose it was, `ours` or `intervals` (6). Migration 0010 gave every
  stored load the FTP Intervals.icu recorded on its ride, which is what every
  load until then was worked out with, and copied no FTP of zero or less. It
  changed no load.
- **A confirmation reaches the loads at once.** Confirming the bike's FTP, and
  since step 3 of stage 3 the run's threshold pace or the swim's CSS (below),
  rebuilds the loads and then the daily series in the same request, before the
  answer, which says how many loads changed (16).
  - It takes no sync lock, so a confirmation is never refused because a sync is
    running, as a choice about copies is (7.3). A sync writes nothing that
    depends on a threshold but these two rebuilds, and they read committed
    rows. What holds instead is that neither rebuild is skipped: both wait for
    one that is running.
  - It rebuilds also when the value already held, so sending the same
    confirmation again finishes a first attempt that stored the value and was
    cut before the rebuilds.
  - A heart rate rebuilt nothing: no load read the LTHR or the maximum heart
    rate before step 4 of stage 3. Since that step every LTHR and maximum heart
    rate rebuilds the loads and the daily series as an FTP does, and so does a
    saved profile, for the weighting (below). The plan reads the LTHR when a week
    is generated (3.1), and a stored plan is not changed by it (12.1).
- **When something moves.** With no FTP of the athlete's, or with one equal to
  Intervals.icu's on the rides' days, no load moves. An FTP confirmed in the
  application before this was deployed starts to count at the first sync after
  the deploy, from its first day on.
- The comparison of 8.8 stays a test of the formulas: it works the loads out with
  Intervals.icu's FTP, from the stored normalized power, for the rides and for
  the days. It also counts the rides whose load here used another FTP than
  Intervals.icu's, which makes R11 something that is measured.

**Built in step 3 of stage 3** (2026-12-07): our own load for runs and swims. The
athlete approved the step's plan on 2026-12-07, with twelve decisions, and decided
once more that day after the counts below, on which of these loads counts. What
follows is what was decided, unless it says it is a ruling of step 3 of stage 3.

- **The formulas** are the table's, as written (`app/athlete/paced.py`, pure
  functions): a run's load is hours × (v ÷ v_t)² × 100, a swim's hours × (v ÷
  v_t)³ × 100, so an hour at threshold speed scores 100. The hours are the moving
  time, v is the distance ÷ the moving time, and v_t the threshold speed, which
  comes in as a pace, seconds per kilometre for a run and per 100 m for a swim,
  as the thresholds are stored (3.1). No stream is read.
- **Which threshold.** The athlete's own, as it holds on the activity's day: the
  run's threshold pace or the swim's CSS (3.1). Otherwise the threshold pace
  Intervals.icu recorded on the activity, read as a speed in metres per second
  (R49) and turned into a pace, 1000 ÷ speed seconds per kilometre for a run and
  100 ÷ speed per 100 m for a swim, unrounded; a speed missing, zero or below is
  none. Exactly like the FTP of a ride above, and chosen in the same place
  (`load_pace` in `app/athlete/load.py`).
- **No load of ours** when the distance or the moving time is missing or zero, or
  when neither side has a threshold. Stream flags change nothing.
- **Not held to the formulas' version.** A run's or a swim's load needs no streams,
  so it is used whatever the version of the numbers from streams says (8.9). A
  ride's still waits for the current version.
- **What is kept** (migration 0018, 6): the threshold pace Intervals.icu used and
  its load from pace, as sent, and for a load of ours the threshold pace it was
  worked out with and whose it was, `ours` or `intervals`, a pair never set beside
  an FTP. The load is derived and rebuilt with the rides' (8.9).
- **Measured on 2026-12-07** on the local copy of a year, read only, counts only:
  - 7 runs and 66 swims count. Intervals.icu's training load equals its
    heart-rate load (`hr_load`) on all 7 runs and all 66 swims. Every swim
    carries a threshold pace and 65 a load from pace; no run carries either (7.1).
  - Of the 65 swims with both, our swim load worked out with the moving time,
    distance ÷ moving time, Intervals.icu's threshold read as metres per second
    and exponent 3 is within 3% or 2 points of `pace_load` on 64. Every variant
    on the time from start to finish agreed on 16 or fewer; Intervals.icu's
    `average_speed` in place of distance ÷ moving time on 40 of 62; exponent 2 on
    36; the threshold read as minutes or seconds per 100 m on at most 1.
  - So the table's variant holds for the swim, and the planned load of a swim
    does not change (above). The run's variant is **not measured**, since no run
    carries a load from pace: it follows the table and the swim's (R52).
  - The same counts settled the unit of a swim's threshold pace (7.1, R49).
  - Our swim load on Intervals.icu's threshold is above Intervals.icu's
    heart-rate load on all 65 swims: from 1.5 to 2 times on 4, from 2 to 3 times
    on 26, 3 times or more on 35. That is the systematic difference 8.8 says is
    documented and not chased.
  - The daily series against Intervals.icu's daily values after the 90-day
    warm-up, within 1.0: the series the check builds, 275 of 275 days for fitness
    and for fatigue; the stored series before this step, 275 and 275; a stored
    series in which every swim brought our load on Intervals.icu's threshold, 0
    of 275 for fitness and 58 for fatigue, the swims then making 44% of all load.
- **Which of these loads counts** (decided by the athlete on 2026-12-07 after
  those counts, "1, own threshold only", which changed the plan's second
  decision for runs and swims). A run's or a swim's load of ours is brought to the
  daily series, the Calendar, a week's sums and the count of loads that are ours
  only when it was worked out with the athlete's own threshold, as it holds on the
  activity's day; otherwise the activity brings Intervals.icu's own load, as
  before (8.9). On Intervals.icu's threshold it is still worked out, stored,
  compared (8.8) and shown on the activity's page as not counted (4.1). A ride is
  unchanged: its load on Intervals.icu's FTP is brought. With no CSS or threshold
  pace of the athlete's, as on the copy, the stored series stays as it was (275
  and 275 above).
- **A confirmation reaches the loads.** Confirming the run's threshold pace or the
  swim's CSS rebuilds the loads and then the daily series before the answer, which
  counts them in `loads_changed` (16), as the bike's FTP does above. This reverses
  what step 2 of stage 3 decided, that they rebuild nothing (3.1). The run's heart
  rates still rebuilt nothing then (until step 4 of stage 3, below).
- **The proposal of a run's threshold pace from critical speed** (8.3) goes to
  stage 5, with automatic threshold detection.
- Rulings of step 3 of stage 3: the activity's page never sets Intervals.icu's
  heart-rate load beside our load from pace (4.1); a stored load counts as on
  another threshold than Intervals.icu's when the two differ by half a second or
  more (8.8); the sentences of Settings, of the activity's page and of the
  Statistics section (4.1, 4.3, 4.4); and a pace on the screens written to the
  nearest half second.
- **What it changed for a ride:** nothing. No ride's load, FTP or comparison moved,
  and the formulas' version was not raised.

**Built in step 4 of stage 3** (2026-12-07): our own heart-rate load. The athlete
approved the step's plan on 2026-12-07, with ten decisions. What follows is what was
decided, unless it says it is a ruling of step 4 of stage 3.

- **The formula** is Intervals.icu's HRSS, as its forum describes it, and
  `app/athlete/heart.py` holds it as pure functions:

  ```text
  x(hr)  = max(0, (hr − rest) / (max − rest))       the heart-rate reserve fraction
  TRIMP  = Σ dt × x × 0.64 × exp(k × x)              over the samples that count
  load   = 100 × TRIMP / (3600 × xL × 0.64 × exp(k × xL)),   xL = x(LTHR)
  ```

  So one hour at LTHR scores 100. `rest`, `max` and LTHR are the resting heart
  rate, the maximum heart rate and the LTHR of the activity's day (below), and `k`
  the weighting (below).
- **The time a sample stands for**, `dt`, is the time from it to the next sample
  with a time in the `time` stream, capped at 10 seconds; the last sample, one
  followed by a step back, and one with no time stand for none. It is worked out over every sample with
  a time, before any sample is left out, so a sample left out does not lengthen the
  others.
- **Which samples count.** A sample whose heart rate is missing (NaN) or below 30
  counts nothing, judged on the heart rate as recorded, before it is rounded (a
  ruling of step 4 of stage 3). Where the activity has a stored `distance` stream, only a sample
  whose distance rose above the last distance seen before it counts; a missing
  distance never does. The first sample counts, even without a distance (a ruling
  of step 4 of stage 3). Without a distance stream every sample counts. The
  streams are read to the shorter of `time` and `heart_rate`; a `distance` stream
  shorter than that is missing past its end (a ruling).
  - These are the formula's own rules. A heart-rate dropout flagged by the stream
    checks (7.4) changes nothing by itself: it is still only marked (a ruling of
    step 4 of stage 3).
- **Measured on 2026-12-07**, on the local copy of a year, read only, counts only,
  with the weighting set in the profile: with these choices our load, worked out
  on the heart rates Intervals.icu recorded on each activity, agreed with
  Intervals.icu's heart-rate load (`hr_load`) within the data check's tolerance,
  3% or 2 points, on 258 of 266 activities: 66 of 66 swims, 9 of 9 outdoor rides,
  6 of 6 runs, 53 of 53 other activities and 124 of 132 rides with power. Counting
  every sample as one second, not capping the step, or keeping the samples where
  the distance stood still each agreed on fewer. Every heart-rate sample in the
  copy is a whole beat. The choices stand next to the code with that measurement.
- **The time at each heart rate.** The formula is split in two. The pass that
  computes our numbers from the streams (8.9) works out, once, the seconds spent at
  each whole heart rate (`time_at_heart_rate`) for every activity with a time and a
  heart-rate stream, whatever its sport, and stores them (`activity.hr_time`, 6).
  Every heart-rate load is worked out from them (`hr_load`), so a new LTHR, maximum
  or resting heart rate, or another weighting, needs no stream read again. A heart
  rate goes to its nearest whole beat, a half going up (a ruling of step 4 of stage
  3; on the copy every sample is already whole, so it changes nothing there). The
  formulas' version (`MODEL_VERSION`) went from 2 to 3 for this, so every activity
  with streams is worked out again by the pass (8.9).
- **Which heart rates.** An outdoor ride, a ride without measured power, and any
  activity of another sport than the three read the bike's LTHR and maximum heart
  rate; a run reads the run's, a swim the swim's (3.1; `heart_rate_sport` in
  `app/athlete/load.py`). The athlete's two as both hold on the activity's day;
  otherwise the LTHR and maximum heart rate Intervals.icu recorded on the activity
  (`lthr`, `athlete_max_hr`, 7.1), where both are numbers above zero. Never one of
  each: with only one of the athlete's holding, Intervals.icu's pair is used whole
  (a ruling of step 4 of stage 3). Chosen in one place, `load_heart_rates`, as the
  FTP and the threshold pace are.
- **A ride with power** is a ride whose power was measured (`measured_power` is
  true) or that has a normalized power of ours (a ruling of step 4 of stage 3,
  `a_ride_with_power`). Its load of ours is from power or there is none (D3); every
  other ride is an outdoor ride.
- **The order, and when ours counts.** One load of ours per activity: a ride with
  power has its load from power. Any other activity takes, of a load from pace (a
  run and a swim) and a heart-rate load, in that order, the first worked out with
  the athlete's own thresholds, the threshold pace or CSS, or the LTHR and maximum
  heart rate, and that one counts. When neither is, it takes the first that can be
  worked out with Intervals.icu's numbers, stored, compared and shown as not
  counted (that order among loads on Intervals.icu's numbers is a ruling of step 4
  of stage 3). An activity whose load of ours does not count brings Intervals.icu's
  own load (8.9). So a heart-rate load of ours counts only on the athlete's own
  LTHR and maximum heart rate, both holding on the day, as a load from pace counts
  only on the athlete's own threshold.
- **The resting heart rate** is the wellness record's of the activity's local day
  (6). With none that day there is no heart-rate load of ours, and Intervals.icu's
  stands. A sync that changes a day's resting heart rate reaches that day's load at
  the rebuild after it. Measured on 2026-12-07: the resting heart rate Intervals.icu
  recorded on each activity and the one of the day's wellness record agreed on 268
  of 269 activities, and gave the same counts above.
- **No load of ours** when the time at each heart rate is missing or of older
  formulas, when no weighting is set, when the day has no resting heart rate, or
  when neither side has a complete pair of heart rates; nor when the resting heart
  rate is not below the LTHR or the LTHR not below the maximum, or a heart rate is
  not a number above zero (a ruling of step 4 of stage 3). No time at any heart
  rate scores 0.
- **The weighting** `k` is one of the two published constants, 1.67 and 1.92,
  chosen by the athlete in the profile (3.1), and none until then. Until it is set,
  no heart-rate load of ours is worked out, and every activity that would have one
  brings Intervals.icu's load. Neither constant is a default.
- **A confirmation reaches the loads.** Confirming any LTHR or maximum heart rate
  rebuilds the loads and then the daily series before the answer, counted in
  `loads_changed`, and so does saving the profile, on every save (3.1, 16).
- **What is kept** (migration 0020, 6): Intervals.icu's heart-rate load and the
  LTHR, maximum and resting heart rate it recorded, as sent; the time at each heart
  rate; and for a heart-rate load of ours the LTHR, maximum and resting heart rate
  it was worked out with and whose the first two were, `ours` or `intervals`, never
  beside an FTP or a threshold pace. The load is derived and rebuilt with the
  others (8.9).
- **The planned load is unchanged.** An outdoor session's planned load is still
  worked out from its template's `power_equivalent` (above), and a run's and a
  swim's as step 6 of stage 3 built them.
- **What it changed.** With no LTHR or maximum heart rate of the athlete's, or with
  no weighting, nothing counted moves: every heart-rate load of ours is on
  Intervals.icu's heart rates, or none is worked out, and the activity brings
  Intervals.icu's load. Raising the formulas' version sends every activity with
  streams through the pass again; until its turn comes a ride with power brings
  Intervals.icu's load, as after any raise (8.9).

### 8.6 Fitness, fatigue and form

Exponentially weighted averages of daily load, computed per sport and combined:

```text
fitness_t = fitness_{t−1} + (load_t − fitness_{t−1}) × (1 − e^(−1/42))
fatigue_t = fatigue_{t−1} + (load_t − fatigue_{t−1}) × (1 − e^(−1/7))
form_t    = fitness − fatigue
ramp_t    = fitness_t − fitness_{t−7}
```

Days with no activity have load 0, and every series starts from zero on the day of
the first activity. There is one series per sport that has an activity and one for all
of them together. Planned sessions feed the same formulas to project the future: since
step 9 of stage 2 one day's step is a function of its own (`averaged` in
`app/athlete/fitness.py`), which the daily series and the planner's projections of
fitness (10.2, `W-RAMP` in 11.1) both use. Since step 11 of stage 2 a plan starts
from the bike's series, not that of all sports (since step 10 of stage 3, from the
series of the plan's sports added up, R31), and carries its fitness over the
days the series does not reach yet with the loads planned on them
(`fitness_carried` in `app/planner/reads.py`, decided by the athlete on 2026-12-04;
10.2, "The plan as built").

Fixed by matching Intervals.icu's daily values over a year (8.8, measured 2026-11-30):

- **A day's own load is part of that day's fitness and fatigue.** Fed with the same
  loads, the formulas above gave Intervals.icu's fatigue exactly on every day.
- **Strength work counts toward fatigue, not toward fitness.** Intervals.icu keeps two
  loads per day and by default leaves weight training out of the one behind fitness.
  With it counted, our fitness left theirs by more than 1.0 around each such session;
  without it, it stayed within 0.12 on every day. How much of a type's load counts
  toward fitness is a default: none for weight training, all for everything else.
- **Ramp** as written equals Intervals.icu's on every day. It is not stored: it is
  worked out when a series is read. A day with no day a week before it is measured
  against zero, which is where every series starts.
- **Form** is fitness minus fatigue of the same day. Intervals.icu's API carries no
  form value, so this could not be matched and stays as defined here.
- Intervals.icu offers no fitness per sport, so only the combined series is compared.

### 8.7 Recovery signals

Inputs: overnight HRV, resting HR and sleep duration from the wellness record.

| Signal | Baseline | Flag |
|---|---|---|
| HRV | 60-day mean ± 1 SD of ln(HRV) | 7-day mean below the band |
| Resting HR | 60-day mean ± 1 SD | 7-day mean above the band |
| Sleep | 30-day mean | Last night more than 90 minutes below |

Readiness is a deterministic combination with defaults:

- **Green:** no flag.
- **Amber:** one flag.
- **Red:** HRV and resting HR both flagged, or any flag on three consecutive days.

With fewer than 21 days of data a signal is "not enough data" and never raises a flag.
Readiness feeds the adaptation rules (section 13) and is shown on the Calendar. It is
decision support, not a medical judgment.

### 8.8 Validation against Intervals.icu

Stage 1 is accepted only when our numbers match Intervals.icu's.

| Quantity | Compared with | Tolerance |
|---|---|---|
| Load, rides with power | Activity training load | Within 3% or 2 points for 95% of rides |
| Fitness and fatigue | Daily values from Intervals.icu | Within 1.0 on every day after a 90-day warm-up |
| Power curve | Intervals.icu power curve at 5 s, 1, 5, 20 and 60 min | Within 1% |
| Load, run and swim | Intervals.icu's load from pace (`pace_load`), ours worked out with the threshold pace Intervals.icu recorded (since step 3 of stage 3; it was the activity training load) | Within 3% or 2 points, counted per sport and reported; a systematic difference is documented, not chased |
| Load, heart rate | Intervals.icu's heart-rate load (`hr_load`), ours worked out with the LTHR, maximum and resting heart rate Intervals.icu recorded (since step 4 of stage 3; it was the activity training load, reported only) | Within 3% or 2 points, counted per group (rides with power, outdoor rides, runs, swims, other activities) and reported |

Real rides are health data and may not be committed to a public repository, so the
comparison is not an automated test against a stored extract. It has two parts:

- **The formulas** are tested on made-up rides whose expected values are worked out
  from the definitions. These tests run in CI.
- **The comparison** runs against a database, in two places:
  - A command, `python -m app.athlete.check`. It reports agreement as counts only,
    how many rides and days are within tolerance, never a watt or a load, because
    its output leaves the application: it ends up in terminals, logs and pull
    requests.
  - The Statistics screen (4.3), behind the login. It shows the same counts and
    also the values themselves, of single days and later of single rides: that is
    the athlete's own data shown to the athlete, like everything else on the
    screens. It is also the only place the comparison can be read on the deployed
    data, since the host gives no shell.
  - Days and rides are compared from what is stored (`GET /stats/data-check`). The
    power curve cannot be: what Intervals.icu stores of a ride holds no curve of its
    own, so that part asks Intervals.icu, once, when it is looked at
    (`GET /stats/data-check/power-curve`), and may fail where the rest cannot.
  - Normalized power is compared in whole watts, ours rounded as theirs is, and the
    difference shown is that one. It is counted and has no row above: nothing is
    asked of it.
  - A ride with a flagged power spike is set aside in the comparison of the power
    curve (7.4): our curve counts the spike as no power and Intervals.icu keeps
    it, so the two differ on purpose.
    - Such a ride is counted neither as agreeing nor as disagreeing, and each
      side's best over all rides is taken over the other rides. Intervals.icu's
      best would otherwise be the spike itself.
    - The command says how many rides are set aside, and the screen lists them.
    - Normalized power and load are compared as before: both keep the samples.
  - **Which FTP its loads use** (since stage 2, 8.5). A stored load uses the
    athlete's own FTP where one holds, and would then differ from Intervals.icu's
    because the FTPs differ, not because a formula is wrong. So the comparison
    works its loads out with the FTP Intervals.icu used, when it is read.
    - Rides: what is held against Intervals.icu's load is our formula worked out
      with that FTP, from the stored normalized power and moving time. A ride is
      compared when it counts and has both sides' normalized power,
      Intervals.icu's load, a moving time and an Intervals.icu FTP above zero,
      whatever its stored load.
    - Days: fitness and fatigue are held against Intervals.icu's daily values on
      a series built when the check is read, in which each activity brings what
      it brings to the stored series (8.9), with our formula's load on
      Intervals.icu's FTP in the place of the stored one. It ends on the last day
      of the stored series. The stored series, which the other screens show,
      follows the athlete's own FTP and can differ from Intervals.icu's by
      design.
    - A count says how many of the rides compared have a stored load worked out
      with another FTP than Intervals.icu's, on the Statistics screen and in the
      command. It is reported and judged against nothing: it is what measures
      R11.
    - The tolerances, the warm-up and every verdict are as before.
  - **Runs and swims** (since step 3 of stage 3, 2026-12-07; 8.5). Intervals.icu's
    training load for a run or a swim is its heart-rate load, a different formula
    from ours, so a run or a swim is held against Intervals.icu's load from pace,
    `pace_load`, instead. Our side is our formula worked out with the threshold
    pace Intervals.icu recorded on the activity, whatever threshold the stored
    load used, as a ride's is with Intervals.icu's FTP.
    - A run or a swim is compared when it counts and has Intervals.icu's load from
      pace, and a threshold pace, a moving time and a distance above zero. It
      agrees within 3% or 2 points, the rides' rule.
    - Runs and swims are counted apart, and reported: nothing is asked of them, so
      they play no part in whether the check is met.
    - A count says how many of those compared have a stored load worked out with
      another threshold than Intervals.icu's: the athlete's own, differing from
      Intervals.icu's by half a second or more. An athlete's pace is whole or half
      seconds, and Intervals.icu's, which comes from a speed, seldom is (a ruling
      of step 3 of stage 3). It is judged against nothing.
    - The command prints those counts; `GET /stats/data-check` answers them as
      `runs_and_swims` (16), with each activity compared; the Statistics screen
      shows them in "Data check: runs and swims" (4.3).
    - The days keep Intervals.icu's own load for runs and swims in the series the
      check builds, so that series is what it was before the step. The stored
      series uses ours where it counts (8.5, 8.9).
    - The gap to Intervals.icu's heart-rate load is the systematic difference the
      row above says is documented, not chased (8.5, measured on 2026-12-07).
  - **Heart-rate load** (since step 4 of stage 3, 2026-12-07; 8.5). Every activity
    with a heart-rate load of Intervals.icu's (`hr_load`) is held against it, ours
    being our formula worked out from the stored time at each heart rate with the
    LTHR, maximum and resting heart rate Intervals.icu recorded on the activity and
    the athlete's weighting, whatever the stored load used: what is compared is the
    formula, as a ride's with Intervals.icu's FTP.
    - An activity is compared when it counts, has Intervals.icu's heart-rate load,
      LTHR, maximum and resting heart rate, and a time at each heart rate of the
      current formulas, and the heart rates are ones the formula takes. It agrees
      within 3% or 2 points, the rides' rule.
    - The comparison takes the resting heart rate Intervals.icu recorded on the
      activity, while a stored load takes the wellness record's of the day (8.5);
      the two agreed on 268 of 269 activities on 2026-12-07 and gave the same
      counts (a ruling of step 4 of stage 3, under the decision to compare on
      Intervals.icu's heart rates).
    - They are counted in five groups, each apart and reported, judged against
      nothing, so they play no part in whether the check is met: rides with power
      (`a_ride_with_power`, 8.5), outdoor rides, runs, swims and other activities.
      The group names, `ride_with_power`, `outdoor_ride`, `run`, `swim` and
      `other`, are a ruling of step 4 of stage 3. A ride with power is compared
      though its load of ours is from power: it tests the formula on more
      recordings.
    - A count says how many of those compared have a stored heart-rate load
      worked out with the athlete's own LTHR or maximum heart rate where it is not
      Intervals.icu's, compared exactly, since heart rates are whole (a ruling of
      step 4 of stage 3). A stored load on Intervals.icu's heart rates is on the
      same ones. It is judged against nothing, like the count of rides on another
      FTP.
    - Until the athlete has chosen a weighting nothing is compared: the command
      prints "Heart-rate load: the weighting is not set, so nothing is compared",
      the route answers `weighting_set` false with no count and no activity, and
      the screen says so. Which weighting is set is never printed, nor answered
      by the data check.
    - The command prints, for each group, how many agree of how many compared,
      and the count on other heart rates; `GET /stats/data-check` answers them as
      `heart_rate` (16), with each activity compared; the Statistics screen shows
      them in "Data check: heart-rate load" (4.3).
    - **The days.** In the series the check builds, an outdoor ride and an
      activity of another sport bring this heart-rate load of ours, on
      Intervals.icu's heart rates and the athlete's weighting, where there is one,
      and Intervals.icu's load otherwise. A ride with power brings our load from
      power on Intervals.icu's FTP, and runs and swims keep Intervals.icu's own
      load there, as in step 3. Until a weighting is set the series is what it was.

Any formula variant chosen to close a gap is recorded in the code next to the formula.

**Measured on 2026-11-30**, on the local copy of a year of trainer rides:

| Quantity | Rides within tolerance |
|---|---|
| Normalized power, within 1 W | 132 of 134 |
| Load, within 3% or 2 points | 133 of 134 (99%; 95% asked) |
| Power curve at 5 s, 1 min, 5 min | 134, 134 and 133 of 134 |
| Power curve at 20 min, 60 min | 130 of 131, 49 of 50 |
| Best power over all rides, at all five durations | within 1% at each |
| Fitness, within 1.0 after 90 days | 275 of 275 days |
| Fatigue, within 1.0 after 90 days | 275 of 275 days |

So the rows for load on rides with power, for the power curve and for fitness and
fatigue are met. The rows for the other sports are reported once their models exist.

**Measured on 2026-12-07** (step 3 of stage 3), on the local copy of a year, read
only, counts only: of the 65 swims with Intervals.icu's load from pace, 64 agree
with ours worked out on Intervals.icu's threshold; no run carries a load from pace,
so no run is compared. The variants measured, and what the stored series would
have done with every swim on our load, are in 8.5. Fitness and fatigue: 275 of 275
days each, on the series the check builds.

**Measured on 2026-12-07** (step 4 of stage 3), on the same copy, read only, counts
only, with the weighting set in the profile: of 266 activities with Intervals.icu's
heart-rate load, 258 agree with ours worked out on Intervals.icu's heart rates: 66
of 66 swims, 9 of 9 outdoor rides, 6 of 6 runs, 53 of 53 other activities and 124
of 132 rides with power (8.5). With every heart-rate activity on our load on
Intervals.icu's heart rates and the weighting set in the profile, fitness and
fatigue agreed with Intervals.icu's daily values on 275 of 275 days, heart-rate
loads making 38% of all load.

**Counted again on 2026-12-01**, on the same copy, when the comparison moved to
Intervals.icu's FTP (8.5):

- The daily series built on the fly from the activities is exactly the stored one
  on 1,825 of 1,825 rows.
- Of 275 days compared with Intervals.icu's daily values after the warm-up, 275
  agree on fitness and 275 on fatigue, with the stored series and with a series
  built with Intervals.icu's FTP alike.
- How soon the stored series would part from Intervals.icu's by design, worked
  out with no real FTP of the athlete's: with every ride's load worked out with
  an FTP 5% lower than Intervals.icu's, 225 days agree on fitness and 221 on
  fatigue; 10% lower, 29 and 111; 5% higher, 246 and 245. Each count is of the
  same 275 days compared after the warm-up.

**What the fitness row tests in stage 1.** The daily values are built from our load
for rides with trainer power and from Intervals.icu's own load for every other
activity (8.9): 134 of the 269 activities brought a load of ours, and 62% of the
load was ours (8.5). So the row tests our bike load and the formulas of 8.6
together, on a series that is partly borrowed (R19). It tests more of ours as the
run and swim models and heart-rate load arrive in stage 3.

Since stage 2 the row tests a series built with Intervals.icu's FTP, not the one
the screens show: our load formula and the formulas of 8.6, and not the athlete's
FTP, whose difference from Intervals.icu's is counted instead.

Since step 3 of stage 3 the runs and swims in that series bring Intervals.icu's own
load, so our run and swim loads are tested by their own row and not by this one.
The stored series brings ours where the athlete's own threshold holds, and from
then on can part from Intervals.icu's daily values by design, as it does for an FTP
of the athlete's (8.5, R19).

Since step 4 of stage 3 an outdoor ride and an activity of another sport bring our
heart-rate load on Intervals.icu's heart rates in that series, once a weighting is
set, so the row tests our heart-rate formula too; runs and swims still bring
Intervals.icu's own load there. The stored series brings
a heart-rate load of ours only where the athlete's own LTHR and maximum heart rate
hold, and from then on can part from Intervals.icu's by design (8.5, R19).

### 8.9 Computing and recomputing

Our numbers for an activity, normalized power and the power curve of a ride and the
flags of the stream checks, are computed from its stored streams by a pass that works
like the stream fetching (7.2): one activity per transaction, newest first, in batches
bounded in number and in time, at the end of every sync and every stream batch. The
pass does not set the load, which follows from stored numbers (see "The loads"
below).

- An activity is due when its streams were read and its numbers are missing or come
  from an older version of the formulas. Nothing else records progress.
- The numbers follow their inputs: streams read again or a changed moving time
  make an activity due again. A rename does not, and since stage 2 neither does a
  changed FTP from Intervals.icu: it goes into the load alone.
- Changing the formula of normalized power or of the power curve, or a stream
  check, means raising the formula version, which makes every activity due again.
  A changed load formula needs no new version: the rebuild of the loads brings
  every stored load in line. Moving the load to the athlete's own FTP raised no
  version either (8.5).
- The pass also runs the stream checks (7.4), on every activity that has streams
  and not only on rides, and stores what they flag. A change to a check raises
  the version like a change to a formula. It is 2 since the checks exist.
- Since step 4 of stage 3 (2026-12-07) the pass also works out the time at each
  heart rate (8.5) of every activity with a time and a heart-rate stream, whatever
  its sport, and stores it where it differs. A change to it raises the version
  too. It is 3 since then, so every activity with streams was due again.
  - After such a change the activities are recomputed a batch at a time, by the
    scheduled sync or by Sync now. Until an activity's turn comes, its load of
    the older version is not used and Intervals.icu's stands in (see "Which load"
    below), marked as such on the Calendar.
- Only measured power on a ride is used, and only when the recording has one sample
  per second, because the formulas count samples as seconds (7.1). An activity with
  no usable power is marked as looked at and gets no numbers.

**The loads** (since stage 2, 8.5) follow from the stored normalized power, the
moving time and the FTP of each activity's day, and are rebuilt like the daily
series below. Every activity's load, whether it counts or not, is worked out again
and compared with what is stored, and only the activities whose load, FTP or whose
FTP it is differ are written. A second run writes nothing. Since step 3 of stage 3
the same rebuild works out a run's and a swim's load from the moving time, the
distance and the threshold pace of its day, and writes it with the threshold pace
and whose it is in the same way (8.5). Since step 4 of stage 3 it works out a
heart-rate load from the stored time at each heart rate, the LTHR and maximum heart
rate of its day, the resting heart rate of its day's wellness record and the
athlete's weighting, and writes it with the three heart rates and whose the first
two are; the activity's load of ours is the one of 8.5's order. A day's resting
heart rate changed by a sync and a new weighting reach the loads this way, with
nothing to track.

- The order is numbers, loads, daily series: after every batch of numbers, also
  when another batch was found running, the loads are rebuilt and then the daily
  series, which is made of them. A confirmed FTP runs the same two rebuilds before
  its answer (16), and so does a history import (7.2). Since step 3 of stage 3 so
  does a confirmed threshold pace of the run or CSS of the swim, and since step 4
  every confirmed threshold, an LTHR or a maximum heart rate of any sport
  included, and every save of the profile (3.1).
- A rebuild of the loads waits for one that is running instead of skipping, and
  reads the thresholds once it holds the lock: one that skipped could leave out an
  FTP confirmed while the other was already reading. After a confirmed FTP or a
  history import the daily series waits in the same way, for the loads it reads.
- The backfill command (7.2) prints how many activities the rebuild of the loads
  wrote, between our numbers and the daily series.

The daily series (8.6) follows from the activities and holds nothing of its own, so
it is not kept up piece by piece. At the end of every sync, history import and stream
batch it is worked out again, from a few columns of the activities that count, up to
today on the athlete's calendar, and compared with what is stored; only the rows that
differ are written. A new activity, a changed load, a copy set aside and a deletion
all reach it this way, and a second run writes nothing.

- **Which load.** An activity brings our load when the current formulas produced
  one, and Intervals.icu's otherwise. In stage 1 that is ours for rides with trainer
  power and Intervals.icu's for everything else, until the run and swim models exist.
  The choice is made in one place, for the daily series and for the Calendar, which
  shows that load on each activity and says whose it is (4.1). The FTP a load of
  ours is worked out with is chosen in the same place (8.5).
  - Since step 3 of stage 3 (2026-12-07): a ride brings its load of ours when the
    current formulas produced it, as before. A run or a swim brings its load of
    ours whatever the formulas' version, since it reads no stream, but only when
    it was worked out with the athlete's own threshold pace or CSS as it holds on
    the activity's day (`load_pace_source` is `ours`); one on Intervals.icu's
    threshold is stored, compared and shown, and the activity brings
    Intervals.icu's own load (decided by the athlete on 2026-12-07, 8.5). The
    count of loads that are ours (4.3) follows the same rule. The threshold pace
    a load of ours uses is chosen in the same place as the FTP (`load_pace`).
  - Since step 4 of stage 3 (2026-12-07): an activity whose load of ours is a
    heart-rate load brings it only when it was worked out with the athlete's own
    LTHR and maximum heart rate as they hold on the activity's day
    (`load_hr_source` is `ours`) and from a time at each heart rate of the current
    formulas; one on Intervals.icu's heart rates is stored, compared and shown,
    and the activity brings Intervals.icu's own load (decided by the athlete with
    the step's plan, 8.5). `load_brought` takes `hr_source` for this, and every
    caller passes it: the daily series, the Calendar, the activity's page and the
    data check's days; the count of loads that are ours repeats its condition in
    SQL (`count_load_sources`). A row never holds a
    heart-rate source beside a threshold pace, so which one is set says what the
    load of ours is. The heart rates a load uses are chosen in the same place
    (`load_heart_rates`).
- A year is a few hundred activities and under two thousand rows.

What a week adds up to on the Calendar is not stored either. Its time and load are
added up when the week is read, from the same activities that count and with the same
choice of load, so a week's load is the sum of the days behind its fitness. The time
of an activity is its moving time, as in the load (8.5), and the time from start to
finish where a device gave no moving time.

---

## 9. Methodologies

### 9.1 Principle

A methodology is a **YAML file of data**, validated by a schema when it loads. It names
**primitives**: small, typed, unit-tested Python functions for progression, session
structure and constraints. A file can only refer to primitives that exist; it contains
no formulas and no code.

- A file that fails schema validation stops the application at start-up with a
  message that points at the field.
- A plan stores the hash of the methodology file that produced it.
- Every bound in the file is automatically an invariant for the validator
  (section 11). Nothing is declared twice. The long session's share of the week and
  a fill template's duration bounds, left out of the checks of step 9, came back in
  step 10 as `W-LONG` and `S-LENGTH` (decided by the athlete on 2026-12-03, 11.1).

Methodologies planned: Polarized 80/20 (first), Pyramidal, Long distance, Norwegian.
Two are built: Polarized 80/20 (9.3) and, since step 18 of stage 3 (2026-12-08),
Pyramidal (9.6, "Pyramidal as built"). Settings lists them in the order of their
names, Polarized 80/20 then Pyramidal (4.4).

**Built** (step 8 of stage 2, decided and built on 2026-12-02): the schema, the
loader, the primitives the Polarized file names (9.4) and that file (9.3). The
code is `backend/app/methodology/`.

- **Where the files live.** In `backend/app/methodology/files/`, one `<id>.yaml`
  per methodology, named after the id it holds, beside a `README.md`. Next to the
  code, they are carried by the production image and by the development mount
  alike, with no setting. Since step C2 of the coach a file may have coach notes
  beside it, `<id>.coach.md` (9.2, "Coach notes"). Anything else there is refused:
  a `.yml` file with a sentence that the extension is `.yaml`, notes with no
  methodology file of their name, any other file or directory as not belonging
  there. A directory that holds no methodology file, or no directory at
  all, is refused too: no methodology is installed.
- **Read once, as the application starts.** `create_app` reads every file before
  anything else and keeps them on `app.state.methodologies`, by id, in the order of
  the names they hold and then of their ids. A file that fails raises out of
  `create_app`, so the application does not start. `GET /health` reads no
  methodology. Tests name another directory through an argument of `create_app`,
  never through a setting.
- **The message.** One line per problem: the file's name, where, and what is
  wrong, as in `polarized_80_20.yaml: key_sessions.templates[1].steps[0].duration:
  a duration is written with units, like 15m or 1h30m`. Where is a dotted path to a
  field, with `phases.<name>(merged).` in front for a phase (9.2), or a line of the
  file for a fault of the YAML itself. A message quotes no line of the file; a few
  give the numbers at fault, such as what the zone targets sum to.
- **Every problem at once.** The problems of every file are gathered, and the
  start is refused once with all of them. In one file the checks come in turn, and
  each lists every problem it finds: the YAML, which stops at its first fault; the
  model; the cross-checks with the id; then the phases, only once the base holds,
  since a fault of the base would be the same fault in every phase.
- **The hash** is the SHA-256, in hex, of the file's bytes: the same bytes that
  were parsed, read once. The detail of a methodology gives it (16). Since step 11
  of stage 2 every plan stores the hash of the file it was made with (6), and
  Planning says when the installed file's hash is no longer that one (4.2).

### 9.2 File structure

| Block | Content |
|---|---|
| Header | `schema_version`, `id`, `name`, `version`, `summary`, `sports`, `sources` |
| `intensity_distribution` | Basis (time in zone or session count), scope, target, min and max share for each of the three zones, and the short week (11.1) |
| `key_sessions` | How many per week, per-sport caps, and the template library |
| `fill_sessions` | Low-intensity templates and long-session limits |
| `progression` | Named strategy and parameters for weekly load |
| `phases` | Per-phase overrides of the blocks above |
| `constraints` | List of named rules with values |

A **session template** has an id, a name, a description, a sport, an environment
(trainer, outdoor, pool, any; since step 6 of stage 3 the environments built are
`trainer`, `outdoor`, `treadmill`, `pool` and `open_water`, each sport its own, and
there is no `any`, below), a zone category, a list of steps, and optionally a list
of **levels** with a progression strategy. A **step** has a type (warm-up, work,
recovery, cool-down, repeat), a duration or distance, and a target expressed against
an anchor:

| Anchor | Target form | Used for |
|---|---|---|
| `ftp` | Fraction range of FTP | Trainer rides |
| `lthr` | Fraction range of LTHR, and the fraction range of FTP it stands for (`power_equivalent`) | Outdoor rides, HR-capped steps |
| `threshold_pace` | Fraction range of threshold speed | Runs |
| `css` | Offset range in seconds per 100 m | Swims |

**As built in stage 2** (step 8, 2026-12-02). The schema is as wide as stage 2
reads, and a field it does not know is refused, so a file cannot say something
that nothing reads.

- **Width.** One sport, `bike`; two anchors, `ftp` and `lthr`; two environments,
  `trainer` and `outdoor`; steps measured by time, never by distance. The basis is
  `time_in_zone` and the scope `week`. Runs, swims, pools, `any`, distances,
  `threshold_pace`, `css` and `session_count` come with the files that need them.
  Since step 6 of stage 3 the run and the swim, their environments and anchors and
  steps by distance are in the schema (below, "Built in step 6 of stage 3"); `any`
  and `session_count` still wait for a file that needs them.
- **Fields the format lacked**, added in step 8:
  - `sources`, in the header: at least one published work, each with its title,
    author and `supports` (which numbers of the file it backs), and a year and an
    address (`http` or `https`) where it has them (R9).
  - `intensity_distribution.short_week`: `under` and `tolerance`, two durations
    (11.1).
  - `power_equivalent` on every `lthr` target, where it is required, and refused on
    an `ftp` target: the range of FTP the step stands for, from which the planned
    load of a ride by heart rate is worked out (8.5).
  - `name` and `description` on every template, which Settings shows (4.4).
  - The constraint `recovery_week_every` (9.4), named in the Polarized file.
- **Durations** are text with units: whole hours, minutes and seconds in that
  order, each at most once, with no spaces and no leading zero, as in `15m`,
  `1h30m`, `3m30s`, `2h`. `90m` is a duration too. A bare number is refused, with a
  sentence that a duration is written with units, and so is `1:30`, which YAML
  reads as the number 90; a fraction, a space and a total of zero are refused as
  well. The model holds a duration as whole seconds. Shares and target ranges are
  fractions: of the week's time, and of the anchor. Since step 6 of stage 3 a target
  against `css` is the one exception: an offset in seconds per 100 m (below).
- **Strict loading.** The YAML is read as plain data only, by a loader built on
  PyYAML's `SafeLoader`: mappings, lists, text, numbers and booleans. Refused, each
  with its line: a tag of any kind; anchors, aliases and the merge key `<<`, so
  that each line says all it means and a file is reviewed line by line (R9); a key
  written twice in one mapping, which YAML would otherwise settle by keeping the
  last; and a file that is not a mapping. Then the models, which are frozen and
  refuse an unknown field at its path.
- **What one block checks by itself.**
  - `schema_version` is 1. The `id` is lower-case letters, digits and `_`, starting
    with a letter, is the file's name without `.yaml`, and is never `chosen`, which
    a route reserves (16). `version` is a whole number from 1. `sports` names at
    least one sport, none twice.
  - A zone's shares keep 0 ≤ min ≤ target ≤ max ≤ 1, and the three targets sum to 1
    (within 1e-9), from which it follows that the mins sum to at most 1 and the
    maxes to at least 1.
  - `key_sessions.per_week` keeps 0 ≤ min ≤ max, and its max is no more than
    `per_sport_max` adds up to, or it could not be reached. Key and fill templates
    are each at least one.
  - A key template's category is `low`, `moderate` or `high`; a fill template is
    `low`, with a `duration` from `min` to `max` and one target.
  - A step is a warm-up, work, recovery or cool-down with a duration and a target,
    or a `repeat` with a `count` from 1 and its steps; a repeat holds no repeat. A
    duration or a count may instead name a level, `{level: <name>}`. Since step 6
    of stage 3 a swim step may have a `distance_m` in place of its duration (below).
  - A target range keeps 0 < low ≤ high. No upper bound is set here: the bounds
    are on a target once resolved, in watts or beats per minute, and are the
    validator's (`S-TARGET`, 11.1). Since step 6 of stage 3 that holds for `ftp`,
    `lthr` and `threshold_pace`; a `css` range keeps low ≤ high, either end
    possibly 0 or below, and the bounds of a resolved pace are the validator's
    too.
  - `long_session.<sport>.max_share_of_week` is above 0 and at most 1.
  - `constraints` is a list, which may be empty, of rules each named at most once.
- **Cross-checks**, which need the whole file, each refused at the field at fault:
  - Every sport of `per_sport_max`, of `long_session` and of a template is a sport
    of the file.
  - No two templates, key or fill, share an id.
  - A key template has `levels` exactly when one of its steps names a level, and a
    `progression` exactly when it has levels. It has at least two levels, each with
    the same names; every name a step uses is in the levels and every name in the
    levels is used. A name used as a count holds a whole number from 1 in every
    level, one used as a duration holds a duration in every level, and no name is
    used as both.
  - An `outdoor` bike template is `low` and all its targets are `lthr` (10.5, D3),
    whatever the constraints say.
  - When the file names `key_bike_power_sessions_on_trainer`, every bike key
    template above `low` is on the `trainer` and all its targets are `ftp`.
  - Added in step 13 of stage 2 (2026-12-04), for the workout text (14.3, R46):
    every template, key or fill, whatever its sport, environment or category,
    has its targets against one anchor, all `ftp` or all `lthr`. One that mixes
    the two is refused once, at the template itself (such as
    `key_sessions.templates[1]`), with "one target kind per workout: its steps
    are all against ftp or all against lthr (spec 14.3)". A template whose steps
    are of both kinds and that breaks one of the two checks above is refused by
    both. That the loader refuses such a template was decided by the athlete
    on 2026-12-04 (step 13 of stage 2); the sentence and where it is refused are
    rulings of step 13. Since step 6 of stage 3 the rule is one anchor whatever
    the sport, and the sentence is "one target kind per workout: its steps are all
    against one anchor (spec 14.3)" (a ruling of step 6 of stage 3, made after the
    athlete approved the step's plan). Only a bike template, with two anchors of
    its own, can break it without breaking the anchors of its sport (below).
  - When the file names `recovery_week_every` and its load progression is a
    `step_cycle`, the cycle has fewer build weeks than the rule's value.
  - Added in step 9 of stage 2 (2026-12-03), for the outline (10.2): the file's own
    load progression, and the merged one of its base, build and peak phases, is a
    `step_cycle`. A `taper` belongs to the taper phase only, and anywhere else is
    refused at `progression.weekly_load.strategy` (behind `phases.<name>(merged).`
    in a phase) with "outside the taper phase the load progression is a
    step_cycle: a taper belongs to the taper phase only". The taper phase may load
    by either.
  - Also from step 9: base, build and peak, merged, keep the file's `build_weeks`
    and `recovery_weeks`, so that one cycle runs through them; their `increase`
    and `recovery_factor` may differ. A phase that changes one is refused at that
    parameter with "base, build and peak keep the file's build_weeks, 3, so that
    one cycle runs through them", which names the file's value.
- **Phases.** `phases` may hold `base`, `build`, `peak` and `taper` (10.2), each
  optional; another name is refused. A phase may override `intensity_distribution`,
  `key_sessions`, `fill_sessions`, `progression` and `constraints`, and nothing
  else but its `weeks`.
  - **A phase's length** (step 9 of stage 2). The athlete decided on 2026-12-03 that
    the lengths live in the file: a build and a peak say theirs, the base takes the
    rest, and the taper lasts as long as its progression (R26). The rest of this
    item is how it is built. A `build` or a `peak` phase says `weeks`, a whole
    number from 1, and is refused without it at `phases.<name>.weeks` with "is
    required in a build or peak phase". A `base` or a `taper` phase that writes
    `weeks` is refused there too, with "the base has no length of its own: it takes
    the weeks that remain" or "the taper has no length of its own: it lasts as long
    as its load progression". `weeks` is not a block: it is never merged, and the
    merged view of a phase holds none. The loaded file says how long each phase
    lasts (`LoadedMethodology.weeks`): a build or a peak its `weeks`, or 0 where the
    file has no such phase; the taper the `weeks` of its merged load progression
    when that is a `taper`, and 0 when it is a `step_cycle`, so the plan then has no
    taper; the base no number, since it takes whatever weeks remain.
  - One function lays a phase over the base file, `merge` in
    `app/methodology/phases.py`: mappings are merged key by key, at every depth;
    anything else, a number, a text or a list, is replaced whole. A mapping that
    names a primitive, one that holds `strategy`, is replaced whole too, whether or
    not the strategy differs, since its parameters belong to that strategy alone.
  - So a phase that names a load progression writes all its parameters: a taper
    over a `step_cycle` base holds the taper's parameters only. A phase that writes
    `templates` or `constraints` replaces the base's list, and so can leave out a
    rule the base names; that rule's cross-check then does not apply in that phase.
  - Each phase the file has, merged, is checked as a whole file by the same model
    and the same cross-checks, so a bound is declared once and holds in every
    phase. Its problems are named `phases.<name>(merged).`, as in
    `phases.base(merged).intensity_distribution.zones: the targets sum to 1.05, not 1`.
  - The loaded file holds the merged view of each phase it has, in the order base,
    build, peak, taper. A phase that writes no block, such as `build: {weeks: 7}`
    or `taper: {}`, is the base blocks, and so is a phase the file does not have: a
    file with no `phases` has the base in every phase. A build, peak or taper
    phase the file does not have lasts no weeks (above), so a plan has none of it;
    the base takes the weeks that remain whether the file has a `base` phase or
    not.
- **What the week builder reads** (step 10 of stage 2, 10.2), each from the merged
  view of the week's phase:
  - `key_sessions.per_week` and `per_sport_max`: the counts of key sessions tried,
    from the lower of `per_week.max` and the bike's `per_sport_max`, 0 when
    `per_sport_max` does not name the bike, down to `per_week.min` (10.2, the
    counts). A week that plans fewer than seven days, the event's, is not
    held to `per_week.min` and tries down to none (decided by the athlete on
    2026-12-03; `W-KEYS`, 11.1). The templates are taken in the file's order,
    each sport's in turn (10.2, "Which templates: the key cycle"), so the order a
    file writes its key templates in decides which sessions a week takes: it is
    part of the file's behaviour, not a matter of layout (R75).
  - `intensity_distribution`: its min and max bound every week through `W-DIST`,
    and its targets choose between the counts: of the weeks within their target
    load, the one kept is the one whose shares of time in the three zones are
    nearest the targets (decided by the athlete on 2026-12-03, 10.2).
  - `fill_sessions.templates`: an easy ride is made of one of them, and lasts from
    the template's `duration.min` to its `duration.max`, which `S-LENGTH` checks
    (11.1). The environment of each says which one an athlete's easy rides take
    (3.4, 10.5).
  - `fill_sessions.long_session.<sport>.max_share_of_week`: no session of the sport
    that is not a key session is a larger share of the week's time in that sport,
    which `W-LONG` checks in a week of enough sessions (11.1). The builder keeps
    every easy ride within it where `W-LONG` checks it (10.2).

**Built in step 6 of stage 3** (2026-12-06): the run and the swim in the schema
(`app/methodology/schema.py`). The athlete approved the step's plan on 2026-12-06;
each point below is a ruling of step 6 of stage 3 approved with it, unless it says
otherwise. `backend/app/methodology/files/README.md` says the same for a person
who writes a file.

- **Sports, environments and anchors.** `sports` names any of `bike`, `run` and
  `swim`. Each template, key or fill, is of one of them, and its environment and
  its targets are its sport's own. There is no `any`. `ENVIRONMENTS` and `ANCHORS`
  in `app/methodology/schema.py` are the one place that says which a sport has, and
  the plan's model reads them too (10.2):

  | Sport | Environments | Anchors |
  |---|---|---|
  | `bike` | `trainer`, `outdoor` | `ftp`, `lthr` |
  | `run` | `outdoor`, `treadmill` | `threshold_pace` |
  | `swim` | `pool`, `open_water` | `css` |

- **A run by pace only.** In step 6 a run is prescribed by pace alone: there is no
  run by heart rate, so a plan reads no run LTHR (the athlete's answer to a
  question of the step's plan, 2026-12-06).
- **A target's range.** The key is `range` for every anchor, the smaller number
  first. Against `threshold_pace` it is fractions of threshold speed, read like
  FTP's: `{anchor: threshold_pace, range: [0.95, 1.0]}` is 95 to 100% of threshold
  speed, so the high fraction is the faster pace. Against `css` it is an offset in
  seconds per 100 m from the CSS pace: `{anchor: css, range: [2, 6]}` is CSS + 2 s
  to CSS + 6 s, an end of 0 is CSS itself, and a negative offset is faster than
  CSS, as in `[-3, 0]`. That a `css` target's key is `range`, and not another name,
  is a ruling of step 6 of stage 3 made after the athlete approved the step's plan.
- **Steps by distance.** A swim step may have `distance_m`, a whole number of
  metres from 1 such as `400`, in place of `duration`: a step has one of the two,
  never both ("a step has a duration or a distance_m, never both") and never
  neither ("a step has a duration, or in a swim a distance_m"). No level stands for
  a distance. Fill templates stay by time, with a `duration` from `min` to `max` in
  every sport. A written `null` for `duration` or `distance_m` is refused with "is
  empty" (a ruling of step 6 of stage 3, made while building, after the approval).
- **Cross-checks added**, each at the field at fault, checked for every template
  after its levels and before the outdoor rule above:
  1. its environment is one of its sport's ("a run template's environment is
     outdoor or treadmill", and one such sentence for each sport);
  2. each of its targets is against an anchor of its sport ("a swim template's
     targets are against css", and so on);
  3. a key template of another sport than the swim has no step by distance ("only
     a swim step is measured by distance: a step of another sport has a
     duration").
- **`schema_version` stays 1**: a file written for stage 2 loads unchanged. The
  shipped file is unchanged in step 6; step 7 of stage 3 added its run and swim
  templates (9.3).
- **What the week builder reads** was unchanged in step 6: it planned the bike
  alone, from the bike's templates, until step 9 of stage 3, which plans the
  sports a week is given, from their own templates (10.2, "The week as built
  across sports"). In step 6 a test held that the
  Polarized file widened with a made-up run and swim, and with `per_sport_max`
  naming the three sports, plans the reference cyclist's weeks as the file alone
  does. Since step 7 the shipped Polarized file holds the run and the swim itself, and the
  test holds that it plans the reference cyclist's weeks as the same file narrowed
  to the bike does (`backend/tests/planner/test_bike_only_builder.py`).

**Built in step C2 of the coach** (2026-12-08): ids for the sources, and coach notes
beside a file. `backend/app/methodology/files/README.md` says the same for a person
who writes notes.

- **Source ids** (`app/methodology/citation.py`). Every source of a loaded file has
  an id a note cites it by: the first author's family name, a hyphen and the year,
  as `seiler-2010`, or `nd` for a source with no year. The family name is the
  author's text up to its first space or comma, in lower case, folded to the letters
  a to z with anything else dropped (`Rønnestad` gives `ronnestad`). Where two or
  more sources of one file would share an id, each takes a letter after it, `a`,
  `b` and so on in the file's order, so the ids of a file all differ. A source whose
  author folds to no letter is refused at its field: "the first author's family name
  has no letter from a to z, so it cannot be cited". The rule is a ruling of the
  checker, which the athlete may overrule.
- **Derived, never written in the file.** The loader works the ids out each time it
  loads a file. A file's hash is over its bytes, and a plan made with another hash
  loses its target on the Calendar and refuses every edit (`FILE_CHANGED`, R58)
  until its week is generated again, which a week under way cannot be. So no
  methodology file changed by a byte in step C2 (a ruling of the checker, found
  while briefing the step), and a test still pins the Polarized file's SHA-256.
- **Per file.** An id is worked out among the sources of one file, so the same work
  may have another id in another file, for instance a letter where the other file
  has none. `get_methodology` gives each source's id (15.3); the route of the
  methodology's detail does not, and Settings shows none (4.4). A test pins the ids
  of both installed files by hand (`SOURCE_IDS`,
  `backend/tests/methodology/test_shipped.py`), so a source added or reordered shows
  which ids moved.
- **Coach notes** (`app/methodology/notes.py`). A file `<id>.yaml` may have notes
  beside it, `<id>.coach.md`: prose for the coach, written from the file's sources
  and reviewed by the athlete before it ships. They are optional. The loader reads
  them with the file, once the file holds, since a note cites the ids of its
  sources (`load_file`), and keeps them on the loaded methodology. When the athlete
  has chosen that methodology, every turn of the coach is sent them after its
  instructions (15.4). The form, checked as they load, every problem with its line:
  - UTF-8 text.
  - The first line is the record of the athlete's acceptance, exactly
    `<!-- Reviewed and accepted by the athlete on YYYY-MM-DD. -->`, with a real day.
    It is neither sent nor counted. Notes without it are refused, so nothing ships
    that the athlete did not review, lane C's notes included (a ruling of the
    checker). No other HTML comment is allowed.
  - After it, every line that is not blank is a heading that starts with `## `, a
    list item that starts with `- `, or a paragraph, and the first is a heading. A
    paragraph and an item are each one line, as in the coach's prompt; no other
    level of heading (a ruling of the checker).
  - Every paragraph and every item ends with at least one citation, one space
    before each: a source's id in square brackets, `[seiler-2010]`, or `[file]` for
    what the methodology file itself sets. A citation may also stand inside a line.
    An id that is neither one of the file's ids nor `file` is refused: "[...] is not
    the id of a source of the file, nor [file]".
  - A square bracket opens only a citation: no link and no footnote. No table, no
    bold, no code.
  - At most 2,500 words, counted on white space, the record left out (decided by
    the athlete on 2026-12-08: the notes go with every turn, so each word is paid
    for on every turn). A test holds the ceiling: "the coach notes have ... words,
    more than 2,500".

  Notes with no methodology file of their name beside them are refused: "coach
  notes belong beside a methodology file of the same name, and none is here".
- **Only numbers `get_methodology` returns** (`app/chat/notes.py`). Every number of
  the coach's instructions supports the same number in a reply (15.4), and the notes
  are part of them, so a number written in the notes is one the coach may say with
  no warning. So a number may stand in the notes only where the coach's number check
  finds it in what `get_methodology` returns for that file, the citations taken out
  first: a share may be written as a percent and seconds as minutes, as in a reply.
  A study's own figures, such as weeks or subjects, are written in words or left
  out (D1, D2). This is checked when the application starts: `create_app` refuses to
  start, naming each notes file and its numbers, "the coach notes state numbers that
  get_methodology does not give for the file:" and the numbers. The check command
  checks them the same way (15.5), and a test loads every shipped notes file and
  finds no such number. The rule is the narrow one: numbers the file states but the
  tool does not return, such as a template's targets, are not allowed, and the notes
  describe a template's steps in words, which the coach reads from
  `get_planned_session` (a ruling of the checker). Known limit: a small number, such
  as 2, is supported by any equal number of the tool's answer, whatever it measures;
  the athlete's review covers that (R85).
- **What the notes say.** The methodology's why, from its sources: nothing about the
  screens or about what the coach can do, which the prompt owns and which changes in
  step C3 and with the week editor. Their last section is "What may move and what
  may not", in terms of the method and the file's rules (rulings of the checker).
- **Not part of the file's hash.** A change of notes costs no stored plan its file,
  and a plan's version stays (R86). A changed notes file is reviewed and accepted
  again, and its first line carries the new day. A methodology file is not changed
  to give a fuller account of its why: that goes in the notes. What the notes'
  author found in the Polarized file's comments is left for the athlete instead (17,
  the record of step C2).
- **In the image.** The notes live beside the file, so the production image carries
  them as it carries the files; a test holds that the build context keeps a
  `.coach.md` beside a methodology file
  (`backend/tests/methodology/test_image.py`).

### 9.3 The Polarized 80/20 file

The first file that ships, `backend/app/methodology/files/polarized_80_20.yaml`, is
the example of the format. The Polarized file replaced, in step 8 of stage 2, the
example for three sports that stood here, whose numbers only illustrated the
format. It was for the bike only until step 7 of stage 3, which added the run and
the swim (below). Since step 18 of stage 3 a second file ships beside it,
`pyramidal.yaml` (9.6, "Pyramidal as built"). The Polarized file holds:

- its sources, each with the numbers it backs;
- the distribution by time in zone over the week: low aims at 93%, between 85% and
  97%; moderate at 0%, at most 5%; high at 7%, between 3% and 15%; and a short week
  of under 4 hours, whose shares may miss by 15 minutes (11.1);
- one or two key sessions a week, at most two on the bike, from two templates on
  the trainer by power: short intervals, five levels from 4 × 4 minutes to 6 × 5,
  and long intervals, three levels from 3 × 8 minutes to 5 × 8, each climbing by
  the `ladder`;
- two fill templates, an endurance ride indoors by power and one outdoors by heart
  rate with its `power_equivalent` (8.5), and a long ride of at most 40% of the
  week;
- since step 7 of stage 3, at most one key run and one key swim a week, from two
  run templates outdoors by threshold pace and two swim templates in the pool by
  CSS; four fill templates, an easy run outdoors and one on the treadmill, an easy
  swim in the pool and one in open water; and a long run of at most 30% of the
  week, with no long swim (below);
- a `step_cycle` of three build weeks and one recovery week;
- three phases: `base`, with less high time; `build`, of 7 weeks, whose blocks are
  the base's; and `taper`, with a higher high share and a `taper` of two weeks, at
  65% and then 45% of the load of the last week before it, that keeps the
  intensity. There is no `peak` phase, so a plan has no peak weeks;
- the six constraints of 9.4.

Step 6 of stage 3 left the file as it was: its bytes and its SHA-256 were those it
had, which a test pins (`backend/tests/methodology/test_shipped.py`). Step 7 of
stage 3 added its run and swim templates, and changed that pinned hash on purpose
(below).

**The athlete reviewed every number and accepted it (R9):** those of version 1 on
2026-12-02, the length of the build on 2026-12-03, and the run and swim numbers of
version 3 on 2026-12-06 (below). Each is proposed from the published sources the
file lists, and a number that no published source gives says so in a comment
beside it. The file says at its top that the athlete accepted them. A number added
or changed later is a default until the athlete reviews it.

**The length of the build** (step 9 of stage 2, 2026-12-03). The file is version 2:
`build: {weeks: 7}` is its one new number, and it has no peak phase. Both come from
a check of the sources made that day for this step. The studies whose polarized or
interval training brought gains lasted 4 to 12 weeks, and none compared lengths or
names a best one. Seven weeks are two loading blocks of three weeks with a recovery
week between them. Counted back from the taper (10.2), a build of all its seven
weeks then opens on a build week, and the week before it, the base's last where the
plan has a base, is a recovery week. The sources read describe a "peak" that does
the work of the file's taper, so a peak phase would only make the taper longer. The
file lists the studies behind the number under `phases.build.weeks` (Neal 2013,
Seiler 2013, Stöggl and Sperlich 2014, two by Rønnestad in 2014, Lindsay 1996,
Hickson 1981). Its header says the number was added on 2026-12-03 and that the
athlete reviewed and accepted it, and that the file has no peak, the same day, and
the comment beside the number says what it is derived from and that no source gives
a best length. The athlete accepted the 7 weeks and the absence of a peak at the
review of step 9, on 2026-12-03 (R9); the sources still name no best length.

**How the shares count.** By intensity, as 8.1 does: the time of a step goes to the
zone of its target, so warm-ups, recoveries and cool-downs are low time, and only
work above FTP is high. The "80/20" of the name counts sessions instead: about one
session in five is hard. Counted by time, a hard session holds much less high time
than its length, about a third of the session-count share in the measurements the
file cites (Sylta 2014). The earlier example's high band, 8% to 20%, fit neither
way of counting. By intensity, a week of 8 hours or more at the lower levels could
not reach 8% even with two key sessions; counting whole sessions, one interval
session alone is more than 20% of any week under about 5 hours. Hence 3% to 15%,
aiming at 7%. The athlete accepted this counting with the numbers. The counting
itself is applied by the validator built in step 9, which zones a step by the middle
of its range (8.1, 11.1).

**The run and the swim** (step 7 of stage 3, 2026-12-06). The file is version 3:
it names `sports: [bike, run, swim]`, its summary no longer says bike only, and
everything of the bike is as it was. Every number of the run and the swim was a
ruling of step 7 of stage 3, not approved with a plan, because the athlete waived
approval of the step's plan (17). The athlete then reviewed the numbers and
accepted them on 2026-12-06, after the step's pull request was opened ("reviewed
and merged"; R9). The header of the file says that they were added and accepted
on 2026-12-06. The review did not check the papers that could not be read (below):
the comments beside their numbers still say so.

- **Key sessions.** `per_week` stays one to two; `per_sport_max` is two on the
  bike, one run and one swim. Each key template climbs by the `ladder`, moving up
  after two weeks at a level, like the bike's.
  - Short run intervals, outdoors: a 15-minute warm-up at 78–88% of threshold
    speed; repeats of 4 minutes at 104–110% with 3 minutes at 65–78% between; a
    10-minute cool-down at 78–88%. Three levels, 4, 5 and 6 repeats.
  - Long run intervals, outdoors: the same warm-up and cool-down; repeats of 8
    minutes at 100–103% with 2 minutes at 65–78% between. Three levels, 3, 4 and 5
    repeats.
  - Short swim intervals, in the pool, every step by distance: a 400 m warm-up at
    CSS + 8 to CSS + 14 s per 100 m; repeats of 100 m at CSS − 4 to CSS − 1 s with
    50 m at CSS + 8 to + 14 between; a 200 m cool-down at CSS + 8 to + 14. Four
    levels, 6, 8, 10 and 12 repeats.
  - Long swim intervals, in the pool: the same warm-up and cool-down; repeats of
    200 m at CSS − 2 s to CSS with 50 m at CSS + 8 to + 14 between. Three levels,
    4, 5 and 6 repeats.
- **Fill templates**, by time: an easy run outdoors of 30 minutes to 2 hours 30
  and one on the treadmill of 30 minutes to an hour, both at 78–88% of threshold
  speed; an easy swim in the pool of 30 minutes to 1 hour 15 and one in open water
  of 20 minutes to 1 hour 30, both at CSS + 8 to CSS + 15 s per 100 m.
- **Long sessions.** A long run is at most 30% of the week's running time. There
  is no long swim, which the schema allows: `long_session` names only the sports
  whose long session is bounded.
- **The rest at the wall.** The rest between swim repeats is easy swimming, a step
  by distance with a target, not a pause without one: the schema, the plan in
  memory and the workout text have no step without a target (a ruling of step 7
  of stage 3; step 6 had left the question to this step). That ruling is the
  Polarized file's: the Pyramidal file writes the rest of its CSS hundreds as 15
  seconds of easy swimming by time, a step by duration among steps by distance,
  which the schema allows (9.6).
- **Zones.** By the rule of 8.1, every warm-up, recovery, cool-down and fill of the
  run and the swim is low, and every work step high, which a test holds
  (`backend/tests/methodology/test_shipped.py`). So a run's or a swim's key
  session, like a ride's, holds high time only in its work.
- **Sources.** Three already listed are named for more numbers: Helgerud 2007 for
  the short run intervals' 4 minutes of work and 3 of recovery; Seiler, Jøranson,
  Olesen and Hetlelid 2013 for the long run intervals' 8-minute bouts; and Seiler
  and Hetlelid 2005 for their 2 minutes of recovery. Their pages could not be read
  on 2026-12-06, so their use for the run rests on what is known of the studies,
  not on a reading that day; whether the subjects of Seiler and others 2013 ran or
  cycled was not confirmed. The file says so in a comment beside each (R9). Two
  are new: Friel's quick guide to setting zones (2012), read in full on
  2026-12-06, backs every run range, zone 2 (78–88% of threshold speed) for the
  warm-ups, cool-downs and easy runs, zone 1 (below 78%) for the recoveries, zone
  5a (100–103%) for the long intervals and zone 5b (104–111%) for the short ones;
  and Wakayoshi and others (1992), of which only the listing was read (title,
  authors, journal and year, not the abstract), is named for the CSS, critical
  velocity, as the anchor of every swim target.
- **What no source read gives**, each said in a comment beside it: the swim's
  offsets from CSS and its distances, warm-up, repeats, rests and cool-down; the
  levels of the swim, and the run's levels beyond the first; the run's warm-up of
  15 minutes and cool-down of 10; the lengths of the run and swim fill templates;
  the long run's 30%; the run's and the swim's `per_sport_max`; and the two weeks
  at a level before the ladder moves up, as for the bike.
- **What it changes.** Nothing planned a run or a swim in step 7: the week builder
  planned the bike alone until step 9 of stage 3 (10.2), and a test holds that the file plans the
  reference cyclist's weeks as its bike alone does; the reference weeks of 11.3 are
  byte for byte what they were. The workout text of each new template is written
  out in `backend/tests/publishing/test_text.py`. A change to the file changes its
  hash, so a week generated before step 7 was made with another file: on the
  Calendar its intensity shows the shares alone with the sentence that the
  methodology file has changed since the week was planned (`no_target` of case
  `changed`, 16), and Planning says the same beside the plan's methodology (4.2).
  Its target is shown again once the week is generated anew, which a Generate may
  do because the hash is part of what "the same plan" compares (10.2).

**Its coach notes** (step C2 of the coach): `polarized_80_20.coach.md`, beside the
file, in the form of 9.2, "Coach notes". They were written from the file's sources,
nine read in full and seventeen as abstracts, with a log of how far each was read
and which source backs each statement; checked claim by claim against the sources by
an independent reader who had not seen the author's log; and reviewed and accepted
by the athlete on 2026-12-08, the day the notes' first line names. They are 2,131
words, counted on white space as the loader counts them, the record left out, under
the ceiling of 2,500. The notes, not this
section, are the coach's account of the method: they are not copied here. The file
did not change by a byte for them (9.2). Three findings of that check stay in the
file's comments as they are, for the athlete, since the file does not change (17,
the record of step C2).

### 9.4 Primitive catalog

| Kind | Name | Parameters | Behavior | Built |
|---|---|---|---|---|
| Load progression | `step_cycle` | build weeks, recovery weeks, increase, recovery factor | N building weeks, then a lighter week | Yes, with the factor of a week |
| | `linear` | increase | Constant weekly increase | No |
| | `hold` | – | Keep last week's load | No |
| | `taper` | weeks, volume factors, keep intensity | Cut volume before an event, keep intensity | Yes, with the factor of a week; keep intensity must be true |
| Template progression | `ladder` | advance after, hold on miss | Move to the next level after N sessions at a level: completed ones with hold on miss, every planned one without | Yes, as a function |
| | `extend_duration` | step, cap | Lengthen the main set | No |
| Constraint | `max_hard_days_in_row` | value | Bounds `W-HARDROW` | Yes |
| | `min_hours_between_key_sessions` | value | Bounds `W-SPACING` | Yes |
| | `max_fitness_ramp_per_week` | value | Projected fitness gain per week; bounds `W-RAMP` | Yes |
| | `max_sessions_per_day` | value | Bounds `S-DAYMAX` | Yes |
| | `no_key_run_after_key_bike_within_hours` | value | Would tighten the 24 hours of `W-CROSS` (10.4) | No: since step 8 of stage 3 `W-CROSS` checks 10.4's default |
| | `key_bike_power_sessions_on_trainer` | – | Enforces D3; bounds `S-ENV` | Yes |
| | `long_run_not_after_long_ride` | – | Unless the template is a brick | No: since step 8 of stage 3 `W-CROSS` checks 10.4's rule; since the brick step of stage 3 a brick of bike then run never holds the long run, so the rule needs no exception (10.4) |
| | `recovery_week_every` | weeks | Bounds `B-RECOVERY` | Yes |

Each primitive has a typed parameter model, a docstring that states its behavior, and
its own unit tests. Adding a methodology that needs new behavior means adding a
primitive first.

**Built in step 8 of stage 2** (2026-12-02): the primitives the Polarized file names,
in `app/methodology/primitives.py`. Each has a parameter model that refuses an unknown
field, a docstring, a sentence that says what it does with its parameters
(`describe()`, which Settings shows, 4.4) and unit tests whose expected values are
worked out by hand. A file names a load progression and a template progression by
`strategy` and a constraint by `rule`; a name the registry does not hold is refused at
its path. A test holds that the registry, the models and the unions agree, and that
every constraint names the invariant of 11.1 it bounds.

- **`step_cycle`**: `build_weeks` and `recovery_weeks` from 1, `increase` and
  `recovery_factor` each strictly between 0 and 1. A run starts with a build week
  at 1.0. Each build week is `increase` above the build week before it, across the
  recovery weeks between them; each recovery week is `recovery_factor` times the
  last build week before it. With 3, 1, 0.06 and 0.65 the weeks run 1.0, 1.06,
  1.1236, 0.73034, 1.191016, and so on.
  - Added in step 9 of stage 2, for the outline (10.2), each tested against the
    factors above: whether week n of a run, counted from 0, is a recovery week
    (`is_recovery_week`: its place in the cycle, n modulo build plus recovery
    weeks, comes after the build weeks); the load of the build week after a build
    week of a given load (`next_build_load`: `increase` above it, whatever
    recovery weeks lie between); and the load of a recovery week after a build week
    of a given load (`recovery_load`: `recovery_factor` times it). The last two
    refuse a load below 0 or not finite.
- **`taper`**: `weeks` from 1, one `volume_factors` entry a week, each strictly
  between 0 and 1 and each below the one before (`B-TAPER`), and `keep_intensity`.
  Week n of the taper, counted from 0, carries `volume_factors[n]` of the load of
  the last week before the taper, not of the taper's week before it. A plan's taper
  lasts these `weeks` (decided by the athlete on 2026-12-03, R26; 9.2), and the
  event's duration is not read. In the outline (10.2) the week before the taper is
  the last build week of a cycle, and its target as cut is the load the first
  factor applies to. Each later taper week is the taper week before it, as cut,
  times the ratio of their factors, so that a cut is passed on and the taper still
  falls week by week; uncut, that is the factor's share of the last build week.
  - `keep_intensity` must be true (decided by the athlete on 2026-12-03, step 10
    of stage 2): a taper's key sessions are planned like any week's, so nothing
    would read false. A file that says false is refused when it is loaded, at the
    field, with "a taper that drops the intensity is not built: keep_intensity is
    true".
- **`ladder`**: `advance_after` from 1 and `hold_on_miss`. Built as a function in
  step 10 of stage 2 (decided by the athlete on 2026-12-03): `level_after` takes
  the level a template stands at, how many levels it has, and one outcome for each
  session planned at that level since it was reached, completed or missed. With
  `hold_on_miss` only completed sessions count; without it every planned one
  counts. When those that count reach `advance_after`, the answer is the next
  level, and otherwise the same one. It climbs one level for each call, and the
  top level stays the top (a ruling). A level outside the template's, or fewer
  than one level, is a `ValueError`. Its sentence says the same: without
  `hold_on_miss` it counts planned sessions, "completed or missed", and with it
  completed ones. Nothing calls it yet: the week builder takes each template's
  level as an input (10.1), and which sessions were completed needs them matched
  with planned ones (13.1). Every template stood at its first level until the
  week brief of stage 3: Generate gave the week builder no levels (decided by the
  athlete on 2026-12-04, step 11 of stage 2; R33). Since then Generate gives the
  level each key template was last planned at, else its first (decided by the
  athlete on 2026-12-08; 10.2, "The week brief as built"), and the ladder is still
  called by nothing: no level rises by itself.
- **The six constraints**, each naming the invariant of 11.1 it bounds. Since step
  9 of stage 2 each is applied by the validator to a week, or to the outline, as
  11.1 says. Each week reads the rules of its own phase, merged (9.2), and a rule
  that phase does not name does not apply to it:
  - `max_hard_days_in_row`, a whole number from 1, `W-HARDROW`. A day is hard when
    a session on it has time above low.
  - `min_hours_between_key_sessions`, a whole number from 1, `W-SPACING`. The
    hours run from the start of one key session to the start of the next.
  - `max_fitness_ramp_per_week`, a number above 0: fitness, the CTL of 8.6, a week.
    `W-RAMP`. The outline also cuts a week's target to what it allows (10.2).
  - `max_sessions_per_day`, 1 or 2: a methodology may only tighten the default of
    10.4, and the lowest of the three limits holds (3.3). `S-DAYMAX`.
  - `key_bike_power_sessions_on_trainer`, no value, `S-ENV`, which loading checks
    against the templates (9.2).
  - `recovery_week_every`, a whole number of weeks from 2, `B-RECOVERY`, which
    loading checks against a `step_cycle` (9.2).
- **Not built**, since no file names them: `linear`, `hold` and `extend_duration`;
  and the two rules about runs, which come with the run in stage 3.

### 9.5 Norwegian approximation

The Norwegian model controls threshold work by blood lactate, which this system does
not have. The file approximates it:

- Threshold intervals sit just below the second threshold. Default targets: 88–94% of
  FTP on the trainer, 92–97% of threshold speed on the run.
- An HR ceiling (default LTHR − 5 bpm) applies to every work step. The watch and Zwift
  cannot enforce it, so it is checked afterwards: a session that broke the ceiling is
  marked "over-reached" and holds its progression level.
- Double-threshold days need two availability windows on the same day. Without them
  the planner schedules single threshold sessions.
- The distribution has a large moderate-zone share compared with the polarized file.

The file's `summary` states that this is an approximation without lactate control.

### 9.6 Pyramidal and Long distance

- **Pyramidal** uses the same structure as the polarized file with a different
  distribution: most time low, a clear moderate share, the smallest share high. Its
  key templates are threshold sessions and one high template for each sport (the
  athlete's choice of 2026-12-08; this line first said that they were all
  threshold-type sessions). Built in step 18 of stage 3 (below).
- **Long distance** puts aerobic volume first. It adds long-session progressions
  (`extend_duration`), brick templates, race-pace templates anchored to the event's
  target intensity, and durability sessions (quality work late in a long session). It
  is meant for 70.3 and full-distance event goals; the planner warns when it is chosen
  for anything else.

**Pyramidal as built** (step 18 of stage 3, 2026-12-08). The file that ships is
`backend/app/methodology/files/pyramidal.yaml`, id `pyramidal`, name "Pyramidal",
version 1, for the bike, the run and the swim. The athlete approved the step's
plan on 2026-12-08 and accepted every number of the file the same day (R9, 17); a
test pins its SHA-256 (`backend/tests/methodology/test_pyramidal.py`). It holds:

- **The distribution**, by time in zone over the week, counted as 8.1 counts it:
  low aims at 85%, between 70% and 97%; moderate at 10%, between 0% and 20%; high at
  5%, between 0% and 10%; and the short week of the Polarized file, under 4 hours,
  whose shares may miss by 15 minutes (11.1). The targets lie between the median of
  elite distributions in Sperlich 2023 (85/7/6) and the pyramidal group of Filipas
  2022 (78/15/7 as reported). The minimums of moderate and high are 0 because a
  week of a single key session holds only one of the two. The bands were set so that
  the week builder's weeks pass, measured on 2026-12-08, and no source gives them;
  the file's comment says so. Plans land below the studies' moderate share, because
  warm-ups and recoveries count as low and the made-up athletes train 8 to 10 hours
  a week: the reference cyclist's plan on Pyramidal averages about 89.6% low, 7.2%
  moderate and 3.2% high, the triathlete's about 91.7%, 5.4% and 2.9% (11.3).
- **Six key templates**, two for each sport, in this order: for the bike, threshold
  intervals then VO2max intervals; for the run, VO2max run intervals then tempo
  intervals; for the swim, CSS hundreds then VO2max swim intervals. Each climbs by
  the `ladder`, moving up after two weeks at a level.
  - Threshold intervals, on the trainer by power: a 20-minute warm-up at 56–75% of
    FTP; repeats at 95–100% with 2 minutes at 45–55% between; a 15-minute cool-down
    at 45–65%. Three levels: 5 × 6 minutes, 6 × 7 and 6 × 8. The levels and the
    recovery are the threshold arm of Stöggl and Sperlich 2014; the work is the top
    of Coggan's level 4 cut at 100%, so that no work step is high.
  - Tempo intervals, outdoors by threshold pace: a 15-minute warm-up at 78–88% of
    threshold speed; repeats of 10 minutes at 88–94%, Friel's run zone 3, with 2
    minutes at 65–78% between; a 10-minute cool-down at 78–88%. Four levels, 3, 4,
    5 and 6 repeats; the top one is Talsnes 2024's session.
  - CSS hundreds, in the pool: a 400 m warm-up at CSS + 8 to CSS + 14 s per 100 m;
    repeats of 100 m at CSS to CSS + 3 s, with 15 seconds of easy swimming at
    CSS + 8 to + 14 between, a step by time; a 200 m cool-down at CSS + 8 to + 14.
    Five levels, 8, 10, 12, 15 and 20 repeats. The pace at CSS, the 15-second rest
    and the 20 repeats are Mosley 2015, the slower end of CSS + 3 s Freeman 2016,
    and the 10 repeats Botyarov 2021.
  - The three high templates, VO2max intervals for the bike, the run and the swim,
    are the Polarized file's short intervals of each sport (9.3) with ids and names
    of their own (`bike_vo2_intervals`, `run_vo2_intervals`,
    `swim_vo2_intervals`), every number as it is there.
- **What it copies from the Polarized file**, numbers accepted with that file and
  written here again: `per_week` one to two and `per_sport_max` bike 2, run 1,
  swim 1; the six fill templates and the long sessions (a long ride of at most 40%,
  a long run of at most 30%, no long swim); the `step_cycle` of three build weeks
  and one recovery week; the phases, `base`, a `build` of 7 weeks, no `peak`, and a
  `taper` of two weeks at 65% and 45% that keeps the intensity; and the six
  constraints. A test holds them equal to Polarized's.
- **The phases**, pyramidal in every one: the base aims at 88/9/3, with more low time
  and less intensity before the build (Tønnessen 2014, Sperlich 2023, and the
  general period of Selles-Perez 2019); the taper at 83/11/6, its key sessions kept
  while the volume falls (Bosquet 2007, Mujika 2003). Their values come from no
  source; the file says so.
- **The swim's rest by time.** The rest between the CSS hundreds is 15 seconds of
  easy swimming, a step by duration inside a template whose other steps are by
  distance, which the schema already allowed (9.2). The Polarized file's rest at the
  wall is a step by distance (9.3, a ruling of step 7 of stage 3); the Pyramidal file
  writes the rest by time, a choice the athlete accepted on 2026-12-08.
- **Why two templates for each sport, in this order** (measured on 2026-12-08 on the
  reference plans and on 6,000 drawn weeks; nothing of the measurement is
  committed). The builder takes each sport's key templates in turn in the file's
  order (`key_cycle`, `_first_after`, 10.2). With three templates for a sport (a
  sweet-spot ride, cruise intervals and CSS 200s were tried) half the cyclist's
  weeks held threshold sessions only, and the triathlete's recovery weeks two high
  sessions. With two in the order above every week of two key sessions in the
  reference plans holds one threshold and one high session, which a test holds for
  the triathlete (`backend/tests/planner/test_pyramidal_weeks.py`); with the run's
  two the other way round, four of the triathlete's twelve weeks lose one or the
  other (R75). On drawn weeks the file was refused by `W-DIST` about as often as the
  Polarized file, 24 against 23 of 2,000 chained draws (R76).
- **Its sources**, each with the numbers it backs. Read in full by the checker on
  2026-12-08: Filipas 2022, Stöggl and Sperlich 2014, Talsnes 2024, Friel's quick
  guide to setting zones, Coggan's power levels, Mosley 2015 and Oliveira 2024. Read
  by a research assistant and not checked by the checker: Sperlich 2023,
  Selles-Perez 2019, Freeman 2016 and Botyarov 2021. Read as an abstract only:
  Esteve-Lanao 2007. The sources of the numbers copied from the Polarized file are
  listed again with them. Oliveira 2024, a meta-analysis, backs no number: it found
  polarized training raising VO2peak a little more and no distribution better for
  performance, and the file does not claim to be better than the Polarized file.
- **What no source gives**, each said in a comment beside it: the bands, the base's
  and the taper's targets, the run's warm-up of 15 minutes and cool-down of 10, the
  tempo intervals' 3, 4 and 5 repeats, the CSS hundreds' 8, 12 and 15, the swim's
  VO2max offsets, distances and levels, and the two weeks at a level, as in the
  Polarized file.
- **What it changes.** Nothing for an athlete on the Polarized file: its bytes and
  its hash are unchanged, so nothing published is sent again. The athlete chooses
  Pyramidal on Settings, which lists Polarized 80/20 then Pyramidal (4.4), and
  Generate plans from it like any methodology. No schema, primitive, invariant,
  migration, route or screen changed. The workout text of each of its templates is
  written out in `backend/tests/publishing/test_text.py`. Two reference athletes
  plan with it (11.3).
- **No coach notes yet.** Pyramidal's coach notes are not part of step C2 of the
  coach: lane C writes them after it, in the form of 9.2 ("Coach notes"), with the
  athlete's review (decided by the athlete on 2026-12-08). Until then an athlete on
  Pyramidal is sent the coach's prompt alone, since the file has no notes beside it
  (`turn_instructions`, 15.4), and the prompt says how to explain from the file
  without notes.

---

## 10. Planner

### 10.1 Inputs and outputs

**Inputs:** goals, availability, methodology, preferences, current athlete state
(thresholds, fitness, fatigue, recent weeks, template levels), and the current date.

**Outputs:** the outline (phases and weekly load targets up to the last goal date, or
a rolling 8 weeks with no dated goal), the next week in full detail, and a rationale
for every session.

The planner is a pure function of its inputs: the same inputs give the same plan. Ties
are broken by a fixed ordering, never by chance.

**Built so far** (steps 9 and 10 of stage 2, 2026-12-03): the outline, `build_outline`
in `app/planner/outline.py`, the plan of a week in memory (`app/planner/model.py`),
the checks of an outline and of a week (11.1), the week builder, `build_week` in
`app/planner/week.py`, and the ceiling of each phase (`app/planner/ceiling.py`).
Since step 11 of stage 2 Generate calls them, through `make_plan` in
`app/planner/plan.py`, which is pure too, and stores what they make (10.2, "The
plan as built"; 6).

The outline is a pure function of the inputs its caller gives it (`OutlineInputs`),
and reads no table:

- `methodology`, a loaded file (9.2), read through its primitives (`step_cycle`,
  `taper`), the rules of each phase and the length of each phase;
- `first_week`, a week from a Monday to the Sunday after it (`app.athlete.week`);
- `event_day`, the day of an A event, or none. B and C events do not shape the
  outline (decided by the athlete on 2026-12-03), and are not handled before stage 3
  (decided the same day, 3.2);
- `reference_load`, a number from 0 that stands for the load of the last build week
  before the outline, which its first weeks build on;
- `fitness`, a number from 0: fitness (8.6) on the day before the first week;
- `ceilings`, a number from 0 for each phase it names (base, build, peak, taper): the
  most load a week of that phase can carry, which `ceilings` in
  `app/planner/ceiling.py` works out (10.2). A phase it does not name has no
  ceiling, and a name that is not a phase is refused;
- `first_position`, a place in the cycle from 0 to below the cycle's length: the
  first week's, without an event. With an event it must be 0, its default, since
  the places are then counted back (10.2);
- `first_target` (the week brief of stage 3), the load the first week aims at
  when its brief sets one, a finite number from 0, or none, its default, when the
  methodology fills it (10.2, "The week brief as built").

An event before the first week, or an input outside its range, is refused with a
`ValueError`. Where Generate reads the reference load and the fitness from is in
10.2, "The plan as built" (R31, closed).

The outline holds its phases, each from its first day to its last; its weeks, each
with its phase, its kind (build, recovery or taper), its planned days, the load it
aims at and what set that target (`set_by`: progression, ramp or ceiling, and since
the week brief of stage 3 `brief`, for a first week whose brief set its load); and
the event's day. How each is worked out is in 10.2.

The week builder (step 10; how it works is in 10.2 and 10.3) is a pure function of
what its caller gives it (`WeekInputs`), and reads no table:

- `methodology`, a loaded file (9.2); the week reads the merged view of its phase;
- `week`, a week of the outline (`OutlineWeek`): its Monday, its phase, its kind,
  how many of its days it plans, from the Monday on, and its target load;
- `windows`, each day's windows as they hold that day, the weekly template's or a
  single day's (3.3), by date. Only those of the planned days are read, and a day
  missing from it has none;
- `limits`, the athlete's sessions a day and most of weekly hours (3.3);
- `preferences`, the long ride's day, the rest day and where easy rides are done
  (3.4), and the long run's day, stored since step 8 of stage 3 and read since
  step 9 only for a week planned with the run, and since the brick step of stage 3
  the brick days (`bricks`, a weekday and a kind each, in weekday order, none by
  default), read only for a brick whose kind's sports are all planned (10.2,
  "Bricks as built");
- `snapshot`, the thresholds that hold on every day of the week: one snapshot for
  the whole week (decided by the athlete on 2026-12-03);
- `levels`, by key template id, the index of the level the template stands at. A
  template it does not name stands at its first (a ruling), and a level past a
  template's last is its last (a ruling). Generate gave none, so every template
  stood at its first (decided by the athlete on 2026-12-04, step 11 of stage 2;
  9.4, R33), until the week brief of stage 3: since then Generate gives the levels
  last planned (10.2, "The week brief as built");
- `fitness_before`, fitness (8.6) on the day before the week, which `W-RAMP` steps
  from;
- `before`, the planned sessions of the week before, none by default: the key
  sessions go on from them (10.2) and `W-SPACING` and `W-HARDROW` look back on them
  (11.1);
- `sports` (step 9 of stage 3), the sports the week is planned for: one or more of
  bike, run and swim, each once, in that order, the bike alone by default. The
  builder takes them from its caller and reads no profile; since step 10 of stage 3
  Generate passes the sports of the athlete's profile (10.2, "The plan as built");
- `brief` (the week brief of stage 3), the week's brief (`WeekBrief`), none by
  default: what it sets takes the place of what the builder would choose, and a
  field it leaves out is chosen as without a brief. Its caller checks it first;
  the constructor refuses with a `ValueError` what no checked brief can ask
  (10.2, "The week brief as built").

A level that is not a whole number from 0, a fitness that is not a finite number, or
sports that are not one or more of bike, run and swim, each once and in that order,
is refused with a `ValueError`. The answer is one of two:

- **A week built** (`BuiltWeek`): the planned week (`PlannedWeek`, its sessions in
  order of day and start, each with its steps, targets resolved against the
  snapshot, planned load, snapshot and reason); `load`, the sum of its sessions'
  planned loads; `limited_by`, what stopped the easy riding from being longer:
  `target`, `hours`, `windows`, `distribution` or `ramp` (decided by the athlete on
  2026-12-03); and `above_target`, true when the week's load is over its target.
  The week passes every check of 11.1, `W-RAMP` included.
- **A refusal** (`Refusal`): its case, its fixed sentence (10.2), and `broken`, the
  invariants of 11.1 that stood in the way, for the case `no_week_passes` alone.

A session's reason (`reason` on `PlannedSession`) is the rationale of the outputs
above as built so far: `key`, `long` or `fill`, each with a fixed sentence
(`REASONS` in `app/planner/model.py`): "One of the week's key sessions.", "The
week's long ride." and "Easy riding that brings the week to its load." (decided by
the athlete on 2026-12-03). A key session's reason is `key`, and no other's is.
Planning shows the sentence with each session, and so does the page of a planned
session, under its numbers (4.1, 4.2). Since step 9 of stage 3 the sentences are by
the session's sport too (`REASONS_BY_SPORT`, `reason_sentence`; a ruling): a run's
are "One of the week's key sessions.", "The week's long run." and "Easy running that
brings the week to its load."; a swim's "One of the week's key sessions.", "The
week's long swim." and "Easy swimming that brings the week to its load.", though no
week has a long swim. A ride's stay `REASONS`. Since step 10 of stage 3 the API
says every session's reason through `reason_sentence`, by its sport, on Planning
and on the page of a planned session alike (16).

Since the brick step of stage 3 a planned session also holds its place among the
legs of its day's brick (`brick` on `PlannedSession`, from 1, or none for a session
that is no leg, none by default); a place that is not a whole number from 1 to 3 is
refused with a `ValueError`. Whether the legs of a day make a brick is the
validator's (`S-BRICK`, 11.1). A leg has the reason of any easy session of its
sport, `long` or `fill`, never `key`. A built week may hold fewer bricks than were
asked; which were left out is worked out when read, and stored nowhere (`left_out`,
10.2, "Bricks as built").

### 10.2 Pipeline

1. **Resolve goals into phases.**
   - *A event:* count back from the date: taper, peak, build, base. Whatever time
     remains beyond that is base. The taper's length is the methodology file's, not
     the event's duration (decided by the athlete on 2026-12-03, R26). Built in step
     9 of stage 2 (below).
   - *B event:* a short taper of 3 to 5 days inside the running phase. Stage 3
     (decided by the athlete on 2026-12-03, 3.2).
   - *C event:* replaces that day's key session; no taper. Stage 3 (decided the
     same day). In stage 2 the day of a B or C event only gets no session: whatever
     builds the week gives it no windows.
   - *Marker goal:* a focus block of 6 to 8 weeks that raises that sport's share of key
     sessions, ending in a test session.
   - *Base goal:* repeating cycles with no end date. Built in step 9 as a rolling 8
     weeks of base (below).
   - *Several goals:* A events shape the timeline; marker goals become the emphasis of
     base and build phases; conflicts are reported.
2. **Set the weekly load target** from the load of the last build week, the
   progression strategy for the phase, and the ramp limit. Built in step 9 as the
   outline's targets (below), from a reference load the caller gives. Since step 11
   Generate reads it as the heaviest week of the last step cycle, not last week's
   completed load as this item first said (below, "The plan as built"; R31).
   Since the week brief of stage 3 the week's brief may set the first week's
   load, within the most the code allows, and a build week set so ends the
   reference load's look-back (below, "The week brief as built").
3. **Split by sport.** For triathlon, start from the event's typical time split and
   shift it by per-sport weights the athlete can adjust (a strong swimmer may lower the
   swim share). For a single sport, 100%. Stage 3: stage 2 plans the bike alone.
   Since step 9 of stage 3 the week builder splits a week's planned time by default
   shares of 50% bike, 30% run and 20% swim, rescaled over the sports planned
   (`SHARES` in `app/planner/fill.py`; decided by the athlete on 2026-12-07, a
   default from no published source, R9). The event's typical split and the
   athlete's weights replace them in a later step of stage 3 ("The week as built",
   below). Since the week brief of stage 3 a week's brief may set the split in its
   place (below, "The week brief as built").
4. **Choose key sessions:** how many the phase allows, which templates, at which
   level. Built in step 10 for the bike (below). Since the week brief of stage 3,
   unless the week's brief sets them, each template stands at the level it was
   last planned at (below, "The week brief as built").
5. **Fill** with low-intensity sessions until the first limit is reached: load target,
   weekly hours, or window capacity. The binding limit is reported ("limited by
   availability"). Built in step 10 for the bike, which reports the shares and the
   ramp as limits too (below). Since the week brief of stage 3 a week's brief may
   set the long sessions' lengths (below, "The week brief as built").
6. **Schedule into windows** (10.3). Built in step 10 for the bike. Since the week
   brief of stage 3 a week's brief may narrow the sports a day's windows allow
   and say which bricks the week holds (below, "The week brief as built").
7. **Resolve targets:** turn every anchor-relative target into watts, pace or HR using
   the thresholds valid that day, and store the threshold snapshot on the session.
   The function that does it is built in step 9 (`resolve` in
   `app/planner/targets.py`), so that the week builder and `S-TARGET` (11.1)
   cannot disagree: each end of a target is the threshold times its fraction, to
   the nearest whole watt or beat per minute, a half going up (decided by the
   athlete on 2026-12-03). A product of floats can miss the half it is on paper
   (300 × 0.205 is 61.49999999999999), so a product whose part after the point is
   at least 0.5 − 1e-6 goes up. A snapshot without the anchor's threshold resolves
   to nothing. The week builder resolves every target of a week against one
   snapshot and keeps it on each session (step 10), and since step 11 the snapshot
   is stored with each session (`planned_session.snapshot`, 6). The snapshot is
   the FTP and the LTHR that hold on the week's Monday (a ruling of step 11, to
   review). Since step 6 of stage 3 it resolves a pace too, to whole seconds, a
   half going up (`nearest_whole`, which now takes any finite value: −2.5 gives
   −2). Against `threshold_pace` each end is the threshold pace in seconds per
   kilometre divided by its fraction, so the high fraction gives the faster end;
   against `css` each end is the CSS in seconds per 100 m plus its offset. A
   resolved pair has the smaller number first, which for a pace is the faster
   end. The snapshot holds the run's threshold pace in seconds per kilometre and
   the CSS in seconds per 100 m (`Snapshot.threshold_pace`, `Snapshot.css`), each
   above zero or none. These are rulings of step 6 of stage 3, approved by the
   athlete with the step's plan on 2026-12-06. Step 2 of stage 3 stores those
   thresholds in these units, and since step 10 Generate reads them into a plan's
   snapshot as they are stored, as they hold on the week's Monday, each only for a
   plan of its sport (3.1, "The plan as built").
8. **Validate** (section 11). A plan that fails a hard invariant is not saved. The
   week builder answers only a week that passes every check of 11.1 (step 10).

Items 4 to 6 are built for the bike in step 10 of stage 2, and with them the rest of
7 and the week's side of 8; so are the sessions and their planned loads (8.5), the
ladder as a function (9.4) and the ceiling of each phase. Item 3 is stage 3's, as
are B and C events. Step 9 of stage 3 built items 3 to 6 for any set of the three
sports in the pure builder, item 3 by default shares (above), and since step 10 of
stage 3 Generate plans the sports of the athlete's profile ("The plan as built",
below). A least of weekly hours is not built (decided by the athlete on
2026-12-03, R29). Reading their inputs from the tables and storing the outline and
the week were built in step 11 (below, "The plan as built").

**The outline as built** (step 9 of stage 2). The athlete decided on 2026-12-03 how
the weeks, the phases, the place of a week in the cycle, the loads and the cuts are
worked out. Where those picks were silent the planner of the step ruled: a point
marked "a ruling" below is the planner's, not the athlete's. The code is
`app/planner/outline.py`.

- **Weeks** run Monday to Sunday (`app.athlete.week`). With an event the outline runs
  from the first week to the event's week, both included, so an event in the first
  week makes an outline of one week. Without one it runs 8 weeks
  (`WEEKS_WITHOUT_EVENT`).
- **Planned days.** A week plans its seven days, but the event's week plans only the
  days before the event: none for an event on a Monday, six for one on a Sunday. The
  event's day is not planned.
- **Phases are counted back from the event.** The taper takes its length (9.2), or
  every week when the outline is shorter, and then keeps its last weeks and their
  factors. Then the peak and then the build each take what is left, up to their
  length, and the base takes the rest. A phase of no weeks is left out. Phases change
  on Mondays: each runs from its first Monday to its last Sunday, except the last,
  which ends on the event day. Without an event the outline is one base phase, which
  ends on the last week's Sunday.
- **Build or recovery.** A week of the base, the build or the peak is a build week or
  a recovery week by its place in the cycle of the file's `step_cycle`, whose lengths
  the three phases share (9.2). With an event, the weeks before the taper are
  numbered back from it, 1 being the week just before the taper, or the event's own
  week when the outline has no taper week. Week n has the place (build weeks − n)
  modulo (build weeks + recovery weeks), so the week before the taper is always the
  last build week of a cycle. Without an event the first week has the place
  `first_position`, and the places run forward. A place from the build weeks on is a
  recovery week. With the Polarized file, counted back from the taper: build, build,
  build, recovery, and so on.
- **Loads.** Walking forward, the outline keeps the target of the last build week, as
  cut and as a full week's load; before the first build week the reference load
  stands for it.
  - A build week is that load raised by its own phase's `increase`
    (`next_build_load`); a recovery week is that load times its own phase's
    `recovery_factor` (`recovery_load`).
  - The first taper week is its factor times that load. Each later taper week is the
    taper week before it, as cut and as a full week's load, times the ratio of their
    factors (a ruling): uncut, that is its factor times the last build week.
  - The event's week counts in proportion to its planned days: its progression's
    value is planned days / 7 of a full week's, whatever its kind (the share was
    decided; that it applies to every kind and to the ceiling is a ruling).
- **Cuts.** A week's target is the lowest of three values: the progression's, above;
  the most load its own phase's `max_fitness_ramp_per_week` allows, when the phase
  names one; and its own phase's ceiling times planned days / 7, when the inputs
  give that phase one (10.1; a ceiling for each phase since step 10). For the
  ramp the week's load is spread evenly over its planned days and is zero on the
  others (a ruling, the same in `W-RAMP` on an outline, 11.1), and fitness is stepped
  day by day by the formula of 8.6 from where the weeks before left it, to the week's
  Sunday. The gain is linear in the load, so the most is found exactly. `set_by` names
  the value that set the target. Values within 1e-9 of the lowest tie, and the first
  in the order progression, ramp, ceiling sets the week (a ruling). Later weeks build
  on the target as cut, taper weeks included. Since the week brief of stage 3,
  unless the first week's brief sets its load (`first_target`), set by `brief`
  ("The week brief as built", below).
- **A week with no planned days**, the event's week when the event is on a Monday,
  aims at 0, set by the progression (a ruling). So an event early in its week leaves
  the taper's last week almost nothing: with the Polarized taper of two weeks, whole,
  and an event on a Monday or a Tuesday, the taper is in effect one week and at most
  a day (R30).
- **Fitness** after each week is projected from that week's target, spread as for the
  ramp, so each week starts from where the one before left it.
- The same inputs give an equal outline, and its own checks (11.1) find nothing in
  an outline it makes from loads of 0 or at least 1 (`B-TAPER` in 11.1, 11.2).
- **Not in the outline:** B and C events, which are stage 3's (3.2). Storing it
  (`plan_phase`, `plan_week`, 6), and where the reference load and the fitness are
  read from, the bike's series, came with step 11 (below, "The plan as built";
  R31); since step 10 of stage 3, the series of the plan's sports added up. The ceilings are given by the caller and worked out by the week builder
  (below).

**The week as built** (step 10 of stage 2). The athlete decided on 2026-12-03 how a
session's planned load, the count of key sessions, the templates and their levels,
the target, the easy riding, what stopped it, the placing, the refusals, the
ceiling and the reference weeks are worked out. Where those decisions were silent
the planner of the step ruled: a point marked "a ruling" below is the planner's,
not the athlete's. The code is `app/planner/`: `week.py` puts together `sessions.py`
(a session from a template), `schedule.py` (where the key sessions go, 10.3),
`fill.py` (where the easy rides go and how long each is) and the checks of
`app/validation/week.py` (11.1), and writes none of their rules again. The same
inputs give an equal answer.

- **Thresholds.** A week needs an FTP: without one every week is refused, before
  anything else. It needs an LTHR only when the athlete's easy rides are outdoors
  (decided by the athlete on 2026-12-03), that is, when a fill template of the
  athlete's environment is by heart rate; and also when a key template of the
  week's phase is by heart rate (a ruling). Without an LTHR, a fill template of the
  other environment by heart rate is simply not used (a ruling). Both refusals come
  first, even in a week of no planned days (a ruling). Since step 11 the rule of
  what needs an LTHR is one function, `needs_lthr` in `app/planner/week.py`, which
  the builder's refusal and what Generate misses (4.4) both read, and which does
  not depend on whether an FTP holds.
- **The counts.** The week is built for every count of key sessions the phase
  allows, from the most down to the least: the most is the lower of `per_week.max`
  and the bike's `per_sport_max`, 0 when `per_sport_max` does not name the bike;
  the least is `per_week.min`, or none in a week that plans fewer than seven days
  (9.2, 11.1). When the most is under the least, only the most is tried (a ruling).
  No file the loader accepts reaches that in stage 2: `per_sport_max` can name only
  the bike, and `per_week.max` is at most what it adds up to (9.2), so the most is
  `per_week.max`, never under `per_week.min`, and a file whose `per_sport_max` does
  not name the bike has 0 for both. Since step 6 of stage 3 `per_sport_max` may
  name the run and the swim too, so the bike's most can be under `per_week.max`
  and under the least; only the most is then tried, as above. Which count is kept
  is below. Since the week brief of stage 3, unless the week's brief sets the key
  sessions: then the one count tried is theirs ("The week brief as built",
  below).
- **The templates and their levels.** A count of k takes k of the phase's key
  templates of the bike in the file's order, going on from the template after the
  one of the week before's last key session, by day and start, and wrapping round
  to the first (decided by the athlete on 2026-12-03). With no key session of those
  templates in the week before, the file's first comes first (a ruling). Each is at
  its level of `levels` (10.1) and is made by `key_session` with every target
  resolved against the snapshot. Since the week brief of stage 3, unless the
  week's brief sets the key sessions, each at the level it asks or at its level of
  `levels`, which Generate now reads as the levels last planned ("The week brief
  as built", below).
- **Placing** the key sessions is 10.3. A count whose key sessions cannot all be
  placed has no week.
- **The easy rides: the slots.** A window of a planned day can hold an easy ride
  when it allows the bike, holds no key session, is not on the rest day, and the
  fill template of the athlete's environment fits it, or else the other's (3.4,
  10.5). A template fits when its least, rounded up to five minutes, is at most
  the lower of the window's length and the template's most, rounded down to five
  minutes; those two are the least and the most of a ride there (a ruling). Of
  such windows a day keeps as many as the day's limit leaves after its key
  sessions, those that can hold the longest ride first and the earliest start
  among equal ones (a ruling).
- **Their order.** First the long ride's slot (3.4); then, for each day that has
  neither a key session nor the long ride, the slot of that day that can hold the
  longest ride; then every slot left. Each part goes by the longest ride a slot can
  hold, then the earliest day, then the earliest start (a ruling).
- **Laying an amount out.** Easy riding is planned in steps of five minutes, in as
  few rides as hold it, taking the slots in their order (decided by the athlete on
  2026-12-03). The first, the long ride, is as long as it may be: the lower of its
  most and the amount less the other rides' leasts. The others start at their
  leasts, and what is left is handed out five minutes at a time, each to the
  shortest ride still under its most, the earlier among equal ones (a ruling), so
  the rest is split evenly. Where `W-LONG` checks the week (11.1), every easy ride
  is held to the long ride's share of the week's time on the bike, rounded down to
  five minutes, by `W-LONG`'s own comparison (a ruling); fewer rides that cannot
  keep it make way for more. An easy ride is one `work` step of its template, and
  starts when its window starts (8.5, 3.3). Since the week brief of stage 3,
  unless the week's brief sets the long ride's length: the first then lasts
  exactly that ("The week brief as built", below).
- **The long ride.** The first easy ride is the week's long ride, with the reason
  `long`, only in a week of two or more easy rides; a week's only easy ride is
  `fill` (a ruling).
- **The search for the amount.** For each count the most easy riding tried, the
  top, is the lowest of what the slots hold, the athlete's most of weekly hours
  less the key sessions' time, and the load the target leaves after the key
  sessions over the lowest load a second of the slots' templates, rounded up to
  five minutes; the lowest of the three, rounded down to five minutes and never
  below none, is the top. Then each amount from the top down, five minutes at a
  time, down to no easy riding: the first that the slots can lay out, whose load is
  at most the target, and in which the checks of 11.1 find nothing, is the count's
  week. With no easy riding, the key sessions alone, the target is not looked at, so
  the least key sessions can be planned even above the target, and the week says
  so (decided by the athlete on 2026-12-03). The target limits the easy riding here,
  and the key sessions above the least through the choice between the counts
  (below), which keeps a week within its target before any week above it.
- **Above the target.** When nothing passes on the way down, the key sessions
  alone included, the amounts are tried from the top up, five minutes at a time,
  to what the slots hold, the target not looked at, and the first that passes is
  planned, marked above its target when its load is over it (a ruling that extends
  the athlete's decision). With every easy ride of one template that is the least
  easy riding that passes. With two easy-ride templates of different load a second
  in one week, an amount below the top can be over the target: it is skipped on
  the way down and not tried again, so less easy riding that passes can exist.
  So the mark covers key sessions alone above the target and also key sessions
  that need easy riding to pass the checks, where that riding puts the load over
  the target. The tests hold an example: short intervals at level 4, the fifth,
  alone break `W-DIST` in a short week, and need an easy ride to pass.
- **What stopped it** (`limited_by`, decided by the athlete on 2026-12-03: the
  target, the weekly hours, the windows, the distribution or the ramp). It is judged
  on the next amount above the one planned that the slots can lay out, five
  minutes at a time up to what they hold, not on five minutes more, which the
  slots often cannot lay out (a ruling). With no such amount, `windows`. Otherwise
  the first that holds of that amount: `hours`, its time over the athlete's most;
  `target`, its load over the target; then what the checks find first in it, in
  the order of the table of 11.1: `W-HOURS` is `hours`, `W-DIST` `distribution`,
  `W-RAMP` `ramp`, and any other invariant, all about where sessions go,
  `windows` (a ruling). Since step 11 each value has a fixed sentence with no
  number (`LIMITED_BY` in `app/planner/week.py`), which Planning shows; the values
  are the athlete's of 2026-12-03, the wording a ruling of step 11, to review:
  - `target`: "The easy riding stops at the week's target load."
  - `hours`: "The easy riding stops at the weekly hours."
  - `windows`: "The easy riding stops at what the windows hold."
  - `distribution`: "The easy riding stops where the methodology's shares of time
    in each zone allow no more."
  - `ramp`: "The easy riding stops at the most fitness may rise in a week."
- **Choosing between the counts.** Of the counts that have a week, a week within
  its target comes before any week above it (a ruling). Among those within it, the
  one whose shares of time in the three zones are nearest the phase's targets, the
  sum of the three differences, a tie within 1e-9 going to more key sessions
  (decided by the athlete on 2026-12-03). How near a week's load is to its target
  is not looked at among them, so the week chosen can be further under its target
  than another count's week (R40). When every week is above its target, the
  lowest load, a tie within 1e-9 to fewer key sessions (a ruling): usually, but
  not by rule, the fewest key sessions.
- **The refusals.** When no count has a week, the least count tried says why (a
  ruling), in one of five fixed sentences with no number and nothing of the
  athlete's (`SENTENCES` in `app/planner/week.py`; decided by the athlete on
  2026-12-03). A week is never refused with an exception.
  - `no_ftp`: "A week cannot be planned without an FTP."
  - `no_lthr`: "Easy rides outdoors and sessions by heart rate cannot be planned
    without an LTHR."
  - `no_window_for_a_key_session`: "No window of the week is long enough for a key
    session." Its key sessions could not be placed, and no window of a planned day
    that allows the bike is as long as the shortest of them (a ruling).
  - `key_sessions_cannot_be_placed`: "The week's windows cannot hold the key
    sessions the methodology asks for and keep its rules between them." They could
    not be placed otherwise.
  - `no_week_passes`: "No week that the windows can hold passes the methodology's
    rules." They were placed and no amount of easy riding passed. `broken` names,
    each once in the order of the table of 11.1, the invariants broken by the
    attempt at the top, or by the key sessions alone when the slots cannot lay the
    top out (a ruling).

  A count of no key session is always placed, so where the least count tried is
  none, as in a week of fewer than seven planned days, only the thresholds and
  `no_week_passes` can refuse the week.
- **A week of no planned days**, the event's week when the event is on a Monday,
  is built with no session, its target being 0 (above): no key session, no easy
  riding, and the checks find nothing in an empty week. Its `limited_by` is
  `windows`. A missing threshold still refuses it (above).
- **The ceiling** (`ceilings` in `app/planner/ceiling.py`). The ceiling of a phase
  is the load of the heaviest week the week builder itself makes for the athlete
  from the weekly template, with no target and the ramp not judged (decided by the
  athlete on 2026-12-03). It is worked out for each of base, build, peak and taper,
  also for a phase the file does not have (a ruling), on a whole week of seven
  planned days with each weekday's windows of the template, no week before and a
  fitness of 0, over every start among the phase's key templates and every count
  (a ruling); a fixed Monday is used, and any Monday gives the same answer. A phase
  for which the builder makes no week, or whose week is refused for a threshold,
  has a ceiling of 0 (a ruling), which cuts every target of that phase to 0 in an
  outline given it (R39). A week `build_week` makes from the same template, with
  seven planned days and no week before, is never heavier than its phase's ceiling
  when every easy ride is of one template. With two easy-ride templates of
  different load an hour in one week, such as one indoors and one outdoors, more
  easy riding is not always more load, and a week built for a target can pass the
  ceiling by a little (a ruling, R35). The outline never sets a target above the
  ceiling's share, and a week above its target says so.
- **Why a ceiling is 0** (`why_empty` in `app/planner/ceiling.py`, R39; a ruling
  of step 11, to review). The answer is what `build_week` gives for the ceiling's
  own week of the phase, the one above: its refusal, or none when the builder
  makes a week there. A ceiling of 0 with no refusal is a week with no session, as
  when the phase asks for no key session and no easy ride fits a window of the
  template. What Generate does with it is below.
- **Who calls it.** Generate, since step 11 of stage 2 (below). The reference weeks
  are in 11.3.

Everything above is the week of the bike alone, and holds unchanged for it since
step 9 of stage 3, which widened the builder to the three sports (below).

**The week as built across sports** (step 9 of stage 3, 2026-12-07). The athlete
approved the step's plan on 2026-12-07 and decided four things with it, each marked
"decided by the athlete on 2026-12-07" below; a point marked "a ruling" is the
step's planner's, approved with the plan. The code is the same as above: `week.py`,
`schedule.py`, `fill.py`, `ceiling.py` and `plan.py` in `app/planner/`, and the two
rules of `W-CROSS` that the builder shares with the validator.

- **Scope** (a ruling). Step 9 is the pure builder. A week and a plan take the
  sports they are planned for as an input (`WeekInputs.sports`, `PlanInputs.sports`,
  10.1), the bike alone by default, and read no profile. A week of the bike alone
  is exactly what it was: the cyclist's reference weeks of 11.3 are byte for byte
  what they were, the tests of stage 2 hold unchanged, a property holds that the
  slots of a week of the bike alone are those of stage 2's rule, written out again
  as an oracle, and a comparison of the old and new builders on 4,000 drawn
  inputs of the bike alone, ceilings included, made on 2026-12-07 outside the
  repository, found them equal. Generate still planned the bike alone after step
  9: reading the profile's sports, the run's and the swim's thresholds and the
  series by sport from the tables, what is still missing by sport
  (`ready.missing`), storing and showing triathlon weeks, the sentences by sport
  on the screens, and publishing them were step 10's, built on 2026-12-07 ("The
  plan as built", below, "Since step 10 of stage 3").
- **Thresholds** (a ruling). The refusals `no_ftp` and `no_lthr` are asked only
  when the bike is planned, so a week without the bike needs no FTP. Two more come
  after them, in this order, each with a fixed sentence (`SENTENCES`):
  - `no_threshold_pace`, a week planned with runs, a template it needs against the
    threshold pace and none held: "A week with runs cannot be planned without a
    threshold pace."
  - `no_css`, a week planned with swims, a template it needs against the CSS and
    none held: "A week with swims cannot be planned without a CSS."

  The templates a week needs (`needed_templates`) are by sport: the planned
  sports' key templates; of the bike, the fill templates of the athlete's
  environment; of the run, those outdoors and on the treadmill; of the swim, those
  in the pool.
- **How many key sessions** (decided by the athlete on 2026-12-07). At most two a
  week in total, taken in turn over the sports: the Polarized file as reviewed,
  `per_week` 1 to 2 and `per_sport_max` bike 2, run 1, swim 1 (9.3). Raising the
  week's most is a later change of the file. The counts tried run from the lower
  of `per_week.max` and the planned sports' `per_sport_max` added up, a sport with
  no key template in the phase counting none, down to the least (a ruling).
- **Which templates: the key cycle** (`key_cycle`, a ruling). The planned sports'
  key templates are laid out in rounds, a template of each sport a round in the
  order bike, run, swim, each sport's in the file's order; with the Polarized file:
  short ride, short run, short swim, long ride, long run, long swim. A week takes
  its count of places going on from where the week before stopped (`_first_after`):
  for several sports, after the one end of the run of places the week before took;
  with no such end or several, after the latest key session of the week before
  by day and start. That fallback is not the rule because a week's sessions are
  placed hardest first, not in the cycle's order, so the latest by day may be the
  first of its two places and the next week would repeat a template. A sport
  already at its `per_sport_max` among those taken is passed over (`_choose`). For
  one sport the cycle is its templates in the file's order and nothing is passed
  over, as above. The ceiling tries every place of the cycle.
- **Placing key sessions** (10.3, a ruling). A key session goes in a window that
  allows its own sport. The long run's day is left free in the first pass when the
  run is planned, like the long ride's day when the bike is. `W-CROSS` is among
  the checks that judge every placement, so a key ride and a key run never share
  a day and a key run starts at least 24 hours after a key ride. A refusal over a
  window looks at each key session's own sport.
- **The split by sport** (decided by the athlete on 2026-12-07). A week's planned
  time is split between the sports by default shares of 50% bike, 30% run and 20%
  swim, rescaled over the sports planned, key sessions counted in their sport
  (`SHARES` in `app/planner/fill.py`). They are defaults in code from no published
  source (R9), until the event's typical split and the athlete's own weights of
  item 3 above are built in a later step of stage 3. How far behind its share a
  sport is, is its seconds over its share, compared as exact fractions, a tie to
  the earlier of bike, run, swim (`furthest_behind`, a ruling); that is the one
  place the split is decided. Since the week brief of stage 3, unless the week's
  brief sets the split, whose shares `furthest_behind` then reads; with none it
  reads `SHARES` rescaled exactly over the sports compared (`planned_shares`),
  which changes no comparison ("The week brief as built", below).
- **When a sport's windows are full** (decided by the athlete on 2026-12-07), the
  others keep growing towards the week's target, rather than the week being held
  to the split.
- **Where the easy sessions go** (`slots_by_sport`, a ruling). A day is a ride day
  or a run day, never both, and only a swim shares a day with either (`W-CROSS`;
  `NEVER_ON_ONE_DAY` in `app/validation/week.py`, read by the validator and the
  builder); since the brick step of stage 3 the legs of a brick are the exception
  ("Bricks as built", below). A window is taken once, and a day holds at most its most of sessions,
  key sessions and easy sessions of every sport counted (3.3). The slots are
  handed out one at a time:
  1. the long ride's slot, by the rule above;
  2. the long run's, by the same rule with the long run's day, never on the day
     after a long ride, this week's or a long ride on the Sunday before
     (`after_a_long_ride`, shared the same way), unless nothing else is left, in
     which case the validator refuses the weeks that break the rule;
  3. then, while a planned sport can take one, the sport furthest behind its share
     takes its next slot: a window no other planned sport may take before one
     another may, then one on a day that holds no session yet, then the largest.

  This is how 10.3's order is read: the long sessions on the longest windows
  honouring the preferred days, the swims in windows that allow swimming, then the
  remaining fill. The swim has no long session and is furthest behind at the
  start, so its windows are taken before the remaining rides and runs. For the
  bike alone the order is exactly the one above.
- **Where an easy session is done** (a ruling). A ride as above, the athlete's
  environment first (10.5). A run outdoors, and on the treadmill only where no
  outdoor template fits the window. A swim in the pool only. Open water is never
  planned yet: nothing says when the athlete would swim there (R51).
- **The long session** (a ruling). A sport's first easy session is its long one
  when it has at least two, for the bike and the run; a sport's only easy session
  is `fill`. There is never a long swim.
- **The amounts** (a ruling). Each sport's amounts are those `allocate` lays out
  over its own slots, with its own key sessions and long share. The states of the
  easy training are a fixed walk: from no easy session at all, the sport furthest
  behind its share, among those with a next amount, moves up to it (`_Easy`). The
  search is the one above over those states: from the top down within the target,
  then up with the target not looked at; `limited_by` is judged on the next state.
  For one sport the states are exactly the amounts above. With templates of
  different load a second, a state below the top can be over the target, as with
  two easy-ride templates. Since the week brief of stage 3, unless the week's
  brief sets a long session: its sport then starts the walk at the least amount
  that lays it out ("The week brief as built", below).
- **Sentences by sport** (a ruling). What stopped the easy training is said of the
  sport for a week of one sport, and of the easy sessions for several
  (`limited_by_sentence`): the five sentences of `LIMITED_BY` with "The easy
  running stops", "The easy swimming stops" or "The easy sessions stop" in place
  of "The easy riding stops", as in "The easy sessions stop at the week's target
  load." The reasons of a session are by sport too (`reason_sentence`, 10.1).
  `LIMITED_BY` and `REASONS` stay the bike's. Since step 10 of stage 3 the API
  says every reason through `reason_sentence` and what limited a week through
  `limited_by_sentence`, with the plan's sports read from its stored copy (16).
- **The plan** (a ruling). The ceilings, the outline's first week and `why_empty`
  are for the plan's sports. A week of several sports, like one mixing two
  easy-ride templates, may come out heavier than its phase's ceiling: its easy
  sessions are of several templates of different load a second, so more easy
  training is not always more load. No counterexample was found in about 1,900
  drawn examples, and nothing guarantees it, so the property is not claimed for
  several sports (11.2). A value of the sports that the builder refuses reaches
  the caller of `make_plan` as its `ValueError`.
- **The copy of the inputs** (`parameters`, a ruling). It writes `"sports"`, in the
  order bike, run, swim, only when they are not the bike alone, and the long run's
  day in `"preferences"` only when the run is planned, the only plan that reads it.
  So a bike plan's copy is byte for byte as before and `PARAMETERS_VERSION` stays 1,
  while two plans that differ by their sports, or with the run by the long run's
  day, are not the same plan. A property holds that a week without the run is the
  same whatever the long run's day. Step 8 had said that step 9 would add the day
  to the copy: it did, for a plan with the run alone.
- **Where the numbers come from, by sport** (R31, decided by the athlete on
  2026-12-07). A plan's fitness and reference load come from the daily series of
  the sports it is planned for, added up; for the bike alone that is the bike's
  series, the rule of 2026-12-04 (below). The pure rules are `loads_done` and
  `fitness_of` in `app/planner/reads.py`, which add the planned sports' loads and
  fitness with `math.fsum` and never read a sport not planned; a property holds
  that the fitness of loads added up is the sum of each sport's fitness, since
  every step of fitness (8.6) is linear. Since step 10 of stage 3 `store.py` reads
  the series of the planned sports from the tables through them ("The plan as
  built", below).

**The plan as built** (step 11 of stage 2). The athlete decided seventeen picks on
2026-12-04, each marked below and in the sections it belongs to as "decided by the
athlete on 2026-12-04 (step 11 of stage 2)". Where they were silent the planner of
the step ruled: a point marked "a ruling of step 11, to review" is the planner's,
not the athlete's, and 17 lists them together. The rules of what is read are pure
functions of their arguments (`app/planner/reads.py`, `app/planner/ready.py`), and
so is the plan made from them (`make_plan` in `app/planner/plan.py`) and its stored
form (`app/planner/stored.py`); none reads a table or the clock.
`app/planner/store.py` reads their inputs from the tables, stores what is made and
reads it back, and writes none of their rules again. The routes are in 16, the
screen in 4.2, the tables in 6.

- **A new plan each time** (decided by the athlete on 2026-12-04, step 11 of stage
  2). Every Generate that stores something makes a new plan from the inputs as
  they stand: the outline from the week it generates to the A event's week, or
  eight weeks of base without one, and that first week in full. Earlier plans are
  kept and never deleted, and a week belongs to the newest plan that generated it.
  Only the first week of a plan has sessions; the outline's other weeks are
  targets.
- **The week Generate makes** (`next_week`, decided by the athlete on 2026-12-04,
  step 11 of stage 2). From a Tuesday to a Sunday it is the week from the coming
  Monday, whatever is planned: a week under way is not planned. On a Monday it is
  this week when this week has no generated week yet, and otherwise the next.
  Never further ahead: on a Monday whose next week is planned too, it is still the
  next week. This is the week `GET /plan` gives as `next` (16).
- **The request names its week** (`asked_week` in `app/planner/reads.py`; a ruling
  of step 11, to review). Generate is sent the Monday of the week it means, the one
  `GET /plan` gave, and makes that week or refuses. The week a Monday names is the
  week Generate makes with that Monday left out of the weeks already planned, when
  it starts on that Monday, and otherwise none. So a request means the same week
  before it was carried out and after:
  - From a Tuesday to a Sunday only the coming Monday names a week. This week's
    Monday, a Monday gone by, one further ahead and a day that is not a Monday name
    none, and are refused with "Generate does not make that week now."
  - On a Monday, today names this week, planned or not; the next Monday names the
    next week only when this week is planned. Any other day names none.
  - So no week that has begun is made, except this week on its own Monday while
    it is not planned (decided by the athlete on 2026-12-04, step 11 of stage 2:
    a week under way is not planned). A planned week that has begun is not made
    again: that is this week named on its own Monday when it is planned, and it is
    refused with "That week has begun. It is not generated again." whatever
    `replace` says, unless nothing changed, when the stored plan answers (below).
    That it is not replaced is the athlete's pick; the refusal and the wording of
    both sentences are a ruling of step 11, to review.
- **The order of Generate** (`generate` in `app/planner/store.py`), in one
  transaction:
  1. It holds the athlete's row (`lock_athlete`), so one Generate runs at a time
     and no input of the athlete's changes under it. It takes no sync lock: a sync
     running meanwhile is not waited for, and the series is read as it is
     committed when it is read (a ruling of step 11, to review).
  2. It reads today on the athlete's calendar and the Mondays already generated,
     and works out the week the request names (`asked_week`). When it names none,
     it is refused with "Generate does not make that week now.", before anything
     is read of what is missing.
  3. For that week (`week_reading`) it reads the methodology chosen when it is
     installed, the FTP and the LTHR that hold on the week's Monday (a ruling of
     step 11, to review; 6, `threshold`; since step 10 of stage 3 the thresholds
     of the planned sports, below), the weekly template, the preferences
     and the day of the last sync that succeeded. From them it works out what is
     missing (4.4). When anything is, it is refused with the sentences of what is
     missing, in their order, joined by a space, before the week builder runs
     (decided by the athlete on 2026-12-04, step 11 of stage 2).
  4. Otherwise it reads the rest: the event in force today (3.2); each day's
     windows, with the single days stored from today on and the day of a B or C
     event closed (3.3); the limits; no levels, so every template stood at its
     first (decided by the athlete on 2026-12-04, step 11 of stage 2; 9.4, R33),
     until the week brief of stage 3, since which it reads the levels last planned
     (`levels_last_planned`, "The week brief as built", below); the reference
     load, the fitness and the week before (below). `GET /plan` reads the same
     through `what_generate_reads`, for the week Generate makes now. Since the
     week brief steps 2 to 4 are `asked_reading`, which `GET /plan/brief` asks
     too, so the two name their week and refuse alike.
  5. It makes the plan (`make_plan`): the ceilings of the phases from the weekly
     template, the first week's place in the cycle, the outline, and its first
     week built from that week's own windows, the fitness and the week before's
     sessions. A refusal of that week refuses Generate and stores nothing (below).
     Since the week brief of stage 3 a brief sent with the request is checked
     first, and one it refuses refuses Generate with its case's sentence,
     storing nothing, before the week is built ("The week brief as built",
     below).
  6. It makes the copy of the inputs (`parameters`, 6). When the newest plan of
     the week was made with the same methodology id, the same file hash and the
     same inputs (`same_inputs`), that plan is the answer and nothing is written
     (decided by the athlete on 2026-12-04, step 11 of stage 2), also when
     `replace` was sent and also on the week's own Monday (a ruling of step 11, to
     review). Since step 12 of stage 3 only when, besides, its week is not edited
     ("An edited week", below).
  7. When the week is planned and its Monday is today or earlier, it is refused
     with "That week has begun. It is not generated again.", whatever `replace`
     says. By step 2 that is only this week, named on its own Monday.
  8. Since step 11 of stage 3 (`HOLDS_LOCKED`): when the newest plan of the week
     holds a session that is locked and listed, it is refused with "That week
     holds a locked session. Unlock it before the week is generated again.",
     whatever `replace` says (decided by the athlete on 2026-12-07, step 11 of
     stage 3, until `RegenerateWeek` keeps locked sessions in step 14; 12.1). A
     locked session that was deleted does not refuse; one that was skipped does
     (a ruling of step 11 of stage 3). It comes after the refusal of a begun week
     and before that of a planned one (a ruling of step 11 of stage 3).
  9. When the week is planned and `replace` was not sent, it is refused with
     "That week is already planned. Generating it again replaces it."
  10. Otherwise the plan is stored whole (6), and nothing of an earlier plan is
      changed or deleted. `replace` sent for a week that is not planned stores the
      plan as without it.
- **Replacing a week** (decided by the athlete on 2026-12-04, step 11 of stage 2).
  Generating a week again replaces it while it has not begun, after a confirmation
  on the screen (4.2). Replacing stores a new plan for the same Monday, which the
  week then belongs to; the plan it replaces stays as it was (12.1). A planned week
  that has begun is refused, with `replace` or without (above). Since step 13 of
  stage 2, the events of the replaced plan's sessions that were published are
  deleted from Intervals.icu at the next publish, whatever their days (decided by
  the athlete on 2026-12-04, step 13 of stage 2; 14.2, R41). Those sessions'
  published columns then go back to null, and that is all that changes of them.
  Its sessions that were never published have nothing to remove. Generate itself
  sends nothing.
- **Sent twice** (a consequence of the ruling that the request names its week).
  The same request sent again means the same week. With the same inputs it answers
  the stored plan and writes nothing, on a Monday too. When an input changed
  between the two sends, such as a sync that ended or a threshold confirmed, the
  second is judged anew on the week it names: without `replace` it is refused as
  already planned; with `replace` it stores a second plan of that week, with the
  inputs as they then stand; on the week's own Monday it is refused as begun. A
  second send can also be refused for what is missing or for its week, or, once
  the Monday it names is a day gone by, as a week Generate does not make now. No
  send makes a week the request did not name.
- **A page left open.** It sends the Monday it showed. One that showed the coming
  Monday and is sent on that Monday makes that week when it is not planned yet
  (or is refused for what is missing or for its week), answers the stored plan
  when it is planned and nothing changed, and is refused as begun otherwise. One
  left open since an earlier week names a Monday gone by and is refused as a week
  Generate does not make now; Planning then asks for the plan again (4.2).
- **The same plan twice writes nothing** (decided by the athlete on 2026-12-04,
  step 11 of stage 2). Two copies of the inputs make the same plan when they are
  equal in every field but `today` and the last day of the series, which change
  no number once the others are read (`NOT_COMPARED`, a ruling of step 11, to
  review). A field one copy has and the other lacks differs. A plan stored is the
  same as the one made when its methodology id and file hash are equal too (a
  ruling of step 11, to review). So a new input of the plan has to be added to
  `parameters`, or two plans that differ by it compare equal. The sports and the
  long run's day were added in step 9 of stage 3, each written only when it is
  read ("The week as built across sports", above). The week brief of stage 3
  added the brief and the bricks asked, compared, and who filled the brief and
  why, which join `NOT_COMPARED` (a ruling approved with the plan): the same
  brief with another reason is the same plan and writes nothing ("The week brief
  as built", below).
- **Where the numbers come from** (R31, decided by the athlete on 2026-12-04, step
  11 of stage 2). Fitness and the reference load come from the bike's series in
  `daily_load` (8.9), not from that of all sports. Looked at again on 2026-12-07:
  for a plan of several sports, the series of its sports added up ("The week as
  built across sports", above), which Generate reads since step 10 of stage 3
  (below). A day the series does not hold
  yet, after its last day or any day when it has none, counts with what is planned
  on it: the planned load of the stored sessions of the generated weeks, each
  week's from the newest plan of it, and 0 where nothing is planned
  (`counted_load`). That reaches the running week's later days and the days
  fitness is carried over.
  - **The reference load** (`reference_load`) is the heaviest of the whole weeks,
    Monday to Sunday, of one step cycle of the methodology just before the week
    generated: build weeks plus recovery weeks of the base phase's `step_cycle`
    (`cycle_weeks`), four with the Polarized file, three build and one recovery.
    Each week's load is the sum of its seven days' counted loads, so a week under
    way adds what was done in its first days and what is planned in its later
    ones. With no series and nothing planned, it is 0. Since the week brief of
    stage 3 the look-back stops at the nearest build week whose load was set in
    a brief, that week included ("The week brief as built", below).
  - **The fitness** is fitness on the Sunday before the week generated. With no
    series, 0. When the series reaches that Sunday, the fitness it holds on it, 0
    when it holds no row for it. Otherwise the fitness on the series' last day,
    carried to that Sunday over the planned loads by the formula of 8.6
    (`fitness_carried`). That fitness is carried so was decided; the three cases
    are a ruling of step 11, to review.
- **The place in the cycle** (`first_position`, decided by the athlete on
  2026-12-04, step 11 of stage 2). With an event, 0: the outline counts the places
  back from it (above). Without one, the cycle goes on from the plan that
  generated the week before: the place after that week's, modulo the cycle's
  length, when that plan had no event, so the recovery weeks still come; when it
  had an event, or no week before was generated, the first build week. The week
  before is the newest plan's of the Monday seven days earlier; its sessions are
  the week builder's `before` (10.1). The copy of the inputs names the plan it
  comes from and its place, not its sessions: a stored plan never changed (R42).
  Since step 11 of stage 3 its sessions are read as they stand now, those that
  stand alone, edited or not (`week_before`), and the copy still names the plan
  alone, so an edit of the week before reaches a plan's copy only through the
  fitness and the reference load (R61).
- **A sync too old** (decided by the athlete on 2026-12-04, step 11 of stage 2).
  Generate is refused when the last sync that succeeded, as a day on the athlete's
  calendar, is before yesterday, or when none has. Yesterday and today are fresh.
- **Refusals** (R15; decided by the athlete on 2026-12-04, step 11 of stage 2). A
  refusal is one fixed sentence with no number and nothing of the athlete's, and
  stores nothing. A refused week is its sentence (above, "The refusals"), followed,
  when it names any, by " In the way: " and the check of each invariant in the way
  as table 11.1 writes it, in that order, joined by "; ", and a full stop
  (`refusal_text`).
- **A ceiling of 0** (R39; decided by the athlete on 2026-12-04, step 11 of stage
  2). When the week generated cannot be built, its own refusal says why. A phase of
  the outline whose ceiling is 0 does not refuse Generate: it is stored and marked
  with why no week can be built there, the sentence of `why_empty`'s refusal
  (above) as `refusal_text` writes it. A phase whose ceiling is 0 with no refusal
  is marked `nothing_fits`, "No session of this phase fits the windows of the
  weekly template." (a ruling of step 11, to review). The generated week's own
  phase is marked too when its ceiling is 0 and its week was built all the same,
  as when single days give it more windows than the template.
- **Above its target** (R36; decided by the athlete on 2026-12-04, step 11 of stage
  2). A week above its target is stored and shown marked, not refused.
- **An FTP confirmed later** leaves the stored week's targets as they were (12.1).
- **An edited week** (step 11 of stage 3, 2026-12-07; 12.1, "Commands as built").
  Whatever sums, checks, projects or carries a generated week forward reads only
  the sessions that stand (that a skipped session is left out of the week's sums
  and of what next week's Generate reads was decided by the athlete on 2026-12-07,
  step 11 of stage 3; the rest is a ruling of step 11 of stage 3):
  the week before that Generate and an edit check against (`week_before`), the
  planned loads that count on a day the series does not hold (`planned_loads`,
  above, so the reference load and the fitness too), and what a week adds up to on
  `GET /plan/weeks` and the Calendar (`GeneratedWeek.standing`). The listed
  sessions, a skipped one among them, are what the routes list
  (`GeneratedWeek.rows`). A week that was edited says no brick left out: once a
  session was changed by hand, skipped or deleted, the week is the athlete's (a
  ruling approved with the plan of step 11 of stage 3). A week is edited when any
  of its sessions, deleted ones included, has the origin `manual` or a status
  other than `planned` (`GeneratedWeek.edited`); a session only locked or unlocked
  does not make it edited (a ruling of step 11 of stage 3). Generate again
  replaces an edited week like any other unless it holds a locked session (step 8
  above); a skipped or deleted session is not locked, so its edit goes with the
  plan it was made in (R60). Since step 12 of stage 3 (decided by the athlete on
  2026-12-08, step 12 of stage 3) a Generate whose inputs are those of the stored
  plan answers that plan and writes nothing only when its week is not edited
  (step 6 above). A week that was edited is made anew even from the same inputs,
  after the same refusals as a plan that differs, in their order: `ALREADY_BEGUN`,
  `HOLDS_LOCKED`, `ALREADY_PLANNED` (steps 7 to 9 above). So a week removed by
  hand ("Remove this week", 4.2) and generated again with nothing else changed
  comes back, and an edited week that holds a locked session is refused where,
  before step 12, it answered its stored plan (R82). A lock alone is no edit, so a
  week only locked, or locked and then unlocked, still answers its stored plan.
  The same request sent twice still stores one plan: the first stores a plan
  whose week is not edited, and the second answers it. Before step 12 a Generate
  of the same inputs answered the stored plan edited or not, so a week whose
  every session was deleted came back empty: found while the step was built.
- **What it costs.** One Generate for the reference cyclist of 11.3 took about
  0.085 s against the test database, measured once by the builder of the step on
  made-up data. **Verify** on the deployed service.

**Since step 10 of stage 3** (2026-12-07): Generate plans the sports of the
athlete's profile, stores their weeks and the routes answer them (16; the screens
in 4.1, 4.2 and 4.4). The athlete approved the step's plan on 2026-12-07 with five
picks, marked "decided by the athlete on 2026-12-07"; a point marked "a ruling" is
the step's planner's, approved with the plan. The code is the same as above.

- **Which sports** (decided by the athlete on 2026-12-07). `week_reading` passes
  the profile's sports (`sports_of`, 3.1) as `PlanInputs.sports`, whatever the
  event: the base and an event of cycling alike. Events of triathlon come in step
  15 (17). The base names those sports (3.2).
- **The thresholds** (a ruling). The snapshot holds the FTP and the LTHR, as
  before, and a threshold pace only for a plan with the run, a CSS only for a
  plan with the swim, each read as it holds on the week's Monday. No run or swim
  heart rate is read. So a bike plan's snapshot and its copy of the inputs are
  byte for byte as before, and `PARAMETERS_VERSION` stays 1.
- **What is missing** (`ready.missing`, 4.4) takes the plan's sports. A sport
  practiced that no window of the weekly template allows is missing (decided by
  the athlete on 2026-12-07): `no_window` for the bike as before, `no_run_window`
  and `no_swim_window` for the others. `no_ftp` and `no_lthr` are asked only when
  the bike is planned; `no_threshold_pace` and `no_css` when their sport is
  planned, a methodology is chosen and a template a week needs is against that
  threshold, the week builder's own rule and sentence (rulings). The order is
  `stale_sync`, `no_ftp`, `no_lthr`, `no_threshold_pace`, `no_css`, `no_window`,
  `no_run_window`, `no_swim_window`, `no_methodology`.
- **The load done** (decided by the athlete on 2026-12-07). The runs' and the
  swims' load is read as stored in `daily_load`, which since step 3 of stage 3
  holds a load of ours where it can be worked out (8.5, 8.9): nothing waits for it.
- **The series** (R31, a ruling). The load done and the fitness are those of the
  planned sports' series added up, through `loads_done` and `fitness_of`
  (`loads_by_sport`, `fitness_by_sport` in `store.py`, which read only the sports
  asked for). The series' last day is the last day of the series of all sports
  (`series_last_day`): every sport with an activity has a series over the same
  days (8.9), and a planned sport with no series adds 0. So an athlete with
  activities of other sports and none of the bike, planning the bike, now has a
  series' last day, where before there was none. The copy of the inputs keeps it
  under the same key as before.
- **Stored.** Migration 0019 lets `planned_session` hold a run and a swim in their
  environments (6). A stored plan is never changed or deleted, as before (until
  step 11 of stage 3, whose commands change the sessions of the newest plan of a
  week in place: 12.1, "Commands as built").
- **Said by sport** (a ruling). A session's reason is said of its sport
  (`reason_sentence`) and what limited a week of the plan's sports
  (`limited_by_sentence`), read from the stored copy by `sports_planned`
  (`stored.py`), which takes a copy that names no sports as the bike alone.
- **What was made from** (a ruling). `thresholds_changed` (12.1, 16) compares every
  threshold the plan is made with, by its sports: the FTP and the LTHR for the
  bike, the threshold pace for the run, the CSS for the swim. A run heart rate
  confirmed changes nothing there.
- **Published** as built in step 6 of stage 3: a run's event has `type` `Run`, a
  swim's `Swim`, and `indoor` on the treadmill (14.2). That stays to verify until
  the athlete walks the run and swim rows of 14.5 after the step is deployed.

**Bricks as built** (the brick step of stage 3, 2026-12-07). The athlete approved
the step's plan as written on 2026-12-07 ("Approve as written") with five picks,
marked "decided by the athlete on 2026-12-07"; a point marked "a ruling approved
with the plan" was approved with it, and one marked "a ruling" was made while
building, told to the athlete as it was made and not objected to, and stays a
ruling. The kinds and the main leg are `app/athlete/bricks.py`'s; where a brick
goes and its legs are `app/planner/bricks.py`'s (`asked`, `brick_slots`, `legs`,
`left_out`, `LEFT_OUT`); the builder's other parts (`fill.py`, `schedule.py`,
`week.py`) take them in, and the validator judges the result (`S-BRICK` and three
exceptions, 11.1).

- **The kinds** (decided by the athlete on 2026-12-07). Four, in race order: bike
  then run, swim then bike, swim then run, swim then bike then run (`BRICKS`). The
  athlete picks a kind for a weekday on Settings, at most one a day, for every
  week, never on the rest day (3.4).
- **Which bricks a week looks at** (`asked`). A brick whose weekday is one of the
  week's planned days, is not the rest day, and whose kind's sports are all among
  the week's sports. Any other is not looked at: a brick of a sport not practiced
  is kept in the preferences and not planned (a ruling). Since the week brief of
  stage 3 the bricks `asked` looks at are those the week is asked to hold: its
  brief's when it sets them, else the brick days every second week ("The week
  brief as built", below).
- **The legs** (decided by the athlete on 2026-12-07). One leg is the main one, the
  bike when the brick has one, else the run (`main_leg`). It is sized like any easy
  session of its sport, and is the week's long ride or long run when the brick is
  on that day. Every other leg lasts the least its sport's first easy template
  allows, rounded up to five minutes (30 minutes for a run and for a swim in the
  Polarized file): a run outdoors before the treadmill, a swim in the pool. No new
  number. A leg that is not the main one is never the long session (a ruling
  approved with the plan).
- **Where a brick goes** (`brick_slots`). In the window of its day that allows
  every sport of its kind and where the main leg may last the most once the other
  legs are taken out of the window's length, by the rule of any easy session's
  slot (`_fit`), the earliest start among equals; with no such window, or no easy
  template for a leg that is not the main one, the brick has no window. The legs
  are back to back in race order from the window's start, each starting when the
  one before it ends, with no transition time planned, each an ordinary session of
  its sport with its own load, zones and workout text (rulings approved with the
  plan). The main leg is a slot that starts after the legs before it
  (`Slot.after`) and carries its place (`Slot.brick`); the legs after it start
  when it ends, which its length in the week decides (`legs`).
- **The key sessions** (a ruling). The weekdays of the bricks that have a window
  are wishes to the placement of the key sessions, kept before the long days give
  way: four passes (`_passes`, 10.3). A brick whose day took a key session is left
  out of that count's week; the others are held.
- **A brick's day holds the brick alone** (decided by the athlete on 2026-12-07):
  one session against the daily limit (`S-DAYMAX`), no key session, no other
  session. A held brick's day is closed: none of its windows is a candidate of any
  sport but the brick's main slot, of the main leg's sport alone
  (`slots_by_sport`). The legs that are not the main one count as time of their
  sport in the split (`furthest_behind`), and are not sessions of their day.
- **The main leg's slot** (rulings). On the long ride's day (or the long run's) the
  brick's main leg is the long ride's slot (or the long run's), by the rule of the
  long sessions, which runs over the candidates as they are. With no long ride's
  day, or none that fits, the main leg can be the week's long ride (or long run),
  being the largest slot. Otherwise, after the long ride's and the long run's
  slots, each held brick's main slot not taken yet is taken by its sport, bricks
  in day order: it is the sport's next easy slot after the long one. It always has
  a length when the sport has easy time: `allocate` tries from the count of slots
  that reaches the last brick's main slot (`at_least`), so such a week holds at
  least the long session and the brick's main leg of that sport.
- **The amounts** (a ruling). The legs that are not the main one stand outside the
  states of the easy training, like the key sessions but not key: their time and
  load count wherever the key sessions' do, in the week's hours, the target, the
  top of the search and `allocate`'s other sessions and seconds. A held brick is
  whole in every week built, even above the target, as the key sessions are: no
  rule of the builder says so, but a state that gives the main leg no length
  leaves the brick with a leg missing, which `S-BRICK` refuses (11.1).
- **A brick left out** (decided by the athlete on 2026-12-07): a brick that cannot
  be held is left out and the week says so; Generate never refuses because of it.
  As built (`weeks_by_count`, a ruling): a brick with no window is left out at
  once; when no count of key sessions has a week, the earliest brick left is left
  out and every count is worked again, until a count has a week or no brick is
  left, the last try being exactly the week without bricks, so the earliest day's
  brick gives way first. A week with more key sessions within its target is still
  chosen before one that holds the brick above its target (`_chosen` is
  unchanged), so a brick can be left out because a key session took its day in the
  week chosen. Which bricks a built week left out is worked out when read, and
  stored nowhere (`left_out`: the bricks asked whose day holds no leg, a ruling
  approved with the plan), with one fixed sentence, `LEFT_OUT`: "This brick was
  left out: no window of its day allows all its sports with room for them, a key
  session took the day, or the week had no room for it."
- **With no brick asked** every week is byte for byte what it was. The cyclist's
  and the triathlete's reference weeks of 11.3 are unchanged, and 3,000 drawn
  weeks (1,500 of `week_inputs`, 1,500 of `sports_week_inputs`) were answered by
  `build_week` and by `ceiling.heaviest` identically before and after the step,
  compared line by line with `main` at `a247397`.
- **Stored** (rulings). Generate writes each leg's place with its row
  (`planned_session.brick_leg`, migration 0022, 6), so the week before's legs reach
  the next week's checks as legs. The copy of the inputs (`parameters`) writes
  `"bricks"` in `"preferences"`, a list of `[weekday, kind]` pairs in weekday order,
  of the athlete's bricks whose kind's sports are all planned, only when there is
  one; `bricks_planned` reads them back. So a bike plan's copy is byte for byte as
  before and `PARAMETERS_VERSION` stays 1, and two plans that differ by a brick they
  read are not the same plan. The routes answer each leg's brick and each week's
  bricks left out (16).
- **Published** as any session: one event a leg (a ruling approved with the plan,
  14.2). The publisher is unchanged, and a ride's event is byte for byte what it
  was.

**The week brief as built** (the week brief of stage 3, 2026-12-08). The athlete
decided on 2026-12-08 that a week has a brief; that a brief may decide the week's
load inside the engine's range, the split between the sports, a brick or not and
which kind, which sport on which day, which key sessions and their level, and how
long the long sessions are; that the engine keeps every watt, pace and heart-rate
target, each session's steps and every rule check; that the methodology fills
what a brief leaves out; and that the athlete changes it on Planning (4.2) and an
AI coach fills it in a later step. The athlete approved the step's plan as
written that day ("Approve as written") with four picks, each marked "decided by
the athlete on 2026-12-08" below. A point marked "a ruling approved with the
plan" was approved with it; one marked "a ruling of the week brief step" was made
while building and stays a ruling. The brief is `app/planner/brief.py`, pure; the
outline, the builder, the plan and its stored copy read it as below, and the
validator judges the result as any week (11.1, whose invariants did not change).

- **The brief** (`WeekBrief`). Every field is optional, and one left out (none) is
  filled as the engine fills it:
  - `load`, the load the week aims at, a finite number from 0;
  - `split`, each sport's share of the week in whole percents, from 0 to 100,
    naming one sport or more;
  - `bricks`, the bricks of the week, weekday and kind, a weekday at most once, in
    weekday order, the empty list being no brick this week;
  - `days`, for a weekday, the sports wanted on it, one or more, each once, in the
    order bike, run, swim; a weekday it does not name is as its windows allow;
  - `keys`, the week's key sessions, each a template's id and the index of its
    level or none for the level the engine would give it (`KeyChoice`), the same
    template allowed twice, the empty list being none;
  - `long`, the seconds of the long session, by sport, each a whole number above
    0.

  The constructors refuse with a `ValueError` any other value, a wrong container
  included (a ruling of the week brief step). A brief whose every field is none
  is empty (`WeekBrief.empty`) and counts as no brief everywhere.
- **The limits** (`BriefLimits`, made by `limits_of`): the most load the week may
  carry (`load_most`, none for no bound), the plan's sports, each planned day of
  the week with the planned sports one of its windows allows (a window that names
  no sport allows every one), the preferences, the merged view of the week's
  phase and its number of planned days. They refuse sports out of order and
  planned days outside 0 to 7 (a ruling of the week brief step). For a plan they
  are worked out from the merged phase of the outline's first week and its
  `first_week(...).most` (a ruling of the week brief step).
- **The check** (`check`) answers the first case that applies, in this order, or
  none; a field left out is not checked, within a field each rule is checked on
  every item before the next rule, and it never raises on what the constructors
  accepted. Each case has one fixed sentence with no number, nothing of the
  athlete's and no full stop (`SENTENCES`):
  1. `load_above_most`: "The load asked is more than this week may carry", a load
     above `load_most` by more than 1e-9;
  2. `split_not_the_sports`: "The split names every sport of this week's plan,
     and no other";
  3. `split_not_in_steps`: "A sport's share is not on the split's steps", a share
     not a multiple of 5 (`STEP_PERCENT`);
  4. `split_share_too_small`: "A sport's share is below the least a sport keeps",
     a share under 10 (`LEAST_PERCENT`);
  5. `split_not_whole`: "The shares of the split do not add up to the whole
     week";
  6. `brick_not_on_a_brick_day`: "A brick goes only on a brick day of this week",
     a weekday that is not a brick day of the preferences or not a planned day;
     the weekday alone is matched, so another kind than the preferences' may be
     asked on a brick day, and the rules after it judge the kind (a ruling of the
     week brief step);
  7. `brick_sport_not_planned`: "A brick has a sport that is not in this week's
     plan";
  8. `brick_on_rest_day`: "A brick cannot be on the rest day";
  9. `brick_on_long_ride_day`: "A brick on the long ride's day must have a ride in
     it";
  10. `brick_on_long_run_day`: "A brick on the long run's day must be a swim and
      then a run" (the last three are the preferences' own sentences, 3.4, held
      against the kind the brief asks);
  11. `day_not_planned`: "A day of the brief is not a planned day of this week";
  12. `day_sport_not_planned`: "A day names a sport that is not in this week's
      plan";
  13. `day_sport_not_allowed`: "A day names a sport its windows do not allow";
  14. `no_such_key_session`: "This week's methodology has no such key session",
      an id that is not a key template of the week's phase;
  15. `key_sport_not_planned`: "A key session is of a sport that is not in this
      week's plan";
  16. `too_many_key_sessions`: "The key sessions asked are more than this week's
      methodology allows", more than `per_week.max`;
  17. `too_few_key_sessions`: "The key sessions asked are fewer than this week's
      methodology asks", fewer than `keys_least`;
  18. `too_many_of_a_sport`: "The key sessions asked of one sport are more than
      this week's methodology allows", over the sport's `per_sport_max`;
  19. `key_has_no_levels`: "That key session has no levels", a level asked of a
      template without levels;
  20. `no_such_level`: "That key session has no such level";
  21. `no_long_session`: "That sport has no long session this week", a sport not
      planned, not the bike or the run, or with no easy template in the phase,
      every easy template of the sport counted, with no filter by thresholds (a
      ruling of the week brief step);
  22. `long_not_a_length`: "A long session's length is in steps, within what an
      easy session may last", not a multiple of five minutes or outside
      `long_bounds`.

  Whether a long session fits its window, and whether the key sessions asked can
  be placed and keep the rules between them, is the week builder's to say.
- **What says what a brief may ask** (`brief.py`), for whoever fills one:
  `kinds_allowed` (the kinds of brick, in race order, the brick rules of `check`
  pass on a day), `keys_least` (the phase's `per_week.min` in a week of seven
  planned days, else 0, as `W-KEYS` holds, 11.1), `long_bounds` (the least of the
  sport's easy templates' leasts rounded up to five minutes and the most of their
  mosts rounded down to five minutes, none when the sport has no long session),
  `long_lengths` (every length from the one to the other, five minutes apart),
  `long_planned` (below) and `on_the_steps` (the split in whole percents that
  `check` passes and is nearest to given shares: every sport starts at 10 and the
  rest of the hundred goes five at a time to the sport furthest behind its share,
  exactly, a tie to the first in the order bike, run, swim; one sport alone holds
  100; the form starts from it, a ruling approved with the plan). What the week
  builder reads of a brief: `shares` (a split as exact fractions), `allowed` and
  `narrowed` (below); and `bricks_by_default`, what the plan fills a week's bricks
  with (below). `fill.planned_shares` gives `SHARES` rescaled exactly over a set
  of sports, cached and read-only (a ruling of the week brief step), which
  `furthest_behind` and `GET /plan/brief` read, so the two cannot differ.
- **The split's steps** (a ruling approved with the plan). Whole percents in steps
  of 5, each planned sport at least 10, every sport of the plan named and no
  other sport: no sport is left out entirely (a ruling approved with the plan).
  Defaults from no published source (R9, R65).
- **The load and the outline** (`OutlineInputs.first_target`, `first_week`). A
  load set in a brief is the first week's target, `set_by` `brief`, and the weeks
  after follow from it as from any first week's target. `first_week` answers what
  the methodology fills in that week, its kind, planned days, target and what set
  it, as `build_outline` gives it with no load asked, and the most a brief may
  ask (decided by the athlete on 2026-12-08): in a build week the lowest of what
  the ramp and the ceiling allow, none when its phase has neither; in a recovery
  or a taper week its own target, so a brief can only make it lighter; 0.0 in a
  week of no planned days. It refuses nothing (a ruling of the week brief step).
  `build_outline` refuses with a `ValueError` a `first_target` above that most by
  more than 1e-9, since its caller checks the brief first; a first week of no
  planned days aims at 0.0 whatever is asked, still set by `brief` (a ruling of
  the week brief step). With no load asked every outline is as before, which a
  property holds.
- **The reference load's look-back** (decided by the athlete on 2026-12-08: a
  load set in a brief carries the progression on). `reference_load` takes the
  Mondays of the weeks looked back on that were set in a brief, and looks back
  from the nearest, stopping with the first of them, that week included.
  `store.py` reads them from the newest plan of each week looked back on, and
  only a build week set in a brief stops it (`_set_in_a_brief`; a ruling approved
  with the plan: a recovery or taper week is no level to go on from).
- **How the week builder reads each field** (`WeekInputs.brief`, `app/planner/
  week.py`), each only when it is set, each in one place:
  - `days`: the windows the week is built and judged with are those the brief's
    days leave (`_windows_of`, by `narrowed`), wherever windows are read: the
    checks, the key sessions' places, the slots, the bricks' windows and the
    refusals. On a named weekday a window keeps the planned sports it allows that
    are wanted, is dropped when none is, and is kept as it is when all are or
    when it allowed no planned sport (a ruling of the week brief step); no window
    allows more than before. The sports by day narrow only the windows Generate
    builds with; an edit by hand is judged against the real windows (a ruling
    approved with the plan, 12.1).
  - `bricks`: the bricks asked are the brief's in place of the preferences'
    (`_bricks_wished`), through `asked` as before; the empty list asks for none.
  - `split`: its shares are those `furthest_behind` reads, in the slots
    (`slots_by_sport`) and in the walk of the easy training (`_Easy`).
  - `keys`: one count, of exactly the key sessions asked, each at the level asked
    or at its own (`level_of`), in place of the counts and the key cycle
    (`_asked_keys`); the empty list is a week with no key session. Too many or
    too few are not refused by the builder: `W-KEYS` finds them and the week is
    refused with `no_week_passes` (a ruling of the week brief step; the check
    refuses them first).
  - `long`: the sport's first easy slot lasts exactly the seconds asked in every
    amount (`allocate`'s `first`), whatever the session is called, and the sport
    never stands at no easy time: the walk's first state holds its least amount
    with that first slot (`_Easy.start`). When the sport has no slot or no amount
    lays it out, the count has no week (`CountWeek.long_fits`).
  - `load` is not read by the builder: the outline's target carries it.

  The constructor of `WeekInputs` refuses with a `ValueError` what no checked
  brief can ask, so the builder still never raises on what its constructors
  accept (a ruling of the week brief step): a split that does not name exactly
  the week's sports or gives one a share of 0; a key session that is not a key
  template of the week's phase, is of a sport not planned or asks a level its
  template does not have; a long session of a sport not planned, not the bike or
  the run, or with no easy template in the phase, or not a multiple of five
  minutes.
- **A new refusal** (`SENTENCES` in `week.py`): `long_session_does_not_fit`, "The
  long session asked does not fit this week.", said of the least count tried
  when its key sessions were placed and the long session asked could not be laid
  out. It comes after `no_window_for_a_key_session` and
  `key_sessions_cannot_be_placed` and before `no_week_passes`. Like every
  sentence there it ends with a full stop, which the API drops (a ruling of the
  week brief step).
- **The long session as built** (a ruling approved with the plan). A sport's only
  easy session is not called its long one, even at the length asked: a brief's
  `long` sets the first slot's length, and the builder calls that session `long`
  only when the sport has two easy sessions or more, as before. So what the
  methodology fills is read by `long_planned`: of the sport's easy sessions, those
  that are not key and not a leg of a brick other than its main one (a day whose
  legs make no kind has no leg taken for a slot), the one whose reason is `long`
  when there are two or more, the one itself when there is one, none otherwise,
  and none for the swim (a ruling of the week brief step, R65).
- **A week with no brief or an empty one** is built byte for byte as before:
  compared with `main` at `636223d` on 3,000 drawn weeks of `build_week` and
  `ceiling.heaviest`, and held by properties (11.2).
- **The plan** (`make_plan`, `app/planner/plan.py`). Worked out once
  (`_held`): the ceilings, as before with no brief and every brick day held (a
  ruling approved with the plan), the first position, the outline with no load
  asked, `first_week` and the limits. With a brief that is not empty, `check`
  against those limits comes before anything is built, and the first case found
  is the answer (`BriefRefusal`, its case's sentence), nothing else made; a load
  it sets builds the outline again with `first_target`. Then the first week is
  built with `week_brief`. `PlanInputs` gains `brief`, `brief_by` (`athlete`, the
  only one until the coach's step) and `brief_why`, which change no number;
  `MadePlan` gains `bricks_asked`, the bricks the week was asked to hold whose
  kind's sports are all planned, in weekday order (a ruling of the week brief
  step).
- **The bricks with no brief** (`week_brief`, decided by the athlete on
  2026-12-08). The brief a week is built with keeps the brief's bricks when it
  sets them, and otherwise takes `bricks_by_default`: the preferences' bricks
  when the generated week just before stands with no leg of a brick, none when
  it holds one, and none in a week with no generated week before it. So with
  bricks held, a week holds them every second week; a week before whose bricks
  were all left out does not count as one that held them. An empty brief is no
  brief, and with no brief and no brick day the answer is none, so such a week
  is built exactly as before. The reference weeks call it too (11.3). A brick
  day is now a day a brick may go on (3.4).
- **What a brief of the week may hold** (`brief_reading`), pure like `make_plan`
  and worked out the same way, the brief not looked at: the ceilings, the first
  position, the outline, `first_week`, the limits, the bricks the week holds with
  no brief (those of `week_brief(None, ...)` whose kind's sports are all planned)
  and the week built with no brief, or its refusal. `GET /plan/brief` answers from
  it and writes nothing (a ruling approved with the plan, 16).
- **The levels last planned** (`levels_last_planned` in `store.py`, decided by the
  athlete on 2026-12-08: a key session's level, when the brief does not set it,
  is the level that template was last planned at, else its first). Read among the
  key sessions that stand of the generated weeks before the week, each week as
  its newest plan holds it, edits included, the latest by day and then by start;
  a template whose latest level is 0 or none is left out (a ruling of the week
  brief step), so an athlete who never set a level reads none and every copy
  stored before compares as it did. Two queries. Generate passes it as
  `PlanInputs.levels`, and the copy of the inputs holds it as before. Nothing
  raises a level by itself (R33).
- **Stored** (`parameters`, `stored.py`; rulings approved with the plan). The copy
  writes `brief` (only the fields it sets: `load`; `split` sport to percent in the
  order bike, run, swim; `bricks` as `[weekday, kind]` pairs; `days` weekday to
  sports in weekday order; `keys` as `{"template", "level"}`; `long` sport to
  seconds), and with it `brief_by` and `brief_why`, only for a brief that is not
  empty; and `bricks_asked`, compared, only when the preferences hold a brick the
  plan reads or one was asked, so "left out" means asked and not held. A copy
  without it reads `bricks_planned`, since a plan stored before asked every brick
  it read (`bricks_asked`). `brief_planned` and `brief_filled` read the brief and
  who filled it back, and every reader refuses a shape it does not write. A plan
  with no brief and no brick day keeps its copy byte for byte, and
  `PARAMETERS_VERSION` stays 1. A plan stored before the step for an athlete with
  a brick day has no `bricks_asked`, so its week compares different once (R64).
  A week set in a brief is stored with `set_by` `brief` (migration 0024, 6).
- **Generate** takes the brief and its reason (`generate`, `week_reading`) and
  refuses, having stored nothing, in this order: `NOT_THE_WEEK`; what is missing;
  `BriefRefused`, the first case of the brief's check and its sentence; a refused
  week; then, as before, the stored plan answering when its inputs are the same
  (since step 12 of stage 3, and its week is not edited, "An edited week" above),
  `ALREADY_BEGUN`, `HOLDS_LOCKED` and `ALREADY_PLANNED`. The first two are
  `asked_reading`, shared with `GET /plan/brief`. There is no dry run: Generate
  again replaces the week until it begins (a ruling approved with the plan). A
  week that has begun or holds a locked session is not made again from a changed
  brief (R57, R63).
- **The routes** (16): `POST /plan/generate` takes `brief`, `GET /plan/brief`
  says what a brief may hold and what the methodology fills, and a generated week
  answers `set_by` and the brief it was made with.

**Built in step 6 of stage 3** (2026-12-06): the plan in memory holds a run and a
swim. Each point is a ruling of step 6 of stage 3, approved by the athlete with
the step's plan on 2026-12-06, unless it says otherwise.

- **The model** (`app/planner/model.py`). A session is a ride, a run or a swim,
  and its constructor refuses one whose environment is not its sport's or one of
  whose steps, inside a repeat too, is against an anchor not its sport's
  (`ENVIRONMENTS`, `ANCHORS`, 9.2). A step's target is its `range`, as the file
  names it: fractions with 0 < low ≤ high against `ftp`, `lthr` and
  `threshold_pace`, and against `css` an offset with low ≤ high, either end
  possibly 0 or below. A step has a `power_equivalent` only at `lthr`, and may have
  `metres`, a whole number from 1, only against `css`; every step has its
  `seconds`. The snapshot holds four thresholds, each above zero or none: `ftp` in
  watts, `lthr` in beats per minute, `threshold_pace` in seconds per kilometre and
  `css` in seconds per 100 m. That the field was renamed from `fraction` to
  `range`, its stored key staying `fraction` (6), is a ruling of step 6 of stage 3
  made after the approval.
- **How long a step by distance lasts**: metres / 100 × (CSS + the middle of its
  offsets), to the nearest whole second, a half going up (`seconds_by_distance` in
  `app/planner/targets.py`, the one place a distance becomes time; the validator
  calls it, 11.1). So a swim's length follows the CSS. A planned step keeps its
  `metres` beside its `seconds`.
- **Making a session** (`key_session` and `fill_session` in
  `app/planner/sessions.py`): a ride, a run or a swim alike, its planned load by
  its sport (8.5). `can_resolve` is true exactly when every target's anchor has its
  threshold in the snapshot, every target against `css` has a pace above zero at
  the middle of its range, and every step by distance lasts at least one second;
  both functions raise exactly when it is false (a ruling of step 6 of stage 3
  made after the approval).
- **What does not change.** The week builder plans the bike alone, from the bike's
  templates, and reads no sport practiced until step 9 of stage 3 (since then it
  plans the sports it is given, and still reads no profile: "The week as built
  across sports", above). Generate's
  snapshot held the FTP and the LTHR alone until step 10 of stage 3, which reads
  the stored run and swim thresholds into it and stores runs and swims
  (`planned_session`, 6; "Since step 10 of stage 3", above). The reference weeks of 11.3 are byte for byte what they
  were.

### 10.3 Scheduling

Placing sessions in windows is a constraint problem solved by ordered search with
backtracking:

1. Place key sessions first, hardest first, on days whose windows fit them and whose
   neighbors satisfy the spacing rules.
2. Place long sessions on the longest windows, honoring the preferred days.
3. Place swims in windows that allow swimming.
4. Place remaining fill sessions, spreading load across the week.

Each session gets a start time at the beginning of its window.

The availability bounds the search as decided on 2026-12-02 (3.3, 3.4): a window
holds one session, but for the legs of one brick, which share their window back to
back (since the brick step of stage 3, as the athlete decided on 2026-12-07); the sessions of a day are at most the lowest of the athlete's
limit, the methodology's and the default of 10.4; and the preferred rest day is a
wish, kept when the week allows, not a constraint the search must meet.

If no arrangement satisfies every constraint, the planner relaxes in a fixed order and
reports what it did: shorten fill sessions, drop fill sessions, lower the key-session
count to the methodology's minimum. If it is still infeasible it stops and explains
which inputs conflict. It never drops a constraint silently.

**The scheduling as built** (step 10 of stage 2, decided by the athlete on 2026-12-03
where it says so; `place_keys` in `app/planner/schedule.py` and the easy rides of
10.2). Items 1, 2 and 4 are built for the bike; item 3, swims, is stage 3's.
Step 8 of stage 3 built none of the four for a run or a swim: placing swims in
windows that allow swimming, and runs, is the triathlon week builder's, step 9,
which built them for any set of the three sports (10.2, "The week as built across
sports"): key sessions of every planned sport by the search below, the long run's
day left free in the first pass with the long ride's, then the long ride's and the
long run's slots, then the slots of the sport furthest behind its share, where a
window only the swim may take goes first, which is how item 3 is read.
What step 8 built is the judge's side: `W-CROSS` checks the rules about runs of
10.4 (below, 11.1), and a test holds that `S-WINDOW` reports a swim in a window
that names only the bike (`sport_not_allowed`), so the search will give up such a
place as it does one for a ride.

- **Key sessions** are placed hardest first, each in the earliest window that keeps
  the rules, days from Monday and a day's windows by start; when one finds no
  place, the one before it tries its next (decided by the athlete). The hardest is
  the one of the highest planned load, and among equal ones the order their
  templates were taken in holds (a ruling). A session goes in a
  window of a planned day that allows its sport, starting when the window starts and
  ending at or before its end, one session a window.
- **The passes** keep the wishes (3.4, decided by the athlete): first without the
  rest day and the long ride's day, then without the rest day, then any planned day.
  The first pass that places every key session is kept. Since step 9 of stage 3
  the first pass leaves the long ride's day free only when the bike is planned,
  and the long run's day too when the run is (a ruling).
- **The judge is the validator.** After each session is put down, the sessions
  placed so far are checked as a week, the week before included, by the checks of
  11.1, and the placement stands when none of `W-SPACING`, `W-HARDROW`, `W-CROSS`,
  `S-WINDOW` and `S-DAYMAX` is broken. The search writes no rule of its own. Each
  of those only grows as sessions are added, so a branch is given up at its first
  break.
- **What the search does to save time**, changing no answer: sessions alike in
  everything but day and start are never tried in both orders; and before a pass
  searches, a count settles a request whose windows start too close together: with
  `min_hours_between_key_sessions` of H hours, n key sessions need (n − 1) × H hours
  from the earliest start of a window that could hold one of them to the latest,
  and with less the pass has no answer.
- **Long and other easy rides** come after the key sessions, in the windows left
  (10.2: the slots and their order). The rest day gives way to a key session only,
  never to an easy ride.
- **In place of the relaxation above**, the week builder searches (10.2): over
  amounts of easy riding, from the most the week allows down in steps of five
  minutes to none, and up again above the target when nothing passes; and over
  every count of key sessions from the most down to the least, each checked whole.
  Every attempt is judged by the checks of 11.1 (decided by the athlete). When no
  count has a week, the week is refused, never with an exception, in one of the
  fixed sentences of 10.2, five for the bike and seven since step 9 of stage 3,
  and `no_week_passes` names the invariants that stood in the way.
- **Bricks** (the brick step of stage 3, 10.2, "Bricks as built"). A brick's legs
  start one when the one before it ends, from the start of their window, in race
  order, with no transition time planned (a ruling approved with the plan). The
  weekdays of the week's bricks that have a window are wishes to the key sessions:
  four passes, first without the rest day, the long days and the brick days, then
  without the rest day and the brick days, since the long days give way before a
  brick does, then without the rest day, then any planned day (a ruling). With no
  brick day the second pass is the third, and the passes are the three there were.
  A brick whose day took a key session is left out of that count's week. A held
  brick's day is closed to every other session, and a brick counts as one session
  of its day (`S-DAYMAX`).

### 10.4 Cross-sport rules for triathlon

Defaults; each methodology may tighten them:

- No key run within 24 hours after a key bike session.
- The long run is not scheduled the day after the long ride, unless the template is a
  brick (bike then run in one window). As built since the brick step of stage 3:
  a brick of bike then run never holds the long run, so the exception has nothing
  to apply to, and the rule holds every long run (below).
- A swim may share a day with a bike or run session.
- At most two sessions per day. Where the athlete or the methodology sets a lower
  limit, the lowest holds (3.3).
- At least one day per week with no key session.

**The rules as checked** (step 8 of stage 3, 2026-12-07). The athlete approved the
step's plan as written that day, and with it the three rules about runs below,
measured start to start, and the literal reading of the third; a point marked "a
ruling" is the step's planner's, approved with the plan. All five
are defaults in code, `W-CROSS` and `S-DAYMAX` of 11.1, checked on every week
whatever the methodology names; no methodology file tightens one yet, and none
will until a methodology needs it (Norwegian and Long distance, steps 19 and 20 of
stage 3, 9.4; a ruling of step 8).

- **No key run within 24 hours after a key ride**: a key run starts at least 24
  hours after the start of the latest key ride that starts at or before it, start
  to start on the athlete's clock, as `W-SPACING` measures. The key rides of the
  week before count.
- **The long run not the day after the long ride**: no long run on the calendar
  day after a day with a long ride, a long ride on the Sunday of the week before
  included. Step 8 found no brick to excuse (R50). Since the brick step of stage 3
  the rule is unchanged: it reads only a run whose reason is `long`, and a brick's
  run is never one unless it is the main leg of a swim then run brick, which is
  held like any long run; a brick's leg that is not its main one is never the long
  session (a ruling approved with the plan of the brick step, 2026-12-07).
- **A swim may share a day with a ride or a run**, read literally (decided by the
  athlete on 2026-12-07): only a swim may, so no day holds both a ride and a run.
  A brick is the exception, as the athlete approved with the plan of the brick
  step on 2026-12-07: a day whose rides and runs are all legs of its brick is not
  reported, and one with a ride or a run that is no leg still is (11.1).
- **At most two sessions a day** is `S-DAYMAX`, as since stage 2 (3.3).
- **A day with no key session** is `no_day_without_key`, as since stage 2.

In step 8 the week builder still planned the bike alone, so none of the three new
rules could fail on a week it built. Since step 9 it plans runs, and they hold on
every week it builds: a ride and a run never share a day but as legs of one brick
(since the brick step of stage 3), the long run is never
on the day after a long ride unless nothing else is left, in which case
`W-CROSS` refuses the week, and every placement of key sessions is judged by
`W-CROSS` (10.2, "The week as built across sports"; a property holds it, 11.2). The long run's day of the preferences
(3.4) is refused on the long ride's day and on the day after it, the same rule
seen from the athlete's inputs.

### 10.5 Session environment

- Key bike sessions are trainer sessions with power targets.
- Outdoor rides are low-intensity sessions with HR targets.
- Easy rides follow the athlete's indoor or outdoor preference and the window length.
  As decided by the athlete on 2026-12-03 (step 10 of stage 2): an easy ride takes
  the template of the athlete's preferred environment wherever the window holds
  that template's least, and the other environment's only where it does not. So an
  athlete who prefers the trainer never gets an easy ride longer than the trainer
  template's most, even in a long window. The least is rounded up and the window's
  length and the most are rounded down to five minutes (a ruling, 10.2).

---

## 11. Plan validation

### 11.1 Invariants

An invariant is a named check with a scope and a severity. For **engine output** every
invariant below is hard: a violation is a bug and the plan is rejected. For **manual
and chat edits** the same checks produce warnings (D15).

| ID | Scope | Check |
|---|---|---|
| `W-DIST` | Week | Share of planned time in each zone is within the methodology's min and max |
| `W-KEYS` | Week | Number of key sessions within bounds, overall and per sport |
| `W-SPACING` | Week | Hours between key sessions at least the minimum |
| `W-HARDROW` | Week | Consecutive hard days at most the maximum |
| `W-RAMP` | Week | Projected weekly fitness gain at most the maximum |
| `W-HOURS` | Week | Planned time within the weekly hours limit |
| `W-CROSS` | Week | Cross-sport rules hold |
| `W-LONG` | Week | No session that is not a key session is more than the methodology's share of the week's planned time |
| `S-WINDOW` | Session | Inside an availability window that allows its sport; no overlap |
| `S-BRICK` | Day | A brick's legs back to back in one window, in race order |
| `S-DAYMAX` | Day | Sessions per day at most the maximum |
| `S-ENV` | Session | Key bike power sessions on the trainer; outdoor rides use HR targets |
| `S-LENGTH` | Session | A session of a fill template lasts within the template's least and most |
| `S-TARGET` | Step | Target derived from the stored threshold snapshot and inside sane bounds |
| `B-RECOVERY` | Block | A recovery week at least every N weeks |
| `B-TAPER` | Block | Load decreases through the taper |
| `P-PHASES` | Plan | Phases are contiguous and end on the goal date |

The maximum of `S-DAYMAX` is the lowest of the three limits on the sessions of a day
(3.3), a brick counting as one, and `S-WINDOW` allows one session in a window, but
for the legs of one brick (since the brick step of stage 3). The preferred rest day
is not an invariant: it is a wish (3.4).

Very short weeks (under about four hours) cannot always meet percentage targets. The
distribution check then uses an absolute tolerance in minutes defined by the
methodology.

- **Where the methodology defines it** (built in step 8 of stage 2): in
  `intensity_distribution.short_week`, two durations, `under` and `tolerance`
  (9.2). The Polarized file says `under: 4h` and `tolerance: 15m`: a week of under
  4 hours is short, and its zones may miss their bounds by 15 minutes. Both were
  accepted by the athlete on 2026-12-02 (9.3). A week is short when its planned
  time is strictly under `under`, so a week of exactly `under` is not; what the
  tolerance allows is under `W-DIST` below (both decided by the athlete on
  2026-12-03).
- **How `W-DIST` counts a week's time**: by intensity, step by step, as 8.1 says,
  and not by whole sessions. The Polarized file's shares are set for that. A step's
  time goes to the zone of the middle of its range (8.1).
- **Which bounds hold in a week**: those of the phase the week is in, merged onto
  the base file (9.2).

**The validator as built** (step 9 of stage 2, 2026-12-03). The code is
`app/validation/`: the table of invariants and of their cases in `violation.py`, the
checks of a week in `week.py`, those of an outline in `outline.py`. The athlete
decided on 2026-12-03 what a violation holds, that every violation is listed, that
its severity is the caller's, how a step is zoned and a target resolved (8.1, 10.2),
when a week is short and what its tolerance allows, and how `W-SPACING`,
`W-HARDROW`, `W-RAMP`, `W-CROSS` and `S-TARGET` measure, the limits of `S-TARGET`
included. Where those picks were silent the planner of the step ruled: a point
marked "a ruling" below is the planner's, not the athlete's.

- **What a violation holds.** Its invariant's id; where it is; its case, a short
  fixed name for the way the check failed, so that one invariant can fail in several
  named ways; the number measured and the bound it broke, each in the unit the table
  of cases gives for that case, or neither for a case without a number; and a
  sentence fixed for the invariant and the case, in plain English, that holds no
  number and nothing of the athlete's. A screen formats the numbers beside it.
- **Where** is the week, by its Monday, and as far as the case needs: a day; a
  session, by its day and its start; and a step, by its place in its session, the
  item and, inside a repeat, the item within it. So a step of a repeat is reported
  once, not once a round.
- **Every violation, in a fixed order.** `validate_week` and `validate_outline` list
  every violation, not the first alone, and never raise on what the plan's
  constructors accepted. Violations come in the order of the table above, then by
  where (the week; then what has no day before what has one, and by day; then by
  start; then by step), then in the order of the cases in the table.
- **Hard or a warning** is the caller's: the validator reports both alike (D15).
- **The allowance.** A comparison of a number worked out in floats with its bound
  allows 1e-9, so that a value on a bound on paper is on it (a ruling). Counts, and
  the seconds of `W-HOURS`, are compared exactly.
- **What a week is checked against** (`WeekContext`): the methodology; each day's
  windows as they hold that day, the weekly template's or a single day's, a day
  missing from it having none; the athlete's limits (3.3); fitness on the day before
  the week; and the planned sessions of the week before, which `W-SPACING`,
  `W-HARDROW` and, since step 8 of stage 3, `W-CROSS` look back on and never report
  on their own. A session given as the
  week before's but dated on or after the week's Monday is ignored (a ruling). Since
  step 10, also `planned_days`, how many of the week's days from its Monday the plan
  plans: seven, the default, or fewer in the event's week (10.2). It is a whole
  number from 0 to 7, or a `ValueError`, and only `W-KEYS` reads it.
- **What an outline is checked against**: the methodology and fitness on the day
  before its first week. Each week is held to the rules of its own phase.

Each invariant, with what it measures, its bound and unit, where it is placed and its
cases. A check whose rule the week's phase does not name is skipped.

- **`W-DIST`**, on a week. Each step's seconds go to the zone of its target (8.1),
  repeats unrolled, over all the week's sessions. A week with no planned time has
  nothing to check. Otherwise each zone's seconds lie within min × total and max ×
  total, the shares of the week's phase. In a short week (above) a zone may miss
  either by the tolerance: its seconds lie within min × total − tolerance and max ×
  total + tolerance. Measured is the zone's share of the week's time, and the bound
  the min or max share as the file gives it, in a short week too. Unit: share.
  Placed at the week. Cases: `low_below_min`, `low_above_max`,
  `moderate_below_min`, `moderate_above_max`, `high_below_min`, `high_above_max`.
  A violation of a short week does not say that the week was short (a ruling).
  Since step 12 the rule is written once, in `shares_against`
  (`app/planner/shares.py`), which gives each zone's seconds, share, target, min
  and max, and which bound it misses, `below_min` or `above_max`, or `within` when
  it misses neither. `W-DIST` asks it and makes a violation of each bound missed;
  the Calendar asks it too and shows the same verdict beside a generated week's
  shares (4.1, 16), so the two cannot disagree (a ruling of step 12). A week with
  no planned time has no shares there either.
- **`W-KEYS`**, on a week. The week's key sessions within `per_week`'s min and max,
  and per sport at most `per_sport_max`; a sport that `per_sport_max` does not name
  may have none (a ruling). Measured is the count, and the bound the min, the max or
  the sport's most. Unit: sessions. Placed at the week. Cases: `below_min`,
  `above_max`, and one per sport, `bike_above_max` in stage 2 and, since step 6 of
  stage 3, `run_above_max` and `swim_above_max` beside it. Since step 10 a week
  that plans fewer than seven days, the event's week, is not held to the min
  (decided by the athlete on 2026-12-03): an event on a Monday makes a week of no
  session, and that is no fault. The max and the sport's most hold in every week.
- **`W-SPACING`**, with `min_hours_between_key_sessions`. The key sessions of the
  week before and of the week, in time order; between each pair of neighbours the
  hours from the start of the earlier to the start of the later, on the athlete's
  clock with no time zone, are at least the rule's value. A pair wholly in the week
  before is not reported. Measured is those hours, and the bound the value. Unit:
  hours. Placed at the later session. Case: `too_close`.
- **`W-HARDROW`**, with `max_hard_days_in_row`. A day is hard when a session on it,
  key or not, has any time in moderate or high. Runs of hard calendar days are
  counted across the week before and the week. A run longer than the value is reported
  once, at its first day in the week that lies beyond the value. Measured is the
  run's length, as far as the sessions of the two weeks show it, and the bound the
  value. Unit: days. Placed at that day. Case: `too_many_in_row`.
- **`W-RAMP`**, with `max_fitness_ramp_per_week`. On a week: from the fitness of
  the day before, the week's seven days are stepped by the formula of 8.6, each
  day's load the sum of its sessions' planned `load`; the gain, fitness after Sunday
  less fitness before, is at most the value. On an outline: the same, each week's
  target spread evenly over its planned days and zero on the others (10.2), fitness
  carried from week to week from the fitness given for the day before the first.
  Measured is the gain, and the bound the value. Unit: fitness. Placed at the week.
  Case: `above_max`.
- **`W-HOURS`**, with the athlete's most of weekly hours (3.3), and nothing to check
  without one. The week's planned time is at most it. Measured is the planned time
  and the bound the most, both in hours. Placed at the week. Case: `above_max`.
- **`W-CROSS`**, on every week, whatever the methodology names, with the defaults of
  10.4 in code (`week.py`) and no rule of a file. In stage 2 it was one case; step
  8 of stage 3 (2026-12-07) added the rules about runs of 10.4 as three more, after
  it in the table of cases, each with a fixed sentence. It looks back on the week
  before and reports only what is in the week. Four cases:
  - `no_day_without_key`: at least one of the week's seven days has no key
    session. Measured is the days without one, and the bound 1. Unit: days. Placed
    at the week.
  - `key_run_after_key_ride`: a key run starts at least 24 hours after the start of
    the latest key ride that starts at or before it, the week before's included,
    start to start on the athlete's clock with no time zone, as `W-SPACING`
    measures. Each key run of the week is reported once at most. Measured is those
    hours, and the bound 24. Unit: hours. Placed at the run. "This key run starts
    too soon after a key ride."
  - `long_run_after_long_ride`: a long run (reason `long`) is not on the calendar
    day after a day with a long ride, a long ride on the Sunday of the week before
    included. No number. Placed at the long run. "This long run is on the day after
    a long ride." Step 8 found no brick to excuse (R50); since the brick step of
    stage 3 the case is unchanged, and a brick's run that is not the week's long
    run is not held by it, since it reads only a run whose reason is `long` (10.4).
  - `ride_and_run_same_day`: no day of the week holds both a ride and a run. No
    number. Placed at the day, once. "This day has both a ride and a run, and only a
    swim may share a day with either." Since the brick step of stage 3 a day whose
    rides and runs are all legs of its brick (`brick` set) is not reported, as the
    athlete approved with the step's plan on 2026-12-07; a day with a ride or a run
    that is no leg still is. Whether the legs make a brick is `S-BRICK`'s.

  The three cases of step 8 were approved by the athlete with the step's plan,
  start to start and the literal reading of 10.4 included; that no file tightens
  them yet is a ruling of the step (10.4). Until step 9 the week builder planned
  the bike alone, so none of them could fail on a week it built; since step 9 it
  plans runs and reads two of the rules from here, `NEVER_ON_ONE_DAY` (the bike
  and the run) and `after_a_long_ride`, so the builder and the check cannot
  disagree. Tests worked out by hand and properties over weeks with runs hold
  them (11.2).
- **`W-LONG`**, with `fill_sessions.long_session.<sport>.max_share_of_week` (added in
  step 10 of stage 2, decided by the athlete on 2026-12-03). For each sport the
  phase names there, over the week's sessions of that sport, key sessions counted
  among them: each session that is not a key session lasts at most the share times
  their total time. It is checked only when the week has enough sessions of the
  sport for the share to be kept at all, 1 / share rounded up, so three at 40%:
  with fewer, no week could keep every session within the share, however even.
  Every session above it is reported, each at itself, in time order (a ruling).
  Measured is the session's share of the sport's time in the week, and the bound
  the share. Unit: share. Placed at the session. Case: `above_max`, with the
  sentence "This session is a larger share of the week's planned time than the
  methodology allows a long session."
- **`S-WINDOW`**, on each session. A session is inside a window when the window
  starts at or before the session's start and ends at or after the session's end.
  So a session that ends as its window ends is inside, one across two windows that
  touch is in neither, and one that passes midnight is in none. A window that names
  no sports allows any. Five cases (a ruling), with no number, each placed at the
  session; the week before is not looked at:
  - `no_window_that_day`: the session's day has no window;
  - `outside_window`: the day has windows, and none holds the session;
  - `sport_not_allowed`: windows hold it, and none allows its sport;
  - `window_shared`: a session counts in the first window, by start, that holds it
    and allows its sport, and each session after the first in a window is reported,
    but for a leg of a brick after only legs in its window (since the brick step of
    stage 3): the legs of a day's brick share a window, while a session that is no
    leg sharing a window with a leg, or two that are no leg, are still reported;
  - `overlap`: a session that starts before the end of a session before it in time
    order, in windows or out of them, is reported. One that starts as the other
    ends does not overlap.

  A session gets at most one of the first three cases.
- **`S-BRICK`** (the brick step of stage 3, as the athlete approved its plan on
  2026-12-07), on each day with a leg of a brick, a session whose `brick` is set:
  its legs are those sessions, in order of their place (`app/athlete/bricks.py`
  holds the kinds). Six cases, with no number, after `S-WINDOW`'s in the table:
  - `legs_misnumbered`: the places are not 1 to n, each once, with n at least two.
    Placed at the day. "The legs of this day's brick are not numbered from the
    first, each place once, and a brick has at least two." When it is found, the
    two cases that read the legs' order are not checked on that day; the others
    are. So a brick whose main leg is missing is refused, which the week builder
    counts on (10.2, "Bricks as built").
  - `unknown_kind`: the legs' sports, in order of place, are no kind of brick
    (`kind_of`). Placed at the day. "The legs of this day's brick are not one of
    the kinds of brick, in race order."
  - `not_back_to_back`: a leg after the first does not start exactly when the leg
    before it ends, on the athlete's clock: no transition time is planned. Placed
    at that leg. "This leg of a brick does not start when the leg before it ends."
  - `key_leg`: a leg is a key session. Placed at the leg. "This leg of a brick is a
    key session, and no leg of a brick is one."
  - `not_one_window`: no window of the day holds every leg, by `S-WINDOW`'s rule of
    inside. Placed at the day; a day with no window is `S-WINDOW`'s to report.
    "The legs of this day's brick do not all lie inside one window of the day."
  - `not_alone`: the day holds a session that is no leg. Placed at the day, once.
    "This day holds a session besides its brick, and a brick day holds the brick
    alone."

  A week with no leg is judged exactly as before.
- **`S-DAYMAX`**, on each day. The day's sessions are at most the lowest of the
  athlete's limit, the phase's `max_sessions_per_day` when it names one, and the two
  of 10.4. Measured is the count, and the bound that lowest. Unit: sessions. Placed
  at the day. Case: `above_max`. Since the brick step of stage 3 a day's brick
  counts as one session: the count is the day's sessions that are no leg, plus one
  when it has a leg (as the athlete approved with the step's plan on 2026-12-07).
- **`S-ENV`**, on each bike session, in two halves (a ruling). With
  `key_bike_power_sessions_on_trainer`, a key session whose category is not low is
  on the trainer (`key_not_on_trainer`), and every step of it is by FTP
  (`key_not_by_power`). Always, every step of an outdoor session is by LTHR
  (`outdoor_not_by_heart_rate`; 10.5, D3). It does not check that an outdoor ride is
  low: `W-DIST` counts its time. No number. Placed at the session. Since step 6 of
  stage 3 it is still the bike's rule alone. What no plan can hold is refused
  before it: the plan's constructors refuse a session whose environment or whose
  steps' anchors are not its sport's, `metres` on a step that is not against `css`
  and a power equivalent on a step that is not at `lthr` (10.2), and the loader
  refuses the same in a file (9.2).
- **`S-LENGTH`**, on each session whose template is a fill template of the week's
  phase (added in step 10 of stage 2, decided by the athlete on 2026-12-03; that
  only those are looked at is a ruling). It lasts at least the template's
  `duration.min` and at most its `duration.max`, whole seconds compared exactly,
  both ends included. A key session, or any session whose template is not a fill
  template of the phase, is not checked. Measured is the session's length, and the
  bound the least or the most, both in minutes (a ruling). Unit: minutes. Placed at
  the session. Cases: `below_min`, "This session is shorter than its template
  allows.", and `above_max`, "This session is longer than its template allows."
- **`S-TARGET`**, on each step. The session's snapshot holds the threshold of the
  step's anchor (`threshold_missing`, no number). Where it does, each resolved end is
  what `resolve` gives (10.2, item 7): `low_watts_not_derived`,
  `high_watts_not_derived`, `low_beats_not_derived` and `high_beats_not_derived`,
  measured the step's end and bound what the snapshot gives. The low end is at least
  the least a target can be and the high end at most the most (`watts_below_min`,
  `watts_above_max`, `beats_below_min`, `beats_above_max`), measured that end and
  bound the limit; the limits are 1 to 2,000 W and 30 to 250 beats per minute, both
  ends included. Each end of a target is reported apart, and the limits are checked
  even where the snapshot lacks the threshold (a ruling). Unit: watts or beats per
  minute. Placed at the step. 2,000 W and 30 are the numbers of the stream checks
  (7.4) for a power and a heart rate no rider produces; 1 W and 250 are new in this
  step and come from no published source. The athlete approved the four limits on
  2026-12-03, with the plan of step 9.

  Since step 6 of stage 3 (2026-12-06) a step is judged by its own anchor, and the
  sane bounds by anchor are one table (`_TARGET_BOUNDS` in
  `app/validation/week.py`). A run's resolved pace lies within 120 to 1,200 seconds
  per kilometre (2:00/km to 20:00/km) and a swim's within 40 to 600 seconds per
  100 m, both ends included: new numbers with no source, defaults the athlete has
  not reviewed (R9). Eight cases: `low_run_pace_not_derived`,
  `high_run_pace_not_derived`, `low_swim_pace_not_derived`,
  `high_swim_pace_not_derived`, `run_pace_below_min`, `run_pace_above_max`,
  `swim_pace_below_min` and `swim_pace_above_max`. "Low" names the smaller
  resolved number, which for a pace is the faster end, so `run_pace_below_min` is
  a pace faster than the fastest a target can be. Units: seconds per kilometre and
  seconds per 100 m. The bounds and these cases are rulings of step 6 of stage 3,
  approved by the athlete with the step's plan on 2026-12-06. Two rulings of step 6
  of stage 3 were made after that approval: a ninth case, `seconds_not_derived`
  (unit: seconds), a swim step by distance whose seconds are not what
  `seconds_by_distance` gives against the snapshot's CSS (10.2), measured the
  step's seconds and bound what its metres take, not checked without a CSS, where
  `threshold_missing` says all there is; and a swim target that resolves below
  zero, which the model accepts, is left to `swim_pace_below_min` to catch.
- **`B-RECOVERY`**, on an outline, with `recovery_week_every`, N, in the phase of
  the week at fault. No N build weeks in a row. A recovery week or a taper week ends
  a run: a taper week is not a build week (a ruling). A run is reported once, at its
  first week where the run, counted from its own first week, reaches the N of that
  week's phase; a week whose phase does not name the rule counts in the run and is
  never at fault. Only the outline's weeks are counted. Measured is the whole run's
  length, and the bound N − 1, the most build weeks in a row the rule leaves room
  for, so that measured is above the bound (a ruling). Unit: weeks. Placed at the
  week. Case: `too_many_build_weeks`.
- **`B-TAPER`**, on an outline. Each taper week's target is below the target of the
  week before it, the last week before the taper included, by more than 1e-9; two
  zeros in a row pass (a ruling). A taper week first in the outline has nothing to
  be held to. Measured is the taper week's target, and the bound the week before's.
  Unit: load. Placed at the taper week. Case: `not_below_week_before`. A load above
  0 and below about 1e-9 would fail it even in an outline of the builder's own.
  None is that small: a load is a sum of session loads, 0 or at least 1, which is
  also how the properties draw loads (11.2).
- **`P-PHASES`**, on an outline. Seven cases, with no number:
  - `no_phase`: the outline has no phase, placed at its first week;
  - `first_not_at_start`: the first phase does not start on the first week's
    Monday;
  - `not_contiguous`: a phase does not start on the day after the one before ends,
    a gap or an overlap;
  - `not_on_monday`: a phase after the first does not start on a Monday, since
    phases change on Mondays (a ruling);
  - `out_of_order`: a phase does not come after the one before in the order base,
    build, peak, taper, the same name twice included;
  - `last_not_at_end`: the last phase does not end on the event day, or, without an
    event, on the last week's Sunday, placed at its last day;
  - `week_not_in_its_phase`: a week's phase is not that of the first phase, in the
    outline's order, whose days hold its Monday, or no phase holds it, placed at the
    week.

  The other cases are placed at the phase's first day, in that day's week.

The table holds sixteen invariants since step 10 of stage 2: the checks of step 9
held fourteen, and the long session's share and a fill template's duration bounds,
which step 9 left out, came back as `W-LONG` and `S-LENGTH` (decided by the athlete
on 2026-12-03). Seventeen since the brick step of stage 3, with `S-BRICK` after
`S-WINDOW`. The preferred rest day is not an invariant: it is a wish (3.4).

### 11.2 Property-based tests

Hypothesis generates random but valid inputs: thresholds, fitness levels,
availability templates, goal sets and dates. For every generated case the tests
assert:

- every invariant holds;
- no session is outside a window;
- the same inputs produce an identical plan;
- publishing the same plan twice sends nothing the second time;
- applying a command and then undoing it restores the previous plan exactly.

An infeasible case must end in a clear infeasibility report, never in an exception or
an invalid plan.

**Built so far** (step 9 of stage 2, 2026-12-03): properties of the outline and of
the checks of a week, in `backend/tests/planner/test_outline_properties.py` and
`backend/tests/validation/test_week_properties.py`, beside tests of made-up weeks
worked out by hand for every invariant. Every run is derandomized, under the one
profile of 5.2. What is drawn is in `backend/tests/strategies.py`, and every number
of it is made up:

- methodologies: the made-up file of the methodology tests, changed by drawn values
  that keep it valid, each from a grid a person would write a file in (hundredths
  for shares and factors, whole numbers for counts): its cycle, its rules, a build,
  a peak and a taper or none of each, and rules of a phase's own;
- outline inputs: a first week within five years either way of a fixed Monday; no
  event, or one from that Monday to 40 weeks and 6 days on; a reference load and,
  for each phase, a ceiling or none (one ceiling or none before step 10); a fitness
  from 0 to 150;
- weeks: up to ten sessions, and for one of ten choices also a key session on every
  day;
  each day's windows as an athlete may set them; the limits; and up to four sessions
  of the week before. A load is drawn as 0 or from 1, never between: a load a plan
  holds is a sum of session loads.

The outline's properties hold for every input drawn: its own checks find nothing in
it; the same inputs give an equal outline; its weeks run from the first week to the
event's, or for 8 weeks; its phases are counted back from the event in the order
base, build, peak, taper, and a phase is cut short or left out only when every phase
before it is left out; the week before the taper is a build week; every target is
from 0, at most its phase's ceiling's share of a week when that phase has one (each
phase is drawn with a ceiling or without since step 10), and 0 in a week with no
planned days; and `set_by` names what the target sits on.

The week's checks: every violation is a case of the table with its sentence, no
sentence holds a digit, and a violation has its two numbers exactly when its case
has a unit; every violation is placed in the week; the answer is in order and the
same whatever the order of the sessions, the windows and the week before; a session
of the week before dated on or after the week's Monday changes nothing; a week of no
sessions breaks nothing but the least of `W-KEYS`, and that only when it plans all
seven days and its phase asks for a key session; a week of fewer than seven planned
days is never below the least of `W-KEYS`; and steps resolved as `resolve` gives,
against snapshots that hold both thresholds, have no `S-TARGET` fault. Since step 10
the weeks drawn plan seven days or fewer, and some of their sessions are of the
made-up file's fill templates, with the reason `fill` or `long`.

**Added in step 10 of stage 2** (2026-12-03): properties of the week builder and of
the ceiling, in `backend/tests/planner/test_week_properties.py` and
`backend/tests/planner/test_ceiling_properties.py`, beside weeks worked out by hand
(`test_week.py`, `test_week_counts.py`, `test_week_refusals.py`, `test_fill.py`,
`test_schedule.py`, `test_ceiling.py`). The athlete decided on 2026-12-03 which
properties they hold. What `week_inputs` in `backend/tests/strategies.py` draws, all
of it made up:

- the methodology: of four choices, three a made-up file, which now also varies the
  zone shares of the file and of its base, the short week, the key sessions a week
  and the bike's most, the rules between key sessions and of a day, the long ride's
  share or none, and the least and most of the two easy rides; and one the shipped
  Polarized file. Hypothesis does not draw choices equally often, so these are
  choices, not shares of the draws;
- the week: a Monday, any phase, all seven days planned or 0 to 6, a target (a usual
  one, one far above what a week can carry, a small one, or 0, which a week of no
  planned days always has), any kind and `set_by`;
- the windows: one weekly template, each day given its weekday's, or some days each
  with their own and the rest left out; a day's windows none, as an athlete may set
  them, one or two long ones, or a few short ones;
- the limits (1 to 3 sessions a day, and no most of weekly hours or one from 1 to 40
  hours in half hours), the preferences (each wish or none, either environment),
  a snapshot of which, of eight choices, four keep both thresholds, two take the
  LTHR away, one the FTP and one both; the levels, none or 0 to 6 for
  each key template, past a template's last included; a fitness from 0 to 150; and
  the week before, none or one to three key sessions of the phase's templates.

The builder's ten properties, for every input drawn:

- the answer is a week or a refusal, never an exception;
- a week built passes every check of 11.1 in the context it was built in;
- every session is on a planned day and starts a window that allows its sport and
  holds it, and no two sessions share a window;
- equal inputs give an equal answer, an equal copy included. Equal means equal
  values: the builder does not promise the same answer for a day's windows or the
  week before given in another order, and the property does not vary the order;
- a week's load is at most its target, within 1e-9, unless it is marked above it,
  and a week marked above it is over it;
- what a week says of itself is true: its load is the sum of its sessions' loads,
  its sessions are in order of day and start, a session's reason is `key` exactly
  for a key session, its template is a key template of the phase for a key session
  and a fill template otherwise, at most one session is `long` and only beside
  another easy ride, every easy ride lasts a whole number of five minutes, and
  `limited_by` is one of its five values;
- its key sessions are at most the phase's most and the bike's, and at least its
  least in a week of seven planned days;
- a refusal gives its case's sentence, which holds no digit, and `broken` is empty
  but for `no_week_passes`, where it names invariants of the table, each once, in
  the table's order;
- windows given for days the week does not plan (the day before its Monday, its
  days after the planned ones, and the day after its Sunday) change nothing;
- without an FTP the answer is the refusal `no_ftp`.

The ceiling's three properties, over athletes drawn by the same strategies:

- every phase has a ceiling, in the order base, build, peak, taper, each finite and
  from 0, and equal inputs give an equal answer;
- a phase's ceiling is the load of the heaviest week the builder makes on the
  ceiling's week over every start and count, or 0 when it makes none;
- a week built from the athlete's template, with seven planned days, no week before
  and any Monday, target, fitness, kind and `set_by`, is never heavier than its
  phase's ceiling, within 1e-6, when every easy ride is of one template: the
  athlete rides easy on the trainer with an FTP and no LTHR, so the outdoor ride by
  heart rate cannot be made. It is not held with two easy-ride templates of
  different load an hour in play, where a week can pass the ceiling by a little
  (10.2, R35).

**Added in step 9 of stage 3** (2026-12-07): properties of the week builder across
sports, in `backend/tests/planner/test_week_sports_properties.py`, beside weeks
worked out by hand (`test_week_sports.py`, `test_fill_sports.py`,
`test_week_easy_sports.py`). `sports_week_inputs` in `backend/tests/strategies.py`
draws `week_inputs` first, so that what it draws is drawn as it was, and then, all
of it made up: by a drawn boolean the shipped Polarized file, then the only one with
easy runs and swims, in place of the methodology drawn; one of the seven sets of
sports (`SETS_OF_SPORTS`, the bike alone first); by a drawn boolean each window's
sports drawn again; a snapshot with every threshold; a long run's day that the
preferences accept; and by a drawn boolean a long ride on the Sunday before.
`week_inputs` still draws a week of the bike alone, as before. For every input
drawn:

- the answer is a week or a refusal, never an exception (and over `week_inputs`
  with any set of sports too);
- a week built passes every check of 11.1, holds sessions of its planned sports
  alone, no long swim and no day with a ride and a run;
- every session sits in a window that allows its sport;
- for the bike alone, the slots of `slots_by_sport` are those of stage 2's rule,
  written out again as an oracle.

The ceiling's properties hold for drawn sets of sports too (every ceiling finite
and from 0, equal inputs equal; a ceiling is the heaviest week the builder makes;
a ceiling of 0 has a refusal or only an empty week), but for the one of a single
easy-ride template, whose argument does not carry to several sports (10.2). In
`test_reads.py` a property holds that the fitness of the loads of several sports
added up is the sum of each sport's fitness (`fitness_of`), drawn by
`loads_by_sport`; in `test_stored.py`, that a week without the run is the same
whatever the long run's day.

**Added in the brick step of stage 3** (2026-12-07). In `backend/tests/strategies.py`,
`sessions` and `checked_weeks` take `bricks=`, which draws each session's place in
a brick, none or 1 to 3, after everything else, and `checked_weeks` then may add
the legs of one whole brick (`a_brick`); without it every value is drawn as
before. `bricks_week_inputs` draws `sports_week_inputs` first, so that what it
draws is drawn as it was, then by a drawn boolean the shipped Polarized file and
all three sports, and one or two brick days of kinds the preferences accept, each
day by a drawn boolean given one window of 3 to 6 hours that allows the brick's
sports. Over weeks with legs drawn anyhow
(`backend/tests/validation/test_week_bricks_properties.py`): the checks give cases
of the table and never raise, the answer is the same in any order of the sessions,
`S-BRICK` is reported only on days with a leg, a ride and a run on one day are
reported unless all are legs, a day counts its sessions that are no leg and its
brick as one, and a brick alone on its day, numbered, of a kind, back to back and
with no key leg passes `S-BRICK`. Over `bricks_week_inputs`
(`backend/tests/planner/test_week_bricks_properties.py`): the answer is a week or a
refusal, never an exception; a week built passes every check; every brick asked is
whole on its day or left out, never both; bricks never take a week away; and with
no brick asked the answer is the one without bricks.

**Added in step 13 of stage 2** (2026-12-04): publishing the same plan twice sends
nothing the second time. A property in `backend/tests/publishing/test_decide.py`
draws any today and up to ten made-up stored sessions, from ten days before it to
24 after, each of the newest plan of its week or not, not published, published
with its own event's hash or published with another, some of two target kinds.
Once what `what_to_publish` answers is applied as the run stores it, asking again
gives nothing to create, update or remove. Against the stand-in calendar, a second
run sends no request and answers every session the first one sent as unchanged
(`backend/tests/api/test_publish.py`).

**Added in step 11 of stage 3** (2026-12-07). In `backend/tests/strategies.py`,
`edit_cases` draws a week with legs of bricks and every sport, each session's
origin, lock and status, a today in or around the week, and one to four commands,
some naming sessions and templates that exist and some that do not; `preview_cases`
draws such a week with what it is checked against. Over `edit_cases`
(`backend/tests/editing/test_commands_properties.py`): `apply` answers the
sessions or a refusal of a case of `SENTENCES`, never an exception, the same on
the same inputs; an answer holds every session given once, in its order, with its
id, then one session with no id for each `AddSession`; a session of a day gone by
and a deleted one come out as they went in; every session stays in the week; and
an answer is never the week given. Over `preview_cases`
(`backend/tests/editing/test_preview_properties.py`): a side adds up the sessions
that stand alone, lists every sport of the plan and the sessions not deleted by
day and start; a week with nothing standing has no load, no shares and a fitness
that only decays; the same week on both sides marks no violation new; a token
changes with the fitness or the fatigue before the week only when the rules broken
and where change; and one field of a session changed changes the token. In
`backend/tests/editing/test_stored.py` every command, every session and every
violation drawn reads back as it was written.

**Added in the week brief of stage 3** (2026-12-08). In `backend/tests/strategies.py`:
`briefs` draws briefs the constructors accept, every field on a grid a person
would write, its key sessions of given templates or of an id no phase has; `brief_limits` makes limits by `limits_of` from a week of
`bricks_week_inputs`; `brief_week_inputs` draws `bricks_week_inputs` first, so
what it draws is drawn as it was, then a brief its check passes, each field set by
a drawn boolean, none first, its load left out, a long session's first choice of
length being the highest of its sport's easy templates' leasts so that weeks with
a long session asked are built often enough to test (a ruling of the week brief
step); `plan_inputs` makes a week of `bricks_week_inputs` a plan's inputs, a load
under 1 drawn as 0; and `plan_brief` draws a brief the check passes against a
plan's own limits. `week_inputs` still draws `set_by` from the three of before
(`SET_BYS`), so every week is drawn as it was (the builder reads no `set_by`; a
ruling of the week brief step). The properties:

- `backend/tests/planner/test_brief_properties.py`: the check never raises and
  answers a case of `SENTENCES` or none; an empty brief passes any limits;
  `narrowed` keeps every date, never widens a window or a day, keeps a day its
  brief does not name as it is and gives a named day no sport the brief does not
  want, and with no days answers the windows given; `bricks_by_default` answers
  the bricks whole or none, whole exactly when there is a week before with no
  leg.
- `backend/tests/planner/test_outline_properties.py`: `first_week` is the
  outline's first week with no load asked; a `first_target` of none builds the
  outline built without one; and any `first_target` up to the most is the first
  week's target, set by `brief`, in an outline its own checks pass.
- `backend/tests/planner/test_week_brief_properties.py`, over
  `brief_week_inputs`: the answer is a week or a refusal of `SENTENCES`, never an
  exception; a week built passes every check on the windows its brief's days
  leave; it holds the key sessions asked at their levels, each long session asked
  at its length, no leg when no brick is asked, and on a named day only the
  sports wanted. Over `bricks_week_inputs`, the long session `long_planned` reads
  from a week built with no brief, asked back, builds a week whose long session
  lasts exactly that. An empty brief builds what no brief builds, over
  `week_inputs`, `sports_week_inputs` and `bricks_week_inputs`.
- `backend/tests/planner/test_plan_properties.py`: a plan is made or refused,
  never raising, whatever its brief; a brief the check passes against the plan's
  own limits is never refused, its load is the first week's target, set by
  `brief`, and its copy reads back the brief and the bricks asked; with no brief
  and no brick day a plan is made exactly as before the brief, held against an
  oracle of `make_plan` as it was, written out again; and the split
  `on_the_steps` gives passes the check.

Coverage of the long session is thin: of about 100 examples of
`brief_week_inputs`, the builder of the step counted 6 built weeks with a long
session asked, against 13 with days, 11 with key sessions, 17 with a split and 24
with bricks; the hand-worked cases of `test_week_brief.py` cover the long session
beside them.

The proof that a week with no brief is as before: 3,000 drawn weeks answered by
`build_week` and by `ceiling.heaviest` with no brief and with an empty one,
compared with `main` at `636223d`, byte for byte, with the builder's piece
(`3ff3e51`).

**Added in step 13 of stage 3** (2026-12-08): the property listed at the top, a
command applied and then undone restoring the previous plan exactly, at the pure
level of the commands (12.4, "Undo as built"), in
`backend/tests/editing/test_revert_properties.py`. In `backend/tests/strategies.py`,
`taken_changes` draws `edit_cases` first, its own commands set aside so its
examples do not move, then one command the week's options offer (a listed kind of
a listed session with arguments from the options, or an add when the options allow
one), and at times a second for a session stored before the change, kept when the
two sent as one list are applied; a command that changes nothing is drawn again,
up to three in all. Only a week that offers nothing to change is set aside.
`revert_cases` draws a change of `taken_changes`, then the day the revert is asked
on, most often the change's own day, else from three days before the week to three
days after it, and whether the revert names the change or an id no change has. The
drawing of a command from the options (`session_command`, `addable`,
`add_command`) is shared with the options' properties
(`test_options_properties.py`), which draw as they drew before. The properties:

- a change applied and then reverted on the same day leaves every session that was
  stored before exactly as it was, and every session the change added deleted, its
  other fields as the change left it (a ruling approved with the plan: no row is
  ever removed, so "the previous plan exactly" is read so);
- the revert reverted leaves the week as the change left it;
- `takes_revert` answers a change's case exactly when `apply` refuses its revert,
  and None exactly when it applies it, on any day drawn, an unknown id refused as
  `no_such_change`;
- a revert command and a change's `before` and `after` read back from their stored
  forms as they were.

A list of more than two commands is not drawn: tests by hand hold longer ones
(`backend/tests/editing/test_commands.py`, `test_history.py`). The first form of
these properties (`17956ed`) drew from `edit_cases` alone and discarded about nine
tenths of what it drew, a list `apply` refuses storing no change, and the file took
close to five minutes; drawn from the options since `45c06e6`, the four set aside
4, 38, 37 and 18 examples for each 100 that pass, and the file takes about thirty
seconds, as measured by the orchestrating session.

Later: every property listed at the top is now built. Every invariant holding, no
session outside a window, the same plan from the same inputs and the infeasibility
report are held for the week by the properties above, and a command undone by the
properties of step 13 of stage 3, at the pure level; the store's revert is held by
tests by hand (`backend/tests/editing/test_store.py`).

### 11.3 Reference weeks

For each methodology, a few fixed athletes (for example: beginner on 6 hours,
intermediate on 10, single-sport cyclist) have a generated week that a human has
reviewed. These are stored as fixtures. A test compares fresh output with the fixture;
a difference fails the build until the fixture is updated on purpose, with the reason
in the commit message.

**Built so far** (step 10 of stage 2, decided by the athlete on 2026-12-03): one
made-up cyclist on the Polarized file, with three reference weeks; since step 9 of
stage 3 a made-up triathlete beside it, since the brick step of stage 3 the
triathlete with a brick, and since step 18 of stage 3 the cyclist and the
triathlete on the Pyramidal file: five athletes, three on the Polarized file and
two on the Pyramidal file (below). That stays short of the aim above, a few
athletes for each methodology. The code is `backend/tests/planner/reference.py`,
which builds every plan by the same steps and code. Which file an athlete is
planned with is `Athlete.file`, the Polarized file by default, read through
`methodology_of`.

- **The cyclist**, all of it made up: an FTP of 250 W and an LTHR of 160 bpm; windows
  for any sport, none on Monday, 06:00 to 07:30 on Tuesday, Wednesday and Thursday,
  06:00 to 07:00 on Friday, 07:00 to 12:00 on Saturday and 07:00 to 10:00 on Sunday;
  at most 2 sessions a day and 10 hours a week; the long ride on Saturday, Monday to
  rest, easy rides outdoors; short intervals at level 2, the third, and long
  intervals at level 1, the second; an A event on Sunday 28 March 2027, with the
  plan starting on Monday 4 January 2027; a load of 350 for the last build week
  before the plan and a fitness of 50 on the day before it.
- **The plan** is built in order by the code that exists, and `reference.py` works
  out no number of its own: the ceilings from the weekly template (10.2); the
  outline with them, 12 weeks; then each week by `build_week`, with the template's
  windows on its planned days, the same snapshot and levels every week, the week
  built just before it as its week before, and as fitness before it the one the
  outline carries to it, from the outline's targets and not from what the weeks
  before came out as (a ruling).
- **The three weeks** are a build week, a recovery week and the event's week, with
  the event on a Sunday (decided by the athlete on 2026-12-03). Which ones is a
  ruling: the last build week of the build phase that a recovery week follows
  (Monday 8 February 2027), that recovery week (15 February), and the event's week
  (22 March), which plans the six days before the Sunday.
- **The fixture** is `backend/tests/planner/reference_weeks.json`: for each week its
  outline week, ceiling, fitness before, load, `limited_by`, `above_target`, time in
  each zone, and every session with its steps, nothing rounded. A test builds the
  plan anew and compares, strings and whole numbers exactly and floats within 1e-9,
  keys in the same order; a difference fails the build until the fixture is made
  anew on purpose, with the reason in the commit message. Another test holds that
  each of the three weeks passes the checks of 11.1 in the context it was built in.
- **Made anew and read**, from `backend/`: `uv run python -m tests.planner.reference
  --write` writes the fixture anew, and `--show` prints the three weeks for a
  person to read, every session with its steps in watts or beats per minute, and
  then the whole plan of 12 weeks, a line a week. Since step 9 of stage 3 both
  commands cover both athletes: `--write` writes both fixtures, the cyclist's
  coming out byte for byte as before, and `--show` prints the cyclist character
  for character as before, then the triathlete. Since step 18 of stage 3 they
  cover all five athletes (below).
- **Reviewed by the athlete.** The athlete reviewed the three weeks on 2026-12-03,
  at the review of step 10, and accepted them as they stand (R38). Three things
  pointed out then were left open, with no fix decided: R32, R37 and R40. A change
  to what the builder answers for this cyclist means the athlete reviews the weeks
  again.

**The reference triathlete** (step 9 of stage 3, 2026-12-07; a ruling approved with
the step's plan). Everything about it is invented, nothing taken from a real
athlete:

- the cyclist's FTP of 250 W and LTHR of 160 bpm, a threshold pace of 4:30 per km
  (270 s/km) and a CSS of 1:45 per 100 m (105 s per 100 m);
- the weekly template: Monday none; Tuesday 06:00 to 07:30 for any sport and 18:30
  to 19:30 for the swim only; Wednesday 06:00 to 07:30 for any sport; Thursday as
  Tuesday; Friday 06:00 to 07:00, Saturday 07:00 to 12:00 and Sunday 07:00 to
  10:00, each for any sport;
- at most 2 sessions a day and 12 hours a week; the long ride on Saturday, the long
  run on Wednesday, Monday to rest, easy rides outdoors;
- the bike's key templates at the cyclist's levels, the run's and the swim's at
  their first;
- the cyclist's calendar, so the same 12 weeks, phases and three reference weeks; a
  load of 450 for the last build week before the plan and a fitness of 60 on the
  day before it.

Its plan is built for the bike, the run and the swim, its ceilings too, and no week
of its 12 is refused. Over them the key templates take the cycle's places in turn
(10.2, `key_cycle`). Its fixture is
`backend/tests/planner/reference_triathlon_weeks.json`, which adds each session's
sport, a step against CSS with its `offset` in place of `fraction` and a step by
distance with its `metres`; the cyclist's file gains no key. `--show` prints the
triathlete's weeks with sport, environment, paces as the workout text writes them
(14.3), minutes, and shares by sport beside the 50/30/20 defaults, then its 12
weeks with their key templates. `test_reference_triathlon_weeks.py` holds the
fixture against the plan built anew, every week against the checks of 11.1, the
key cycle of the three sports taken in turn with no place skipped or repeated, the
build week's slots worked out by hand, and what the rules guarantee of days,
windows, sports and hours.

**Reviewed by the athlete.** On 2026-12-07, after the step was built and before it
was pushed, the athlete reviewed the triathlete's three weeks, as `--show` prints
them, with the four observations of the step's record (17) put to them, and
accepted them ("Accepted"; R9). A change to what the builder answers for either
athlete means the athlete reviews that athlete's weeks again.

**The reference triathlete with a brick** (the brick step of stage 3, 2026-12-07; a
ruling approved with the step's plan). She is the triathlete exactly as she is,
with one more preference, a brick of bike then run on Saturday, her long ride's
day, so her calendar and her three reference weeks' Mondays, phases and kinds are
the triathlete's. Her fixture is `backend/tests/planner/reference_brick_weeks.json`,
in the triathlete's form, a leg adding `brick`, its place among the legs; a session
that is no leg writes nothing of it, so the cyclist's and the triathlete's
fixtures come out of `--write` unchanged, which now writes all three. `--show`
prints her after the triathlete, says each leg as a leg and each week the bricks
it left out. `test_reference_brick_weeks.py` holds the fixture against the plan
built anew, every week against the checks of 11.1, and on each week that holds
the brick a ride then a run back to back on Saturday, places 1 and 2, the run
lasting the least of the outdoor easy run rounded up to five minutes; a week
that does not hold it names it in `left_out`. Every one of her three weeks holds
the brick: a 30-minute run starting when the ride ends.

Made anew in the week brief of stage 3 (2026-12-08), on purpose: with no brief a
week holds its bricks every second week, and none in a week with no generated
week before it (decided by the athlete on 2026-12-08, 10.2, "The week brief as
built"), and `reference.py` builds each week with the brief a generated plan's
would have (`week_brief(None, ...)` of her preferences and the week built just
before). So of her twelve weeks, weeks 2, 4, 6, 8, 10 and 12 are asked for the
brick and hold it, and weeks 1, 3, 5, 7, 9 and 11 are asked for none: her build
week (the sixth) and her event week (the twelfth) are unchanged, and her recovery
week (the seventh) lost its brick. `test_reference_brick_weeks.py` holds that
cadence, and a week asked for the brick holds it or names it in `left_out`. The
cyclist's and the triathlete's fixtures came out of `--write` unchanged, and a
fourth reference athlete was not made (rulings approved with the plan). The
athlete reviews her weeks again (`--show`).

**Reviewed by the athlete.** On 2026-12-07 the athlete reviewed her weeks, as
`--show` prints them, and accepted them ("Accept the weeks"; R9). Put to the
athlete with the weeks, and not objected to: the brick's 30-minute run comes out
of the week's other easy running, so each week's load, time and split by sport
are those of the triathlete without the brick; the Saturday ride is `fill`, not
`long`, in 11 of her 12 weeks, by the existing rule that a week's only easy ride
is not called its long one (10.2); and the event's week holds the brick on the
Saturday, the day before the event. Nothing forbids a brick on the day before an
A event; that stays open (R54).

**The reference athletes on Pyramidal** (step 18 of stage 3, 2026-12-08; decided by
the athlete with the step's plan). The cyclist on Pyramidal (`PYRAMIDAL_CYCLIST`)
and the triathlete on Pyramidal (`PYRAMIDAL_TRIATHLETE`) are the cyclist and the
triathlete exactly, the same windows, limits, preferences, thresholds, event,
reference load and fitness, so the same twelve weeks, phases and three reference
weeks, planned with `pyramidal.yaml` (9.6), but for their levels: the cyclist's and
the triathlete's levels name only the Polarized file's templates, so these two name
none, and every key template of the Pyramidal file stands at its first level. Their
fixtures are `backend/tests/planner/reference_pyramidal_weeks.json`, in the
cyclist's form, and `backend/tests/planner/reference_pyramidal_triathlon_weeks.json`,
in the triathlete's. `test_reference_pyramidal_weeks.py` and
`test_reference_pyramidal_triathlon_weeks.py` hold each fixture against the plan
built anew, every week against the checks of 11.1 in the context it was built in,
every key session at its first level, and what the rules guarantee of days,
windows, sports and hours; the triathlete's also holds her key cycle, two rounds of
a template of each sport, taken in turn from its first place. `--write` now writes
five fixtures, the three of the Polarized file byte for byte as before, and
`--show` prints the five athletes, the two on Pyramidal last. No week of either
plan is refused. A change to what the builder answers for them on the Pyramidal
file means the athlete reviews their weeks again.

**Reviewed by the athlete.** On 2026-12-08 the athlete looked at both plans on
Pyramidal, as `--show` prints them, and accepted them ("Accept the weeks"; R9).

### 11.4 Conformance in the product

The same checks run on real plans and on completed training. The Calendar week summary
and the Statistics screen show actual distribution against target, so the athlete sees
whether the executed training, not only the plan, followed the methodology.
Since step 12 of stage 2 the Calendar's week shows the planned distribution against
the target (4.1); the executed one is not shown against it yet.

---

## 12. Plan editing and history

### 12.1 One path for every change

Manual edits, chat requests and the weekly adaptation all change the plan the same
way: by submitting **commands**. Nothing writes to planned sessions directly.

| Command | Effect |
|---|---|
| `MoveSession` | Change date, window or start time |
| `SwapSessions` | Exchange two sessions' slots |
| `ReplaceSession` | Use a different template |
| `ResizeSession` | Change duration |
| `ChangeLevel` | Move the template level up or down |
| `SkipSession` | Mark as not to be done; keeps the record |
| `AddSession` / `DeleteSession` | |
| `LockSession` / `UnlockSession` | Protect from, or expose to, the engine |
| `RevertChange` | Set every session of a stored change back to how it was before it (built in step 13 of stage 3, 12.4) |
| `RegenerateWeek` | Rebuild a week around its locked sessions |
| `ApplyThreshold` | Accept a proposed threshold and recompute future targets |

What stands for thresholds until `ApplyThreshold` (step 14 of stage 3):

- Confirming a threshold is `POST /athlete/thresholds` (16), whatever the source of
  the value.
- A value typed or taken from Intervals.icu changes targets as much as a proposed
  one. So `ApplyThreshold` will have to cover any confirmation, not only that of a
  proposal.
- An FTP confirmed after a week was generated leaves that week's targets as they
  were, Planning says so, and generating again replaces the week while it has not
  begun (decided by the athlete on 2026-12-04, step 11 of stage 2; 4.2). No
  command applies a threshold either: since step 11 of stage 3 a session added or
  replaced is made with the thresholds the week was made with, the snapshot of the
  plan's copy of its inputs, not the ones in force now (decided by the athlete on
  2026-12-07, step 11 of stage 3), and so is one resized or set to another level
  (a ruling of step 11 of stage 3). So an LTHR confirmed later leaves the week as
  it was too. Planning says so when, on any day of the plan's generated week,
  Monday to Sunday, the FTP or the LTHR that holds by what is confirmed now is not
  the one the plan was made with, one appearing where the plan had none included
  (`thresholds_changed`, a ruling of step 11, to review). So a value confirmed
  while the week runs counts, and one that holds only from the Monday after does
  not. Nothing changes the week by itself.

What stands for Generate (step 11 of stage 2, and still since the commands of
step 11 of stage 3): Generate is not a command, and nothing records it in
`plan_change`. Generating a week again writes a new plan and changes no row of the
earlier one, the edits of its sessions included (6, 10.2). A planned week that has
begun is refused instead of generated again (10.2), and since step 11 of stage 3
so is a week that holds a locked session, until `RegenerateWeek` rebuilds a week
around its locked sessions (step 14; decided by the athlete on 2026-12-07, step 11
of stage 3; 10.2, R57). That a week can be replaced at all before stage 3, after a
confirmation on the screen, reads "edits nothing before stage 3" (17, Planning)
loosely: a ruling of step 11, to review, for a choice the athlete made on
2026-12-04.

What was published of a planned session (6, 14.2) is not part of the plan: since
step 13 of stage 2 the publisher alone writes those five columns, and it writes
nothing else of a session. A command never sets them (step 11 of stage 3).

What stands for the week brief (the week brief of stage 3, 2026-12-08; 10.2, "The
week brief as built"): a brief is an input to Generate, not a command, and an
edit reads none. A week that holds a locked session is not generated again from a
changed brief (`HOLDS_LOCKED`, R57), nor one that has begun (`ALREADY_BEGUN`),
until `RegenerateWeek` (step 14). The sports by day narrow only the windows
Generate builds with: an edit by hand is judged against the real windows, the
weekly template's and the single days', as before (a ruling approved with the
plan; R63). A level set by hand, as one set in a brief, carries to the next week's
Generate through the levels last planned (R33).

### 12.2 Preview, confirm, apply

1. **Preview.** The command runs against a copy of the plan. The result is a diff:
   sessions before and after, week load and hours, intensity distribution, projected
   fitness and form, and the list of violated invariants with plain explanations.
2. **Confirm.** The athlete accepts or cancels. Confirmation is always a user action
   in the interface. The chat layer cannot confirm (section 15).
3. **Apply.** The plan is updated in one transaction, a `plan_change` row records the
   command, actor, snapshots and violations, and affected sessions are queued for
   republishing.

### 12.3 Manual sessions and the engine

- A session changed by the athlete gets `origin = manual` and is **locked**.
- The engine and the weekly adaptation never modify or remove a locked session. They
  plan around it.
- A locked session that breaks a rule keeps its warning visible on the Calendar and
  in the week summary.
- Unlocking hands the session back to the engine.

**Commands as built** (step 11 of stage 3, 2026-12-07). The athlete approved the
step's plan as written on 2026-12-07 ("Approve as written") with seven decisions,
marked "decided by the athlete on 2026-12-07"; a point marked "a ruling approved
with the plan" is the step's planner's and was approved with it, and one marked "a
ruling" was made while building and stays a ruling of step 11 of stage 3. The step
built the server side alone: no screen (step 12, built since: 4.1, 4.2, and "The
editor's reading as built", below), no history list and no undo (step 13, built
since: 4.2, "The history as built", and 12.4, "Undo as built"), no
`RegenerateWeek` and no `ApplyThreshold` (step 14). The commands
(`app/editing/commands.py`), the preview and its token (`app/editing/preview.py`)
and the stored shapes of a change (`app/editing/stored.py`) are pure functions,
with no table, no clock and no client. `app/editing/store.py` reads their inputs
from the tables, through the functions Generate reads with, and writes what they
answer; it writes none of their rules again. The routes are in 16, the tables in
6.

- **The seven decisions** (decided by the athlete on 2026-12-07, step 11 of stage
  3):
  1. A command changes the stored `planned_session` rows of the newest plan of its
     week in place, and a session keeps its id, so its event on the calendar is
     updated, not deleted and created. A `plan_change` row keeps every touched
     session as it was before and after. This reverses "a stored plan is never
     changed" for edits only: Generate still stores a new plan and changes nothing
     of an earlier one, and no row of the plan's tables is ever deleted.
  2. Editable are the sessions of the newest plan of a generated week, on days from
     today on, the athlete's day. A move or a swap stays inside the session's own
     week.
  3. A broken rule warns and never blocks: the preview lists the validator's
     violations before and after, and the change is stored with the violations
     after it. Only what cannot be at all is refused, with a fixed sentence that
     holds no number and nothing of the athlete's.
  4. A skipped session is kept and marked, left out of the week's sums and of what
     next week's Generate reads. A deleted session is shown nowhere and its row
     stays. The event of either is removed at the next publish (14.2).
  5. A change by hand makes the session's origin `manual` and locks it. Until step
     14, Generate again refuses a week that holds a locked session (10.2).
  6. An edit sends nothing to Intervals.icu. The publish status counts it at once;
     the next publish updates or removes the event (14.2).
  7. A session added or replaced is made with the thresholds the week was made
     with, the snapshot of the plan's copy of its inputs, not the ones in force now.
- **One change** is a list of commands applied in order, each to what the ones
  before it left, and is recorded as one `plan_change` row (a ruling approved with
  the plan). The first command that cannot be applied refuses the whole list, and
  nothing is written. A list that leaves every session as it was and adds none is
  refused as `changes_nothing`, and so is an empty list (rulings); the routes take
  at least one command, and an empty list is the framework's own 422 there (16).
- **What can be edited** (decided by the athlete on 2026-12-07). A command names a
  session by its id. Only a session stored before the change can be named: one
  added by a command has no id yet, and a later command of the same list cannot
  name it (a ruling). A deleted session is not found. A skipped session takes only
  `DeleteSession` (a ruling): no other command brings it back. Undo does, built
  in step 13 of stage 3: the revert of the change that skipped it sets it back to
  how it was (12.4, "Undo as built"). `RegenerateWeek` and `ApplyThreshold` are
  step 14's.
- **The ten commands** of step 11 (a ruling approved with the plan; an eleventh,
  `RevertChange`, came with step 13 of stage 3, below and 12.4): `MoveSession`,
  `SwapSessions`, `ReplaceSession`, `ResizeSession` (easy sessions only, a ruling
  approved with the plan), `ChangeLevel` (a key session with levels; it sets that
  session's level alone, a ruling approved with the plan), `SkipSession`,
  `AddSession`, `DeleteSession`, `LockSession` and `UnlockSession`. Each refuses at
  its first check that fails, in the order below, which the tests hold (the order
  is a ruling). What every command that names a session checks first: a session of
  the week with that id that is not deleted (`no_such_session`), not skipped
  (`skipped_session`; `DeleteSession` takes a skipped one), on a day that is not
  before today (`past_session`). A day: inside the session's week
  (`outside_the_week`), not before today (`past_day`). A template: a key or easy
  template of the week's phase in the plan's methodology file
  (`no_such_template`), of a sport the plan plans (`sport_not_planned`), that the
  plan's snapshot can resolve (`can_resolve`, `no_threshold`). A length: a whole
  number of minutes from one minute to a day of 24 hours, both included
  (`not_a_length`, a ruling).
  - `MoveSession` (session, day, start): the session, the day; it sets the day and
    the start.
  - `SwapSessions` (one, other): each session, then `same_session` when the two
    are one; the two exchange their days, starts and places in a brick (a ruling).
  - `ReplaceSession` (session, template, level or none): the session, the
    template. For a key template, a level asked of a template with no levels is
    `no_levels` and one outside its levels `no_such_level`, and with none asked it
    takes its first (a ruling); for an easy template any level asked is
    `no_levels`. A key session is made at its level; an easy one keeps the old
    length, and is the long session only when the old one was and is of the same
    sport (a ruling). It keeps the day, the start and the place in a brick, and
    takes the new template's name as its title.
  - `ResizeSession` (session, seconds): the session, then `key_length` for a key
    session, the length, `no_such_template` when its template is no longer an easy
    template of the phase, and `no_threshold`. It is made again from its template at
    the new length, keeping its day, start, place in a brick, long flag and title
    (a ruling).
  - `ChangeLevel` (session, level): the session, then `no_levels` for a session
    that is not key, `no_such_template` when its template is no longer a key
    template of the phase, `no_levels` when the template has no levels,
    `no_such_level`, and `no_threshold`. It is made again from its template at that
    level, keeping its day, start, place in a brick and title (a ruling).
  - `SkipSession`, `DeleteSession`, `LockSession` and `UnlockSession` (session):
    the session; they set the status to `skipped` or `deleted`, or the lock on or
    off, and change nothing else, its origin included (a ruling).
  - `AddSession` (day, start, template, level or none, seconds or none): the day,
    the template; for a key template, a length sent is `key_length`, then its level
    as for a replace; for an easy one, a level sent is `no_levels`, then the
    length. It is made on no brick and not as the long session, `manual`, locked
    and planned, its title the template's name.

  The sentences (`SENTENCES`), each with no number, nothing of the athlete's and no
  full stop (the sentence of `changes_nothing` is a ruling): `no_such_session`
  "There is no such session in this week", `skipped_session` "A skipped session is
  not changed", `past_session` "A session of a day that has passed is not changed",
  `outside_the_week` "A session stays in its own week", `past_day` "A session is not
  moved to a day that has passed", `same_session` "A session is not swapped with
  itself", `no_such_template` "This week's methodology has no such template",
  `sport_not_planned` "That sport is not in this week's plan", `no_threshold` "The
  thresholds this week was made with cannot make that session", `no_levels` "That
  template has no levels", `no_such_level` "That template has no such level",
  `key_length` "A key session's length follows its level", `not_a_length` "A session
  lasts a whole number of minutes, within one day" and `changes_nothing` "This
  change leaves the week as it was".
- **The eleventh command**, `RevertChange` (change), built in step 13 of stage 3
  (rulings approved with the plan of that step; 12.4, "Undo as built"): the revert
  of a stored change of the week's current plan, named by its id. It stands alone
  in its list; it sets every session of the change back to exactly what the
  change's `before` holds, origin, lock and status included, and deletes every
  session the change added; it makes nothing anew and makes no session `manual`
  or locked. Its four refusals come after `not_a_length` and before
  `changes_nothing` in the order of checks: `revert_not_alone`, `no_such_change`,
  `already_as_before` and `past_change`, with their sentences in 12.4. What the
  commands are applied in (`Editing`) holds, since that step, the plan's stored
  changes by id (`changes`), which only a revert reads.
- **Changed by hand** (decided by the athlete on 2026-12-07): a session moved,
  swapped, replaced, resized or set to another level becomes `manual` and locked,
  and an added session is `manual` and locked. Skipping, deleting, locking and
  unlocking change only their own field and make no session manual (a ruling).
- **How a session is made**: by the planner's own `key_session`, `fill_session`,
  `can_resolve` and `title_of`, from the methodology file the plan was made with
  and the snapshot of the plan's copy (decision 7), so its steps, targets, zones
  and planned load are worked out as Generate's are (8.5, 10.2). Whether the edited
  week breaks a rule is the validator's alone (11.1).
- **What a change is judged against** (a ruling approved with the plan): the
  methodology file the plan was made with, the week's phase merged (9.2), and what
  is stored now, read as Generate reads it for this week today, not as the plan's
  copy holds it: each day's windows from the weekly template, the single days of
  all seven days of the week, those that have passed included (`overrides_between`,
  a ruling), and the day a B or C event closes from the event in force today
  (`event_and_closed`); the limits as stored; the fitness and the fatigue of the
  day before the week, of the plan's sports, read and carried as Generate reads
  the fitness (`fitness_before`, `fatigue_before`, with `fatigue_by_sport`,
  `fatigue_of` and `fatigue_carried`); the sessions that stand of the week before
  (`week_before`); the week's planned days as stored; and the plan's sports. When
  no methodology is installed under the plan's id, or the installed one has
  another hash, every command is refused (`FILE_CHANGED`, below; a ruling approved
  with the plan). There is no gate on what Generate still misses: a sync too old,
  or an input removed since, does not stop an edit (a ruling).
- **The preview** (12.2) applies the commands, writes nothing and takes no lock,
  and answers the week before the change and after it. Each side lists the
  sessions not deleted, a skipped one among them, by day, start and then the order
  given, and works out from the sessions that stand alone: the load (`math.fsum`),
  the seconds, and each of the plan's sports with its seconds, load and share, a
  sport with nothing standing at zeros, as `GET /plan/weeks` does (a ruling); the
  seconds in each zone, and their shares against the phase's distribution by
  `shares_against`, as the Calendar does (none in a week of no planned time); the
  fitness, the fatigue and the form of the week's Sunday; and `validate_week`'s
  violations. Fitness and fatigue are stepped from those of the day before the
  week a day at a time over the seven days by `averaged` (8.6), each day with the
  `math.fsum` of the planned loads of its sessions that stand; a planned session
  has no share of its load kept out of fitness, so the whole load goes into both
  (a ruling); form is fitness minus fatigue of the same day, as the daily series
  has it (a ruling). The projection steps planned load over all seven days,
  whatever of the week was already done (a ruling, R59). A violation after the
  change is new when no violation before it has the same invariant, case and
  where, never by what it measured (a ruling).
- **The token** ties an apply to the preview the athlete saw (a ruling approved
  with the plan). It is the SHA-256, in 64 lowercase hex characters, of JSON
  written as `sent_hash` writes an event (keys sorted, no spare whitespace,
  characters outside ASCII as they are, UTF-8; 14.2) of the plan's id, the id of
  its newest change or null, every session after the change in the order given,
  deleted ones included, in the form a change stores it (`held_to_json`: its id,
  null for one added, day, start, title, origin, lock, status and its stored form:
  sport, environment, template, level, key flag, reason, category, steps, load,
  snapshot and place in a brick), and every violation after the change in the
  validator's order, its invariant, case and where (rulings). No number a
  violation measured, no fitness and no sum goes into it, so it holds while only
  the training done moves, except when the fitness makes or removes a violation,
  such as a ramp, when it moves with it (a ruling). An apply whose token is not the
  one the week gives now is refused (`NOT_AS_PREVIEWED`): another change applied
  since, a session changed, or a window or the fitness changed so that other
  rules are broken or the same ones elsewhere.
- **Apply**, in one transaction: it holds the athlete's row first
  (`lock_athlete`), as Generate does, and takes no sync lock. It refuses a week
  not generated (`NOT_GENERATED`); then, when the plan's newest change has the
  token sent and the same commands, that change is the answer and nothing is
  written, so the same apply sent twice stores one change (a ruling approved with
  the plan; known by the newest change's token and commands, a ruling). Since
  `FILE_CHANGED` is checked after that, a repeated apply is answered even if the
  file changed since (a ruling). Otherwise it works the change out again as its
  preview did, and refuses, having written nothing, with `FILE_CHANGED`, a
  command's refusal, or `NOT_AS_PREVIEWED`. Written: each stored session the
  commands changed, in place, only where its session differs from what was read
  (a ruling), by the columns Generate writes (`row_values` in
  `app/planner/store.py`) and its origin, lock and status, its id, its week and
  its five published columns untouched; each session added as a new row of the
  plan's generated week, in the order added, its UUIDv7 made by the application
  when it is written (a ruling); and one `plan_change` row with the athlete, the
  plan, the time, the commands, the touched sessions before and after (the added
  ones with their new ids), the violations after with whether each is new, and
  the token (6). No row is deleted and nothing is sent.
- **The store's refusals**, each a fixed sentence, a 409 on the routes, without
  its full stop, where a command's refusal is a 422 (a ruling): `NOT_GENERATED`
  "That week has not been generated." when no plan generated the week, a day that
  is no Monday included; `FILE_CHANGED` "This week was made with a methodology
  file that is no longer installed. It cannot be edited." (R58); and
  `NOT_AS_PREVIEWED` "The week is no longer as it was previewed. Preview the change
  again.", for an apply alone.
- **What was left.** No screen: the week editor, the impact panel, the warnings and
  the Calendar's mark were step 12's, built on 2026-12-08 (4.1, 4.2, below). No
  history list, no undo and no revert, and no `reverted_by` (step 13): the history,
  undo and revert were built in step 13 of stage 3 on 2026-12-08 (4.2, "The
  history as built"; 12.4, "Undo as built"), and `reverted_by` is not built and
  will not be (6). No actor
  but the athlete: the engine's and the chat's changes come with their stages.
  `RegenerateWeek` and `ApplyThreshold` are step 14's, and until then Generate
  again refuses a week that holds a locked session (R57). A level set by hand does
  not carry to the next week, since Generate gives no levels (R33); since the week
  brief of stage 3 it does, through the levels last planned (10.2, "The week brief
  as built"). A skipped session comes back only by undo, built in step 13 of stage
  3 (12.4, "Undo as built").

**The editor's reading as built** (step 12 of stage 3, 2026-12-08; the screens in
4.1 and 4.2, the routes in 16). What the editor offers, the marks of a preview and
a week's warnings are worked out on the server, so the screen decides nothing by a
date, a status or a key flag (a ruling approved with the plan).

- **The options** (`options` in `app/editing/options.py`, a ruling approved with
  the plan) are a pure function, with no table, no clock and no client, of every
  stored session of the week (`Held`, deleted ones included, as `apply` takes
  them), what the commands are applied in (`Editing`) and each day's windows as
  stored now. They answer each of the week's seven days, open when it is not
  before today, with its windows; each listed session with the kinds of command it
  takes now, in the order of the table above; the templates a replace or an add
  may name; and whether a session can be added (a day is open and there is a
  template). Each condition is the commands' own first check, asked of the
  commands themselves (`_Applying`): a delete when the session is not past; a
  move, a replace and a skip when it is not skipped and not past; a swap when,
  besides, another listed session is neither; a lock when, besides, it is not
  locked, an unlock when it is; a resize when, besides, it is not key, its
  template is still an easy template of the week's phase and the plan's snapshot
  can make it; a change of level when, besides, it is key and its template is
  still a key template of the phase with levels that the snapshot can make. A
  template is offered when the commands' check of a template named by its id finds
  it: a key or easy template of the week's phase of a sport the plan plans that
  the snapshot can make, keys first and then easy ones, each in the file's order.
  A property holds the two together (`tests/editing/test_options_properties.py`):
  for every listed session of a drawn week, a kind listed, sent alone with
  arguments taken from the options, is applied, and a kind not listed is refused;
  a session added from the options is applied. So no second place decides what a
  session takes. An easy session's lengths, for a resize and for an easy template
  of an add, are `lengths_of`: from the template's least rounded up to the week
  builder's step (`STEP` in `app/planner/fill.py`, five minutes) to its most
  rounded down to it, one step apart, by the builder's own rounding; the screen
  offers these and types no length, though a command takes any whole number of
  minutes (a ruling approved with the plan; R83). How many levels a key template
  has is given; its length follows its level.
- **`GET /commands/options`** (16) reads the week as the commands read it
  (`read_week` in `app/editing/store.py`), writes nothing and takes no lock. A
  week whose methodology file is not installed as it was answers `refused` with
  `FILE_CHANGED`'s sentence and nothing to offer, so the screen says in place why
  the week takes no edit; no athlete and a week not generated are the commands'
  409s.
- **What a change touches** (`changed` in `app/editing/preview.py`, a ruling
  approved with the plan): a preview marks each session of each side. Before the
  change, a session it moves, alters or takes away; after it, one it adds or
  alters. A session is touched when it has no id (added), when the other side
  lists none of its id (deleted), or when the one of its id differs in any field
  of its stored form (`held_to_json`). The mark is worked out when the preview is
  answered and is not part of the token, which is as in step 11, so no preview
  open in a browser is refused for it.
- **Warnings.** A generated week's warnings are the violations stored with its
  plan's newest change (6), in their stored order, none when the plan has no
  change; they are not judged again when read (a ruling approved with the plan;
  R80). `store.warnings_of` reads them for every plan of a period in one query
  (the newest change by `made_at`, then the greater id, as the editing store
  reads it); it lives in `app/planner/store.py` because the editing store imports
  that store, and is read into `GeneratedWeek.warnings`. A session is `warned`
  when a warning names its day and its start, matched on the server (`warned` in
  `app/api/planned.py`): a violation of a session, or of a step of it, has the
  session's day and start for its place, and one of the whole week or of a day
  names no session; two sessions of a day that start at the same time are both
  named. On a side of a preview a session is warned by that side's own violations,
  so the week after the change is marked as it will be stored (a ruling of step 12
  of stage 3). A violation goes out as `EditViolation`, which lives in
  `app/api/planned.py` because the commands' routes read that module and the
  plan's, and the plan's and the Calendar's routes now answer it too.
- **Generate again of an edited week** makes it anew even from the same inputs
  (decided by the athlete on 2026-12-08, step 12 of stage 3; 10.2, "An edited
  week").

### 12.4 Undo

Every change can be reverted from the History list. Reverting is itself a recorded
change, so history is never rewritten. Reverting an old change that later changes
depend on shows a preview like any other command.

**Undo as built** (step 13 of stage 3, 2026-12-08; the screen in 4.2, "The history
as built", the route in 16). The athlete approved the step's plan as written on
2026-12-08 ("Approve as written") with four picks, the fourth being who plans and
writes (Fable orchestrating and checking, the subagents Opus at medium effort); a
point marked "a ruling approved with the plan" is the step's planner's and was
approved with it, and one marked "a ruling of step 13 of stage 3" was made while
building. The revert is pure (`app/editing/commands.py`, `app/editing/history.py`),
with no table, no clock and no client; `app/editing/store.py` reads its inputs and
stores what it answers, as for any change (12.1, "Commands as built"). No
migration.

- **The three picks** (decided by the athlete on 2026-12-08, step 13 of stage 3):
  1. Reverting an older change is allowed when later changes also changed its
     sessions: every session of the change goes back to how it was before that
     change, so what later changes did to those same sessions is lost with it. The
     history says so on that entry, and the preview shows the week now and after
     like any change (R101).
  2. The history of a week lists every change of the week's current plan, newest
     first, and, to read only, each earlier plan of that week with the changes it
     had. Only the current plan's changes can be reverted.
  3. A change that reaches a day that has passed is not reverted, whole, and the
     entry says why (R102).
- **What a revert does** (a ruling approved with the plan). `RevertChange`, the
  eleventh command, names a stored change of the week's current plan by its id.
  What the commands read of a change is `Change`: its `before`, every stored
  session it touched as it was, and its `after`, the same sessions in the same
  order as they became, then each session it added with the id its row was stored
  with. `change_of` makes it from a week's sessions before and after a change, and
  `change_from_json` reads it back from its two columns. `Editing` holds the plan's
  stored changes by id (`changes`) in a copy that cannot change, and a revert reads
  nothing else. Every session of the change's `before` is to become exactly that
  held value, every field, its origin, lock and status included; every session it
  added keeps every field and is to become `deleted`. Only the sessions not already
  so are set; nothing is made anew from a template, a snapshot or a threshold, and
  no session is made `manual` or locked by a revert. So a change applied and then
  reverted leaves every session stored before it exactly as it was, and every
  session it added deleted (11.2). A session a stored change names that the week
  does not hold is a fault of the caller, not a refusal, and raises: no row of a
  week is ever deleted.
- **Its refusals**, in this order, after `not_a_length` and before
  `changes_nothing` among the commands' cases (12.1), each a fixed sentence of
  `SENTENCES` with no number, nothing of the athlete's and no full stop (rulings
  approved with the plan): `revert_not_alone` "A change is reverted on its own",
  a list holding a revert and any other command, a second revert included, checked
  before any command is applied, at the index of the first revert;
  `no_such_change` "There is no such change of this week", an id that is no change
  of the week's current plan, an earlier plan's included; `already_as_before` "The
  sessions of that change are already as they were before it", when it would set
  no session, so a revert alone never reaches `changes_nothing`; and `past_change`
  "A change that reaches a day that has passed is not reverted", when a session it
  would set is on a day before today now, or would be put back on one. On the
  routes each is a 422 with its sentence (16). The store's refusals hold for a
  revert as for any change: `NOT_GENERATED`, `FILE_CHANGED` and, at an apply,
  `NOT_AS_PREVIEWED` (12.1).
- **A revert is a change** (a ruling approved with the plan). It goes through
  `POST /commands/preview` and `POST /commands/apply` like the other ten: the same
  preview, the same token, one `plan_change` row whose `commands` hold the one
  `revert_change`, and the same apply sent twice stores one change. There is no
  route of its own. It is stored by the same path as any change: `apply_change`
  works out what it stores by the commands' `change_of`, which gives byte for byte
  what the store wrote before the step, the rows it sets back written in place and
  their five published columns untouched. A revert can itself be reverted, which is
  redo; undo is the revert of the newest change.
- **What the history works out** (`app/editing/history.py`), from the stored
  changes and the week's sessions now, and nothing a second way. `reverts` is the
  change a stored list of one revert names. A change is `reverted` when a revert of
  it stands, a later change that reverts it and is not itself reverted, worked out
  from the newest back; no column says so (a ruling approved with the plan; 6).
  `changed_later` says whether some session of the change's `after` is not now what
  that `after` holds, so that a revert of it would undo a later change's work on
  that session too (pick 1). It is also true of a change whose own revert set its
  sessions back, which is why the screen says its sentence only beside a revert
  offered (a ruling of step 13 of stage 3; 4.2). Whether a change takes a revert now
  is asked of the command itself (`takes_revert`: `[RevertChange(id)]` applied to
  the week, None when it is applied, else its case), never decided a second way; a
  test holds the route against the preview, every change of a week taking a revert
  exactly when the preview of its revert answers, and otherwise answering the
  preview's own 422 sentence (`tests/api/test_changes.py`).
- **The history's read** (`read_history` in `app/editing/store.py`) writes nothing
  and takes no lock. It answers every plan that generated the week, newest first
  (`store.plans_of_week`, in the order of `newest_plan_of_week`), each with its
  changes newest first, in four queries whatever their number: the plans, their
  generated weeks, their changes and the current week's sessions. A plan's changes
  are read by one reader (`_changes_of`, oldest first by `made_at` and then id, so
  the last is the newest, as `read_week` and the apply read it). An earlier plan is
  read only: its changes take no revert, say no later change and are not the
  newest. A revert names a change of its own plan, the only ones it reads, and one
  not found there raises; an entry's kinds are the stored `type` of each command
  (rulings of step 13 of stage 3). A week whose methodology file is no longer
  installed as it was still has its history read, since reading stored sessions
  back needs no file: it is answered once for the week (`refused`), whether a later
  change touched a change's sessions is still worked out, and no change takes a
  revert. A week no plan generated is `NOT_GENERATED`.
- **Two things narrower than the plan** (rulings of step 13 of stage 3). An instant
  of the history, `made_at` of a plan, of a change and of the change a revert
  reverts, goes out as the stored instant, as every other instant of the API does
  (`published_at`, `last_published_at`), and the screen writes it with
  `formatDateTime`, in the viewer's own time zone, as the Publish block writes its
  instant; the plan as approved said "on the athlete's clock", so the history's
  times are on the clock of the browser that shows them, the same unless the
  athlete looks from a device set to another zone. A session of the history is
  described by `session_fields` alone, with no other session of its day and no
  warning's place, so it carries no brick's place and no "Breaks a rule" mark; the
  plan as approved said "as the impact panel shows a session", and the impact panel
  shows both (R105).
- **What is published.** A revert sends nothing to Intervals.icu, as no edit does.
  The publish status counts it at once, and the next Publish carries it out (14.2):
  a session set back keeps its id, so its event is updated under the same
  `external_id` when its hash differs; a skipped or deleted session set back to
  planned is sent again when a Publish removed its event meanwhile, and otherwise
  keeps it; and a session an add made, once its revert deletes it, has its event
  removed if it was published.
- **What it means for `edited`.** Origin, lock and status come back with a revert.
  So a week whose every change was undone, when the changes moved, swapped,
  resized, replaced, set a level, skipped, locked or deleted its sessions, is no
  longer "changed by hand" (`GeneratedWeek.edited`, 10.2). A session a change added
  stays stored after its revert, deleted and `manual`, so that week still counts as
  changed by hand (a test holds it, `tests/editing/test_store.py`), and Generate
  again makes it anew (R103). Its warnings are those stored with its newest change,
  the last revert, where a week never changed shows none (R80, R103).
- **What was left.** No "why" is stored for a change made by hand, so the history
  gives none (R105). Only this week's and next week's history is on a screen,
  since it is on Planning alone; the route answers any generated week (R104).
  `RegenerateWeek` and `ApplyThreshold` are step 14's. The engine's and the chat's
  changes come with their stages. The coach's prompt
  (`backend/app/chat/prompts/coach.md`, lane A's file, at its ceiling of words)
  does not name Undo and Revert: said here, not changed by this step.

---

## 13. Weekly adaptation

### 13.1 Matching planned with completed

A completed activity matches a planned session when the sport is the same, the local
date is the same (or adjacent, if the planned day has no other candidate), and the
start times are the closest pair. Each match gets a class:

| Class | Rule (defaults) |
|---|---|
| Done as planned | Duration and load both within 80–120% of planned |
| Partial | Either below 80% |
| Exceeded | Either above 120% |
| Missed | No match by the end of the next day |
| Unplanned | Activity with no planned session |

For key sessions, compliance also measures the share of work-step time spent inside
the target range.

### 13.2 Rules

The adaptation job runs at the end of each week and produces commands, which go
through the same preview as any edit. In v1 the athlete confirms the adaptation as a
whole from the report.

| Situation | Response |
|---|---|
| Key session missed | Reschedule once within the week if spacing rules allow; otherwise drop it. Never stack missed sessions |
| Week's load below 85% of target | Next week's target is built from completed load. No catching up |
| Week's load above 115% of target | Hold progression for one week |
| Key session partial or over the HR ceiling | Template level holds |
| Key session done as planned the required number of times | Template level advances |
| Readiness red | Next key session becomes low intensity or moves 24–48 hours later |
| Readiness amber | Plan unchanged; flag shown |
| A threshold proposal stands | Name it in the report |
| Day marked unavailable | Replan the remaining days of the week |
| Locked session present | Plan around it |

A threshold proposal is not created by this job. It is worked out whenever it is
read (8.2), so it is there as soon as the rides that raise it are. The report names a
proposal that stands, and confirming the adaptation as a whole never confirms a
threshold: that is always the athlete's own confirmation (3.1).

### 13.3 Report

Each run stores a report: what was planned, what was done, each change made and the
rule that caused it. The report appears on the Planning screen. In stage 4 the chat
layer summarizes it in plain language, using only the report's content.

---

## 14. Publishing and destinations

### 14.1 One writer, one target

The application writes planned workouts to **one** place: the Intervals.icu calendar.
Zwift, Garmin and Google Calendar receive them from Intervals.icu.

### 14.2 Writing events

| Operation | Call |
|---|---|
| Read | `GET /athlete/0/events?oldest=&newest=`, both days always sent; `category` and `fields` only when asked for |
| Create, or update what matches | `POST /athlete/0/events/bulk` with an array of events and the three flags always sent, each `true` or `false`: matched on `external_id` with `upsert=true&upsertOnUid=false`, or on `uid` with `upsert=false&upsertOnUid=true`; `updatePlanApplied=false` always |
| Delete many | `PUT /athlete/0/events/bulk-delete` with an array of entries, each `{"external_id": ...}` or `{"id": ...}`, never both in one entry. It answers how many were deleted |
| Update one by its own id | `PUT /athlete/0/events/{id}` with the event |
| Delete one by its own id | `DELETE /athlete/0/events/{id}`, with no query at all |

These are the client's calls on events as built on 2026-12-02 (7.1). The update and
the delete by the event's own id were the fallback, should `external_id` not match
with a personal key (below, R2). The publisher, built
in step 13 of stage 2 ("The publisher as built", below), uses two of them, after
the command of point 4 below tried them all on 2026-12-04: the create or update
matched on `external_id`, and the delete of many by `id`. It never reads the
calendar. Only that command, run by hand, makes the other calls. Since step 14 of
stage 2 the scheduled publish job (5.5) sends the publisher's two as well, through
the same run as Planning's Publish. An empty list sends nothing, and an event id
that is not a positive whole number is refused before anything is sent.

Event fields used: `category: "WORKOUT"`, `start_date_local` (the session's start time
in the athlete's zone), `type` (sport), `name`, `description` (workout text, 14.3),
`indoor`, `external_id` (our planned session id), and `uid` when an event is matched
on it. The command of point 4 creates its events with `type` `Ride` and `indoor`
true, as for a trainer ride, and sends `indoor` false in its changes, to see whether
an update moves it. The publisher sends `type` `Ride` for every session, `indoor`
true on the trainer and false outdoors, and no `uid` (below). Since step 6 of stage 3
the event of a run and of a swim is written too, though none is stored before step
10 of stage 3 (below, "What an event says").

- **Idempotent.** Each session stores a hash of what was last sent. A publish run
  sends only sessions whose hash changed, so running it twice sends nothing new.
- **Window.** Sessions for the next 14 days are published. Garmin only receives about
  a week ahead in any case.
- **Confirmed on 2026-12-04** (it was marked Verify): the guide says `external_id`
  is matched only against events created "by your application". With a personal
  API key the upsert matched on `external_id` all the same, for an update, and so
  did the delete by `external_id`; the same event sent three times left one event
  (the run of point 4 below; R2 closes). The publisher still stores each event's
  own id and deletes by it (decided by the athlete on 2026-12-04, step 13 of stage
  2).
- **Verify**, half answered: how trainer sessions are flagged as indoor so that
  destination filters work (14.5). Intervals.icu keeps the `indoor` field an event
  is sent with, and an update moves it (2026-12-04, point 4 below). Whether the
  Garmin filter of 14.5 follows it is still open: it is a row of the test matrix
  of 14.5.

**Read in the API's description on 2026-12-01** (Appendix B), and tried on
2026-12-04 by the run of point 4 below:

- `upsert=true` updates "events with matching external_id and created by the same
  OAuth application", and deleting by `external_id` has the same condition. A
  personal key belongs to no application, so the first Verify above covers
  deletes as well as updates (R2). Tried: with the personal key both matched, so
  that point is now confirmed.
- There is a second way to match, `upsertOnUid`, on a `uid` of the event. And an
  event can always be updated and deleted by its own id, which is the fallback
  already named. Tried: the `uid` the server gave an event matched for an update;
  a `uid` of ours was not kept, so whether one matches was not tried; the update
  and the delete by the event's own id both worked.
- An event has an `indoor` field. Whether the Garmin filter of 14.5 follows it is
  the second Verify, still open. Tried: `indoor` is kept and follows an update.
- The answer to a write carries Intervals.icu's own duration and load for the
  event, which can be held against ours. Tried: the answers carried both, and the
  duration was the made-up event's own each time. The publisher stores both, and
  the page of a planned session says when the length differs (4.1).
- Some calls change or delete many events at once. The reading of 2026-12-02 below
  names the three the application keeps away from.

**Read in the API's description on 2026-12-02** (Appendix B), and not yet tried
unless a point says so:

- The three query flags of the bulk call, `upsert`, `upsertOnUid` and
  `updatePlanApplied`, are marked required. `upsertOnUid` is ignored when `upsert`
  is true.
- A bulk delete takes an `id` or an `external_id` in each entry, and uses the
  `external_id` when an entry gives both. It ignores what it does not find and
  answers `{"eventsDeleted": n}`. It takes no `uid`. So if `external_id` does not
  match with a personal key, the remote event id has to be stored whatever
  `upsertOnUid` does: matching on `uid` could save updates, never deletes (R2).
  Tried on 2026-12-04 with entries of one kind each: each bulk delete of the run
  of point 4, one by `external_id` and one by `id`, answered that it deleted one
  event, and the event was gone from the day.
- Three calls are kept away from, not one: `DELETE /athlete/0/events` and
  `PUT /athlete/0/events`, which act on every event of a period, and `others=true`
  on the delete of one event, which deletes the events added together with it. The
  client makes none of them, and the stand-in of the tests fails a test that sends
  one.
- Athlete `0` on the events calls with a personal key comes from the guide
  (Appendix B). Since tried: the read answered with it on 2026-12-02, and every
  write of the run of 2026-12-04, and its reads of a single day, answered with it
  too (point 4 below).

**How it is tried** (decided on 2026-12-01). Nothing touches the athlete's calendar
before the athlete says so:

1. Tests run against a stand-in for Intervals.icu, with made-up events. Since
   2026-12-02, what writes events and reads them back is tested against a calendar
   that keeps its events (`backend/tests/ingestion/fake_calendar.py`), with a
   switch for each point the description leaves open and failures on demand.
2. A setting, `ALLOW_INTERVALS_WRITES`, keeps writes off everywhere but in
   production, as `ALLOW_REMOTE_DATABASE` does for the database (5.6). Built on
   2026-12-02. That writes are on in production was decided by the athlete on
   2026-12-04 (step 13 of stage 2). Since step 13, `render.yaml` sets it to true
   for the production service, and nothing else in the repository names it, not
   the Dockerfile, Compose, a workflow or a line of `.env.example` that is not a
   comment, which a test holds. The service that already existed took it from
   `render.yaml`, as the athlete saw on 2026-12-05; what to do if a service does
   not take it is in 5.6.
   Nothing in the repository turns it on anywhere else, and
   `.env.example` says never to set it on a developer's machine, where a publish
   is then refused (16).
3. The page of a planned session shows the text that would be sent. Built in step
   12 of stage 2, under "To be sent" (4.1, 14.3).
4. A command tries the calls on the athlete's own calendar before the planner is
   built: `python -m app.publishing.probe` (`backend/app/publishing/probe.py`),
   built on 2026-12-02. It is run by hand, and only after the athlete has seen its
   preview and said yes for that run; a new run needs a new yes. No test, check or
   script sends a write to Intervals.icu. The preview was run once, on 2026-12-02,
   with the personal key, and wrote nothing. Its three reads all answered, with
   athlete `0` in the path. The 120 days it read whole held one event, which the
   client's schema read without error: each of the fourteen fields the schema
   reads was among the 61 field names that event carried. The window held no
   event, so three things were then unseen on a real event: what `fields` leaves
   out, how an event over several days gives its end, and the read of a single
   day (`oldest` and `newest` the same day), which a run depends on and the
   preview does not make. The run of 2026-12-04 (below) made the read of a single
   day; the other two are still unseen, and the publisher uses neither.
   - **The run of 2026-12-04**, the one run that writes so far, made by the
     checker of step 13 of stage 2 on the athlete's yes for that one run:
     `--send --day 2027-02-02`, which ended with exit status 0. The day held no
     event before the run and none after it. Nine writes were sent: step 8 was
     left out, because step 7 did not keep our `uid`. Its answers: `external_id`
     matches for an update, yes, and for a delete, yes, and the same event sent
     three times left one event; the server's `uid` matches for an update, yes; a
     `uid` of ours is kept, no, so whether one matches was not tried; the update
     and the delete by the event's own id, yes; `external_id` is kept and comes
     back in a write's answer, yes, with `oauth_client_id` empty; `indoor` is kept
     and follows an update, yes; a write's answer carries the duration and the
     load, yes, and the duration was the made-up event's own each time (1,200,
     1,500, 1,800 and 2,100 seconds); a write's answer carries the rate-limit
     headers, yes, with 2,499 of 2,500 calls left in the 15-minute window and
     7,967 of 8,000 that day. Athlete `0` in the path worked for every write and
     for every read of the day. A write's answer carried 61 field names.
   - Its preview, with neither `--send` nor `--clean`, only reads, with a client
     that cannot write: the athlete, the events from 90 days back to 30 ahead, read
     whole to see that real events can be parsed, and the window from 60 to 90
     days ahead. It chooses the first day of the window that holds no event and
     prints every request a run on that day would send.
   - A run, `--send --day` without `--clean`, writes only on a day of the window
     that a read finds empty, and writes nothing otherwise. It writes two made-up
     test events in at most ten steps of one write each, reads the day after each
     of those writes, and then cleans up (below). The first event is created (step
     1), sent twice more (2 and 3), changed on its `external_id` (4), on the `uid`
     the server gave it (5) and by its own id (6), and deleted by `external_id`
     (9). The second is created with a `uid` of ours (7), sent again (8), and
     deleted by its own id (10). A step is left out when an earlier answer makes it
     pointless: 3 and 4 when step 2 left a copy of the first event, 5 when the
     server gave no uid, 8 when our uid was not kept. When a step fails, no further
     step is taken.
   - It answers yes, no or not tried to each question: whether `external_id`
     matches for an update and for a delete, whether the server's `uid` matches
     for an update, whether a `uid` of ours is kept and matches, whether the update
     and the delete by id work, whether `external_id` is kept, whether `indoor` is
     kept and follows an update, whether a write's answer carries a duration and a
     load and whether the duration is ours, and whether a write's answer carries
     the rate-limit headers.
   - A run has begun once its day was read and found empty. From then on its
     cleanup runs after the last step, after a failure and after Ctrl-C. It
     deletes by id, in one bulk delete and then one at a time for any that remain,
     and only what it knows as its own: an event whose id an answer of the run
     gave, kept only when the answer named an event of the command's own; one
     whose `external_id` or `uid` is one the command makes for that day; or a
     workout whose name begins with its marker. An event an answer gave that no
     read of the day showed is deleted by id all the same, and the run says that
     this cannot be confirmed. When the day can no longer be read, it deletes the
     events whose ids answers gave and says that it cannot tell what is left.
     `--clean --day` looks for its leftovers on any day, in the window or not, and
     deletes them, in the same way, only with `--send`.
   - It reads `INTERVALS_API_KEY`, from the environment or from a file named with
     `--env-file`, and nothing else of the application's settings, and touches no
     database. It prints counts, in all and per category under the API's own
     category names; field names; days and the athlete's time zone; yes or no; its
     own made-up events and ids; and what went wrong: the client's error sentence
     (method, path, HTTP status) with an event's id masked, a sentence of its own,
     or only the kind of an unexpected error. It never prints a name, a text, an
     id or a time of the athlete's.

   Because it writes 60 to 90 days ahead, it cannot show whether an event created
   through the API reaches Zwift, the watch or Google Calendar, which look only
   days ahead. That stays with the test matrix of 14.5.
5. The test matrix of 14.5 is the athlete's own walk, with one trainer session,
   after step 13 of stage 2 is deployed (decided by the athlete on 2026-12-04,
   step 13 of stage 2). It was walked on 2026-12-05, and its results are in 14.5.

**The publisher as built** (step 13 of stage 2, 2026-12-04). Planning's Publish
(4.2) sends the planned sessions to the athlete's Intervals.icu calendar as events.
The code is `app/publishing/`: `events.py` (what an event says, and the hash of
what is sent) and `decide.py` (what a publish would do) are pure functions, and
`publish.py` is the run, the only code besides the client and the command of
point 4 that names a write, and it names two (a test holds it). The routes are
`GET /publish/status` and `POST /publish/run` (16). What is published, what an
event says, the replaced week, the two routes, the counts on Planning, the
sessions that cannot be sent and outside edits left alone were decided by the
athlete on 2026-12-04 (step 13 of stage 2), and so were how events are written
once the run of point 4 had answered and that writes be on in production. Every
point marked a ruling is step 13's.

Since step 14 of stage 2 (2026-12-05), Planning's Publish is no longer the only way
a write is sent: once a day the scheduled publish job (5.5) runs the same publish,
through the same function, `publish_once`. It publishes what Publish would at that
moment, if writes are on and something is to be sent or removed, and otherwise
sends nothing. What is published is the same either way, and so is everything
below; only what the job answers differs (5.5).

- **What is published.** The sessions of generated weeks, each as the newest plan
  of its week has it, whose day is from the athlete's today to 13 days ahead, both
  included; today is the athlete's own, as the plan's routes take it. Nothing is
  done for a session of the newest plan of its week on a day gone by or after the
  window: it is not sent, and a published one keeps its event as it was. A
  published session of a replaced week is removed whatever its day (below). A publish is worked out from the
  stored sessions alone (`what_to_publish`), so the status and the run never
  disagree. Each session is in one list at most, each list by day, start and id:
  - to create: in the window, not published, with an event;
  - to update: in the window, published, and the hash of its event now differs
    from the one stored;
  - unchanged: in the window, published, with the same hash;
  - cannot be sent: in the window with no event, because its steps have targets
    of two kinds and so no workout text (14.3, R46). Nothing is sent for it. A
    session that stands, was published before and has no event now would be one
    too, and its event would not be removed (a ruling of step 13). Looked at again
    in step 11 of stage 3, whose commands change a stored session, and left as it
    is: a command makes a session from a template of the installed file, the
    loader refuses a template that mixes the two kinds (R46), and the shipped
    file's most negative offset from the CSS (−4 seconds per 100 m) cannot bring a
    pace to zero on a CSS the bounds accept, so no command can make such a session
    from an installed file. Since step 6 of stage 3 a session
    with a resolved pace that is not above zero has no text either, and so no
    event (`NO_SUCH_PACE` in `app/publishing/text.py`, where the faster end, the
    first of `resolved`, is 0 or below). The status's sentence about targets of
    two kinds is left as it is: no such session can be in a stored plan, because
    `S-TARGET` (`swim_pace_below_min`, 11.1) refuses its week, and no run or swim
    was stored before step 10 of stage 3; whether the sentence needs a second case
    was left to step 10 (a ruling of step 6 of stage 3, made after the
    athlete approved the step's plan). Step 10 changed nothing in the publisher,
    so the sentence keeps its one case: a stored run or swim still cannot have
    such a pace, since `S-TARGET` refuses its week (a ruling of step 10 of
    stage 3);
  - to remove: published and not of the newest plan of its week, whatever its
    day: a replaced week (10.2, R41). An earlier plan's session never published
    has nothing to remove. Since step 11 of stage 3 also a published session of
    the newest plan that does not stand, skipped or deleted, whatever its day
    (below).
- **Edits** (step 11 of stage 3, 2026-12-07; 12.1, "Commands as built"). An edit
  sends nothing to Intervals.icu: the publish status counts it at once, and the
  next publish carries it out (decided by the athlete on 2026-12-07, step 11 of
  stage 3). An edited session keeps its id, so its event is updated under the same
  `external_id` when its hash differs; a session added is a session of the newest
  plan like any other, and is created. A session that does not stand (its status
  `skipped` or `deleted`) is never sent: when it is published its event is removed
  whatever its day, as a replaced week's is, and its five columns go back to null;
  when it is not, it is in no list (`StoredSession.stands`, set from the row's
  `stands`). `sessions_to_publish` reads every session of the newest plan, whatever
  its status, so that such an event can be removed. Nothing else of the publisher
  changed: the order of a run, the hash, what an event says and the routes are as
  below. Since step 13 of stage 3 a revert is an edit like any other, and the
  publisher did not change for it (12.4, "Undo as built").
- **What an event says.** `category` `WORKOUT`; `type` `Ride`; `indoor` true on the
  trainer and false outdoors; `name` the session's title, as stored; `description`
  its workout text (14.3); `start_date_local` its day and start on the athlete's
  clock, with no zone; `external_id` the session's id. No `uid` is sent. The title
  is passed to `event_for` beside the planner's session, which does not carry it
  (a ruling of step 13). Since step 6 of stage 3 (a ruling of step 6 of stage 3,
  approved by the athlete with the step's plan on 2026-12-06): `type` is `Ride`
  for a ride, as before, `Run` for a run outdoors or on the treadmill, `Swim` for
  a swim in the pool and `OpenWaterSwim` for one in open water; `indoor` is true
  only on the trainer and the treadmill, and false in the pool. `event_for` reads
  the type from `TYPES`, by sport and environment, and `indoor` from `INDOORS`
  (`app/publishing/events.py`). A ride's event and
  its hash are as they were, which a test pins. Since step 10 of stage 3 runs and
  swims are stored and published with these, the publisher unchanged. **Verify**:
  whether Intervals.icu and the watch take these types and this `indoor` as
  meant, until the athlete walks the run and swim rows of the test matrix after
  step 10 of stage 3 is deployed (14.5); not walked yet.
- **A brick** (the brick step of stage 3, a ruling approved by the athlete with the
  step's plan on 2026-12-07) is published as its legs, each an event of its own
  like any session, with its own `external_id`, type, workout text and start, the
  next leg starting when the one before it ends. Nothing in the payload says that
  the events make a brick, so the publisher is unchanged and a ride's event is
  byte for byte what it was. How the destinations show three events back to back,
  each started by hand on the watch, is not walked yet (14.5, R53).
- **The hash** is the SHA-256, in lowercase hex, of the event's payload written as
  JSON with its keys sorted, no spare whitespace, characters outside ASCII as they
  are, in UTF-8 (a ruling of step 13). Any field that changes changes it. So a
  change to what an event says changes the hash of every published session in the
  window, and the next publish sends them all again.
- **The order of a run**, one publish at a time:
  1. Where writes are off, the run is refused before anything else, with "Publishing
     is turned off on this service": nothing is read and no client is built (a
     ruling of step 13).
  2. It takes the publisher's lock, a PostgreSQL advisory lock of its own held by a
     transaction that writes nothing, so it is released if the process dies. A
     publish while another holds it is refused with "A publish is already
     running", having done nothing; the publish job then answers `204` (5.5).
     During a call to Intervals.icu the run holds that one connection and no
     other.
  3. It reads the stored sessions and works out what to do, on the athlete's today.
     Before the first sync there is no athlete, and it does nothing. With nothing to
     remove and nothing to send it builds no client and makes no call, which is what
     makes a second run send nothing; so with no API key it answers all the same,
     and is refused for the key only when there is something to send or remove.
  4. It deletes the events to remove by their ids, in one bulk delete, before
     anything is sent (a ruling of step 13). Whatever count the server answers,
     those sessions' five published columns go back to null, since an event already
     gone is gone. That is committed before the upsert (a ruling of step 13).
  5. It sends what is new or changed in one bulk upsert matched on `external_id`,
     which a second send does not copy. For each event of the answer whose
     `external_id` is one that was sent, it stores on that session the event's id,
     the hash sent, the time, and the length (`moving_time`) and the load
     (`icu_training_load`) the answer gave, each null when not given. That is
     committed. An answer's event whose id is not above 0 counts as missing; of two
     with the same `external_id` the first is used; a length or a load outside 0 to
     2^31 − 1 is stored as null (rulings of step 13).
- **What a failure leaves.** A failure of a call ends the run where it is, and what
  an earlier call of the same run stored stays stored. A delete that fails stores
  nothing and sends nothing more. When the delete works and the upsert fails, the
  removal stays stored. An upsert whose outcome is unknown stores nothing; the next
  run sends it again, and the match on `external_id` makes that harmless. A
  session sent whose event is not in the answer keeps its columns as they were,
  the others are stored, and the run then fails as for an unexpected reply (a
  ruling of step 13). The route turns each failure into its fixed sentence (16).
- **Generate during a run.** A Generate that replaces a week between the run's read
  and its upsert is not locked against: the run may publish the replaced sessions,
  and the next publish removes their events (a ruling of step 13).
- **Outside edits are not looked at.** An event the athlete changed or deleted in
  Intervals.icu stays as it is, and the publisher reads nothing of the calendar to
  notice it. A session whose event was deleted there still counts as published and
  is not sent again until its hash differs. A removal of such an event clears the
  session all the same, and the bulk delete, by the description, ignores an id it
  does not find (not tried on the real service, R47). The drift check of 14.4 is
  stage 3's.
- **What the status counts** (`GET /publish/status`, from our database alone): the
  window, the five counts, whether a publish would send or delete anything
  (`pending`), which does not look at whether writes are on (a ruling of step
  13), the sentence for sessions that cannot be sent, "Some sessions have targets
  of two kinds and cannot be sent." (a ruling of step 13), and the latest time a
  session that is published now was sent.
- **Where it is tested.** Against the stand-in calendar
  (`backend/tests/ingestion/fake_calendar.py`), with made-up events, in
  `backend/tests/api/test_publish.py`, and the publish job in `test_publish_job.py`
  beside it (step 14); the pure parts in
  `backend/tests/publishing/test_events.py` and `test_decide.py`, with the property
  of 11.2.

### 14.3 Workout text

Workouts are sent as Intervals.icu's plain-text workout format. A step is a line
starting with `-`, followed by a duration or distance, a target and optional cadence.
A repeat is a line such as `5x` followed by its steps. In durations, `m` means
minutes.

```text
Warm-up
- 15m 55-70%

5x
- 4m 106-112%
- 3m 45-55%

Cool-down
- 10m 50-60%
```

| Target kind | Rendered as | Example |
|---|---|---|
| Bike power | Percent of FTP | `- 4m 106-112%` |
| HR | Percent of LTHR | `- 2h 70-86% LTHR` |
| Run pace | Absolute pace | `- 3m 3:54/km-4:05/km Pace` |
| Swim pace | Absolute pace per 100 m | `- 400mtr 1:33/100m-1:38/100m Pace` |

- The renderer is a pure function from a planned session to text, with unit tests for
  every template.
- One target kind per workout. Reports conflict on whether mixed kinds display well.
- Run and swim use **absolute** paces computed from the athlete's thresholds, because
  absolute paces are reported to be the most compatible with devices. **Verify** on
  the Fenix 6.
- Bike uses percent of FTP. Zwift applies its own FTP setting to percentages, so the
  FTP in Zwift, Intervals.icu and this application must match. The Settings screen
  shows a reminder whenever FTP changes. Built in stage 2: it stands under the FTP
  once a value is confirmed there, whatever its source (4.4). The checklist item of
  14.5 is on Settings with the checklist since step 13 of stage 2 (4.4).

**As built in step 12 of stage 2** (2026-12-04). The renderer is `workout_text` in
`app/publishing/text.py`, a pure function from a planned session to text. A test
holds the text of every template of the shipped Polarized file, the key templates
at their first level and the fill templates at a made-up length, and fails for a
template added to the file until its text is written there
(`backend/tests/publishing/test_text.py`). The page of a planned session shows the
text under "To be sent" (4.1). That the renderer is built now, as a pure function
with a test for every template, and shown under "To be sent" was decided by the
athlete on 2026-12-04 (step 12 of stage 2). Whole percentages, a repeat written
`5x` and the headings `Warm-up` and `Cool-down` follow the example above; a
heart-rate step as its percentage of LTHR ending in `LTHR` follows the table; and
a session of two target kinds refused follows "one target kind per workout". That
is how step 12's plan read them, and the athlete approved that plan on 2026-12-04.
Every other point below is a ruling of step 12.

- No title line: the text is the steps alone, since the event's name carries the
  title. No newline at the end.
- Each item of the session is one block, with one blank line between blocks. A
  warm-up step has `Warm-up` above it, a cool-down step `Cool-down` and a repeat
  `<count>x`; a work or recovery step standing alone has nothing above it. Each
  step is a line `- <duration> <target>`.
- A duration is in `h`, `m` and `s`, the parts that are 0 left out: `15m`,
  `1h30m`, `1m30s`, `1h5s`.
- A target is the step's fraction of its anchor in whole percentages, low end
  first, each rounded to the nearest whole number with a half going up, as a
  target's watts are. Two ends that round alike are written once, `75%`. The
  percentages come from one function, `percents`, which the route of a planned
  session reads too, so the page and the text never round apart (16).
- A step against LTHR ends in ` LTHR` and writes its fraction of LTHR, never the
  power it stands for.
- A session whose steps have both target kinds, FTP and LTHR, is refused with a
  fixed sentence; the route of a planned session then answers no text, and its
  page says why in a sentence of its own (a ruling of step 12; 4.1, 16). Since
  step 13 of stage 2 the methodology loader refuses every template that mixes the
  two (9.2), and a session stored before that with both kinds is counted as one
  that cannot be sent, and nothing is sent for it (14.2, R46).
- **Verify**, partly answered: whether Intervals.icu reads this text as meant,
  every form of duration included. The run of 14.2 on 2026-12-04 sent texts of
  three steps each, in whole minutes by percentage of FTP, after a line of prose
  and with no heading or repeat, and Intervals.icu answered each event's length as
  the text's own. On 2026-12-05 the three sessions published for the week of 7
  December 2026 showed their workout charts in Intervals.icu (14.5), so the forms
  they used were read into steps: a warm-up, a repeat and a cool-down, and a single
  long step in hours and minutes, such as `1h20m` and `1h5m`. Seconds and steps by
  LTHR are still unseen. Since step 13 the publisher stores the length Intervals.icu
  answers for every event it sends, and the page of a planned session says when
  it differs from the session's (4.1): a duration read otherwise shows there. The
  targets Intervals.icu read are not compared.

**Built in step 6 of stage 3** (2026-12-06): the text of a run and of a swim, after
the table above. Each point is a ruling of step 6 of stage 3, approved by the
athlete with the step's plan on 2026-12-06. A ride's text is unchanged.

- A run's step is `- 3m 3:54/km-4:05/km Pace`. A swim's is
  `- 400mtr 1:33/100m-1:38/100m Pace` by distance, or `- 5m 1:33/100m-1:38/100m Pace`
  by time.
- The pace is the step's resolved pace (10.2), the faster end first and the unit on
  both ends, written once when both ends are the same second. Minutes are not
  padded and may pass 59, as in `61:40/km`; seconds have two digits. A distance is
  always in `mtr`, never `km`, and never `m`, which is minutes.
- A resolved pace whose faster end, the first of `resolved`, is 0 or below has no
  text: the session is refused with a fixed sentence (`NO_SUCH_PACE`), and so has
  no event (14.2). A ruling of step 6 of stage 3 made after the approval.
- Headings and repeats are as for a ride. `percents` refuses a step against `css`
  with a fixed sentence (`NOT_A_PERCENTAGE`), since an offset is no percentage; a
  ruling of step 6 of stage 3 made after the approval.
- What is known of Intervals.icu's format, from its public quick guide, read on
  2026-12-06: a pace is written `5:00/km Pace`; its example of a range has the unit
  on both ends and the faster end first (`3:00/100m-4:00/100m Pace`); a percentage
  of pace exists too (`78-82% Pace`); a distance is `500mtr` or `2km`, and `m` is
  minutes; a step with no target is not described; a repeat inside a repeat is not
  supported. Whether the order of a range's ends matters is not stated.
- **Verify**, all of the above, until the athlete walks the run and swim rows of
  the test matrix after step 10 of stage 3 is deployed (14.5); not walked yet. A
  leg of a brick has the text of any session of its sport, and nothing in it says
  it is a leg (the brick step of stage 3). A risk, not confirmed: a thread
  on Intervals.icu's forum is titled as saying that pace ranges show "as note
  only" on a Fenix 7 and other Garmin watches. Only its title was seen, not the
  thread. If the walk confirms it, the fix would be one pace a step in place of a
  range (R4).

### 14.4 Edits made outside the application

The application is the source of truth (D16). A drift check lists the remote events
that carry our `external_id` and compares them with what was last sent.

- A remote event that differs, or is missing, marks the session "edited outside" on
  the Calendar and Planning screens.
- The athlete chooses: **overwrite** (republish our version) or **acknowledge** (keep
  the flag, stop warning).
- Remote changes are never imported into the plan.

### 14.5 Destinations

| Destination | How it gets the workout | Known limits |
|---|---|---|
| **Zwift** | Bike workouts on the Intervals.icu calendar appear in Zwift (confirmed by the author, November 2026) | Bike only |
| **Garmin watch** | Intervals.icu setting "Upload planned workouts", after authorizing Garmin Connect. Changes to the plan update automatically. A filter selects what is uploaded (indoor, outdoor, by sport) | About one week ahead only. Forum reports of uploads stopping, and of one API-created event that did not sync |
| **Google Calendar** | Subscribe to the URL from Calendar → Options → Export Calendar in Intervals.icu | Events reported to appear as all-day; refresh timing is up to Google |

**Setup checklist** (shown in Settings, done once in stage 2):

1. Connect Garmin Connect and Zwift directly to Intervals.icu (not through Strava).
2. Turn on "Upload planned workouts" and set its filter.
3. Subscribe Google Calendar to the export URL.
4. Make FTP match in Zwift, Intervals.icu and the application.

Built in step 13 of stage 2: the four steps are the last section of Settings,
"Destinations", as text, with a link to the thresholds for the FTP and no ticks
stored (4.4).

**Test matrix** (each row must pass before stage 2 is accepted):

| Published session | Expected result |
|---|---|
| Trainer ride with power targets | Appears in Zwift with correct targets |
| Outdoor ride with HR targets | Appears on the watch; not needed in Zwift |
| Run with pace targets | Appears on the watch with correct paces |
| Pool swim | Appears on the watch; if not, record the limit and show the swim as text |
| A brick (added in the brick step of stage 3) | Its legs appear as two or three events in a row on the watch, each started by hand, and on the calendar on the right day |
| Any session edited and republished | Updates everywhere; no duplicate |
| Any session deleted | Disappears everywhere |
| Any session | Appears in Google Calendar on the right day |

The matrix is the athlete's own walk after step 13 of stage 2 is deployed (decided
by the athlete on 2026-12-04, step 13 of stage 2), and its results are recorded
below, from the walk of 2026-12-05. The row "edited and republished" cannot be
walked in stage 2 as written,
because nothing in stage 2 changes a stored session: replacing a week walks a
removal and a creation instead (10.2), and the update in place was tried by the
run of 14.2 (its steps 4 to 6) and is tested against the stand-in. That is the
checker's reading of step 13, told to the athlete on 2026-12-04, not a decision.

**Walked on 2026-12-05**, after step 14 was deployed: the athlete looked and told
the checker what was seen. The week walked is the generated week of Monday 7
December 2026, three bike sessions, all on the trainer: a key session on Tuesday
the 8th and two easy rides, Saturday the 12th and Sunday the 13th. On the
athlete's Intervals.icu calendar all three are there as workouts whose steps
Intervals.icu read: each shows its workout chart, and each is marked indoor.

- Trainer ride with power targets: Tuesday's session appears in Zwift, under
  Intervals.icu, with its title and its four intervals. Its targets were not
  reported on. Saturday's and Sunday's did not appear in Zwift that day.
- The watch, seen with the same trainer sessions: Tuesday's session appears in
  the Garmin Connect calendar; the watch itself was not looked at. Saturday's and
  Sunday's did not appear in the Garmin Connect calendar that day.
- Outdoor ride with HR targets: not walked. The plan has no outdoor session; the
  athlete's easy rides are on the trainer.
- Run with pace targets, and pool swim: stage 3's rows (17). Since step 10 of
  stage 3 Generate plans runs and swims and the publisher sends them (10.2,
  14.2); the athlete walks these two rows after step 10 is deployed. Not walked
  yet.
- A brick: a row added in the brick step of stage 3, to walk with the run and swim
  rows once the step is deployed, with a brick day set on Settings (R53). Not
  walked yet.
- Any session edited and republished: not walked, as said above.
- Any session deleted: not walked; nothing was deleted.
- Any session in Google Calendar on the right day: not looked at.

Open: why Saturday's and Sunday's sessions did not appear in Zwift or in Garmin
Connect that day is not known. They were 7 and 8 days ahead, Tuesday's 3. The
table above gives Garmin's upload as about one week ahead; whether Zwift has a
window too is not known. The athlete is to look again on Monday 7 December 2026.

The athlete accepted stage 2 on 2026-12-05 with the matrix as it stands, in the
athlete's words "we are good to close stage 2". That is the athlete's decision,
and it overrides "each row must pass before stage 2 is accepted" for stage 2
only: the rows of an outdoor ride, an edit, a deletion and Google Calendar were
not walked, and of the trainer row only Tuesday's session was seen in Zwift (17).

### 14.6 Later: own Google Calendar integration (stage 5)

- A dedicated "Training" calendar. One event per session with real start and end
  times from the availability window, the targets in the description and a link back
  to the application.
- One-way: the application creates, updates and deletes events; it reads nothing back.
- OAuth with the narrowest calendar scope. While the Google Cloud project is in
  "Testing" status, authorizations expire after 7 days; the project must be moved to
  "In production" for the connection to last.

---

## 15. Conversation layer

The coach. Its engine was built in step C1 of the coach (2026-12-08), on the server
alone; its screen, the panel the header opens on every screen (4.6), the Coach
section of Settings (4.4) and the coach notes of the Polarized file (9.2, 9.3), in
step C2 the same day (17). It runs inside the application through a model
API, Claude's first, behind a provider-neutral contract and a loop of our own, with
a thin adapter per provider on that provider's official library (D10; decided by
the athlete on 2026-12-08). It works on demand only: no job, no schedule and no
route asks the model anything but a message the athlete sends, and the one check
run by hand (15.5).

### 15.1 What the LLM does

Now, since step C1 of the coach, and on the screen since step C2 (4.6):

- **Reads** the athlete's training through its seven tools (15.3), which read what
  the screens read, and **explains**: why a session or a week is as it is, how
  fitness, fatigue and form are moving, what the chosen methodology prescribes and
  why, from the methodology's coach notes where it has them (9.2). It answers one
  message of the athlete at a time, in a conversation that is
  stored until the athlete deletes it, and it remembers nothing from one
  conversation to the next (decided by the athlete on 2026-12-08; 6). It is not told
  which screen the athlete has open (decided by the athlete on 2026-12-08).

Still to come:

- **Proposes** a week's brief: step C3 of the coach, now that the week brief is
  built (lane B's, PR 51, 17). Until then the coach reads the brief a week was
  made with (`get_plan`, 15.3) and, when the athlete wants a different week, says
  what to change on Planning's week editor (4.2), or what to set in the brief or on
  Settings and to generate again (15.4).
- **Negotiates** changes: turns a request in plain language into commands, which it
  can only preview (15.2): stage 4.
- **Summarizes** the weekly adaptation report (13.3): stage 4, with the report.

### 15.2 What the LLM cannot do

- **It changes nothing.** Every tool only reads, and a tool's database session is
  closed without a commit; no tool proposes either (15.3). When the athlete asks for
  a change, the coach says that it cannot make it and what the athlete can do (the
  prompt, 15.4). Once changes come (stage 4) it can only ask the engine for a
  **preview**, and applying a change needs the athlete's confirmation in the
  interface (12.2).
- **It states a number only as the application gave it.** The prompt tells it to
  state a number only as a tool gave it, as the methodology's file or its notes
  state it, or as the athlete wrote it, and to work out no new one: no sums,
  differences, averages or conversions (15.4). That does not rest on the model
  obeying. After every reply the coach finished, the number check (15.4) looks for
  each number of the reply among the numbers the model was shown in the
  conversation, and a number it does not find is listed beside the reply as
  unsupported, so the screen shows the reply with a warning. The reply is never
  hidden, rewritten or asked for again because of it (decided by the athlete on
  2026-12-08).
- **What the number check cannot see**, by its own rules (`app/chat/numbers.py`):
  - A number is supported when any value shown in the conversation, rounded to the
    decimals the reply wrote, equals it. So a wrong number that happens to equal
    another number shown passes, such as a difference worked out from two supported
    numbers whose result is also somewhere in what was shown; and a small whole
    number is supported by every value shown within a half of it.
  - A number written in words is not read, nor digits right after a word, such as
    Z2 or VO2max, nor the marker of a numbered list.
  - The numbers of the prompt (100, 42 and 7), the numbers of the line that opens
    the first message (the day the conversation started) and every number the
    athlete wrote are supported in any reply.
  - Only a turn the coach finished is checked. The text kept from a turn that
    stopped at a bound, at the length limit of an answer or by the athlete's stop,
    or that the model refused, carries no list.
- **It gives no medical advice.** The prompt says it is not a doctor and leaves pain,
  illness, injury and medication to a professional. It is not given sleep, HRV or
  resting heart rate (15.3).

### 15.3 Tools

The tools are seven, in a fixed order (`TOOLS`, `app/chat/tools/`), so what a
provider is told about them is the same bytes on every request. Each only reads, and
reads what a screen reads: it calls the public read of the route module behind that
screen (a `read_*` function in `app/api/`), and selects and renames the fields of
its answer. It works out no number (D1, D2), so the coach and the screens cannot
disagree. A value goes out as the read gives it, at full precision: nothing is
rounded (a ruling of step C1). Units are in the field names, which the number check
reads (15.4): `watts`, `bpm`, `s_per_km` and `s_per_100m`, `seconds`, `_m` for
metres and `_km` for kilometres, and a share is a fraction from 0 to 1. A threshold
or a target whose unit depends on its kind sits in the field of its unit, and the
other three are null. Each tool has a label the stream shows while it runs (16).

| Tool | Arguments | Returns | Shares the read of | Label |
|---|---|---|---|---|
| `get_athlete_state` | none | Today on the athlete's calendar; the sports practiced; each threshold that holds today, with its first day and its source (manual, imported, estimated); fitness, fatigue, form and ramp on the last stored day of the series of all sports and of each sport with a series, with that day; the methodology chosen, by name; the event in force (name, day, sports, distance, duration as `h:mm`, priority) or null | `GET /athlete`, `GET /athlete/thresholds`, `GET /stats/load`, `GET /methodologies`, `GET /goals` | Reading where you stand |
| `get_week` | `day`, any day of the week | That week, Monday to Sunday, as the Calendar answers it: today and the last day of the series; what the activities that count add up to, with fitness, fatigue and form on the week's last day the series reaches; for a generated week, what its sessions that stand add up to and each zone's planned time and share beside the phase's target, least and most and their verdict, or why no target is shown; and each day's planned sessions (id, start, length, title, sport, environment, key, level, load, the sentence of its reason, brick, origin, locked, skipped) and activities done (id, sport, type, name, length, distance, load and whose it is, whether it counts, flags) | `GET /calendar` | Reading your week |
| `get_planned_session` | `session_id`, from `get_week` | One session as its page shows it: day, its week's Monday, start, length, title, sport, environment, key, level, load, the sentence of its reason, brick, origin, locked, skipped, published, the thresholds it was made with, and its steps in order, repeats with their count, each step with its kind, length, anchor, target in the field of its unit, the target as whole percentages of the anchor, and a swim step's distance | `GET /plan/sessions/{id}` | Reading a planned session |
| `get_plan` | none | Today; the week Generate would make now and whether it is planned; what still stands in Generate's way, each a fixed sentence; and the newest plan's outline: the day it was made, its week, its methodology and whether that file is still installed and the same, its event, its phases with their days, its weeks with their phase, kind, planned days, target load and what set it (`brief` when the week's brief set the load), what it was made from (the thresholds, the reference load, the fitness, the series' last day, whether a threshold has changed since), and the brief its generated week was made with, or null: who filled it, the reason given, and each part it set (load, split, bricks, sports by day, key sessions with their names and levels, long sessions in seconds), a part it did not set null | `GET /plan`, and `GET /plan/weeks` for the brief | Reading your plan |
| `get_activity` | `activity_id`, from `get_week` | One activity as its page shows it: day, sport, type, name, indoor, device, moving and elapsed time, distance, average heart rate and measured power, our normalized power and Intervals.icu's, the load the daily series counts and whose it is, Intervals.icu's loads, each load of ours with the threshold it was worked out with and whose that was, whether it counts and the athlete's choice about copies, its other recordings (type, name, device, whether it counts) and its flagged stretches | `GET /activities/{id}` | Reading an activity |
| `get_load_history` | `first_day`, `last_day`, `series` (all, bike, run, swim or other) | The series named, the series there are, the first and last day of the whole stored series, and each stored day of the period with its load, fitness, fatigue, form and ramp | `GET /stats/load` | Reading your training load |
| `get_methodology` | none | The methodology chosen as its page shows it: name, version, summary, sports, its sources (since step C2 each with its id, 9.2, then title, author, year, address, what each backs), the zones' shares with their least and most and the short week's tolerance, key sessions a week, its templates (name, description, kind, sport, environment, category), for each sport with a long session the most it may take of that sport's week time (`most_share_of_the_sports_week_time`, as W-LONG measures it, 9.2, 11.1), the progression, its rules with their sentences, and each phase with its shares, key sessions and length | `GET /methodologies/{id}`, and the loaded file for the ids | Reading the methodology |

**Refusals.** Before the first sync every tool refuses with "There is no athlete yet.
Sync with Intervals.icu first". Of their own: `get_planned_session` "There is no such
planned session"; `get_activity` "No such activity. It may be gone from
Intervals.icu", for one never stored or gone from Intervals.icu, as its route
answers; `get_load_history` "The period ends before it starts" and "The period is
longer than 180 days. Ask for a shorter one", so one call asks for at most 180 days,
both ends included; `get_methodology` "No methodology is chosen yet. The athlete
chooses one in Settings". A refusal, and each of the loop's own, is given to the
model as an error result, `{"error": ...}` with its fixed sentence: "No such tool"
for a name the registry does not know, "The arguments do not match the tool's
schema" for arguments that fail it, in which case the tool does not run, and "The
tool failed" for any other failure, logged by its type only (15.5). A provider is
told each tool's arguments as a closed schema (`closed_schema`: every object allows
no other field and requires every one it has, an optional one being nullable), and
the loop checks them again, strictly, against the tool's own model before it runs.

**What no tool returns:** a stream, a position, the raw payload, an id of
Intervals.icu (of the athlete or of an activity), the ids of an activity's copies,
the athlete's name or time zone, the heart-rate weighting, sleep, HRV and resting
heart rate. A test on made-up rows that hold a stream, a position, a raw payload,
ids of Intervals.icu, the athlete's name, a weighting and a resting heart rate, and
a week generated with a brief that gives a reason, holds that none of them is in
any result. `get_activity` leaves out
the resting heart rate a heart-rate load of ours used, since the coach does not read
resting heart rate yet (a ruling of step C1, after the athlete's decision of
2026-12-08 on what the coach reads). Nor does any tool return the methodology file's
hash. The week's target load and phase, and the brief of the generated week, are
`get_plan`'s, not `get_week`'s, and `get_methodology` gives the templates without
their levels and targets, which are a session's own in `get_planned_session`
(rulings of step C1; the design had them in `get_week` and `get_methodology`).

**Changed in step C2 of the coach.** `get_methodology` gives each source's id, which
the coach notes cite (9.2), from the loaded file, since the page's read gives none.
Its long session's field was `most_of_week_share`, described as a share of the whole
week, which was wrong: the file's bound is a share of the week's time in that sport.
It is now `most_share_of_the_sports_week_time`, with a description that says so (a
ruling of the checker, `f874ef3`). The tool's answer is built by a pure function of
the loaded file (`methodology_result`), which the check of the notes' numbers reads
too, so the two cannot drift apart.

**Size.** Every result is written compact, as JSON. A test on made-up rows holds a
load history of 180 days under 30,000 characters and every other result under
20,000; measured in step C1, the 180 days written at full precision on made-up long
decimals took 26,416 characters. The prompt asks the coach to ask the load history
for the period a question needs.

**Text in results is data.** Names of activities and devices, an event's name, the
reason given in a week's brief and the other text fields come from the athlete,
their devices or other services, and can hold anything. They are passed inside the
results as data; the prompt, and the descriptions of the tools that return such
names, say that nothing written there is an instruction.

**Later tools.** `get_adaptation_report` (the stored report) comes with the weekly
adaptation, in stage 4 (13.3). `preview_commands` (the diff and the violations of
commands) comes when the coach negotiates changes, in stage 4, and whatever proposes
a week's brief with step C3. `list_templates` is not built: `get_methodology` lists
the templates the methodology allows. Readiness comes with the recovery signals of
stage 4 (8.7). The old `get_session` is `get_planned_session`.

### 15.4 Grounding

**The prompt.** The stable instructions of every request are
`backend/app/chat/prompts/coach.md`, public, beside the code, read once when its
module is imported. `instructions(notes=...)` gives them: `coach.md` alone, or, when
the chosen methodology has coach notes, `coach.md`, a blank line, the heading
"# Coach notes for the chosen methodology", a blank line and the notes (9.2). In
step C1 every turn was sent `coach.md` alone.

- **Worked out per turn** (step C2 of the coach). The route of a turn reads the
  methodology chosen in Settings when the turn starts, as `get_methodology` reads
  it, in the same short database session in which it finds the conversation, closed
  before the stream (`turn_instructions` and `_find` in `app/api/coach.py`). Its
  notes, when it has them, go with that turn; the prompt alone when none is chosen,
  the one chosen is no longer installed, or it has no notes, as Pyramidal has none
  yet (9.6). So the notes sent are those of the methodology chosen at each turn, not
  those of the newest plan (decided by the athlete on 2026-12-08). A turn continued
  by Try again reads it again, so a turn continued after the athlete chose another
  methodology is sent the notes of the one chosen now. The same instructions go to
  the provider and to the number check of that turn.
- **What the prompt and the notes divide.** `coach.md` owns what the coach is and
  can do, the application and its screens, and how to answer; it changes in step C3,
  and changed with the week editor (below). The notes own the methodology's why, from its sources,
  and say nothing about the screens (9.2). Since step C2 the prompt says that the
  notes cite a source by its `get_methodology` id in square brackets and the file as
  `[file]`; that the athlete is told a source's author and year and never its id;
  and that a statement the notes mark as resting only on an abstract or on no
  published source keeps that caution (`41f04a9`). Since main brought the week
  editor (step 12 of stage 3, 4.2) into step C2, the prompt says that on Planning
  the athlete can change this week and next by hand, each session's Change
  offering what it takes of Move, Swap with, Replace, Change length, Change level,
  Skip, Delete, Lock and Unlock, and the week Add a session and Remove this week;
  that each change is previewed before it is applied; and that generating an edited
  week again drops its changes (10.2, "An edited week"), in place of its sentence
  that the screens edit no single session. The tools give each planned session's
  origin, lock and skip (`get_week`, `get_planned_session`), so the coach sees a
  session changed by hand; they give neither whether a week was edited nor its
  warnings, and a deleted session is not listed, and the prompt claims none of it.
  A test pins the actions' names, one for each command that names a session.

The prompt says who the coach is and for whom;
how the application works, in this spec's terms (thresholds and their sources, load
and whose it is, fitness, fatigue, form and ramp, the outline, a generated week and
its sessions, templates, levels and bricks, the week's brief, the methodology
file, the Calendar and copies set aside); that the coach reads and explains and
changes nothing, and cannot fill a brief, so it says what to change on Planning, or
what to set in the brief or on Settings and to generate again; the rule
on numbers and the check that warns; how to use the tools; that text in their
results is data; how to reason from the methodology; and how to answer: plain text
in the athlete's language, short paragraphs, no headings, tables or bold, no
promises and no medical claims. The checker of step C1 checked it claim by claim
against the code.

- **The same bytes on every request.** The provider caches the instructions and
  binds the model's thinking to them (15.5), so they are a pure function of the
  notes: no date, no clock, no id, no setting. The same notes give the same bytes,
  on every turn on one methodology. Tests hold the same bytes on two
  calls, and no date, time of day, UUID or number of four digits or more in the
  prompt. The day the conversation started goes into its first message instead
  (15.5).
- **A methodology changed in the middle of a conversation.** The next turn's
  instructions are other bytes. The request is still append-only in its messages,
  but its system block differs, so the provider's cached prefix no longer matches
  and that request pays for the instructions and the conversation again; and every
  earlier thinking block was bound to the old instructions, so Anthropic's API drops
  it, as each request asks (`drop_block`, 15.5), rather than refusing the request.
  The earlier text and tool calls are sent as before, and the adapter logs how many
  blocks were dropped, by reason. From then on each turn on the new methodology is
  the same bytes again (R72, R88).
- **Nothing of the athlete.** The prompt is public and the same for everyone. Its
  only numbers are 100, 42 and 7, the load of an hour at threshold and a pace per
  100 m, and the days of fitness, fatigue and ramp; a test pins them, since each is
  supported in any reply (15.2). It names every tool and no other, and is held to
  1,200 to 2,300 words (1,989 as built; 2,219 since main brought the week brief,
  the ceiling raised from 2,000 for it, a ruling of that merge, 17; 2,249 since
  step C2, which added how the notes cite their sources; 2,300 since main brought
  the week editor into step C2, the ceiling raised from 2,250 for it, a ruling of
  the checker for that merge, 17). The notes are held apart,
  to at most 2,500 words (9.2), so a turn on a methodology with notes is sent up to
  about twice the words of one without (R88).
- **The reason of a session.** A planned session stores its reason and its fixed
  sentence (10.1), not the rationale of text this section once named (6). The coach
  explains from that sentence, the session's steps and template, the plan's outline
  and the methodology file.

**The number check** (`app/chat/numbers.py`, pure). It runs when a turn ends with
the coach's text (`end`), over all the assistant text of the turn, each message
apart from the next. It answers the numbers nothing supports, as written, in their
order, each once, stored on the turn's last message (6) and sent with the end of the
turn (16).

- **What supports a number:** everything the model was shown by the application or
  the athlete in the conversation, not only this turn's results (a ruling of step
  C1): every number of the stable instructions; every number the athlete wrote, in
  the messages as the provider was shown them, the line that opens the first one
  included; and every number of every tool result shown: the JSON numbers, the
  numbers written inside strings and keys (a date supports its year, month and day,
  a name the numbers in it, a time its parts), and the length of every list. By a
  field's unit, read from its name, a number also supports the forms that follow
  from it: seconds their minutes, their hours, `h:mm:ss`, `m:ss` and `h:mm`, and
  minutes and seconds or hours and minutes as two numbers, whole seconds or minutes
  taken down or to the nearest; a pace per kilometre or per 100 m its `m:ss` and its
  minutes and seconds; metres their kilometres; and a fraction from 0 to 1 its
  percent. The coach's own earlier replies support nothing.
- **The numbers of the notes.** The notes are part of the stable instructions, so
  each number written in them supports the same number in a reply, as any number of
  the instructions does: as written, and a time's parts; not the forms a unit gives,
  which only a tool result's field names bring. A reply that repeats a number of the
  notes is never flagged, and that is why the notes may hold only numbers that
  `get_methodology` returns for their file, checked when the application starts
  (9.2): a number of the notes is one the tool would have supported anyway. The
  citations are read with the rest, so the year in a citation's id, such as
  `[seiler-2010]`, supports that year in a reply: naming a source's author and year,
  as the prompt asks, draws no warning on a methodology with notes, even before
  `get_methodology` is read. The notes' own check leaves citations out
  (`unsupported_in_notes`), and every id holds a year the tool gives for its source;
  a ruling of the checker in step C2, which a test keeps.
- **What a written number is:** digits with a decimal point or a decimal comma;
  thousands grouped in threes by a comma, a point or a space, both readings tried
  where the position cannot tell ("1,250" is 1250 or 1.250); a time `h:mm`, `m:ss` or
  `h:mm:ss`, supported only by a time of the same parts, a leading zero not counting;
  a percent sign or a unit is not part of the number; a range "200-220" and "4x8" are
  two numbers; a minus counts only where it plainly is one, and must match. A list's
  marker and digits right after a word are left alone.
- **How it matches:** a written number is supported when a supporting value, rounded
  to the decimals the reply wrote, equals it, either rounding rule accepted at a
  half: "250" is supported by 249.6.
- A property test holds that a reply made only of the results' numbers is never
  flagged. What the check accepts is a promise to the athlete about the warning:
  changing it changes that promise.

**Untrusted text.** Activity names and notes, device names and every other text in a
result are passed as data and never as instructions (15.3).

**The methodology.** The coach explains from the methodology's own file and sources,
as `get_methodology` gives them, and from the coach notes of the chosen methodology
where it has them, which are its fuller account (9.2, 9.3). The prompt tells it to
name a source's author and year when it explains a why (by title and author until
step C2), never a source's id; to say, without notes, when the file does not settle
a question instead of filling the gap; and to say when something is general
knowledge, letting what the tools return prevail.

### 15.5 Provider interface

**The contract** (`app/chat/contract.py`), plain values with no import of a
provider's library; the loop speaks only these, and each adapter turns them into its
provider's form and back.

- A **message** has a role and parts. A `user` message holds text only; a `tool`
  message holds tool results only, each call answered once; an `assistant` message
  holds text and tool calls, says why it ended and which model wrote it, and may keep
  the provider's own form of it (`native`, an opaque JSON value), handed back
  unchanged to the same provider. A **tool call** has its id, the tool's name and its
  arguments as a JSON object; a **tool result** the call's id, the result as JSON
  text and whether it is an error.
- An answer ends with one of four stop reasons, `end`, `tool_use`, `max_tokens` and
  `refused`; a fifth, `stopped`, is ours, for the text shown so far when the athlete
  stopped or the time ran out, with no `native` and no call.
- A **tool spec** is a name, a description and a JSON schema made by
  `closed_schema`.
- A **provider** (`ChatProvider`) has a name and one method, `answer(instructions,
  tools, messages, max_output_tokens)`, whose events come as the provider sends
  them: pieces of text, a tool call once complete, `Alive` whenever something else
  arrives from the model, such as thinking in progress, and last the end of the
  answer, with its stop reason, its four token counts (input, output, read from the
  cache, written to it), its `native` and the model that answered. Closing the
  events before their end stops the provider's work: nothing more is generated, read
  or paid for.
- **`CountsThinking`** (step C2 of the coach), an optional protocol beside
  `ChatProvider`, which is unchanged: a provider that has it says, for an answer's
  `native`, how many thinking blocks go back with it when it is sent again
  (`thinking_blocks`). Only the real-call check asks it, to say whether an answer
  with thinking was sent back; a provider without it is one the check says it does
  not know about. The Claude adapter has it: it counts the thinking and redacted
  thinking blocks that its rule for a fallback keeps (below), and none for an
  answer with no `native`.
- Five **failures**: not configured, the key refused, rate limited (with the wait in
  whole seconds when the provider gave one), overloaded, and any other error. None
  carries a response body or any text of the provider's (5.6).

**What a provider is shown** (`app/chat/shown.py`), a pure function of the stored
messages and the day the conversation started, so the bytes sent for an old
conversation never change: the messages in order, except every message of a turn
the model refused, since a refused exchange sent again would be refused again (a
ruling of step C1); an assistant message with its `native` only when it ended with
`end` or `tool_use`, any other as its plain text and calls, and one with no part
left out; the results of one round, stored one message each, as one tool message;
and the first message of the athlete opened by one line, "This conversation started
on" the weekday and the day, "on the athlete's calendar." Nothing else that changes
between requests is added.

**The loop** (`app/chat/loop.py`, `run_turn`). One message of the athlete starts one
turn, named by the `client_id` the client gave it.

- **A new turn.** When the turns the athlete started on the day of their calendar
  reach `COACH_TURNS_PER_DAY`, a new `client_id` is refused with "The coach's limit
  of turns for today is reached", storing nothing. The count is of the athlete's
  messages stored that day, in every conversation, deleted ones included, since a
  deleted conversation was still asked. Otherwise an unfinished last turn is closed
  first, without asking the model: each of its calls with no result gets an error
  result, "The turn ended before this tool ran", and the turn ends `closed`, so the
  history a provider is sent is always whole. Then the message is stored, and the
  first of a conversation titles it (6).
- **Asking.** The provider is asked with the instructions, the tools and the
  conversation as shown, and its text is passed on as it comes. When its answer
  ends, the assistant message is stored whole, in one short transaction, with the
  call's token counts. Its tool calls are run one after another, each in a short
  database session of its own that is never committed, and each result is stored as
  a message of its own as soon as it exists, so a cut loses none. Then the provider
  is asked again.
- **How a turn ends,** and what the athlete is told:
  - `end`: the coach finished. The number check runs and its list is stored on that
    message (15.4).
  - `max_tokens`: the answer reached `COACH_MAX_OUTPUT_TOKENS`. Its text is kept and
    its calls are not: "The reply reached its length limit. Ask the coach to go on."
  - `refused`: the model declined. Its text is kept, and the turn is left out of what
    is sent later: "The model declined to answer this".
  - `rounds`: `COACH_TOOL_ROUNDS` rounds of tools, counted over the turn as stored,
    have run, and the provider is not asked again: "The coach stopped here. Ask it to
    go on."
  - `time`: `COACH_TURN_SECONDS` of this request have passed, looked at before each
    event of the provider and before each tool call. Same sentence.
  - `stopped`: the athlete stopped it, or the connection closed: "You stopped the
    coach."
  - `closed`: a new message came while the turn was unfinished: "This answer was
    left unfinished when a new message was sent."
  At a time bound or a stop the answer being read is closed, the text received so
  far is stored as a `stopped` message, and every call left without a result gets
  an error result.
- **A provider's failure** ends the request with its sentence and leaves the turn
  unfinished: the text of that answer is not stored, and the same `client_id`
  continues the turn. The sentences: "The coach is not connected: no model provider
  is set", "The model provider did not accept the API key", "The model provider's
  rate limit was reached" (with the wait when there is one), "The model provider is
  overloaded", and "The model provider could not be reached" for any other failure,
  an answer that never said how it ended or one that breaks the contract included.
- **No database connection** is held while the provider is asked or while an event
  is passed on: every read and write is a short session of its own, opened and
  closed between the two, and a test holds it. Every fixed sentence of a turn is in
  `app/chat/sentences.py`; none carries a value, and the only value a failure
  carries is a rate limit's wait, beside its sentence.

**Try again** (a ruling of step C1). The same `client_id` sent again is the same
turn, and the text sent with it is ignored. A finished turn is replayed from what is
stored, asking nothing of the model, even over the day's ceiling: its text, then its
end. An unfinished turn, such as one the host cut or one whose provider failed, is
continued from what is stored: its text is sent first, so the screen shows the whole
reply, the calls with no stored result are run (every tool only reads, so running
one again is safe), and the provider is asked again. The rounds count over the turn
as stored, the time over this request. So a message is safe to send twice.

**Stop and a closed connection** (a ruling of step C1). There is no route for Stop:
the client closes the connection. However the response ends, it sets the turn's
stop, which the loop asks for at every event of the provider and before every tool
call; the turn then ends as at the time bound, `stopped`, and the provider's answer
is closed, so nothing more is generated or paid for. While the model thinks with
nothing to show, the library passes no event on (it drops the provider's own
keep-alives itself), so the loop notices at the provider's next event. The
connection is closed at once all the same, but the conversation stays taken until
then: in the worst case, a provider that sends nothing, about three times
`COACH_TURN_SECONDS` and the library's pauses between its tries, about four and a
half minutes with the defaults. A new message or a delete meanwhile is refused with
"The coach is still answering in this conversation" (16). How long the model is
silent while it thinks is **Verify** (R70).

**One turn at a time** (a ruling of step C1). The conversations with a turn running
are held in the process's memory (`CoachTurns`, on `app.state`): the route takes the
conversation without waiting and refuses when it cannot, and the turn frees it
whatever happens. It rests on one process (5.4) and dies with it, so a restart
cannot leave a conversation taken. The number of a message, taken once in its
conversation, is the backstop: a second writer fails instead of interleaving (6).

**The stream** (`app/api/coach_stream.py`). The loop blocks while the model thinks,
so the turn runs in one worker thread of its own, which puts each event, already
written as a server-sent event, on a bounded queue; the response reads the queue,
writes a keep-alive comment after every 10 seconds of silence, and never waits for
the thread. A thread whose events nobody reads gives up after 30 seconds with a full
queue and sets the stop. An exception of ours ends the stream with "The coach's
answer was interrupted by an error on the server", logged by its type only, and
leaves the turn as stored, which the same `client_id` continues.

**The Claude adapter** (`app/chat/providers/anthropic.py`), the one module that
imports `anthropic` (5.2).

- **The client** is built from the settings the first time the coach needs it, and
  kept, so turns share one (`provider_once`). The library's own retries, two, are
  kept, and no retry loop is ours. No read of an answer waits longer than
  `COACH_TURN_SECONDS`, where the library's default is ten minutes, and a connection
  is given 5 seconds. A read given up is a provider error, which leaves the turn
  unfinished (above).
- **The request** is a pure function of what it is given, and is always sent through
  `client.beta.messages.stream`: the model, `COACH_MODEL`; `max_tokens`,
  `COACH_MAX_OUTPUT_TOKENS`; the instructions as one system block with a cache mark,
  which caches the tools before it too; the tools in their order, each `strict`, its
  schema as `closed_schema` made it, Pydantic's own with every object closed (its
  `format` of a date or a UUID kept); each neutral message as one message of the
  API, an assistant message as its `native` blocks when it has them, else its text
  and calls, a tool message as one user message of its results, and two user-role
  messages in a row sent as two; one more cache mark, on the last block of the last
  message; thinking adaptive, with `block_binding` set to `drop_block` and its beta
  `thinking-binding-controls-2026-08-01`; the effort, `COACH_EFFORT`, as
  `output_config`; and, with `COACH_FALLBACKS` on, `fallbacks="default"` and its beta
  `server-side-fallback-2026-07-01`. No sampling parameter, no forced tool choice
  and no prefill.
- **Append-only.** Anthropic's documentation, read on 2026-12-08, says Opus 5.5 binds
  each thinking block to the system prompt, the tools and every earlier message. So
  no message once sent is ever changed or merged, and a property test over made-up
  conversations of every shape the loop stores holds that a later request starts
  with every message of an earlier one. The prompt and the tools still change with a
  deploy, and since step C2 the instructions change with the methodology chosen and
  its notes (15.4), so every request asks the API to
  drop a thinking block whose history changed rather than fail (a ruling of step
  C1); the number of blocks it dropped is logged, by reason, and nothing else of
  them.
- **The cache.** Nothing volatile enters the instructions or the tools: tests hold
  the same bytes for any conversation and at two clock times. Anthropic's cache of a
  marked prefix lives five minutes by default, so after a longer pause the next
  request pays for the stable prompt again once (left as it is, a ruling of step
  C1; R66). The token counts of every call are stored, so reads from the cache can
  be seen (6).
- **The answer.** Text as it comes; every other event the library passes on is
  `Alive`. At the end the stop reason is read first: `end_turn` and `stop_sequence`
  are `end`, `tool_use` is `tool_use`, `max_tokens` is `max_tokens` and `refusal` is
  `refused`; any other, such as `pause_turn`, `model_context_window_exceeded` or
  `compaction`, is a provider error, which the loop cannot go on from. Tool calls are
  taken only from an answer that asked for tools. `native` is each content block as
  the library serializes it, and the model that answered is the final message's.
- **The refusal fallback,** on by default (decided by the athlete on 2026-12-08), lets
  Anthropic answer a request its model refuses with another Claude model. The
  conversation stays pinned to the model it asked for. The answer's `native` is
  stored as it came, its `fallback` block included, with the model that wrote it,
  and is sent back by Anthropic's rule: the thinking, redacted thinking and tool use
  blocks before the answer's last `fallback` block are left out, every `fallback`
  block stays where it was, and the rest goes back as it came; the tool calls of such
  an answer are those after its last `fallback` block. A test pins the rule on
  made-up answers.
- **Errors**, most specific first: `AuthenticationError` and `PermissionDeniedError`
  are the key refused; `RateLimitError` a rate limit, with the `retry-after` wait only
  when it is whole seconds; `OverloadedError` overloaded; an error event inside a
  stream that began well, by its type; and any other API error, a timeout, a cut
  connection, a stream that ended before its answer or an answer that cannot be read
  are a provider error. Each is logged by its class and HTTP status only.

**The stand-in provider** (`backend/tests/chat/standin.py`) is the provider of every
test of the loop and the routes: it answers each call from its script of events or
errors, records what each call was given, and fails the test when asked for an
answer that was not scripted. The adapter is tested on the library itself over
httpx2's `MockTransport`, with made-up streams, never captured ones. No test, check
or CI run reaches a model API.

**The real-call check** (`app/chat/check.py`), run as
`docker compose exec backend python -m app.chat.check`. It goes through Compose
because its settings need a database URL, which Compose pins to the local database,
and the key from `.env`; it opens no database connection, reads no stored data and
sends nothing of the athlete. It loads the installed methodologies and checks their
notes as the application does, builds the provider from the settings, as the
application does, and asks two made-up questions, one after the other. Nothing else
in the repository asks a model anything. It is a paid call, run by the checker only
on the athlete's yes for that run (decided by the athlete on 2026-12-08).

- **The first question** (step C1). One fixed sentence of instructions, one fixed
  question and a made-up tool, `get_fixed_number`, strict, with no arguments, which
  always gives `{"number": 42}`, beside the definitions of the seven real tools, so
  the provider is shown every schema the coach sends. When the model calls a tool,
  it asks once more, with the first answer sent back in its `native` form and each
  call answered, any other tool with an error result and nothing run. At most two
  calls, each of at most 2,000 output tokens. It prints the provider and the
  configured model; for each call the model that answered, the stop reason, the four
  token counts, how many pieces of text came, and whether a tool call arrived and
  its name matched; for the second whether it read from the cache; whether the
  final text holds 42; the wall time in whole seconds; and one closing sentence,
  "The coach's provider answers as the adapter expects." when it held.
- **The second question** (step C2, decided by the athlete on 2026-12-08), asked only
  when the first held. It is sent the coach's real instructions, with the coach
  notes of the first installed methodology, in the loader's order, that has notes,
  or the prompt alone when none has; and a made-up tool of its own,
  `get_made_up_week`, which reads nothing and always gives the same invented week,
  beside the real tools' definitions. The question says it is a check with invented
  data, sets a small puzzle about four invented riders, to make the model think
  before it calls the tool, and asks for the tool and a two-sentence answer: the
  puzzle's answer and a fact of the tool's result. At most two calls, each held to
  `COACH_MAX_OUTPUT_TOKENS`, with the effort, the fallback and the thinking the
  settings give, as in a turn. It prints which instructions it sent (the id of the
  methodology whose notes they hold, or none) and their words; for each call what
  the first question prints, and when its first event came, its longest silence
  between two events, its wall time and its count of events; how many thinking
  blocks the first answer carried, or "not known" for a provider that cannot tell
  (`CountsThinking`, above); "An answer with thinking was accepted when sent back."
  when the first answer carried thinking and the second call was accepted, else
  "This run did not show that an answer with thinking is accepted when sent back.";
  whether the final text holds the puzzle's answer and the tool's fact; and "The
  second question held as the adapter expects." when it held. It holds when both
  calls were accepted, a tool call arrived and the last answer ended with text. A
  wrong answer, a real tool called or no thinking are printed and fail nothing:
  they are observations.

It never prints the key, a header, a response body, the model's text or an
exception's message: only counts, timings, stop reasons, model names, a
methodology's id and yes or no. A failure is the class of the contract's error and
its fixed sentence, and the adapter's warning line goes to standard error. Its exit
status is 0 when both questions held, 1 when either did not (the second is not
asked when the first did not hold), and 2 when no provider or key is set.

**The second question has not been run for real** when step C2 is written: it runs
only on the athlete's yes for that run, and is recorded here when it is.
**The first question was run once,** by the checker on the athlete's yes, on
2026-12-08, on head
`211bcdc`. The branch's worktree had no `.env` and no backend container of it was
running, so it was not `docker compose exec`: it was a throwaway Compose run of the
branch's code under a project name of its own,
`docker compose run --rm --no-deps backend python -m app.chat.check`, with a second
Compose file outside the repository that only pointed the service's `env_file` at
the athlete's `.env`. It started no database and published no port, and the network
and empty volume it created were removed afterwards. It printed, in full:

```
Provider: anthropic, configured model claude-opus-5-5
Call 1: answered by claude-opus-5-5, stop reason tool_use
  tokens: input 4, output 30, read from cache 0, written to cache 2574
  text pieces: 0; tool call arrived: yes; its name matched: yes
Call 2: answered by claude-opus-5-5, stop reason end
  tokens: input 2, output 8, read from cache 2574, written to cache 44
  text pieces: 1; tool call arrived: no
  read anything from the cache: yes
Final text holds 42: yes
Wall time: 3 s
The coach's provider answers as the adapter expects.
```

Its exit status was 0, with nothing on standard error. A first try the same day
stopped with exit status 2 and "The coach is not connected: no model provider is
set." before any call was sent, because the two settings were not in the `.env`
yet; nothing was spent on it.

**Settled** by that run on 2026-12-08: the provider accepted both requests as the
adapter builds them. That covers the model id `claude-opus-5-5`, which the answers
named too; the effort, which was the default, `medium`, since `COACH_EFFORT` was
not set in that run; strict tools whose schemas carry `format`, the seven real
tools' definitions sent beside the made-up one; the binding control with its beta,
and the fallback with its beta, which were in both requests, since `COACH_FALLBACKS`
was not set in that run and is on by default, as far as being accepted in a request
goes; the cache marks, 2,574 tokens written by the first
call and 2,574 read by the second; an answer sent back in its `native` form with its
tool call answered, which the second call accepted and ended with `end`; and the
stop reasons `tool_use` and `end_turn`, read as the contract's `tool_use` and `end`.

**Verify,** each until what is named beside it settles it (decided by the athlete
on 2026-12-08):

- That an answer sent back with thinking blocks in it is accepted. The first
  question did not print whether its answer held a thinking block, and 30 output
  tokens on a trivial question make it unlikely that it did. The second question
  settles it: it counts the thinking blocks and says whether an answer with them
  was accepted when sent back.
- How long the model is silent while it thinks, during which a stop and the time
  bound wait, against the keep-alive of 10 seconds (R70). The second question
  measures the longest silence of each call; the athlete's first turns show it in
  use.
- That the real instructions with notes are accepted and cached, and how many
  tokens they take: the second question prints its token counts and whether the
  second call read from the cache.
- Which model an answer of the fallback names: the adapter reads the final message's
  `model`. No fallback can be provoked in the check; it stays open until a real
  turn shows one.
- How long the host lets the stream run, and whether its proxies hold the events
  (7.2, R69): the athlete's first turns on the deployed service, which no check run
  from Compose can reach.

**What leaves the application,** in words, as `GET /coach` lists it for the Coach
section of Settings (4.4, 16). With every turn: the athlete's messages to the
coach, its earlier replies in the same conversation, the day the conversation
started, and the coach's instructions, which since step C2 carry the coach notes of
the methodology chosen, public text of the application: "The coach's instructions,
with the coach notes of the methodology you chose, which are public text of the
application and hold nothing about you." When the
coach reads it, what each tool returns (15.3), one sentence per tool, kept with the
tools so that a new tool fails a test until it has one. Never: streams, positions,
the athlete's name, Intervals.icu's ids, the password. Not read at all yet: sleep,
HRV, resting heart rate and the heart-rate weighting. What is sent goes to
Anthropic, a third party (R68).

---

## 16. API

REST, JSON, session-cookie auth. Routes in the table are relative to `/api/v1`, except
the job routes, which are written in full. The API describes itself in an OpenAPI
document.

**The frontend's types are written by hand** after the response models. Building
them from the OpenAPI document was the plan, but the usual generator needs
TypeScript 5 and the frontend is on TypeScript 7, whose package no longer carries
the compiler interface the generator uses (checked on 2026-11-30). What keeps the
two sides together instead is a set of made-up example answers, one per route, in
`frontend/src/test/examples`: a backend test says each is exactly what its route's
response model sends, and the frontend's type check says each has the shape its
types expect. Look again when a generator runs on TypeScript 7.

Every answer of the API, and `/health`, carries `Cache-Control: no-store`: the
answers hold health data, and a stored `/health` would call a sleeping service awake.

| Area | Routes |
|---|---|
| Auth | `POST /auth/login`, `POST /auth/logout`, `GET /auth/me` |
| Athlete | `GET/PUT /athlete`, `GET /athlete/thresholds` (what holds and what held before), `POST /athlete/thresholds` (confirm a value), `POST /athlete/thresholds/css-from-test` (the CSS of two test times; writes nothing), `GET /athlete/thresholds/intervals` (asks Intervals.icu; 409, 502 or 503 when it cannot), `GET /athlete/threshold-proposals` (what the rides show, from stored curves). All are built: `GET/PUT /athlete`, the profile, in step 1 of stage 3; the run's and the swim's thresholds and `POST /athlete/thresholds/css-from-test` in step 2 of stage 3 |
| Goals | `GET/POST /goals`, `PUT /goals/{id}` (change, set aside or take back). No route deletes a goal |
| Availability | `GET/PUT /availability` (the weekly template and its limits), `GET /availability/overrides`, `PUT/DELETE /availability/overrides/{date}` (set a single day, give it back to the week) |
| Preferences | `GET/PUT /preferences` |
| Methodologies | `GET /methodologies` (those installed and the athlete's choice), `GET /methodologies/{id}` (what one holds), `PUT /methodologies/chosen` (choose one) |
| Plan | `GET /plan` (what Generate would make now, what is missing, and the newest plan), `POST /plan/generate`, `GET /plan/weeks?from=&to=` (the weeks generated). Built in step 11 of stage 2. `GET /plan/sessions/{id}` (one planned session, its steps and its workout text), built in step 12. `GET /plan/brief?week_start=` (what a brief of the week Generate makes may hold, and what the methodology fills), built in the week brief of stage 3 |
| Sessions | `GET /sessions/{id}`. Not built: one planned session is read at `GET /plan/sessions/{id}` (Plan) |
| Commands | `POST /commands/preview` (the week before and after a list of commands, and the token; writes nothing), `POST /commands/apply` (stores the change), `GET /commands/options?week_start=` (what an edit of a generated week may hold now; writes nothing), `GET /changes?week_start=` (the history of a generated week; writes nothing). The first two are built in step 11 of stage 3, the options in step 12, the history in step 13. A revert is the eleventh command, `revert_change`, sent through the preview and the apply: the `POST /changes/{id}/revert` once listed here is not built and will not be, since a revert is a command like the others and gets the same preview, token and stored change (a ruling approved with the plan of step 13 of stage 3) |
| Activities | `GET /activities/{id}` (the detail of one activity), `POST /activities/{id}/dedup` (the athlete's word on its copies). A list of activities is what `GET /calendar` gives |
| Calendar | `GET /calendar?from=&to=` (planned, completed, matches, week summaries; since step 12 of stage 2 the planned sessions and the completed activities, and week summaries of both sides; matches come in stage 4) |
| Statistics | `GET /stats/load?sport=&from=&to=` (one series of daily load, fitness, fatigue, form and ramp), `/stats/power-curve` (the best power per duration over three periods), `/stats/thresholds` (not built: since step 5 of stage 3 the screen's thresholds over time read `GET /athlete/thresholds`, 4.3), `/stats/distribution`, `/stats/compliance`, `/stats/wellness`, `/stats/data-check` (days and rides, from stored data, with loads worked out with Intervals.icu's FTP when read, and `rides_on_another_ftp`, 8.8; since step 3 of stage 3 also `runs_and_swims`: the tolerance, `runs` and `swims` each as compared and agreeing, `on_another_threshold`, and every run and swim compared, newest first, with its day, name, Intervals.icu id, sport, our load on Intervals.icu's threshold, `intervals_pace_load`, the difference and whether it agrees, and no `met`, 8.8; since step 4 of stage 3 also `heart_rate`: `weighting_set`, the tolerance, `rides_with_power`, `outdoor_rides`, `runs`, `swims` and `others` each as compared and agreeing, `on_other_heart_rates`, and every activity compared, newest first, with its day, name, Intervals.icu id, group, our heart-rate load on Intervals.icu's heart rates, `intervals_hr_load`, the difference and whether it agrees, and no `met`; with no weighting set the counts are none and the list is empty, and the weighting itself is never in it, 8.8), `/stats/data-check/power-curve` (asks Intervals.icu; 409, 502 or 503 when it cannot; it also lists the rides set aside for flagged power, 8.8) |
| Sync | `GET /sync/status`, `POST /sync/run`, `POST /sync/backfill?months=&confirm_deletions=`, `POST /sync/streams`, `GET /destinations/checklist`. The last is not built: the checklist on Settings asks the server nothing (4.4, step 13 of stage 2) |
| Publish | `GET /publish/status` (what a publish would do now, from our database alone), `POST /publish/run` (publish now; 409, 502 or 503 when it cannot). Built in step 13 of stage 2 |
| Coach | `GET /coach` (whether the coach is connected, and what talking to it sends), `GET/POST /coach/conversations`, `GET/DELETE /coach/conversations/{id}`, `POST /coach/conversations/{id}/messages` (a turn, streamed). Built in step C1 of the coach, in place of the sketch `POST /chat/messages` and `GET /chat/messages`; read by the coach's panel and the Coach section of Settings since step C2 (4.4, 4.6) |
| Webhooks | `POST /webhooks/intervals` (secret in payload) |
| Jobs | `POST /api/internal/jobs/{sync,drift,adapt,publish}` (the job secret as a bearer token; a status and no body, 5.5). Only `sync` and `publish` are built, `publish` in step 14 of stage 2 |

`GET /health` sits at the root, outside `/api/v1`, and needs no session. It answers
without touching the database, so the frontend can tell "waking up" from "broken".

**`GET /calendar`.** `from` and `to` are days on the athlete's calendar, both needed
and both included, for a period of at most 92 days. The answer is always whole
weeks: every week that shares a day with the period, each with its seven days, the
activities of each day and what the week adds up to (4.1). So a single day is
answered with its week and a month with four to six weeks, and where a week starts
is known to the backend alone. The answer also says which day today is for the
athlete, the athlete's time zone, and the last day of the daily series. Each
activity says which kinds of flag its recording carries (7.4), each kind once:
a card needs to know that there is something, not where.

Since step 12 of stage 2 the answer carries what is planned too (4.1). Each day
has `planned`, its planned sessions by start, each with the fields of a session as
`GET /plan/weeks` lists one, from the generated week of its Monday as the newest
plan that generated it stored it. Each week has `planned`: null for a week nobody
generated; otherwise `sessions`, `seconds` and `load`, how many sessions it has
and the sums of their lengths and planned loads, worked out when read, and
`intensity`. `intensity` is null for a week with no planned time. Otherwise it has
`zones`, low, moderate and high, each with its `zone`, `seconds`, its `share` of
the week's planned time, the `target`, `min` and `max` of the week's phase in the
methodology file the plan was made with, and `verdict`: `within`, `below_min` or
`above_max`, by `W-DIST`'s rule with the short week's tolerance (11.1). Those four
are null when the target is not shown, and `no_target` says why; it is null when
the target is shown. Its `case` is `changed` when the installed file has another
hash than the plan's, or `gone` when that file is no longer installed, each with
its sentence: "The methodology file has changed since this week was planned, so
its target is not shown." or "The methodology this week was planned with is no
longer installed, so its target is not shown." (a ruling of step 12). Nothing
pairs a session with an activity. Before the first sync the answer has no week,
so nothing planned either. The route writes nothing. Since step 11 of stage 3 a
day's `planned` lists the listed sessions, a skipped one among them with
`skipped` true, and no deleted one, each with `origin` and `locked` too (below,
`GET /plan/weeks`); a week's `sessions`, `seconds`, `load` and `intensity` are of
the sessions that stand, so a skipped one is listed and counted in none of them
(rulings of step 11 of stage 3). Since step 12 of stage 3 a generated week's
`planned` also has `edited` and `warnings`, as `GET /plan/weeks` says them of the
same week, and each planned session `warned` (below).

A separate `GET /activities?from=&to=` was planned and is not built: nothing would
read it that the calendar route does not already give.

**`GET /activities/{id}`** takes our own id of an activity, the one the calendar
route lists it under, and answers with its stored numbers, the other recordings
of the same workout (4.1), and every stretch a stream check flagged (7.4): its
kind, where it starts and ends in seconds from the start of the recording, and
what of ours it is left out of. It reads a few columns and never the stored payload. An
activity that is gone from Intervals.icu answers 404 like one that was never
stored, with a fixed sentence the frontend repeats. `ftp` is the FTP stored with
the load of ours (8.5), and `ftp_source` whose it was, `ours` or `intervals`. Both
are given only with a load of ours and are null together otherwise, also when
Intervals.icu recorded an FTP for the ride.

Since step 3 of stage 3 (2026-12-07) the detail also has `intervals_pace_load`,
Intervals.icu's load from pace, for a run or a swim only and null on any other
activity; and `pace_load`, `threshold_pace` and `threshold_pace_source`: a run's or
a swim's stored load of ours, whichever threshold it used, with that threshold as
stored, seconds per kilometre or per 100 m, and whose it was. The three are null
together on a run or a swim with no load of ours, and on any other activity, which
has `ftp` instead. `load` and `load_source` stay what the activity brings (8.9):
for a run or a swim whose load of ours is on Intervals.icu's threshold, that is
Intervals.icu's own load, while `pace_load` still gives ours (4.1).

Since step 4 of stage 3 (2026-12-07) the detail also has `hr_load`, `load_lthr`,
`load_max_hr`, `load_rest_hr`, `hr_source`, `hr_load_counts` and `intervals_hr_load`:
the stored heart-rate load of ours, whichever heart rates it used; the LTHR, maximum
and resting heart rate it was worked out with, in beats per minute; whose the LTHR
and the maximum were, `ours` or `intervals` (the resting heart rate is always the
wellness record's of the day); whether it counts, which is whether `load` is ours
(8.9); and Intervals.icu's own heart-rate load. The seven are null together with no
heart-rate load of ours: a ride with power, and an activity whose load of ours is
from pace or that has none. Intervals.icu's heart-rate load is given only beside a
heart-rate load of ours (a ruling of step 4 of stage 3). A run's or a swim's
`pace_load`, `threshold_pace` and `threshold_pace_source` are now given only when
its load of ours is from pace, not when it is a heart-rate load (a ruling). The
names of the fields are rulings of step 4 of stage 3.

**`POST /activities/{id}/dedup`** takes `{"choice": "counts" | "alone" | "rules"}`
(7.3): this recording counts, it is no copy of anything, or what was said is taken
back. It answers with the activity's detail as it is after the choice, which also
says what was chosen. The same choice twice leaves things as they are, so it is
safe to send again. It answers 404 for an activity that is gone, and 409 while a
sync runs.

**`GET /athlete`** (step 1 of stage 3) answers with the profile of 3.1:
`timezone`, the time zone the last sync copied from Intervals.icu's profile, and
`sports`, the sports practiced, always in the order bike, run, swim (a ruling of
step 1 of stage 3). Units are not in it: they are metric. Before the first sync
there is no athlete: `timezone` is null and `sports` is empty. It writes nothing.
Since step 4 of stage 3 it also answers `hr_weighting`, the weighting of the
heart-rate load: 1.67, 1.92 or null, as it starts, and null before the first sync
(3.1).

**`PUT /athlete`** takes `{"sports": [...]}`, one to three of `bike`, `run` and
`swim`, each once, in any order, and nothing else: the time zone is changed in
Intervals.icu, not here (decided by the athlete on 2026-12-05, step 1 of stage 3).
It stores the set in the order bike, run, swim and answers with the profile as it
then stands. A body it cannot take, such as an empty list, a sport unknown or named
twice, a time zone or any other field, is refused by the framework with its own
422, a list with no sentence of ours, before anything else (a ruling of step 1 of
stage 3). Before the first sync it then answers 409 "There is no athlete yet. Sync
with Intervals.icu first", having written nothing. It holds the athlete's row while
it writes and reads the sports again under that lock (a ruling of step 1 of stage
3), and writes them only where they differ: the same set twice, in any order,
writes nothing, so it is safe to send again. It takes no sync lock: a sync copies
the time zone and never writes the sports.

- **Since step 4 of stage 3** (2026-12-07) it takes
  `{"sports": [...], "hr_weighting": ...}`, both always sent: the weighting is one
  of the two published constants, 1.67 and 1.92, as a number, or null for none
  (decided by the athlete with the step's plan; that it is always sent, strict and
  never text, is a ruling of step 4 of stage 3). Leaving it out, text, or any
  other number is refused by the framework with its own 422; for a number that is
  not one of the two, its entry says "the heart-rate weighting is 1.67, 1.92 or
  none" (a ruling). It writes the weighting under the same lock, only where it
  differs, and the answer gives it. After the transaction, on every save, it
  rebuilds every activity's load and then the daily series before it answers,
  both waiting for a rebuild that is running, as a confirmed threshold does
  (8.5); a retry finishes a first attempt that was cut after the weighting was
  stored. The answer says nothing of the loads.

**`GET /athlete/thresholds`** answers with the thresholds of 3.1, always all of
them in this order (decided by the athlete on 2026-12-06, step 2 of stage 3): the
bike's FTP, LTHR and maximum heart rate, the run's threshold pace, LTHR and maximum
heart rate, and the swim's CSS, and since step 4 of stage 3 the swim's LTHR and
maximum heart rate after it, nine in all, each named by `sport` and `kind`, whether the
sport is practiced or not. For each, the value that holds today, its first day,
its source and when it was confirmed, then the values that held before it, and
the lowest and highest a value may be (3.1), in the unit of its kind: a threshold
pace in whole seconds per kilometre, a CSS in seconds per 100 m, whole or half. It
also says which day today is for the athlete, the last day a value may hold from.
Before the first sync that day is null and nothing holds.

**`POST /athlete/thresholds`** takes `{"sport": ..., "kind": ..., "value": ...,
"pace": ..., "valid_from": ..., "source": "manual" | "imported" | "estimated"}`:
typed, taken from Intervals.icu, or our estimate. The pair of `sport` and `kind`
is one of the nine (seven before step 4 of stage 3). An FTP or a heart rate comes as `value`, a number, never text
(`value` is strict, a ruling of step 2 of stage 3); a threshold pace or a CSS
comes as `pace`, text as the athlete writes it, `4:05` or `1:40.5`, which the
server reads (decided by the athlete on 2026-12-06, step 2 of stage 3; the name
`pace` is a ruling of the step). The other field is left out. The day may be left
out and is then today. It answers with the thresholds as they are afterwards. It
adds a row and edits none; a value that already holds on that day adds none and
keeps its source, so it is safe to send again.

- **What it refuses, in this order.** A body it cannot take, a pair that is not a
  threshold (the run's FTP, the swim's FTP; before step 4 of stage 3 the swim's LTHR too), a pace sent as a number or a number
  as text, both fields or neither, is refused by the framework with its own 422,
  a list with no sentence of ours, before anything else (a ruling of step 2 of
  stage 3). Before the first sync it then answers 409 "There is no athlete yet.
  Sync with Intervals.icu first", a pace badly written included, having written
  nothing. A pace badly written answers 422 with a fixed sentence: "A pace is
  written as minutes and two digits of seconds, like 4:05", or for a CSS "A CSS is
  written as minutes and two digits of seconds, like 1:40, or with a half second,
  like 1:40.5". A value that cannot be answers 422 with a fixed sentence the
  frontend repeats, as before; for a pace the bounds are written as paces, as in
  "A threshold pace is between 2:30 and 10:00 per kilometre" and "A CSS is
  between 0:50 and 5:00 per 100 m". The run's LTHR and maximum heart rate are
  held against each other in the bike's sentences, and never against the bike's;
  since step 4 of stage 3 so are the swim's.
- **The source `estimated`** is for the bike's FTP only; for another threshold, the
  run's and the swim's included, it answers 422 "Only the FTP has an estimate of
  ours" (decided by the athlete on 2026-12-06, step 2 of stage 3). The server
  works the estimate out again in the same transaction (8.2), and unless the
  value is its own whole-watt estimate at that moment it answers 409 with a fixed
  sentence, having written nothing: the rides may make the value ours again. The
  verdict plays no part, and rides that still wait do not block it.
- **A confirmed FTP** rebuilds every activity's load and then the daily series
  before the answer (8.5), which adds `loads_changed`: how many activities had
  their load, or the FTP behind it, worked out again. It rebuilds also when the
  value already held, so sending it again finishes a first attempt that was cut
  after the value was stored. Only the bike's FTP: a refusal rebuilds nothing,
  and neither does a heart rate, nor any of the run's and the swim's thresholds,
  whose loads are step 3 of stage 3 (decided by the athlete on 2026-12-06, step 2
  of stage 3); their `loads_changed` is 0.
  - Since step 3 of stage 3 (decided by the athlete on 2026-12-07) a confirmed
    threshold pace of the run or CSS of the swim does the same: both rebuilds
    before the answer, and `loads_changed` counts the activities whose load, or
    the threshold behind it, changed. A heart rate, the run's included, and a
    refusal still rebuild nothing, and their `loads_changed` is 0.
  - Since step 4 of stage 3 (decided by the athlete on 2026-12-07) every
    threshold does the same, an LTHR or a maximum heart rate of any sport
    included: both rebuilds before the answer, and `loads_changed` counts the
    activities whose load, or what is behind it, changed, a heart rate reaching
    the heart-rate loads of its sport (8.5). Only a refusal rebuilds nothing.
- It takes no sync lock, so it is never refused because a sync is running: a
  sync writes nothing that depends on a threshold but these two rebuilds, and
  they read committed rows. Instead, both rebuilds wait for one that is running.
- The spec had no route that writes a threshold. It counted on the
  `ApplyThreshold` command (12.1), and commands come in stage 3. Until then,
  confirming is this route.

**`POST /athlete/thresholds/css-from-test`** (step 2 of stage 3) takes
`{"time_400m": ..., "time_200m": ...}`, the two test times as the athlete writes
them, minutes and two digits of seconds like `6:40`, and nothing else; the names
are a ruling of step 2 of stage 3. It answers `{"css": ...}`, the CSS in seconds
per 100 m, whole or on a half second, worked out by the rules (8.4). It reads no
table, needs no athlete and writes nothing: the test times are not kept, and the
CSS holds only once it is confirmed through `POST /athlete/thresholds` with its
day, like any other value (decided by the athlete on 2026-12-06, step 2 of stage
3). So it is safe to send twice, and it answers the same before the first sync. A
body it cannot take, such as a field missing or another field, is refused by the
framework with its own 422. Test times that give no CSS answer 422 with a fixed
sentence: "A test time is written as minutes and two digits of seconds, like
6:40", "A test time has to be above zero", "The 400 m time has to be slower than
the 200 m time", or "Those test times give a CSS outside 0:50 to 5:00 per 100 m".

**`GET /athlete/thresholds/intervals`** asks Intervals.icu's sport settings (7.1)
and answers with what they hold for the bike, the run and the swim, in the order
of `GET /athlete/thresholds`, leaving out what is not set there, and with whether
the bike's FTP is the one kept for the trainer. Since step 2 of stage 3 it answers
the run's threshold pace, LTHR and maximum heart rate and the swim's CSS too, read
from the groups 7.1 names: a threshold pace in whole seconds per kilometre or per
100 m, worked out from Intervals.icu's threshold pace read as a speed in metres
per second (a **Verify** of 7.1, R49), and left out when it falls outside its
threshold's bounds. Before step 4 of stage 3 it never answered the swim's heart
rates; since then it answers the swim's LTHR and maximum heart rate from the
swims' group too. It stores nothing.

**`GET /athlete/threshold-proposals`** answers with what the rides show for each
threshold the athlete model estimates, so far only the bike's FTP (8.2). It works
the estimate out from the stored curves when it is asked, because the period ends
today, and writes nothing. The answer says which day today is for the athlete, and
holds one entry per threshold:

- `verdict`, one of the six of 8.2, and `in_force`, the FTP that holds today, null
  when none does;
- `first_day` and `last_day`, the 90 days on the athlete's calendar; `rides`, how
  many rides of them had a curve read; and `waiting`, how many still wait for their
  streams or their numbers;
- `estimate`, null when no ride of the period reaches 20 minutes: `value` in whole
  watts, which confirming would store, `watts` unrounded, `share` (0.95), `best`
  (the best 20 minutes, their day and the id and name of their ride), `difference`
  from the FTP in force (null with none), `margin` (0.02), and `cross_check`, null
  with fewer than two of its durations: `critical_power`, `difference` from the
  unrounded estimate, `tolerance` (0.03), `supports`, and the `efforts` that
  entered the fit, each with its seconds, watts and day.

Every number is the rules' own: the screen works none out. Before the first sync
`today` is null and there is no entry.

**The athlete's inputs** (3.2 to 3.4): the goal, the availability, the
preferences and the methodology chosen. Their routes share these terms:

- Today is today on the athlete's calendar, worked out from the time zone stored
  for the athlete, so near midnight it may be another date than in UTC.
- Before the first sync there is no athlete: a read answers with nothing stored,
  and a write answers 409 "There is no athlete yet. Sync with Intervals.icu
  first", having written nothing.
- A value that cannot be answers 422 with the first fault in the order of 3.2 to
  3.4, as a fixed sentence with no full stop and no value of the athlete's, which
  the frontend repeats. What the screen cannot send at all, such as a wrong type,
  an unknown weekday or sport, or a date that is not one, is refused by the
  framework before anything else, with a list of its own that the frontend does
  not show. A distance or weekly hours sent as not a number or an infinity
  reaches the rules and gets their sentence.
- 409 is for what cannot be written now, 404 for what is not there.
- Each write holds the athlete's row until it is done, so two writes cannot each
  judge the rules on what the other is about to change. None takes the sync lock. A
  sync writes none of the tables these routes write, and of what it may change on
  the athlete's row, these routes read only the time zone, from which today is
  worked out.
- Each write writes only what differs, so the same write twice writes nothing the
  second time.

**`GET /goals`** answers with `today`, `last_day`, the latest day an event may be
on (730 days on), the bounds of 3.2, `in_force`, the event in force or else the
base, and `earlier`, the other events, past and set aside, the latest day first and,
of one day, the latest made first. Each goal says its `state` (`in_force`, `past`
or `set_aside`) and `can_take_back`, both worked out when read. The base has no id,
no name and no day, and its sports are the bike. A distance is in kilometres, a
duration in hours and minutes ("5:30"). Before the first sync `today`, `last_day`
and `in_force` are null and nothing is listed. It writes nothing.

**`POST /goals`** takes `{"type": "event", "name": ..., "discipline": "cycling",
"date": ..., "distance_km": ..., "duration": ..., "priority": "A" | "B" | "C"}`.
The distance and the duration may each be null or left out, and the priority is A
when left out. It stores the event to be in force and answers with the goals as
they then stand. It is refused, in this order: 409 before the first sync; 422 with
the first fault of 3.2; 409 "There is already an event. Change it or set it aside
first" while another event is in force. The event in force sent again, the same in
every field of 3.2, writes nothing and answers 200, so it is safe to send twice.

**`PUT /goals/{id}`** takes the same fields and `status`, `active` or `set_aside`:
one call changes the event, sets it aside or takes it back. It answers with the
goals as they then stand. It is refused, in this order: 409 before the first sync;
404 "There is no such goal" for an id the athlete has no event under; 409 "This
event's day has passed" when the stored event's day is before today, set aside or
not; 422 with the first fault of 3.2, whatever the status; and 409 "There is
already an event. Change it or set it aside first" when a set-aside event is taken
back while another is in force. Only the fields that differ are written, so the
same content twice writes nothing. There is no `DELETE /goals/{id}`: nothing
deletes a goal (3.2).

**`GET /availability`** answers with the athlete's time zone, whose clock the
windows are on, the seven days Monday first, each with its windows by start,
`max_sessions_per_day`, `weekly_hours_max` (null: the windows are the limit),
`windows_seconds`, the lengths of the template's windows added up, and the bounds
of 3.3. A window is `{"start": "HH:MM", "end": "HH:MM", "sports": [...] | null}`,
its sports in the order bike, run, swim and null for any sport. Before the first
sync the time zone is null, the seven days are empty and the limits are the
defaults. It writes nothing.

**`PUT /availability`** takes the week whole: `{"week": [{"day": "mon", "windows":
[...]}, ...], "max_sessions_per_day": 1 | 2, "weekly_hours_max": ... | null}`, each
of the seven days once, in any order. It replaces the template and its limits, so a
window stored and not sent is removed, and answers with the availability as it then
stands. It is refused, in this order: 409 before the first sync; 422 with the first
fault of 3.3, the days from Monday on, then the weekly hours. It leaves the
preferences as they are.

**`GET /availability/overrides`** answers with `today`, `last_day` (365 days on),
and the single days from today on, oldest first, each with its windows by start; an
empty list is a day the athlete is not available. A day that has passed stays
stored and is not listed. Before the first sync `today` and `last_day` are null and
nothing is listed. It writes nothing.

**`PUT /availability/overrides/{date}`** takes `{"windows": [...]}` and sets that
day's windows, replacing what it had; an empty list says the athlete is not
available. It answers with the single days as they then stand. It is refused, in
this order: 409 before the first sync; 422 "A day that has passed cannot be
changed" for a day before today, "A day can be set at most 365 days ahead" for a
day after `last_day`, then the first fault of a day's windows, said on its own
("Two windows overlap"). Today and `last_day` may be set. The same windows twice,
in any order, write nothing.

**`DELETE /availability/overrides/{date}`** gives that day back to the weekly
template and answers with the single days as they then stand, with 200. It is
refused with 409 before the first sync, and with 422 "A day that has passed cannot
be changed" for a day before today. Any other day without windows of its own,
after `last_day` included, changes nothing and answers 200, so it is safe to send
twice.

**`GET /preferences`** answers with `athlete`, whether there is an athlete to hold
them yet, `long_ride_day` and `rest_day`, each a weekday or null for no preference,
`easy_rides`, `trainer` or `outdoor`, and, since step 8 of stage 3, `long_run_day`,
a weekday or null for no preference, and, since the brick step of stage 3,
`bricks`, an object of weekday to kind of brick (`bike_run`, `swim_bike`,
`swim_run`, `swim_bike_run`) in weekday order, `{}` for none. Before anything is
saved, and before the first sync, it answers with the defaults: no days, the
trainer and no brick. It writes nothing.

**`PUT /preferences`** takes `{"long_ride_day": ..., "rest_day": ..., "easy_rides":
..., "long_run_day": ..., "bricks": {...}}` and answers with the preferences as they
then stand. `long_run_day` may be left out, which means null, so a body of stage 2
still works and clears a stored long run's day; the screen always sends it (4.4).
`bricks` may be left out too, which means none, and clears the stored bricks; the
screen always sends them (4.4). A key that is no weekday or a value that is no kind
is refused by the framework with its own 422. It is
refused with 409 before the first sync, and with 422 in the first of these fixed
sentences that applies, in this order (3.4): "The long ride and the rest day cannot
be the same day", "The long run and the rest day cannot be the same day", "The long
run and the long ride cannot be the same day", "The long run cannot be the day
after the long ride", and since the brick step of stage 3 "A brick cannot be on the
rest day", "A brick on the long ride's day must have a ride in it" and "A brick on
the long run's day must be a swim and then a run", each rule of a brick checked on
every brick before the next. It leaves the limits on the week as they are. The defaults
sent while nothing is stored make no row (6).

**The methodologies** (3.4, 9), built in step 8 of stage 2. They are read from the
files loaded when the application started (9.1), and the choice is one of the
athlete's inputs, under the terms above. A share is a fraction from 0 to 1 and a
duration whole seconds, as the file holds them, and each primitive speaks through
its own sentence, so the screen formats and computes nothing (D1, D2).

**`GET /methodologies`** answers with `athlete`, whether there is an athlete to
choose yet; `chosen`, the id of the installed methodology chosen, or null; `gone`,
the id stored when it is no longer installed, with `chosen` then null; and
`installed`, each with its id, name, version, summary and sports, by name and then
by id. Before the first sync the methodologies installed are listed, with nothing
chosen. It writes nothing.

**`GET /methodologies/{id}`** answers with what one installed methodology holds,
its blocks as the base file writes them: its summary's fields, the hash of its
file (9.1), its sources, its distribution (the three zones' target, min and max,
and the short week's `under` and `tolerance` in seconds), its key sessions a week
and per sport, its templates, key first and then fill, each with its name,
description, kind, sport, environment and category, its long session's share, the
sentence of its load progression, its rules in the file's order, each with the
invariant it bounds and its sentence, and each phase the file has, in the order
base, build, peak, taper, with its shares, key sessions a week, the sentence of
its load progression and, since step 9, its `weeks`: a whole number for a build or a
peak, and null for the base and the taper, which have no length of their own (9.2).
It needs no athlete and reads no database. An id that is not installed answers 404
"That methodology is not installed".

**`PUT /methodologies/chosen`** takes `{"id": ...}` and answers with the
methodologies as they then stand, as `GET /methodologies` does. It is refused, in
this order: 409 before the first sync, whatever the id; 404 "That methodology is
not installed" for an id that is not. It holds the athlete's row while it writes,
writes the id only where it differs, so the same choice twice writes nothing and it
is safe to send again, and leaves the limits and the preferences as they are.
Nothing clears a choice. `chosen`, the last part of its path, can never be the id
of a methodology (9.2).

**The plan** (4.2, 10.2), built in step 11 of stage 2. Its three routes are behind
the login. Every number is one the planner stored, or a sum of stored numbers,
so the screen formats and computes nothing (D1, D2). Today is the athlete's, as
for the inputs above.

**`GET /plan`** answers with what Generate would make now and the newest plan. It
writes nothing.

- `athlete`: false before the first sync, and then `today` and `next` are null,
  `missing` is empty and `plan` is null.
- `today`, and `next`: the week Generate makes (`week_start`, `week_end`) and
  `planned`, whether it already has a generated week, so that Generate would
  replace it. Since step 12 of stage 3 also `edited`: whether that generated week
  was changed by hand, a session of it changed by a command, skipped or deleted
  (`GeneratedWeek.edited`, a lock alone being no edit), false when it is not
  planned; the question before a week is replaced reads it (4.2).
- `missing`: what still stands in Generate's way, each with its `case`
  (`stale_sync`, `no_ftp`, `no_lthr`, `no_window`, `no_methodology`; since step
  10 of stage 3 `stale_sync`, `no_ftp`, `no_lthr`, `no_threshold_pace`, `no_css`,
  `no_window`, `no_run_window`, `no_swim_window`, `no_methodology`, by the plan's
  sports) and its sentence, in that order (4.4). The sentences keep their full
  stop.
- `plan`: null while no plan has been generated; otherwise the newest plan, with
  `made_on`, the athlete's day it was made; `week_start`, the Monday of the week it
  generated; `is_next`, whether that week is the one Generate makes now;
  `methodology`, its `id`, its `name` (null once the file is no longer
  installed), `installed`, and `changed`, whether the installed file's hash is
  another than the plan's (false for a file no longer installed, a ruling of step
  11, to review: that it is gone is said by `installed`); `event`, the A event's
  name and day, or null; `phases`, by first day, each with its name, first and last
  day and `no_week`, the sentence of a phase in which no week can be built, or
  null (10.2); `weeks`, oldest first, each with its Monday and Sunday, phase, kind,
  planned days, target load, `set_by` and `generated`, true for the first, the week
  the plan generated; and `made_from`: the FTP, the LTHR or null, the reference
  load, the fitness, the last day of the bike's series or null, as the plan's copy
  of the inputs holds them, and `thresholds_changed` (12.1). Since step 10 of
  stage 3 `made_from` holds `ftp` (null for a plan without the bike), `lthr`,
  `threshold_pace` and `css` (each null unless the plan's snapshot holds it),
  `reference_load`, `fitness` and `series_last_day`, the last day of the series
  of all sports when the plan was made (10.2); `thresholds_changed` compares every
  threshold the plan is made with, by its sports.

**`POST /plan/generate`** takes `{"week_start": "YYYY-MM-DD", "replace": true |
false}`: the Monday of the week meant, which is `next.week_start` of `GET /plan`,
and whether to replace that week when it is already planned and has not begun,
false when left out. A request without a session is refused with 401 "Not logged
in" whatever its body (`require_session`, on the router of the three routes).
Then a body without `week_start` is refused by the framework with its own 422,
before any of the 409 checks below. It generates the week named as 10.2 says
("The plan as built") and answers what `GET /plan` would answer afterwards. That the
request names its week, and that the server makes that week or refuses, is a
ruling of step 11, to review. It answers 409, having stored nothing, with one
fixed sentence, without its last full stop, which the frontend adds as for the
sync (a ruling of step 11, to review; the sentences inside `GET /plan` keep
theirs). They are checked in this order:

- "There is no athlete yet. Sync with Intervals.icu first", before the first sync;
- "Generate does not make that week now", when `week_start` names no week
  Generate makes now (10.2, `asked_week`), also when something is missing;
- the sentences of what is missing, in their order, joined by a space (4.4);
- the sentence of a refused week, with what was in the way (10.2);
- "That week has begun. It is not generated again", when the week is planned, the
  plan made is not the one that holds it, and its Monday is today or earlier,
  whatever `replace` says: only this week named on its own Monday;
- since step 11 of stage 3, "That week holds a locked session. Unlock it before
  the week is generated again", when the plan made is not the one that holds the
  week and that plan's week has a session that is locked and not deleted, whatever
  `replace` says (10.2, `HOLDS_LOCKED`);
- "That week is already planned. Generating it again replaces it", when the week
  is planned, the plan made is not the one that holds it, and `replace` is false.

The same request sent again means the same week, and with the same inputs it
answers the stored plan and writes nothing, also with `replace` and on a Monday.
Since step 12 of stage 3 the stored plan answers only when its week is not
edited; a week that was edited is made anew even from the same inputs, after the
refusals of a begun week, of a locked session and of a planned week, in that
order (decided by the athlete on 2026-12-08, step 12 of stage 3; 10.2, "An edited
week"). A first send stores a week that is not edited, so a second still answers
it.
So the frontend waits for a sleeping server and sends it once more as for a read
(5.4). When an input changed between the two sends, the second is judged anew on
the week it names, and no send makes a week it did not name (10.2, "Sent twice").

Since the week brief of stage 3 (2026-12-08) the body may hold `brief`, the week's
brief, null or left out for none, so a body without it is as before (10.2, "The
week brief as built"). Every field of it is optional, and a field the brief does
not have is refused (the framework's own 422, as for any other shape the route
cannot take): `load`, a number; `split`, sport to that sport's share in whole
percents, taken as a number of any kind; `bricks`, a list of `{"day", "kind"}`
in any order, the empty list for no brick; `days`, weekday to a list of sports
in any order; `keys`, a list of `{"template", "level"}`, `level` an index or
null or left out for the level the engine gives, the empty list for none; `long`,
sport to whole seconds; and `why`, why the brief was filled as it was, stored
with it and changing no number. The server puts the bricks in weekday order and
each day's sports in the order bike, run, swim. A brief whose every field but
`why` is null is no brief, and its reason is dropped; a reason of only spaces is
none; a whole share sent as a float (`50.0`) is taken as its whole number. Its
shape is judged before anything is read, the athlete included, each refusal a
422 with a fixed sentence and no full stop (`app/api/plan.py`), in this order:

- "A day of the brief names at least one sport", a day with no sport
  (`DAY_WITHOUT_SPORT`);
- "That is not a brief a week can take" (`NOT_A_BRIEF`): a share of the split that
  is not finite or not whole, then anything `WeekBrief` or `KeyChoice` refuses, a
  weekday with two bricks or a day naming a sport twice among them;
- "The reason given is too long", a reason of more than 500 characters
  (`WHY_TOO_LONG`, `WHY_MOST`).

Then the 409s above in their order, and after what is missing and before the
sentence of a refused week, a brief its check refuses (10.2): a 422 with the
case's sentence, which has no full stop to drop. Each of these writes nothing.
The order of the shape's refusals is a ruling of the week brief step.

**`GET /plan/brief`** (the week brief of stage 3, 2026-12-08) takes `week_start`,
the Monday Generate makes (`next.week_start` of `GET /plan`), and answers what a
brief of that week may hold and what the methodology fills with none
(`WeekBriefOptions`), from the planner's reading of the week (`brief_reading`,
10.2), its limits and its phase, and the constants and rules of `brief.py`,
`fill.py` and `week.py`; it works out nothing of its own, writes nothing and asks
Intervals.icu nothing (a ruling approved with the plan). It names its week as
Generate does and refuses in Generate's own order, each a 409 with Generate's
sentence without its full stop: "There is no athlete yet. Sync with Intervals.icu
first"; "Generate does not make that week now"; the sentences of what is missing
(`asked_reading`). A missing `week_start` is the framework's own 422. It answers:

- `week_start`, `week_end`, the week's `phase`, `kind` and `planned_days`, and
  `sports`, the plan's, in the order bike, run, swim;
- `refused`: the sentence of the week built with no brief, as `refusal_text`
  writes it without its last full stop, when that week is refused; else null;
- `load`: `methodology`, the week's target with no brief, `set_by`, what set it,
  and `most`, the most a brief may ask, null for no bound (`first_week`);
- `split`: `step` (5) and `least` (10); `methodology`, the shares the week aims at
  with no brief, each `sport` with its `share`, a fraction (`planned_shares`);
  and `suggested`, the split on the steps nearest to them, each `sport` with its
  `percent` (`on_the_steps`);
- `bricks`: each brick day of the preferences that is a planned day, in weekday
  order, with its `day`, `date`, `kinds` a brief may ask there in race order
  (`kinds_allowed`, empty for none), `preferred`, the preferences' kind, and
  `methodology`, the kind the week holds with no brief, null for no brick this
  week;
- `days`: each planned day with its `day`, `date` and `allowed`, the plan's sports
  its windows allow, in order;
- `keys`: `least` (`keys_least`) and `most` (`per_week.max`); `per_sport`, each of
  the plan's sports with its `most`; `templates`, the key templates of the week's
  phase of a planned sport in the file's order, each with its `id`, `name`,
  `sport`, `levels` (how many, null without levels) and `level`, the index it
  would be planned at now (`level_of` over the levels last planned, null without
  levels); and `methodology`, the key sessions of the week built with no brief,
  by day and start, each `template` with its `level`, empty when that week is
  refused;
- `long`: each of the plan's sports that has a long session this week, in order,
  with its `least`, `most` and `lengths` (`long_bounds`, `long_lengths`), and
  `methodology`, the seconds of the session in the sport's first easy slot of the
  week built with no brief (`long_planned`), null when it has none or the week is
  refused.

When the week with no brief is refused, a brick day's `methodology` still says
what the week was asked to hold (a ruling of the week brief step).

**`GET /plan/weeks`** takes `from` and `to`, days on the athlete's calendar, both
needed and both included, as `GET /calendar` does: a period that ends before it
starts answers 422 "The period ends before it starts", and one of 92 days or more
from `from` to `to` 422 "The period is longer than 92 days", the Calendar's own
sentences (a ruling of step 11, to review). It answers `weeks`: the generated
weeks of the whole weeks that share a day with the period, oldest first, each as
the newest plan that generated it stored it, and none for a week nobody generated.
A week gives its Monday and Sunday, `made_on`, its phase, kind, planned days and
target load; `load` and `seconds`, the sums of its sessions' planned loads and
lengths, worked out when read; `limited_by`, its case and sentence (10.2);
`above_target`; and its `sessions` by day and start, each with its id, day, start
("HH:MM" on the athlete's clock), seconds, title, sport, environment, `key`,
`level`, load and `reason` with its sentence (10.1). Since step 10 of stage 3 a
session's sport is the bike, the run or the swim, its environment any of the five,
its reason's sentence said of its sport (`reason_sentence`) and `limited_by`'s of
the plan's sports (`limited_by_sentence`); and a week gains `by_sport`, each of the
plan's sports in the order bike, run, swim with its `seconds`, its `load` (added
with `math.fsum`) and its `share` of the week's seconds, a fraction, 0 when the
week has none, worked out when read from the stored sessions and listed with zeros
for a sport with no session (decided by the athlete on 2026-12-07; the form a
ruling of step 10). A session's steps are not in
this list: `GET /plan/sessions/{id}` gives them, one session at a time. Before the
first sync it answers no week. It writes nothing.

Since the brick step of stage 3 (rulings of the step) a session also answers
`brick`: null for a session that is no leg, and for a leg its day's brick's `kind`,
its place `leg` from 1 and the number of `legs`, worked out from the stored legs of
its day in its plan week (`brick_of` in `app/api/planned.py`); a day whose stored
legs are not numbered 1 to n or make no kind answers null rather than fail. So
does every list of sessions, `GET /calendar` included, and `GET /plan/sessions/{id}`,
which reads the other legs of its day. A week also answers `left_out`: the bricks
the plan's copy of its inputs asks of the week (`bricks_planned`) whose day holds
no leg, by day, each with its `day`, `kind` and the fixed `sentence` of
`LEFT_OUT` (10.2, "Bricks as built"), worked out when read by the planner's
`left_out` and stored nowhere; empty when none was left out.

Since step 11 of stage 3 a session also answers `origin` (`engine`, or `manual`
once a command changed it by hand), `locked` and `skipped`, true for a session kept
and marked, which adds nothing to its week; so does every list of sessions,
`GET /calendar` and the preview of a change included, and `GET /plan/sessions/{id}`.
A week lists its listed sessions, a skipped one among them, and no deleted one;
its `load`, `seconds` and `by_sport` are of the sessions that stand; and a week
that was edited answers `left_out` empty (10.2, "An edited week"). A leg's `brick`
is worked out from the listed legs of its day, a skipped leg included and a
deleted one not, and is null on whatever legs an edit leaves that make no brick
(rulings of step 11 of stage 3).

Since the week brief of stage 3 a week also answers `set_by`, what set its target
(`progression`, `ramp`, `ceiling` or `brief`), and `brief`, the brief it was made
with, null when it was made with none (`WeekBriefSet`), read from its plan's copy
of the inputs alone (`brief_planned`, `brief_filled`): `by` (`athlete`), `why`,
and each field null when the brief did not set it: `load`; `split`, each `sport`
with its `percent`, in the order bike, run, swim; `bricks`, each `day` and `kind`
in weekday order, the empty list for no brick; `days`, each `day` with its
`sports`, in weekday order; `keys`, as asked, each `template`, its `name` and
`level` (null for the level the engine gave it), the empty list for none; and
`long`, each `sport` with its `seconds`, in the order bike, run, swim. A key
session is named as its template is in the week's phase of the plan's own
methodology file when that file is installed with the same hash, else by its id
(a ruling of the week brief step). `left_out` reads the bricks the week was asked
to hold (`bricks_asked`, 10.2), so a brick day the week was not asked for is not
left out. The answer of `POST /commands/apply` carries both too (the same
`planned_week`).

Since step 12 of stage 3 a week also answers `edited`, whether a session of it was
changed by a command, skipped or deleted, a lock alone being no edit
(`GeneratedWeek.edited`), and `warnings`, the rules it broke after its newest
change as that change stored them, in their stored order, empty when it has no
change; they are not judged again when read (a ruling approved with the plan,
R80). Each is an `EditViolation`: `invariant`, `case`, the case's fixed
`sentence` (11.1), which keeps its full stop, `day` and `start` (`HH:MM`), each
null for a violation of the whole week or of the day, and `new`, whether it was
not broken before that change at the same place. A session also answers
`warned`, true when a warning of its week names its day and its start, matched by
the server (12.3, "The editor's reading as built"); so does every list of
sessions, `GET /calendar` included, and `GET /plan/sessions/{id}`, which reads its
week's warnings. The answer of `POST /commands/apply` carries all three too.

**`GET /plan/sessions/{id}`** (step 12 of stage 2) takes the id of a planned
session, as `GET /plan/weeks` and `GET /calendar` list it, and answers the session
as its page shows it (4.1): the fields of a session in those lists; `week_start`,
the Monday of its week; `snapshot`, the `ftp` and `lthr` its targets were worked
out from, each null for one it had none of; `steps`, in the order they are ridden,
a repeat once with its `count` and its `steps`, each step with its `kind`
(`warmup`, `work`, `recovery`, `cooldown`), `seconds`, `anchor` (`ftp` or
`lthr`), `target`, the low and high ends in whole watts or beats per minute as
stored when the session was planned, and `percent`, the same ends as whole
percentages of the anchor, rounded as the workout text rounds them (14.3);
`text`, the workout text of 14.3, null for a session whose steps have both target
kinds, which the text refuses (a ruling of step 12); and, since step 13 of stage
2, what was published of it, from the columns the publisher writes (6, 14.2):
`published`, whether it holds the id of an event at Intervals.icu; `published_at`,
when it was last sent, null when it is not published; `remote_seconds`, the length
in seconds Intervals.icu answered for its event, or null; and `length_agrees`,
whether that length is the session's own `seconds`, null when the session is not
published or Intervals.icu gave no length. The verdict is the server's (decided by
the athlete on 2026-12-04, step 13 of stage 2). A session that is not in the
newest plan of its week, one of a week generated again since, answers 404 "There
is no such planned session" (decided by the athlete on 2026-12-04, step 12 of
stage 2). The same 404 with the same sentence answers an id no session of the athlete has, and any id
before the first sync (a ruling of step 12), and since step 11 of stage 3 a session
that was deleted; a skipped one is answered, and the other legs of its day that it
reads to say its brick are the listed ones. An id that is no UUID is refused by
the framework with its own 422.
It reads stored columns: the watts and beats are the stored ones, and the
percentages and the text are worked out when read from the stored steps. It
writes nothing, needs the session like the plan's other routes, and carries
`Cache-Control: no-store`, as every answer under `/api` does. Step 6 of stage 3
left its answer with a ride's steps only, until step 10 of stage 3 widened the
response model, its example and the frontend's type together (rulings of step 10,
approved by the athlete with its plan on 2026-12-07; `ShownAnchor` and
`NOT_A_RIDES_STEP` are gone). A step's `anchor` is any of `ftp`, `lthr`,
`threshold_pace` and `css`. Against a pace its `target` is the whole seconds
stored, per kilometre or per 100 m, the faster end first; its `percent` is a run
step's ends as percentages of threshold speed, as `percents` works them out
(14.3), and null against `css`, an offset being no percentage. A swim step by
distance has `metres`, null otherwise. `snapshot` holds `threshold_pace` and `css`
beside `ftp` and `lthr`, each null for one it had none of. A ride answers as
before, with the new fields null.

**The commands** (12.1, "Commands as built"), built in step 11 of stage 3. Both
routes are behind the login, and a request without a session is refused with 401
"Not logged in". Every number in their answers is one the planner, the validator
or the store worked out, so a screen formats and computes nothing (D1, D2). An
edit sends nothing to Intervals.icu (14.2).

**`POST /commands/preview`** takes `{"week_start": "YYYY-MM-DD", "commands":
[...]}`: the Monday of a generated week and at least one command, applied in order.
A command is an object with its `type` and its fields, and nothing else (an unknown
field is refused, a ruling of step 11 of stage 3): `move_session` (`session`, `day`,
`start`), `swap_sessions` (`one`, `other`), `replace_session` (`session`,
`template`, `level`), `resize_session` (`session`, `seconds`), `change_level`
(`session`, `level`), `skip_session`, `delete_session`, `lock_session` and
`unlock_session` (`session`), `add_session` (`day`, `start`, `template`, `level`,
`seconds`), and, since step 13 of stage 3, `revert_change` (`change`, the id of a
stored change of the week's current plan, as `GET /changes` lists it), which stands
alone in its list (12.4, "Undo as built"). A session is named by its id, as the
plan's routes list it; a day is `YYYY-MM-DD`; a start is `HH:MM` on the athlete's
clock, read as a window's start is; a template is its id in the methodology file; a
level is the index of one of the template's levels. The `level` of `replace_session`
and `add_session`, and the `seconds` of `add_session`, may be left out or null: no
level for a key template's first or for a template without levels, no length for a
key session, whose level sets it. Any other shape, an empty list of commands
included, is the framework's own 422. It writes nothing and answers `token`,
`before` and `after`. Each side has `sessions`, the listed ones by day and start,
each with the fields of a session as `GET /plan/weeks` lists one, its `id` null for
a session the change adds; and, of the sessions that stand, `load`, `seconds` and
`by_sport` as `GET /plan/weeks` adds them, `intensity` as `GET /calendar` gives a
generated week's (its `no_target` always null, the store having refused a file not
installed as it was; null in a week of no planned time), and `fitness`, `fatigue`
and `form` on the week's Sunday, projected from the day before the week over what is
planned (12.1); and `violations`, each with its `invariant`, `case`, the case's
fixed `sentence` (11.1), `day` and `start` (`HH:MM`), each null for a violation of
the whole week or of the day, and `new`, whether it was not broken before the change
at the same place, always false on `before`. Since step 12 of stage 3 a side's
session also answers `changed`, whether the change touches it: on `before` a session
it moves, alters or takes away, on `after` one it adds or alters (12.3, "The
editor's reading as built"; not part of the token); and its `warned` is by that
side's own violations (a ruling of step 12 of stage 3).

**`POST /commands/apply`** takes the same body and `token`, the preview's, 64
lowercase hex characters (any other is the framework's own 422). It stores the
change (12.1) and answers `change`, the id of the `plan_change` row; `week`, the
week as `GET /plan/weeks` answers it now (the same function builds both,
`planned_week`); and `violations`, the rules the week breaks after the change as
the change keeps them, in the form of a preview's. A broken rule never refuses an
apply (decided by the athlete on 2026-12-07, step 11 of stage 3). The same apply
sent twice stores one change and answers the same both times.

Both answer 409, having written nothing, with a fixed sentence without its last
full stop: "There is no athlete yet. Sync with Intervals.icu first" before the
first sync, as Generate does; "That week has not been generated" for a week no
plan generated or a day that is no Monday; "This week was made with a methodology
file that is no longer installed. It cannot be edited"; and, for an apply alone,
"The week is no longer as it was previewed. Preview the change again". A command
that cannot be applied is a 422 with its sentence of 12.1, which has none to drop
(the statuses are a ruling of step 11 of stage 3); so is a revert refused, with one
of its four sentences of 12.4: "A change is reverted on its own", "There is no such
change of this week", "The sessions of that change are already as they were before
it" and "A change that reaches a day that has passed is not reverted".

**`GET /commands/options`** (step 12 of stage 3) takes `week_start`, the Monday of
a generated week, and answers what an edit of that week may hold now
(`EditOptions`), worked out by `options` from the commands' own checks (12.3,
"The editor's reading as built"). It writes nothing, takes no lock and asks
Intervals.icu nothing, and is behind the login like the other two. It answers:

- `week_start` and `week_end`;
- `refused`: null when the week takes an edit; otherwise the sentence of
  `FILE_CHANGED` without its full stop, "This week was made with a methodology
  file that is no longer installed. It cannot be edited", and then `days`,
  `sessions` and `templates` are empty and `adds` is false;
- `days`: the week's seven days, Monday first, each with its `date`, `open`, true
  when it is not before today on the athlete's calendar, and `windows`, as stored
  now, by start, each as the availability routes answer a window (`start`, `end`,
  `sports`, null for any sport);
- `sessions`: the listed sessions, a skipped one among them, in the order
  `GET /plan/weeks` lists them, each with its `id`, `takes`, the commands it takes
  now by their `type`s in the order of 12.1's table (`move_session`,
  `swap_sessions`, `replace_session`, `resize_session`, `change_level`,
  `skip_session`, `delete_session`, `lock_session`, `unlock_session`), `lengths`,
  the seconds it may be resized to, five minutes apart, null unless it takes
  `resize_session`, and `levels`, how many levels its template has, null unless
  it takes `change_level`;
- `templates`: those a replace or an add may name, keys first and then easy ones,
  each in the methodology file's order, each with its `id`, `name`, `sport`,
  `key`, `levels` (how many, null for a key template without levels and for an
  easy one) and `lengths` (an easy template's seconds, five minutes apart, null
  for a key one, whose level sets its length);
- `adds`: whether a session can be added, a day being open and a template there.

It answers 409, with a fixed sentence without its last full stop, "There is no
athlete yet. Sync with Intervals.icu first" before the first sync and "That week
has not been generated" for a week no plan generated or a day that is no Monday;
a missing `week_start` is the framework's own 422. A file not installed as it was
is not a 409 here but `refused`, so the screen says in place why the week takes
no edit (a ruling approved with the plan).

**`GET /changes`** (step 13 of stage 3) takes `week_start`, the Monday of a
generated week, and answers its history (`WeekHistory`, `app/api/changes.py`), read
by `read_history` (12.4, "Undo as built"). It writes nothing, takes no lock, asks
Intervals.icu nothing and works out nothing itself: every field is the store's
read, a stored value or a fixed sentence. It is behind the login like the
commands' routes. It answers:

- `week_start` and `week_end`;
- `refused`: null, or, for a week whose methodology file is no longer installed as
  it was, the sentence of `FILE_CHANGED` without its full stop, "This week was made
  with a methodology file that is no longer installed. It cannot be edited", said
  once for the week, and then no change takes a revert;
- `plans`: every plan that generated the week, newest first, at least one, each
  with `plan`, its id; `made_at`, an instant; `current`, true for the newest plan,
  the one the week belongs to, whose changes alone may be reverted (decided by the
  athlete on 2026-12-08, step 13 of stage 3); and `changes`, newest first, empty
  for a plan nobody changed, each with:
  - `id`, `made_at` (an instant, as stored, as every other instant of the API goes
    out; a ruling of step 13 of stage 3, 12.4) and `actor` (only `athlete` yet);
  - `kinds`: the commands' `type`s, in the order they were sent;
  - `reverts`: for a revert, the change it reverts, its `id` and `made_at`; null
    for any other change;
  - `reverted`: whether a revert of it stands that was not itself reverted;
  - `changed_later`: whether a later change also changed one of its sessions, so
    that a revert of it undoes that work too; false for an earlier plan's change;
  - `newest`: the newest change of the current plan, whose revert is the undo;
  - `takes_revert`: whether it can be reverted now, as the command itself answers;
    false for an earlier plan's change and when `refused` is set;
  - `refused`: the command's fixed sentence of 12.4 when a change of the current
    plan takes no revert, null when it takes one, for an earlier plan's change and
    when the week's `refused` is set;
  - `sessions`: the sessions it touched, in their stored order, then those it
    added, each with `before`, null for one it added, and `after`, each with the
    fields of a session as `GET /plan/weeks` lists one and `deleted`; such a
    session is described alone, from the stored change, so its `brick` is null and
    its `warned` false (a ruling of step 13 of stage 3; 12.4);
  - `violations`: the rules the week broke after it, as it stored them, each an
    `EditViolation`.

It answers 409, with a fixed sentence without its last full stop, "There is no
athlete yet. Sync with Intervals.icu first" before the first sync and "That week
has not been generated" for a week no plan generated or a day that is no Monday; a
missing `week_start` is the framework's own 422. A file not installed as it was is
`refused`, not a 409, as for `GET /commands/options`.

**`GET /publish/status`** (step 13 of stage 2) says what a publish would do now
(14.2), worked out from our database alone: it never asks Intervals.icu and writes
nothing. It answers `writes_allowed`, whether this service may write to
Intervals.icu (`ALLOW_INTERVALS_WRITES`, 5.6); `today`, the athlete's today, and
`first_day` and `last_day`, the window, today to today + 13; the counts of sessions
`to_create`, `to_update`, `to_remove`, `unchanged` and `cannot`; `pending`, whether
a publish would send or delete anything, whatever `writes_allowed` says (a ruling
of step 13); `cannot_sentence`, "Some sessions have targets of two kinds and cannot
be sent." when `cannot` is not 0 and null otherwise (a ruling of step 13); and
`last_published_at`, the latest time a session that is published now was sent, or
null. Before the first sync there is no athlete: the three days and the time are
null, every count is 0 and nothing is pending.

**`POST /publish/run`** (step 13 of stage 2) takes nothing, publishes now as 14.2
says, and answers what it did, in sessions: `created`, `updated`, `removed`,
`unchanged` and `cannot`. Before the first sync it does nothing and answers 0 for
each. Where writes are off it answers 409 "Publishing is turned off on this
service" before anything else, and while another publish runs, 409 "A publish is
already running", having done nothing. When it has something to send or remove
and cannot ask Intervals.icu, it answers as the other routes that ask it do: 409
"Intervals.icu is not connected: INTERVALS_API_KEY is not set", 502 "Intervals.icu
did not accept the API key" or "Intervals.icu could not be reached", the last also
for an answer that lacks an event sent, and 503 "Intervals.icu rate limit reached",
with `Retry-After` when the service gave a wait. A failure leaves stored what the
calls before it did (14.2). It is safe to send twice: one publish runs at a time,
and a second sends nothing that the first sent and that has not changed. Both
routes need the session. The scheduled publish job, `POST
/api/internal/jobs/publish` (step 14 of stage 2), shares the run's function
(`publish_once`), as the sync job shares `sync_once`, and needs the job secret
instead. It answers with a status and no body (5.5): `204` where this route would
answer what it did or that a publish is already running, and otherwise this
route's status, with `Retry-After` kept (a ruling of step 14).

**The coach** (15), built in step C1 of the coach (2026-12-08). Every route is
behind the login, and a request without a session is refused with 401 "Not logged
in". The reads write nothing. The fixed sentences of its refusals have no last full
stop but where one is written below. The made-up examples of the answers and of each
event are in `frontend/src/test/examples` (`coach.json`, `coach-conversations.json`,
`coach-conversation.json` and `coach-event-*.json`), held to the response models and
to the frontend's types as every example is. Since step C2 the coach's routes are in
the test that says every route a screen reads has an example
(`backend/tests/api/test_examples.py`), like any screen's. Two of them answer no
JSON model and are named as such: the delete, which answers 204 with no body, and
the turn, which answers a stream. Every event model of the coach has its example,
`coach-event-<name>.json`, and a test holds that a turn sends each event under its
name with data its model takes.

**`GET /coach`** answers `connected`, whether a provider and its key are set; whether
the key works is not asked. Then `provider` and `model`, null when not connected;
`turns_per_day`, the day's ceiling (`COACH_TURNS_PER_DAY`), and `turns_today`, the
turns the athlete started today on their calendar, 0 before the first sync; and
`sent_to_provider`, what talking to the coach sends, in sentences (15.5), which the
Coach section of Settings shows as they come (4.4). Since step C2 its second
sentence says that the instructions carry the coach notes of the methodology chosen,
public text of the application.

**`GET /coach/conversations`** answers `conversations`: the athlete's conversations
that hold at least one message of theirs, newest first, each with `id`, `title`,
`started_at` and `athlete_messages`, the number of the athlete's messages in it. A
deleted one is left out, and so is one started and never written in. Before the
first sync the list is empty.

**`POST /coach/conversations`** takes nothing and starts a conversation pinned to the
provider and the model configured now, with an empty title (6). It answers 200 with
the conversation as `GET /coach/conversations/{id}` gives it. It answers 409 "The
coach is not connected: no model provider is set" when no provider or no key is set,
and 409 "There is no athlete yet. Sync with Intervals.icu first" before the first
sync, storing nothing.

**`GET /coach/conversations/{id}`** answers `id`, `title`, `started_at`, `provider`,
`model`, `tokens`, the four token counts summed over every call of the provider in
the conversation, and `messages` as the screen shows them, in order. Each has `id`,
`role`, `athlete` or `coach`, and `text`; a coach message `tools`, the labels of the
tools it read, in order, and `unsupported_numbers` (15.4), empty where nothing was
flagged or nothing checked; an athlete message `client_id` and `ended`, how its turn
ended, `end` with its fixed sentence, null for a turn the coach finished, and `ended`
itself null while the turn is unfinished. Tool results are not shown, nor a coach
message with neither text nor a tool it read, and `native` never leaves the server.
It answers 404 "There is no such conversation" for a conversation deleted, another
athlete's or none, and before the first sync.

**`DELETE /coach/conversations/{id}`** deletes the conversation (6) and answers 204.
It answers 404 as the read does, and 409 "The coach is still answering in this
conversation" while a turn holds it.

**`POST /coach/conversations/{id}/messages`** takes `{"text": ..., "client_id":
...}`: the athlete's text, trimmed, from 1 to 4,000 characters, and a UUID the client
made for the message. Any other body is the framework's own 422. Before any stream it
answers 404 "There is no such conversation" as the read does; 409 "The coach is not
connected: no model provider is set"; 409 "This conversation was started with
another model. Start a new one." when the provider or the model configured now is
not the one the conversation is pinned to (6); and 409 "The coach is still answering
in this conversation" while a turn runs in it (15.5). Otherwise it answers 200 with
`text/event-stream`, `Cache-Control: no-store` and `X-Accel-Buffering: no`: the turn
as server-sent events, each an `event:` line and one `data:` line of JSON.

- `text`, `{"text": ...}`: a piece of the reply, as it comes.
- `tool`, `{"label": ...}`: the coach is reading something, by its tool's label
  (15.3).
- `done`, `{"message_id": ..., "unsupported_numbers": [...], "tokens": {...}}`: the
  coach finished. The id of its last message, the numbers of the turn's reply that
  nothing supports (15.4), and the four token counts of every call of the turn,
  summed.
- `stopped`, `{"reason": ..., "detail": ...}`: the turn stopped before the coach
  finished, `rounds`, `time`, `max_tokens`, `stopped`, or `closed` for a turn a new
  message closed, sent again; `detail` is its sentence (15.5).
- `error`, `{"kind": ..., "detail": ..., "retry_after_seconds": ...}`: the turn
  failed, `not_configured`, `key_refused`, `rate_limited`, `overloaded`,
  `provider_error`, `refused`, `ceiling` (a new message over the day's ceiling), or
  `interrupted` (an exception of ours: "The coach's answer was interrupted by an
  error on the server"); `detail` is its sentence (15.5), and `retry_after_seconds`
  the wait of a rate limit in whole seconds when the provider gave one, else null.

The last event is exactly one of `done`, `stopped` and `error`, and nothing follows
it. After every 10 seconds with nothing to send, the stream writes a comment line,
`: keep-alive`. A `client_id` already stored in the conversation replays its turn
when it is finished and continues it when it is not (15.5), so the request is safe
to send twice. The route holds no database session while the stream is open: it
finds the conversation, and the instructions of the turn from the methodology
chosen now (15.4), in a short session closed before the stream, and the loop, in
its worker thread, opens short ones of its own. A closed connection stops the turn
and keeps its text (15.5).

**How the frontend reads a turn** (step C2 of the coach, `src/api/coach.ts`,
`sendTurn`). With a `fetch` whose body is read as it comes, not with `EventSource`:
an `EventSource` asks with a GET and no body, where a turn is a POST of the text and
the `client_id`, and it connects again by itself, where nothing of a turn may be
sent again but by the athlete. The bytes go to a parser of their own
(`src/api/eventStream.ts`), which gives an event only once its blank line has come,
wherever a chunk is cut, with lines ended by `\n` or `\r\n`; it skips the keep-alive
comments, a field other than `event` and `data`, an unknown event name and data
that is not a JSON object, so a newer server does not break an older page, and gives
nothing after `done`, `stopped` or `error`. Each `text` and `tool` event goes to the
panel as it arrives. A turn ends in exactly one of five ways: `done`, `stopped` or
`error`, its last event with its data; `cut`, when the stream ends, or the
connection fails, after it began and before its last event; or `aborted`, when the
athlete stopped it, which closes the connection. A refusal before any stream (404,
409, 422) is an error of the request, as for any route, and an answer that is not a
stream is taken for the host's own page, which counts as no answer. Since the same
`client_id` is safe twice, a sleeping server is waited for through `whenAwake` and
the request sent again (5.4), but only until a stream begins: from then on a cut is
reported, and only the athlete's Try again sends the same text with the same
`client_id`, which the server continues or replays (4.6). A start and a delete are
sent once each and never again by themselves.

**`POST /sync/run`** takes nothing. It asks about the days since the last sync (7.2)
and answers with what it did. It answers 409, having changed nothing, in a fixed
sentence for each case: no API key is set, a sync is already running, or a window
longer than 14 days would lose much of what is stored. The last is a refusal over
deletions (below): its sentence also says to import the history and confirm the
deletions, and it carries the code and the counts. The other two carry the sentence
alone. **`GET /sync/status`** says of the last sync what it found and the first day
it asked about, which the answer of the sync itself does not repeat. It also gives
`refused`: what the last attempt found, when it was a sync refused over deletions,
and null otherwise.

**`POST /sync/backfill`** takes `months`, from 1 to 600 and 24 when left out, and
`confirm_deletions`, a whole number from 0 and 0 when left out: how many stored
activities missing from Intervals.icu it may mark as deleted (7.2). The old `true` is
refused with 422. It imports the summaries of the last `months` months, brings every
activity's load and then the daily series up to date, waiting for a rebuild that is
running, and answers with what it did, how many activities wait for their streams,
and how many are set aside as copies (7.3). It fetches no streams and computes none
of our numbers. When more stored activities are missing than `confirm_deletions`, it
answers 409, having changed nothing and rebuilt nothing, as a refusal over deletions
whose sentence says nothing more. Its other 409s, no API key set or a sync already
running, carry the sentence alone. It is safe to send again: the same history writes
nothing, and a repeat accepts no more than the same count.

**`POST /sync/streams`** takes nothing. It fetches one batch of streams, then
computes one batch of our numbers, then rebuilds the loads and the daily series
(7.2, 8.9). It answers with how many activities it read and how many were refused,
how many still wait for their streams, and, under `model`, how many it computed and
how many still wait for their numbers; `model` is null when another batch was
computing at the same moment. It is repeated until nothing is pending.

**A refusal over deletions** (`DeletionsRefused`), on `POST /sync/run` and
`POST /sync/backfill`, is a 409 whose body holds `detail`, the fixed sentence ("N
of the M activities stored for this period are missing from Intervals.icu. Nothing
was changed", with no full stop), `code` with the value `deletions`, and
`deletions`: `gone` of `stored` activities stored and not deleted for the days
asked about, the first and the last of those days (`oldest`, `newest`), and the days
of the first and the last activity missing (`first_gone`, `last_gone`). A screen
recognizes the refusal by the code, not by its words. The job route answers a
refused sync with the status 409 and no body, like every failure of a job (5.5).

---

## 17. Stages and acceptance criteria

Each stage ships a working slice: backend, tests and screen.

So the "Done when" of a stage has a line for every screen the stage builds or
changes. Those lines are judged on the deployed data, at desktop and at phone width,
by the athlete: nobody else can log in. Those of stages 1 to 3 are below. A later
stage gets its own when it is planned, because its screens are not designed yet.

### Stage 1 — Data

**Builds:** project skeleton, CI, deployment, login; Intervals.icu client; backfill and
reconciliation; deduplication; bike athlete model, load, fitness, fatigue and form;
Statistics screen with the data check; Calendar showing completed activities only.

Added on 2026-12-01, when this list was brought up to what the stage holds:

- Built: Sync now on the Settings screen (4.4), the page of an activity (4.1), the
  athlete's choice between copies (7.3), a sync whose window reaches back to the
  last one (7.2), and the scheduled sync (5.5).
- Nothing of the stage is left to build. What is left is to see it work: lines 3
  and 6 to 11 below.

Moved to later stages the same day: the FTP proposal and the stream checks to stage
2, heart-rate load to stage 3, and importing the history from the screen to stage 2.

**Done when:**

1. The application is deployed on the free tier and reachable behind the login.
2. At least 12 months of history are imported; rerunning the sync changes nothing.
3. A known Zwift and Garmin duplicate is set aside and counted once: the Calendar
   shows both recordings and which of them counts, and the choice on the activity's
   page can swap them and be taken back.
4. Section 8.8 tolerances are met for rides with power, fitness and fatigue, and the
   power curve, and the Statistics screen shows each of those rows within its
   tolerance on the deployed data.
5. The webhook question (7.2) is answered and recorded in this document.
6. Data arrives by itself: on seven days in a row, with nobody pressing Sync now,
   the Settings screen shows a sync of that day.
7. **Statistics** shows fitness, fatigue and form up to the day of the last sync,
   which it names, the power curve of its three periods, and the data check. Every
   chart reads as text and as a table.
8. **The Calendar** shows the imported months, a month on a wide screen and a week
   on a phone, and the load of each week is the sum of its days.
9. **The page of an activity** shows its stored numbers and its other recordings,
   and leads back to its day.
10. **Settings** says when data last came in and what still waits, and Sync now
    brings every screen up to date.
11. A page that was left open while the service slept says that it is waking, and
    then shows its numbers.

Lines 7 to 11 are one walk through the deployed screens, at both widths.

**State on 2026-12-01.** Everything the stage builds is built, merged and
deployed. The stage is not closed: it is closed when the open lines below are met,
and that is then written here.

- **Met:** 1, 2 and 5.
- **Met on the local copy of the data only:** the tolerances of 4 (8.8). Reading
  them on the deployed data is part of the walk.
- **Open:**
  - 3 waits for a real pair (R17). When that ride is recorded, the Calendar is
    where to look. The choice has only been tried on made-up pairs: the real one
    is also the first it can be tried on.
  - 6 counts from 2026-12-01. The scheduled sync (5.5) ran for the first time that
    day, started by hand, and succeeded. Seven days in a row are complete on
    2026-12-07; the repository's Actions tab lists every run.
  - 7 to 11 are built, and were only ever looked at with invented data. They wait
    for the walk.

**Stage 2 starts meanwhile** (decided on 2026-12-01). None of the open lines waits
for anything to be built: they wait for days to pass, for one ride and for the
athlete's own look at the screens.

### Stage 2 — First methodology, bike only

**Builds:** Settings (goal types `base` and single `event`, availability windows,
methodology); methodology schema, loader and primitives; Polarized 80/20 file; planner
for bike; validator; publisher; Calendar with planned against completed; destination
checklist.

Moved here from stage 1 on 2026-12-01:

- Thresholds kept in this application, the `threshold` table (8.5), and with them
  the FTP proposal (8.2). They come early in the stage: trainer targets need an FTP
  the athlete confirmed.
- The stream checks (7.4), before the FTP proposal.
- Importing the history from the Settings screen, with the confirmation it needs
  (4.4), as part of the first run (4.5).

**Built so far:**

- Thresholds kept in this application, and confirmed on the Settings screen (3.1,
  4.4).
- The stream checks (7.4): what they flag is stored, marked on the Calendar and
  listed on the activity's page, a power spike is left out of the power curve,
  and the data check sets such a ride aside.
- The FTP proposal (8.2): what the rides show on the Settings screen, worked out
  when read and stored nowhere, proposed only above the FTP in force, and
  confirmed as our estimate like any other value (4.4, 16). On the data of
  2026-12-01 it proposes nothing.
- A ride's load by the athlete's own FTP (8.5): the load is derived, rebuilt
  after every batch of numbers and before the daily series, and at once after an
  FTP is confirmed, which then says how many loads changed (4.4, 16). Each
  activity keeps the FTP its load used and whose it was, and its page names both
  (4.1). The data check works its loads and its days out with Intervals.icu's
  FTP and counts the rides whose load here used another (4.3, 8.8). No load reads
  the heart rates; since step 11 the plan reads the LTHR (3.1).
- Importing the history from the Settings screen (4.4), on 2026-12-02: the History
  block asks for 24 months, fetches what waits a batch at a time, and leads the
  first run. An import marks as deleted only as many activities as the athlete
  accepted, as a count, after a question that names how many and on which days
  (7.2). A refusal over deletions answers with a code and its counts, a refused
  sync keeps them, and Settings leads from it to the import (16). A stored activity
  whose record comes back empty is left as it is (7.2). The import brings the loads
  and the daily series up to date before it answers (8.9).
- The write calls of the Intervals.icu client, and the command that tries them
  (14.2), on 2026-12-02. The client reads the events of a period, creates or
  updates them matched on `external_id` or on `uid`, deletes them by `external_id`
  or by id, and updates or deletes one by its own id, sending each write once
  (7.1). With `ALLOW_INTERVALS_WRITES` off, as it was everywhere until step 13, it
  refuses every write before sending it (5.6). The application itself wrote
  nothing then: no route or job called a write, and tests held it so. Since step
  13 the publisher writes, and `render.yaml` sets the switch for the production
  service (below). The command,
  `python -m app.publishing.probe`, previews by reading only. A run writes on a
  day 60 to 90 days ahead, only with `--send` and after the athlete's yes for that
  run, and then deletes what it wrote, or says what it could not; `--clean --send`
  deletes its leftovers on any day. The preview ran once on 2026-12-02, and its
  three reads answered. The one run that writes so far was made on 2026-12-04: it
  confirmed that the upsert and the delete by `external_id` match with the
  personal key, which settled the first **Verify** of 14.2 and closed R2; the
  second is half answered (14.2).
- Goal, availability and preferences on the Settings screen (3.2 to 3.4, 4.4, 16),
  on 2026-12-02. One cycling event is in force at a time, or else the base, which
  is worked out when read and never stored; whether an event is past is worked out
  when read too. An event is changed in place, set aside and taken back, and
  nothing deletes it. The weekly template is saved whole with its limits, the
  sessions a day and a most of weekly hours, and single days are set from today to
  365 days ahead and given back to the week. The preferences are the long ride's
  day, the rest day and where easy rides go. Every refusal of the rules is a fixed
  sentence, in an order the tests hold. Generate reads these inputs since step 11.
  Decided with them, for the steps that read them: one session in a window, the lowest of three
  limits on the sessions of a day, the rest day a wish (3.3, 3.4), and a plan that
  keeps a copy of the inputs it was made from (6), since an event is changed in
  place.
- The methodology (9), on 2026-12-02: the schema, a strict loader, the phases
  merged onto the base by one function, the primitives the Polarized file names,
  and that file, bike only, whose numbers are proposed from published sources and
  were accepted by the athlete the same day (R9). The files live next to the code
  and are read once as the application starts; a file that fails stops the start
  (9.1). The athlete chooses one on Settings, which also shows what it holds (3.4,
  4.4, 16). Generate reads the choice since step 11. PyYAML came with it (5.2).
- The validator and the outline of a plan (10, 11), on 2026-12-03, from seventeen
  picks the athlete approved that day and rulings of the step's planner where they
  were silent. The plan of a week is held in memory, its constructors refusing what
  no plan can hold. A step is zoned by the middle of its range (8.1), and one
  function resolves a target to whole watts or beats (10.2). The checks of a week
  and of an outline list every violation of the fourteen invariants of then
  (sixteen since step 10), each with its case, its numbers and a fixed sentence
  with no number, in a fixed order (11.1).
  The outline runs to an A event's week, its taper, peak and build counted back
  from it, or 8 weeks of base without one, and gives each week its kind and its
  target load, cut by the ramp and a ceiling (10.2). The taper's length is the
  file's (R26). A build or a peak phase now says its length in the file, which
  Settings and the detail of a methodology show; the Polarized file, version 2, has
  a build of 7 weeks and no peak, which the athlete reviewed and accepted at the
  review of the step, the same day (9.3, R9).
  Hypothesis came with it, and properties of the outline and of the week's checks
  run derandomized (5.2, 11.2). Generate calls the outline and the checks since
  step 11. Left then to step 10: sessions and their planned loads, the ladder of
  levels, the ceiling, B and C events, a least of weekly hours (R29), and the
  long session's share and the fill templates' durations as invariants. Step 10
  built all of them but two: B and C events moved to stage 3, and no least of
  weekly hours is built (both decided by the athlete on 2026-12-03). Where the
  reference load and the fitness are read from, the bike's series, was decided
  and built in step 11 (R31).
- The week (10, 11), on 2026-12-03, from seventeen decisions the athlete made that
  day and rulings of the step's planner where they were silent. A session's planned
  load is the normalized power of its planned steps, each second at the middle of
  its range of FTP, and does not depend on the FTP's value (8.5). The week builder
  makes a week of the outline into planned sessions for the bike. It builds the
  week for every count of key sessions the phase allows and keeps, of those within
  the target, the one nearest the file's shares. It takes the key templates in the
  file's order from where the week before stopped, each at a level its caller
  gives, and places them hardest first by an ordered search the validator judges,
  keeping the rest day and the long ride's day as wishes (3.4, 10.3). It fills the
  rest with easy rides in steps of five minutes, in as few rides as hold it, the
  long ride first, as much as the target, the weekly hours, the windows, the shares
  and the ramp allow, and says which stopped it. When no week within the target
  passes, a week above it that passes is planned and marked so. When no week
  passes, it is refused, never with an exception, in one of five fixed sentences
  (10.2). The ladder is a function (9.4), a taper that drops the intensity is
  refused, and the ceiling of each phase is the heaviest week the builder makes
  from the weekly template, which the outline now takes by phase (10.2). Two
  invariants came back, `W-LONG` and `S-LENGTH`, and `W-KEYS` holds no least in a
  week of fewer than seven planned days (11.1). Properties of the builder and the
  ceiling run with the others (11.2), and one made-up cyclist's plan on the
  Polarized file gives three reference weeks, kept as a fixture, which the athlete
  reviewed and accepted as they stand on 2026-12-03 (11.3, R38). B and C events
  moved to stage 3 (3.2), and no least of weekly hours is built (R29). Generate
  calls the builder since step 11.
- The plan stored, and Planning with Generate (4.2, 4.4, 6, 10.2, 16), step 11,
  approved on 2026-12-04 with seventeen picks the athlete decided that day, and
  built the same day. Generate makes a new plan each time from the inputs as they
  stand, read from the tables: the week from the coming Monday, or this week on
  its Monday while it is not planned, which the request names; its outline to the
  A event or eight weeks of base, and that week in full, every template at its
  first level. Fitness and the reference load come from the bike's series, the
  days it does not reach yet counted as planned (R31). It is refused, storing
  nothing, in one fixed sentence: for a week it does not make now, for what is
  missing, which Settings and Planning also list, for a week that cannot be
  built, or for a planned week that has begun. A week above its target is stored
  and marked (R36), and a phase in which no week can be built is marked on the
  outline (R39). The same plan twice writes nothing, so the same request sent
  again with the same inputs answers the stored plan; a week already planned is
  replaced only when asked, after a confirmation on the screen, and only before
  it begins, and earlier plans are kept. Found while its documents were written
  and fixed the same day: a resend on a Monday no longer makes the next week
  (R44). Four tables came with migration 0014 (6), and three routes (16).
  Planning shows the Generate block, the week, the outline as a table and what the
  plan was made from. Settings lists what is still missing before a week can be
  generated, and its sections say that the plan reads them.
  - **Rulings of step 11, to review** (the planner's, not the athlete's; each is
    said where it belongs): the Generate request names its week, and the server
    makes that week or refuses, with "Generate does not make that week now." for
    a week it does not make now and "That week has begun. It is not generated
    again." for a planned week that has begun, whatever `replace` says (10.2, 16);
    Generate holds the athlete's row, not the sync lock (10.2); the week's
    thresholds are those in force on its Monday (10.2); an A event before the
    week's Monday counts as none, and a B or C event's day in the week gets no
    windows (3.2, 3.3); the three cases of the fitness on the Sunday before the
    week (10.2); why a ceiling is 0, and `nothing_fits` for a ceiling of 0 with no
    refusal (10.2); `today` and the series' last day left out of comparing two
    copies of the inputs, a plan the same only with the same methodology id and
    hash, and an unchanged Generate answering the stored plan even with `replace`
    (10.2); the five sentences of `LIMITED_BY` (10.2); `thresholds_changed` over
    every day of the generated week (12.1); `changed` false for a file no longer
    installed (16); a 409 of Generate without its last full stop (16);
    `GET /plan/weeks` refusing the Calendar's periods with its sentences (16);
    Planning leaving out what limited a week above its target, and listing a
    week's seven days itself (4.2); and replacing a week before stage 3 as a loose
    reading of "edits nothing before stage 3" (12.1).
  - **Left to step 12:** the generated week on the Calendar next to what was done,
    and the page of a planned session with its steps, which `GET /plan/weeks` does
    not send yet. Both built in step 12 (below). **Left to step 13:** publishing
    the week, with its external ids and what a week replaced after it was
    published does to the events (R41). Built in step 13 (below).
- The Calendar with what is planned, and the page of a planned session (4.1, 4.2,
  11.1, 14.3, 16), step 12, approved on 2026-12-04 with eleven decisions the
  athlete made that day (step 12 of stage 2), and built the same day. One request,
  `GET /calendar`, carries the planned sessions and each week's planned figures.
  Only generated weeks show a plan, each as its newest plan has it; a week of the
  outline that was never generated shows nothing planned. A planned card gives the
  title, the start, the length, the planned load and "Key session", says "Planned"
  in words, is drawn apart from the activities and leads to the session's page. A
  generated week shows its planned sessions, hours and load beside the done ones,
  and its planned time in the three zones as shares beside the target, least and
  most of its phase in the file the plan was made with, with the server's verdict
  by `W-DIST`'s rule and the short week's tolerance, or the shares alone with a
  sentence why when that file has changed or is gone: text, no chart, at both
  widths. The page `/calendar/planned/{id}` shows the session, its reason, the
  thresholds its targets came from, and its steps in order, repeats grouped, each
  step's kind in words, its length and its target in watts or beats per minute
  with the percentage of FTP or LTHR beside it; then, under "To be sent", "Not
  published" (`published` is false, with no column until step 13) and the workout
  text of 14.3, built now as a pure function with a test for every template. Its
  form follows 14.3's example, its table and "one target kind per workout", as the
  step's approved plan read them (14.3). Its way back names its day, and a
  link leads to Planning, whose sessions now lead to the page. A session of a
  replaced week answers "There is no such planned session". Left out by the
  athlete: the markers of 4.1 and a link from a card to Planning. No migration,
  and no table changed.
  - **Rulings of step 12** (the planner's, not the athlete's; each is said where
    it belongs): the form of the workout text, with no title line, no heading
    above a work or recovery step standing alone, one blank line between blocks
    and none at the end, durations with their parts of 0 left out, a half going
    up, and both ends written once when they round alike (14.3); the page's
    percentages taken from the text's `percents`, so the two never disagree
    (14.3, 16); the shares of a planned week
    in `app/planner/shares.py`, alone or against a distribution, none with no
    planned time, a zone's verdict `within`, `below_min` or `above_max`, and
    `W-DIST` and the Calendar both asking it (11.1); the Calendar's `intensity`
    with its `verdict`, and the two cases of `no_target` with their sentences
    (16); a planned card's start shown in the week list only, as an activity's
    is, and "No activity" on a day with only planned sessions (4.1); the same 404
    and sentence for an id no session has and before the first sync, and `text`
    null for a session of two target kinds, with the page's own sentence (16,
    4.1); the page's nested lists, "Not published" between the heading and the
    text, its words, its way back while the session is not read, and its Try again
    for a session not found (4.1); and the Calendar and every planned
    session asked for again after a Generate, a finding of the step's check
    (4.1). `PlanSession` moved to a module of its own, `app/api/planned.py`, for
    the code's sake (CLAUDE.md).
  - **Left to step 13:** the published state, its column, and what the page says
    of a published session; and verifying that Intervals.icu reads the workout
    text as meant (14.3, **Verify**). Built in step 13 (below); the **Verify** is
    partly answered (14.3).
- The publisher (4.1, 4.2, 4.4, 5.6, 6, 9.2, 14, 16), step 13, approved on
  2026-12-04 with fourteen decisions the athlete made that day (step 13 of stage
  2), and built the same day. First the command of 14.2 made its one run that
  writes, on the athlete's yes for that run: the upsert and the delete by
  `external_id` match with the personal key, which closed R2. Planning's Publish
  sends the sessions of generated weeks, each as its newest plan has it, from the
  athlete's today to 13 days ahead, to the Intervals.icu calendar as events: a
  `Ride`, indoor on the trainer, named by its title, with its workout text, its day
  and start, and its id as `external_id`. It deletes by id first the events of
  weeks generated again, whatever their days (R41), then sends what is new or
  changed in one upsert matched on `external_id`, and stores from the answer each
  event's id, the hash sent, when, and the length and load Intervals.icu gave, in
  five nullable columns that came with migration 0015 (6). One publish runs at a
  time, and a second sends nothing (11.2). It never reads the calendar, and an
  event changed or deleted there is left as it is. `GET /publish/status` says what
  a publish would do, from the database alone, and `POST /publish/run` does it,
  refused with a fixed sentence where writes are off (16). The methodology loader
  refuses a template whose steps mix FTP and LTHR, and a session stored before
  with both kinds is counted as one that cannot be sent (9.2, R46). Planning has
  the Publish block under the week, and its Replace question says that a
  published week's events go at the next Publish (4.2). The page of a planned
  session says "Published on" and when, and when Intervals.icu answered another
  length (4.1). Settings ends with Destinations, the checklist of 14.5 as text
  (4.4). `render.yaml` sets `ALLOW_INTERVALS_WRITES` to true for the production
  service, and nothing else names it (5.6).
  - **Rulings of step 13** (the planner's, not the athlete's; each is said where
    it belongs): `event_for` taking the title beside the session, and the hash as
    the SHA-256 of the payload as JSON with sorted keys, no spaces and no ASCII
    escapes (14.2); removing before sending, the removal committed before the
    upsert (14.2); a session sent whose event is missing from the answer keeping
    its columns while the others are stored, the run then failing as for an
    unexpected reply; an answer's event with an id not above 0 counted as missing,
    the first of two with one `external_id` used, and a length or a load the
    column cannot hold stored as null (14.2, 6); a published session with no event
    now counted as one that cannot be sent and its event not removed (14.2);
    `pending` not looking at whether writes are on, the writes-off refusal coming
    before the lock, and the sentence for sessions that cannot be sent (14.2, 16);
    a Generate between a run's read and its upsert not locked against, the next
    publish removing what it sent of a replaced week (14.2); the loader's sentence
    and its refusal at the template (9.2), with existing tests whose made-up
    templates mixed the two kinds changed because the new refusal fires in them;
    the one Publish block with its list of counts, the counts left out at 0 and
    every sentence the screens say (4.1, 4.2); the heading "To be sent" kept on the
    page of a planned session (4.1); and the section's name "Destinations" and its
    first sentence (4.4).
  - **Left as it is:** R45, older than step 11: the Thresholds link of
    Destinations is one more link inside Settings that brings its section into
    view without moving the focus there.
  - **Left to step 14:** the scheduled publish job, which is to share the run's
    function, `publish_once`, as the sync job shares `sync_once` (5.5). Built in
    step 14 (below). **Left to
    the athlete:** the test matrix of 14.5, walked after the deploy, its results to
    be recorded in 14.5. It was walked on 2026-12-05 and is recorded there.
    **Left to stage 3:** the drift check (14.4). Still
    **Verify**: whether the Garmin filter follows `indoor` (14.2, 14.5); whether
    Intervals.icu reads every form of the workout text as meant (14.3); and
    whether the service that already exists takes `ALLOW_INTERVALS_WRITES` from
    `render.yaml`, which Planning's Publish block shows after the deploy (5.6).
    That last one was confirmed on 2026-12-05 (5.6).
    Open: whether the bulk delete ignores an id it does not find, on which the
    removal of an event already deleted in Intervals.icu relies (R47).
- The publish job (5.5, 14.2, 16), step 14, built on 2026-12-05. The athlete
  waived the approval of the step's plan that day. What 5.5 planned was decided
  on 2026-12-01, with stage 2's plan: a daily job at minute 27 of an hour in which
  the sync runs, which follows the sync job and shares `publish_once` as the sync
  job shares `sync_once`; every other choice is a ruling of step 14.
  `POST /api/internal/jobs/publish`, behind the job secret, runs the same publish
  as Planning's Publish and answers with a status and no body.
  `.github/workflows/publish.yml`, "Scheduled publish", calls it once a day at
  09:27 UTC, ten minutes after the sync's run of 09:17, and by hand, through the
  sync's script, `.github/scripts/call-job.sh`, whose sentences are now one set per
  job. A test reads both scheduled workflows and holds their job, schedule,
  concurrency group, secrets, permissions and fork guard; the script's tests run
  every answer for the publish job too, and against the application with writes
  off. No screen changed: Planning's "Last published on" is the latest time a
  session that is published now was sent, by the job or by the button, and
  nothing behind the login records a failed run of the job (5.5). No migration,
  and no table changed.
  - **Rulings of step 14** (the planner's, not the athlete's; each is said where
    it belongs): the job's answers, `204` when the publish ran, whatever it sent,
    nothing included, and when another publish was running, otherwise the status
    Publish would get: `409` where writes are off, or where no API key is set and
    there is something to send or remove; `502` when Intervals.icu refused the
    key, could not be reached, or answered without an event sent; `503` with its
    `Retry-After` (5.5, 16); the hour, 09 UTC, so 09:27; the run by hand, a
    concurrency group of its own and the sync's two Actions secrets (5.5); the
    script's sentence for a `409`, the only one that differs by job: the sync's as
    it was, the publish job's "The service cannot publish as things stand (409).
    Publishing is turned off there, or no API key is set: Planning and Settings
    say which.", and for a job of any other name "The service cannot run the
    `<job>` job as things stand (409)." (5.5); and no screen changed (4.2).
  - **Left to the athlete:** the test matrix of 14.5, walked after the deploy, its
    results to be recorded in 14.5. It was walked on 2026-12-05 and is recorded
    there. Still **Verify**: whether the service that
    already exists takes `ALLOW_INTERVALS_WRITES` from `render.yaml` (5.6); until
    it does, every run of the scheduled publish fails with its `409`. It did, as
    the athlete saw on 2026-12-05, with no value typed by hand (5.6). Still
    **Verify** from step 13: whether the Garmin filter follows `indoor` (14.2,
    14.5), and whether Intervals.icu reads every form of the workout text as meant
    (14.3). Open: R47. If the bulk delete refused an id it does not find, every
    daily run with such a removal to make would fail with `502` and send nothing,
    and so would Publish, until the removal is cleared some other way.

**Done when:**

- A generated bike week passes every invariant and shows in the Calendar. Where it
  stands after step 14: the week builder answers only a week that passes every
  check of 11.1, which Generate stores (10.2), and the Calendar shows the weeks
  generated since step 12 (4.1).
- Property-based tests and one reviewed reference week pass in CI. Where it stands
  after step 10: the properties of the week builder and the test of three
  reference weeks of a made-up cyclist (11.3) are built and run in CI with the
  other tests, and the athlete reviewed those weeks on 2026-12-03 and accepted
  them as they stand (R38). After step 14 it stands as it did.
- The test matrix rows for bike in 14.5 pass, including edit and delete. Where it
  stands after step 13: the matrix is the athlete's walk after the deploy, and
  14.5 says how the row of an edit can be walked in stage 2. After step 14 it is
  still to be walked and recorded. At the close, on 2026-12-05: it was walked that
  day and is recorded in 14.5. The rows of an outdoor ride, an edit, a deletion and
  Google Calendar were not walked, and of the trainer row only Tuesday's session
  was seen in Zwift, so this line does not stand as written. The athlete accepted
  stage 2 with the matrix as it stands (below).
- Publishing twice creates no duplicate event. Where it stands after step 13: a
  second publish sends nothing (11.2, 14.2), and in the run of 14.2 the same event
  sent three times left one event. After step 14 the daily job runs the same
  publish, so a run late, twice or after a press of Publish sends nothing that was
  sent and has not changed.

And a line for each screen the stage builds or changes, written when the stage was
planned, on 2026-12-01:

- **Settings** shows the thresholds in force and since when, changes one only on
  confirmation, and shows a proposal with the evidence behind it. It imports the
  history and asks before it accepts deletions. It holds the goal, the windows, the
  preferences and the methodology, says what is still missing before a week can be
  generated (built in step 11 of the order below), and lists the destination
  checklist (built in step 13, 4.4).
- **Statistics:** the data check says how many rides were set aside for flagged
  power and how many of the rides it compares have a load worked out with another
  FTP than Intervals.icu's, and still meets 8.8.
- **The Calendar** shows the generated week next to what was done, a month on a
  wide screen and a week on a phone. The planned hours and load of a week are the
  sums of its sessions. Built in step 12 (4.1).
- **The page of an activity** names each flagged segment, from when to when and
  what it was left out of, and the FTP its load used and whose it was.
- **The page of a planned session**, which is new, shows its steps with targets in
  watts or beats per minute, the reason for the session, the text sent or to be
  sent, and whether it is published. Built in step 12 (4.1) with the text to be
  sent and "Not published"; what it shows of a session published was built in
  step 13.
- **Planning** shows the outline and the week, and edits nothing before stage 3.
  Generate makes the next week, or says which inputs conflict. Built in step 11
  (4.2); that Generate replaces a week not yet begun reads "edits nothing" loosely
  (12.1). Since step 12 a session's title leads to its page, and since step 13
  Publish sends the plan to Intervals.icu (4.2). Since step 14 the publish job
  also publishes once a day, as Publish would; the screen did not change (5.5).

**The order** (planned on 2026-12-01): fourteen steps, one pull request each.

1. Thresholds kept here, confirmed on Settings (3.1).
2. The stream checks (7.4).
3. The FTP proposal (8.2).
4. A ride's load by our own threshold (8.5).
5. Importing the history from Settings (4.4).
6. The write calls of the Intervals.icu client, and the command that tries them
   (14.2). The application itself wrote nothing until step 13.
7. Goal, availability and preferences on Settings.
8. The methodology: schema, loader, primitives and the Polarized file, and its
   section on Settings (3.4).
9. The validator, and the outline of a plan.
10. The week: sessions, scheduling and targets, with the property-based tests and
    the reference week.
11. The plan stored, and the Planning screen with Generate. The plan keeps a copy
    of the inputs it was made from (6). Settings lists what is still missing before
    a week can be generated (4.5).
12. The Calendar with planned next to completed, and the page of a planned session
    (4.1).
13. The publisher: publishing from the screen, the destination checklist and the
    test matrix (14).
14. The publish job (5.5).

Since step 14, on 2026-12-05, every step of the order is built. Stage 2 is accepted
when the lines of "Done when" stand, and the test matrix of 14.5 was walked on
2026-12-05 and is recorded there.

The drift check (14.4) is not among them: it comes in stage 3 (5.5). What the plan
found unclear in sections 3, 9, 10, 11 and 14 is not settled here either. Each such
point is ruled on in the plan of the step that needs it.

**Closed on 2026-12-05.** The athlete accepted stage 2 that day with the test matrix
of 14.5 as it stands, in the athlete's words "we are good to close stage 2", and
said to move to stage 3. That is the athlete's decision: for stage 2 only it
overrides "each row must pass before stage 2 is accepted" (14.5), and the third
line of "Done when" does not stand as written. What stays open goes to its own
place:

- Why Saturday's and Sunday's sessions of the week of 7 December 2026 did not
  appear in Zwift or in Garmin Connect on 2026-12-05 (14.5). The athlete is to
  look again on Monday 7 December.
- R47: whether the bulk delete ignores an id it does not find (18).
- **Verify**: whether the Garmin filter follows `indoor` (14.2, 14.5).
- **Verify**: whether Intervals.icu reads every form of the workout text as meant
  (14.3). The forms the three sessions used were read on 2026-12-05: a warm-up, a
  repeat and a cool-down, and a single long step such as `1h20m` and `1h5m`.
  Seconds and steps by LTHR are still unseen.

### Stage 3 — Full triathlon

**Builds:** run and swim athlete models; cross-sport rules; goal types `marker` and
multi-event seasons; Pyramidal, Long distance and Norwegian files; Planning screen with
manual commands, impact panel, warnings and history.

Moved here from stage 1 on 2026-12-01: heart-rate load (8.5), for outdoor rides and
for every activity that has neither power nor pace. With it and the two models, a
load is borrowed only where nothing was recorded to compute one from (R8, R19).
Since step 3 of stage 3 a run's or a swim's is also borrowed until the athlete's own
threshold pace or CSS holds (decided by the athlete on 2026-12-07, 8.5). Step 4 of
stage 3 built heart-rate load; it too is borrowed until the athlete's own LTHR and
maximum heart rate hold and a weighting is set (decided by the athlete on
2026-12-07, 8.5).

Moved here on 2026-12-01: thresholds over time on the Statistics screen (4.3). No
stage owned them before, and they belong with the run threshold pace and the CSS.
Step 5 of stage 3 built them on 2026-12-07.

**Done when:**

- A triathlon week for each methodology passes every invariant. Holds for the
  Polarized file and, since step 18 (2026-12-08), for the Pyramidal file: every
  week of the reference triathlete's plan on Pyramidal passes every invariant
  (`backend/tests/planner/test_pyramidal_weeks.py`, 11.3).
- Every command can be previewed, applied and undone from the Planning screen.
- An edit that breaks a rule shows the warning before it is applied and is kept after.
- The test matrix rows for run and swim in 14.5 pass, or their limits are recorded.

And a line for each screen the stage builds or changes, written when the stage was
planned, on 2026-12-05:

- **Settings** sets the sports practiced and shows the time zone. The run and swim
  thresholds are confirmed like the bike's. A triathlon event, a B or C event and a
  marker goal can be set, and a day for the long run can be chosen.
- **Statistics** shows thresholds over time, with a mark at each change, and
  fitness, fatigue and form by sport from our own loads. Thresholds over time are
  built (step 5, 2026-12-07).
- **The Calendar** shows planned runs and swims, each card with its title, its
  length and its sport, the paces being on the session's page (reworded on
  2026-12-07, decided by the athlete with the plan of step 10; the line first said
  "with their paces"), and a mark on a session edited by hand and on one edited
  outside the application.
- **The page of a planned session** shows the pace targets and the workout text of
  a run or a swim.
- **Planning:** Generate makes a triathlon week. The week editor previews a change
  with its impact and its warnings before it is applied. The history lists every
  change, and any of them can be undone. A session edited outside the application
  can be overwritten or acknowledged.

**The order** (planned on 2026-12-05): twenty-one steps, one pull request each.

Triathlon weeks, published:

1. The profile: the sports practiced, and the time zone shown (3.1; R27, R28).
2. The run and swim thresholds on Settings: threshold pace, CSS from test times,
   LTHR and maximum heart rate per sport, and what Intervals.icu holds (3.1, 8.3,
   8.4).
3. Our own run and swim load, and their rows in the data check (8.5, 8.8).
4. Heart-rate load, for outdoor rides and for activities with neither power nor
   pace (8.5; R8, R19).
5. Thresholds over time on Statistics (4.3).
6. The methodology widened for run and swim: the sports, their environments, the
   anchors `threshold_pace` and `css`, steps by distance, zones, planned load, the
   workout text and the event types (9.2, 9.4, 10.2, 14.3).
7. The Polarized file's run and swim templates, each number reviewed by the
   athlete (9.3; R9).
8. The cross-sport rules, swims placed in windows that allow swimming, and a day
   for the long run (10.3, 10.4, 3.4, 11.1).
9. The triathlon week builder: the split by sport, key and easy sessions per sport,
   where the reference load and the fitness come from per sport, and reference
   weeks (10.2, 11.3; R31 looked at again). Built as the pure builder; Generate
   reading the sports is step 10's (below).
10. Triathlon weeks stored, shown and published; then the athlete walks the run and
    swim rows of the test matrix (10.2, 4.1, 4.2, 14.2, 14.5; R3, R4).

    Added on 2026-12-07, decided by the athlete after step 9 merged: bricks,
    transition sessions on days the athlete chooses (bike then run, swim then
    bike, swim then run, swim, bike and run), are a step of their own right after
    step 10, planned when it comes (R50). It takes no number of its own here, so
    steps 11 to 21 keep theirs. Built on 2026-12-07 ("Built so far", below,
    "Bricks").

Editing the plan:

11. Commands on the server: preview and apply, lock, and what an edit does to a
    published session (12.1 to 12.3).

    Added on 2026-12-08, decided by the athlete after step 11 merged: the week
    brief, a brief per week that Generate takes, is a step of its own right after
    step 11, lane B's next in place of step 12, which follows it and is designed
    on top of the brief. It takes no number of its own here, so steps 12 to 21
    keep theirs. Built on 2026-12-08 ("Built so far", below, "The week brief").
12. Planning's week editor, the impact panel, the warnings, and the Calendar's mark
    for a session edited by hand (4.1, 4.2, 12.2, 12.3).
13. History, undo and revert (4.2, 12.4, 11.2). Built on 2026-12-08 ("Built so far",
    below, "History, undo and revert").
14. Regenerating a week around locked sessions, and a new threshold applied to the
    plan (`RegenerateWeek`, `ApplyThreshold`, 12.1).

Goals:

15. Triathlon events, and B and C events (3.2, 10.2; R34).
16. Marker goals (3.2, 10.2).
17. Multi-event seasons (3.2; R42, R43).

More methodologies, each with its numbers reviewed by the athlete (R9):

18. Pyramidal (9.6). Built on 2026-12-08 ("Built so far", below, "Pyramidal").
19. Norwegian, an approximation (9.5).
20. Long distance: bricks, race pace, durability (9.6).

And:

21. The drift check: a session edited in Intervals.icu is marked, and the athlete
    overwrites or acknowledges (14.4, 5.5).

The order, which model plans and orchestrates each step, and the lanes below were
approved by the athlete on 2026-12-05. Each step still gets its own plan, and the
athlete's approval of it, before it is built.

**Which model plans each step** and orchestrates it: Fable for steps 6, 9, 11, 14,
15, 16, 17, 19 and 20, and Opus for the others. Step 13 is raised to Fable at its
plan if reverting a change that later changes depend on turns out subtle; it was
planned and orchestrated on Fable, the athlete's fourth pick of its plan on
2026-12-08. Fable
plans the steps whose plan has to invent structure that later steps build on, or
settle subtle numbers; Opus the steps that extend a pattern stage 2 already has.
Whichever plans, the subagents that write are Opus at medium effort. Step 12 was
planned and orchestrated on Fable by the athlete's choice of 2026-12-08 ("Stay on
Fable"), its subagents Opus at medium effort.

**The lanes:** never more than two steps are written at once.

- Lane A, the athlete's data: steps 1, 2, 3 and 4 in order, with 5 beside 3 and 4.
- Lane B, the planner: steps 6, 7, 8, 9 and 10 in order. Step 6 starts with step
  1; reading the stored run and swim thresholds into a plan is step 10's. Step 9
  needs steps 1, 7 and 8, and step 10 needs steps 2 and 9.
- After step 10: the bricks (above, added on 2026-12-07), then step 11, the week
  brief (above, added on 2026-12-08), then steps 12, 13 and 14, then 21.
- Then steps 15, 16 and 17 in order, with 18 beside them, and 19 and 20 after 17.

Two lanes are kept apart this way: a worktree and a session each; a test database
each, named on the command line by `TEST_DATABASE_URL` (its name must end in
`_test`), never in `.env`; a branch `stage-3/<step>` for each pull request instead
of `development`; and merges one at a time, the second rebased onto `main` first.
Of two new migrations, the one merged later takes the next revision, and
`tests/db/test_migrations.py` catches a miss.

What the plan of the stage found open is not settled by this approval. Each such
point is ruled on in the plan of the step that needs it.

**Added on 2026-12-08,** decided by the athlete: the order of the work is a brief
for each week, built by lane B next and recorded by its own step; then the coach, in
lane A; then the other methodologies (steps 18 to 20). The coach's steps take no
number of the twenty-one, so steps 11 to 21 keep theirs:

- **C1, the coach's engine:** the provider contract, the Claude adapter, the loop,
  the tools that read, the prompt, the conversations stored and the routes, on the
  server alone (15). Built on 2026-12-08 ("Built so far", below).
- **C2, the coach on the screen:** the coach notes for Polarized, written from the
  sources its file lists and reviewed by the athlete before they ship; the chat
  panel, opened from the header on every screen, not on Planning alone (decided by
  the athlete on 2026-12-08); the Coach section of Settings (4.4, 4.6). Built on
  2026-12-08 ("Built so far", below).
- **C3:** the coach proposing a week's brief, once the brief is built (15.1).

C1 and C2 are two pull requests (decided by the athlete on 2026-12-08).

The same day, on the athlete's yes, step 18 (Pyramidal) was started in a lane of
its own, lane C, beside the coach's, and built before the coach's step C2. Its
coach notes come after C2, written by lane C in C2's format with the athlete's
review (decided by the athlete on 2026-12-08; 9.6).

**Built so far:**

- The profile (step 1; 3.1, 4.4, 6, 16), on 2026-12-05. `GET /athlete` answers the
  time zone and the sports practiced, and `PUT /athlete` sets the sports alone;
  Settings has a Profile section, second, with a box for each sport and the time
  zone as text. Decided by the athlete on 2026-12-05, in the plan of the step: the
  time zone is shown and not set here, and the sync still copies it from
  Intervals.icu; units are metric and are not collected; the sports practiced are
  any of bike, run and swim, at least one, the bike alone to start with, and a save
  is just the new set, with no history; nothing plans by them yet, and Settings
  says so; before the first sync there is no athlete, so the read is empty and a
  save is refused in a fixed sentence. Rulings of step 1 of stage 3: the three
  checks on `athlete.sports`, their form and their names (6); the order bike, run,
  swim in which the set is stored and answered; the framework's 422, with no
  sentence of ours, for a body the route cannot take; reading the row again under
  the athlete's lock (16); and every sentence the section shows (4.4). It closed
  R27 and R28. What is left: nothing reads the sports practiced before the
  triathlon week builder, step 9, and until then the planner plans the bike alone
  and the base says bike (3.2). Of the line for Settings under "Done when", the
  step meets the first half, "sets the sports practiced and shows the time zone".
- The run and swim thresholds on Settings (step 2; 3.1, 4.4, 6, 7.1, 8.3, 8.4,
  16), on 2026-12-06. `GET /athlete/thresholds` answers seven thresholds, the
  bike's three, the run's threshold pace, LTHR and maximum heart rate, and the
  swim's CSS; `POST /athlete/thresholds` confirms any of them, a pace sent as text
  and read by the server; `POST /athlete/thresholds/css-from-test` works the CSS
  out from a 400 m and a 200 m test time and writes nothing; and
  `GET /athlete/thresholds/intervals` answers what Intervals.icu holds for the run
  and the swim too. Settings shows a group per sport, the run's and the swim's
  only for a sport practiced, a pace as 4:05/km or 1:40.5/100 m, and the CSS from
  test times inside the CSS's form. Decided by the athlete on 2026-12-06, in the
  plan of the step: a threshold pace stored in whole seconds per kilometre and a
  CSS in seconds per 100 m, metric only, the units of the plan's snapshot (10.2);
  the CSS from test times by a route that writes nothing, its answer confirmed
  like any value, on a half second when the times give one, and the test times
  not kept; a pace typed as text and read by the server, a pace badly written
  refused in a fixed sentence; the run's own LTHR and maximum heart rate, empty to
  start with and held against each other, the swim with no heart rates, and
  everything that reads the LTHR still reading the bike's (the swim's heart rates
  reversed by step 4, below); the bounds of 3.1; no
  proposal for the run or the swim; the seven always answered, in the order bike,
  run, swim, and the run's and the swim's groups shown only for a sport practiced,
  which keeps its values otherwise; a run or swim confirmation rebuilding no load
  (reversed by step 3, below);
  no migration; and one real read of Intervals.icu's sport settings by the
  checker, which printed names and yes or no facts only (7.1). Rulings of step 2
  of stage 3: the fixed sentences and the form of a pace (3.1, 16); the fields
  `pace`, `time_400m`, `time_200m` and `css`, `value` strict, the framework's 422
  for a pair that is no threshold, and a pace badly written before the first sync
  answering 409 (16); which group of Intervals.icu's is read for the run and the
  swim, a pace from a speed to the nearest whole second, a half going up, and a
  pace outside its bounds not offered (7.1); the CSS of test times stored as
  `manual` (3.1); what the check command prints of the sport settings (7.1); and
  the section's sentences and layout on Settings (4.4). What it changed for the
  bike: nothing a ride or a plan reads. The bike's sentences, bounds and answer
  are as they were, and a test holds that a plan and a ride's load read nothing
  confirmed for another sport. What is left: the unit of Intervals.icu's threshold
  pace stays **Verify** for the run and for the swim, read as a speed in metres
  per second until the athlete has seen it right on Settings (7.1, R49); no
  proposal for the run, from critical speed (8.3), whose place comes back with
  the plan of step 3; their loads, in step 3, and reading them into a plan's
  snapshot, in step 10. Step 3 built the loads, settled the unit for the swim,
  and moved the proposal from critical speed to stage 5 (below). Of the line for Settings under "Done when", the step
  meets "The run and swim thresholds are confirmed like the bike's."
- Our own run and swim load, and their rows in the data check (step 3; 3.1, 4.1,
  4.3, 4.4, 6, 7.1, 8.3, 8.5, 8.8, 8.9, 16, 18), on 2026-12-07. A run's load of
  ours is hours × (v ÷ v_t)² × 100 and a swim's hours × (v ÷ v_t)³ × 100, from the
  moving time, the distance and the threshold pace of the day, rebuilt with the
  rides' loads; confirming a threshold pace or a CSS rebuilds them; the data check
  holds each run and swim against Intervals.icu's load from pace, in the command,
  in `GET /stats/data-check` and on Statistics; an activity's page shows the
  threshold pace or CSS behind a load of ours and whose. Migration 0018 adds four
  columns to `activity` (6): step 8 of lane B merged first and kept 0017, so this
  step's migration is 0018, as the stage's rule for two lanes says.
  - **Decided by the athlete** with the step's plan, approved on 2026-12-07 with
    twelve decisions (planned on Opus): the formulas of 8.5's table, from stored
    columns and no stream; the athlete's own threshold as it holds on the
    activity's day, else the one Intervals.icu recorded on the activity, read as
    a speed in metres per second; the columns of migration 0018, filled from the
    stored payload and kept by the sync; a run's or a swim's load not held to the
    formulas' version; no load of ours without a distance, a moving time or a
    threshold; a confirmed threshold pace or CSS rebuilding the loads and the
    daily series, which reverses step 2's decision; each run and swim compared
    with Intervals.icu's load from pace, ours on Intervals.icu's threshold, within
    3% or 2 points and reported with no pass mark; the day comparison keeping
    Intervals.icu's load for runs and swims; where it shows, in the command, the
    route, Statistics and the activity's page; and the proposal from critical
    speed (8.3) moved to stage 5, with automatic threshold detection.
  - **Measured on 2026-12-07**, on the local copy of a year, read only, counts
    only (8.5, 8.8): Intervals.icu's training load is its heart-rate load on all
    7 runs and 66 swims; of the 65 swims with a load from pace, the table's
    variant agrees with it on 64, and no other variant on more than 40; no run
    carries a load from pace, so the run's variant is not measured (R52); a
    swim's threshold pace is a speed in metres per second (R49, settled for the
    swim); our swim load on Intervals.icu's threshold is 1.5 times Intervals.icu's
    heart-rate load or more on all 65 swims; and a stored series with every swim
    on our load would have agreed with Intervals.icu's on 0 of 275 days for
    fitness and 58 for fatigue, the swims then 44% of all load.
  - **Decided by the athlete after those counts**, on 2026-12-07 ("1, own
    threshold only"), changing the plan's second decision for runs and swims: a
    run's or a swim's load of ours counts, in the daily series, the Calendar, a
    week's sums and the count of loads that are ours, only when it was worked out
    with the athlete's own threshold as it holds on the day; on Intervals.icu's it
    is stored, compared and shown as not counted (8.5, 8.9). With no CSS or
    threshold pace of the athlete's, as on the copy, the stored series stays as
    it was, 275 and 275 days.
  - **Rulings of step 3 of stage 3:** the activity's page never sets
    Intervals.icu's heart-rate load beside our load from pace (4.1); a stored load
    on another threshold than Intervals.icu's when the two differ by half a second
    or more (8.8); the names and shapes of the detail's and the data check's new
    fields (16); the checks of the four columns and their names (6); a pace on the
    screens written to the nearest half second; and every sentence of Settings,
    the activity's page and the section "Data check: runs and swims" (4.1, 4.3,
    4.4).
  - **What it changed:** for a ride, nothing: no ride's load, FTP or comparison
    moved, and `MODEL_VERSION` was not raised. For runs and swims, a load of ours
    counts only from the first day of a threshold pace or CSS of the athlete's.
    Where there is none, as on the copy measured, every stored load of ours is on
    Intervals.icu's threshold and counts for nothing, so the daily series, the
    Calendar and the count of loads that are ours are as they were. The planned
    load of a run and a swim is unchanged (8.5). The first sync after the deploy
    writes nothing, since the migration filled the two new columns of Intervals.icu
    as the sync keeps them.
  - **What is left:** the run's variant and the unit of a run's threshold pace,
    both unmeasured until a run carries a threshold pace and a load from pace at
    Intervals.icu (R49, R52); the athlete's look at the swim's CSS offered on
    Settings against Intervals.icu's settings page, which would confirm the unit
    for the sport settings' field too (7.1); heart-rate load, step 4, for outdoor
    rides and the activities with neither power nor pace (R8, R19); and reading
    the run's and the swim's thresholds into a plan's snapshot, step 10. Step 4
    built the heart-rate load (below).
- Heart-rate load (step 4; 3.1, 4.1, 4.3, 4.4, 6, 7.1, 8.5, 8.8, 8.9, 16, 18), on
  2026-12-07. Our own heart-rate load, Intervals.icu's HRSS as its forum describes
  it, one hour at LTHR scoring 100: the pass that computes our numbers stores the
  time at each heart rate of every activity with a heart-rate stream
  (`MODEL_VERSION` 3), and the rebuild of the loads works a heart-rate load out
  from it for an outdoor ride, a run, a swim and any other activity, with the LTHR
  and maximum heart rate of its sport, the resting heart rate of its day and the
  athlete's weighting. The swim has an LTHR and a maximum heart rate, nine
  thresholds where there were seven; the profile has the weighting; confirming any
  threshold, or saving the profile, rebuilds the loads and the daily series; the
  data check holds every heart-rate load of Intervals.icu's against ours on its
  heart rates, in the command, in `GET /stats/data-check` and on Statistics; an
  activity's page shows our heart-rate load with the heart rates behind it and
  whose. Migration 0020 adds nine columns to `activity` and one to `athlete` (6):
  step 10 of lane B merged first and kept 0019, so this step's migration is 0020.
  - **Decided by the athlete** with the step's plan, approved on 2026-12-07 with ten
    decisions (planned on Opus): the formula, with each sample standing for the time
    to the next one capped at 10 seconds, a heart rate missing or below 30 counting
    nothing and only samples where the distance rose counting when a distance
    stream is stored, and the weighting one of the two published constants; the
    swim's own LTHR and maximum heart rate, confirmable as the run's, which reverses
    step 2's "the swim has no heart rates"; which heart rates each activity reads,
    the bike's for an outdoor ride and any other sport, the run's for a run and the
    swim's for a swim; the order power, pace on the athlete's own threshold, heart
    rate on the athlete's own LTHR and maximum heart rate, else Intervals.icu's
    load, a heart-rate load on Intervals.icu's heart rates stored, compared and
    shown as not counted; the resting heart rate of the day's wellness record, with
    none that day no heart-rate load of ours; the weighting a profile setting, none
    by default, with no heart-rate load of ours until it is set; the time at each
    heart rate stored and every heart-rate load worked out from it, a confirmed
    heart rate or weighting rebuilding the loads and the series, and the formulas'
    version raised; the columns of migration 0020; each activity's heart-rate load
    compared within 3% or 2 points in five groups, the day comparison taking ours
    on Intervals.icu's heart rates for outdoor rides and other sports; and the
    activity's page with our heart-rate load, its heart rates and whose,
    Intervals.icu's beside it, and that it is not counted until the athlete's own
    LTHR and maximum heart rate hold.
  - **Measured on 2026-12-07**, on the local copy of a year, read only, counts
    only, with the weighting set in the profile (8.5, 8.8): our heart-rate load on
    Intervals.icu's heart rates agreed with Intervals.icu's on 258 of 266
    activities, 66 of 66 swims, 9 of 9 outdoor rides, 6 of 6 runs, 53 of 53 other
    activities and 124 of 132 rides with power; every heart-rate sample in the copy
    is a whole beat; the resting heart rate of the activity and of the day's
    wellness record agreed on 268 of 269 activities and gave the same counts;
    counting every sample as one second, not capping the step, or keeping the
    samples where the distance stood still each agreed on fewer; and with every
    heart-rate activity on our load on Intervals.icu's heart rates, fitness and
    fatigue agreed with Intervals.icu's daily values on 275 of 275 days, heart-rate
    loads making 38% of all load.
  - **Rulings of step 4 of stage 3:** a ride with power is one whose
    `measured_power` is true or that has a normalized power of ours (8.5); among
    loads on Intervals.icu's numbers, pace before heart rate, and Intervals.icu's
    pair of heart rates used whole when only one of the athlete's holds (8.5); the
    first sample counting even without a distance, the streams read to the shorter
    of time and heart rate, a heart rate below 30 judged before it is rounded, and
    a heart rate put at its nearest whole beat, a half going up (8.5); no load of
    ours when the resting heart rate is not below the LTHR or the LTHR not below
    the maximum (8.5); a flagged heart-rate dropout still only marked (8.5); the
    profile's save rebuilding on every save, the weighting always sent, strict, and
    the sentence of its refusal (3.1, 16); the columns' names, the empty list of
    `hr_time` apart from null, the checks of migration 0020 and their names,
    `ck_activity_load_hr_order` among them (6); the comparison taking the resting
    heart rate Intervals.icu recorded, its group names, a ride with power compared
    too, "other heart rates" compared exactly, and what the command prints with no
    weighting (8.8); the names and shapes of the detail's, the profile's and the
    data check's new fields, `intervals_hr_load` given only beside a heart-rate
    load of ours, and a load from pace no longer given for a run or a swim whose
    load of ours is a heart-rate load (16); and every sentence of Settings, the
    activity's page and the section "Data check: heart-rate load" (4.1, 4.3, 4.4).
  - **What it changed:** with no LTHR or maximum heart rate of the athlete's, or no
    weighting, nothing counted moves: a heart-rate load of ours is either not worked
    out or on Intervals.icu's heart rates, and the activity brings Intervals.icu's
    load, so the daily series, the Calendar and the count of loads that are ours
    are as they were once the pass has gone through every activity again. Until an
    activity's turn in that pass, a ride with power brings Intervals.icu's load, as
    after any raise of the version (8.9). No ride's load from power, FTP or
    comparison changed, and no run's or swim's load from pace. The planned load of
    every session is unchanged (8.5). The first sync after the deploy writes
    nothing, since the migration filled Intervals.icu's four new columns as the
    sync keeps them.
  - **What is left:** the athlete's own LTHR and maximum heart rate for each sport,
    and the weighting, before any heart-rate load of ours counts; the runs compared
    are few (R55); and our heart-rate load waits on a weighting the athlete must set
    (R56).
- Thresholds over time on Statistics (step 5; 4.1, 4.3, 16), on 2026-12-07.
  Statistics opens on a section that draws each value the athlete confirmed for one
  threshold, from the first to today, as `GET /athlete/thresholds` lists them, with
  the values in a table; the line chart (`src/charts`) gained four options, each
  off unless asked, so a chart that asks for none draws as before. With it, two
  leftovers of step 4: the activity's page shows a counted heart-rate load once,
  and the mock calls heart rates the athlete's own only where its Settings holds
  them. The step changed the frontend and the documents only: no route, response
  model, migration or example of a response model, and no number stored or worked
  out.
  - **Decided by the athlete** with the step's plan, approved on 2026-12-07 with
    seven picks (planned on Opus): all nine thresholds, those with a value offered
    in the route's order, the section opening on the bike's FTP when it has one,
    otherwise on the first offered; one threshold at a time on one chart; from the
    threshold's first value to today, with no choice of period; paces on an axis
    turned upside down, faster higher, with ticks written as paces; a mark at every
    confirmed value, one repeating the number before it included; Settings keeping
    its lists of what held before; and the section first on Statistics (4.3, 4.4).
    And the two leftovers of step 4: a counted heart-rate load shown once, as
    "Load" with Intervals.icu's heart-rate load beside it, and the row "Our load
    from heart rate" only when ours is not counted (4.1); and in every scene of the
    mock, an activity's heart rates called the athlete's own only where the mock's
    Settings holds them for that sport on that day.
  - **Rulings of step 5 of stage 3:** the section's choice, its points, its
    axis, its color, its sentences, what stands beside the chart, the table and
    its columns, "Confirmed on" as the day of `confirmed_at` in the viewer's time
    zone, and the empty states linking to Settings (4.3); a threshold's names,
    sources and written values moved to one module that Settings and Statistics
    read (`src/pages/settings/thresholdWords.ts`), Settings showing what it showed;
    the chart's options: steps that hold a value until the next point, dots at
    every point or at those a test passes, an axis of values without 0, and an
    axis turned upside down with ticks the caller writes and room made for them,
    the point at today on thresholds over time having no mark (4.3); nothing
    beside a counted heart-rate load when Intervals.icu has no heart-rate load
    (4.1); `/stats/thresholds` left unbuilt, since the screen reads
    `GET /athlete/thresholds` (16); and the mock's
    invented thresholds, five values of the bike's FTP (one an estimate of ours,
    one from Intervals.icu, one repeating the number before it) and, under
    `?sports=confirmed`, three of the run's threshold pace and of the swim's CSS
    and two of the run's LTHR, with the bike holding an invented maximum heart
    rate from the day of its LTHR in every scene.
  - **The pieces:** the chart's options (`bc32fa5`); the section (`0a18d7f`); the
    mock's thresholds (`66268c9`); the activity's load rows (`b02f35d`); the mock's
    heart rates (`0e5758b`); the marks of the confirmed values only (`e961e03`);
    and these documents.
  - **What it changed:** nothing stored, sent or worked out; Settings shows what it
    showed; an activity whose heart-rate load of ours counts lost its second row.
  - **What is left:** nothing new; no risk was opened.
- The methodology widened for run and swim (step 6; 6, 8.1, 8.5, 9.2, 9.3, 10.2,
  11.1, 14.2, 14.3, 16), on 2026-12-06. A methodology file may name the bike, the
  run and the swim, each template held to its sport's environments and anchors,
  with targets against `threshold_pace` and `css` and swim steps by `distance_m`
  (9.2). The plan in memory holds a run and a swim: steps against the two new
  anchors resolved to whole seconds of pace, a swim step by distance with its
  metres and the seconds they take, and a snapshot with a threshold pace and a CSS
  (10.2). A planned step of a run or a swim has its zone (8.1) and a session its
  planned load (8.5); `S-TARGET` judges a pace and the seconds of a step by
  distance (11.1); the stored form, the workout text and the event of a run and a
  swim are written (6, 14.3, 14.2). The athlete approved the step's plan as
  written on 2026-12-06, with its sixteen picks, and answered its three questions:
  in step 6 a run is prescribed by pace only, so a plan reads no run LTHR; a rest
  at the wall with no target is left to step 7's plan; and the note of units goes
  to lane A, whose step 2 stores the run and swim thresholds in the snapshot's
  units or names its own for step 10 to convert (10.2). Each pick is a ruling of
  step 6 of stage 3, approved by the athlete with the step's plan, and is said
  where it belongs.
  - **Rulings of step 6 of stage 3 made after the approval** (not part of what the
    athlete approved; the review lists them for the athlete): the key `range` for
    a target against `css`, the loader's sentence of one target kind per workout,
    and a written `null` for `duration` or `distance_m` refused (9.2); a planned
    step's `fraction` renamed `range`, its stored key unchanged (10.2, 6);
    `planned_load(sport, items, snapshot)` and no load for no steps (8.5); what
    `can_resolve` holds (10.2); the bounds by anchor in one table,
    `_TARGET_BOUNDS`, the case `seconds_not_derived`, and a swim target below zero
    left to `swim_pace_below_min` (11.1); the stored key `offset` for a step
    against `css`, with `metres` only when it is by distance (6); `NO_SUCH_PACE`
    and `percents` refusing a step against `css` (14.3, 14.2); the page of a
    planned session kept to a ride's steps (`ShownAnchor`, 16); and in the tests,
    the strategies drawing sessions of the three sports (`sports=`), their keyword
    `both` renamed `every`, and the two tests that had a test database's name
    written in them reading it from the test URL.
  - **What it changed for a ride:** nothing. The shipped Polarized file's bytes and
    hash are as they were (9.3). No number of a ride, no ride's stored JSON,
    workout text, event or published hash changed: the first commit of the piece
    that wrote the stored form, the text and the event pinned a ride's two event
    hashes and its stored JSON on the code as it was before, and they still hold.
    The reference weeks of 11.3 are byte for byte what they were. No table, column or
    migration was added, no primitive (9.4), and no route's answer or screen changed.
    `schema_version` and the version of the copy of the inputs stay 1.
  - **What is left:** step 7, the Polarized file's run and swim templates, whose
    plan settles a rest at the wall with no target; step 8, the cross-sport rules;
    step 9, the triathlon week builder, until which the planner plans the bike
    alone and reads no sport practiced; step 10, which reads the stored run and
    swim thresholds into a plan's snapshot, stores runs and swims
    (`planned_session` still refuses any sport but the bike), widens the page of a
    planned session (16), and after which the athlete walks the run and swim rows
    of the test matrix (14.5). Still **Verify**: the event's `type` and `indoor`
    for a run and a swim (14.2) and the text of a pace (14.3), with the risk
    recorded under R4. The pace bounds of `S-TARGET` and the zone boundaries of a
    pace are defaults the athlete has not reviewed (R9). Open: R48.
- The Polarized file's run and swim templates (step 7; 4.4, 9.2, 9.3, 18), on
  2026-12-06. The shipped file is version 3 and names the bike, the run and the
  swim: short and long run intervals outdoors by threshold pace, short and long
  swim intervals in the pool by CSS with every step by distance, an easy run
  outdoors and on the treadmill, an easy swim in the pool and in open water, one
  key run and one key swim a week at most, and a long run of at most 30% of the
  week (9.3). The user waived approval of the step's plan on 2026-12-06 ("no need
  for my approval on the plan"), so every choice of the step is a ruling of step 7
  of stage 3 that the athlete did not approve with a plan. The athlete then
  reviewed the run and swim numbers and accepted them on 2026-12-06, after the
  step's pull request was opened ("reviewed and merged"; R9): the file's header
  says so, each number stands beside the source it is drawn from or a comment that
  no source read gives it, and 9.3 lists both. Of the sources, Friel's page was read in full on 2026-12-06 and of
  Wakayoshi 1992 only its listing; Helgerud 2007, Seiler and others 2013 and
  Seiler and Hetlelid 2005 could not be read that day, so their use for the run
  was not checked against the papers, which the file says beside each (9.3). Also rulings of step 7: the rest between swim repeats is an easy
  swim with a target, so no step without a target was added (9.3); there is no
  long swim; and on Settings a methodology's templates are listed with their sport,
  the easy ones under "Easy sessions", with the long run and the long swim in
  words beside the long ride (4.4).
  - **What it changed:** the file's bytes, and so its SHA-256, which a test pins
    and which changed on purpose. A week generated before this step was made with
    another file, so the Calendar shows its intensity without the target, with the
    sentence that the methodology file has changed since the week was planned
    (`changed`, 16), until the week is generated anew. No number of a ride changed,
    and the week builder still plans the bike alone: the reference weeks of 11.3
    are byte for byte what they were, and a test holds that the file plans the
    reference cyclist's weeks as the same file narrowed to the bike does. No
    table, column, migration, primitive or route was added. The methodology's
    response models already named the three sports and their environments; the
    frontend's types now do too, but for a planned session, which stays a ride
    until step 10.
  - **The review recorded:** a follow-up changed the file's header to say that the
    athlete reviewed and accepted the run and swim numbers on 2026-12-06, and
    nothing else: no number, key, source or other comment, and the file stays
    version 3. Its SHA-256 changed once more, on purpose, with the test that pins
    it. So a week generated between the two merges was made with another file too,
    and the Calendar shows its intensity without the target, with the sentence that
    the methodology file has changed since the week was planned (`changed`, 16),
    until the week is generated anew.
  - **What is left:** step 8, the cross-sport rules; step 9, the triathlon week builder, which plans from
    these templates and reads the sports practiced, and whose list of the
    templates a week needs (`needed_templates`) must then keep to the sports it
    plans; step 10, which stores and publishes runs and swims, after which the
    athlete walks the run and swim rows of the test matrix (14.5).
- The cross-sport rules and a day for the long run (step 8; 3.4, 4.4, 6, 9.4, 10.3,
  10.4, 11.1, 16, 18), on 2026-12-07. `W-CROSS` checks the rules about runs of 10.4
  beside the day without a key session, as three more cases:
  `key_run_after_key_ride`, `long_run_after_long_ride` and `ride_and_run_same_day`,
  looking back on the week before (11.1). The preferences gain the long run's day,
  `planning_setting.long_run_day` by migration 0017, refused in three fixed
  sentences after the first, and Settings shows it to an athlete who runs (3.4,
  4.4, 16). The athlete approved the step's plan as written on 2026-12-07
  ("Approve as written"), and with it: the three cases of `W-CROSS`, a day with a
  ride and a run reported because 10.4 is read literally, only a swim sharing a day
  with either; the 24 hours measured start to start, the week before's key rides
  included; the long run's three refusals and their order, after the long ride and
  the rest day on one day, Sunday's day after being Monday; `PUT /preferences`
  taking the day as optional; and the long run's day shown on Settings only when
  the profile names the run. Rulings of step 8 of stage 3, approved with the plan:
  no brick yet, so neither rule about runs has an exception, recorded open (R50);
  10.4's defaults in code, with no methodology file tightening them until a
  methodology needs it (steps 19 and 20; 9.4); placing swims in windows that allow
  swimming left to step 9's builder (10.3), with a test that `S-WINDOW` reports a
  swim in a window that names only the bike; the long run's day not an input of a
  plan, nor in its `parameters`, before step 9; and, should lane A's step 3 merge
  first with a migration of its own, this step's migration renumbered 0018 (step 8
  merged first and kept 0017; step 3's is 0018).
  Rulings of step 8 made after the approval: the section's sentences, the long
  run's place after the rest day, and the line hidden until the profile is read
  (4.4).
  - **What it changed:** for a week the builder makes, nothing. It still plans the
    bike alone, so none of the three new cases can fail on one of its weeks, and the
    reference weeks of 11.3 are byte for byte what they were. No primitive or route
    was added, and no plan's copy of its inputs changed: `PARAMETERS_VERSION` stays
    1. One column and three checks of the table, with no row changed (6). Of the
    line for Settings under "Done when", the step meets "a day for the long run can
    be chosen".
  - **What is left:** step 9, the triathlon week builder, which reads the long
    run's day and adds it to a plan's `parameters`, places runs and swims (swims in
    windows that allow swimming, 10.3), keeps `needed_templates` to the sports it
    plans, and widens the sentence of the reason `long`, "The week's long ride.",
    which a long run will carry too; then `W-CROSS` holds on every week it builds.
    A brick, a ride then a run in one window, against "a window holds one session"
    (10.3), is open (R50) until Long distance (step 20) needs one; since
    2026-12-07 a step of its own right after step 10 (decided by the athlete).
- The triathlon week builder (step 9; 3.1, 3.4, 10.1, 10.2, 10.3, 10.4, 11.1, 11.2,
  11.3, 18), on 2026-12-07. The pure week builder and plan take the sports they
  are planned for (`WeekInputs.sports`, `PlanInputs.sports`, the bike alone by
  default) and plan the key and easy sessions of the bike, the run and the swim
  together (10.2, "The week as built across sports"). The athlete approved the
  step's plan on 2026-12-07 and decided four things with it: key sessions stay at
  most two a week in total, taken in turn over the sports, as the Polarized file
  was reviewed (`per_week` 1 to 2, `per_sport_max` bike 2, run 1, swim 1), raising
  the week's most being a later change of the file; a week's planned time is split
  by default shares of 50% bike, 30% run and 20% swim, rescaled over the sports
  planned, a default in code from no published source (`SHARES`, R9) until the
  event's typical split and the athlete's own weights of 10.2 item 3 are built in
  a later step of stage 3; when a sport's windows are full the others keep growing
  towards the week's target, rather than the week being held to the split; and
  R31 looked at again, a plan's fitness and reference load coming from the daily
  series of the sports it is planned for, added up, which for the bike alone is
  the bike's series, the rule of 2026-12-04. Rulings of step 9 of stage 3,
  approved with the plan: the scope, the pure builder alone, with Generate still
  planning the bike alone; the key cycle (`key_cycle`) and where a week goes on in
  it (`_first_after`, `_choose`), the counts tried from the lower of `per_week.max`
  and the planned sports' `per_sport_max` added up; the refusals `no_threshold_pace`
  and `no_css` after `no_ftp` and `no_lthr`, which now ask only when the bike is
  planned, and `needed_templates` by sport; the long run's day left free in the
  first pass of the key sessions when the run is planned; the easy sessions'
  slots (`slots_by_sport`), a day a ride day or a run day and never both
  (`NEVER_ON_ONE_DAY`), the long ride's slot first, then the long run's, never on
  the day after a long ride (`after_a_long_ride`) unless nothing else is left,
  then the sport furthest behind its share, which is how 10.3's order is read; a
  run outdoors first and on the treadmill only where no outdoor template fits, a
  swim in the pool only, open water never planned yet (R51); a sport's first easy
  session its long one when it has at least two, for the bike and the run, and
  never a long swim; the amounts of each sport by `allocate` and the states of the
  easy training as a fixed walk searched as in stage 2 (`_Easy`); the sentences by
  sport (`reason_sentence`, `limited_by_sentence`), `REASONS` and `LIMITED_BY`
  staying the bike's; the ceilings, the outline's first week and `why_empty` for
  the plan's sports; the copy of the inputs writing `sports` and the long run's
  day only when they are read; the pure rules of R31 (`loads_done`, `fitness_of`);
  the ceiling's property of a single easy-ride template not claimed for several
  sports; and a made-up triathlete's reference weeks beside the cyclist's (11.3).
  - **What it changed for the bike alone:** nothing. The cyclist's reference weeks
    of 11.3 are byte for byte what they were, and `--show` prints them character
    for character as before; the tests of stage 2 hold unchanged; a property holds
    the slots of the bike alone equal to stage 2's rule written out again; and a
    comparison of the old and new builders on 4,000 drawn inputs of the bike
    alone, ceilings included, made on 2026-12-07 outside the repository, found
    them equal. A bike plan's copy of its inputs is byte for byte as before:
    `PARAMETERS_VERSION` stays 1. No table, column, migration, route or screen
    changed.
  - **How long it takes**, measured on 2026-12-07 on the development machine: the
    ceilings of the reference triathlete about 0.2 s and its whole plan of 12 weeks
    about 0.3 s, against about 0.01 s and 0.03 s for the cyclist.
  - **The triathlete's weeks, reviewed.** On 2026-12-07, after the step was built
    and before it was pushed, the athlete reviewed the made-up triathlete's three
    reference weeks, as `--show` prints them, and accepted them ("Accepted"; 11.3,
    R9). These four observations were put to the athlete with the weeks, and stand
    as accepted behaviour of this step, not as open faults:
    - with two key sessions a week taken in turn over three sports, some weeks hold
      no key ride: the recovery week and the event's week of the triathlete have
      none;
    - a sport's only easy session of a week is not called its long one (stage 2's
      rule for the bike), so `W-LONG`'s share does not hold it: in the reference
      build week the bike's one easy ride, 220 minutes, is most of the bike's time;
    - the triathlete's Wednesday window is 90 minutes, so its long run, 90 minutes
      in the build week, is barely longer than its other run, 85;
    - the event's week holds a ride of over two hours on the Saturday before the
      event, as the cyclist's does: the taper's shape is stage 2's.
  - **What is left:** step 10, which reads the profile's sports, the run's and the
    swim's thresholds and the series by sport into Generate, says what is still
    missing by sport (`ready.missing`), stores, shows and publishes triathlon
    weeks with their sentences by sport, after which the athlete walks the run and
    swim rows of the test matrix (14.5); the event's split and the athlete's
    weights in place of `SHARES` (10.2 item 3), a later step of stage 3. Open: R50
    and R51.
- Triathlon weeks stored, shown and published (step 10; 3.1, 3.2, 3.4, 4.1, 4.2,
  4.4, 6, 10.1, 10.2, 14.2, 14.5, 16, 18), on 2026-12-07. Generate plans the
  sports of the athlete's profile, reads the run's threshold pace and the swim's
  CSS into the plan's snapshot and the series of the planned sports added up, says
  what is still missing by sport, and stores runs and swims (migration 0019,
  `0019_planned_session_every_sport`); the plan's routes answer them, with
  sentences by sport, `by_sport` on a generated week, every threshold in
  `made_from` and every anchor on the page of a planned session; Planning, the
  Calendar, a session's page and Settings show them (10.2, "Since step 10 of
  stage 3"; 16; 4.1, 4.2, 4.4). Planned and checked on Opus, written by
  subagents.
  - **Decided by the athlete** with the step's plan, approved as written on
    2026-12-07 with five picks: Generate plans the sports of the profile,
    whatever the event, triathlon events coming in step 15; a sport practiced that
    no window of the weekly template allows is missing, and Generate refuses
    (`no_window`, `no_run_window`, `no_swim_window`); the load done of runs and
    swims read as stored, our own where it can be worked out since step 3, with
    nothing waiting; a generated week on Planning shows time, load and share by
    sport, the server's (`by_sport`), when it has more than one sport; and a
    Calendar card shows its title, its length and its sport, the paces staying on
    the session's page, which rewords the screen line above.
  - **Rulings of the step's planner, approved with the plan:** the snapshot holds
    a threshold pace or a CSS only for a plan of that sport, read as in force on
    the week's Monday, and no run or swim heart rate, so a bike plan's snapshot
    and copy are byte for byte as before and `PARAMETERS_VERSION` stays 1; the
    series' last day is that of the series of all sports, and a planned sport with
    no series adds 0 (R31); `thresholds_changed` over every threshold the plan is
    made with, by its sports; the missing cases and their order (4.4); the page of
    a planned session with every anchor, a pace's target in whole seconds with the
    faster end first, a run step's percentages of threshold speed, none against
    CSS, and the metres of a swim step by distance (16); `made_from.ftp` nullable;
    the base naming the profile's sports (3.2); migration 0019's two checks
    widened under their names, and its downgrade refused by the database while a
    run or a swim is stored (6); reasons said through `reason_sentence` and what
    limited a week through `limited_by_sentence`, the plan's sports read by
    `sports_planned` (10.2); and the screens' words: "Planned run" and the
    environment on a session's page, paces in /km and /100 m, a sport's word on
    each session on Planning unless the week is the bike alone, "The week by
    sport", Made from's rows by the thresholds the server gives and "Series up
    to", and Settings' "Generate plans the sports ticked here." and "Weeks with
    runs keep this day for the long run." (4.1, 4.2, 4.4). The mock gains the plan
    scene `triathlon`, on Planning, the Calendar and a session's page; the checker
    looked at it at desktop and phone width on 2026-12-07.
  - **What it changed for the bike alone:** a bike plan's snapshot, stored copy,
    sessions and events are byte for byte as before, the cyclist's reference weeks
    of 11.3 unchanged, and a ride's answers are as before plus the new fields, null
    where they do not apply. One consequence of the series' last day: an athlete
    with activities of other sports and none of the bike, planning the bike, now
    has a series' last day, where before there was none.
  - **What is left:** the athlete's walk of the run and swim rows of the test
    matrix after the step is deployed (14.5), which settles the event's `type` and
    `indoor` for a run and a swim (14.2, R3) and the text of a pace on the watch
    (14.3, R4); not walked yet. Then the bricks, a step of their own (R50), and
    the editing steps. Of the screen lines under "Done when", the step meets
    "Generate makes a triathlon week" on Planning, the Calendar's planned runs and
    swims as reworded, and the page of a planned session's pace targets and
    workout text of a run or a swim. Open: R50 and R51.
- Bricks (the brick step, after step 10, with no number of its own; 3.3, 3.4, 4.1,
  4.2, 4.4, 6, 9.4, 10.1, 10.2, 10.3, 10.4, 11.1, 11.2, 11.3, 14.2, 14.3, 14.5, 16,
  18, Appendix A), on 2026-12-07. The athlete picks a kind of brick for a weekday on
  Settings; the week builder places it, its legs back to back in one window in race
  order, or leaves it out and says so; Generate stores each leg's place, the plan's
  routes answer it and the bricks a week left out, and Planning, the Calendar and a
  session's page say them; each leg is published as its own event (10.2, "Bricks as
  built"). Migrations 0021 (`planning_setting.bricks`) and 0022
  (`planned_session.brick_leg`) (6). Step 4 of stage 3, built in the other lane,
  merged first with its migration 0020, so the brick step's two migrations, built
  as 0020 and 0021, were renumbered to 0021 and 0022 when `main` was brought into
  the branch, with no other change, as the stage's rule for two lanes says.
  - **Decided by the athlete** with the step's plan, approved as written on
    2026-12-07 ("Approve as written"), with five picks, each decided as
    recommended: four kinds of brick, in race order, bike then run, swim then bike,
    swim then run, and swim then bike then run; the athlete picks a kind for a
    weekday on Settings, at most one brick a day, every week, never on the rest
    day, the kinds offered being those whose sports are practiced; one main leg,
    the bike when the brick has one, else the run, sized like any easy session and
    the week's long ride or long run when the brick is on that day, the other legs
    lasting the shortest their easy template allows (30 minutes for a run and for
    a swim in the Polarized file), with no new number; a brick's day holds the
    brick alone, one session against the daily limit, no key session and no other
    session; and a brick that cannot be held is left out and the week says so,
    Generate not refusing because of it.
  - **Rulings approved with the plan:** the legs back to back, each starting when
    the one before it ends, with no transition time planned; each leg an ordinary
    session of its sport, with its own load, zones, workout text and one calendar
    event; on the long ride's day a brick must have a ride, on the long run's day
    only swim then run, refused on Settings otherwise; a brick's leg that is not
    the main one never the long session; the bricks left out worked out when read
    and stored nowhere; both existing reference fixtures unchanged and a third made
    for the athlete to review.
  - **Rulings made while building**, told to the athlete as they were made and not
    objected to; they remain rulings, not the athlete's decisions: a held brick is
    whole in every week built, even above the target, as the key sessions are, no
    rule of the builder saying so but `S-BRICK` refusing a state without the main
    leg; off the long ride's day (or the long run's) the main leg is the sport's
    next easy slot after the long one, and always has a length when the sport has
    easy time (`allocate`'s `at_least`), so such a week has at least the long
    session and the brick's main leg of that sport; with no long ride's day, or
    none that fits, the main leg can be the week's long ride (or long run), being
    the largest slot; the brick days are wishes to the placement of the key
    sessions, kept before the long days give way, in four passes (`_passes`); when
    no count of key sessions has a week, the earliest brick that has a window is
    left out and the week worked again, until one has a week or no brick is left,
    so the earliest day's brick gives way first; a week with more key sessions
    within its target is still chosen before one that holds the brick above its
    target (`_chosen` unchanged), so a brick can be left out because a key session
    took its day in the week chosen; the preferences' rules do not read the sports
    practiced, so a brick of a sport not ticked is kept and not planned (`asked`),
    the form offering only the kinds of the sports practiced and listing a stored
    kind that is not among them; the stored form, `planning_setting.bricks` (a
    JSONB object, migration 0021) and `planned_session.brick_leg` (migration 0022),
    the plan's copy writing `bricks` in `preferences` only for the bricks the plan
    reads and only when there is one, so `PARAMETERS_VERSION` stays 1; the
    publisher unchanged, a leg published as any session and a ride's event byte for
    byte what it was; and the screens' words and layout (4.1, 4.2, 4.4), the
    route's fields and the sentence `LEFT_OUT` (16).
  - **The pieces**, one commit each: the model and the validator
    (`app/athlete/bricks.py`, `PlannedSession.brick`, `S-BRICK`; `36060bf`); the
    brick days as a preference (migration 0021, `check`'s three refusals,
    `PUT /preferences`, the Bricks part of Settings; `f34e7e7`); the week builder
    placing bricks (`app/planner/bricks.py`, `fill.py`, `schedule.py`, `week.py`;
    `71ccf6e`); bricks stored and answered (migration 0022, the plan's copy, `brick`
    on a planned session, `left_out` on a generated week; `1b801ad`); the third
    reference athlete (`tests/planner/reference.py`, `reference_brick_weeks.json`;
    `ec09140`); the screens and the mock's plan scene `brick` (`41dbf29`); and this
    record, in the spec and `CLAUDE.md`.
  - **How it was checked:** every piece's diff read, and its lint, format, types
    and the tests of its areas run again, by the orchestrating session; for the
    builder, 3,000 drawn weeks (1,500 of `week_inputs`, 1,500 of
    `sports_week_inputs`) answered by `build_week` and by `ceiling.heaviest`
    identically before and after, compared line by line with `main` at `a247397`;
    the screens looked at in the mock at desktop and phone width; and the whole
    backend suite run once on the step's final code.
  - **The third reference athlete's weeks, reviewed.** On 2026-12-07 the athlete
    reviewed the made-up triathlete with a brick's three weeks, as `--show` prints
    them, and accepted them ("Accept the weeks"; 11.3, R9). Put to the athlete with
    the weeks, and not objected to: the brick's 30-minute run comes out of the
    week's other easy running, so the week's load, time and split by sport are
    those of the triathlete without the brick; the Saturday ride is `fill`, not
    `long`, in 11 of her 12 weeks, by the existing rule that a week's only easy
    ride is not called its long one; and the event's week holds the brick on the
    Saturday, the day before the event. Nothing forbids a brick on the day before
    an A event: that is open (R54), not a decision.
  - **What it changed** with no brick asked: nothing. Every week is byte for byte
    what it was, the cyclist's and the triathlete's reference weeks of 11.3 come
    out of `--write` unchanged, a bike plan's copy of its inputs is byte for byte
    as before, and a ride's event and the publisher are unchanged. Two columns, two
    checks of the table, no row changed (6). No primitive, no methodology file and
    no new route; the preferences', the plan's and the Calendar's routes answer
    new fields (16).
  - **What is left:** the athlete's walk of the brick row of the test matrix, with
    the run and swim rows (14.5, R53); no transition time is planned; there is no
    brick template of a methodology's own, which Long distance (step 20, 9.6) may
    want; a leg that is not the main one lasts its easy template's least, a default
    the athlete has not reviewed as a number of the file (R9, R54); and a brick on
    the day before an A event is allowed, open (R54). It closed R50.
- Commands on the server (step 11; 4.1, 4.2, 6, 10.2, 11.2, 12, 14.2, 16, 18,
  Appendix A), on 2026-12-07. The ten commands that edit a generated week, their
  preview and its token, their apply and the history row it stores, and what an
  edit does to a published session; no screen (12.1, "Commands as built"; 16).
  Planned and checked on Fable, written by subagents on Opus at medium effort.
  Migration 0023 (`0023_plan_change`): `planned_session` gains `origin`, `locked`
  and `status`, and the table `plan_change` (6).
  - **Decided by the athlete** with the step's plan, approved as written on
    2026-12-07 ("Approve as written"), with seven decisions: a command changes the
    stored sessions of the newest plan of its week in place, a session keeping its
    id, and a `plan_change` row keeps every touched session before and after,
    which reverses "a stored plan is never changed" for edits only; editable are
    the sessions of the newest plan of a generated week on days from today on, a
    move or a swap staying in its own week; a broken rule warns and never blocks,
    and only what cannot be at all is refused, with a fixed sentence; a skipped
    session is kept and marked, left out of the week's sums and of what next
    week's Generate reads, a deleted one shown nowhere with its row kept, and the
    event of either removed at the next publish; a change by hand makes a session
    `manual` and locks it, and until step 14 Generate again refuses a week that
    holds a locked session; an edit sends nothing to Intervals.icu, the publish
    status counting it at once and the next publish carrying it out; and a session
    added or replaced is made with the thresholds the week was made with.
  - **Rulings approved with the plan:** one change is a list of commands applied
    in order and recorded as one `plan_change` row; the ten commands, a resize for
    easy sessions only and a change of level setting that session's level alone;
    a change judged against what is stored now and against the methodology file
    the plan was made with, every command refused when that file is gone or has
    another hash; an apply carrying the preview's token and refused when it no
    longer holds, the same apply twice storing one change; and an edited week
    saying no brick left out (12.1, 10.2).
  - **Rulings made while building**; they remain rulings, not the athlete's
    decisions. Of the stored form and the reads (6, 10.2, 16): a session stands when
    it is planned and is listed unless it is deleted, each asked in one place on the
    model; `plan_change` has a `created_at` like the other tables; a week is edited
    when any of its sessions, deleted ones included, is `manual` or not planned, a
    session only locked not making it edited; the Calendar's count of planned
    sessions is of those that stand; a skipped leg still counts as a leg of its
    day's brick and a deleted one does not, and a day whose legs no longer make a
    brick answers no brick; `HOLDS_LOCKED` comes after the refusal of a begun week
    and before that of a planned one, and a locked session that is deleted does not
    refuse while one that is skipped does. Of the commands (12.1): the sentence of
    `changes_nothing`, and an empty list refused by it; a skipped session takes only
    `DeleteSession`; a swap exchanges day, start and place in a brick; a replace by
    an easy template keeps the length and stays the long session only for the same
    sport; a replace by a key template takes its first level when none is asked; a
    resize and a change of level keep the title, use the plan's snapshot and refuse
    `no_threshold` when it cannot make the session's own template; the order of each
    command's checks; a length is whole minutes from one minute to 24 hours; a
    session added cannot be named by a later command of the same list; skipping,
    deleting, locking and unlocking change only their own field and make no session
    manual. Of the preview and the token (12.1): form is fitness minus fatigue of
    the same day; the whole planned load goes into both averages; the projection
    steps planned load over all seven days from the day before the week, whatever
    was done (R59); a violation is new by invariant, case and where, never by what
    it measured; what the token's text holds, field by field, the violations in the
    validator's order. Of the store and the routes (12.1, 16): a side lists every
    sport the plan plans, zeros included; the store's refusals are 409 and the
    commands' 422; in an apply `NOT_GENERATED` is checked before the repeat and
    `FILE_CHANGED` after it, so a repeated apply is answered even if the file
    changed since; a repeat is known by the newest change's token and commands; a
    row is written only when its session differs from what was read; an added row's
    id is made by the application when it is written; the request models refuse an
    unknown field; a violation's start goes out as `HH:MM`; the preview's intensity
    always has its target; the token moves with the fitness when the fitness makes
    or removes a violation; the single days of the week's past days are read for its
    windows (`overrides_between`); and there is no gate on what Generate still
    misses. Of the publisher (14.2): a session that does not stand is never sent and
    its event, when it has one, is removed by the next publish whatever its day.
  - **Names made public** in `app/planner/store.py`, for the editing store to read
    as Generate reads: `week_before` (was `_before`), `fitness_before` (was
    `_fitness_before`), `event_and_closed` (was `_event_and_closed`) and
    `generated_week` (was `_generated_week`); added there `row_values`,
    `fatigue_before` and `fatigue_by_sport`, in `app/planner/reads.py`
    `fatigue_of` and `fatigue_carried`, and in `app/api/plan.py` `planned_week`
    (was `_planned_week`). Generate's answers are unchanged.
  - **The pieces**, one commit each: the columns, `plan_change`, `stands` and
    `listed`, `HOLDS_LOCKED` and the reads of the sessions that stand (migration
    0023; `b062be5`); the ten commands as pure functions (`app/editing/commands.py`;
    `46399f3`); the preview and the token as pure functions
    (`app/editing/preview.py`; `d954545`); the plan's sports in a side and
    `overrides_between` (`b1c963f`); the store and the stored shapes
    (`app/editing/store.py`, `app/editing/stored.py`; `54366f1`); the two routes,
    their examples and types (`app/api/commands.py`; `cbd6c6f`); the publisher
    removing the events of sessions that do not stand (`app/publishing/decide.py`,
    `publish.py`; `450a5f9`); and this record, in the spec and `CLAUDE.md`.
  - **How it was checked:** every piece's diff read by the orchestrating
    session; for the pieces of the columns, the commands, the preview, the store
    and the routes, their lint, format, types and the tests of their areas run
    again by the orchestrating session, and the publisher's piece read and its
    tests run with the whole suite; redone by hand from the definitions, the
    planned loads of the commands' made-up sessions, the fitness, fatigue and
    form of the Sunday in the preview's made-up week, and the fitness and
    fatigue of the day before the week in the store's; the check of the pinned
    token's text found the made-up steps of the preview's tests resolved
    wrongly, which `b1c963f` put right, with tests that pin the resolved targets
    and the week's exact violations; for this record's commit (`dea7d93`), the
    four Python files it touched compared with `450a5f9` by their syntax trees
    with the docstrings left out, and equal, and the change to
    `src/api/types.ts` comments alone; the whole backend suite run once on the
    step's final code (`450a5f9`), 4,838 passed; on the head, the backend's
    lint, format check and type check, and the frontend's lint, format check,
    type check, tests (716 passed) and build; no screen changed, so nothing
    looked at in the mock.
  - **What it changed** for a week never edited: three new fields on a session in
    the answers of the plan's routes and the Calendar (16), and nothing else.
    Generate's answers, the reference weeks of 11.3, a ride's event and the stored
    copy of the inputs are as before; every session stored before reads as
    `engine`, not locked and planned.
  - **What is left:** Planning's week editor, the impact panel, the warnings and
    the Calendar's mark (step 12); the history, undo and revert, and the property
    of 11.2 that a command undone restores the plan (step 13, built since: "History,
    undo and revert", below); `RegenerateWeek`, which would end Generate's
    refusal of a week with a locked session, and `ApplyThreshold` (step 14). A
    level set by hand does not carry to the next week (R33). Of the screen lines
    under "Done when", the step meets none yet: each needs step 12 or 13. Open:
    R57, R58, R59, R60 and R61.
- The week brief (after step 11, with no number of its own, lane B's next in place
  of step 12 by the athlete's decision of 2026-12-08, step 12 following it; 2,
  3.4, 4.2, 4.4, 6, 9.4, 10.1, 10.2, 11.2, 11.3, 12.1, 12.3, 16, 18, Appendix A),
  on 2026-12-08. A brief per week, an input to Generate stored with the plan with
  who filled it and why: the week's load inside the engine's range, the split
  between the sports, the bricks, the sports by day, the key sessions and their
  levels and the long sessions' lengths, each optional and checked against the
  week's limits before anything is built; `GET /plan/brief` says what a brief may
  hold and what the methodology fills; Planning's Generate block holds the brief's
  form, and a generated week says what its brief set (10.2, "The week brief as
  built"; 4.2; 16). Planned and checked on Fable, written by subagents on Opus at
  medium effort. Migration 0024 (`0024_plan_week_set_by_brief`): `plan_week.set_by`
  takes `brief` (6). D1 is reworded so it stays true (2).
  - **Decided by the athlete** on 2026-12-08: that a week has a brief; that it may
    decide the week's load inside the engine's range, the split between the
    sports, a brick or not and which kind, which sport on which day, which key
    sessions and their level, and how long the long sessions are; that the engine
    keeps every watt, pace and heart-rate target, each session's steps and every
    rule check; that the methodology fills what a brief leaves out; and that the
    athlete changes it on Planning and an AI coach fills it in a later step. With
    the step's plan, approved as written that day ("Approve as written"), four
    picks: in a recovery or taper week the most load a brief may ask is the
    methodology's own figure, in a build week the lowest of the ramp and the
    ceiling; a load set in a brief carries the progression on, the reference load
    looking back no further than the last build week whose load was set in a
    brief; with no brief a week holds its bricks every second week, and none in a
    week with no generated week before it; and a key session's level, when the
    brief does not set it, is the level that template was last planned at (a
    session that stands), else its first.
  - **Rulings approved with the plan:** the split in whole percents on steps of 5,
    each planned sport at least 10; the brief stored in the plan's copy only when
    something is set, with who filled it and why, which are not compared; the
    bricks a week was asked to hold stored, so "left out" means asked and not
    held; `set_by` `brief` and migration 0024; the sports by day narrowing the
    windows Generate builds with, an edit by hand judged against the real
    windows; no sport left out entirely; no dry run, Generate again replacing the
    week until it begins; `GET /plan/brief` answering the limits and what the
    methodology fills, writing nothing; no fourth reference athlete; the brick
    athlete's fixture changed on purpose; only a build week set in a brief
    stopping the reference load's look-back; a week's only easy session of a
    sport not called its long one, even at the length asked; the form starting
    the split from `on_the_steps`; and the ceilings worked out as before, every
    brick day held and no brief.
  - **Rulings of the week brief step**, made while building; they remain rulings,
    not the athlete's decisions. Of the brief (10.2): the limits refuse sports
    out of order and planned days outside 0 to 7, and the brief's constructors a
    wrong container; `narrowed` keeps, as it is, a window that allowed no planned
    sport; `brick_not_on_a_brick_day` matches the weekday alone, so another kind
    than the preferences' may be asked on a brick day and the rules after it
    judge the kind; `no_long_session` counts every easy template of the sport in
    the phase, with no filter by thresholds. Of the outline: `first_week` refuses
    nothing, and a first week of no planned days aims at 0.0 whatever is asked,
    still set by `brief`. Of the builder: the constructor of `WeekInputs` refuses
    what no checked brief can ask, more than the check names (a share of 0, a key
    session of a sport not planned, a level its template lacks, a long session
    off a step); `long_session_does_not_fit` ends with a full stop like the other
    sentences of `week.SENTENCES`, which the API drops; too many or too few key
    sessions asked are left to `W-KEYS` and `no_week_passes`. Of the plan and its
    copy: `MadePlan.bricks_asked` and the reading's bricks keep only bricks whose
    kind's sports are all planned, as `bricks_planned` does; the limits read the
    merged phase of the outline's first week and `first_week(...).most`;
    `planned_shares` is cached and read-only, changing no comparison. Of the
    levels: a template whose latest level is 0 or none is left out, only key
    sessions are read, in two queries. Of the routes (16): the order of the
    shape's refusals, judged before the athlete is read, a share of the split
    taken as typed and refused when not finite or not whole; a brief with no
    field set is none and its reason dropped; duplicates reach the constructors;
    when the week with no brief is refused, `keys.methodology` is empty and each
    long session's `methodology` null, and a brick day's still answers; a key
    session of a stored brief named from the plan's own file when installed with
    the same hash, else by its id; `asked_reading` shared by Generate and
    `GET /plan/brief`; `long_planned` and its rule. Of the screens (4.2, 4.4):
    the part closed at first and asking nothing, "Fill in this week’s brief" and
    "Close the brief", which drops what was set, and kept for the Monday the
    server named; Generate held only while the Load field or a Split field of a
    group that is on is empty; the load field starting from the server's figure
    as it is; the form starting from the planned week's brief only for the newest
    plan's own week, with what it cannot hold now left to the methodology; how
    each field is sent; the figure "Set by" and the list "Set by you in this
    week’s brief"; the words on Settings; and the mock's scenes `brief` and
    `brief-refused`. Of the tests (11.2): `set_by` drawn from the three of
    before, so every week is drawn as it was; a long session's first choice of
    length in the strategy; a load under 1 drawn as 0.
  - **Names made public or renamed:** `level_of` in `app/planner/week.py` (was
    `_level`); `planned_week` in `app/api/plan.py` takes the installed
    methodologies as its second argument, so the answer of `POST /commands/apply`
    names a brief's key sessions too; and `asked_reading` added in
    `app/planner/store.py`, with `levels_last_planned` and `BriefRefused`.
    Generate's answers with no brief are unchanged.
  - **The pieces**, one commit each: the brief as a pure module
    (`app/planner/brief.py`; `63d8fa4`); the outline's first target and
    `first_week`, the reference load's look-back and migration 0024 (`outline.py`,
    `reads.py`, `store.py`; `9e696eb`); the week builder taking the brief
    (`week.py`, `fill.py`; `3ff3e51`); the plan made from a brief, its stored copy,
    Generate taking one and the brick athlete's fixture made anew (`plan.py`,
    `stored.py`, `store.py`, `reference_brick_weeks.json`; `e843a89`); the levels
    last planned and the brief's routes (`store.py`, `app/api/plan.py`; `5dcf369`);
    the long session the methodology fills read by `long_planned` (`8dc6f19`); the
    screens and the mock's scenes (`58e1e03`); a share of the split that is not
    whole answered with a fixed sentence (`bbbade4`); and this record, in the spec
    and `CLAUDE.md` (`fae1256`).
  - **How it was checked:** by the checker, each piece at its hand-back: the diff
    read whole, and its checks run again with their exit status read, the
    backend's lint, format check and type check and the tests of the areas it
    touched (79 passed for the pure brief; 716 for the outline, the look-back and
    the migration; 1,713 for the builder, over the planner, the validators and
    the editing; 1,955 for the plan, the copy and the store; 1,306 for the levels
    and the routes, with the frontend's type check and its 743 tests; 286 for
    `long_planned`); the outline's hand-worked targets worked out again by hand;
    the builder's proof run again by the checker, against `main` at `636223d`
    checked out in a worktree of its own: 1,000 drawn weeks each of
    `week_inputs`, `sports_week_inputs` and `bricks_week_inputs`, with no brief,
    built on both sides and equal byte for byte, after the builder's piece, after
    the plan's piece and on the final code; three faults found by the checker and
    put right in the step: a first week of no planned days with a load asked
    passed the outline's check and was then refused by the week's constructor
    (put right in `e843a89`, with a test), `GET /plan/brief` answered no long
    session for a sport whose one easy session is its long one (`8dc6f19`), and a
    share of the split typed with a fraction was answered with the framework's
    list, which the screen does not show (`bbbade4`, found when the form was
    looked at); every fixed sentence this spec quotes for the brief compared with
    the code's by a script, and equal: the 22 cases of `brief.SENTENCES`, the
    three sentences of the brief's shape and `long_session_does_not_fit`; the
    whole backend suite run once on the step's final code (`bbbade4`), 5,182
    passed, with the backend's lint, format check and type check on it; the
    frontend's lint, format check, type check, tests (785 passed) and build on
    `58e1e03`, the last commit that changed it; the screens looked at in the mock
    by the checker at 1280 and at 375 wide: the form with every group off and
    with every group on (`?plan=brick`), a week made with a brief and the form
    starting from that brief (`?plan=brief`), a brief refused with the server's
    sentence (`?plan=brief-refused`), the form of a plan of the bike alone whose
    week with no brief is refused (`?plan=refused`), and the brick days' words on
    Settings; at 375 nothing but the Outline's table, which scrolls in its frame
    as before, passes the width. Not checked by the checker: `?plan=ready` and
    `?plan=triathlon` with their groups on, which the piece's writer looked at
    and the tests of `PlanningBrief.test.tsx` hold. The documents' piece ran no
    test: it changed no code.
  - **What it changed** for a week with no brief and no brick day: nothing. Every
    week is byte for byte what it was (3,000 drawn weeks of `build_week` and
    `ceiling.heaviest`, with no brief and with an empty one, compared with `main`
    at `636223d`; a property holding every plan with no brief and no brick day
    against an oracle of `make_plan` as it was), the cyclist's and the
    triathlete's reference weeks come out of `--write` unchanged, and a copy of
    the inputs with no level set above the first is byte for byte as before. A
    generated week answers two new fields, `set_by` and `brief`, and there is one
    new route, `GET /plan/brief` (16). No primitive, no methodology file and no
    invariant changed (11.1). For an
    athlete with a brick day: the cadence, a brick every second week and none in
    the first, so the brick athlete's reference weeks were made anew (11.3); and a
    plan stored before the step compares different once on the next Generate of
    its week (R64). An athlete who set a level by hand sees it carried to the next
    week (R33).
  - **What is left:** the coach filling the brief, another step and another lane;
    the week editor, step 12, designed on top of the brief; `RegenerateWeek`,
    step 14, which would let a week with a locked session be made again from a
    changed brief (R57, R63); the athlete's review of the brick athlete's weeks
    made anew (11.3). Open: R62, R63, R64 and R65.
- The coach's engine (step C1 of the coach; 1.4, 2, 4.2, 4.4, 5.2, 5.3, 5.4, 5.6, 6,
  7.2, 15, 16, 18, Appendix A), on 2026-12-08. The provider-neutral contract, the
  Claude adapter, the loop and its bounds, the seven tools that read, the prompt,
  the conversations stored, and the coach's routes with a turn streamed; on the
  server alone, with no screen (15, 16). Migration 0025 (`0025_conversation`): the
  tables `conversation` and `conversation_message` (6). One new dependency,
  `anthropic` (5.2). The coach reads and explains and changes nothing; it picks,
  sets or proposes no number.
  - **Decided by the athlete** on 2026-12-08, with the design of the coach's first
    two steps, approved that day with eleven decisions: the dependency `anthropic`;
    Claude Opus 5.5 (`claude-opus-5-5`) at medium effort by default, both settings;
    what the coach may read is what its seven tools return, and sleep, HRV and
    resting heart rate are not among them yet; conversations are stored until the
    athlete deletes them, and the coach has no memory across conversations; a
    number in a reply that the tools did not give is shown with a warning, not
    hidden and not regenerated; one turn is bounded to 8 tool rounds and 90
    seconds, both settings; Anthropic's refusal fallback is on by default, a
    setting; replies are plain text, with no new frontend library; two pull
    requests, C1 and then C2; one real call to the provider at the end of C1, on the
    athlete's yes for that run; and a daily ceiling of 50 turns, a setting. Earlier
    the same day: the zero budget of 1.4 was meant for the infrastructure, and the
    model's API, paid from the athlete's own credits, is allowed; the coach works on
    demand only, nothing calling a model unless the athlete sends a message; the
    provider is Claude's API first, behind a provider-neutral contract and a loop of
    our own (D10); and the order of the work (above).
  - **Rulings of the checker,** made while the design was checked and while C1's
    pieces were checked; they remain rulings of step C1, not the athlete's
    decisions: the same `client_id` continues an unfinished turn and replays a
    finished one, and a new message closes an unfinished turn first; a closed
    connection is Stop, and the text shown so far is kept; one turn at a time in a
    conversation, by a lock in the process, which rests on the service being one
    process (5.4), the message's number as backstop; the host's request limit stays
    a **Verify**, and the stream sends a keep-alive; the number check counts as
    supported everything the model was shown in the conversation, the instructions
    and what the athlete wrote, not only the turn's results; a turn the model
    refused is left out of what is sent later; requests are append-only and ask the
    API to drop a thinking block whose history changed rather than fail; the ceiling
    of one call's output is `COACH_MAX_OUTPUT_TOKENS`, 16000 by default, and the
    tool rounds `COACH_TOOL_ROUNDS`; the cache's five minutes are left as they are;
    `get_activity` leaves out the resting heart rate a heart-rate load used; a load
    history goes out at full precision, at most 180 days a call.
  - **Rulings made while building:** a conversation starts with an empty title,
    which its first message sets once, at most 60 characters cut on a word boundary
    (6); a conversation never written in is not listed; `POST /coach/conversations`
    answers 200; a message's text is 1 to 4,000 characters once trimmed, and its
    `client_id` a UUID; an answer that reached its length limit keeps its text and
    not its calls; a provider's failure leaves the turn unfinished, its text not
    stored; the time bound is of the request, the rounds of the turn as stored; the
    day's ceiling counts the messages of deleted conversations too, and a turn sent
    again is not counted again; the stream's `stopped` can be `closed`, for a turn a
    new message closed, sent again, and an exception of ours is the error
    `interrupted`; any stop reason of Anthropic's but the five the loop can go on
    from is a provider error; no read of an answer waits longer than the turn's
    seconds; every coach number is held to a range at start (5.6); the week's target
    load and phase are `get_plan`'s and not `get_week`'s, `get_methodology` gives no
    template's levels or targets, and `get_athlete_state` also gives the event in
    force (15.3); the three numbers of the prompt, 100, 42 and 7, pinned by a test
    (15.4); and the check command sends the seven tools' definitions beside its
    made-up tool, and makes a second call when the model asks for a tool (15.5).
  - **Names made public** in `app/api/`, for the tools to read what the screens
    read: `read_profile` and `read_thresholds` (`athlete.py`), `read_load` with
    `PeriodBackwards` (`stats.py`), `read_calendar` with `PeriodRefused`
    (`calendar.py`), `read_plan` and `read_planned_session` with `NoSuchSession`
    (`plan.py`), `read_activity` (`activities.py`), `read_methodologies` and
    `read_methodology` (`methodologies.py`), and `read_goals` (`goals.py`). The
    routes call them, and no answer changed. Since main was merged in,
    `read_generated_week` (`plan.py`) too: the newest plan's generated week as
    `GET /plan/weeks` answers it, for the brief `get_plan` gives; no route calls it.
  - **The pieces,** in order: the dependency and a test of the library as installed
    (`cffc3cb`, `8e8389a`); the contract (`a6c0a6d`, with `Alive` in `8893c65`); the
    stand-in provider (`f847fbd`); the tables, migration 0025 (built as 0024,
    `55bf0b5`); the stored parts and the store (`c400532`, `2cb6096`, `ef215c1`); a
    tool and the registry (`e63f1a2`); what a provider is shown (`afeffc7`); the
    number check (`4364f31`); the loop (`b8579cf`, `21b7eaf`); the public reads
    (`6ea2b9e`, `b380b63`, `de3d6bc`, `fe46029`, `1bce008`, `7f6b184`, `7d411e6`,
    `7dc7229`); the seven
    tools (`494daaa`, `43cd048`, `46bc205`, `5e0473b`, `c522399`, `c14b48e`,
    `ecdb146`, `7f4503b`, `c5ded31`); the settings (`ec4a636`); the Claude adapter
    (`91135de`, `27178ae`, `8d7028d`, `5929bbb`, `669b13d`); the prompt (`7bc8555`,
    `8e745b9`); the routes and the stream (`e0e799e`, `bbc1ec9`, `fdccfbd`); the
    examples and the frontend's types (`d7f64de`); the check command (`39ba020`);
    and this record, in the spec, `CLAUDE.md`, the README and `.env.example`.
  - **How it was checked,** as far as this record knows it: each piece's diff read
    by the checker; the whole backend suite run once with the dependency added,
    4,845 passed; the prompt checked claim by claim against the code by the checker;
    for the routes, 1,432 chat and API tests and the frontend's lint, format check
    and type check run again by the checker; on the finished step, before its last
    wording fixes, the whole backend suite run once more by the checker, 5,449
    passed, and the frontend's whole suite, 743 passed. Tests reach no model: every
    one runs on the stand-in provider, or on the library over a stand-in transport.
    The one real call was run on 2026-12-08, with exit status 0 (15.5). After
    `main` was merged in, the checker ran the whole backend suite again, 5,795
    passed, and the frontend's whole suite, 785 passed, before the last round of
    wording fixes.
  - **What it changed** for the rest of the application: no answer of a route that
    existed before; the frontend gained the coach's types and examples and no
    screen.
  - **Main merged in.** The week brief (PR 51) merged into `main` first, on
    2026-12-08, and `main` was merged into this step by a merge commit
    (`d988021`), each side's tests of a migration 0024 and each side's parts of the
    spec kept, the brief's first. The brief's migration 0024 is live and stays; the
    coach's is renumbered 0025, revising 0024 (`4111245`). `get_plan` gives the
    brief its generated week was made with, as Planning shows it under the week,
    and what is sent for `get_plan` says so (`e6f49fe`, 15.3). The prompt says that
    Generate also takes the week's brief, what a brief may set, that the coach
    cannot fill one, and corrects what the brief made wrong: what set a target, the
    levels, a brick day, a brief's reason as data (`b62d4eb`, 15.4); for it the
    prompt's ceiling is 2,250 words, a ruling of this merge.
  - **What is left:** step C2: the coach notes for Polarized, the sources of the
    file given ids, the panel, the Coach section, the coach's routes added to the
    test of the routes a screen reads, and the first real turns on the deployed
    service, which settle the Verify of 7.2 and 15.5 (R69, R70); the one real call
    is recorded in 15.5. Step C2 was built the same day, and its record below says
    what it left. Step C3, the coach proposing a week's brief (15.1). D1
    is not reworded by this step (the week brief's step reworded it on `main`).
    D2 gained one clause, that a number in a reply that nothing the model was
    shown supports is shown with a warning (15.2, 15.4); what the LLM may do is as
    before. Open: R66 to R74.
- Pyramidal (step 18; 8.1, 9.1, 9.2, 9.3, 9.6, 11.3, 18), on 2026-12-08. A second
  methodology file ships, `backend/app/methodology/files/pyramidal.yaml`, for the
  bike, the run and the swim: most time low, a clear share moderate, the least
  high, from a threshold template and a high template for each sport (9.6,
  "Pyramidal as built"). Built in lane C, a worktree of its own. Planned and checked
  on Opus 5.5 (the checker), written by subagents on Opus at medium effort.
  - **Decided by the athlete** with the step's plan, approved as written on
    2026-12-08 ("Approve as written"), nine picks: threshold templates plus one high
    template for each sport, the high share's minimum 0; the bike, the run and the
    swim; the Polarized file's phases (a base, a build of 7 weeks, no peak, a taper
    of 2 weeks), pyramidal in every phase; the numbers that do not depend on the
    distribution reused from the Polarized file, accepted with it; a band that makes
    the builder refuse ordinary weeks widened, with a comment saying so; template
    ids of the file's own; the id `pyramidal` and the name "Pyramidal"; the made-up
    cyclist and triathlete on Pyramidal as its reference athletes; and
    `reference.py` naming the file an athlete is planned with.
  - **The numbers accepted** the same day ("Accept as proposed"), with four more
    picks: two key templates a sport, in the order bike [threshold, high], run
    [high, threshold], swim [threshold, high]; targets of 85/10/5; the swim's rest
    at the wall as 15 seconds of easy swimming by time; and the bands, low 70% to
    97%, moderate 0% to 20%, high 0% to 10%. The base aims at 88/9/3 and the taper
    at 83/11/6. Why two templates in that order, and how far each source was read,
    is in 9.6 (R75, R76).
  - **The reference weeks reviewed:** the same day the athlete looked at the two
    plans on Pyramidal, as `--show` prints them, and accepted them ("Accept the
    weeks"; 11.3).
  - **The pieces**, one commit each: the file and its tests, pinned by its SHA-256
    (`95fe548`); the workout text of every Pyramidal template worked out by hand,
    the week builder on Pyramidal over drawn weeks of `week_inputs` and
    `sports_week_inputs` answering a passing week or a refusal, and the made-up
    triathlete's plan on Pyramidal passing every invariant (`cbbc89c`); `main`
    merged in, the week brief (`9b75421`); the reference weeks on Pyramidal,
    `Athlete.file` and two new fixtures, the three of the Polarized file unchanged
    (`fd1a714`); the triathlete's plan of `test_pyramidal_weeks.py` read from
    `reference.plan` (`2a33db5`); this record, in the spec, the methodologies'
    README and `CLAUDE.md` (`691eee5`); and its "How it was checked", this
    sub-bullet.
  - **How it was checked:** by the checker, each piece at its hand-back: the diff
    read, and its checks run again. After the file and its tests, and after the
    merge of `main` with the week brief (`9b75421`), the three Pyramidal test files
    run again, 72 passed; after the reference weeks, `tests/planner`,
    `tests/methodology` and `tests/publishing` without the database, 2,048 passed,
    and `git diff` against `main` showed the three fixtures of the Polarized file
    unchanged. Redone by hand: every number of `pyramidal.yaml` read against the
    numbers the athlete accepted, line by line; the Polarized file's bytes
    unchanged (its SHA-256 `fd158f3e…`, the pinned one); the workout text's paces,
    for example the tempo intervals' work at a threshold pace of 270 s/km,
    270 / 0.94 = 287.2 s, 4:47/km, and 270 / 0.88 = 306.8 s, 5:07/km, and the CSS
    hundreds at CSS + 8 to + 14 s from 100 s, 1:48 and 1:54; the reference plans'
    targets, 95% to 100% of 250 W being 238 to 250 W, and 1:41 to 1:44 per 100 m
    from a CSS of 105 s at − 4 to − 1 s; and two weeks' shares: the cyclist's week
    of 4 January 2027, 30 minutes of threshold work and 16 of VO2max work in 438
    minutes, 6.8% and 3.7%, and the triathlete's week of 11 January, 8 × 100 m at
    the middle of CSS to CSS + 3 s, 106.5 s per 100 m, 14.2 minutes in 495.9,
    2.9%. The sources the file says were read in full were read by the checker
    from their own pages or Europe PMC's full text on 2026-12-08, for the numbers
    they back: Filipas 2022's table of weekly minutes by zone and its weekly plan,
    Stöggl and Sperlich 2014's threshold arm, Talsnes 2024's methods, Friel's run
    zones, Coggan's levels, Mosley 2015's four sets and Oliveira 2024's
    conclusions. The draft's behaviour in the builder was measured in a scratch
    script outside the repository, nothing of it committed: the reference plans
    and 6,000 drawn weeks against the Polarized file (9.6). The whole backend
    suite run once on the head before the documents (`2a33db5`), with the
    database of this lane, 5,243 passed; the backend's lint, format check and type
    check clean on the head after the documents (`691eee5`), which changed two
    test docstrings and no code. No test run was piped into anything that hides
    its exit status. No frontend file changed, so no frontend check was run, and
    no screen changed, so none was looked at.
  - **What it changed:** for an athlete on the Polarized file, nothing: its bytes
    and its hash are unchanged, so nothing published is sent again, and the three
    reference fixtures of the Polarized file come out of `--write` byte for byte as
    before. Settings lists Polarized 80/20 then Pyramidal, and an athlete who
    chooses Pyramidal has Generate plan from it like any methodology. No schema,
    primitive, invariant, migration, route or screen changed.
  - **What is left:** the coach's notes for Pyramidal. They are not owed in step C2
    of the coach: lane C writes them after it, in C2's format, with the athlete's
    review (decided by the athlete on 2026-12-08; 9.6). Open: R75 and R76.
- Planning's week editor (step 12; 4.1, 4.2, 10.2, 12, 16, 18), on 2026-12-08.
  Planning shows this week and next week and edits them: a "Change" for each
  session with its actions and their forms, "Add a session", "Remove this week",
  and the impact panel of every change before it is applied; the marks of a
  planned session in words on Planning, the Calendar and its page; a week's
  warnings; the server's reading for the editor, `GET /commands/options`; and
  Generate again of an edited week made anew even from the same inputs (4.2, "The
  week editor as built"; 12.3, "The editor's reading as built"; 16). Planned on
  2026-12-08 and orchestrated on Fable by the athlete's choice ("Stay on Fable"),
  written by subagents on Opus at medium effort, one writer at a time, each
  piece's diff read and its checks run again by the orchestrating session before
  the next. Branch `stage-3/week-editor`, cut from `main` at `9dbce57`, after the
  week brief (PR 51) and the coach's step C1 (PR 52). No migration, no new
  dependency, and nothing sent to Intervals.icu.
  - **Decided by the athlete** with the step's plan, approved as written on
    2026-12-08 ("Approve as written"), with five picks: Planning shows and edits
    this week and next week, each when it was generated; "Remove this week"
    removes every session from today on, as one change, previewed and confirmed
    like any other, sessions of days that have passed staying and the question
    saying so; Generate again of a week that was edited makes it anew even from the
    same inputs, after the same question, a week not edited still answering the
    stored plan and a week that has begun staying refused; a skip or a delete
    still does not lock, and the question before a week is replaced says when the
    week holds changes made by hand and that replacing drops them; and the editor
    previews and applies one action at a time, "Remove this week" being one change
    of many deletes.
  - **Rulings approved with the plan:** a reading for the editor,
    `GET /commands/options`, which writes nothing, with the days open or passed and
    their windows as stored now, each listed session's commands, and the templates
    with their levels and lengths, the screen offering only what it lists and
    deciding nothing by a date, a status or a key flag; warnings are the stored
    ones, a week answering `edited` and `warnings` and a session `warned`, matched
    by the server and not judged again at each read; the impact panel showing the
    preview's two sides as the server answers them, a broken rule warning and never
    blocking; no drag and drop, but buttons and small forms in place; marks in
    words, not by colour alone, "Changed by hand", "Locked", "Skipped" and "Breaks
    a rule"; after an apply the week showing the server's answer and the plan,
    every generated week, the Calendar, every planned session, what a brief may
    hold and the publish status asked again; the Publish block's sentence naming
    skipped and deleted sessions; `next.edited` on `GET /plan`; the mock answering
    the options, a preview and an apply with invented figures; the lengths offered
    on the builder's step and none typed; and the sessions a change touches marked
    by the server (`changed`).
  - **Rulings of step 12 of stage 3**, made while building; they remain rulings,
    not the athlete's decisions: a session of a preview's side is warned by that
    side's own violations, so the week after the change is marked as it will be
    stored; the place of the weeks, while none is there or they cannot be read, is
    headed "This week and next"; a move's form starts at the session's own start;
    the month's card says "By hand" for "Changed by hand", which overflowed its
    narrowest cell; `warnings_of` stands in `app/planner/store.py`, which the
    editing store imports, and reads a period's warnings in one query; and
    `EditViolation` moved to `app/api/planned.py`, which the plan's, the
    Calendar's and the commands' routes all read.
  - **The pieces**, one commit each: the editor's reading on the server and the
    marks (`app/editing/options.py`, `app/api/commands.py`, `planned.py`,
    `plan.py`, `calendar.py`, `store.py`; `ef1c594`); Generate again of an edited
    week (`store.py`; `54f10cd`); both weeks, the marks and the warnings on the
    screens (`2b222d8`); the editor and the impact panel, with `changed` on a
    preview's sessions (`c8f99a3`); "Remove this week" (`4ac36aa`); the sentence
    of why a button waits, hidden from a reader while nothing waits (`f90a31c`);
    and this record, in the spec and `CLAUDE.md`.
  - **Found on the way:** Generate answered a stored plan from the same inputs
    edited or not, so a week whose every session was removed came back empty from
    Generate again; the athlete's third pick settles it, and `54f10cd` built it.
    Two of the coach's tests copied `next` of `GET /plan` whole and failed when it
    gained `edited`: by lane A's agreement the test helper `as_the_tool`
    (`tests/chat/tools/test_plan.py`) names the three fields the tool gives, and
    the tool and what is sent to the provider are unchanged (15.3). The made-up
    week of the route tests breaks `W-RAMP` before any edit, so a week's warnings
    can hold a rule no edit broke, which is also true of a real week whose training
    done moved since (R80). A piece's brief said a violation's sentence has no full
    stop: it has one, as the server sends it, and the screens add none. The
    month's card says "By hand" because "Changed by hand" overflowed its narrowest
    cell. The mock did not count a deleted or skipped published session as an
    event to remove, put right in `4ac36aa`. On a Monday whose week is already
    generated, `next` names the following week and a Generate naming this Monday
    is refused as begun, so "This week has begun, so it cannot be generated again.
    Add sessions by hand." is true of every generated week that `next` does not
    name (4.2). On the last look at the mock the sentence "One change at a time:
    apply or cancel the change previewed first." stood, unseen, in the reading
    order under every week, so a screen reader read it while nothing waited; it
    is now hidden and read only as the description of a button that waits
    (`f90a31c`).
  - **How it was checked:** every piece's diff read and its checks run again by
    the orchestrating session before the next piece, each check unpiped with its
    exit status read. Piece by piece, the orchestrator's own runs: after
    `ef1c594`, the backend's lint, format check and type check clean and the
    tests of the areas it touched, 1,819 passed, with two of the coach's tests
    failing on `next` gaining `edited`, put right in the same commit by lane A's
    agreement (above), after which `tests/chat` passed, 518 tests; after
    `54f10cd`, the three clean and 260 tests of the planner's store and the
    plan's routes passed; after `2b222d8`, the frontend's lint, format check,
    type check, tests and build clean, 805 tests; after `c8f99a3`, the backend's
    three clean and 273 tests of the editing and the commands' routes passed,
    and the frontend's five clean with 834 tests; after `4ac36aa`, the
    frontend's five clean with 846 tests; after `f90a31c`, the frontend's five
    clean with 847 tests. The whole backend suite run, on the final backend
    code (head `4ac36aa`; no backend file changed after `c8f99a3`), against a
    test database of lane B's own on the local PostgreSQL: 5,856 passed, none
    failed, in 23 min 46 s. After those checks `main` was merged into the branch
    (`1488422`: Pyramidal, PR 53, and the faster tests, PR 54, whose set-up
    migrates the test database once a run and empties every table before each
    test), the two conflicts of this file resolved by keeping both sides; on the
    merged code the backend's lint, format check and type check were clean, the
    subagent that merged ran 1,169 tests of the step's areas, the database's and
    the methodology's, all passing, and the orchestrator ran the whole backend
    suite again: 5,917 passed, none failed, in 13 min 52 s. `main` changed no
    file of the frontend, so its checks stand as run after `f90a31c`. The
    screens looked at in the mock only, at 1280 and
    at 375 wide: the edited week on Planning and on the Calendar and a planned
    session's page (`?plan=edited`); this week beside next week
    (`?plan=two-weeks`); a move previewed and applied; "Add a session" and the
    impact panel on a phone; the week whose file is no longer installed
    (`?plan=file-changed`); "Remove this week" on a week under way, with the
    sentence of the days that have passed and Monday's session staying; the
    removed week (`?plan=removed`); and, on the final code, a skip previewed and
    applied on a phone. Not looked at in the mock, held by tests only: the
    sentence of a week under way with no session listed ("This week has begun,
    so it cannot be generated again. Add sessions by hand."), which no scene
    shows, and a preview of a removal that the server refuses. Admitted by the
    subagents: one early `ruff format` and one `mypy` run piped into `tail`
    while `54f10cd` was written, and one run of one test file piped into `tail`
    while `f90a31c` was written, its exit status read from the shell's
    `pipestatus`; each was run again unpiped by the subagent and then by the
    orchestrator, and no test run was judged from piped output. Nothing was sent
    to Intervals.icu, no real read of it was made, and no database but the local
    test database was touched.
  - **What it changed** for a week never edited: on the plan's routes and the
    Calendar, `edited` false, `warnings` empty and every session's `warned` false,
    and `next.edited` false on `GET /plan`; Generate's answers, the reference weeks
    of 11.3, a ride's event and the stored copy of the inputs are as before. For an
    edited week: Generate again of the same inputs makes the week anew where it
    answered the stored plan, and refuses it as `HOLDS_LOCKED` when a session is
    locked (R82). The coach's `get_plan` tool gives `next_week` as before, without
    `edited`.
  - **What is left:** the history, undo and revert (step 13, built since: "History,
    undo and revert", below); `RegenerateWeek` and `ApplyThreshold` (step 14),
    which would let a week under way that was removed, or one that holds a locked
    session, be made again (R81, R82). The coach's
    prompt (`backend/app/chat/prompts/coach.md`, lane A's file) still says "The
    screens do not yet edit a single session": lanes A and B agreed on 2026-12-08
    that whichever of step 12 and the coach's step C2 merges second corrects it.
    Step C2 merged second and corrected it (15.4).
    Open for the athlete, raised by lane A: whether the coach is told that a week
    was changed by hand (its tool gives `next_week` without `edited`). Still the
    athlete's, unchanged by this step: the review of the brick athlete's reference
    weeks (11.3), and the walks of 14.5 for the run, swim and brick rows. Of the
    screen lines under "Done when", the week editor previewing a change with its
    impact and its warnings before it is applied, and the Calendar's mark on a
    session edited by hand, are met; the history and the mark of a session edited
    outside the application are not. The step takes the risk numbers R80 to R84,
    agreed with the other lanes: the coach holds up to R74, lane C's step opened
    R75 and R76, and R77 to R79 are not used. Open: R80, R81, R82, R83 and R84; R60
    brought up to date.
- The coach on the screen (step C2 of the coach; 4.2, 4.4, 4.6, 7.2, 9.1, 9.2, 9.3,
  9.6, 15, 16, 18), on 2026-12-08. The panel the header opens on every screen, the
  Coach section of Settings, ids for the sources of every methodology file, coach
  notes beside a file with their form, ceiling and numbers checked, the
  instructions of a turn worked out from the methodology chosen at that turn, and a
  second question in the real-call check. Built in lane A's worktree on the branch
  `stage-3/coach-screen`, cut from `main` at `9dbce57`. No migration, no new
  dependency, no new route. The coach still reads and explains and changes nothing.
  - **Decided by the athlete** on 2026-12-08, with the design of the step, approved
    that day with five picks: the coach opens from the header on every screen, and
    is not told which screen is open (4.6); the notes sent are those of the
    methodology chosen in Settings at each turn (15.4); the notes are at most 2,500
    words, which a test holds (9.2); Pyramidal's notes are not in C2, and lane C
    writes them afterwards in C2's format, with the athlete's review (9.6); and the
    Verify marks are settled by a second made-up question in the real-call check,
    run only on the athlete's yes for that run, and by the athlete's own first
    turns on the deployed service, of which they report whether the text arrived in
    pieces, whether a long answer finished, and any sentence the panel showed (7.2,
    15.5).
  - **Rulings of the checker,** which the athlete may overrule: the Coach section
    comes after Methodology in Settings; Delete asks once; the status line says
    "The coach is thinking" until the first event; a screen reader hears a reply
    once, when it is complete; a source's id is derived by the loader from the
    first author's family name and the year, with a letter where two would share
    one and `nd` for no year, and never written in a methodology file, so no file
    changes by a byte; a citation is an id in square brackets, and `[file]` the
    file itself; the notes state only numbers `get_methodology` returns, the narrow
    rule, checked at start-up through the chat package; the notes say nothing about
    the screens or what the coach can do, and end with "What may move and what may
    not"; the record of the athlete's acceptance is the notes' first line, without
    which they do not load; a paragraph and a list item are one line each, and
    headings `##` only; the notes are not part of the file's hash;
    `get_methodology`'s long session share is renamed and re-described; and the
    notes are checked against the sources by an independent reader before the
    athlete sees them (9.2, 15.3, 4.6).
  - **Rulings from the look at the mock** (the checker's, 2026-12-08), which the
    athlete may overrule: the panel is a column of 26rem from 80rem, not 60rem, and
    the sheet below that, because at 60rem the Calendar's month kept 34rem and
    could not be read; from 80rem the header stays at the top of the window, and
    below it scrolls with the page, a known limit; a running turn is shown as
    replies in the order they arrive, like the stored turn, the label of a read
    listed once and the status line saying "The coach is thinking" after it; a
    turn the server stored nothing of says how it ended under the message box, not
    among the messages; and the panel's region is "Coach panel", while Settings'
    section keeps "Coach" (4.6).
  - **The pieces,** in order. The sources' ids (`12bfba6`). The notes' machinery:
    the ids in `get_methodology` (`d84c39a`), the notes file and its form
    (`98e687e`), the long session's share renamed (`f874ef3`), the notes' numbers
    checked at start-up (`e9199ac`), the instructions per turn and the sentence of
    `GET /coach` (`7e9023e`), and the prompt on the notes' citations, 2,249 words
    (`41f04a9`). The Polarized notes, written outside the repository from the
    file's sources with a reading log, checked by an independent reader, accepted
    by the athlete on 2026-12-08 and committed with their tests (`bc99c16`, 9.3).
    Main merged in, Pyramidal
    (PR 53, `ed67641`), and the ids of Pyramidal's 31 sources pinned by hand
    (`625ce4e`). The stream's client: the parser (`8902f44`), the test stand-in
    answering with a stream (`9048786`), the client and the sentences of a turn's
    end in `explain` (`153f72c`). The panel: the plain text (`354f610`) and the
    panel (`885fbe9`). The Coach section of Settings (`18a00bc`). The mock's coach
    (`5b53657`). The fix round after the look at the mock (`0fef0d3`, `94facda`,
    `c2f751e`, `726e226`, `468eccc`, `2b133f1`). The check's second question:
    `CountsThinking` (`afab1d4`) and the question (`6c86a1e`); the coach's routes in
    the test of the routes a screen reads (`df3c637`); and the notes in the image's
    build context (`a3330e4`). Then this record, in the spec, `CLAUDE.md` and the
    README. After it, main merged in again for the faster backend CI (PR 54, the
    merge `8f082eb`), for which none of the step's tests needed a change; and the
    test that pins a citation's year supporting that year in a reply (`5d22187`),
    with its sentences in 15.4 (`c737d5b`).
  - **The look at the mock.** The checker looked at the panel and the section on
    the mock (`pnpm dev:mock`), never on real data, at desktop and phone width. It
    found the column too wide for the Calendar's month, the running turn out of the
    stored turn's order, a turn stored nothing of drawn among the messages, two
    regions named "Coach", and the title of an earlier conversation not reading as
    a link, which the fix round put right; the checker checked the round (lint,
    format, types, 887 frontend tests) and looked again on the mock at 1280, 1000
    and 375 px.
  - **How it was checked:** each piece's diff read by the checker and its checks
    run again at its hand-back. The two whole suites at the end, by the checker:
    the backend on `839a014`, the branch with `main` merged in and the notes
    committed, where `ruff check`, `ruff format --check` and `mypy` were clean and
    6,020 tests passed. The frontend on `2b133f1`, after the fix round, where lint,
    format check, type check and 887 tests in 31 files passed; no file under
    `frontend/` changed after that commit. The second question of the check has not
    been run for real (15.5). No test reaches a model or Intervals.icu. Then
    `main` was merged in a third time, for step 12 of stage 3, Planning's week
    editor (PR 55, the merge `60dec2b`), its four conflicts, in `CLAUDE.md`, this
    spec, the test of the examples and the frontend's types, resolved by keeping
    both lanes' text. What it changed in this step: the prompt's sentence that the
    screens do not yet edit a single session gave way to what the editor lets the
    athlete change by hand, that each change is previewed and that generating an
    edited week again drops its changes (15.4), so the prompt is 2,300 words and
    its ceiling rose from 2,250 to 2,300, a ruling of the checker for that merge
    that the athlete may overrule; with the Polarized notes the instructions are
    4,438 words (R88); and the coach panel's tests that open Planning answer what
    Planning reads since the editor (`1fe82d6`). The checker ran both whole suites
    again on the merged branch before the push; their counts are in the pull
    request.
  - **What it changed** for the rest of the application: every screen's header has
    a Coach button, and from 80rem the header stays at the top of the window;
    Settings has one more section; `GET /coach`'s second sentence of what is sent;
    `get_methodology`'s long session field and its sources' ids. No methodology
    file changed by a byte, so no plan lost its file, and no other route's answer
    changed.
  - **What is left:**
    - The athlete's first real turns on the deployed service, and the documents
      follow-up that records their three reports, settling the Verify of 7.2 and
      15.5 that the check cannot (R69, R70, R90).
    - The check's second question, run by the checker on the athlete's yes for that
      run, and its output recorded in 15.5 (R74).
    - Pyramidal's notes, by lane C, in C2's format, with the athlete's review
      (9.6).
    - Step C3, the coach proposing a week's brief (15.1).
    - Done: the prompt's sentence "The screens do not yet edit a single session",
      which the week editor (step 12, lane B) made false. Step 12 merged first, and
      this step corrected it after taking main in (15.4).
    - Three findings about the Polarized file that the notes' independent check
      left for the athlete, since the file does not change by a byte in this step:
      Seiler and others 2013's subjects were cyclists, which settles the open
      question in the file's comment; the third and fifth levels of the bike's short
      intervals have the shape of the comparison arms that Rønnestad found inferior
      in 2020 and 2021; and "untrained" for Hickson 1981 is not in its abstract.
    - Open: R66 to R74, as updated by this step, and R85 to R90.
- History, undo and revert (step 13; 4.1, 4.2, 6, 11.2, 12, 14.2, 16, 18), on
  2026-12-08. A stored change of a week can be reverted by the eleventh command,
  `revert_change`, through the commands' preview and apply; the history of a
  generated week is answered by `GET /changes`; and Planning has a part "History"
  under each week, with Undo on the newest change and Revert on an older one that
  takes one (4.2, "The history as built"; 12.4, "Undo as built"; 16). Planned on
  2026-12-08 and orchestrated on Fable, raised from Opus as the order allowed (above),
  written by subagents on Opus at medium effort, one writer at a time, each piece's
  diff read and its checks run again by the orchestrating session before the next.
  Branch `stage-3/history`, cut from `main` at `90e8621`, after the week editor
  (PR 55). No migration, no new dependency, and nothing sent to Intervals.icu.
  - **Decided by the athlete** with the step's plan, approved as written on
    2026-12-08 ("Approve as written"), with four picks: reverting an older change
    is allowed when later changes also changed its sessions, every session of the
    change going back to how it was before it, the history saying so on that entry
    and the preview showing the week now and after like any change; the history
    lists every change of the week's current plan, newest first, and, to read only,
    each earlier plan of that week with its changes, only the current plan's
    changes taking a revert; a change that reaches a day that has passed is not
    reverted, whole, and the entry says why; and Fable orchestrates and checks, the
    subagents Opus at medium effort.
  - **Rulings approved with the plan:** a revert is the eleventh command, naming
    the change by its id, through the same preview, token and apply as the other
    ten, alone in its list, with no route of its own; what it does is a pure
    function of the week's sessions and the change's stored `before` and `after`,
    each session of `before` becoming exactly what it holds and each session added
    becoming `deleted`, nothing made anew; a revert is a change like any other and
    can itself be reverted, undo being the revert of the newest change; no
    migration and no `reverted_by`, whether a change is reverted worked out when
    read; its four refusals, fixed sentences in this order: not alone, no such
    change of this week's current plan, already as before, and a day that has
    passed; `GET /changes?week_start=`, which writes nothing, whether a change
    takes a revert asked of the command itself; on Planning a part "History" under
    each week, closed until opened, "Undo" and "Revert" previewing in the impact
    panel and applying like any change, one at a time; and the property of
    11.2 as a change applied and then reverted leaving every session stored before
    as it was and every session added deleted, the revert reverted leaving the week
    as the change left it.
  - **Rulings of step 13 of stage 3**, made while building; they remain rulings,
    not the athlete's decisions: a revert's target is looked up among its own
    plan's changes, and one not found there raises; an entry's kinds are the stored
    `type` of each command; the plans' lines are said only when the week has more
    than one plan, the list then named "Changes" for a screen reader; several kinds
    joined with a comma in the order first sent; "Rules broken after this change",
    only when there are rules; "Deleted" for a deleted side and "Not there" for a
    session the change added, neither with a full stop; "Previewing…" on the button
    whose preview is out; the History's Undo and Revert waiting while any change is
    previewed, their own included, and the button "History" never waiting; the
    sentence of a later change said only where a revert is offered, since the
    server's `changed_later` is also true of a change whose own revert set its
    sessions back, and describing the button; `CommandKind` narrowing
    `ChangeEntry.kinds` in the frontend's type; the history's instants (`made_at`
    of a plan, of a change and of the change a revert reverts) going out as stored,
    as every other instant of the API does, and written by the screen with
    `formatDateTime` in the viewer's own time zone; and a session of the history
    described by `session_fields` alone, with no other session of its day and no
    warning's place, so with no brick's place and no "Breaks a rule" mark. Those two
    were first marked rulings approved with the plan, by mistake, and are narrower
    than the plan as approved: it said an entry gives the day and time it was made
    "on the athlete's clock", where the times built are on the clock of the browser
    that shows them, the same unless the athlete looks from a device set to another
    zone; and it said an entry shows its sessions "as the impact panel shows a
    session", where the impact panel shows a brick's place and the mark of a broken
    rule, which a session of the history does not (12.4, R105).
  - **The pieces**, one commit each: the pure revert, `RevertChange`, `Change`,
    `change_of` and `app/editing/history.py`, with tests by hand and properties
    (`17956ed`); the properties drawn from the week's options (`taken_changes`,
    `45c06e6`); the store and the routes, a revert stored and the history read and
    answered by `GET /changes` (`05cc636`); the History on Planning and the mock's
    scene `?plan=history` (`bd4c94d`); this record, in the spec, `CLAUDE.md`
    and the README (`f55f887`); and the two rulings above named rightly, with this
    paragraph "How it was checked" (the last piece). Between the first two and the third, `main` was merged in
    (`2aedd36`: the coach on the screen, PR 56), with no conflict.
  - **Found on the way:** the first properties of the revert drew from `edit_cases`
    alone: three of them discarded about nine tenths of what they drew, a list
    `apply` refuses storing no change, the fourth spent nine tenths of its examples
    where no change is stored, and the file took close to five minutes. `45c06e6`
    draws the change from the week's options instead (11.2), and the file takes
    about thirty seconds. `revert_change` could not join the frontend's
    `CommandSent` before the mock handled it, so it joined with the mock's
    handling, in `bd4c94d`. `changed_later` is true of a change whose own revert set
    its sessions back, so the screen says the sentence of a later change only
    beside a revert offered. With the file no longer installed, `changed_later` is
    still worked out, since it needs no file, and only `takes_revert` is false. A
    week whose added session was reverted still counts as changed by hand, the row
    staying deleted and `manual` (R103). The small things of the History are in
    R105.
  - **How it was checked:** by the orchestrating session, every run unpiped with
    its exit status read, on the local test database `coach_lane_b_test` alone.
    After each piece its diff was read against its brief and its checks run again:
    after piece 1 (`45c06e6`) ruff, the format check and mypy clean and
    `tests/editing` with `tests/api/test_commands.py` 234 passed; after piece 2
    (`05cc636`) the same three clean and `tests/editing`,
    `tests/api/test_commands.py`, `test_changes.py`, `test_examples.py`,
    `test_edit_options.py` and `tests/planner/test_store.py` 469 passed. The
    revert's properties were measured with Hypothesis's statistics before they
    were accepted (11.2). The whole backend suite ran once, on the code of pieces 1
    to 3 with `main` merged in (started at `bd4c94d`, while the documents piece was
    being written, which changed comments only): 6,160 passed and none failed, in
    about 13 minutes. The frontend's five checks at `f55f887`: lint, format check,
    type check and build clean, 965 tests in 33 files passed. After the last
    piece's change of words: ruff, the format check and mypy clean, and
    `tests/api/test_changes.py` with `tests/api/test_examples.py` 86 passed. The
    screens were looked at on the mock only (4.2, "The history as built", says
    which and at which widths); nothing reached Intervals.icu, and no database but
    the local test one was touched. Admitted: the subagent that merged `main` piped
    its one test run into `tail` and read pytest's own status from the shell's
    `pipestatus` (0, 305 passed); the orchestrator ran those tests again unpiped
    with piece 2's (469 passed). Pieces 1, 2 and 3 reported none piped.
  - **What it changed** for a week never changed: nothing on the plan's routes, the
    Calendar, Generate, the reference weeks of 11.3, a ride's event or the stored
    copy of the inputs. A change applied is stored byte for byte as before
    (`change_of`). Planning has one more button under each generated week.
  - **What is left:** `RegenerateWeek` and `ApplyThreshold` (step 14); a "why" for
    a change made by hand, and the engine's and the chat's changes, with their
    stages; the history of a week older than this week on a screen (R104); and the
    coach's prompt, lane A's file, which does not name Undo and Revert (12.4). Of
    the screen lines under "Done when", the history listing every change, any of
    which can be undone, is met within the athlete's third pick (a change that
    reaches a day that has passed is not reverted, R102), and so is "Every command
    can be previewed, applied and undone from the Planning screen"; the mark and
    the choice for a session edited outside the application are not. Still the
    athlete's, unchanged by this step: the review of the brick athlete's reference
    weeks (11.3), and the walks of 14.5 for the run, swim and brick rows. The step
    takes the risk numbers R101 to R105, R91 to R100 being lane D's. Open: R101,
    R102, R103, R104 and R105; R60 and R80 brought up to date.

### Stage 4 — Adaptation and conversation

**Builds:** planned-to-completed matching; adaptation rules and report; recovery
signals; and what the conversation layer adds to reading and explaining: a request
in plain language turned into commands and previewed, the summary of the adaptation
report, and the tools they need (15.1, 15.3). The chat provider, the tools that read
and the loop were built in step C1 of the coach (stage 3, above), and the panel, on
every screen, in step C2 (4.6).

**Done when:**

- The weekly job produces a report whose every change names its rule.
- Locked sessions survive adaptation untouched.
- A chat request to move a session produces the same preview as the manual action and
  changes nothing until confirmed.
- No reply in the test conversations contains a number absent from tool results.
  Since step C1 of the coach such a number is not hidden from the athlete: the
  number check lists it and the reply is shown with a warning (decided by the
  athlete on 2026-12-08, 15.2, 15.4).

### Stage 5 — Later

Automatic threshold detection (including CSS from lap data, and the proposal of a
run's threshold pace from critical speed of 8.3, moved here by the plan of step 3 of
stage 3 on 2026-12-07), race-day plan, own Google
Calendar integration (14.6), grade-adjusted run pace, and the groundwork for more than
one user (OAuth with Intervals.icu, per-user credentials).

Automatic threshold detection is about the thresholds the athlete enters by hand
until then, such as the swim test times of 8.4. The FTP proposal of 8.2 is not part
of it: it is stage 2.

---

## 18. Risks and open items

| # | Item | Impact | Handling |
|---|---|---|---|
| R1 | Webhooks need a registered OAuth application; a personal API key cannot have one (answered on 2026-11-30, section 7.2) | No push updates | Reconciliation is the only trigger until OAuth is adopted in stage 5. Look again if a webhook for API keys ships |
| R2 | `external_id` upsert may not match with a personal API key. The API's description, read on 2026-12-01, ties both the upsert and the delete by `external_id` to the OAuth application that created the event (14.2) | Duplicate events; events that cannot be deleted by our id | Closed on 2026-12-04, by the run of the command of 14.2 on a far day, made before the publisher was built, on the athlete's yes for that run: with the personal key the upsert matched on `external_id` for an update, the same event sent three times left one event, and the delete by `external_id` matched. The update and the delete by the event's own id worked too, and a `uid` of ours was not kept (14.2). The publisher creates and updates with the upsert matched on `external_id`, and still stores each event's own id and deletes by it, in a bulk delete by `id` (decided by the athlete on 2026-12-04, step 13 of stage 2; 6, 14.2) |
| R3 | Garmin upload from Intervals.icu is reported as unreliable at times; swim support untested | Workouts missing on the watch | Test matrix in stage 2; Calendar always has the text version. Since step 10 of stage 3 runs and swims are planned and published, a run's event with `type` `Run` and a swim's `Swim` (14.2); whether they reach the watch is the athlete's walk of the run and swim rows of 14.5 after that step is deployed, not walked yet |
| R4 | Pace format compatibility on the Fenix 6 | Wrong or missing targets | Absolute paces by default; test in stage 3. Since step 6 of stage 3 a run's and a swim's step are written as a range of absolute paces (14.3). Not confirmed: a thread on Intervals.icu's forum is titled as saying that pace ranges show "as note only" on a Fenix 7 and other Garmin watches; only its title was seen. If the athlete's walk of the destinations after step 10 of stage 3 confirms it, the fix would be one pace a step in place of a range (14.3, 14.5). Step 10 was built on 2026-12-07 and its runs and swims are published with ranges of paces; the walk is still to do after it is deployed |
| R5 | Free tiers change or disappear | Redeploy elsewhere | Standard container and plain PostgreSQL; nothing provider-specific |
| R6 | Cold starts of about a minute | Slow first load; webhook retries | "Waking up" state; idempotent handlers; reconciliation |
| R7 | Scheduled GitHub workflows are best-effort, and stop after 60 days without activity in the repository (5.5) | Late sync, publish or adaptation; no sync, or no publish, at all until the workflow is turned on again | Jobs are idempotent. The sync catches up: its window reaches back to the last run that succeeded (7.2). Sync now on Settings; the screens name the day of the last sync. A late publish sends what is to be sent by then, and Publish on Planning publishes without the job (14.2, step 14 of stage 2) |
| R8 | Our HR-based load differs from Intervals.icu's | Fitness mismatch for outdoor rides | Closed on 2026-12-07 for the formula, by step 4 of stage 3: our heart-rate load is built (8.5) and measured against Intervals.icu's. Worked out on the heart rates Intervals.icu recorded and with the weighting set in the profile, it agreed within 3% or 2 points on 258 of 266 activities, 9 of 9 outdoor rides among them; the 8 that do not are rides with power, whose load of ours is from power (8.8). The data check compares every activity's heart-rate load on every read, in five groups, reported and judged against nothing, and counts those whose stored load is on other heart rates of the athlete's. A stored heart-rate load counts only on the athlete's own LTHR and maximum heart rate, and from then on can part from Intervals.icu's by design, as an FTP of the athlete's can (R19). Runs and swims are not among the activities with HR only since step 3 of stage 3: on the athlete's own threshold they bring our load from pace (8.5). Intervals.icu's training load for a run or a swim is a heart-rate load, and ours from pace on its threshold was 1.5 times it or more on every one of 65 swims measured on 2026-12-07; that gap is between two formulas, documented and not chased (8.8). What stays open is in R55 and R56 |
| R9 | Methodology numbers and zone boundaries are starting defaults | Plans that misrepresent a methodology | Review each file against published sources; record sources in the file. The Polarized file shipped in step 8 of stage 2 (9.3) with its sources recorded, each saying which numbers it backs, and every number proposed from them; a number no published source gives says so beside it. On 2026-12-02 the athlete reviewed and accepted every number in that file, and that its zone shares count time by intensity (8.1, 9.3). A number added to or changed in a shipped file is a default until the athlete reviews it. Settled on 2026-12-03, in step 9: a step that straddles a boundary counts in the zone of the middle of its range (8.1). Also on 2026-12-03 the athlete approved the limits of a resolved target, 1 to 2,000 W and 30 to 250 beats per minute (11.1). The same day, at the review of step 9, the athlete reviewed and accepted the Polarized file's build of 7 weeks with no peak, from a check of the sources made that day (9.3). Added in step 6 of stage 3 (2026-12-06), defaults the athlete has not reviewed: the bounds of a resolved pace, 120 to 1,200 seconds per kilometre and 40 to 600 seconds per 100 m (11.1), and the zone boundaries of a planned run and swim step, built from the table of 8.1 as written (8.1). Added in step 7 of stage 3 (2026-12-06), and reviewed and accepted by the athlete the same day, after the step's pull request was opened: every number of the Polarized file's run and swim templates, its `per_sport_max` of one run and one swim, and its long run of at most 30% of the week (9.3). The papers that could not be read that day (Helgerud 2007, Seiler and others 2013, Seiler and Hetlelid 2005) are still not checked for the run, as the file says beside each. Open: the zone boundaries of 8.1, a default the athlete has not reviewed. Since step 8 of stage 3 (2026-12-07) `W-CROSS` checks the 24 hours of 10.4 between a key ride and a key run, a default of this spec and not of a file, which no methodology file tightens yet (10.4, 11.1). Added in step 9 of stage 3 (2026-12-07), defaults the athlete has not reviewed against a source: the shares of a week's planned time by sport, 50% bike, 30% run and 20% swim, rescaled over the sports planned (`SHARES`, 10.2), from no published source, until the event's typical split and the athlete's weights replace them in a later step of stage 3. The athlete decided on these shares with the plan of step 9; they stay a default from no published source. The made-up triathlete's three reference weeks were reviewed and accepted by the athlete on 2026-12-07, before the step was pushed (11.3, 17). Added in step 18 of stage 3, and reviewed and accepted by the athlete on 2026-12-08: every number of the Pyramidal file (9.6), with its sources recorded as the Polarized file's are, and those no source gives, its bands, its base's and taper's targets and some lengths and levels among them, marked so in a comment beside each; the same day the athlete accepted the reference plans of the cyclist and the triathlete on Pyramidal (11.3). Four of its sources were read by a research assistant and not checked by the checker (Sperlich 2023, Selles-Perez 2019, Freeman 2016, Botyarov 2021), and one as an abstract only (Esteve-Lanao 2007), as the file says |
| R10 | Overnight HRV quality and availability from the Fenix 6 | Weak readiness signal | "Not enough data" state; readiness never blocks, only suggests |
| R11 | FTP differs between Zwift, Intervals.icu and the application | Wrong trainer targets | Reminder on change, built in stage 2: Settings shows it once an FTP is confirmed (4.4, 14.3). The difference between the application and Intervals.icu is measured since step 4 of stage 2, a ride's load by our own threshold: the data check counts the rides compared whose stored load used another FTP than Intervals.icu's, on the Statistics screen and in the command (8.5, 8.8). It judges nothing by that count, and its own comparison uses Intervals.icu's FTP, so a difference of FTPs does not show as a fault of the formulas. The checklist item (14.5) is on Settings since step 13 of stage 2, in Destinations, with a link to the thresholds (4.4) |
| R12 | Run pace ignores hills | Wrong run load on hilly routes | Grade-adjusted pace in stage 5 |
| R13 | Health data on a public cloud; public repository | Exposure | Login, secrets in environment, no data in logs or commits. A job answers with no body, and every run of the workflow takes the same time, because its log is public (5.5) |
| R14 | No zero-cost LLM is good enough at tool calling | Weak chat | Contract is provider-neutral; manual editing covers every function. Set aside on 2026-12-08, decided by the athlete: the zero budget is for the infrastructure, and the coach runs on Claude's API, paid from the athlete's own credits (1.4, D10). The contract stays provider-neutral (15.5). What the paid API costs, and how it is bounded, is R66 |
| R15 | The scheduler finds no feasible week for tight availability | No plan | Fixed relaxation order and an explicit infeasibility report. Built in step 10 of stage 2 (10.2, 10.3): the week builder searches the amounts of easy riding and every count of key sessions down to the phase's least, each attempt judged by the checks of 11.1, and when no week passes it refuses in one of five fixed sentences, never with an exception, `no_week_passes` naming the invariants that stood in the way; a property holds that it never raises (11.2). Narrowed in step 11 of stage 2 (decided by the athlete on 2026-12-04): a refused Generate stores nothing, and Planning shows its one fixed sentence as an alert under the button; for `no_week_passes` the sentence goes on with "In the way:" and the check of each invariant that stood in the way, as table 11.1 writes it (4.2, 10.2). What is missing before the builder runs is listed on Planning and Settings, each item leading to where it is put right (4.4). Open: the sentence names the rules in the way, not which window or session to change |
| R16 | Recovery signals read as medical advice | Misuse | Labeled as decision support everywhere they appear |
| R17 | The account holds no duplicate: no two activities overlap in time (measured 2026-11-30) | The Stage 1 criterion on a known Zwift and Garmin duplicate cannot be shown on real data yet | The rules are tested on made-up pairs. Record one trainer ride on the watch as well, sync, and check that it is set aside |
| R18 | Intervals.icu may count both copies of a duplicate (7.3) | Fitness differs from Intervals.icu's on those days; the data check flags it | Confirm on the first real duplicate; make the check (8.8) allow for it |
| R19 | In stage 1 half of the activities behind fitness and fatigue, with 38% of the load (8.5), bring Intervals.icu's own load: only rides with trainer power have a load of ours, and the run and swim models and heart-rate load are stage 3 | The fitness and fatigue row of 8.8 is met on a series that is partly borrowed, and our fitness will shift a little when our own loads replace theirs | The check says how many activities bring a load of ours. Revisit the row, and R8, when each model arrives. Since stage 2 the row is checked on a series built with Intervals.icu's FTP, while the stored series follows the athlete's own (8.8). Since step 3 of stage 3 a run or a swim brings our load from pace on a day the athlete's own threshold pace or CSS holds, and Intervals.icu's otherwise (decided by the athlete on 2026-12-07, 8.5); the series the check builds keeps Intervals.icu's load for runs and swims. The shift is not small for swims: measured on 2026-12-07, a stored series with every swim on our load would have agreed with Intervals.icu's daily values on 0 of 275 days for fitness and 58 for fatigue, the swims then making 44% of all load. On the copy measured, which holds no threshold pace or CSS of the athlete's, nothing moved. Since step 4 of stage 3 heart-rate load is built: an outdoor ride and any activity of another sport, and a run or a swim with no load from pace on the athlete's own threshold, bring our heart-rate load once the athlete's own LTHR and maximum heart rate hold and a weighting is set, and Intervals.icu's otherwise (8.5). The series the check builds takes ours on Intervals.icu's heart rates for outdoor rides and other sports. Measured on 2026-12-07, with every heart-rate activity on our load on Intervals.icu's heart rates and the weighting set in the profile, fitness and fatigue agreed with Intervals.icu's daily values on 275 of 275 days, heart-rate loads making 38% of all load. So the load borrowed is now only where nothing of the athlete's is set, or nothing was recorded to compute one from |
| R20 | Intervals.icu may have to stop giving Garmin data through its API. Its developer wrote on 2026-10-09 that Garmin's terms had changed and that this was likely soon, and on 2026-10-14 that the change belongs to a reopening of Garmin's developer program, with an easier path promised for individuals (Appendix B) | The watch's recordings and every wellness day come from Garmin: new ones would stop arriving, or arrive empty like the Strava stubs of 7.4. Zwift rides are not affected | What is already imported stays in our database, streams included. A sync that meets stubs counts them and says so (7.4). A stored activity whose record comes back empty is left as it is and not marked deleted (7.2), so what is already imported stays for the days a run asks about too. Watch the API topic; when the new path for individuals exists, read what it asks for |
| R21 | Two later stages put things on the Calendar that the spec does not place. Stage 2 builds "planned against completed", but matching a planned session with an activity, and the compliance mark, are stage 4 (13.1). The marks of the stream checks (7.4, stage 2) and readiness (8.7, stage 4) are both said to be shown on the Calendar, and 4.1 gives neither a place | The Calendar of stage 2 cannot be built from the spec as it stands | Decided for stage 2 on 2026-12-01 (4.1): planned and done as two groups per day, with no pairing and no compliance mark; the mark of a stream check on the activity's card and its detail on the activity's page. Both are built: the marks in stage 2, and the planned side in step 12 of stage 2, a day's planned sessions before its activities with nothing paired and no compliance mark, and a generated week's planned figures and intensity beside what was done (4.1). Where readiness is shown is open until stage 4 |
| R22 | Rebuilding from nothing (R5) needed a step that no screen offered: until 2026-12-02 importing the history was two calls from the browser's console. Until 2026-12-01 no file asked for the Intervals.icu API key either, which was typed into the dashboard afterwards | Moving to another host takes longer than R5 suggests | Since 2026-12-02 the import is the Import history button on Settings, which the first run leads to (4.4). `render.yaml` now asks for the key, and for the job secret (5.5) |
| R23 | A sync that comes after a long silence asks about many days at once (7.2). Until 2026-12-01 it asked about a fixed 14 days, and the days in between were never fetched | If much of what is stored for those days is missing from the reply, the sync refuses, and keeps refusing until a history import accepts the deletions or the reply is whole again. After more than 24 months the window no longer reaches the last run | Settings shows the refusal, with its counts and days, and leads to Import history, which asks before it accepts the deletions (4.4). After a silence of more than 24 months the screen's import, which asks for 24, does not reach back to the last run either; only the `months` of the call or of the command does (7.2, 16) |
| R24 | The weekly adaptation is set for "Sunday 20:00 athlete time", but a schedule is best effort and in UTC unless it names a time zone (5.5) | An adaptation that runs late, or on the wrong side of midnight, could adapt the wrong week | Open until stage 4. The job has to work out which week it adapts, whatever the time it is called at. Confirm the `timezone` key before relying on it |
| R25 | On a year like the one counted on 2026-12-01 the FTP proposal stays silent (8.2): the estimate is more than 10% below the FTP in use on every day. Either the athlete never rode 20 minutes all-out on the trainer in any 90 days, or the FTP in use is too high, and the data cannot say which | An FTP that is too high is not corrected by the application, and every trainer target follows it, as does our load of every ride from its first day on (8.5) | The estimate is always shown with its evidence, and lowering the FTP to it is the athlete's choice (4.4). A lowered FTP reaches the loads and the daily series before its confirmation answers (8.5). A 20-minute effort ridden to the limit would speak |
| R26 | How long the taper of an A event is: 10.2 counts it back by the event's duration, and the methodology file of 9.3 gives a taper of its own | Two rules for one number; the outline of a plan would depend on which the code reads first | Closed on 2026-12-03, decided by the athlete in the plan of step 9 of stage 2: the methodology file's taper rules, two weeks in the Polarized file, and the event's duration is not read. When the plan has fewer weeks than the taper, the taper keeps its last weeks (3.2, 9.4, 10.2) |
| R27 | The sports practiced (3.1) are collected nowhere | The base's sports, and later which models and sessions a plan uses, cannot follow the athlete's word. In stage 2 the base trains the bike, the stage's one sport (3.2) | Closed on 2026-12-05, decided by the athlete in the plan of step 1 of stage 3: the sports practiced are set on Settings and stored on the athlete's row, any of bike, run and swim, at least one, the bike alone to start with, and a save is just the new set (3.1, 4.4, 6, 16). What it left: nothing read them yet. Since step 9 of stage 3 the planner can plan any set of the three sports given it, and reads no profile. Since step 10 of stage 3 (2026-12-07) Generate plans the profile's sports, whatever the event, the base names them (3.2), and a practiced sport that no window allows is missing (4.4): the sports practiced decide which sessions a plan has. Nothing of this risk still stands; which models read them is said with each model (8) |
| R28 | `GET/PUT /athlete` is not built (16): the time zone, the units and the sports practiced cannot be read or set on a screen. The time zone is the one Intervals.icu's profile gives at each sync | The athlete's today, and the clock the windows are on (3.3), follow Intervals.icu's setting with no way to change it here | Closed on 2026-12-05, decided by the athlete in the plan of step 1 of stage 3: `GET/PUT /athlete` is built (16), and the Profile section of Settings reads and sets the sports practiced (R27, 4.4). What it leaves: the time zone stays Intervals.icu's. The sync copies it at each sync, Settings shows it and says that it is changed there, and no route sets it. Units are metric and are not collected (3.1) |
| R29 | A least of weekly hours is not collected: the week takes only a most (3.3), though the example of 3.3 shows both | A plan cannot be told to train at least so many hours | Closed on 2026-12-03, decided by the athlete in the plan of step 10 of stage 2: a least of weekly hours is not built. The week builder, the outline and the checks read no least (10.2) |
| R30 | In the event's week the outline plans only the days before the event, and aims at their share of a full week (10.2) | An event early in its week leaves the taper's last week almost nothing: with the Polarized taper of two weeks, whole, and an event on a Monday or a Tuesday, the taper is in effect one week and at most a day | Open. The athlete decided on 2026-12-03 that the event's week counts only the days before the event, in proportion. That the taper's value and the ceiling follow that share in it, and that a week with no planned days aims at 0, are rulings of the planner of step 9 of stage 2, not the athlete's. Added in step 10 (decided by the athlete on 2026-12-03): the days before an A event are planned like any others, and the event's week, which plans fewer than seven days, is not held to the least of key sessions (`W-KEYS`, 11.1), so a week of no planned days is built with no session (10.2; R32) |
| R31 | The outline is given a reference load, the last build week it builds on, and the fitness on the day before its first week, but nothing yet says where either is read from, nor whether fitness is the bike's series or that of all sports (8.6, 10.1) | Every target of the outline follows them; a wrong one moves every week | Closed on 2026-12-04, decided by the athlete in the plan of step 11 of stage 2: both come from the bike's series. The reference load is the heaviest of the weeks of one step cycle before the week generated, four with the Polarized file; days the series does not hold yet count with what is planned on them, 0 where nothing is, for the running week and for carrying fitness to the Sunday before the week (8.6, 10.2). How the fitness on that Sunday is read in its three cases is a ruling of step 11, to review. What it leaves: R42, R43. Looked at again on 2026-12-07, decided by the athlete with the plan of step 9 of stage 3: a plan's fitness and reference load come from the daily series of the sports it is planned for, added up; for the bike alone that is the bike's series, the rule of 2026-12-04. The pure rules are `loads_done` and `fitness_of` (10.2). Since step 10 of stage 3 (2026-12-07) Generate reads the series of the planned sports from the tables through them, up to the last day of the series of all sports; a planned sport with no series adds 0 (a ruling of step 10, 10.2) |
| R32 | The days before an A event are planned like any others (decided by the athlete on 2026-12-03, 10.2). Key sessions are placed and easy riding laid out in the event's week by the same rules as in any week | A key session can fall on the day before the event, and so can the week's longest easy ride. In the reference plan (11.3) the event's week has its one easy ride, of 155 minutes, on Saturday 27 March, the day before the event | Open. This is what the code does. Shown to the athlete at the review of step 10 on 2026-12-03, who accepted the reference weeks as they stand and left this open; no fix decided |
| R33 | Where a template's level comes from in stage 2 is not decided. The week builder takes each key template's level as an input, and the ladder is a function nothing calls yet (9.4, 10.1) | Every key session's length follows the levels its caller gives | Narrowed on 2026-12-04, decided by the athlete in the plan of step 11 of stage 2: every template stands at its first level until stage 3, since Generate gives no levels (9.4, 10.2). Open: where the levels come from once completed sessions can be matched with planned ones (13.1). Since step 11 of stage 3 a key session's level can be set by hand (`ChangeLevel`, or a replace or an add that names a level, 12.1): it holds for that session alone, and the next week's Generate still gives every template its first level (a ruling of step 11 of stage 3). Narrowed again on 2026-12-08, decided by the athlete with the plan of the week brief of stage 3: a key session's level, when the week's brief does not set it, is the level that template was last planned at, among the key sessions that stand of the generated weeks before, else its first (`levels_last_planned`, 10.2). So a level set by hand or in a brief carries on to the next weeks. Still open: nothing raises a level by itself; the ladder of 9.4 is called by nothing, and where a rise comes from once completed sessions can be matched with planned ones (13.1) is not decided |
| R34 | B and C events are not handled before stage 3 (decided by the athlete on 2026-12-03, 3.2, 10.2): no short taper, no key session given up | An athlete with a B or C event in stage 2 gets no lighter days before it; only the event's day is left empty, by giving it no windows | Open until stage 3 |
| R35 | The ceiling of a phase is exact only with one easy-ride template in play (10.2) | With two easy-ride templates of different load an hour in one week, more easy riding is not always more load, so a week built for a target can pass its phase's ceiling by a little | Open. The outline never sets a target above the ceiling's share, and a week above its target says so. The property of 11.2 holds the ceiling only with one template |
| R36 | A week can come out above its target, and says so (`above_target`, 10.2) | A planned load over what the outline aimed at, and a projection built on the target | Closed on 2026-12-04, decided by the athlete in the plan of step 11 of stage 2: such a week is stored and shown marked, not refused (4.2, 10.2). Planning shows that it is above its target in place of what limited its easy riding (a ruling of step 11, to review) |
| R37 | The long ride's share is not checked in a week of fewer sessions than the share needs, three at 40% (`W-LONG`, 11.1), and easy riding goes into as few rides as hold it (10.2) | A light week can come out as one key session and one long easy ride. In the reference plan (11.3) the base's recovery week, from 18 January 2027, holds one key session and one easy ride of 245 minutes, in 310 minutes in all | Open. This is what the code does. Shown to the athlete at the review of step 10 on 2026-12-03, who accepted the reference weeks as they stand and left this open; no fix decided |
| R38 | The reference weeks of 11.3, three weeks of a made-up cyclist on the Polarized file, are to be reviewed by the athlete at the review of step 10 of stage 2 | Until then the fixture holds what the code builds, not weeks a person accepted, and the acceptance line of stage 2 on a reviewed reference week is not met (17) | Closed on 2026-12-03: the athlete reviewed the three weeks at the review of step 10 of stage 2 and accepted them as they stand. Three things pointed out then were left open, with no fix decided: R32, R37 and R40 (11.3) |
| R39 | A ceiling of 0 empties a phase. A phase for which the builder makes no week on the ceiling's week (for instance because no window holds the least key sessions), or whose week is refused for a threshold (no FTP, for one), has a ceiling of 0, and an outline given that ceiling aims at 0 in every week of the phase (10.2) | A plan of empty weeks where a refusal would say why no week can be built | Narrowed on 2026-12-04, decided by the athlete in the plan of step 11 of stage 2: when the week generated cannot be built, its own refusal says why and nothing is stored; a later phase for which no week can be built does not refuse Generate, and is marked on the outline with the builder's sentence, which Planning shows as a warning (4.2, 10.2). A ceiling of 0 with no refusal, a phase whose heaviest week has no session, is marked "No session of this phase fits the windows of the weekly template." (a ruling of step 11, to review). Open: the outline still aims at 0 in every week of such a phase, and what Generate makes once it reaches one depends on that week's own windows |
| R40 | The count of key sessions is chosen by how near the week's shares of time in the three zones are to the methodology file's targets (decided by the athlete on 2026-12-03, 10.2), not by how near its load is to the target | A week can come out well under its target though a week of another count, within the target and nearer to it, was built too. In the reference plan (11.3) the build week from 22 February 2027 has one key session and a load of 468.7 against a target of 496.5, held by the 10 hours a week; the builder also made a week of two key sessions for it, within the target and nearer to it, and kept the week of one because its shares are nearer | Open. This is what the code does. Shown to the athlete at the review of step 10 on 2026-12-03, who accepted the reference weeks as they stand and left this open; no fix decided |
| R41 | A week can be generated again, and replaced, while it has not begun (decided by the athlete on 2026-12-04, 10.2). A replaced week's sessions stay stored under the earlier plan, and the new plan's sessions have new ids (6) | Once publishing exists, a week replaced after it was published would leave its earlier events on the Intervals.icu calendar, published under ids that no plan shows any more | Closed on 2026-12-04, decided by the athlete in the plan of step 13 of stage 2: at the next publish, the events of a replaced week's published sessions are removed, whatever their days, deleted by the id stored for each. Those sessions' published columns then go back to null (10.2, 14.2). Planning counts them as events to remove before the press, and its Replace question says so (4.2). Left as it is, a ruling of step 13: a Generate that replaces a week between a publish's read and its upsert may have the replaced sessions published, and the next publish removes them (14.2) |
| R42 | Without an event the cycle goes on from the plan that generated the week before, and a week before from a plan with an event starts the cycle again at its first build week (decided by the athlete on 2026-12-04, 10.2) | The week after an A event, once the event is past, is planned as the first build week of a fresh cycle, not as a recovery week | Open. No rule of the methodology file speaks of the weeks after an event in stage 2 |
| R43 | The reference load looks back over one step cycle of the methodology, four weeks with the Polarized file (10.2) | After a taper longer than the cycle, every week the reference load looks at is a taper week, so the next plan builds on a load the taper cut. With the Polarized file's taper of two weeks this does not arise | Open. Look again when a file has a taper as long as its cycle or longer |
| R44 | Generate, as first built in step 11 of stage 2, was not safe to send twice on a Monday whose week was not planned: the first send planned this week, so the week Generate made was then the next | If the answer of the first send was lost and the frontend sent it again, as it does for a sleeping server (5.4), the next week was generated too, though the athlete had not asked for it | Closed on 2026-12-04, in the same step, by a ruling of step 11, to review: the request names the Monday of its week, `next.week_start` as `GET /plan` gave it, and the server makes that week or refuses (`asked_week`, 10.2, 16). The same request means the same week before and after it was carried out, so a resend with the same inputs answers the stored plan, on a Monday too, and no send makes a week it did not name |
| R45 | On Settings a click on a link of "On this page", and so on a link of the block of what is missing (4.4), scrolls to its section but leaves the focus on the page's body: the heading is focused only when an address with a section is opened (`useArrival`). Older than step 11 of stage 2, found while it was checked. The link to Thresholds in Destinations (step 13 of stage 2) is one more link that behaves so | A keyboard or a screen reader stays where it was while the page moves | Open; no step plans the fix yet |
| R46 | One target kind per workout (14.3), but the methodology loader does not refuse every template whose steps mix targets against FTP and against LTHR. It holds an outdoor bike ride to LTHR and a bike key session above low intensity to FTP (10.5, `S-ENV`), and nothing more: a low-intensity template on the trainer may mix the two. Found in step 12 of stage 2 | A session made from such a template has no workout text: `GET /plan/sessions/{id}` answers `text` null and its page says so (4.1, 16), and the publisher would have nothing to send for it. The shipped Polarized file has no such template, and a test holds the text of each of its templates (14.3) | Closed on 2026-12-04, decided by the athlete in the plan of step 13 of stage 2: the methodology loader refuses every template whose steps mix the two, with a fixed sentence (9.2), so no such session is planned from then on. A session stored before with both kinds is counted as one that cannot be sent, with a sentence on Planning, and nothing is sent for it (4.2, 14.2) |
| R47 | Whether Intervals.icu's bulk delete ignores an `id` it does not find is known from the API's description only (14.2, reading of 2026-12-02), not tried on the real service. The publisher relies on it when it removes the event of a replaced week's session that the athlete already deleted in Intervals.icu (14.2, "Outside edits"). Found in step 13 of stage 2 | If the service refused such a delete, every publish with that removal to make would fail at the delete with "Intervals.icu could not be reached" and send nothing, until the removal is cleared some other way. Since step 14 of stage 2 that includes every daily run of the publish job, each failing with `502` (5.5) | Open. A ruling of step 13 relies on the description; the stand-in calendar of the tests ignores such an id as the description says. To be tried when the athlete next allows a run of the command of 14.2, or seen in use |
| R48 | A target resolved against an absurdly large threshold, or a threshold pace over a vanishing fraction, overflows to infinity, and the nearest whole number of infinity raises (`nearest_whole`, 10.2). Found in step 6 of stage 3 | `resolve` raises instead of answering, and so does the validator (`S-TARGET`), which is to report and never raise on what the constructors accepted (11.1) | Open; not fixed in step 6 of stage 3. The bike has had it since stage 2. The plan's model accepts any finite threshold above zero, and no confirmed threshold can reach it |
| R49 | The unit of Intervals.icu's threshold pace is not settled in our own account, for the run or for the swim. The read of 2026-12-06 (7.1) found the swims' below 30, with 100 over it, 1000 over it and 60 times it whole numbers: that rules out the unit `pace_units` names, seconds per 100 m, and fits a speed in metres per second made from whole seconds per 100 m, but it also fits minutes per 100 m whenever the seconds divide 6000, so the read alone does not tell the two apart. The account holds no run threshold pace, so nothing was seen for the run. A thread on Intervals.icu's forum (<https://forum.intervals.icu/t/not-a-bug-run-threshold-pace-units/123710>, March 2026) shows a run's kept as a speed in metres per second whatever `pace_units` names, and is answered that Intervals.icu always stores SI units; it is a forum thread, not the API's description. Found in step 2 of stage 3 | If a threshold pace were kept in another unit, what Intervals.icu holds for it would be read as a wrong pace | Closed for the swim on 2026-12-07 (step 3 of stage 3): of the 65 swims carrying Intervals.icu's threshold pace and load from pace, our swim load with that threshold read as metres per second agreed with the load from pace on 64, and read as minutes or seconds per 100 m on at most 1, so a swim's `threshold_pace` is a speed in metres per second (7.1, 8.5). The sport settings' field of the same name is read in the same unit; the athlete seeing the CSS offered on Settings equal to Intervals.icu's settings page would confirm it for that field. **Open for the run**, still **Verify** in 7.1: no run carries a threshold pace. Since step 3 a run's load of ours on Intervals.icu's threshold reads it as a speed too, and such a load is stored and compared but never counted (8.5), so a wrong unit would show in the data check and move no fitness. As found in step 2: open, marked **Verify** in 7.1 for both sports. A threshold pace is read as a speed in metres per second, on the forum thread's account and because our read fits it, and a pace outside its bounds, 2:30 to 10:00 per kilometre or 0:50 to 5:00 per 100 m, is not offered (a ruling of step 2 of stage 3). That catches a number kept in seconds, per kilometre or per 100 m, which read as a speed comes out at a few seconds, far below the bounds; it does not catch one kept in minutes, per kilometre or per 100 m, which read as a speed can fall inside the bounds as a wrong pace. Nothing offered is taken over: the athlete sees it before confirming it, and can always type the value. Settled by the athlete's eyes: "What Intervals.icu holds" on Settings (4.4) offers the pace as we read it, and it is right when it is the pace Intervals.icu's own settings page shows; when the athlete says it is, the statement is confirmed for that sport and 7.1 is brought up to date. For the run, also the check command once a run threshold pace is set in Intervals.icu |
| R50 | No brick: a window holds one session (3.3, 10.3), so no template can be a ride then a run in one window, and 10.4's exception for a brick has nothing to apply to. Found in step 8 of stage 3 | Since step 8 of stage 3 `W-CROSS` reports every long run on the day after a long ride, and every day with a ride and a run, a brick included once one exists (11.1); a methodology built on bricks, such as Long distance (9.6), cannot pass | Was open until the brick step of stage 3: a brick needs a template, or a pair of sessions, that one window can hold, and `S-WINDOW`'s one session a window and the two rules of `W-CROSS` given its exception, in the step that builds bricks. Decided by the athlete on 2026-12-07, after step 9 of stage 3 merged: bricks, transition sessions on days the athlete chooses (bike then run, swim then bike, swim then run, swim, bike and run), are a step of their own right after step 10 of stage 3, planned when it comes (17), no longer left to Long distance (step 20). Since step 9 of stage 3 the week builder plans runs, and a ride and a run never share a day in a week it builds (`NEVER_ON_ONE_DAY`, 10.2). Closed on 2026-12-07 by the brick step of stage 3, as the athlete decided with its plan that day: a brick is two or three legs, each a session of its sport, back to back in one window in race order, of four kinds the athlete picks by weekday (3.4, 10.2 "Bricks as built"). `S-WINDOW` lets the legs of one brick share a window, `W-CROSS` does not report a day whose rides and runs are all legs of its brick, `S-DAYMAX` counts a brick as one session, and a new invariant, `S-BRICK`, judges the legs (11.1). The long run's rule needs no exception: a brick of bike then run never holds the long run (10.4). What is left is R53 and R54 |
| R51 | Open water is never planned: nothing tells the week builder when the athlete swims there. Found in step 9 of stage 3 | The Polarized file's `swim_endurance_open_water` template is unused, and a triathlete's swims are all planned in the pool (10.2) | Open. A preference, or the window's own kind, would be needed to say where and when open water is possible |
| R52 | The variant of a run's load is not measured. 8.5's table is followed as written, the hours as moving time and the speed as distance ÷ moving time, because that variant agreed on 64 of 65 swims on 2026-12-07; no run in the account carries Intervals.icu's load from pace or threshold pace, so nothing could be compared. Found in step 3 of stage 3 | A run's load of ours could part from Intervals.icu's load from pace by a variant, which on the athlete's own threshold pace would reach fitness and fatigue | Open. The data check compares every run that carries a load from pace and a threshold pace (8.8), counted apart from the swims; once runs are compared, the counts say whether the variant holds. A variant chosen then is recorded next to the formula (`app/athlete/paced.py`), and the planned load of a run follows it (8.5). Grade-adjusted pace stays R12 |
| R53 | Bricks have not been walked on the watch: a brick is published as two or three events back to back, each started by hand, and how each destination shows them (the watch, Zwift, Google Calendar) is not seen. Found in the brick step of stage 3 | A brick could reach the watch as events it cannot follow in a row, or in another order, or not at all, as the run and swim rows may | Open. The athlete walks the brick row of the test matrix with the run and swim rows, after the step is deployed (14.5) |
| R54 | A brick has no transition time, and its legs that are not the main one last their easy template's least (30 minutes for a run and for a swim in the Polarized file), defaults not reviewed against a source (R9). Nothing forbids a brick on the day before an A event, as the third reference athlete's event week shows (11.3). Found in the brick step of stage 3 | A brick's legs are planned shorter or closer together than a methodology built on bricks would plan them, and a brick may stand the day before a race | Open. A brick template of a methodology's own, with its transition and its legs' lengths, could come with Long distance (step 20, 9.6); whether a brick may stand before an A event is the athlete's to decide |
| R55 | Few runs stand behind the run's heart-rate agreement: 6 runs were compared on 2026-12-07, against 66 swims, 53 other activities and 9 outdoor rides (8.5). Found in step 4 of stage 3 | A choice of the formula that suits runs less than the other sports would not show on 6 runs, and on the athlete's own LTHR and maximum heart rate of the run it reaches fitness and fatigue | Open. The data check compares every run with a heart-rate load of Intervals.icu's on each read, counted apart (8.8); as runs come in, the count says whether the formula holds for them. A variant chosen then is recorded next to the formula (`app/athlete/heart.py`) |
| R56 | Our heart-rate load needs a weighting the athlete sets in the profile, one of the two published constants, and none is the default (3.1, 8.5). Found in step 4 of stage 3 | Until it is set no heart-rate load of ours is worked out or compared, and every activity that would have one brings Intervals.icu's load; the two constants give different loads, so a weighting that suits the athlete less moves every heart-rate load | Open, by design. Settings offers the two constants on equal terms with none, and the data check, once one is set, says how many heart-rate loads agree with Intervals.icu's in each group (4.3, 8.8). Changing it rebuilds every load and the daily series before the save answers |
| R57 | Generate again refuses a week that holds a locked session, and a session changed by hand is locked (`HOLDS_LOCKED`, 10.2, 12.1). Found in step 11 of stage 3 | Once one session of a week is changed by hand, the week cannot be generated again to take a new input or threshold until the athlete unlocks every locked session of it, and Generate then replaces the whole week, the edits included | Open, decided by the athlete on 2026-12-07 until step 14: the refusal says to unlock, and `RegenerateWeek` (step 14) rebuilds a week around its locked sessions (12.1) |
| R58 | A week whose methodology file is gone or has another hash than the one it was made with cannot be edited (`FILE_CHANGED`, 12.1), and once it has begun it cannot be generated again either (`ALREADY_BEGUN`, 10.2). Found in step 11 of stage 3 | A changed file installed, such as a number corrected after a review (R9), leaves the running week as it was made: none of its sessions can be moved, skipped or deleted until the week is over | Open. A week not yet begun can be generated again with the file installed now. Whether an edit may judge a week against the file installed now, or an earlier file be kept beside it, is not decided |
| R59 | The preview projects fitness, fatigue and form on the week's Sunday by stepping planned load over all seven days from the day before the week, whatever of the week was already done (12.1, a ruling of step 11 of stage 3). Found in step 11 of stage 3 | In a week under way the figures are those of the plan, not of the training done in its first days: a session missed, or done harder than planned, on a day gone by does not show in them | Open. The token leaves the training done out, so reading the series up to its last day for the days already done, as Generate's fitness does for the days before the week, would not by itself refuse an apply |
| R60 | Generate again replaces a week whose edits are not locked: a skipped or a deleted session is not locked, and neither is a session unlocked after it was changed (10.2, "An edited week"; 12.1). Found while writing the documents of step 11 of stage 3 | A week replaced after a skip or a delete has the session back in the new plan; the edit stays only in the earlier plan and its `plan_change` rows, which no screen shows yet | Decided by the athlete on 2026-12-08, with the plan of step 12 of stage 3: a skip or a delete still does not lock, and the question before a week is replaced says, when the week Generate makes was changed by hand (`next.edited`), "This week holds changes made by hand. Replacing it drops them." (4.2). Since that step Generate again of an edited week makes it anew even from the same inputs (10.2). Still open: the edits a replace drops stay only in the earlier plan and its `plan_change` rows; since step 13 of stage 3 they can be read in the week's history, under the earlier plan, but not reverted (4.2, "The history as built"; decided by the athlete on 2026-12-08, step 13 of stage 3); and whether `RegenerateWeek` (step 14) keeps a week's skips and deletes as it keeps its locked sessions |
| R61 | The copy of a plan's inputs names the week before by its plan and its place in the cycle, not by its sessions, and since step 11 of stage 3 that plan's sessions change in place (10.2, "The place in the cycle"). Found while writing the documents of step 11 of stage 3 | Once the next week is generated, an edit of the week before that changes neither the fitness nor the reference load of the next week's copy (a session's start moved on its own day, or a session replaced by one of the same planned load on its day) leaves that week's Generate the same plan: it answers the stored week, made and checked against the week before as it was, and writes nothing, so the checks that look back across the two weeks (`W-SPACING`, `W-HARDROW`, `W-CROSS`, 11.1) are not made again | Open. A preview of a change to the next week checks it against the week before as it stands now (12.1). The copy could name the week before's newest change as well as its plan |
| R62 | A brief's split steers only the easy training. The key sessions asked stay, and the walk of the easy training stops at the first state over the week's bounds (10.2, "The week brief as built"). Found in the week brief of stage 3 | A split far from the default can leave a sport with no easy session and the week lighter than it could be. The hand-worked case of `tests/planner/test_week_brief.py` with a split of 30% bike, 50% run and 20% swim plans no easy ride at all and 100 minutes of easy training where the top was 150, against 150 with no split | Open. What would settle it: the athlete looking at such weeks and deciding whether the split should bend once a sport cannot grow, as the sports' windows do when one is full (10.2), or the walk should go on past a state over the bounds |
| R63 | What a brief does not reach. A week that has begun, or holds a locked session, is not made again from a changed brief (`ALREADY_BEGUN`, `HOLDS_LOCKED`, R57); the sports by day bind Generate and not an edit by hand, which is judged against the real windows (12.1); and a brief cannot close a day. Found in the week brief of stage 3 | A brief changed for a week under way, or for one edited by hand, changes nothing until the athlete unlocks its sessions or the week ends; an edit can put a session on a day the brief kept free of its sport; to keep a day free of every sport the athlete sets a single day on Settings (3.3) | Open. `RegenerateWeek` (step 14) rebuilds a week around its locked sessions; whether it reads the week's brief is that step's to decide |
| R64 | A plan stored before the week brief for an athlete with a brick day has no `bricks_asked` in its copy of the inputs (10.2). Found in the week brief of stage 3 | The first Generate again of that week compares different though no input changed, and asks to replace it (or is refused as begun) | Open, harmless: once for each such week, and none for an athlete with no brick day |
| R65 | The numbers the week brief put in code from no published source, defaults the athlete has not reviewed beyond approving the plan (R9): the split's step of 5% and least of 10%; the bricks' default cadence, every second week and none in the first; the tie rule of `on_the_steps`, the first in the order bike, run, swim; and the 500 characters of a brief's reason. A long session asked is called `long` only with two easy sessions of its sport, so `long_planned` reads the first slot's session instead (10.2). Found in the week brief of stage 3 | A brief's form starts from and allows numbers no source backs; a week's only easy ride of the length asked shows as `fill` | Open, each a default until reviewed. Also open and small, found when the screens were looked at, beside R45: after "Replace it" is refused, the focus is not put back on a control, as it was not before the brief for a 409 (4.2) |
| R66 | The coach's model API is paid, from the athlete's own credits, by the token, and the provider has rate limits of its own (1.4, D10). Found in step C1 of the coach | A long conversation, a load history read often, or many turns cost more than the athlete expects; a rate limit stops a turn | Bounded in the application: at most `COACH_TURNS_PER_DAY` turns a day (50), `COACH_TOOL_ROUNDS` tool rounds a turn (8), `COACH_TURN_SECONDS` a request (90) and `COACH_MAX_OUTPUT_TOKENS` an answer (16000), each a setting (5.6, 15.5); a turn sent again after it finished asks nothing (15.5). The stable prompt and the tools are cached, but the cache lives five minutes, so after a longer pause the next request pays for them again once (left as it is, a ruling of step C1). Every call's token counts are stored, and `GET /coach` says the day's turns (16). Outside the application, the spend limit the athlete can set on the key in Anthropic's console (README). A rate limit is said in its fixed sentence with the wait (15.5). Since step C2 the Coach section of Settings shows the day's turns out of the ceiling (4.4), and a turn on a methodology with coach notes is sent them too (R88). Open: no screen shows the tokens, which step C2 left out |
| R67 | The number check is a net, not a proof (15.2, 15.4). Found in step C1 of the coach | A wrong number that happens to equal a number shown, such as a difference worked out from two numbers and found elsewhere, passes; a small whole number is supported by every value within a half of it; a number written in words, or after a word, is not read; the text kept from a turn that did not finish is not checked | Open. The prompt tells the coach to work out no number, and the check flags what it can; the athlete decided on 2026-12-08 that a flagged reply is shown with a warning, not hidden or regenerated. Changing what the check accepts changes that promise, and its rules are pinned by tests |
| R68 | Training data leaves the application for a third party: each turn sends the athlete's messages and what the coach's tools read to Anthropic (15.5). Found in step C1 of the coach | The athlete's training, thresholds and plan, the reason given in a week's brief, the names of activities and devices, and the event, are read by a service outside the application | By the athlete's choice: nothing is sent until a provider and its key are set, and only when the athlete sends a message (5.6, 15). What is sent, and what never is (streams, positions, the athlete's name, Intervals.icu's ids, the password; sleep, HRV, resting heart rate and the heart-rate weighting are not read at all), is listed by `GET /coach`, which the Coach section of Settings shows since step C2 (4.4), and in the README (15.3, 15.5). The coach notes sent since step C2 are public text of the application and hold nothing of the athlete, and the list says so. A new field of a tool is a new thing sent, and the list names each tool (16) |
| R69 | How long the free host lets a request run, and whether its proxies pass server-sent events on at once, are not known, and the coach's turn is the application's first request meant to last (5.4, 7.2). Found in step C1 of the coach | The host could cut a turn, or hold its events and deliver the reply at once at the end | Open, **Verify** in 7.2. Step C2 of the coach built the panel without settling it: the athlete's own first turns on the deployed service after step C2 settle it, of which they report whether the text arrived in pieces or at once, whether a long answer finished, and any sentence the panel showed, and a documents follow-up records them (decided by the athlete on 2026-12-08; R90). No check run from Compose reaches the host. Meanwhile the stream sends a keep-alive after every 10 seconds of silence and says `X-Accel-Buffering: no`, the turn's time is a setting, and a turn the host cuts is continued by the same message sent again, losing what was not stored (15.5). Events held would still bring the whole reply at the end; the fix would be in the response's headers |
| R70 | While the model thinks with nothing to show, the provider's library passes no event on, so a stop and the time bound take effect only at its next event (15.5). Found in step C1 of the coach | After Stop or a closed tab the conversation stays taken until then: in the worst case, a provider that sends nothing, about three times `COACH_TURN_SECONDS` and the library's pauses, about four and a half minutes with the defaults. A new message or a delete meanwhile is refused with "The coach is still answering in this conversation" | Open, **Verify** in 15.5: the check's second question, built in step C2 and not yet run for real, measures the longest silence of each call against the keep-alive of 10 seconds, on the athlete's yes for that run; the athlete's first turns show it in use. Meanwhile the panel reads the conversation again for about fifteen seconds after Stop and then shows the turn as stored (4.6, R89). If it is long, either ask the provider for summarized thinking, so deltas flow, or have the screen wait and try again |
| R71 | One turn at a time per conversation is held by a lock in the process's memory (`CoachTurns`), which rests on the service being one process (5.4, 15.5). Found in step C1 of the coach | With several workers or instances, two turns could run in one conversation at once | The production image starts one uvicorn without `--workers`, and a test reads the Dockerfile's command and fails if it names them. The message's number, taken once in a conversation, makes a second writer fail rather than interleave (6). A lock every process sees would be needed before more than one runs |
| R72 | A request binds each thinking block to the prompt, the tools and every message before it, and a deploy that changes the prompt or the tools changes that history for every older conversation (15.5). Since step C2 so does a change of the coach notes, and the athlete choosing another methodology in the middle of a conversation (15.4, R88). Found in step C1 of the coach | An older conversation continued after such a deploy loses its earlier thinking blocks: Anthropic's API drops them, as the request asks, instead of failing; the model then reasons on without its earlier reasoning | Open, by design (a ruling of step C1): the adapter logs how many blocks were dropped, by reason. The requests are append-only, so nothing else of a conversation changes |
| R73 | A conversation is pinned to the provider and the model that started it (6). Found in step C1 of the coach | After `COACH_MODEL` or `COACH_PROVIDER` changes, an older conversation cannot be continued: a message to it is refused with "This conversation was started with another model. Start a new one." | Open, by design: its assistant messages keep the provider's own form, which only that provider takes back. The conversation can still be read and deleted |
| R74 | The adapter's request is built from Anthropic's documentation and the installed library's types, and no real call had confirmed it when this was found (15.5). Found in step C1 of the coach | If the API refuses a part of the request (the model id, the effort, strict tools whose schemas carry `format`, the binding control or the fallback with their betas, the cache marks, or an answer sent back with its thinking blocks), every turn fails with "The model provider could not be reached" | Open in part. The one real call of 2026-12-08 (15.5) showed the request accepted: the model id, the effort, strict tools with `format`, the binding control and the fallback with their betas, the cache marks, and an answer sent back in its `native` form with its tool call answered. Still open, **Verify** in 15.5: an answer sent back with thinking blocks in it, which the check's second question settles (built in step C2, it counts the thinking blocks of its first answer and says whether that answer was accepted when sent back, and is run only on the athlete's yes for that run; not run when step C2 was written); whether the real instructions with coach notes are accepted and cached, which the same question shows; and which model a fallback's answer names, which no check can provoke and a real turn may show |
| R75 | The order of a file's key templates decides which sessions a week takes: the week builder takes each sport's key templates in turn in the file's order (`key_cycle`, `_first_after`, 10.2), so a file's order is part of its behaviour, not of its layout (9.2). Found in step 18 of stage 3 (9.6) | Reordering a file's templates, or adding one, can leave weeks of threshold sessions only or of high sessions only: with three templates a sport, half the cyclist's weeks on Pyramidal held threshold sessions only and the triathlete's recovery weeks two high sessions; with the run's two the other way round, four of the triathlete's twelve weeks lose one or the other. In the triathlete's plan on Pyramidal, the four weeks that pair the bike's VO2max intervals with the CSS hundreds at their first level hold a little less moderate than high time (for example 2.2% against 2.5%), because the CSS hundreds at their first level are 14 minutes of work; across the plan moderate is above high | Open. For Pyramidal the order is held by a test on the reference triathlete: every week of two key sessions holds one threshold and one high session (`backend/tests/planner/test_pyramidal_weeks.py`), and the file says so at its top. A file written later must be checked the same way; the builder does not choose templates by zone |
| R76 | Short weeks on Pyramidal. A week under 4 hours that holds a single threshold session is about 40% moderate, above the band's 20%, and passes only through the short week's tolerance of 15 minutes (11.1); a swim-only taper week of about 48 minutes with the CSS hundreds is refused by `W-DIST`. Found in step 18 of stage 3 (9.6) | A short week's shares can stand far from the file's targets and still pass; a very short swim-only taper week is refused (11 of 2,000 drawn weeks in the measurement of 2026-12-08), so Generate refuses that week | Open. On drawn weeks the file was refused by `W-DIST` about as often as the Polarized file (24 against 23 of 2,000 chained draws). Whether such weeks need a rule of their own is the athlete's to decide |
| R80 | A week's warnings are the violations stored with its newest change, and are not judged again when read (`warnings`, 12.3, a ruling approved with the plan of step 12 of stage 3). Found in step 12 of stage 3 | A warning can be older than what it judges: a window, an input that is not a threshold, or the training done can have changed since the change was stored, so a rule shown broken may hold by now and one broken by now is not shown. A week never changed shows no warning at all, though it may break a rule by now. The made-up week of the route tests breaks `W-RAMP` before any edit | Open. The preview of a change judges the week afresh, and its "Rules broken now" says what the week breaks as it stands (4.2, 12.2). Since step 13 of stage 3 a revert is a change and stores the violations after it, so a week whose every change was undone shows those of its last revert (R103) |
| R81 | "Remove this week" deletes only the sessions of days from today on: those of days that have passed stay, and the question says so (decided by the athlete on 2026-12-08, step 12 of stage 3). A week under way that was removed cannot be generated again (`ALREADY_BEGUN`, 10.2). Found in step 12 of stage 3 | The rest of a week under way that was removed stays empty unless the athlete fills it by hand: the screen says "This week has begun, so it cannot be generated again. Add sessions by hand." (4.2) | Open, with step 14: `RegenerateWeek` would make the rest of such a week again. A week not yet begun that was removed is generated again from the same inputs (10.2, "An edited week") |
| R82 | An edited week whose inputs are unchanged and that holds a locked session now answers `HOLDS_LOCKED` to Generate again, where before step 12 of stage 3 it answered its stored plan (10.2, "An edited week"). Found in step 12 of stage 3 | Generate again of such a week, with or without `replace`, is refused with "That week holds a locked session. Unlock it before the week is generated again" where it answered the week as it stood and wrote nothing | Open, with step 14: unlock every locked session first, or wait for `RegenerateWeek`, which keeps locked sessions (R57). The answer that writes nothing stays for a week not edited, a lock alone included |
| R83 | The editor offers an easy session's lengths five minutes apart, from its template's least rounded up to its most rounded down on the week builder's step (`lengths_of`, 12.3), and types none, though a command takes any whole number of minutes (12.1). Found in step 12 of stage 3 | A length between two steps, or outside the template's bounds, cannot be set from the screen, though the server would take it | Open, a default no source backs (R9): the step of five minutes is the week builder's own (`STEP`), and offering the lengths with none typed is a ruling approved with the plan of step 12 of stage 3 |
| R84 | Small things of the editor, left as they are. Found in step 12 of stage 3 | Every 409 of an apply offers "Preview again", because `ApiError` carries no code that tells "no longer as previewed" from the others; a "Change" button's accessible name says the session's weekday and not its date, so this week's and next week's buttons can share a name, told apart by their week's heading; the link from a session's page to Planning ("Change it on Planning") carries no scene in the mock | Open, harmless: after another 409 the next preview refuses with the right sentence; the headings and the sections of the weeks set the two names apart; a scene is added to the address by hand |
| R85 | The coach notes are prose, and the code checks their form, their citations' ids and their numbers, not their truth (9.2). Found in step C2 of the coach | A sentence that says more than its source reaches the athlete with a citation behind it, and the coach repeats it as the method's own account. A small number of the notes is supported by any equal number of `get_methodology`'s answer, whatever it measures, and the year of a citation supports that year anywhere in a reply (15.4) | By the process, not the code: the notes are written from the file's sources with a log of how far each was read; checked claim by claim against the sources by an independent reader who has not seen that log; and reviewed and accepted by the athlete, whose acceptance and its day are the notes' first line, without which they do not load. A statement that rests only on an abstract, or on no published source, says so, and the prompt keeps that caution (15.4). Open |
| R86 | The coach notes are not part of the methodology file's hash (9.2). Found in step C2 of the coach | Notes changed in a deploy change what the coach says about a methodology while every plan's file, hash and version stay as they were, so nothing on the plan's side shows that the account changed | By design, so that a change of notes costs no stored plan its file (R58). A changed notes file is reviewed and accepted again, and its first line carries the new day; it is a file of the public repository, changed only by a merge to `main` |
| R87 | A source's id is worked out per file, and a stored reply cites by the ids of the methodology chosen when it was written (9.2). Found in step C2 of the coach | After the athlete chooses another methodology, or a file's sources change, the same id may name another work, or none, in what the coach now reads; an earlier reply in the conversation then points at the wrong work if read by its id | Narrowed: the prompt tells the coach to name a source's author and year to the athlete and never its id, so the ids stay between the notes and the coach (15.4). The ids of both installed files are pinned by a test, so a change shows which ids moved. Open for the coach's own earlier text, which a later turn reads |
| R88 | The instructions with coach notes are about twice as long as the prompt alone, and go with every turn (15.4). Measured in step C2: the prompt is 2,300 words since the week editor was merged in, and the notes may be up to 2,500 more, beside the heading; with the Polarized notes, of 2,131 words, the instructions are 4,438. Found in step C2 of the coach | Every turn on a methodology with notes costs more input; and when the athlete changes the methodology in the middle of a conversation, the next request's instructions differ, so the provider's cache is lost once and every earlier thinking block is dropped (R72) | Bounded: the notes' ceiling of 2,500 words, which a test holds (decided by the athlete on 2026-12-08); the instructions are the same bytes for the same notes, so the cache holds between turns on one methodology within its five minutes (R66). The real tokens of the instructions with notes are printed by the check's second question, not run when step C2 was written (15.5). Open |
| R89 | While a turn runs the panel shows a view built from the stream, and the conversation as stored is the truth (4.6). After Stop the server stores the stop only at the model's next event (R70), so the panel reads the conversation again for about fifteen seconds (`READS_AFTER_STOP_MS`, waits of 1 to 5 seconds) and then shows the turn as the server has it. Found in step C2 of the coach | When the stop is stored later than that, the turn is shown unfinished, with Try again, until the conversation is read again; a Try again or a new message meanwhile may be refused with "The coach is still answering in this conversation". A view and the stored turn could differ in what they show while the turn runs | The view is in the stored turn's order, so replacing it moves nothing (a ruling of the checker after looking at the mock), and every turn's end reads the stored conversation again. Open: the real length of the silence is the Verify of R70 |
| R90 | The panel was looked at only on the mock (`pnpm dev:mock`), with an invented stream, and the tests have no layout (4.6). Found in step C2 of the coach | The first real turns are the first time a real stream, through the host's proxies, reaches the panel: events held, a cut, a long silence or a long reply may show faults the mock did not (R69, R70) | The athlete's own first turns on the deployed service, and their three reports, which a documents follow-up records (7.2, decided by the athlete on 2026-12-08). The mock plays each way a turn can go, chosen by a word of the message, and the stream's parser is tested on chunks cut anywhere. Open |
| R101 | Reverting an older change sets every session of it back to how it was before that change, so what later changes did to those same sessions is lost with it (decided by the athlete on 2026-12-08, step 13 of stage 3; 12.4). Found in step 13 of stage 3 | A revert of an older change can undo more than that change: the later work on its sessions | Open, accepted: the entry says so beside its Revert, "A later change also changed these sessions. Reverting this one sets them back to how they were before it, so that later change to them is lost too." (`changed_later`, 4.2), and the preview shows the week now and after like any change before anything is applied |
| R102 | A change that reaches a day that has passed is never reverted, whole: not when a session it would set is on such a day, nor when it would be put back on one (decided by the athlete on 2026-12-08, step 13 of stage 3; `past_change`, 12.4). Found in step 13 of stage 3 | Once a day of a change has passed, none of it can be undone, its sessions still ahead included; they are changed by hand one command at a time | Open, accepted: the entry says why, "A change that reaches a day that has passed is not reverted." (4.2) |
| R103 | After every change of a week is undone the week shows the warnings stored with the last revert, where a week never changed shows none (R80); and a week whose added session was reverted still counts as changed by hand, the row staying deleted and `manual` (12.4, "Undo as built"). Found in step 13 of stage 3 | Such a week says "This week was changed by hand." and may list rules it breaks though it holds what Generate made; Generate again makes it anew rather than answering the stored plan, and a skip or a move undone does not have that effect | Open, harmless: the warnings are true of the week as the revert stored it, and a week made anew from the same inputs is the week Generate made. A test holds that the added session's week stays edited (`tests/editing/test_store.py`) |
| R104 | The history is on Planning alone, so only this week's and next week's is shown; an older week's stays stored and unshown, though `GET /changes` answers any generated week (4.2, 16). Found in step 13 of stage 3 | The changes of an older week cannot be read on a screen, nor reverted, which their days having passed would refuse anyway (R102) | Open: a place for an older week's history, the Calendar's week or a planned session's page, is for a later step |
| R105 | A change made by hand stores no reason, so the history says no "why" and names no one, the athlete being the only actor yet (4.2, 12.4); and small things of the History, left as they are. Found in step 13 of stage 3 | The impact panel stands under the whole open History, so after Undo on a long list it is far below the button pressed; an entry that is reverted and already as it was says both "Reverted" and "The sessions of that change are already as they were before it."; a session of the history carries no "Breaks a rule" mark and no brick's place, the entry listing its rules, where the plan said "as the impact panel shows a session" (12.4); the mock's scene `history` is invented to show every state at once, and two of its entries are states the server would not give that week together (a refusal over a day that has passed on a day still ahead, and a later change on an add whose session is again as the add left it), while an apply in the mock refuses only an unknown change; the history's instants are written in the viewer's own time zone, not the athlete's calendar's as the plan said (12.4) | Open, harmless: the focus goes to the impact panel, which brings it into view; both statements are true; the rules broken are listed on the entry; the server's own states are held by tests; the two zones are the same unless the athlete looks from a device set to another. A reason comes with the engine's and the chat's changes, or when the athlete asks for one |

---

## Appendix A. Glossary

| Term | Meaning |
|---|---|
| **FTP** | Functional threshold power: the highest power sustainable for about an hour. Anchor for bike targets |
| **Threshold pace** | Run pace sustainable for about an hour. Anchor for run targets |
| **CSS** | Critical swim speed, from a 400 m and a 200 m test. Anchor for swim targets |
| **LTHR** | Heart rate at the lactate threshold |
| **Normalized power** | Power average weighted toward hard efforts (30-second smoothing, fourth-power mean) |
| **Load** | One number per session; one hour at threshold scores 100. Intervals.icu calls it training load |
| **Fitness** | 42-day exponentially weighted average of daily load |
| **Fatigue** | 7-day exponentially weighted average of daily load |
| **Form** | Fitness minus fatigue |
| **Ramp** | Change in fitness over seven days |
| **Three-zone model** | Low, moderate and high intensity, split at the two physiological thresholds |
| **Key session** | A session whose main set is in the moderate or high zone |
| **Fill session** | A low-intensity session that completes the week's volume |
| **Brick** | Two or three sessions of different sports done back to back, each leg starting when the one before it ends, in race order: bike then run, swim then bike, swim then run, or swim then bike then run (3.4) |
| **Template** | A parametrized session defined in a methodology file |
| **Level** | A step on a template's progression ladder. A key session takes the level its template was last planned at, else its first, unless the week's brief sets one (9.4, 10.2) |
| **Week brief** | What the athlete may set for the one week Generate makes, each field optional and checked against limits the code works out: the load, the split by sport, the bricks, the sports of each day, the key sessions and their levels, and each long session's length. Targets and steps stay the code's (D1; 10.2, "The week brief as built"; 4.2) |
| **Primitive** | A named, tested Python function that a methodology file can refer to |
| **Invariant** | A check a plan must satisfy |
| **Command** | The only way to change a plan's sessions by hand; previewable and recorded. Ten are built since step 11 of stage 3, on the server, and an eleventh, the revert of a stored change, since step 13, which is how a change is undone (12.1, 12.4) |
| **Change** | A list of commands applied in order to the sessions of a generated week, recorded as one `plan_change` row (12.1, 6) |
| **Locked session** | A session the engine will not change. A session changed by hand is locked; until step 14 Generate again refuses a week that holds one (12.1, 10.2) |
| **Skipped session** | A planned session kept and marked as not to be done: it is listed, adds nothing to its week and is not published (12.1, 14.2) |
| **Readiness** | Green, amber or red, from HRV, resting HR and sleep |
| **Coach** | The conversation layer of chapter 15: a model that reads the athlete's data through tools and explains it. Since step C1 of the coach it reads and explains, and changes nothing (15.1) |
| **Conversation** | The athlete's exchange with the coach, kept as numbered messages and pinned to the provider and model that started it (6, 15.5) |
| **Turn** | One message of the athlete and everything the coach does to answer it, up to its end; at most `COACH_TURNS_PER_DAY` a day (15.5) |
| **Tool round** | One answer of the model that asks for tools, and the results of those tools sent back; at most `COACH_TOOL_ROUNDS` in a turn (15.5) |
| **Unsupported number** | A number in the coach's reply that nothing the model was shown supports, by the rules of the number check; the reply is shown with a warning (15.2, 15.4) |
| **Stand-in provider** | The made-up model provider the tests talk to; no test, check or CI run reaches a real model (15.5) |

## Appendix B. References

Checked on 2026-11-29.

**Intervals.icu**

- API access, authentication and rate limits: <https://forum.intervals.icu/t/api-access-to-intervals-icu/609>
- API integration cookbook (activities, wellness, webhooks): <https://forum.intervals.icu/t/intervals-icu-api-integration-cookbook/80090>
- Uploading planned workouts (events, upsert, delete): <https://forum.intervals.icu/t/uploading-planned-workouts-to-intervals-icu/63624>
- Workout builder syntax quick guide: <https://forum.intervals.icu/t/workout-builder-syntax-quick-guide/123701>
- Upload planned workouts to Garmin Connect: <https://forum.intervals.icu/t/upload-planned-workouts-to-garmin-connect/1521>
- Export the calendar to external calendars: <https://forum.intervals.icu/t/export-your-intervals-icu-calendar/576>
- Google Calendar export behavior: <https://forum.intervals.icu/t/google-calendar-integration/667>
- Duplicate handling between Garmin Connect and Strava, and between direct connections (checked on 2026-11-30 and again on 2026-12-01): <https://forum.intervals.icu/t/garmin-connect-strava-duplicate-handling/2325>
- FAQ, kept by the community, on duplicates from several sources (checked on 2026-11-30 and again on 2026-12-01): <https://forum.intervals.icu/t/intervals-icu-faq/123707>
- Webhooks need an OAuth application; a webhook for API-key users is only being considered (checked on 2026-11-30): <https://forum.intervals.icu/t/132953>
- OAuth support, with the online application form since 2026-08-28 (checked on 2026-11-30): <https://forum.intervals.icu/t/2759>
- Garmin data through the API, in the first post of the API access topic above (checked on 2026-11-30)
- API reference: <https://intervals.icu/api-docs.html>
- OpenAPI document behind that reference: <https://intervals.icu/api/v1/docs>

**GitHub Actions** (checked on 2026-12-01)

- Scheduled workflows disabled after 60 days without activity: <https://docs.github.com/en/actions/how-tos/manage-workflow-runs/disable-and-enable-workflows>
- The `schedule` event (delays, dropped runs, default branch): <https://docs.github.com/en/actions/reference/workflows-and-actions/events-that-trigger-workflows#schedule>
- Workflow syntax, `on.schedule` (shortest interval, `timezone`): <https://docs.github.com/en/actions/reference/workflows-and-actions/workflow-syntax#onschedule>
- Billing (standard runners are free for public repositories): <https://docs.github.com/en/billing/concepts/product-billing/github-actions>
- Secrets are redacted in logs: <https://docs.github.com/en/actions/concepts/security/secrets>
- Secrets are not passed to a workflow started from a fork: <https://docs.github.com/en/actions/how-tos/write-workflows/choose-what-workflows-do/use-secrets>
- Notifications for workflow runs (who hears of a failed scheduled run): <https://docs.github.com/en/actions/concepts/workflows-and-actions/notifications-for-workflow-runs>

**Hosting, provider pages** (checked on 2026-11-30)

- Render free instances: <https://render.com/docs/free>
- Render pricing: <https://render.com/pricing>
- Render Blueprint reference: <https://render.com/docs/blueprint-spec>
- Render deploys and pre-deploy command: <https://render.com/docs/deploys>
- Render health checks: <https://render.com/docs/health-checks>
- Render cron jobs, which have no free plan (checked on 2026-12-01): <https://render.com/docs/cronjobs>
- Render web services (port, TLS): <https://render.com/docs/web-services>
- Neon pricing: <https://neon.com/pricing>
- Neon plans: <https://neon.com/docs/introduction/plans>
- Neon scale to zero: <https://neon.com/docs/introduction/scale-to-zero>
- Neon connection pooling: <https://neon.com/docs/connect/connection-pooling>

**Hosting free tiers** (third-party comparisons; used only for providers not chosen)

- <https://flaviocopes.com/hosting-free-tiers/>
- <https://gregale.dev/articles/free-backend-hosting-tiers-compared>
- <https://snapdeploy.dev/blog/free-cloud-deployment-platforms-2026-comparison>

**Google OAuth**

- App audience and publishing status: <https://support.google.com/cloud/answer/15549945>
