# Risks: fuelling and benchmarks

This file is part of section 18 of the specification ([`docs/SPEC.md`](../SPEC.md)) and holds the risks of fuelling and of the benchmark sessions from R679 on; the earlier ones are in that section's table.

| # | Item | Impact | Handling |
|---|---|---|---|
| R679 | The names `icu_warmup_time` and `icu_cooldown_time` in Intervals.icu's stored record were guesses, from memory of their API (8.8) | Part 6 of `python -m app.athlete.decoupling_check` would have compared nothing | Settled: confirmed by the second run of the command, the athlete's, on 2026-12-29, where all 134 records hold both as numbers (8.10). The command prints no value, so whether those lengths are the ones their number was made with is not shown |
| R680 | Our decoupling is not Intervals.icu's number on most rides, and our formula is not verified against theirs. The seconds left out at the start and the end do not explain the difference, and what else differs is not known (8.10) | The page of an activity shows a number that the athlete finds different on Intervals.icu, and nothing on the page says that the two may differ. Ours is not shown to be wrong, and it is not shown to be theirs | Open until part 7 of the command, the steady rides alone, is run (8.8). If steady rides differ too, the athlete is asked whether the page should say that the number may differ from Intervals.icu's |
