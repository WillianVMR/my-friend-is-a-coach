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

**Looking at the panel without a provider.** The mock (`pnpm dev:mock`, in [Development](development.md#looking-at-the-screens-without-real-data)) plays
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
