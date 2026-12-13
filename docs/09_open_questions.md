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

- **Correspondence as its own action?** Correspondence should drive what you know about rivals' work (see 03 and 08). Is it part of Cultivate (one social action) or a separate action with its own allocation slider? Leaning separate: it trades against research directly and is easy to read.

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

## M2 decisions (provisional)

- **Women and minorities in recruitment.** M2 candidates are all generated male, with religion and background drawn from each university's catchment. Women's exclusion and admission (and the bigotry traits) arrive with M5's events, where they can be handled with the care that 01 asks for.
- **The lost-student rule is lenient.** 08 says "any living lineage member with affinity ≥ 20", and affinity is measured toward that member's own advisor, who may be an NPC descendant. So a lineage can survive through grand-students who never knew the player. In the simulator, `max_research` (no advising at all) still reaches 1914 in 10 of 20 games this way. Should lost-student affinity be measured along the chain to the player instead?
- **Heirs outside academia.** A lost student who left academia can become the player character, with position "none" (1200 ℳ/yr, a Gymnasium post) and full research time. They can be appointed to a chair like any Privatdozent. Simplest for now; M4 may want a way back in.
- **NPC Privatdozenten don't take students**, and NPC professors take at most two at a time. Without these limits about 11 doctorates a year appeared against 23 chairs, and games slowed badly.
- **Teacher share.** A student's publication gives the advisor 25% of the author's prestige. Co-authorship between advisor and student is not modelled yet.
- **Student problem choice.** Students choose with the NPC chooser (importance, staleness, off-discipline penalty) unless the player assigns a problem. Assigned problems are kept until solved or scooped.
- **First M2 balance read** (20 games per policy, medians). Reaching 1914: school_builder 19/20, prodigy_hunter 19/20, cautious 17/20, max_research 10/20, null 0/20. True lineage score (importance of sound published work, weighted by depth): max_research 120, school_builder 112, prodigy_hunter 103, cautious 96, null 60. So pure research still scores as well as building a school; only survival rewards students. Levers to try: a larger teacher share, co-authorship, a stricter lost-student rule, or weighting students' work more in the score.
