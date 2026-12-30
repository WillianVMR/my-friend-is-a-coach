# Risks: a new version of the application

This file is part of section 18 of the specification ([`docs/SPEC.md`](../SPEC.md)) and holds the risks of the notice that a new version is out (4).

| # | Item | Impact | Handling |
|---|---|---|---|
| R887 | A new version is told by the name of the entry script, which the build makes from the content of the frontend (4) | A deploy that changed only the backend, or only a file outside the build's script and styles, shows no notice | Accepted, and right for the backend: the open tab already runs the frontend that is served. A change of the styles alone does change the script's name, seen on 2026-12-30 with Vite 8.4 |
| R888 | The build's form of that name, `/assets/index-<hash>.js`, is written in `frontend/src/api/version.ts` (4) | A build that named its entry otherwise would make the notice stay silent for good, with nothing failing | Open. The name was seen in the built page on 2026-12-30, and no test builds the page to hold it. Whoever changes the build's names or the entry changes the pattern too |
| R889 | The look happens only when somebody comes back to the tab or its window, at most once in 10 minutes, and the notice stands at the top of the page and scrolls with it (4) | A tab used without a pause is not told; a deploy right after a look is told at the first return 10 minutes later or more; one who is far down a page sees the notice only at its top | Accepted: a timer would keep the host awake (5.4), and a line that stayed in view would cover something. The 10 minutes are the builder's and nobody has reviewed them |
| R890 | The athlete has not read the Portuguese or the Spanish of the notice, and Spanish has no reader (R443) | An odd word on every screen | Open. The athlete reads the Portuguese on the pull request or after |
