# Risks by line of work

The files of this folder are part of section 18 of [the specification](../SPEC.md), "Risks and
open items". That section's own table holds the risks written up to 2026-12-29 and takes no new
row. A risk written since is a row of a file here (the athlete's decision of 2026-12-29):
branches built side by side all added their rows at the end of the one table, and every merge
was a conflict for the next.

- **One file for each line of work**, named after it, as `check-in.md` or `languages.md`. A new
  line of work adds a file of its own and changes no other. Nothing lists the files, this page
  included, so a new one changes no line another branch writes.
- **A file's form.** A first line `# Risks: <line of work>`, one sentence saying that the file is
  part of section 18 of the specification, and then that section's table, its rows in the order
  of their numbers:

  ```markdown
  | # | Item | Impact | Handling |
  |---|---|---|---|
  ```

- **Numbers.** One sequence runs through the table of section 18 and every file here, so a number
  names one risk. A line of work takes its numbers from a range set aside for it before it
  starts ([development.md](../development.md), "Documents that several branches change").
- **Finding a risk.** The specification names a risk by its number alone, wherever it is
  written: look for the number in `SPEC.md` and in this folder.
- **A risk of the old table stays there.** It is closed or changed in section 18, and is not
  moved here.
