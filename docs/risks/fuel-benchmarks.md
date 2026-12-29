# Risks: fuelling and benchmarks

This file is part of section 18 of the specification ([`docs/SPEC.md`](../SPEC.md)) and holds the risks of fuelling and of the benchmark sessions from R679 on; the earlier ones are in that section's table.

| # | Item | Impact | Handling |
|---|---|---|---|
| R679 | **Verify:** the names `icu_warmup_time` and `icu_cooldown_time` in Intervals.icu's stored record are guesses, from memory of their API (8.8) | Part 6 of `python -m app.athlete.decoupling_check` compares nothing | Open. Settled by the command's next run, the athlete's, which says how many records hold both as numbers. It works with none |
| R680 | Our decoupling is not Intervals.icu's number on most rides, and our formula is not verified against theirs (8.10). The likely cause, a warm-up and a cool-down that theirs leaves out, has not been shown | The page of an activity shows a number that the athlete finds different on Intervals.icu, and nothing on the page says that the two may differ. If the formulas differ in more than the seconds left out, ours may be wrong | Open until parts 5 and 6 of the command are run (8.8) |
