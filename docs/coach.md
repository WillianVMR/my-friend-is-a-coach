# The coach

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
is connected, the provider and the model, the turns of the day, and, once you open
the list, what talking to it sends. When the chosen methodology has coach notes, prose written from its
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
Generate makes now or for the week under way: a whole week, or a change of some of
its sessions. The engine
turns them into watts, paces and beats, works out every load and total, and checks
the week, storing nothing. Only what cannot exist is refused; every rule the week
breaks is a warning, listed on the card. The card shows the coach's reason, the
sessions it takes away, the week it makes with each written session's purpose and
steps, and the rules it breaks. **Use this week** writes it into the week as one
change, which the History calls "Used the coach's sessions" and which Undo takes
back; it is refused if the week changed since the draft. A session the coach wrote
says "Written by the coach"; to change its length or level, ask the coach.

Since step 9 of stage 4 it can draft a change of a generated week with the editor's
own commands when you ask in plain words, "move Thursday's intervals to Saturday"
for one (spec 15): one to eight of the ten that change sessions, move, swap,
replace, resize, change the level, skip, delete, lock, unlock and add, applied in
order, with its reason. The editor applies them in memory and previews them as it
previews a change by hand, storing nothing, so the card under the reply shows the
week before and after, its figures, its zones and the rules it breaks as Planning's
preview does. **Apply this change** on the card makes it one change, which the
History says the coach drafted, with its reason, and which is undone as any change.
It is refused if a newer draft replaced it, if the week changed since the draft, or
if it names a session trained since. A revert, Make again and Apply thresholds stay
buttons on Planning. A draft of sessions never removes a session already trained,
and a draft of a change never names one.

Since step 10 of stage 4 it reads what was done against what was planned, copied
from the screens' own answers and worked out by none of its own (spec 13.1, 8.7,
13.3). Reading a week, it gets each planned session's class and the activity that
carried it out, each activity's session or that nothing planned it, and, for the
week that holds today, your readiness: its verdict, the day judged, its sentence,
its label and which signals are flagged, never a value. Reading a planned session,
it gets what was done against it, with a key session's work in its target range
and its heart rate ceiling, or that it was missed; reading an activity, the session
it carried out. A twelfth tool, `get_adaptation_report`, reads a stored weekly
report, the newest or that of a week named by its Monday. Its instructions say to
sum a report up from its content alone, each change with its rule's sentence and no
number or cause of its own, and that readiness is decision support, not a medical
judgment, and changes nothing by itself. The coach writes no report and generates
no week.

Since 2026-12-29, reading an activity also gives it what you said of the workout under
**How it went** on its page (spec 4.1, 15.3): the effort, how it felt and the reasons
you ticked. Its instructions say to take it as your own word on that one workout and
not a measurement, to ask rather than guess what lies behind a reason, and never to
read an illness or an injury out of it. What you logged as taken is not given to it.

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

**What leaves the application.** Each turn sends Anthropic what this list says,
word for word as `GET /api/v1/coach` gives it (`sent_to_provider` in
`backend/app/api/coach.py`) and the Coach section of Settings shows it, under "What
talking to the coach sends". With every
turn:

- Your messages to the coach, its earlier replies in the same conversation, and the
  day the conversation started.
- The coach's instructions, with the coach notes of the methodology you chose, which
  are public text of the application and hold nothing about you.

When the coach reads it, one sentence per tool:

- When the coach reads where you stand: today's date, the sports you practice, your
  thresholds in force with their first day and source, your fitness, fatigue, form and
  ramp, the methodology you chose, every event in force with its name, day,
  discipline, priority, a B event's lighter days, a triathlon's format and legs,
  distance and duration, and which A event the plan aims at, and every marker goal in
  force with its threshold and sport, its test week, focus block and target, whether
  you reached it, whether you practice its sport and whether the plan reads it.
- When it reads a week: the planned sessions with their titles, times, lengths and
  loads, the activities done with their names, lengths, distances and loads, the
  week's sums, whether a generated week was changed by hand and the rules it breaks,
  each planned session's place in a double threshold day, who made it as it stands and
  whether the coach wrote it, each planned session's class and the activity that
  carried it out, each activity's session or that nothing planned it, and in the week
  that holds today your readiness: its verdict, the day judged, its sentence and which
  of sleep, HRV and resting heart rate are flagged, never their values.
- When it reads a planned session: its title, day, steps and targets, the heart rate
  ceiling of a step that has one, its template and level, its place in a double
  threshold day, why it was planned, whether the coach wrote it and the purpose it
  gave, the thresholds it was made with, the run's LTHR among them when the plan read
  it, and what was done against it: the activity that carried it out with its name,
  length and load, its time and load against the session's and its class, and for a
  key session how much of its work was in, below and above its target range and
  whether your heart rate went over its ceiling, or that it was missed.
- When it reads your plan: its phases, each week's kind and target load, your event's
  name and day, the other events it read and those of its generated week with their
  days, priorities and lighter days, what the plan was made from, your own split if it
  was made with one, whether your event changed since, the brief its generated week
  was made with, who filled it and the reason given, the double threshold days you
  wished of that week that it does not hold, the sport of a marker goal's focus on a
  phase and on that week, whether it is the goal's test week with the test planned or
  left out, and whether the week Generate makes now is planned and changed by hand.
- When it reads an activity: its name, device, lengths, distance, average heart rate
  and power, its loads and the thresholds behind them, its copies, what you said of the
  workout in its check-in (the effort, how it felt and the reasons you ticked), and the
  planned session it carried out with its title, length, load and class, or that nothing
  planned it.
- When it reads a weekly adaptation report: the week judged, its load against its
  target, each planned session with its title, length, load and class and the activity
  that carried it out, the activities nothing planned, the changes for the next week
  each with its rule's sentence, the FTP, threshold pace and CSS proposals that stand,
  and the level of each key template, with whether each session of its run counted and
  why, a session you rated 9 or 10 for effort among them, and never the effort, how it
  felt or the reasons themselves.
- When it reads your training load: the daily load, fitness, fatigue, form and ramp of
  a period of at most 180 days.
- When it reads the methodology: the chosen methodology's file, with what it is meant
  for, its phases, distribution, templates with the distance each is for and whether
  it is its sport's long session, double threshold days, rules and sources.
- When it reads what a week's brief may set: the week Generate makes now with its
  phase, kind, planned days and sports, the load the methodology fills, the most it
  would ask and what becomes of a load above it, the shares the week aims at with no
  brief and whether they are your own split or the default, each planned day's hours
  you can train and the sports each allows, and the splits, bricks, sports by day, key
  sessions and long sessions a brief may choose from, with what the week holds in each
  with no brief.
- When it reads an event's race day: the event's name, day, priority, discipline and
  format, each leg's range in beats per minute, power or pace worked out from your
  thresholds in force today, a run's heart rate ceiling, a swim's and a run's times, the
  thresholds not set, and the warm-ups.
- When it drafts a week's brief: the parts it chose with its reason, and the week the
  engine builds from them, with each session's day, time, title, length and load, each
  session's place in a double threshold day and the double threshold days you wished
  that it does not hold, the rules the week breaks, and whether generating it would
  replace a week planned or changed by hand. Nothing is stored until you generate the
  week.
- When it writes sessions of a week: the sessions it wrote with their titles, purposes
  and steps, and its reason, and the week as they would leave it, with each session's
  day, time, title, length, load, steps and targets in watts, beats per minute or pace
  worked out from your thresholds, the sessions it removes, the week's sums and the
  rules it breaks. Nothing is stored until you use the draft.
- When it drafts a change of a week through the editor: the commands it chose with its
  reason, and the week before and after them, with each session's day, time, title,
  length and load, the week's sums, fitness, fatigue and form, and the rules it
  breaks. Nothing is stored until you apply the change.

And:

- Never sent: activity streams, GPS positions, your name, Intervals.icu's ids, your
  password or your Intervals.icu API key.
- Never sent: the values of your sleep, HRV and resting heart rate; only the readiness
  verdict worked out from them, and which of them are flagged, is sent.
- Never sent: what you logged as taken during a workout and how your gut felt, and when
  you answered its check-in.
- Not read at all yet: your heart-rate weighting.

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

Four options ask another question in place of the second and the third, after the
first held, each with made-up data, and print counts and yes or no as above:
`--sessions` asks for the sessions of a made-up week, then a change of a session of
a made-up week under way (step C4 of the coach); `--changes` asks "Move Thursday's
intervals to Saturday." of a made-up week and holds when the coach's draft moves
that session, among the rest (step 9 of stage 4); `--report` asks "How did last week go?" with a
made-up weekly report and holds when the coach read it, among the rest (step 10 of stage 4);
`--activity` asks "How did this one go, and how did I feel?" of a made-up ride attached to
the message and holds when the coach read it, among the rest. The exit status is the same.

**Looking at the panel without a provider.** The mock (`pnpm dev:mock`, in [Development](development.md#looking-at-the-screens-without-real-data)) plays
the coach with invented conversations and a scripted stream, connected by default;
<http://localhost:5174/calendar?coach=off> shows it not connected. A word in a
message chooses how its turn goes. The words are looked for in the order of the
table, and the first found chooses; a word of a change, or `started`, asked in a
scene whose plan does not hold that week, is answered that the week is not planned:

| Word               | What the turn does                                                          |
| ------------------ | --------------------------------------------------------------------------- |
| `refuse`           | Refused before any stream, as when a turn still runs; nothing is stored     |
| `ceiling`          | The day's ceiling; nothing is stored                                        |
| `move refused`     | A draft of a change whose use is refused by the editor                      |
| `move stale`       | A draft of a change whose use is refused: the week changed since            |
| `move twice`       | Two drafts of a change in one turn, the first replaced by the second        |
| `move`             | A draft of a change of next week, applied from its card                     |
| `refused sessions` | No draft: the engine refused the sessions the coach wrote                   |
| `started`          | A draft of sessions for this week, under way, changing only what is to come |
| `stale`            | A draft of sessions whose use is refused: the week changed since            |
| `swap`             | A draft of sessions that puts one written in the place of an easy one       |
| `sessions`         | A draft of the week's sessions, one of them warned about its spacing        |
| `replace`          | A draft offered on a week planned and changed by hand                       |
| `refused`          | A draft whose Generate is refused, a load above the most                    |
| `above`            | A draft whose load is above what the ramp allows, with its warning          |
| `older`            | Two drafts in one turn, the first replaced by the second                    |
| `draft`            | A draft of the week's brief, offered on a week not planned                  |
| `bold`             | A reply with bold text, a list and a numbered list, and a pair left open    |
| `cut`              | Some text, then the stream ends; Try again finishes it                      |
| `busy`             | The provider's rate limit, with a wait; Try again follows                   |
| `limit`            | The reply stops at the length limit                                         |
| `numbers`          | A reply with numbers nothing supports, and its warning                      |
| `long`             | A long reply in slow pieces, to scroll and to stop                          |
| (other)            | A short reply after a pause, with one reading line                          |

Stop is stored about two seconds later, as the server stores it. Everything is
kept in memory while the mock runs.
