# 09 — Open questions

Add to this list as decisions come up during implementation. When something is decided, move it into the relevant doc and delete it here.

## Decided after the MVP (December 2026)

- **End date:** the full game runs to the mid-1960s. M12 extends play to 1933 first (`10_roadmap.md`).
- **Lineage dominance** (M5 and M8 reads): fix it by making the world bigger, not by capping the player: more universities and chairs, disciplines that emerge over time, more programs, stronger NPC schools, and most doctors leaving academia (M10, M11). A great school may still dominate its own corner; Gauss's line really did.
- **The ledger stays hidden until the Reckoning** (resolves the M5 question below).
- **Crank foundings at about a quarter** are fine (M7 variance read).
- **Editor's desk volume** stays as is; elaborating it is low priority (`11_expansions.md`).
- **Sim speed:** the simulator already runs headless; the cost is that policies read a full player view every term. Fix with lazy views (10, Phase 0.2).
- **Appointment prompts** fire too often in play; narrowed in Phase 0.1.
- **School-building balance:** a `career_arc` policy and a research floor for `school_builder` (Phase 0.3).

## Setting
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
- Final UI technology. *Decided for now:* a browser page (`doktorvater/web`) running the Python engine unchanged with Pyodide in a worker, plain HTML/JS with no build step; the Textual UI stays for now. Pyodide comes from a CDN, so the first start needs the internet; vendor it if offline play matters. A TypeScript port of the engine would be faster and smaller but would split the engine from the headless sim. Retire the terminal UI once the browser version has been played enough.
- Art direction (lanterns were for the other game).
- How to show the genealogy so a century-long lineage stays readable.

## Content sensitivity
- How to present 1933 and after so it is serious, playable and not gamified in bad taste. Needs its own design pass before implementation. Principles so far are in 01 ("Moral choices and consequences") and 05 ("The ledger").
- **Ledger attribution rules.** Where exactly is the line between a knowing contribution (crime column) and a downstream use (consequence)? Does foreseeability depend on the character's Insight/Breadth, matching the psychological-cost rule?
- **Ledger magnitudes.** Casualty and beneficiary figures are often contested (how many people does nitrogen fixation feed?). Use ranges, round numbers, or no numbers for some entries?
- **Accomplishments in the world.** How far to trace findings into technologies (telegraph, dyes, vaccines, fertilizer) and how to present the scale without turning it into a score.
- **Looking away.** Is recording that the player skipped an aftermath screen meaningful, or a gimmick? Currently: log only.
- **Real victims.** For real atrocities (Ypres, Mittelbau-Dora, Hiroshima), does the ledger name fictional characters the game generated, cite real totals, or both?

## M2 decisions (provisional)

- **Women and minorities in recruitment.** M2 candidates are all generated male, with religion and background drawn from each university's catchment. Women's exclusion and admission (and the bigotry traits) arrive with M5's events, where they can be handled with the care that 01 asks for.
- **The lost-student rule is lenient.** 08 says "any living lineage member with affinity ≥ 20", and affinity is measured toward that member's own advisor, who may be an NPC descendant. So a lineage can survive through grand-students who never knew the player. In the simulator, `max_research` (no advising at all) still reaches 1914 in 10 of 20 games this way. Decided: loyalty now counts half for each generation below the nearest character the player has played (`succession.lost_student_decay`).
- **Heirs outside academia.** A lost student who left academia can become the player character, with position "none" (1200 ℳ/yr, a Gymnasium post) and full research time. They can be appointed to a chair like any Privatdozent. Simplest for now; M4 may want a way back in.
- **NPC Privatdozenten don't take students**, and NPC professors take at most two at a time. Without these limits about 11 doctorates a year appeared against 23 chairs, and games slowed badly.
- **Teacher share.** Raised after the first balance read: a current student's publication gives the advisor 50% of the author's prestige, a former student's 25%, halving per generation up to three generations. Co-authorship between advisor and student is not modelled yet.
- **Student problem choice.** Students choose with the NPC chooser (importance, staleness, off-discipline penalty) unless the player assigns a problem. Assigned problems are kept until solved or scooped.
- **First M2 balance read** (20 games per policy, medians). Reaching 1914: school_builder 19/20, prodigy_hunter 19/20, cautious 17/20, max_research 10/20, null 0/20. True lineage score (importance of sound published work, weighted by depth): max_research 120, school_builder 112, prodigy_hunter 103, cautious 96, null 60. So pure research still scores as well as building a school; only survival rewards students. Levers to try: a larger teacher share, co-authorship, a stricter lost-student rule, or weighting students' work more in the score.
- **Second balance read** (after the loyalty discount, higher teacher credit, lineage weights 1 / 0.75 / 0.5 / 0.25, and chair growth; 20 games each). Reaching 1914: cautious 19/20, prodigy_hunter 18/20, school_builder 16/20, max_research 7/20, null 0/20. True lineage score: school_builder 188, prodigy_hunter 153, cautious 121, max_research 101, null 46. Students now pay off in score as well as survival.
- **Chair growth.** Decided in M4: growth creates Extraordinarius posts 60% of the time; ministries' catch-up chairs are full chairs.
- **Simulation speed.** Bigger lineages and more chairs mean more active researchers: about 25 s per game for the student-heavy policies. Worth profiling again before M4 adds more systems.

## M3 decisions (provisional)

- **Refuted findings reopen their problem.** Simplest way to let the truth be found again. Problems that require a reopened one become unavailable to anyone not already holding progress on them until it is re-solved. A refutation is final for now; "a neglected finding vindicated" (07) is an M5 event.
- **Building-on uses direct dependencies only** (the problem's `requires`), not the whole transitive set. Unexplained failures and cascades travel one link per step.
- **Replicator accuracy uses the soundness formula** on the replicator's Rigor. Rigor 8 is a coin flip, which makes mediocre replicators noisy, perhaps too noisy.
- **First M3 read** (10 games per policy, medians):
  - **Error rates:** about 18% of published findings are unsound. Roughly 45 refutations a game, of which about 10 hit sound work. About 200 unsound findings are never caught. Cascades are small (at most 2 refutations in a term).
  - **What's open:** the design wants errors to sit undetected for a generation, and they do; whether too few are ever caught is a question for playtesting. Levers: `testing.npc_replication_chance`, `build_fail_chance`, and how many minor problems build on earlier ones.
  - **Lineage scores** now count unsound work at −0.5: school_builder 199, prodigy_hunter 131, max_research 122, cautious 93 (the cautious policy holds results and spends time replicating).

## M4 decisions (provisional)

- **Correspondence is its own action** (an allocation row, counted as scutwork). It decides how often you hear about rivals working on problems you can see, and how accurate the rumor is. It also slows the fading of friendships at a distance. Colleagues at your own university are always known.
- **The faculty is every full professor of the university**, across disciplines (the Philosophische Fakultät, roughly). Extraordinarii and Privatdozenten have no vote. Ministry intervention, and the exclusion penalties for Jewish and women candidates, come with M5's events and content rules.
- **Decided a term later.** A vacancy opens at the end of a term and is filled in the next term's institutions phase, so there is always one term to lobby. Chairs can therefore sit empty for a term.
- **Lobbying spends everything.** Backing a candidate spends all your favor and influence, so you save up for the vacancies that matter. Lending your name costs 10% of your prestige. NPC teachers lobby for their own students with half their favor. Not modelled yet: lobbying *against* someone, and rivals on the faculty voting down your candidates (their friendship term does that only weakly).
- **The standing shown to the player** includes the faculty's friendships with each candidate. These are NPC–NPC values the player can't otherwise see, but a professor of that university would know who the faculty likes. Other people's lobbying and the noise stay hidden.
- **Declining a call** gives +10 prestige and +5 influence, standing in for the home university's counter-offer (salary is not yet modelled).
- **Followers.** Only students with affinity ≥ 50 follow a professor who moves; the rest stay, still advised from afar.
- **Outsiders** are created at decision time and discarded if not appointed. About 7% of appointments go to an outsider.
- **No co-authorship.** Friends in the same program speed each other's research (+5% each), but there are no joint papers.
- **Performance.** `player_view` is the biggest cost in long games: it builds a view of every published finding, about 1,300 by 1900. A cache, or paging the Literature tab, would help if the UI feels slow late in the game.
- **First M4 read** (20 games per policy, medians):
  - **Reaching 1914:** school_builder 19/20, prodigy_hunter 19/20, cautious 19/20, max_research 7/20, null 0/20.
  - **True lineage score:** school_builder 192, prodigy_hunter 184, cautious 124, max_research 93, null 41.
  - **Appointments:** the lineage wins about 40–65 appointments a game and holds about 10 chairs at the end (school_builder, prodigy_hunter). Played characters accept 4–5 calls a game.
  - **Across the system:** about 225 appointments a game move a professor between universities, about 17 go to outsiders, about 16 chairs are catch-up chairs, and about 60 chairs exist by 1914.
  - **Open:** mobility of two calls a year in a ~50-chair system may be high, though German professors did move often. Levers: `appointments.npc_accept_call_chance` and `poach_prestige_ratio`.

## M5 decisions (provisional)

- **Prejudice follows origin; rules follow registered religion.** The formal penalty on Jewish candidates is lifted by baptism. The `antisemite` trait is not: it filters on origin, so a baptized scholar still meets it. Both are content (`rules.yaml`, `traits.yaml`) and easy to change.
- **Women barred from posts until 1920** everywhere (habilitation opened under Weimar). Matriculation dates are per polity. A woman who completes the doctorate leaves the universities, "the work goes on outside". Their research outside academia isn't modelled yet.
- **Conversion is an event, not a verb.** NPC Jewish Privatdozenten and Extraordinarii may be baptized (by temperament: ambition, low conviction). A Jewish player character gets a colleague's advice and chooses. Text stays factual.
- **The player doesn't see the ledger during play.** It appears only in the Reckoning, which opens at game over. A "Ledger" tab during play (the player's own entries only) would make consequences visible earlier but invites score-keeping. Undecided; the simplest option is taken for now. `revealed: false` entries exist in the model but no event uses them yet.
- **Investment is additive:** lineage 0.5 + 0.25 per month advised + 2 if chosen + 3 if played + friendship/40. The balance comments' "×" is loose wording.
- **NPCs answer historical events by temperament** (`npc_mods` multiply a base `npc_weight`). Headless policies answer as their character would (the highest-weighted option), so the sim measures history's effect on an "in character" player, not an optimizing one.
- **At most one random event per term asks the player.** Scheduled historical events and hooked events are not capped.
- **Shattering events are chance-gated** (about 0.3–0.5 when a fitting victim exists), so not every game has one. Victims are weighted by investment, so they are usually the player's own students.
- **The Göttingen Seven asks only a player at Göttingen.** Elsewhere it is news, and Göttingen's NPC ordinarii choose for themselves. Some of them sign, and are dismissed.
- **Not yet traced:** consequences and accomplishments through the dependency graph (`consequence` / `accomplishment` kinds), `magnitude`, and the later reveal of hidden entries. These wait for content that needs them (industrial chemistry, war).- **First M5 read** (20 games per policy, medians; compare M4):
  - **Reaching 1914:** school_builder 20/20, prodigy_hunter 18/20, cautious 19/20, max_research 8/20, null 0/20.
  - **True lineage score:** school_builder 174 (192 in M4), prodigy_hunter 151 (184), cautious 117 (124), max_research 122 (93), null 41. History costs something: deaths, dismissals, grief. Twenty games is noisy.
  - **Per game** (6 school_builder games): 55–124 event outcomes logged, 0–3 shattering deaths, 3–7 baptisms, 1–3 women's doctorates.
  - **Lineage ledger:** 0–4 acts and 1–48 omissions per lineage, mostly members keeping their heads down in 1880 and not signing in 1837. That is the historical norm, but a lineage of 200 makes a long list. The Reckoning may need to group repeated omissions ("12 members kept their heads down in 1880").
## After M5: design questions for M6–M8

- **Milestone order.** Workshop (M6), then paradigms (M7), then offices (M8): paradigm shifts need stakes and equipment to scramble, and journals steer paradigms. The alternative is paradigms first, since programs and anomaly flags are already in the content.
- **Discipline adjacency values** by period need first guesses (mathematics–physics 0.8 in 1810 falling to 0.4 by 1900?). Should faculties also differ in breadth by university?
- **Does a cross-field chair change the character's discipline?** Simplest: yes, entirely. Alternative: a secondary discipline.
- **Credit splits.** Does the player choose only for joint work with their own students, or also negotiate with colleagues? NPCs split by contribution, with trait noise.
- **Students as hands vs. their own dissertation.** Does work on the advisor's problem count toward the doctorate? Historically, often yes, with credit fights.
- **Equipment granularity.** Per kind per university (simplest), with institutes as bundles of levels plus posts and a budget.
- **Editor's desk volume.** How many submissions should surface per term to be interesting and not a chore? Probably only those involving the lineage, rivals or a paradigm hinge.
- **Using an editor's early sight to scoop.** A ledger entry, or a reputational risk only? The ledger is for harm to people, so probably the latter.- **Problem awareness tuning.** How fast should a strong founder find the important problems, so that awareness gates without starving? The target: a good reader finds most of their own program's newly conceivable problems within a few years, and an outsider rarely finds them without a friend or advisor. Should NPC professors read more than students?
- **Inherited agendas.** Does an heir learn every problem the old player character knew (simplest), or only those passed on through advising?

## M6 decisions (provisional)

- **A cross-field chair changes the character's discipline entirely** (no secondary discipline). They keep knowing the problem they were working on; other minor problems of the old field fall out of sight.
- **Hands count toward the doctorate.** A student who works as the advisor's hands is a co-author when the work is published, and any publication satisfies the doctorate. Historically often true, and it keeps experimental schools from starving their students. The risk is a slow advisor: a student whose advisor's problem drags on can run out of time.
- **Students as hands in every field,** at half the efficiency outside experimental ones (a philologist's student collating manuscripts).
- **NPCs invite the player sometimes** (decided): 25% a year when a friend in the player's field could ask. The player, as a member, learns the split the lead chose. Not yet: NPCs inviting the player's students, or the player asking to join an NPC's work.
- **The player can't negotiate a split with a colleague.** The lead proposes, and the colleague's friendship moves.
- **Equipment is bought with money only,** no setup months. NPC professors don't buy from their own pockets; their universities do, from the apparatus fund. Universities with institutes are carried by the institutes' fixed budgets, which matter most to poor universities (Marburg reaches ~30 of 43 levels by 1880 mostly on them). Budgets may need to scale with funding.
- **Apparatus saturates at the rich universities by about 1880–1890** (Berlin, Göttingen reach their maxima). After that, money has nowhere to go there. Later kinds (and the M7 paradigm shifts that devalue old apparatus) should open new sinks.
- **Five gated problems** only. More would make equipment matter more, but every gate is a possible stall: if no university buys the kind, nobody can attempt the problem. Universities prefer kinds an open problem needs (×3).
- **Institute start years are historical guesses** (philological seminars from the 1810s, chemical laboratories after Giessen in 1825, mathematical seminars after Königsberg in 1834, physical institutes from the 1840s).
- **The player's petition doesn't need the ministry's ideology** yet; activism and favored ideologies (M5) don't enter the chance.
- **Program health** is a placeholder for M7: built-on and refutation shares over 20 years, with arbitrary thresholds.
- **The view is the sim's bottleneck** (about 60% of a headless game, already true before M6). A lighter view for policies, or caching per term, would roughly halve sim time.
- **First M6 read** (12 games per policy, medians; M5 in brackets, from 20 games):
  - **Reaching 1914:** school_builder 12/12 (20/20), prodigy_hunter 12/12 (18/20), cautious 12/12 (19/20), max_research 6/12 (8/20), null 0/12 (0/20).
  - **True lineage score:** school_builder 373 (174), prodigy_hunter 339 (151), cautious 267 (117), max_research 161 (122), null 58 (41). The order is unchanged, but **everything roughly doubled**: published findings per game rose from about 1,450 to about 2,280. The main cause is apparatus: every university now multiplies research on the programs it equips, and the rich ones saturate by 1880. Hands and joint work add more. **Retuned (decided):** apparatus now counts against the period norm, the mean level of each kind across universities, floored at ×0.7. An 8-game check after the fix: about 1,570 published findings a game (M5: about 1,450); cautious 183, max_research 129.
  - **Lineages are large:** school_builder 292 members (6 generations), 18 chairs at the end.
  - **The workshop verbs get used:** school_builder buys 5 levels of apparatus a game and wins 1 institute in 2 petitions; cautious 4.5 levels and 1 institute; prodigy_hunter (no petitions in its policy) 3 levels. All five gated problems are solved in every policy that keeps a lineage alive; null solves 2.
  - **Player discoveries:** 25–32 questions over a game.
  - **The founder still publishes little under school-building policies:** a median of 2.5 findings (1 in M5) against 14.5 for max_research. That's the time budget: advising and lecturing crowd out research. It's intended, but the founder's own Programs stake is small as a result.
  - Sim time: about 2.5 minutes a game for school_builder, with five policies running at once.

## M7 decisions (provisional)

- **Paradigm shifts are hand-authored and systemically timed** (resolves "Paradigm shift resolution" above, for the MVP): three challengers with named hinges; when and whether they win depends on strain, evidence and the chairs.
- **Only ordinarii vote** in the campaign. Extraordinarii and Privatdozenten (the player included) may declare, but their stand counts only through their students (teacher pull) and the payoffs.
- **Strain is a sum of simple terms with arbitrary weights** (anomalies, refutations). Program health (degenerating) doesn't feed into it yet. The player's reading uses their true Insight and Rigor for its noise. Rigor doesn't separate "real" strain from noise more than Insight does; 04 suggests it should.
- **An adopted paradigm can't be overturned** in the MVP, even if its founding result is refuted later ("some paradigms triumph and are wrong" isn't modelled further). Refutation before adoption collapses the challenge.
- **Importance of the old programs falls for open problems only.** Published findings keep their value, so the Reckoning doesn't punish the old school retroactively. Should it?
- **The scramble's Erudition discount** hits unconverted characters over 45 in the field's disciplines, not only those who published in the old programs. "Some characters can't make the switch however hard you mentor them" isn't modelled.
- **The hinge-student event** fires only for the player character's own doctoral students (not grand-students) and only before the hinge is founded. Backing doesn't commit the player's stand.
- **The founder of a challenge is the lead author** of the hinge finding, even if a team did most of the work.
- **The Neogrammarian hinge requires its anomaly** (`ph_exceptions`) to be solved, so it is rarely premature; field theory and structure theory can be founded early.
- **First M7 read** (10 games per policy, medians; M5 / M6-before-the-retune in brackets):
  - **True lineage score:** school_builder 266 (174 / 373), prodigy_hunter 224 (151 / 339), cautious 157 (117 / 267), max_research 220 (122 / 161; only 6 of 10 reach 1914), null 27 (41 / 58). Published findings per game: about 1,500–1,650 (M5 about 1,450). Scores sit above M5 because of the three new programs and the hinge bonus, not apparatus.
  - **All three shifts happen in nearly every game,** at plausible dates (medians): structure theory founded 1854 and adopted 1863; field theory 1860 and 1870; the Neogrammarians 1875 and 1884. Historically: Kekulé 1858, Maxwell 1861–65, Leipzig 1876–78. **Too regular:** no game kept the old paradigm to 1914, and none saw a paradigm founded decades early or late. The order and the timing could use more variance (fewer, weaker evidence findings; a stronger age and stake effect).
  - **Cranks are rare:** 0–3 foundings in 30 per policy were premature. NPCs avoid premature hinges, and the anomalies come first.
  - **The lineage founds a paradigm** in 3–7 of 30 shifts per policy. school_builder backs its students on hinges about once a game; cautious turns them away about once a game.
  - Null's low numbers are early founder deaths (seed noise), not a regression.
  - The run predates the fix that counts a founder in a chair as a convert, so adoptions may be slightly late.

## Paradigm variance (decided after M7)

- **Each run draws a hidden temper per challenger:** the threshold (lognormal, sd 0.35), the chairs' conservatism (normal, sd 0.6, off every stance score) and the founding question's difficulty (lognormal, sd 0.3). Evidence weight fell to 0.55, stake rose to 0.6, age to 0.05.
- **The player's reading stays worded against the nominal threshold,** so "in crisis" can still mean a crank's welcome in a stubborn field. Should Rigor reveal the field's temper, too?
- **A variance read** (24 games, before M8): among games that reached the 1850s, structure theory was founded 1853–1891 and field theory 1858–1891; adoptions ranged 1859–1898; the Neogrammarians failed to win the chairs by 1914 in 2 of 19 games, and the order changes (field theory sometimes last). **Crank foundings rose to about a third** (21 in 57); the founders are mostly the player and Courageous NPCs. Keep an eye on it: a third may make "crank" too ordinary.

## M8 decisions (provisional)

- **Editor's desk volume** (resolves the question above): only the player's students and grand-students, rivals, founding questions and anomalies surface, at most 3 a term; the rest are accepted routinely. A big school can still fill the desk.
- **The player's own papers go into their own journal unrefereed.** Historically common; it may want a reputational risk.
- **Sitting on a paper goes on the ledger only if the author loses priority meanwhile** (harm to a named person). Being noticed costs Respectability and friendship. Using early sight to scoop is not modelled beyond the editor hearing more of who works on what.
- **A referee's check uses the editor's own Rigor** (the player's true Rigor). A caught paper returns to its author at 70% of the work; nothing is printed.
- **Journals are per field, not per paradigm.** An editor's leaning is their stance as a chair (or "waits"); an editor outside the electorate never leans. Founding a journal isn't modelled.
- **The Annalen der Physik takes physics only;** with chemistry it took nearly all chemistry papers from the Annalen der Chemie. Journals sharing a field compete only by reputation, so the leader tends to stay ahead (Mathematische Annalen overtaking Crelle around 1880 happens sometimes).
- **One academy per person,** seats scaled down (6, 5, 4, 4, 3), half filled at the start, one election a year per academy. The player can be a member from the start if eminent enough.
- **Favoritism** is choosing the lineage over a candidate whose *true* work (posterity's measure) is a quarter better. It goes on a list the Reckoning shows; it isn't a ledger entry (the ledger is for harm to people). Should passing over a better candidate count as harm?
- **Prize questions** never name a founding question (to keep paradigm timing out of academies' hands) and pick from the most important open named problems. Entries are essays by anyone 40% of the way; the work isn't published by winning.
- **The Nobel** weighs visible work (importance estimate × confidence) over the whole career in the field, not a single discovery. "Passed over" is the living candidate posterity would have chosen, if their true work is 1.5 × the laureate's; it's revealed at the Reckoning.
- **Not yet:** editors outside the four fields, conferences, grant committees, textbooks, founding a journal, hiring commissions as an office, priority disputes decided by editors.
- **First M8 read** (10 games per policy, medians; M7 in brackets):
  - **Nothing inflated:** true lineage score school_builder 267 (266), prodigy_hunter 200 (224), cautious 155 (157), max_research 103 (220; only 4 of 10 reach 1914, seed noise), null 39 (27). About 1,500–1,550 published findings a game; 4% are printed privately after rejections everywhere.
  - **Offices get used:** the played characters edit a journal for 25–50 years a game (school_builder 37, cautious 52); max_research declines 3–4 offers. The desk surfaces 12–30 submissions a game, about one every three years: probably too few to feel like a desk, too many for a chore. Played characters are elected to an academy 3–4 times.
  - **The lineage takes a large share of honors:** school_builder wins 13 of 42 prize questions and 10 of 28 Nobel Prizes (6–16), with 34 academicians; prodigy_hunter and cautious about 7 Nobels each. This tracks the lineage's share of the field (school_builder holds 20 chairs at the end) more than favoritism (median 0–0.5 recorded favors). It's the same question as lineage size (M5 read): the player's school becomes most of German science. Real dynasties (the Göttingen and Leipzig schools) were large but not this dominant.
  - **Paradigm variance holds with offices** (30 games): structure theory founded 1853–1873, adopted 1859–1897; field theory 1858–1879 and 1866–1901; the Neogrammarians 1873–1909 and 1881–1913. About a quarter of foundings are cranks'.
  - Journal reputations stay between about 30 and 70; the field's leader tends to stay ahead, and famous rejections are rare (0–1 a game).

## Phase 0 decisions (provisional)

- **Appointment prompts** (0.1) follow 10's rule with two additions, because the rule alone still asked about 350–470 vacancies a game: a candidate who matters (the player, someone close, a friend or rival) must be among the **three best placed** by visible standing (`appointments.prompt_top_candidates`), and close people who **already hold a full chair** don't trigger a prompt (a call would only move someone settled; the player's own candidacy still does). "Close" uses `months_advised_by_player`, which counts advising by any character the player has played, so a grand-student advised decades ago still counts.
- **An academician sits in an academy of all the sciences**, so an academician who is an ordinarius is asked about every chair at their own university. The founder starts in an academy.
- **The lineage notice** ("X, of your lineage, is appointed") now comes only for people close to the player; the rest of the lineage appears, marked, in the term's digest line. Appointments are also kept as structured records (`state.appointment_record`), which the simulator reads instead of log text.
- **Lazy views** (0.2): `PlayerView`'s expensive parts are computed on first use (characters, universities, problems, programs, findings, held findings, workshop, paradigms, offices, lineage, reckoning) and serialize like fields. A view describes the moment it was built: read what you need before acting. A 50-year test checks that lazy and eager views give the same game.
- **Speed** (0.2, measured on 4 games each, two policies running side by side): school_builder 129 s → 24 s a game, cautious 81 s → 15 s, about 5×. Most of it came from not rebuilding the whole view for every decision, and from the appointment prompts, which re-totalled everyone's published work for every candidate.
- **The research floor for school_builder** (0.3) is set at 30%, which its allocation already met (25% research + 5% reading). Its low output isn't the allocation share: with up to eight students, advising and teaching take the months. Left as is: school_builder is meant to be the extreme.
- **The squeeze metric** (0.4) counts terms played by the player; "no eligible heir" means no living descendant who is old enough and loyal enough, not counting lost students. "Setback" is a term in which one of the played character's findings was scooped or refuted.
- **Grouped omissions** (0.5) group by event and year, two or more lineage members; an event may give the group wording (`group_text`). Acts and knowing contributions are never grouped; per-character ledgers stay complete.
- **Epigraphs** (0.6) appear on the title screen and the Reckoning, and on the decision or log line for a played character's death, a refutation of the player's work (Mephistopheles' line if the refuter is a rival), a student of the player's giving up, a paradigm falling (superseded, or collapsing with its founding result), and a program's last milestone. The font comes from Google Fonts; offline, headings fall back to the serif.
- **First Phase 0 read** (12 games per policy, medians; `career_arc` is now the default):

  | Policy | Reach 1914 | Generations | Lineage | True score | Founder pubs | Played pubs | Terms in debt | No heir | Squeeze | Prompts |
  |---|---|---|---|---|---|---|---|---|---|---|
  | career_arc | 12/12 | 5 | 281 | 324 | 10 | 57.5 | 116 | 160 | 0.22 | 142 |
  | school_builder | 12/12 | 6 | 310 | 295 | 4 | 23.5 | 154 | 154 | 0.23 | 144 |
  | prodigy_hunter | 12/12 | 5 | 176 | 215 | 4 | 24 | 84 | 102 | 0.11 | 158 |
  | cautious | 12/12 | 5.5 | 136 | 189 | 2 | 18.5 | 59 | 141 | 0.12 | 172 |
  | max_research | 6/12 | 3.5 | 50 | 170 | 13.5 | 31 | 41 | 237 | 0.22 | 52 |

  Of about 310 terms played. Appointment prompts were 360–720 a game for school_builder before Phase 0. `career_arc` gets the best true score with the founder publishing 10 findings and the played characters 57; it holds 19.5 of 59.5 chairs at the end and 12.5 Nobels, so dominance (M10) is as before. Scooping and refutation of the player's own work are rare (0–2 terms a game): the squeeze is mostly debt and succession. **Debt is common**: school_builder spends half its terms in debt. Worth watching: does that make the game harder or only noisier?

## M9 decisions (provisional)

- **Knowledge is the player's only.** `state.knowledge` holds facts about others as the current player character knows them (source, reliability, evidence, who told them). NPCs don't keep any. A fact is replaced by a better account (or a fresher one of similar reliability), never by a much worse one.
- **Traits need evidence.** Everywhere a character's traits appear (the Colleagues table, students, the person panel), only known traits show. The recruitment candidates' visible traits stay visible as before (the examination and letters). Evidence comes from: advising (a chance per term), the examination (on recruiting), colleagues at your university (yearly), event choices you witness (the traits that favour the option), credit splits on papers you were on, refused invitations, refutations, crises that reveal a trait, letters, visits and rumors.
- **Rumors** come yearly from friends (≥ the friend threshold) while you spend months on correspondence: a trait of someone in their field, believed at 0.5. A friend's account of their own rival is wrong a third of the time (the opposite trait). Wrong facts stay until a better source replaces them.
- **Inheritance:** the heir starts from their own history (their teacher, the teacher's students, their colleagues), then takes over the old player character's facts at half reliability where theirs are worse. Queued interactions, claims on months and stress notes don't pass on.
- **Interactions** are paid in queue order from the pool's months at the start of the term, after events' claims on months. A thin pool **pays in instalments**: the interaction happens when its cost is paid in full (10 says it waits; instalments keep a small allocation from blocking it forever). Visits away happen only in the vacation term. "Write to" gains 12 friendship a month (× Charm/10), about twice what passive correspondence gives one friend; 10 asks for "2× passive", which depends on how many friends share the passive months, so this is a fixed first guess. The twelfth interaction, "invite to collaborate", is the existing command, shown in the same list.
- **NPCs come to you** once a year at low rates: friends visit (+6 friendship, a trait seen), a friend who is a candidate elsewhere asks for a letter (a decision: writing claims half a month of correspondence next term), and an ambitious ordinarius lures away a student of yours whose affinity is below 25.
- **Stress: chronic and acute.** 10 gives "−8 per vacation term with no stressor". Chronic stressors (debt, years as a Privatdozent, temperament at work, too much scutwork) are taken as part of ordinary life and don't spoil the vacation; acute ones (a scoop, a death, a refutation, a dismissal, a hard choice) do. Without this, a Privatdozent in debt never recovered.
- **Stress numbers after the first runs** (10's first guesses kept the NPC world either flat or overwhelmed): debt +2.5 a term (was 4), Privatdozent years past five +1.5 (was 2), recovery −4 in a quiet vacation and −1 in a teaching term (10: −8 and −3; with those, 165 of 179 professors never passed 25). A coping trait comes at most once unless the character is at level 3; its yearly chance at level 2+ is 0.3 (was 0.12). Still short of 10's target (10–20% of long-lived professors); see the read below.
- **Grief** (+15 for a student's death, +10 for a friend's) goes to every advisor of the dead and every friend (≥ the friend threshold). Former students count.
- **Prices shown:** event options annotated with `stress_choice`, `against_ideologies` or `defining` show their price to the player in the label; the publish/hold, rush, credit split and call decisions too. The main political events of 1837–1880 are annotated. `defining` options may flip a trait into its opposite (0.3) when taken against it; four years of allocation against Solitary or Gregarious may too (0.05 a year).
- **NPC aversion:** an NPC's weight for a stressful option is multiplied by `1 − 0.01 × stress × price / 30` (at least 0.1). Calm NPCs choose as before.
- **Others' state of mind** is shown exactly for your own students you advised last term, close friends at your university and anyone at your university if your Charm is 15+; approximately (sometimes a level low) for friends, colleagues or with Charm 13+; otherwise not at all. An episode is visible to colleagues, students and friends.
- **Episodes** of a colleague at your university or your own student raise an event: cover the lectures (administration months), look after their students (they move to you), keep the post open, or press for a substitute (colleague); give them time, visit, or press them (student). The texts don't treat illness as a failing.
- **`career_arc` and stress:** at level 3 it scales down the allocation rows that cost it stress; at level 2+ it takes the unpriced option of a publish/hold or credit-split decision when the chosen one has a price. Otherwise policies ignore stress, so reads show its cost.
- **M9 read** (12 games of `career_arc`, 6 of school_builder; medians):

  | Policy | Terms at level 0/1/2/3 | Work-months lost | Player episodes | Coping (long-lived professors) | NPC episodes | Squeeze (Phase 0) |
  |---|---|---|---|---|---|---|
  | career_arc | 67% / 17% / 11% / 5% | 4.5% | 0 (0–2) | 7% (3–16%) | 9 | 0.22 (0.22) |
  | school_builder | 55% / 17% / 11% / 18% | 8.6% | 2 (1–5) | 8% | 7.5 | 0.33 (0.23) |

  Against 10's targets: most terms at level 0–1, a few percent of work-months, 0–3 episodes for `career_arc`; the squeeze holds for `career_arc` and rises for school_builder (eight students' deaths and the debt of their stipends weigh). **Coping is short** (7–8% against 10–20%): NPC professors' lives have few acute blows, and recovery wipes them out. Left there for now: raising it means more NPC stress, which 10 also wants low. M9 makes headless games about 7% slower (same machine, same games).

## M10 decisions (provisional)

- **Universities** (`content/world.yaml`): fifteen. The five of the MVP, plus Halle, Königsberg, Breslau (Prussia), Jena (Saxe-Weimar), Tübingen (Württemberg), Landshut–Munich and Würzburg (Bavaria), Giessen (Hesse-Darmstadt), Bonn (founded 1818) and Strasbourg (1872, the Reichsland). A university with `founded` after the start year opens at the year end before it, with every chair vacant; `later_names` renames (Landshut moves to Munich in 1826), with a line in the chronicle. Five new polities. Women matriculate in Bavaria from 1903 and Württemberg from 1904. Kiel, Rostock, Greifswald, Erlangen and Freiburg wait (performance, below).
- **Careers** (`content/careers.yaml`): thirteen, each with years, fields, income, an obligation (work-months per term, taken off the top like teaching, but earning no lecture fees), a research and a prestige multiplier, yearly Respectability, favor and influence, and sometimes one student. A new doctor leaves for one with chance 0.5 (+0.1 without private means, −0.2 under an eminent teacher, −0.002 per point of affinity over 50, between 0.05 and 0.95); doctors whom the rules bar from posts always leave, and women take only the careers marked open to them. Privatdozenten who give up waiting take a career too. People in careers stay in the simulation: they research, publish, advise if their career allows, belong to the lineage and can be heirs. From prestige 60 they are candidates for chairs again (a call back).
- **The player chooses** at their own doctorate: habilitate, or one of up to four careers open to them. Policies habilitate.
- **NPC schools:** a professor is a school builder if eminent (the top 15% of the field's professors by prestige, as of the start of the term), with an institute, or Gregarious and Ambitious. School builders take up to five students at twice the yearly chance, use them as hands in any field (0.75 a term), and lobby with all their favor for students with affinity 50+. A school with 15 doctors in its tree, six of them the founder's own, gets a name ("the Leipzig school", or "the school of X" when the university's name is taken); named schools are listed under the Lineage tab and in the person panel.
- **Contracts:** from 1863 (Hoechst, Bayer; BASF 1865, Agfa 1867, Cassella 1870), a chemistry ordinarius with prestige 25+ is offered one with chance 0.06 a year: 4,000 ℳ a year for five years for 30% of the research months; a result in chemistry under contract appears two terms late and pays 3,000 ℳ; each year a student may be hired away (0.12) into industry. NPCs accept half the time (twice for the Ambitious, half for the Honest).
- **Performance.** M10 roughly triples the NPC world (about 1,400 alive at the end against 390). What was done:
  - Caches that are rebuilt only when what they depend on changes: the living list, an index of each person's relationships, each advisor's students (updated in place from every assignment of `advisor_ids`), the lineage set, each university's full professors and each author's published work (counters bumped from `__setattr__` on the fields they read), and the equipment multipliers within the allocation and research phases. Each cached value has one slot, so nothing evicts it early and a resumed game sees the same values; a test plays a game with every cache thrown away each term and gets the same save.
  - **A background tier** (10): NPCs in careers and NPCs at the smaller half of the universities (by summed prestige) do a year's work in the summer term, with a budget that sums the year's three terms (income, need, stress and recovery for the year). Not the player's university, the lineage, the player's friends and rivals, or recruitment candidates. Chosen at the first term of each year and saved; anyone the player queues an interaction with or who joins the lineage is promoted at once.
  - **Result:** a game takes 61–63 s on the reference machine, against 19–27 s after Phase 0 (2.3× for career_arc, 3.2× for cautious). **10's target of 1.5× is not met.** The background tier saves little more than it does now: with every NPC away from the player in it, a game takes 56 s, because what remains is spread over the whole world (appointments, the yearly relationship drift, recruitment pools at fifteen universities, the policy's view). Next, if it matters: smaller recruitment pools at universities where nobody recruits, yearly relationship drift only among the foreground, and a cheaper view for policies.
- **Speed pass after M10** (profiled with cProfile on headless games; every change checked to leave games byte-identical, full saves of three policies compared against the M10 commit):
  - **Indexes kept current instead of rebuilt:** a world index of the living by university and post, updated from the same `__setattr__` hook (`POS_CHANGES`) and memoizing each query until someone moves or dies; faculty lists, professors for letters, academics for the drift and the candidate pool for a chair all read it. The relationship index is a dict per person (pruning is O(1)), and each advisor's current students are cached.
  - **Less Pydantic in the hot path:** assignment was already unvalidated; now a declared field is written straight into the instance dict, and the thousands of short-lived relationships a year are created without validation (`_new_relationship`; a test checks it equals `Relationship()`). Decisions in the view are copied by dump and validate (4× faster than a deep copy). Pydantic stays for saves and content.
  - **Smaller things:** discipline adjacency memoized per (pair, year); the yearly drift skips the prejudice lookup for pairs where neither holds one; cheap eligibility tests first.
  - **Parallel balance runs:** `python -m doktorvater.sim` plays games in one process per core by default (`--jobs N` to choose); rows come back in seed order, so the CSV is the same as a sequential run's (a test checks it). On the 24-core reference machine a 24-game read takes about as long as one game.
  - **Result** (interleaved runs, best of two): career_arc 69 s → 54 s a game, cautious 41 s → 32 s, against 27 s and 11 s after Phase 0 (2.0× and 2.8×). **Still not 10's 1.5×,** but per character the engine is now faster than after Phase 0: the world at the end of a game holds 3.4× the living and 3.9× the relationships. Getting to 1.5× means doing less per character, which changes the game (fewer recruitment candidates where nobody recruits, drift only among the foreground). Left for when it matters; balance reads are fast again through parallelism.
- **The background tier and school_builder:** in a 200-term check of school_builder on six seeds, turning the tier off gave a squeeze of 0.43 against 0.45 with it, and fewer terms without an heir (127 against 163 on average; the spread between seeds is 70–200, so six seeds can't tell). Left as it is; watch it in later reads.
- **M10 read** (12 games of `career_arc`, 6 of school_builder; medians, ranges in brackets):

  | Policy | Lineage share of home-field chairs | Nobel share | Doctors leaving within 5 years | Squeeze (M9) | Debt terms | Player money | Coping |
  |---|---|---|---|---|---|---|---|
  | career_arc | 0.23 (0.05–0.39) | 21% (4–43%) | 51.5% | 0.22 (0.22) | 104 | −602 ℳ | 7% |
  | school_builder | 0.23 (0.17–0.45) | 25% (14–36%) | 50% | 0.37 (0.33) | 131 | −3,766 ℳ | 8% |

  Against 10's targets: **dominance** is within a quarter to a third of the home field's chairs at the median (the lineage holds about as many chairs as in M9, 20 of 166 against 19.5 of 61), though single games reach 0.45. **Nobels** are at the 20% line (5–7 of 28; M9 13–14). **About half of doctors leave** academia within five years. Money doesn't pile up (no game ends above 1,300 ℳ), and the **squeeze holds** for career_arc; it rises a little for school_builder, mostly from terms without an eligible heir. A game holds about 345 people in careers at the end, 68 calls back over the game, about 20 named schools and 30–40 contracts; most women who took the doctorate have a career outside the universities.

## M11 decisions (provisional)

- **Emerging disciplines** (`content/disciplines.yaml`, `emerges`): a window `[from, to]`, parents, a trigger (published findings in the discipline's programs, and/or milestones of one program), a first chair, chairs per decade after it and a cap. At a year end within the window the discipline emerges if the trigger is met, and at the window's end regardless. History is present from the start (chairs at eleven universities). Physiology: 1840–60, from physics and chemistry (medicine isn't a discipline here), 20 findings, first chair Berlin. Physical chemistry: 1880–1900, two milestones of Chemical Thermodynamics, Leipzig. Psychology: 1875–95, from physiology (philosophy isn't a discipline here), 28 findings, Leipzig. In headless games they emerge about 1843–45, 1880 and 1876–82.
- **Before it exists** a discipline's problems are closed. Its programs' early named problems are tagged with a parent discipline (`discipline:` on the problem), so the work that makes the field can be done first; minor problems of those programs are generated in an active parent. `minor_from` keeps minor problems out before a year.
- **When it emerges:** the first chair is founded; then each year a chair is funded with chance `chairs_per_decade`/10 at the university strongest in the field and its parents, up to `max_universities`. NPCs in a parent with at least `migrate_share` (0.25) of their published credit in the new field's programs move into it, except chair holders and emeriti, who keep their chairs. The player is asked (move or stay). Policies move.
- **Programs:** 30 (from 9), 311 named problems; every discipline has at least four, each with 10–13 named problems (10 asks for 10–20). Nobel prizes now include physiology (Physiology or Medicine, 1901).
- **The content tool** (`python -m doktorvater.tools.content`): reports dependency cycles, prerequisites dated after the problem (taking emergence into account), problems unreachable before 1914, unknown fieldwork places, programs with no starting problem, emergence triggers that can't be met; warns on fewer than four programs or ten problems. `--tree [PROGRAM]` prints the trees with dates and tags.
- **Fieldwork** (`content/fieldwork.yaml`): four kinds (archive, dig, expedition, observation) with risk, illness, Erudition per term, Respectability on return, a chance of finding a new question, student affinity and training, a chance of a local collaborator and of an event; fifteen places. Setting out costs the problem's cost; a professor's leave costs 1 favor, or 1.5 Respectability without it. Away: no teaching, offices, advising, lobbying or appointment prompts; correspondence months count half; the problem makes progress only there (and NPCs plan as if they'd go: they choose fieldwork problems at half weight and set out when they choose one). Students go along as hands. A local scholar is a full character without a university, with their own research and credit. Officers (risk ×0.5, illness ×0.6) and craftsmen (progress ×1.2) have perks.
- **Fieldwork events** (`events.yaml`, hook `fieldwork`, filtered by kind and place with `data_in`): fever, an uncatalogued manuscript, a local scholar who knows more, the money running out, an unexpected find (an anomaly), robbery, the Vatican archives closed before 1881, and wars that end the trip (Italy 1848–49, 1866, Paris 1870–71, Greece 1897). Fired for the player and the lineage.
- **Not done:** coercive acquisition of objects as a ledger matter waits for empire (12); news reaching the traveller late is approximated by the halved correspondence.
- **Bookmarks** (`content/scenario.yaml`): five, as in 10. A first-year bookmark is a new game with another founder. A later one plays the world from 1810 with a fixed seed per bookmark, **with the scenario's founder played by the `cautious` policy** (the engine always has a player; 10 says "NPCs only", and this is the simplest way to get there), retrying the next seed if that lineage dies out. Then `seat_founder`: the old player becomes an NPC, the player's pending decisions, knowledge, ledger, favors, stress notes and queued interactions are cleared, the RNG is reseeded with the game's seed, and the founder is seated (an empty chair of the field at their university, or a new one) with an old teacher (an emeritus generated at the same university, named by the bookmark), a friend (+45) and a rival (−45) among the professors of close fields. If the founder's discipline hasn't emerged, it emerges then (the founder starts it). Historical events before the start were played by the pre-run's player and are not repeated.
- **Cost of a later start:** the 1879 pre-run takes about 34 s natively and about a minute in the browser; the world is 12.7 MB of JSON. It is cached in memory, and on disk for the terminal version (`saves/worlds/`, by bookmark and content fingerprint). The browser keeps it for the session only. If that's too slow, ship the pre-run worlds with the page. The web bundle now includes the sim package (the pre-run needs a policy).
- **A letter in confidence** (`frank_opinion`, M5) comes only from someone with a real connection to the candidate (`appointments.letter_connection`): the player sits in the hiring department, or in the candidate's own department, or is their friend, rival or teacher, or shared a teacher with them. Before, any lineage member close to the player could set it off for every list they were on, each term. Now there is one letter about a person for each rank of post (extraordinary professorship, chair), and none when the player is already asked to lobby on that vacancy. A one-year cooldown stays. Any connected candidate can be its subject, not only the lineage; affinity effects apply only to the player's own students, friendship to everyone. Three career_arc games went from 27–52 letters (about 2–12 people, up to 16 about one) to 3–15.
- **Policies and fieldwork:** a policy sets out alone for a current problem that needs the field, and drops it for the best other problem when it can't (no money); a problem it can't set out for scores nothing when choosing.
- **M11 read** (24 games of `career_arc`, 12 of school_builder; medians, ranges in brackets):

  | Policy | Lineage chairs at end (of all) | Lineage Nobels (of 42) | Squeeze | Debt terms | Player money | Coping | Extinct |
  |---|---|---|---|---|---|---|---|
  | career_arc | 28.5 of 261 (7–56) | 7 (1–17) | 0.22 (0–0.54) | 104 | −1,424 ℳ | 8% | 1 of 24 |
  | school_builder | 39.5 of 251 (11–70) | 10.5 (0–25) | 0.45 (0.22–0.67) | 200 | −2,870 ℳ | 9% | 1 of 12 |

  The world has about 255 chairs at the end (M10: 166). The lineage's share of all chairs is about a ninth, a little below M10's eighth. With physiology the Nobel pool is 42; the lineage's median share is 17% for career_arc and 25% for school_builder (one career_arc game took 17). The squeeze holds; money is a little tighter than in M10 (fieldwork costs). Terms without an eligible heir remain the largest part of the squeeze (median about 210 of 312). Disciplines emerge on schedule in every game checked.

## Playtest notes, December 2026 (provisional)

- **Occupations.** Someone who leaves the universities without a research career (a student who gives up the
  doctorate, a dismissed professor, a Privatdozent no career fits) gets an occupation from `careers.yaml`
  `occupations`: a name only, for the lineage and character screens (private tutor, civil servant, apothecary,
  works chemist, ...). It's picked from the character's id, not the game's RNG, so naming it changes nothing
  else. Characters who left before this have one worked out from the year they left.
- **Colleagues outside the universities.** Doctors in a research career (Gymnasium teacher, librarian, private
  scholar, ...) are visible, and listed as colleagues, when their field is the player's or at least
  `prompt_adjacency` (0.5) close. People with only an occupation aren't listed as colleagues.
- **Who is asked about a vacancy** (`appointments.has_a_say`): the player's own field always; at their own
  university also a field at least `prompt_adjacency` close; anywhere, a field whose journal they edit, or one where
  their published work (importance estimate x credit) reaches `prompt_contribution` (5). Academy membership no
  longer brings every chair at home. The player's own candidacy is always asked about. The same rule gates
  letters in confidence. This also means a teacher isn't asked about their student's chances in a far field.
  Philology and mathematics are 0.05 apart, so a philologist isn't asked about mathematics; if that's wanted, it
  needs an adjacency value, which would also affect calls across fields.
- **Declined posts.** Turning down a call (player or NPC) is remembered in `state.declined_posts` as
  university, discipline and rank: that department doesn't consider them for that post again, for good.
- **Lesser calls.** A call to a department of less standing than one's own (its prestige in the chair's field
  against one's department in one's own field) costs the Ambitious no stress to decline (`decline_lesser_call`),
  and accepting it brings them no relief (`accept_lesser_call`).
- **Stress on hover.** Decision options carry a `tip`: the stress for the player and why, the stress an event
  option's effects bring to anyone (including "perhaps" for chance effects), or "No effect on your stress". Labels
  show only the net figure. Rushing and the priced interactions (share a result, gracious letter, reconcile,
  lobby against) show theirs on hover too.
- **What interactions brought.** At the end of the allocation step, the interactions finished that term are
  summed up in one notice: what the log says came of each, with friendship, a student's affinity and the
  player's stress as they moved.
- **Open-ended fieldwork.** The player pays a term at a time (the trip's cost spread over its usual length) and
  stays until the problem is closed (by them: "the work is done"; by anyone else: "someone else has answered the
  question"), until the money for the next term isn't there, or until they come home (`ComeHome`). The salary
  goes on; lecture fees stop. NPCs do the same since the expeditions playtest note below.
- **Dark pages by default** in the browser; the Game menu switches to light ones (kept in localStorage).
- **Trait and background hover** (`engine/glossary.py`): a trait's text is its description, its `effects` lines
  (new in traits.yaml: a few words with a direction, written by hand since trait mechanics live in code), and what
  stress.yaml says costs or relieves it (named by stress.yaml `choice_names`). A background's is its gifts as
  arrows (two for 3 points or more), its Romantic or Rationalist lean, and its means. Directions only, no numbers.
  Effects that touch only NPCs say "In others:".
- **Choices show which way they move things.** Event options' hover adds, as arrows: stats, prestige, favor,
  influence, money, conviction, Romantic lean, friendships (groups named by their filter, e.g. "liberal scholars"),
  a student's affinity, a candidate's chances, traits gained, leaving the university; "Perhaps:" for chance and
  check branches. Hidden things (the ledger) stay hidden.
- **Friends and rivals.** Once a term, a notice lists friendships and rivalries made or ended since the last
  (`relationships.bond_news`, against `state.player_bonds`). A bond already told of lasts until the friendship moves
  10 points back past the line, so it doesn't flicker. The first look, and a new player, are silent.

## D1 decisions (provisional)

- **Currents** (`content/currents.yaml`): eight (Romanticism, liberal vs. conservative, the national question,
  confession and state, the social question, science and faith, Bildung vs. utility, emancipation). Each has two
  poles, a temperature curve (keyframes, linear between) plus dated shocks that fade by `shock_decay` a year, and
  heat added by play (events' `heat` effect, fading by `heat_decay`). Hot is 60+. Temperatures are cached per term.
- **Positions are derived, not stored**: from ideology, confession, the Romantic axis and conviction (scaled
  0.4 + 0.6 x conviction, except Romanticism, which is the Romantic axis itself), plus a slow `current_drift` from
  public stands and colleagues. Saves carry only the drift.
- **Public reputation** per faction (liberal, conservative, catholic, national, radical): a stand moves it by
  `rep_per_stand` x how much the faction cares x (0.5 + heat) x stature (0.6 unknown .. 1 eminent). Publications on
  programs tagged with a warm current add a little on the side the author stands. **The eminent are known for their
  views**: each year a professor of prestige 80+ gains standing along their positions on currents at 30+ degrees
  (`rep_eminent`, full from prestige 160). Added after the first read, where eminent NPCs had no standing at all
  because only stands in events counted and NPCs rarely face them. Reputation fades by 8% a year.
- **What reputation does**: lecture fees x (1 + net standing x `lecture_fee_per_rep`), two-sided (distrust counts
  half), at most ±25%; cultivated favor x the government's factions' view; ministry appointments x the same; a
  faculty's camps weigh in on its votes. The first read had lecture fees up to +50% and the squeeze fell to 0.14;
  halved and made two-sided, it recovered.
- **Stance stress**: a stand against one's own position costs stress (`stance_stress` x distance), except on
  options that already price it through `against_ideologies`. Tips show the stand and the factions it moves.
- **Temperament**: NPCs choose event options weighted also by agreement with the option's stance (exp(1.5 x
  agreement)).
- **Hot currents** bring a `public_declaration` event (sign for one pole, the other, or neither) with chance
  `declaration_chance` a year each.
- **Friction**: colleagues far apart on hot currents lose a little friendship each year (`friction` 2), halved
  between friends. 6 was too strong (it overrode ideology drift).
- **The salience gate** (`engine/systems/salience.py`, run first in `prepare_next_term`): real choices are scored by
  closeness (own and played 3; friends, rivals, grand-students 2; colleagues 1; the same field 0.5), base weight
  by kind, the heat of tagged currents x how firmly the player holds them, and +0.5 if held over. The player sees
  at most `prompt_cap` (default 3, 2..5 via `SetPromptCap`, "Ask me less / more" in the Game menu) beyond the
  exempt kinds (notices, own research, recruiting, succession, credit, career, paradigm, editor offers and other
  choices that only the player can make). The rest are held over once, if they can wait (events, invitations,
  requests) and no vacancy is at stake, or settled by default (stay out of appointments, decline calls and
  invitations, accept submissions, abstain from votes; events take the NPC choice). Settled ones are listed in one
  "Settled without you" line. Own-hook events (fieldwork, interactions, episodes, encounters) are never gated.
- **Read** (12 games each, career_arc; base = before D1):

  | | base | D1 first | D1 final |
  |---|---|---|---|
  | decisions per term, median / p90 | 2.58 / 6.83 | 2.42 / 4.08 | 2.08 / 4.17 |
  | squeeze share | 0.27 | 0.14 | 0.19 |
  | player publications | 8.8 | 10.5 | 10.1 |
  | played-character publications | 37.3 | 38.5 | 44.4 |
  | founder's doctorates | 16.0 | 18.1 | 16.4 |
  | home-field lineage share | 0.24 | 0.32 | 0.30 |
  | appointment prompts a game | 409 | 230 | 186 |

  Targets: median ≤ 3 and p90 ≤ 5 met. The squeeze dips (0.27 to 0.19): fewer settled-for-you appointments means
  fewer bad surprises, and public standing still lifts income a little; watch it in D2. Temperatures by decade
  (base curves, no play): liberal vs. conservative peaks at 90 in 1850, national 99 in 1866, confession 109 in the
  Kulturkampf, the social question 71 in the 1880s, emancipation 86 in 1882, Bildung vs. utility 80 in 1890,
  Romanticism falling from 75 to 26 by the 1860s and rising again by 1900. Eminent professors (prestige 150+): after
  `rep_eminent`, a sample game in 1870 has every one of the top fifteen with signed standings of 10+ with two to
  five factions, varying by ideology and confession.

## D2 decisions (provisional)

- **Figures** (`content/figures.yaml`, 23): real people as landmarks, with dated places and the universities within
  reach of each (Goethe at Weimar, near Jena, until 1832; Hölderlin in the Tübingen tower until 1843; the Mendelssohns
  in Berlin and Leipzig; Wagner in Dresden, Zurich, Munich, Bayreuth). No simulation: they don't age, move or act
  beyond what the file says. Some are **patrons** (Alexander von Humboldt, Altenstein, Maximilian II, Werner
  Siemens, Althoff, ...) with years, fields, a camp of the public, a grant and views; Wagner **feeds on**
  philology's medieval programs (from 1850 its authors gain national standing through him).
- **Circles** (`content/circles.yaml`, 7): salon, Musikverein, the Naturforscher (from 1822), the Philologists'
  assembly (from 1838), a Stammtisch, a student corporation (to age 30), the academy (members only). The player
  picks one (`SetCircle`; Allocation tab; `c` in the terminal UI). Cultivate months then also bring slow Charm or
  Inspiration, standing with the circle's camp, friendships with colleagues of like taste (Romantic axis within
  0.7), and an **encounter** with chance 0.3 x months (at most 0.5; at most one a year).
- **Salon hostesses**: each town's salon has one, an NPC made the first time she's needed (a woman with the
  occupation "Salonnière", no university post). As a friend she doubles the chance of encounters.
- **Encounters** (34 events, hook `encounter`, never gated): chosen by weight among the documented episodes open to
  the player's circle, year, figure within reach (`figure_near`) or alive (`figure_alive`), and field
  (`player_discipline`). Ten reach every university town (Wartburg 1817, Hambach 1832, Strauss's Life of Jesus,
  Cologne Cathedral, Liszt's tours, Kosmos, the Germanists at Frankfurt, the materialism dispute, the Schiller
  centenary, Darwin at Stettin). Real people act only through what they did and made; nobody is given invented
  speech. New effects: `fodder` (the player learns open questions of a program) and `patron`.
- **Patrons**: take up a young scholar (45 or under) whose important finding (estimated importance 6+) in their
  fields came out in the last two terms (chance 0.3 a year each), or through an encounter. One patron at a time.
  Strength 0..100 rises with correspondence months (at least 0.5 a term) and cools without them. Each year: a
  grant, favor, standing with the patron's camp, a pull on the protégé's views; a word in appointments in the
  patron's fields (score + `patron_standing` x strength); a share of fieldwork costs. It ends when the patron dies
  or leaves office (stress, a notice), or when the protégé's standing with the patron's camp falls below -15.
- **Read** (12 games, career_arc; D1 final against D2):

  | | D1 | D2 final |
  |---|---|---|
  | decisions per term, median / p90 | 2.08 / 4.17 | 1.83 / 3.92 |
  | squeeze share | 0.19 | 0.26 |
  | player / played publications | 10.1 / 44.4 | 9.2 / 35.2 |
  | founder's doctorates | 16.4 | 14.0 |
  | encounters (played characters, a game) | | 2.4 |
  | patrons taking up a played character / anyone (a game) | | 0.8 / 30 |
  | eminent (prestige 150+) with clear standing (10+) in two camps | 0 | 0.55 |

  Targets: encounters come a few times per game for a policy that spends only 0.3 months a term cultivating, at
  most one a year; a player who puts a quarter of their time into a Berlin salon met Heine's letter and Fanny
  Hensel's Sunday music within ten terms. Cultivation costs research: the squeeze is back to its pre-D1 level
  (0.27). Played-character publications fell (44 to 35), partly noise between runs of 12 games and partly the months
  now spent in circles; watch it. `rep_eminent` was raised from 4 to 6 to bring eminent standing to about half;
  "typical" is not yet two to three camps for all.

## D3 decisions (provisional)

- **Data** in `content/doubt.yaml`: flaw weights by field, which stats catch which flaw, each field's replication
  verb and noise, and every number below.
- **Flaw types** are drawn when an unsound finding is made (mathematics: no artifacts; chemistry and physiology:
  mostly artifacts; philology and history: mostly literature). **Core** findings: no prerequisite inside their
  own program, or two or more problems in it rest on them.
- **Noticing** happens when someone reads (the player: three findings a term among those their problem rests on
  and the top fifteen of their field; NPCs who read: one a year with chance 0.25), builds on a finding (one month's
  worth), or fails to build on it (four months' worth). Chance 1 - exp(-0.35 x months x sensitivity x scrutiny),
  where sensitivity is the weighted stats / 10. False flags come at 0.04 a month, x (1 + 0.12 x (Insight -
  Rigor)) x scrutiny². Scrutiny: rivals x1.6; friends x0.6; teacher, student or co-author x0.6; across a
  paradigm contest x1.4. The player hears of a new doubt only if it is clear (0.5+) and the work matters (estimated
  importance 3+, or their own problem rests on it); faint ones show in the Literature tab.
- **Gate**: the player may replicate anything (time is the gate), but may attack only with a doubt of 0.35+ and a
  reading that doesn't support. NPCs replicate only what they doubt (0.5+, chance 0.25 a term), plus rare routine
  checks (0.003 a term). The old random replications and their direct confidence changes are gone; a replication
  is private until acted on, and only confirmations and attacks count as the public record.
- **The reading**: truth (±1) + noise + bias. Noise: the verb's sigma x (12 / Rigor)^0.7 x (1 + 0.25 ln(difficulty /
  100)) x 1.4 without the apparatus. The first try scaled linearly with difficulty, which made readings near random
  (difficulties run 90 to 860). Bias: deference (0.35 x author prestige / 200, not for the Combative or
  Ambitious), friendship, hostility, the other side of a paradigm. Repeated replications average. Bands: strongly
  supports (1+), leans toward supporting, inconclusive (±0.35), leans against, strongly against (-1). The
  overconfident (Inspiration 4+ above Rigor) see "leans" as "strongly".
- **The five choices**, unanswered, are not lapsed: decisions must be answered before the term advances, so
  "lapse to Sit" didn't apply. Sit: Erudition +0.05; an omission on the ledger if the reading is -1 or lower and the
  estimated importance 6+. Support: confidence + 1.2 / (1 + 0.3 x earlier supporters); prestige 1.5 x importance
  / (1 + earlier supporters); a rival's support counts 1.5x and warms more; supporters lose importance x strength
  when the finding falls. Letter: a quarter month of correspondence; the author concedes (more likely if they
  half-know: unsound and Rigor 14+), patches, replies or digs in (a hidden ledger act if they half-knew). Hand
  on: a student or friend in the field publishes a correction; 30% that it comes out.
- **Attacks**: persuasion log-odds = -0.3 + 1.6 x reading strength + Rigor, Charm, 0.3 x log standing ratio,
  friends in the field, earlier public failures, minus a core finding's defence (0.35 x log(1 + members working on
  the program)), plus 0.8 with an alternative program of one's own, minus the intensity's threshold (query -0.3,
  correction 0.8, full 1.6). Persuaded: a full refutation refutes; a correction or query lowers confidence.
  Prestige for the attacker scales with how much was built on it; punching down pays 0.3x; failing costs prestige
  and stress. Vindication: an unheeded attacker gets credit when the finding later falls; a sound finding refuted
  comes back (rehabilitated, 8% a year once ten years have passed and its question has been answered again soundly),
  and those who persuaded the field lose prestige, with a hidden ledger act.
- **Authors answer**: concede, reply, patch, audit the attacker, or ignore. A reply becomes a **Streit** (two to four
  terms; friends take sides; both under strain; then the field decides again) only when one side has prestige 120+;
  otherwise it is a short rejoinder. The first read had twenty Streits a game; now about seven.
- **NPCs attack** only when the reading against reaches 1.1 + 0.4 x author prestige / 100 + Forbearance, lowered
  by hostility, Rigor under 10 and, for the ambitious and inspired, an eminent target, and the estimated importance
  is 4+ (or a grudge drives it). Strong supporting readings are confirmed in print 40% of the time; readings
  against otherwise lead to a letter (40%) or silence.
- **Programs**: anomalies (+0.1 a doubt, +0.5 a failed build, +1 an attack, x2 if persuaded; -0.15 per result
  that holds; x0.85 a year) feed the paradigm's strain (x0.08, at most 1.5). **Latent doubt** is the doubts nobody
  acted on. A **wave** releases them (up to three attacks, each with chance 0.2) when the program's eminent head
  (prestige 100+) dies or retires, when someone of prestige 150+ persuades the field against a core finding, or
  when its paradigm falls (then readers in the field also get new doubts about its top findings). A program's
  latent doubt must be 2.5+, and waves come at most once a decade per program.
- **D3.10 self-audit** is in: before publishing, the player may catch their own error (by flaw type and stats) and go
  back to work keeping two thirds of the progress, or publish anyway (a hidden ledger act).
- **D3.9** is only partly in: paradigm bias in readings and scrutiny. Persuasion per audience (incumbents, the
  young, patrons, the public) is not built; persuasion is one number for the whole field.

### D3 read (12 games, career_arc unless noted; d2d is the read before D3)

| | before D3 | D3 career_arc | D3 polemicist (first version) | after D4 tuning, career_arc | after D4 tuning, polemicist (first version) |
|---|---|---|---|---|---|
| replications in the world | 641 | 157 | 163 | 170 | 178 |
| refuted (of them sound) | 126 (31) | 108 (23) | 117 (23) | 116 (22) | 129 (24) |
| public attacks a game | — | 72 | 82 | 79 | 88 |
| attacks per field-decade | — | 0.86 | 0.97 | 0.94 | 1.04 |
| persuaded | — | 61% | 66% | 71% | 69% |
| grudge share | — | 4% | 3% | 6% | 4% |
| in waves | — | 33 | 35 | 37 | 39 |
| Streits a game | — | 6.9 | 7.6 | 7.7 | 9.3 |
| supports | — | 85 | 81 | 92 | 90 |
| played characters' attacks | — | 0.25 | 8.7 | 0.08 | 10.0 |
| their net prestige from attacks | — | — | — | -1 | +330 |
| sat-on omissions (ledger) | — | 1.9 | 0 | 2.1 | 0 |
| rehabilitated | — | 13.8 | 13.6 | 12.3 | 14.8 |
| player prestige at the end | 373 | 481 | 522 | 466 | 432 |
| decisions/term, median (p90) | 1.83 (3.92) | 1.83 (3.83) | 1.92 (4.08) | 2.25 (3.92) | 2.08 (4.17) |
| squeeze | 0.26 | 0.20 | 0.20 | 0.13 | 0.13 |

- **Targets.** Attacks run about one per field-decade, inside "0 to 3". The grudge share is small (4–6%), well
  under a third: attacks come from readings, not from bad blood. career_arc never attacks; it supports a few
  results a game. Supports have diminishing returns (the tests check it).
- **Polemicist and critic.** The first polemicist attacked on every reading that did not support, strong ones
  included, and came out ahead (522 against 481), because a strong reading against is usually right. The spec's
  polemicist attacks on *weak* readings, so it now attacks only on "inconclusive" or "leans against"; a new
  `critic` policy attacks only on "strongly against". Persuasion now weighs the reading more (1.6, was 1.2) and
  standing less (0.3, was 0.6), with a base of -0.3. Final read (12 games each, after D4):

  | | career_arc | polemicist (weak readings) | critic (strong readings) |
  |---|---|---|---|
  | attacks by the played characters | 0.1 | 6.5 | 3.9 |
  | their net prestige from attacks | -1 | -7 | +131 |
  | player prestige at the end | 466 | 490 | 421 |
  | player published | 12.3 | 10.6 | 10.3 |
  | squeeze | 0.13 | 0.15 | 0.25 |

  Attacking on weak readings loses on balance; attacking on strong ones pays. End-of-game prestige spreads too
  widely between games (190 to 730) for twelve games to rank the policies; the attack ledger is the cleaner
  measure. The critic's replications every three terms cost research (fewer publications).
- **Refutations** fall a little and many fewer replications happen, because NPCs now replicate only what they
  doubt. A fifth of the refutations are still of sound work. Those are rehabilitated a decade or more later,
  about twelve a game, and the attackers lose standing for it.
- **Streits** run about eight a game against the spec's one or two a generation. They are limited to eminent
  parties (prestige 120+), but the world has many eminent professors. A read with the head of the field only
  would cut them further; left for playtesting.
- **The squeeze** fell from 0.20 to 0.13. Its setback term counts scoops and refutations, and refutations of the
  player's work are rarer now that NPCs replicate only what they doubt. The per-game spread is 0.00 to 0.51, so
  the difference is about one standard error. Watch it; if it holds, the setback term needs public attacks and
  failed builds as well.
- **Headless time**: two career_arc games took 331 s against 297 s before D3 (1.11×, inside the 1.2× budget).

## D4 decisions (provisional)

- **Two structures.** Genealogy (`advisor_ids`) is untouched and still drives the Reckoning, the lineage score,
  the ledger and every balance tally. Schools are new: `state.school_units` (id, founder, head, parent, relation
  to the parent, members, cohesion, status). The M10 school names (`state.schools`, by founder) are kept and
  reused as a unit's name once it earns one.
- **Membership is incremental.** At year end every new doctoral student without a school joins their first
  advisor's school; an advisor without one founds it. The player's lineage founder always heads a school.
- **Cohesion** = 1 - 0.025 per living member beyond six - 0.2 per mean generation from the founder beyond the
  first (floor 0.05). Large, old schools fray, so they branch.
- **Split pressure**, for a member with students of their own or a chair: coldness toward their teacher (or the
  head, if the teacher is dead) / 40, +0.3 for a different politics, +0.8 for the other side of a paradigm contest,
  +0.3 for working in another program than the head, +0.8 x (1 - cohesion), +0.2 for the very inspired and
  undeferential. At 1.4 or more, a 12% chance a year to found a **cadet school**. Their own students go with them.
  Not the player: a player character stays in the school they inherit; their students may leave it.
- **Cadet states**: cordial unless the founder's friendship with their teacher is below half the rival threshold;
  hostile then; a hostile founder who is Combative or very inspired renounces in public 30% of the time
  (**apostate**, friendship -30). A hostile or apostate founder gets doubts (0.6) about the two most important
  core findings of their old teacher: the Oedipal motive feeds D3.
- **The master's verbs** (decision `cadet_split`, for a hostile split from the player's school or by the player's
  own student): try to make peace (a quarter month of correspondence; Charm and the other's Forbearance decide),
  withhold your recommendations (their appointment score loses a fifth of your prestige), fight for the students
  (each follower comes back with chance 0.35), or let it be. Cordial splits are a notice. A **deathbed
  reconciliation** (30%) turns a hostile cadet cordial when its founder or their old teacher dies.
- **Dormant** when no living member holds a post (Privatdozent to emeritus) or has a doctoral student; **extinct**
  after fifteen years with no new doctoral member. **Revival** (the Mendel pattern): an extinct school whose
  founder left a sound finding of true importance 8+ may be taken up by a young Privatdozent of the field without a
  school, 1% a year.
- **Interest and the stake test** (D4.5): `schools.stake_ids` is the player's direct students and teacher (wherever
  they went) plus members of the player's school within two steps (grand-students, fellow students). Friends and
  rivals are tested separately, as before. The stake set replaces the whole-lineage set in appointment prompts,
  the lineage marks on candidate lists ("your school") and the salience closeness. A first try used the whole
  school as the stake: the player's school grows to about 250 members in a career_arc game and prompts rose
  (197 against 172). `schools.interest` (0..1, decaying with distance, plus friendship) is there for later systems.
- **The optional heir-line rule** (play on as a cadet founder when the heirs die out) is not built (off by default
  in the spec).
- **Views**: `PlayerView.school` (name, head, living members, members in posts, a cohesion word, cadets);
  `LineageNodeView.school` ("your school", another school, with "hostile" or "apostate", or "drifted away"). The
  web and terminal lineage views show the school line and a School column.

### D4 read (12 games, career_arc; d3 is the D3 read, d1b the D1 read)

| | D1 | D3 | D4 |
|---|---|---|---|
| schools (2+ members, or a cadet) | — | — | 196 |
| of them extinct at the end | — | — | 46% |
| median size (largest) | — | — | 6 (258) |
| schools of 10+ with a cadet | — | — | 31% |
| cadets a game (hostile, apostate) | — | — | 61 (18.5, 1.0) |
| revivals | — | — | 0 |
| appointment prompts a game | 186 | 172 | 198 |
| decisions/term, median (p90) | 2.08 (4.17) | 1.83 (3.83) | 2.25 (3.92) |
| founder's doctorates | 16.4 | 20.5 | 21.3 |
| home-field lineage share | 0.30 | 0.19 | 0.27 |
| player published (played characters) | 10.1 (44.4) | 12.4 (34.8) | 12.3 (37.5) |
| squeeze | 0.19 | 0.20 | 0.13 |

- **Genealogy dominance unchanged**: lineage tallies don't read schools; the home-field share moves with the game
  (0.02 to 0.47 between seeds).
- **Heavy tail and extinction**: the median school has six members and the largest about 250 (the player's, which
  is never split from the top); nearly half die out within a game. Revivals are rare by design and none happened
  in twelve games.
- **Cadets**: about a third of the schools of 10+ members produce one, at the top of the spec's starting range (a
  fifth to a third). About 30% of cadets are hostile.
- **Prompts did not fall.** The prompt rule (`appointments._stake`) never used the whole lineage: it asks when the
  player's own students, co-advised students, played characters, friends or rivals are in the running, and that
  is already narrower than the school. What moved the count is the number of students (founder doctorates 21
  against 16 in D1), and the per-game spread is 77 to 291. The stake set now uses the school (candidate marks,
  salience closeness); a narrower prompt rule would have to drop co-advised students, which the spec keeps.
- **Headless time**: one career_arc game took about 100 s, as before D4.

## D5 decisions (provisional)

- **Data** in `content/advising.yaml` (styles, the dyad and bond settings, contact), `interactions.yaml` (tiers),
  `fieldwork.yaml` (windfalls, trait perks) and `events.yaml` (16 dyad, 12 bond, 8 chain and 6 field events).
  Engine: `engine/systems/dyads.py`.
- **Dyad events** (D5.1): each term, each of the player's students has a 15% chance to be the occasion (a
  cooldown of five terms per student, at most one a term). The occasion carries how the pair differ: method
  (Insight minus Rigor five or more apart), politics, religion, money (no stipend and under 300 marks), age (24+),
  background, outgrown (the student's Insight three above the teacher's), affinity band, strain, the teacher's
  style. Events filter on these (`data_in`) and on the student's own traits, and **one** event fires per occasion
  (`ONE_PER_HOOK`), chosen at random among those that fit. They are the player's own (not gated by salience).
  Families covered: marriage, a daughter, a family recall, the Demagogue persecutions (1819–35; silence is an
  omission on the ledger), a public disagreement, speculative and pedantic method, priority, poaching by a rival,
  breakdown, rent, a crisis of faith, a confessional condition of appointment (before 1869; the student decides,
  and advising them to accept is a ledger act), the student who outgrows you, and one event each for the
  hands-off and labor styles. Not built: the student's failed replication of a famous result (D3.3 link).
- **Styles** (D5.1): balanced, hands-off (affinity x0.7, training x0.75, Inspiration +0.12 a term), close
  supervision (affinity x1.3, training x1.2, Inspiration -0.08), patron (affinity x1.2, 150 marks a student a year,
  the player's recommendation x1.4 in appointments), students as labor (30% of each student's research months go
  to the player's problem at 0.6 efficiency, affinity -2.5 a term). Student traits take to a style (x1.5) or chafe
  (x0.5). A command (`SetAdvisingStyle`), a picker on the Students tab, the `v` key in the terminal.
- **Tiers** (D5.2): the allocation already measures months as floats, so touches cost 0.1 with no new unit. Touch:
  write, ask what they're working on, a gracious letter, ask a student what they want, write to an author about a
  doubted result. Engage: share a result, a recommendation, reconcile, talk about the future, lure, lobby, a gift
  (300 marks), host a seminar evening (same university). Invest: visit away, mentor closely. Each further
  interaction with the same person in a term yields x0.6 of the last (friendship and affinity gains). Contact by the
  player within three terms slows the yearly fading at a distance to x0.3.
- **Chains** (D5.2): an effect `chain` schedules a follow-up event (hook `chain`) for the same roles some terms
  later; a visit away (20%), close mentoring (15%) and a seminar evening (10%) start one; bond events start others.
  Chains: a quarrel or an idea after a journey, a loan repaid or not, an invitation and a falling-out, what came of
  close work, an argument that went on by letter.
- **Bond events** (D5.3): 15% a term, one friend (35+) or rival (-35 or below) of the player's, a cooldown of six
  terms per person; data: friend or rival, same university, school, problem, discipline, 60 or older. Through the
  salience gate. Relationships transform: a quarrel, a race to print or a vote for a rival turns a friend cold; a
  sickbed visit, a truce letter or a warning about a student's plagiarism can turn a rival into a friend. A duel only
  for young men before 1850, 3% fatal.
- **Expeditions** (D5.4): digs and expeditions got windfalls (8% and 12% a term: a third of the difficulty,
  prestige, Inspiration), higher find chances, and a lower base death risk (expedition 0.015 a term down to 0.004,
  because a nine-term expedition at 0.015 killed one leader in eight). New events: shipwreck, arrest by the
  authorities, revolution at home (1848–49), a collection to ship home, a sight worth the journey, a student's
  fever (whose death is a ledger act and a stress source; a student killed by the base risk too). Trait perks
  (courageous, eccentric: more finds and more risk; cautious: fewer finds, less risk; drinker, melancholic: more
  illness). Every dig and expedition is recorded (`state.trips`).
- **career_arc** now writes two letters a term to friends not written to in three terms, visits its closest friend
  every two years, asks each student what they want once a year, and hosts one seminar evening a year.
- **Departures are rare on purpose.** In the first read, being called home and being poached were a third of all
  advising events, and the founder trained a quarter fewer doctors. Now being called home needs a craftsman,
  peasant or pastor's background (chance 0.4), and poaching needs low affinity (chance 0.5).
- **Open:** seed 2 ends in its first term: the founder (35) dies of ordinary mortality before he has any student,
  and the lineage is extinct. That was possible before D5 too (D5's extra draws only moved it onto this seed).
  A grace period for the founder's first years would stop it; it is left alone for now.

### D5 read (12 games, career_arc; d4b is the D4 read)

Seed 2 (the founder's death in the first term) is left out of the averages marked *.

| | D4 | D5 |
|---|---|---|
| player's touches, engages, invests a game | — | 331, 6.5, 8.8 |
| advising events a game (per doctoral student of played characters) | — | 67 (0.75) |
| bond events a game; chain events | — | 30; 7 |
| digs and expeditions a game (world); leaders who died | — | 78; 1.3% |
| finds and windfalls per term away: suited leaders, unsuited | — | 0.58, 0.39 |
| prestige gained over a trip and three years: suited, unsuited | — | +4.9, +1.2 |
| appointment prompts a game | 198 | 163 |
| decisions/term, median (p90) | 2.25 (3.92) | 2.50 (4.08) |
| founder's doctorates* | 21.3 | 20.4 |
| player published* (played characters) | 12.3 (37.5) | 11.8 (38.8) |
| squeeze | 0.13 | 0.06 |

- **Tiers**: the policy touches about once a term and engages and invests a few times a decade. A
  touch-everyone strategy doesn't pay, because each further contact in a term yields x0.6. Another reason is that
  a touch's friendship gain (0.1 months x 40) is small next to proximity and shared work.
- **Advising events**: 0.75 per student over a doctorate of about four years: a few per student career, as targeted.
- **Expeditions**: deaths are rare (1.3% of trips) and the spread is wide (standard deviation 1.1 finds a trip
  against a mean near 1). Suited leaders find more and gain more prestige; unsuited leaders gain about nothing,
  slightly short of the spec's "negative". Making the unsuited lose would need a prestige cost of failure, which
  is left for now.
- **Squeeze** fell to 0.06. Its per-seed spread is 0 to 0.48 and it moves with the refutation count. It is not
  yet clear whether that is D5 (more months spent on people) or noise; watch it in D6.
- **Headless time**: about 105 s a game, as in D4.

## D6 decisions (provisional)

- **Four new disciplines, each with a mechanic of its own** (rule 7). Settings are in `content/fields.yaml`; the
  programs, paradigms, journals, apparatus, institutes and chairs are in the usual files.
  - **Natural history** (from 1810): 7 programs.
    - **Paradigms:** natural theology, challenged by descent with modification (hinge: the origin of species, 1859); catastrophism, challenged by uniformitarianism (hinge: present causes, 1830).
    - **Mechanic, collections** (`systems/collections.py`): a collection is an equipment kind (`collection`), so its levels already multiply research and gate problems that need specimens (`min_equipment`). It grows with care (0.15 a year per natural historian with a post), what expeditions ship home (0.3 a find, 0.5 a windfall) and bequests (2% a year). Fire takes half (0.4% a year), and neglect takes it away when nobody works there. Re-examining the type specimen: a reading of a natural-history finding is sharper by 1 + 0.08 × the reader's collection level.
  - **Philosophy** (from 1810): 7 programs.
    - **Paradigm:** idealism, challenged by back-to-Kant (hinge: the critique as method, 1860).
    - **Systems:** problems of type `system`. Systems are named for what they argue, not for historical authors: the game's philosophers are its own.
    - **Mechanic, reception cycles** (`systems/reception.py`): a published system's public reception moves 25% a year toward a target. The target is fit with its program's hottest current (0.35), the share of philosophy chairs its school holds (0.4; a quarter counts as all), its disciples' prestige (0.25) and the ministry's favor (+0.1). A hidden coherence (soundness and true importance) weighs 0.1 at first, growing to 0.7 over 60 years, so a system can fade and return. A refuting critique halves the target. Its living authors gain prestige above 0.4 and lose it below. Coming into fashion, going out of favor and returning are news (hysteresis: once each per cycle). Critique uses the D3 machinery with the verb "write a critique" and the widest noise (sigma 1.2).
    - **Not built:** the ministry imposing a philosopher (Schelling 1841) as its own event; the existing ministry intervention covers it generically.
  - **Political economy** (from 1810): 5 programs.
    - **Paradigm:** the sciences of the state, challenged by marginalism (hinge: the utility of the last unit, 1871).
    - **Mechanic, policy influence** (`systems/commissions.py`): seven commissions and posts (the customs union, poor relief, the Prussian statistical bureau, the gold currency, the 1879 tariff, the workers' inquiry, workers' insurance). Each has years, polities, seats, pay, prestige and the currents a seat stands on. Seats are offered to one of the three most eminent eligible (15% a year per open seat). A seat takes 20% of research months off the top, pays and brings prestige each year, and is a public stand. The player is asked.
    - **Contested:** political economy is read 1.6× as hard in doubt (philosophy 1.2×).
  - **Engineering** (from 1825): 5 programs.
    - **Paradigm:** technical mechanics, no challenger.
    - **Mechanic, the status gap:** four Technische Hochschulen (Karlsruhe 1825, Hanover 1831, Munich 1868, Berlin-Charlottenburg 1879, `kind: technische_hochschule`). They have money and a machine laboratory. Until 1899 they take no doctoral students, a TH professor counts 0.7× in a university's call, and TH publications bring 0.85× the prestige. Engineering firms (Borsig, Siemens, Krupp, MAN, Linde, AEG) offer the M10 contracts, which serve as patents: money against a publication delay.
- **History and criticism** already had five programs with archives, digs (Olympia, Pergamon) and source criticism (M11). D6 adds Strauss-type biblical criticism inside philosophy's left-Hegelian program (the life of Jesus, 1835, requires the phenomenology), so it falls under reception and the science-and-faith current. It is not a new history program.
- **No medicine:** physiology emerges here from physics and chemistry (M11), so it has no medical parent.
- **Law and theology are not built.** D7's Kulturkampf touches Catholic scholars generally (registered religion, the confession current), which needs no theology faculty. Theology's church veto would be the first thing to add if D7 wants Catholic theology chairs.
- **Chairs and growth.** Philosophy gets chairs at 11 universities, natural history at 9, political economy at 5, and engineering only at the THs: 114 chairs at the start against 78. Chair growth (`institutions`) is per university and discipline, so more fields would have doubled new chairs. The growth and catch-up chances are scaled by min(1, 6 / active disciplines) (`reference_disciplines`): the same ministries' money, shared among more fields.
- **Ten named problems a program**, as the validator asks: 551 named problems in all (D5: 368). All are dated
  and checked against their prerequisites by the validator.
- **A D3 fix found here:** when a paradigm was adopted, the old programs' findings were reinterpreted and doubted.
  The hinge that founded the new paradigm sits in an old program, so it was doubted too, and its founder could be
  refuted out of all prestige by the change they caused. The hinge is now spared (`doubt.reinterpret(spare=...)`).
- **Open: the founder's early death makes the reads noisy.** Mortality draws one number per living character a
  term from the shared stream, so any change in the population reshuffles which draw the founder gets. In the D6
  read five founders of twelve died before 1830 (D5: one), and their doctorates fell with them. A keyed draw per
  character and term (derived from the game seed) would keep each character's fate fixed across content changes
  and make reads comparable. It would bend "one seeded RNG" (still seeded, still reproducible), so it is left for
  a decision.

### D6 read (12 games, career_arc; d5c is the D5 read)

| | D5 | D6 |
|---|---|---|
| ordinarii at the end: natural history, philosophy, political economy, engineering | — | 21.5, 21.3, 15.8, 14.5 |
| emptiest discipline's share of chairs, against its share at the start | — | 0.60 (0.46 to 0.71) |
| collection levels (fires, bequests) a game | — | 93 (3.9, 7.1) |
| systems published; came into fashion, fell out of favor, returned | — | 25.7; 17.6, 7.0, 1.4 |
| commission seats a game | — | 14.8 |
| doctorates at the Technische Hochschulen (from 1899) | — | 31 |
| attacks a game (refutations) | 66 (101) | 126 (166) |
| schools (cadets) | 176 (57) | 227 (83) |
| appointment prompts a game | 163 | 186 |
| decisions/term, median (p90) | 2.50 (4.08) | 2.42 (4.00) |
| founder's doctorates (where the founder lived to 1835) | 18.7 (20.6) | 12.6 (21.2) |
| player published (played characters) | 10.8 (38.8) | 8.0 (37.0) |
| home-field lineage share | 0.26 | 0.31 |
| squeeze | 0.06 | 0.10 |

- **Chairs:** every discipline keeps a share; none empties out. The emptiest holds 0.6 of its starting share (usually a
  starting field whose posts the new ones took in growth). Dominance by genealogy did not return (0.31).
- **Every mechanic is used:** collections grow to about five levels a university with naturalists and burn now and
  then; systems rise and fall (a return is rare, as it should be); fifteen commission seats a game; the THs train
  doctors once they may.
- **Doubt doubled with the new fields:** philosophy and political economy are read harder, and there is more to read.
  The attack rate per field and decade stays near D3's.
- **The founder's numbers fell for the reason above**; conditioned on the founder's surviving to 1835 they are unchanged.
- **Headless time:** a career_arc game takes about 156 s against about 100 s in D5 (1.56× for two discipline pairs,
  within the target of 1.3× a pair). The first version, with 63 new chairs and unscaled chair growth, took 236 s.

## D7 decisions (campaigns and the German-speaking world)

- **A campaign is content** (`content/campaigns.yaml`, `systems/campaigns.py`): years, the states it reaches, phases
  (years, intensity, a measure, optionally the positions it reaches), the currents it heats, its targets, its exits
  (refuge universities in order) and the events written for it elsewhere. Rules it applies beyond its measures stay
  where they were: appointment preferences in rules.yaml (Parität), ministry favor in world.yaml.
- **Exposure** is a sum: a base, ideology, positions on the campaign's currents (a sign says which pole exposes),
  standing with public factions, traits, visible acts (marks such as `sided_liberal_1848`) and work in a program
  (socialists of the chair), times 1 + 0.5 × prestige/200 (the prominent are watched). Religion and origin are gates.
  It is never shown.
- **The ladder:** a yearly chance of 0.12 × intensity × exposure of a step, and 2.5× that once someone is in the file.
  Steps: a warning, an investigation (15 stress), then the phase's measure: nothing worse (`warning_only`), an
  undertaking (`oath`; NPCs comply 70%, less if courageous, combative, stubborn or convinced), or removal
  (`dismissal`; the faculty saves half). Those who would lose their post leave for a refuge 35% of the time if one will
  have them. Each campaign pursues each character once.
- **The player meets it through events** (hook `campaign`, data: campaign, stage, relation), so every choice is data.
  The verbs are institutional: keep to your subject, go on, look abroad; answer for yourself, give names (a ledger
  act), refuse, resign; sign (an omission), refuse, leave; petition, leave, accept. The Kulturkampf has its own
  declaration (12, D7.3): declare for the state, join the Old Catholics, refuse the state, move to Bavaria, Austria or
  Switzerland, keep quiet. A Jewish scholar meets the antisemitism dispute as a pamphlet and a candidacy set aside,
  never as abusive text.
- **Everyone is touched:** when a student, colleague, friend or member of the player's school is investigated,
  dismissed or driven out, the player hears of it (at most two a year) and is asked: sign a statement, speak for
  them, shelter them, write abroad for them, or stay silent (a ledger omission naming them).
- **The eight campaigns:** the demagogue persecution (1819–28), Vormärz censorship (1830–47; the Göttingen Seven
  linked), the Hermes and Cologne affairs (1835–41, Catholics in Prussia), the reaction after 1848 (1849–58; the
  1849 events linked), the constitutional conflict (1862–66, warnings only), the Kulturkampf (1871–87, six phases),
  the Socialist law (1878–90, warnings; the lex Arons 1898–1900, Privatdozenten only) and the Berlin antisemitism
  dispute (1879–81, linked). The single Kulturkampf event of M5 is gone; phase news replaces it.
- **Parität** is a penalty rule for Catholics in Prussian appointments (8 to 1870, 15 to 1890, 10 after; standing
  points). Rules can now be scoped to states (`polities`). The Görres Society (1876) appears in the phase news and
  Fribourg (1889) as news; neither is an institution in the game.
- **The German-speaking world:** Zurich (1833), Basel, Vienna, Prague and Pest, each small (four to six chairs) and
  growing at 0.3× (`chair_growth`), so they stay in the background tier.
  - **Rule sets** are polity fields: generosity and ministry activism as before, plus a bloc (German states, Swiss,
    Austria, Hungary), refuge and hires-foreigners flags. Confession is a rule (`habsburg_confession`: Protestants and
    Jews called rarely in Austria, less so after 1848 and 1867). Language is a university field by year; name groups
    say which languages a scholar can teach in (Czech and Hungarian groups added; both teach in German too).
  - **Calls across blocs** are gated by language, cost 4 standing points with the faculty (not in Zurich or Basel,
    which hire foreigners because they must), and are accepted 0.6× as often.
  - **Vienna, Prague and Pest** start under a Vormärz polity (stingy, interventionist) and move to the reformed
    Austrian polity in 1849 (the Thun-Hohenstein event, `set_polity`); Pest answers to Hungary from 1867. Pest teaches
    in Hungarian from 1844. Prague splits in 1882: a Czech university is founded from it and its Czech scholars go
    over (`split_from`, `takes_origin`); a Czech player chooses.
  - **Women:** Zurich admits them to matriculate from 1864, Basel 1890, Hungary 1895, Austria 1897.
  - **Refuge:** a move takes an empty chair in the field, or a new extraordinary professorship, and costs 15% of
    prestige and 12 stress. Dorpat, Graz, Innsbruck, Czernowitz and Bern are left for later, as the spec says.
- **Not built:** Censorship as a separate mechanic (it is the campaigns' warnings); exam requirements; the Polytechnic
  at Zurich (1855; the THs cover the type); appointment by faculty list against ministry beyond ministry activism;
  national conflict at Prague beyond the split, its news and the heat on the national current.
- **Chair growth is measured within a bloc:** a university's standing and funding are compared with the mean of its
  own bloc's universities. Against all of them, the small universities abroad pulled the mean down and flattered the
  German ones into growing faster.
- **Jena, Königsberg, Munich and Bonn** all exist since M10 (the check D7.4 asks for).
- **Tests made robust where the new places shifted the shared random stream:** a doctorate that must not leave the
  universities (test_students), a result that must be in print now (test_d3_doubt), a school member who must be a
  descendant, since a revival can bring outsiders into a school (test_d4_schools).

### D7 read (12 games, career_arc; d6a is the D6 read)

| | D6 | D7 |
|---|---|---|
| steps taken per academic-year in scope | — | 0.02 |
| warnings, investigations a game | — | 263, 128 |
| dismissals a game (undertakings given) | — | 16.1 (4.7) |
| moves to a refuge a game (in the 1830s–50s) | — | 8.3 (4.9) |
| Catholic academics in Prussia, 1871–78: steps per academic-year | — | 0.15 |
| campaign events for the player a game | — | 17 |
| full professors abroad at the end | — | 43 |
| ordinarii at the end: natural history, philosophy, political economy, engineering | 21.5, 21.3, 15.8, 14.5 | 27.3, 31.5, 16.1, 18.9 |
| appointment prompts a game | 186 | 178 |
| decisions/term, median (p90) | 2.42 (4.00) | 2.58 (4.50) |
| founder's doctorates | 12.6 | 14.4 |
| player published (played characters) | 8.0 (37.0) | 9.1 (36.5) |
| home-field lineage share | 0.31 | 0.29 |
| squeeze | 0.10 | 0.10 |

- **A minority is touched:** two academic-years in a hundred in scope see a step; most of those are warnings that go
  no further. Catholics in Prussia during the acute Kulturkampf see one about every seven years each: visible, not
  universal.
- **Dismissals and refuge at plausible rates:** sixteen dismissals a game over about five decades in which campaigns
  can dismiss, three a decade; about five moves to Switzerland or Basel in the 1830s–50s, between one and two a
  decade.
- **The squeeze holds** (0.10). Decisions rise a little (median 2.58, p90 4.5): seventeen campaign events a game, and
  the friends and students whose troubles reach the player.
- **The new universities stay small:** 43 full professors abroad at the end (the ordinarii counts above include
  them).
- **Headless time:** a career_arc game takes about 192 s against about 156 s in D6 (1.23×, within the target of 1.3×);
  the 12-game read takes the same wall time as D6's (391 s). The first version, with unchecked chair growth abroad,
  took 213 s.

## Calls: better posts only, and one a term (playtest note after D7)

- **The bug:** a full professor was a candidate for a chair elsewhere if that department was 1.25× as strong as
  *their own university's department in the chair's field*. Across fields that compared the wrong things: a
  physicist at the best physics department was "called up" to a middling chemistry chair wherever their own
  university's chemistry was weaker still. In one 40-year game 247 of 681 full professors' moves went to a weaker
  department, every one of them across fields.
- **Now a post is judged against the one held** (`appointments.better_post`): a higher rank is always a step up (an
  extraordinarius takes a full chair anywhere); at the same rank, the new department must be 1.25× as strong as the
  holder's present department *in their own field*.
- **A move that is no step up needs a reason the game models** (`reason_to_leave`): a rival among the full
  professors of one's university (and then only to a department at least 0.6× as strong: one escapes a colleague,
  not into exile), or a campaign that has one in its file where one is and doesn't reach the new place. Such calls
  are accepted 35% of the time (better ones 60%). Money offered to move is not modelled, so it is no reason.
- **One post a term.** The term's vacancies offer their posts in order of preference; a candidate holds the best
  offer so far (rank, then the department's standing) and turns the others down, and a vacancy turned down offers to
  its next candidate (deferred acceptance). The player's calls come together in one decision, best first: accept
  one (the others are declined) or decline them all.
- **The sim's player** accepts a call only if it is a step up.
- **Read (12 games, career_arc; d7b before):** weaker moves by full professors fell to about 12% of their moves, all
  to a department at least 0.6× as strong or driven by a campaign. Moves overall fell by more than half, and with
  them the chains of vacancies: appointment prompts 178 → 74 a game, decisions per term 2.58 → 1.83 (p90 4.50 →
  4.08), back where they were before D5 and inside the cap. The founder's doctorates rose 14.4 → 20.0 (professors
  stay and keep their students); squeeze 0.10 → 0.14; dismissals and refuge moves unchanged.

## When consequences take effect (audit after the game-over prompt)

A recruiting round opened in a game's last term stayed on screen over the Reckoning: the game refuses every command
once it is over, so the choice could never be answered. That fix (an ended game clears its open choices) led to an
audit of the timing of events and other choices. Choices are made *between* terms, after the date has moved on;
events fire at the end of a term; hooks are raised in the middle of one. What was wrong, and the rule now:

- **Durations count terms of work** (`GameState.work_index`, `until(n)`). A temporary stat change, a claim on the
  player's months, a paper in press, a Streit, a fieldwork term, the next step of a chain: each counted from "today",
  so one begun by the player's answer (between terms) lasted a term longer, or came a term later, than the same
  thing begun by an event. Now the first term of anything is the first term whose work is still to come.
- **One post a term, for everyone and by every road.** `last_appointed` records the round each person took a post.
  The ministry cannot place the faculty's passed-over choice if they were placed elsewhere that term (the faculty
  chooses again); when the player takes one post, their other offers that term (calls, the ministry's own offer)
  are turned down.
- **People who die mid-term.** Hooks raised before the term's deaths no longer fire events about the dead (except the
  death hook itself). At the end of each term a choice about someone who has died since is dropped, and an option
  naming someone dead (a candidate, a nominee) is locked.
- **Held-over choices** come back only if they still make sense: the same player (not a predecessor), their people
  alive, the event's conditions still met; what can be afforded is brought up to date.
- **Your own life is never settled for you.** The ministry naming you to a chair, your result refuted, a priority
  dispute over your work, your university splitting: these skip the "ask me less" gate (`gate: false`).
- **Retiring waits** until the choices in front of the player are answered (otherwise the heir could answer the old
  professor's calls).
- **Read (12 games, career_arc, against the calls fix):** within noise. Decisions per term 1.83 → 1.50 (p90 4.08 →
  4.33), appointment prompts 74 → 69, founder's doctorates 20.0 → 19.9, dismissals 15.0 → 13.8.

## Starts for the D6 fields

- **Three more bookmarks**, each where its field's own mechanic is at work: a philosopher in Berlin (1818: systems
  and their reception, a year before the demagogue persecution), a zoologist at Jena (1865: a collection to build,
  species still an open question) and a political economist at Strasbourg (1872: the university opens that year;
  commissions, the social question). A fourth, earlier: a naturalist at Heidelberg in 1810 (no pre-run; no university
  has a collection yet, and most of the field's named problems are open). Nine starts in all, in order of year.
- **Descriptions must hold in the simulated world, not only in history.** A later start's world is played up to its
  year, so a named discovery may not have been made: in Jena's world the origin of species is still open in 1865,
  and first on the founder's list. The texts name questions and places, not results.
- **No medicine or law start:** neither is a discipline yet (see D6). Physiology is the nearest thing to medicine;
  it emerges between 1840 and 1860.

## Priority disputes: the two closest only (playtest note)

- **At most two people dispute priority over one finding** (`near_tie_max` in `balance.yaml`): of those at 80% or more
  when it is printed, the two closest to finishing. The cap covers the whole near-tie: the event, the lost friendship
  and the chronicle line. Anyone further back loses the work, as before, and bears no grudge.
- **The player is counted like anyone else.** Third in line, you are told how far you had got, but have no claim to press.
- **Finished results that were held or in press** are not counted: they are scooped, which has its own consequences.

## Coming home, errors found in time, and NPC expeditions (playtest note)

- **Finished work brings the party home at the end of that term**, before the next one is paid for; what to do with the
  result is decided at home. Before, the lead stayed (and paid) until the finding was in print.
- **Events on the way only happen to someone still out there** after the term: not in the term they come home. So a stay
  of a single term has none. A choice from the field left open when the stay ends for another reason is dropped; the
  player can't come home to get out of one.
- **The error is found before the work counts as done** (`found_error`, its own prompt): before credit, publication, the
  next problem and the way home. Going back keeps two thirds of the progress, the team, and the place in the field
  (another term is paid for, or it's home if the money isn't there). Letting it stand goes on to credit and publication;
  publishing it still goes on the ledger.
- **NPCs pay by the term and stay until they are done**, like the player. They set out only with money for the terms they
  expect to need x 1.25, plus a reserve by kind (`fieldwork.yaml`: `npc_margin`, `npc_reserve`), and not if it would take
  over three times the usual stay. Home early, they take up other work and go back after at least a year, once they have
  saved enough for what is left.
- **What was wrong before:** NPCs went for the trip's usual length whatever they needed, and came home still set on a
  problem that only moves in the field, for good. Six games to 1860 (career_arc): 98% of trips ended unfinished, and
  10,000 to 16,000 scholar-terms a game were spent stuck at home.
- **Read after** (five of those games to 1860, and one to 1914): 14 to 28 trips a game to 1860 instead of 300 to 450, none
  unfinished, nobody stuck; 8 to 10 field problems solved instead of 1 to 3; findings up 4 to 11%. To 1914: 42 trips, 21 of
  29 field problems solved. Nearly half the trips end because someone else answers the question first. The livelier
  world has about 9% more people by 1872, and playing it up to a later start takes about 13% longer.

## News in time, and what travel opens (playtest note)

- **News of a question comes when it can be taken up.** What the player learns from a publication, an event's choice or a
  letter during their turn is told right after it (`awareness.flush_notice` runs after every command as well as at the end
  of a term), before the choice of a problem, which is drawn up again with the new questions in it. A question that isn't
  possible yet (too early, or resting on work still to come) is told when it becomes possible, not before.
- **Questions heard of in the last two years** are always offered in the choose-a-problem dialog, however they rank.
- **Travel opens questions.** What turns up in the field is no longer another minor problem (which nobody was told of). It is
  one of the place's own questions (`finds` in `fieldwork.yaml`, once a game each), often in another program or discipline,
  or an open question the traveller hadn't met, of the program they came for or to be worked on there. A place whose
  questions are used up yields nothing more by itself. Importance about 3 (minor problems: 1). The whole party learns of it.
- **Good luck brings questions:** the uncatalogued manuscript, the local scholar and the unexpected find each open one, and
  a windfall that comes with the work nearly done opens one instead of adding progress that would be wasted.
- **Trips by others of the lineage** are told in the chronicle, with the traveller's name, not in a notice that reads as if
  it happened to the player.
- **Read after:** a trip turns up about one question every two or three terms (40 player trips, four places), none told late.
  Findings to 1860 as before (three games: 1,853 on average against 1,856).
