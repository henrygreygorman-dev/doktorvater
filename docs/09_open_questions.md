# 09 — Open questions

Add to this list as decisions come up during implementation. When something is decided, move it into the relevant doc and delete it here.

## Setting
- **End date** of the full game: 1945? 1950? Later?
- **Real or fictional people?** Current lean: real places, institutions and events; fictional characters, with historical figures as inspiration only. Open: can real figures appear as NPCs (Althoff, Treitschke, Mommsen)? Probably as event characters but not lineage members.
- **Göttingen or a fictionalized equivalent?** Real Göttingen gives the 1837 event and the 1866 annexation for free.

## Mechanics
- **Stat count.** Nine stats (Insight, Rigor, Breadth, Erudition, Sitzfleisch, Forbearance, Charm, Inspiration, Respectability) may be a lot. Playtest whether Breadth and Charm earn their places.
- **Erudition by paradigm or by discipline?** MVP: per character, single number, discounted during shifts. Full game might track it per discipline.
- **Heir affinity threshold.** 40? Should a broken relationship be repairable late in life?
- **Co-advising rules.** Who gets lineage credit? Can a student be heir to both co-advisors' lineages?
- **How much should the player see?** Should the player character's own Insight and Rigor be hidden too, at least early?
- **Women and Jewish scholars' paths** as content: exact rules by state and decade need historical research before encoding.
- **Paradigm shift resolution.** Fully systemic, or some hand-authored historical shifts (e.g. atomism, energy conservation, quantum theory) with systemic timing?
- **Discipline splitting.** When and how does a program become a new discipline with its own chairs?

## Calibration (to settle with the headless simulator)
- **Importance scale and difficulty.** How big is `importance_true` (prestige on publish is `importance_estimate × 10`, and an audit petition costs 15 prestige)? How much difficulty makes a dissertation take ~9–15 terms? Both are in `balance.yaml`; sweep them.
- **Hidden-stat estimates.** 08 only says advising shrinks the sd. Current choice: each advising month is a noisy observation (`true + normal(0, obs_sd)`) folded in with a standard Bayesian (Kalman) update, so the mean moves as the sd shrinks. `obs_sd` is a balance value.
- **"Apparent rigor"** in a finding's starting confidence: currently the community's estimate of the author's Rigor.
- **Running out of money.** M1 uses the simplest rule: debt costs 15% of work-months, and NPCs in debt lecture and fundraise more. Students leaving for lack of support comes with M2.
- **Money piles up.** In M1 sims the founder ends a career with 10,000–20,000 ℳ. That's probably too generous for an ordinarius, though stipends and equipment (M2+) will absorb some of it.
- **Prestige magnitude.** A strong career reaches several hundred prestige (publishing pays `importance_estimate × 10`). Decide the scale together with the costs that spend prestige (petitions, lobbying) in M2/M4.
- **Research pace.** `difficulty_scale` is 60 after the first M1 runs (30 was far too fast). The hand-authored problems are still mostly solved by mid-century; more content or slower major problems may be needed.
- **Constant price level.** Marks at one price level for the whole century; no inflation. Revisit if late-period numbers feel wrong.
- **Family.** There is no marriage in the MVP; the family part of household need is a function of age alone.

## Presentation
- Final UI technology (Textual → web?).
- Art direction (lanterns were for the other game).
- How to show the genealogy so a century-long lineage stays readable.

## Content sensitivity
- How to present 1933 and after so it is serious, playable and not gamified in bad taste. Needs its own design pass before implementation.
