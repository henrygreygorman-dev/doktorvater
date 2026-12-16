# Doktorvater

A dynastic simulation of academic lineages, from the early German research university (c. 1810) to the mid-twentieth century. Think *Crusader Kings*, except the dynasty is a chain of advisors and students, the realm is a research program, and the wars are priority disputes, paradigm shifts, and the actual wars that come for the department anyway.

You play one scholar at a time. You divide their limited working life among research, teaching, advising, fundraising and politics. You choose which students to take on and how to shape them. When your character retires or dies, you continue as one of the students who still considers themselves yours.

## How these docs are organized

| File | What it covers |
|---|---|
| `docs/01_vision.md` | Pitch, design pillars, tone, how to handle the darker history |
| `docs/02_characters.md` | Stats, backgrounds, social identity, ideology, personality traits, aging, conditions |
| `docs/03_time_and_actions.md` | The term calendar, the action budget, the list of actions |
| `docs/04_research.md` | Disciplines, paradigms, research programs, problems, findings, soundness, paradigm shifts |
| `docs/05_lineage_and_relationships.md` | Prestige vs. contribution, succession, friends, rivals, co-advising |
| `docs/06_world.md` | Universities, states, countries, politics, war, emigration |
| `docs/07_events.md` | Catalog of historical and generic events |
| `docs/08_mvp_spec.md` | **Start here if you're building.** Concrete scope, data model, formulas, turn loop, milestones |
| `docs/09_open_questions.md` | Things not yet decided |

`CLAUDE.md` is a short brief for a coding agent working in this folder.

## Development

Requires [uv](https://docs.astral.sh/uv/) (it supplies Python 3.12).

```powershell
uv sync                                    # install dependencies
uv run python -m doktorvater.ui            # play (n: next term, a: auto-advance, r: retire, s/l: save/load)
uv run pytest                              # tests, including determinism
uv run python -m doktorvater.sim --games 100 --policy max_research --out runs.csv
uv run python -m doktorvater.sim --games 100 --set balance.research.noise_sd=0.4
```

Layout: `doktorvater/engine/` is the simulation (a pure library), `doktorvater/content/` holds the YAML content and balance numbers, and `doktorvater/sim/` holds the headless runner and policies. UIs only read `engine.view.player_view(...)` and act through `engine.commands`.

## Status

- **M0 (skeleton):** done. Data model, YAML content, seeded RNG, JSON saves, a headless term loop, determinism tests.
- **M1 (one scholar):** done. Time budget, research on shared problems with publish/hold/rush and scooping, money, prestige, aging and death, and a terminal UI.
- **M2 (students and succession):** done. Recruitment pools with exam and letter signals, stipends, advising (estimates, teaching, affinity), graduation and Privatdozent careers, heirs, retirement, and Students and Lineage tabs (r to retire).
- **M3 (truth and posterity):** done. Confidence moves as findings are built on and replicated; refutations cascade and reopen problems; importance estimates drift toward the truth; a Literature tab (select a finding to replicate it) and an end-of-game Reckoning that reveals true soundness and contribution. Chairs now multiply with reputation, and credit and loyalty travel through the lineage.
- **M4 (the institution):** done. Empty chairs become vacancies the faculty decides a term later: by prestige, Respectability, friendships and lobbying (spend favor, influence or your name). Strong universities poach professors from weaker ones, and you may be called away (accept, or decline for a bonus). Colleagues drift together or apart by ideology. Correspondence is its own allocation: it keeps distant friendships and decides what you hear about rivals' progress. Ministries fund catch-up chairs; growth adds Extraordinarius posts. New tabs: Universities; Colleagues shows friendship and ideology.
- **M5 (history):** done. 35 data-driven events in `content/events.yaml`: the Göttingen Seven, 1848–49, annexation, 1870–71, the Kulturkampf, Althoff, the Berlin antisemitism dispute, baptism, the Mensur, priority disputes, refutations, rivals' deaths, defections and more. Colleagues choose too, by temperament. Exclusion rules for women and Jewish scholars are content (`content/rules.yaml`), with petitions. Ideology and the Romantic–Rationalist axis pass from advisor to student. Ministries impose candidates (Althoff era). A ledger records acts and omissions; the Reckoning shows it beside contribution, never netted. Shattering events (1848, 1849, 1870) interrupt with their own screen.
- **M6 (the workshop):** done. Problems must be found: reading (a new allocation row), advisors, seminars, friends and your own publications bring questions to light, more readily in your own field and nearby ones. A Programs tab shows each program's known questions as a tree, its health, and the lineage's stake. Universities own apparatus (`content/equipment.yaml`) that speeds the programs it serves and gates a few problems; it costs upkeep, and you can buy it yourself or petition for an institute with assistant posts. Joint work: students as your hands, colleagues by invitation, and a credit split you choose (posterity sees who did the work). Chairs can go to scholars from adjacent fields.
- **M7 (paradigm shifts):** done. Three hand-authored challengers (field theory, structure theory, the Neogrammarians) in `content/paradigms.yaml`. Anomalies and refutations put hidden strain on a paradigm; you read it, noisily. Found the challenger too early and you're a crank. Every chair in the field converts, waits or resists each year, and your students lean your way. When half the chairs have converted, the old programs fade, apparatus and old learning lose value, and early converts are paid. When your own student takes up the founding question, you back them or turn them away. Apparatus now counts against the period norm, and NPC friends sometimes ask you to join their work.
- **Next:** M8 offices (journals, academies, prizes). Documents 01–07 describe the full game as currently imagined. Document 08 cuts that down to a minimum viable version: one country, a handful of universities, four disciplines, 1810–1914, minimal UI. Most numbers in 08 are first guesses meant to be tuned by simulation.
