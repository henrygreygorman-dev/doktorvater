# Brief for coding agents

This folder holds the design for **Doktorvater**, a turn-based dynastic simulation of academic lineages (see `README.md`).

## What to build first

Build the minimum viable version described in `docs/08_mvp_spec.md`, following its milestones in order. Documents 01–07 describe the full design. Use them for intent and flavor, but don't implement features that 08 marks as out of scope for the MVP unless asked.

## Working principles

- **Engine and UI are separate.** The simulation is a pure library with no UI imports. It can advance a game state by one term given player choices, and it can run headless. The UI is a thin layer over it.
- **Deterministic and seeded.** All randomness goes through one seeded RNG stored in the game state, so a save plus a seed reproduces a run exactly.
- **Data-driven content.** Backgrounds, traits, disciplines, research program templates, universities and events live in data files (YAML or JSON), not in code. Designers should be able to add an event without touching the engine.
- **Saves are plain JSON.**
- **Headless simulation is a first-class feature.** Provide a script that plays many games with simple automated policies and reports summary statistics. This is how balance gets tuned (see "Balance testing" in 08).
- **Hidden information stays hidden.** Several values (true Insight and Rigor of recruits, soundness of findings, true importance) are hidden from the player. Keep true values and player-visible estimates as separate fields, and make sure the UI only ever reads the estimates.
- **Write tests** for the core formulas and for determinism.

## Content sensitivity

The game covers antisemitism, exclusion of women, colonialism, fascism and war. See "Tone and the darker history" in `docs/01_vision.md`. In short: player verbs at the institutional level only (petitions, appointments, endorsements, silences); never generate abusive text; targeted characters always have their own agency and research.

## When unsure

Check `docs/09_open_questions.md`. If something isn't decided there either, choose the simplest option, keep it easy to change, and note it in `docs/09_open_questions.md`.
