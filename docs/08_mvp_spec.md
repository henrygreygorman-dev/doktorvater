# 08 — MVP specification

The goal of the MVP is to find out whether the core loop is fun: **allocate a scholar's limited time, produce findings of uncertain worth, take on and shape students with hidden talents, and hand the dynasty to an heir.** Everything else is secondary. All numbers here are first guesses; tune them with the headless simulator.

## Scope

### In
- **Time:** 1810 to 1914 (~312 terms), or until the lineage goes extinct.
- **Place:** German states only. Five universities: Göttingen (start), Berlin, Heidelberg, Leipzig, one small provincial university (e.g. Marburg or Giessen).
- **Disciplines:** Mathematics, Physics, Chemistry, Philology. (Philosophy optional.)
- **Characters:** core stats, backgrounds (a subset), registered religion, sex, ideology + conviction, Rationalist–Romantic slider, 2–3 personality traits, aging.
- **Research:** problems, findings with hidden soundness and importance, dependencies, programs, confidence estimates, testing via building-on and replication.
- **Lineage:** advising, affinity, heir selection, chairs, prestige vs. contribution, end-of-game genealogy reveal.
- **Relationships:** friend/rival scores between characters, formed through events and outcomes.
- **Events:** ~15 hand-authored events (Göttingen Seven, 1848, 1866, Mensur, ministry-imposed candidate, priority dispute, etc.).
- **UI:** minimal. Text panels and lists; no art.

### Out (later milestones)
- Other countries, America, emigration and cadet lines.
- WWI service, war research, 1933 and after.
- Paradigm shifts (stubbed: anomaly counters accumulate but no shift mechanic until M7).
- Conferences, grant committees, textbooks and founding a journal (offices beyond M8).
- Conditions (illness, neurotype), sexuality exposure.
- Commercialization and industry.
- Discipline splitting.

## Recommended tech

- **Python 3.12**, managed with `uv` (`uv sync`, `uv run pytest`). Engine as a pure library (`doktorvater/engine/`), content as YAML (`doktorvater/content/`), UI as a separate package.
- **UI:** start with **Textual** (terminal UI) for speed; keep the UI layer thin so it can be swapped for a web front end later.
- **RNG:** one `random.Random(seed)` stored in game state; never use the global RNG.
- **Saves:** JSON via dataclasses or pydantic.
- **Tests:** pytest. Determinism test: same seed + same choices = identical state after N terms.
- **Headless runner:** `python -m doktorvater.sim --games 1000 --policy <name>` outputs CSV of per-game summary stats.

## Data model (sketch)

```text
GameState
  date: (year, term)            # term in {0: winter teaching, 1: summer teaching, 2: vacation}
  rng_state
  player_character_id
  lineage_root_id
  characters: {id: Character}
  universities: {id: University}
  disciplines: {id: Discipline}
  programs: {id: ResearchProgram}
  problems: {id: Problem}
  findings: {id: Finding}
  relationships: {(id_a, id_b): Relationship}
  event_flags: set[str]
  log: list[LogEntry]           # narrative history, used for the end screen

Character
  id, name, birth_year, death_year?, sex, registered_religion, background
  university_id?, position: student | privatdozent | extraordinarius | ordinarius | emeritus | none
  discipline_id, current_problem_id?
  stats_true: {insight, rigor, breadth, erudition, sitzfleisch, forbearance, charm, inspiration, respectability}
  stats_estimate: {insight: (mean, sd), rigor: (mean, sd)}   # what the player sees for hidden stats
  traits: [trait_id], hidden_traits: [trait_id]
  ideology, conviction, romantic_axis  # romantic_axis in [-1 rationalist, +1 romantic]
  advisor_ids: [id]              # 1 or 2 (co-advising)
  affinity_to_advisor: float     # 0..100
  prestige: float
  allocation: {action_type: fraction}   # standing budget
  money: float                   # personal funds (aristocrats have a lot)

University
  id, name, state, prestige_by_discipline: {disc: float}
  funding: float, equipment_by_discipline: {disc: float}
  chairs: [{discipline, holder_id?}]
  catchment: {religion/background weights}

Discipline
  id, name, stat_weights: {insight, erudition, rigor}   # e.g. math 0.6/0.1/0.3, philology 0.2/0.6/0.2
  experimental: bool

ResearchProgram
  id, name, discipline_ids, paradigm_id, originator_ids
  milestones: [{n_findings, reward}]
  anomaly_pressure: float        # hidden; stub in MVP

Problem
  id, program_id, discipline_id, difficulty, importance_true, importance_estimate
  depends_on: [finding_id]       # findings that must exist before this can be attempted
  progress: {character_id: float}
  is_anomaly: bool

Finding
  id, problem_id, program_id, type: result | method | instrument | corpus
  authors: [{character_id, credit_share}]
  published_term, held: bool
  sound_true: bool
  importance_true: float
  confidence_logodds: float      # player-visible confidence = sigmoid(this)
  importance_estimate: float
  depends_on: [finding_id]

Relationship
  friendship: float (-100..100)  # negative = rivalry
  history: [str]
```

## Stats

- Scale 0–20; generated adults mostly 6–14; `normal(10, 3)` clipped, plus background modifiers.
- Insight and Rigor are hidden for everyone except the current player character; the player sees `(mean, sd)` estimates.

### Aging (per year)
- Insight: +0.2/yr until 30, flat to 40, −0.15/yr after 40.
- Rigor: +0.2/yr until 45, flat after.
- Erudition: grows from work (below), no decay except paradigm shifts.
- Sitzfleisch: flat until 55, −0.2/yr after.
- Forbearance: −0.1/yr after 35.
- Mortality: simple age-based hazard (e.g. 1% per year at 40, doubling every ~8 years), plus events.

## Action budget

```text
work_months_per_term = 2 + 0.2 * sitzfleisch          # 0 -> 2, 10 -> 4, 20 -> 6
scutwork_cost_multiplier = 1.5 - 0.05 * forbearance   # 0 -> 1.5x, 10 -> 1.0x, 20 -> 0.5x
```

Obligations are deducted first:
- Ordinarius: 1.0 month teaching per teaching term (scutwork).
- Extraordinarius / Privatdozent: 0.5 month.
- Vacation term: no teaching.

The remainder is split by the character's standing **allocation** across:

| Action | Kind | Notes |
|---|---|---|
| Research | interesting | Progress on current problem |
| Advise | interesting | Split among students |
| Lecture (extra) | scutwork | Raises university and personal prestige; Inspiration matters |
| Fundraise | scutwork | Money for equipment / student support |
| Cultivate | scutwork (Charm-boosted) | Builds favor with ministry and colleagues |
| Administration | scutwork | Raises influence over appointments |

**Slippage:** each term, a character with low Forbearance moves some of their scutwork allocation into research: `slip = max(0, (10 - forbearance) * 0.03)` fraction of scutwork months.

## Research resolution

Each term, for each character researching:

```text
effective_skill = sum(stat_weights[disc][s] * stat[s] for s in insight, erudition, rigor)
if problem.discipline != character.discipline:
    effective_skill *= 0.5 + 0.025 * breadth          # breadth 20 -> no penalty
equipment_mult = 1 + 0.05 * university.equipment[disc] if discipline.experimental else 1
inspiration_mult = 1 + 0.02 * advisor.inspiration (if advisor alive and same university)
progress += months_on_research * effective_skill * equipment_mult * inspiration_mult * noise(lognormal, sd=0.3)
erudition += 0.05 * months_on_research
```

When `progress >= difficulty`:

```text
sound_true ~ Bernoulli(sigmoid((rigor - 8) / 2.5))           # rigor 8 -> 50%, 13 -> ~88%
importance_true = problem.importance_true * (0.5 + insight / 20) * lognormal(sd=0.4)
confidence_logodds initial = (apparent_rigor - 8) / 2.5 + 0.1 * log(1 + author_prestige)
importance_estimate = importance_true * lognormal(sd=0.6)    # noisy at first
```

The player chooses: **publish now** or **hold** (each term held: `importance_true *= 1.03`, at the risk of being scooped; see below).

### Shared problems and scooping
Problems are shared objects in one discovery tree that everyone (player lineage and NPCs alike) works within. `Problem.progress` holds every character's progress on it. Scooping is not a dice roll: whoever reaches the problem's difficulty and **publishes** first takes priority. Someone who started earlier or works faster can simply beat you, and a held finding is lost if another character publishes on the same problem first.
- **One completion per problem per term.** Characters' research is resolved in a shuffled order each term. The first to complete a problem that term gets it; anyone else who would also have finished is held just short (99.9%). So the player always decides publish-or-hold before a rival can act, but a rival who finished first and holds can still publish ahead of you next term.
- Problems have `requires` (problems that must be closed by a published finding first) and an optional `earliest_year` (instruments, the zeitgeist). Problems that aren't yet conceivable are hidden from the player.
- When a finding is published on a problem, the problem is closed. Other characters' progress on it is lost; anyone at ≥ 80% of the difficulty is in a **near-tie** and can trigger a priority dispute (event, M5), but only the two closest to finishing (`near_tie_max`).
- The player sees who else is known to be working on a problem, with a noisy estimate of how far along they are (correspondence and rumor), never the true value. This includes problems on which the player holds a finding, so holding is an informed bet.
- **Planned (M4, with friendships): correspondence drives what you hear.** Today every rival is heard about, with fixed noise. Instead, the months spent on correspondence (part of Cultivate, or its own action; see 09) should set (1) the chance each rival on a problem is known at all and (2) the noise on their estimated progress. Friends at other universities add information; rivals reduce it. Unknown rivals are exactly the ones who scoop you by surprise.

**Rushing:** a character can publish at 80% progress with a −1.5 Rigor penalty on the soundness roll.

### Problem generation
- Each program has a template list of problems (hand-authored for the MVP: ~6 programs × ~8–12 problems), with difficulty, importance and dependencies.
- Plus procedurally generated minor problems so there is always work.
- A problem can't be attempted until its `depends_on` findings exist.

### Testing and confidence
- **Building on:** when a new finding depends on finding F, update F's confidence: if F is sound, `+0.5` log-odds. If F is unsound, the new finding fails with probability 0.6 (it's wasted work and the failure is "unexplained"): subtract `0.4` log-odds from **every** finding in its dependency set, not just F.
- **Replication action:** costs 2–4 months; if F is sound, `+1.5`; if unsound, `−2.5` (with probability tied to replicator's Rigor; a sloppy replicator can get it wrong).
- **Importance estimate** drifts toward true value as more findings depend on it: `estimate += 0.2 * (true − estimate)` per dependent finding, plus a slow posterity drift each decade.
- **Unsound findings** below 10% confidence are considered refuted: authors lose prestige; dependent findings drop.

**M3 as built:**
- **When building-on is checked:** at the moment someone's progress completes a problem whose `requires` were solved, so the person doing the new work is the one who hits the failure. Their progress falls back to half the difficulty; the player gets a notice naming what the work rested on, without saying which one is wrong.
- **Replication is a research activity.** Start it from the Literature tab. It takes 2–4 research-months before anything else, and the duration is drawn when it starts. The replicator gets the right answer with the same probability Rigor gives for soundness, so a careless replicator can "confirm" an error or "fail" a sound result. Replicating earns 2 × importance in prestige; a failed replication costs the authors' friendship (−10).
- **NPC replications:** each term, 1% of NPC Privatdozenten and professors start one in their own discipline, weighted by importance, ×5 for authors they dislike (friendship ≤ −20).
- **Refutation (confidence < 10%):**
  - The authors lose the prestige the publication earned them.
  - Whoever pushed it over the edge gains 5 × importance in prestige and −30 friendship with the authors.
  - The problem **reopens** (problems resting on it close to newcomers until it's solved again).
  - Every finding resting on it loses 1.0 log-odds, which can cascade.
  - A refutation is a public verdict and can be wrong.
- **Posterity:** at the end of each decade (1820, 1830, …), every published importance estimate moves 10% toward the truth.
- **Contribution:** the estimated contribution shown during play is importance estimate × confidence × credit, and zero once refuted. The true value, revealed only at the end, is credit × true importance, with unsound work counting −0.5.
- **The reckoning:** the end screen (Reckoning tab, opened automatically when the game ends) lists each lineage member's believed and real contribution, sound work that was wrongly refuted, errors still believed, and the lineage's own errors.
## Economy

- **Currency:** marks (ℳ), used for the whole period at one constant price level. This is an abstraction: the mark only arrived in 1873 (1 Taler = 3 ℳ, 1 Gulden ≈ 1.71 ℳ).
- **Figures are historically informed and approximate**, kept in `content/economy.yaml` with sources noted there. Anchors: an 1807 Göttingen chair of about 1,000 Taler (≈ 3,000 ℳ); Prussian ordinarius salaries of about 4,000–7,000 ℳ around 1900, plus lecture fees (*Kolleggeld*); student living costs of about 800–1,200 ℳ a year; Privatdozenten living on fees and family money.
- **Household need rises with life stage.** Each character must cover a yearly need set by position (student < Privatdozent < Extraordinarius < Ordinarius) plus a family component that ramps in from the late 20s to 40. Income comes from salary, lecture fees, private means (backgrounds) and fundraising. What happens when money runs short is decided in M1.
- **Costs:** stipends for students without means, equipment levels (rising cost per level, plus upkeep), university budgets.
- **Favor and influence are mana.** They have no historical unit; their values are set by balance testing.
- **In debt** (money below zero), worry costs a fraction of work-months (`balance.money.debt_work_penalty`). NPCs in debt shift time to lecturing and fundraising. (M1 choice; see 09.)

### Careers outside appointments
- NPC ordinarii past `npc.retirement_age` retire with some chance each year and become emeriti.
- Privatdozenten (not the player) who wait more than `careers.pd_attrition_after_years` for a chair leave academia with some chance each year.

### Chair growth
- The university system grows. At each year end, every university may found a new chair in each discipline (up to 4 per discipline). The yearly chance is `chair_growth_base × reputation_factor × √prestige_factor × √funding_factor`:
  - **reputation_factor:** the discipline's public reputation (published importance, decaying 10% a year) relative to the average discipline;
  - **prestige_factor:** the university's prestige in the discipline relative to the average university;
  - **funding_factor:** the university's funding relative to the average.
- So success compounds: a discipline that publishes gets chairs, and the universities already strong in it get most of them. New chairs are filled like any empty chair. Since M4, 60% of them are Extraordinarius posts (`appointments.extraordinarius_share`).
- **Catch-up chairs (M4):** each year, a state whose best university in a discipline has under 60% of the leader's prestige may fund a full chair there. The chance is `catchup_base × generosity × (1 − standing)`, where generosity is a polity value in `world.yaml` (Prussia 1.3, Hesse 0.8).
- **Funding (M4)** grows 0.5% a year × generosity, plus 0.5% per 100 points of the university's average discipline prestige.
- 23 chairs in 1810 become about 55–60 by 1914 in simulated games, about 15 of them catch-up chairs.

### M2 as built
- **Pools:** every vacation term, each university gets 2–6 candidates per discipline (more with university prestige in that discipline). Candidates are 18–23 with lower Rigor, Erudition, Breadth, Inspiration and Respectability than adults. Each shows an exam signal and a letter from a professor there; letters are inflated by +4 a third of the time. The player's estimate starts at the exam.
- **Taking students:** the player picks one at a time (the prompt reopens) up to a capacity by position: Privatdozent 2, Extraordinarius 4, Ordinarius 8. A candidate without family means needs a stipend (600 ℳ/yr, paid by the advisor); you need a year's stipend in hand to take one. NPC ordinarii and extraordinarii pick from what is left next term (15% a year, ±traits, at most 2 students); the rest go elsewhere.
- **Advising:** advise months are split among students by the player's attention weights. Each month: a Bayes update of the player's Insight and Rigor estimates (the player's own students only); Rigor and Breadth +0.15, Charm +0.05, scaled by how much better the advisor is (full at a gap of 5); affinity +2 (±25% for Generous/Possessive, −0.5 if ideologies differ). Under half a month in a term costs −3 affinity.
- **Students** spend 90% of their time on research and choose their own problems unless assigned one. A student's publication also gives the advisor 50% of the author's prestige (25% once the student has graduated, for life), and each generation further up gets half of that, three generations deep. Students take the doctorate after 9 terms with a published finding, and give up after 21 terms without one. Graduates inherit 30% of their advisor's friendships.
- **Succession:** on death, or on retirement (age ≥ 60) if an heir is eligible. The old character becomes emeritus or is dead; the heir becomes the player character.

## Prestige and contribution

```text
on publish:   author.prestige += importance_estimate * credit_share * 10
              university.prestige[disc] += importance_estimate * 2
each term:    prestige *= 0.99   (individual), 0.995 (university)
contribution (true, revealed at end) =
    sum over findings: credit_share * importance_true * (1 if sound else -0.5)
lineage_score = own + 0.75 * students + 0.5 * grandstudents + 0.25 * deeper   (balance.prestige.lineage_weights)
```

During play the player sees **estimated contribution**, computed from `importance_estimate` and confidence, never true values.

## Students and advising

### Recruitment
- Each vacation term, each university generates a pool of 2–6 candidates per discipline, weighted by university prestige in that discipline and its catchment.
- A candidate shows: name, origin, religion, sex, background, a **signal** for Insight and Rigor (`true + normal(0, 4)`) and a recommendation letter (another noisy signal, biased upward with some probability).
- Taking a student costs funding per term if they lack means (most do; aristocrats and Großbürger don't).
- **Exclusion rules (MVP-level):**
  - Women cannot enroll; the player can spend 15 prestige plus a petition (Respectability check) to let one audit. Placement for women is nearly impossible until late in the period, except by special petition.
  - Jewish students can enroll; Jewish candidates face a penalty to placement for chairs (larger at ordinarius level) unless they convert (a decision the *student* makes, influenced by affinity and conviction, with an affinity cost to family relationships, modeled as −Respectability with some networks).
  - These rules are content (YAML), not engine code, so they can vary by state and time.

### Advising
Per month of advising a given student:
- `stat_estimate.sd` for Insight and Rigor shrinks by 10% (to a floor of 1.0).
- Trainable stats increase: Rigor +0.15, Breadth +0.15, Charm +0.05, scaled by `(advisor_stat − student_stat)` clipped at 0, i.e. you can only teach what you're better at.
- Affinity +2, modified by trait compatibility (Generous advisor +, Possessive −) and ideology distance.
- Romantic axis and ideology drift 5% toward advisor's.

Neglect: each term a student gets less than 0.5 months of advising, affinity −3.

### Students progress
- Students work on a problem (chosen by advisor or self, depending on Contented/Ambitious and affinity).
- After ~9–15 terms and at least one finding, the student **graduates** (doctorate) and becomes a Privatdozent at their university or elsewhere. Then they need a chair.

### Chairs and appointments
- When a chair opens (death, retirement, move), the university's faculty scores candidates:
  `score = prestige + 0.5 * respectability + favor_with_faculty + ministry_favor + noise − exclusion penalties`
- The player can lobby (spend prestige or favor) for their candidates.
- Ministry can intervene (event) to impose a candidate.

### M4 as built
- **Chairs have a rank:** ordinarius (a full chair) or extraordinarius. An extraordinary professorship takes only Privatdozenten (and a returning lost student); a full chair also takes Extraordinarii and sitting professors.
- **Vacancies:** at the end of each term every empty chair opens a vacancy. The faculty decides it the next term, so there is a term in which to lobby. Candidates are:
  - everyone eligible in the discipline at that university or in the player's lineage;
  - the six best-known others;
  - sitting ordinarii at a university whose prestige in the field is at most 1/1.25 of this one's (poaching);
  - one generated outsider (Vienna, Zurich, a Gymnasium), created at decision time.
  Candidates over 65 are not considered.
- **The faculty** is the university's full professors (all disciplines). Score:
  `prestige + 0.5·Respectability + 0.15·Σ faculty friendship + 0.05·Σ faculty friendship with the candidate's advisors + lobbying + normal(0, 10)`.
  NPC advisors spend half their favor on their students (×3). The best score is called. A sitting professor called away accepts 60% of the time; otherwise the call goes down the list.
- **Lobbying (player):** if the chair is at your university (and you're a professor there), or you or your lineage are candidates, a dialog lists candidates by estimated standing (everything but others' lobbying and the noise). You can back one with all your favor (×3) and influence (×4). For your lineage you can also lend your name: 10% of your prestige, added 1:1.
- **Calls (player):** when the player is called away, they choose. Accepting moves you; students with affinity ≥ 50 follow; equipment stays. Declining gives +10 prestige and +5 influence, standing in for the counter-offer.
- **Moves:** a professor who leaves takes up to 10% of the old university's prestige in the discipline with them (capped at 5% of their own prestige). Their chair opens a vacancy, so calls chain.

## Relationships as built (M4)
- **Colleagues at one university** drift every year: +2 if their ideologies match, −3 if opposed (`opposes` in `world.yaml`: liberals against conservatives and political Catholics), +0.5 otherwise.
- **Friends at a distance** fade 6% a year, or 1% with a month of correspondence a term.
- **Cultivate** (per month): +3 × Charm/10 with three random colleagues at your university. **Correspondence** (per month): +2 × Charm/10 with two scholars in your discipline elsewhere.
- **Research:** each rival (≤ −20) active in the same program gives +10% progress (up to +30%); each friend (≥ 40) gives +5% (up to +15%).
- **Correspondence and rumors:** colleagues at your own university are always known. Anyone else working on a problem you can see is heard of each term with chance 0.15 + 0.4 × correspondence months (+0.4 for friends). The noise shrinks by √(1 + 1.5 × months), and doubles for rivals. Someone not heard of this term keeps their last (stale) estimate.
- Earlier sources of friendship still apply: priority losses, failed replications, refutations, inheritance at graduation.

## Succession

- When the player character dies or chooses to retire (age ≥ 60), the player picks an heir from the lineage.
- **Eligible:** living descendants (students, students' students) with `affinity_to_advisor >= 40` along the chain to the current character, and age ≥ 20.
- If none: check for any living lineage member with affinity ≥ 20 (the "lost student" rule). Affinity is to their own advisor and is halved for each generation between them and a character the player has played, so a grand-student needs 40 and a great-grand-student 80. If still none: **game over**, show the end screen.
- Retired characters become emeritus and continue as NPCs who can meddle (event triggers).

## NPC behavior (simple)

- Allocation by traits and stats: high Charm → more cultivation; high Forbearance → more admin/fundraising; Ambitious → lobby for chairs; Gregarious → more students.
- Choose problems in their discipline weighted by importance estimate and difficulty relative to their skill.
- Publish immediately unless Perfectionist (hold 1–3 terms).
- Take students at a rate depending on position and traits.

## Relationships (MVP, original sketch)

- Pairwise `friendship` in [−100, 100].
- Changes from: shared university (+small drift for similar ideology, −for opposed), co-authorship (+), priority loss (−20 toward winner), refutation (−30 toward refuter; −5 more if hatchet job), events.
- Effects:
  - Friends at another university: recommendation bonus for your students' appointments; +collaboration progress.
  - Rivals: −score for your candidates on committees they sit on; +10% research progress for each active rival in the same program (they keep you sharp).
- Students inherit 30% of advisor's relationships at graduation.

## Ledger and shattering events (M5)

M5 lays the groundwork for the tone described in 01 ("The experience" and "Moral choices and consequences") and the ledger in 05. Keep it small; the big uses (WWI, WWII) come later.

### Ledger
```text
LedgerEntry
  id, term, character_id         # who it's charged to
  kind: act | knowing_contribution | omission | consequence | accomplishment
  text                           # short, factual, no commentary
  affected_ids: [character_id]   # named people the game knows
  magnitude: float?              # optional count, e.g. people affected
  source_finding_ids: [id]       # for consequences/accomplishments traced through dependencies
  revealed: bool                 # hidden entries come out later (archives, memoirs) or at the end
```
- `GameState.ledger: list[LedgerEntry]`.
- **Events write entries** through their outcome data (YAML), e.g. abstaining in the Göttingen Seven event, accepting a ministry-imposed chair that displaced someone, keeping your head down in the Berlin antisemitism dispute, declining to recommend a qualified Jewish candidate.
- **No netting.** Nothing in the engine combines the ledger with prestige or contribution into one number. The ledger doesn't affect lineage score.
- **Reckoning tab:** add a second column per lineage member: acts and knowing contributions, omissions in smaller type, consequences listed separately. Hidden entries are revealed here.
- Tracing consequences through the dependency graph can wait until there's content that needs it (industrial chemistry, war).

### Shattering events
- An event flag `shattering: true` in YAML: no options; always interrupts auto-advance; the UI shows it with distinct styling.
- Target selection prefers characters the player has invested in: weight by months advised, whether the player chose them, and whether the player has played them.
- Aftermath uses existing mechanics: the student is gone, an advisor's Sitzfleisch drops for a few terms, a vacancy opens.
- MVP candidates: a student killed on the barricades in 1848 (only if the player's lineage has students in a city where the revolution turns violent), a student or friend killed in 1870–71.
- If the player dismisses the screen immediately, record it in the log (and nowhere else).

### M5 as built
- **Events are content.** `content/events.yaml` holds 35 events; the engine (`engine/systems/events.py`) knows nothing about any of them. An event has a trigger (year window, terms, chance per term, `once` / `once_per_target` / `cooldown_years`, or a `hook`), named roles filled by selectors (`player_student`, `lineage`, `invested`, `rival`, `students_of`, `lineage_finding`…) and `where` filters, conditions, effects, and options. The vocabulary is listed at the top of the YAML file; `load_content` rejects unknown effect types and bad role references.
- **Hooks** let systems ask for events: `near_tie` (a priority dispute when a player's near-tie is scooped), `refutation` (the player's result is refuted), `death`, `ministry_imposes` and `vacancy_candidate` (appointments). A hooked appointment waits a term for the player's answer.
- **Everyone chooses.** Options carry `npc_weight` and `npc_mods` (ideology, traits, conviction, origin…). NPCs named by an event's `npcs` group choose by temperament, so a faculty can split in the Göttingen Seven or the antisemitism dispute. Headless policies answer as their own character would (`payload.npc_choice`). At most one random event per term asks the player anything.
- **Temporary effects** are `StatModifier`s that expire after N terms (grief, burnout). `Character.marks` remember sides taken (e.g. `sided_liberal_1848`, read by the 1849 reaction).
- **Ledger.** Events write `LedgerEntry`s through a `ledger` effect, naming the affected where the game knows them. The Reckoning shows a ledger column beside contribution: acts in bold, omissions dim, consequences listed apart. A test checks that ledger entries never move the lineage score.
- **Shattering events:** Berlin, March 1848; Dresden and Baden, 1849; Gravelotte, 1870. Each is chance-gated, weighted by investment (lineage base + months advised + chosen + played + friendship), and needs a fitting victim. The UI shows a black screen with a single Continue. Dismissing it in under `events.looked_away_seconds` (2 s) sends `looked_away`, which writes "You looked away." to the log and nothing else.
- **Exclusion rules are content** (`content/rules.yaml`):
  - **Women may not matriculate** until 1900 in Baden, 1906 in Saxony and 1908 elsewhere. A professor can petition for her to audit (prestige plus a Respectability check).
  - **Women may not habilitate until 1920.** A woman who earns the doctorate leaves the universities, and her work goes on outside. Female candidates appear rarely, from 0.3% of pools in 1810 to 10% by 1914.
  - **Jewish candidates** carry a formal penalty in faculty votes that shrinks over time (80 → 50 → 30 for a chair). Barred lineage candidates can be petitioned for in the lobbying dialog.
- **Prejudice is a trait.** `antisemite` is a hidden-half-the-time trait that skews its holder's Insight estimates, votes and friendships against characters of Jewish origin. The player only ever sees the visible part.
- **Ministries intervene** by polity (`ministry_activism`, `favored_ideologies`). The Althoff era (flag, 1882–1907) doubles it in Prussia. When the player is involved, the imposed or displaced candidate gets an event (accept and take an omission; decline; protest).
- **Ideology moves.**
  - Students adopt their advisor's ideology when close (affinity ≥ 40), or react against an opposed one when estranged (≤ 20).
  - The Romantic–Rationalist axis drifts toward the advisor. Romantics find more important but less sound results.
  - Conviction scales the cost of keeping quiet (a temporary Sitzfleisch loss).

## Turn loop

```text
advance_term(state, player_choices):
    1. fire scheduled and conditional events → may require player decisions (interrupt)
    2. apply player allocation for player character; compute NPC allocations
    3. apply slippage
    4. resolve research progress; produce findings; handle publish/hold decisions (interrupt for player)
    5. resolve advising; update estimates, stats, affinity
    6. resolve testing: building-on updates, replications, refutations
    7. update prestige (gain, decay), university resources, funding
    8. student graduation; recruitment pool (vacation term only); appointments to open chairs
    9. aging (at year end), mortality, retirements
   10. if player character died/retired → succession (interrupt)
   11. append log entries
```

**Interrupts** stop auto-advance: an event needing a choice, a finding to publish or hold, a recruitment pool, a chair opening in your lineage's interest, a death in the lineage, succession.

**Implementation note: decisions between terms.** `advance_term` always runs a whole term. Anything that needs a player choice is stored in `GameState.pending_decisions`, and every pending decision must be resolved (by the UI or a headless policy, through the same command interface) before the next term can advance. Its effects apply when it is resolved. Firing events "at the start of term T+1" is therefore the same as firing them at the end of term T. This keeps the engine free of half-finished terms and makes saves trivial.

**Balance constants** live in `content/balance.yaml`, not in code. The headless runner can override any of them (`--set research.difficulty_scale=40`) so parameters can be swept.

## Minimal UI

Screens (text panels are fine):
1. **Character panel:** current character's stats (true for player character), traits, age, position, prestige, estimated contribution, money.
2. **Allocation panel:** sliders or numeric inputs for the standing budget; shows months available and scutwork cost.
3. **Research panel:** current problem with progress bar; program view listing findings with confidence (%) and importance estimate; dependency list per finding.
4. **Students panel:** each student's estimates (mean ± sd), trainable stats, affinity, problem, terms to graduation.
5. **Recruitment dialog:** candidates with signals; accept/decline.
6. **Event dialog:** text, options (greyed-out options show why they're locked).
7. **Log:** scrolling narrative history.
8. **Lineage tree:** text tree (indentation is fine).
9. **End screen:** lineage tree with estimated vs. true contribution, refuted findings marked, and "credit went to the wrong person" cases highlighted. From M5, a ledger column beside contribution, never combined with it.

Controls: next term, auto-advance until interrupt, save, load.

## Seed content for the MVP

- **Founder:** a math-physics generalist at Göttingen, age ~35 in 1810: high Insight and Rigor, low Forbearance, Perfectionist, Solitary. Mostly Gauss, not exactly Gauss. Fictional name.
- **Programs (~6):** e.g. number theory, celestial mechanics/geodesy, terrestrial magnetism/electromagnetism, analytic chemistry, comparative philology, textual criticism. One of them (electromagnetism) is the hand-authored test cluster from 04.
- **Events (~15):** Göttingen Seven (1837), 1848, Hanover annexation (1866), Franco-Prussian War (1870–71), unification (1871), Berlin antisemitism dispute (1879–80), Mensur (recurring), ministry-imposed candidate, priority dispute, failed replication cascade, rival's student defects, a neglected finding vindicated, industrial sponsor (chemistry only), crisis of faith, prodigy hits a wall, death of a great rival, emeritus meddling.
- **Names:** generated from period-appropriate German (and some Jewish, Polish, Scandinavian, Dutch, Swiss) name lists.

## Milestones

| # | Milestone | Done when |
|---|---|---|
| **M0** | Skeleton | Data model, YAML loading, seeded RNG, JSON save/load, `advance_term` running headless with nothing happening; determinism test passes. |
| **M1** | One scholar | Founder allocates time; research produces findings; publish/hold; prestige; aging and death. Minimal UI shows character, allocation, research, log. |
| **M2** | Students and succession | Recruitment pools with signals; advising; affinity; graduation; heir selection; game over on extinction; lineage tree. |
| **M3** | Truth and posterity | Hidden soundness, confidence log-odds, building-on and replication updates, cascades, estimated vs. true contribution, end screen. |
| **M4** | The institution | Five universities, chairs, appointments, faculty scoring, lobbying, university prestige commons, NPC professors and their lineages, friend/rival scores. |
| **M5** | History | Event system and the ~15 events; ideology, conviction, Rationalist–Romantic drift; exclusion rules as content; ledger entries and the Reckoning's ledger column; shattering events. |
| **M6** ✓ | The workshop | Programs tab and stake; equipment kinds, upkeep and institutes; joint work and credit splits; students as hands; appointments across adjacent fields. |
| **M7** ✓ | Paradigm shifts | Anomaly pressure, crank/too-late timing, adoption campaign across chairs, Erudition discount, winners and losers. |
| **M8** ✓ | Offices | Journals (venues, editors, the editor's desk), academies and prize questions, the Nobel from 1901. |

After M8: other countries, America and cadet lines, conferences and grant committees, conditions, commercialization, WWI, and the 1933 endgame.

**Why this order (decided after M5 play).** Research and advising feel finished; everything else feels thin, and money has nowhere to go. The workshop comes first because paradigm shifts need stakes and equipment to devalue, and offices come after paradigms because journals steer them.

### M6: the workshop (draft)
Goal: make money, students and colleagues pay off in research, and make programs something the player plans around.
- **Problem awareness (first, since the rest builds on it):**
  - `Character.known_problem_ids`.
  - Minor problems in your own discipline are always known; hand-authored problems must be discovered.
  - Each term there's a chance per conceivable, unknown problem to notice it, driven by a new READ allocation row: `p = 1 − exp(−months × rate × skill × field)`.
    - skill is from Insight (weighted toward important problems) and Erudition;
    - field is 1 in your discipline, scaled by Breadth outside it, with a bonus inside programs you've published in.
  - Other sources:
    - authors learn the problems their finding unlocks;
    - advising passes the advisor's known problems to students (most promising first);
    - correspondence and cultivation leak friends' known problems;
    - a small per-term seminar share among same-discipline colleagues at one university;
    - collaborators pool what they know.
  - NPCs follow the same rules with a default reading share.
  - The player sees discoveries as notices. Choose-problem and the Programs tab list only known problems.
- **Programs tab:** each program's problems as a dependency tree, milestones, who is known to be working in it, and the lineage's stake. The choose-problem dialog groups problems by program.
- **Stake:** the lineage's credit-weighted share of a program's published findings. Milestone rewards are paid by stake.
- **Equipment kinds** (`content/equipment.yaml`): id, name, discipline, programs served, multiplier per level, cost per level (rising), upkeep. Problems may have a `min_equipment: {kind: level}`.
  - A university's equipment becomes `{kind: level}`.
  - The player buys levels with money and setup months.
  - Upkeep is due at year end; unpaid levels decay.
  - NPC professors buy too, from their own money and university funding.
- **Institutes:** a petition to the ministry (favor, influence, Respectability check; activism and generosity by polity). Success adds equipment levels, a yearly budget, and 1–3 assistant posts. The posts are salaried places for doctors, which also eases the Privatdozent queue.
- **Joint work:** invite a student or colleague (friendship ≥ 20, or your own student) onto your problem.
  - Progress is shared; the team uses the best Insight and a blended Rigor.
  - The senior author chooses the credit split at publication: generous, by contribution, or self-serving. Each has affinity and prestige consequences.
  - NPC friends in the same program collaborate on their own.
- **Students as hands:** in experimental disciplines, an assigned student's months add to the advisor's progress at an efficiency set by Rigor and equipment. Whether this counts toward the student's doctorate is an open question (09).
- **Adjacent fields:**
  - `disciplines.yaml` gains `adjacency: {other: [[year, value], ...]}`.
  - Candidate fit = max(1 if same discipline, adjacency at the current year, share of credited work in the chair's discipline).
  - The faculty score is multiplied by fit, and candidates under `appointments.min_fit` aren't considered.
  - Accepting a chair changes the character's discipline.
- **Sim targets:** money no longer piles up; experimental lineages need labs to keep pace; adjacency doesn't let one discipline's stars sweep every chair.

### M6 as built
- **Problem awareness** (`engine/systems/awareness.py`). Minor problems in your own field are always known; every other problem has to be found.
  - A new **Reading** row in the allocation; research months with no current problem also count as reading.
  - Discovery chance per term: `1 − exp(−months × read_rate × skill × field)`. Skill weighs Insight (scaled by the problem's true importance) and Erudition. Field is 1 in your discipline, otherwise `off_field × Breadth multiplier × adjacency`, with ×1.5 in programs you've published in.
  - **Other sources:** authors learn the questions their finding opens; advisors pass on their most important questions first; the yearly seminar (same university and field) and friends share at a small rate, scaled by adjacency; an heir takes over the agenda; assigning a problem to a student teaches it; an invitation to collaborate teaches it.
  - NPCs read the same way, once a year. Problems nobody knows are filtered out of `attemptable_by`, so nobody can work on them; the player's view leaves them out entirely.
  - The player's discoveries arrive as one notice a term ("Questions worth working on:").
- **Adjacency** (`disciplines.yaml`, `Content.adjacency(a, b, year)`): mathematics–physics 0.8 (1810) → 0.6 (1870) → 0.4 (1914); physics–chemistry 0.3 → 0.5 (1880) → 0.6; mathematics–chemistry 0.1. Linear between the points, flat outside them; unlisted pairs get 0.05.
- **Programs tab.** One row per program: fields, published count, milestones reached and the next threshold, the lineage's stake and the player's, health, and how many open questions the player knows of. Selecting a program shows its known questions as a dependency tree: solved (green if by the lineage), open, and who is known to be working on each.
  - **Stake** is a group's share of everyone's visible contribution (importance estimate × confidence × credit) in the program. Milestone rewards were already paid by credit-weighted share, so stake pays out through them.
  - **Health** is judged on the last 20 years of published findings: progressive (≥ 35% built on, ≤ 10% refuted), degenerating (≥ 20% refuted, or < 15% built on with six or more results), otherwise steady; "young" or "quiet" with fewer than three. Paradigms (M7) will read it.
  - **Milestones** now count every published finding, minor ones included: 10, 25, 50, 100, 175, 250.
- **Equipment** (`content/equipment.yaml`): seven kinds. Observatory instruments, galvanic apparatus, a magnetic observatory (from 1832), an analytical laboratory, a spectroscope (from 1859), a seminar library, and manuscript collations (from 1840). Each serves named programs: research on them is ×(1 + per_level × (level − the mean level of that kind across universities)), summed over kinds and floored at 0.7. Apparatus is judged against the period's norm, so it separates universities instead of speeding everyone up.
  - Prices rise geometrically (`cost × cost_growth ^ level`), so rich universities pull ahead and poor ones plateau.
  - **Five problems need apparatus** at the researcher's university: stellar parallax (observatory 3), absolute magnetic intensity (magnetic observatory 1), electromagnetic waves (galvanic 4), spectral analysis (spectroscope 1), the Latin inscriptions corpus (collations 2). Problems with missing apparatus are listed greyed out with what's missing.
  - **Universities** put 6% of their funding into an apparatus fund each year. Upkeep comes first, then up to two purchases: the best value for their chairs, preferring kinds that an open problem needs. Unpaid upkeep loses a level half the time.
  - **The player** buys levels out of their own pocket (Equipment… on the Research tab). Apparatus belongs to the university and stays behind when you move.
- **Institutes** (one per discipline, with start years: philology 1810, chemistry 1830, mathematics 1834, physics 1845). Each brings apparatus, a yearly budget toward upkeep, and 1–3 assistant posts.
  - An Ordinarius can petition (Petition for an institute…), at a cost of 20 prestige. The chance is generosity × sigmoid((Respectability + favor/2 + influence/2 − 14) / 2). A refusal blocks a new petition for three years.
  - Ministries also found institutes on their own: yearly chance 1.5% × generosity × standing.
  - The longest-waiting Privatdozenten of the field at that university hold the assistant posts and don't drift out of academia.
- **Collaboration** (`engine/systems/collaboration.py`). A team has a lead; members put their research months into the lead's progress, so a team races as one. `Problem.team_work` records who did how much.
  - The team uses its best Insight, has no off-field penalty if anyone on it is in the problem's field, and its soundness uses Rigor blended from the team's mean and best.
  - **Hands:** setting your own student to your problem makes them your hands. Efficiency 0.8 (experimental fields) or 0.4 (others), × (0.5 + Rigor/20).
  - **Colleagues:** a colleague's work counts at 0.9; anyone at another university works by letter, at half that.
  - **Invitations:** invite a colleague with friendship ≥ 20 from the Colleagues tab. They accept by friendship, field and traits (Gregarious more often, Solitary less), and less often if deep in their own work. A refusal holds for the year. End collaboration releases someone; their work so far still counts.
  - **NPCs invite the player:** once a year, with a 25% chance, a friend (friendship ≥ 20) working in the player's field (or a program the player has published in) asks the player to join their work. Accepting makes the player their hands, with progress on the player's own problem kept. Declining costs a little friendship. The player then learns the split the lead chose.
  - **Credit split:** the lead proposes generous (lead keeps half their share), by contribution, or self-serving (lead takes half of everyone else's). Generosity raises friendship and a student's affinity. Self-serving lowers both, and Vain or Ambitious collaborators hold a grudge. Publishing before choosing means by contribution. NPC leads split by temperament (Generous / Possessive, Vain).
  - **Posterity** uses the true work shares (`Authorship.work_share`), not the byline.
  - **NPC teams:** NPC friends (friendship ≥ 40) in the same program team up (10% a year per pair, half at a distance). NPC professors in experimental fields take each student on as hands with a 25% chance a year.
  - A lead who switches problems releases the team.
- **Appointments across fields.** `fit = 1` in your field, else max(adjacency this year, the share of your credited published work in the chair's field). Candidates need `fit ≥ 0.3`, and the faculty weighs prestige and Respectability by fit. Accepting a chair moves you into its field (the call says so), and you keep knowing the problem you're working on.
- **Headless policies** buy apparatus once a year above a money reserve and petition when the chance is good. school_builder is generous and invites friends; max_research uses students as hands, takes the lion's share, and invites friends. The runner resolves one-option notices without building a view, and asks for views without the Programs tab.

### M7 as built
- **`content/paradigms.yaml`:** nine paradigms, one per program family. Each has disciplines and anomalies (problem ids marked `relieves` or `deepens`). Three are challengers, each naming the paradigm it would replace, a hinge problem, a strain threshold and the apparatus it devalues:
  - field theory against action at a distance (hinge `em_field_theory`, threshold 1.1);
  - type and structure theory against electrochemical dualism (`ch_valence`, 1.0; devalues galvanic apparatus by 1);
  - the Neogrammarians against the older comparative school (`ph_exceptionless`, 1.0).

  Newtonian mechanics has an anomaly that relieves (Uranus, explained by Neptune). Two new anomalies (`em_induction_puzzle`, `ch_substitution`) and three challenger programs (Electrodynamics of Fields, Structural Chemistry, Neogrammarian Linguistics) were added; `em_waves`, `ch_benzene` and `ch_dyestuffs` moved into the challengers' programs. Every problem in a challenger's program rests on its hinge.
- **Strain (hidden, `ParadigmState.strain_true`):** each open anomaly adds 0.4, growing 0.03 a year to 1.0. An anomaly solved the `deepens` way adds 1.0; one solved the `relieves` way adds nothing. Refutations in the paradigm's programs over 20 years add 0.1 each, up to 1.0.
  - The player sees a reading, redrawn each year with noise of sd 0.8 × max(0.15, 1 − (Insight + Rigor)/30). It is shown as words relative to the threshold: quiet, murmurs, strained, in crisis.
- **The foundation:** publishing a hinge opens the challenge, and the lead author is its founder.
  - If the old paradigm's strain is below the threshold, the founder is taken for a crank: −1.5 log-odds of confidence, −3 Respectability for each author, and a stigma on every chair's stance that fades as the strain catches up.
  - NPCs don't pick a premature hinge unless they are Courageous. The player can.
  - If the founding result is refuted before adoption, the challenge collapses and the question reopens.
- **The campaign:** once a year, each ordinarius in the field scores the challenger: −0.8 + 0.7·ln(1 + sound published findings in the new programs) + 0.3·strain − 0.5·own credit in the old programs (capped at 4) + 1.5·own credit in the new ones − 0.04 per year over 40, ± 0.8 toward their advisor's side, + friendship with the founder / 100, ±0.5 for Courageous or Cautious, plus noise of sd 0.6.
  - A score of 1.0 or more converts, and converts stay converted. A score of −0.5 or less resists; anything between waits.
  - A founder who reaches a chair counts as a convert.
  - The player declares their own stand (a decision when the challenge opens, then the Programs tab) if they teach in the field. Only ordinarii count toward adoption.
- **Adoption at half the chairs**, followed by the scramble:
  - open problems of the old programs keep 60% of their importance;
  - the old programs generate no new minor work, and neither does an unfounded challenger;
  - devalued apparatus loses levels at every university;
  - unconverted specialists over 45 in the field lose a quarter of their Erudition.
  - Payoffs: the founding result's importance ×1.5, +80 prestige to the founder (and their Respectability restored if they were a crank), +30 × (1 − the share converted when they converted) to each convert, and −10 prestige to chairs still resisting.
- **The dynasty on top:** when one of the player character's students takes up a hinge before it is founded, the player backs them or turns them away. The player is asked once per hinge.
  - Backing adds 15% of the difficulty to their progress and +10 friendship.
  - Turning them away goes on the ledger (an act), costs 25 friendship, and keeps them off that hinge while the player lives. A quarter of students (half if Courageous) go on anyway, at a further cost in friendship.
- **UI:** a paradigm table on the Programs tab (status, your reading of the strain, chairs converted, your stand), with a detail pane listing every chair's stance and a "Declare your stand…" button. Hinges are marked ★ and anomalies ◆ in the problems table, and the current-problem panel warns about cranks.
- **Headless policies:** each converts once a given share of chairs has (max_research and prodigy_hunter at once, school_builder at 20%, the default at a third, cautious at half). Cautious turns students away from hinges; the others back them.

- **Each run's temper (added after M7, for variance):** when a game starts, every challenger's field draws a hidden temper:
  - the strain it bears before the challenger is taken seriously (the threshold × lognormal, sd 0.35);
  - how hard its chairs resist (normal, sd 0.6, off every chair's stance score);
  - how hard the founding question is (its difficulty × lognormal, sd 0.3).

  The player's strain reading is still worded against the nominal threshold, so a field may look "in crisis" and still take the founder for a crank. Evidence counts a little less (0.55 × ln), stake and age a little more (0.6, 0.05 a year).

### M7: paradigm shifts (draft)
- **`content/paradigms.yaml`:** id, name, disciplines, programs, hinge problems, successor, and what it devalues (equipment kinds; Erudition of old-school specialists).
- **Pressure (hidden):** unresolved anomaly problems, failed building-on and refutations in the paradigm's programs. High-Insight characters perceive a noisy estimate; high-Rigor characters can tell whether it's real.
- **The new foundation** is a hinge problem.
  - It can be attempted early at a crank penalty (low starting confidence, a Respectability hit); normally it opens once pressure passes a threshold.
  - Someone else may get there first.
- **Adoption campaign:** each chair holder in the field resists, waits or converts. They re-decide yearly, from:
  - evidence (sound findings in the new paradigm; from M8, what journals print);
  - their stake in the old programs;
  - age, friendships and lineage loyalty.

  Placed students lean with their teacher's stake, so lineage building pays here.
- **Scramble,** once the new paradigm holds most chairs:
  - old programs degenerate, and their importance estimates fall;
  - the equipment kinds the old paradigm depended on lose levels;
  - old-school specialists over 45 have their Erudition discounted;
  - new problems open.
- **The dynasty on top:** an event when your own student works on the new foundation: back them, or block them.

### M8 as built

- **Content:** `content/journals.yaml` (ten journals, 1799–1887, each with disciplines, a founding year and a starting reputation) and `content/academies.yaml` (Berlin, Göttingen, Munich, Leipzig from 1846, Heidelberg from 1909; seats scaled down; women excluded throughout). Numbers in `balance.yaml` under `offices`.
- **Where a finding appears.** Publishing now *submits*: the paper goes to the field's journals, most reputable first. Each editor (a character) takes it with a chance:
  - log-odds 1.5 + ln(importance / 1) − 1.2 × (reputation − 50) / 50 + 0.4 × ln(1 + lead's prestige / 100) + the editor's friendship with the lead / 100;
  - ± 1 for work in a challenger's programs if the editor converted or resists (−0.3 if waiting);
  - −1 for a founding result that comes too early.

  Turned down, it goes to the next journal; turned down everywhere, it is printed privately (prestige × 0.8, −0.3 log-odds). A field with no journal yet prints in proceedings (no effect). An NPC editor sits on 8% of what they accept for a term (16% for a rival's), and a paper in press can be scooped.
- **Venue effects:** prestige × (0.7 + 0.6 × reputation / 100), belief + 0.3 × (reputation − 50) / 50 log-odds. In a paradigm campaign each sound finding counts 0.5 + reputation / 100 (private 0.6, proceedings 1) toward the evidence.
- **Reputation** rises with each paper printed (0.6 × min(3, importance) × (1 − rep / 100)), falls 3 for each printed finding refuted and 6 for each famous rejection (a paper it turned down that became important and was built on four times, or founded an adopted paradigm; the editor who turned it down loses 1 Respectability). It drifts toward 40 by 5% a year, and the editor's Forbearance moves it 0.1 a year per point from 10.
- **Editorships** fall vacant when an editor dies, turns 75, or leaves the field. The best-placed ordinarius or extraordinarius in the field (prestige, with noise) takes it. If the player is among the two best placed, they are offered it first, and the offer names who gets it otherwise. It costs 1 month a term, as an obligation like teaching. The player can resign from the Offices tab. Editors hear more of who is working on what in their fields.
- **The editor's desk:** a submission to the player's journal surfaces only if notable: from the player's students or grand-students, from a rival, a founding question or an anomaly. At most 3 a term; the rest are accepted routinely. The player's own work goes in unrefereed. For each:
  - **accept:** printed now;
  - **send to a referee:** if unsound, caught with a chance of 5% per point of the player's Rigor; the paper goes back to its author at 70% of the work. Otherwise printed next term, +0.3 log-odds, and the authors are a little annoyed;
  - **turn down:** it goes to the next journal; −10 friendship;
  - **let it lie** for 2 terms: each term, 25% that colleagues notice (−1.5 Respectability, −15 friendship). If the author is scooped meanwhile, it goes on the ledger (an act).
- **Academies:** a vacant seat is filled once a year by the members' standing of candidates: prestige + 4 × Respectability + 0.3 × the members' friendship + 15 locally, minus the members' prejudices (the same bigotry as faculty votes), with noise. One academy per person. Members gain 15 prestige and 1 Respectability. A member who is the player votes (worth 25) when the slate of three includes their school or a rival.
- **Favoritism** (voting, judging or nominating your own school over a candidate whose true work is a quarter better) is recorded for posterity (the Reckoning lists it) and noticed 35% of the time (−1.5 Respectability).
- **Prize questions:** every 6 years each academy with members poses a question: one of the most important open named problems (not a founding question). Everyone in its field learns of it, and NPCs weigh it double. A solution printed before the 4-year deadline wins (prestige 30, the academy's money, by credit). At the deadline, anyone 40% of the way has an essay in; if the player is a member, they judge (with a noisy reading of each essay); otherwise the members pick the best, leaning to friends. The best essay wins half.
- **The Nobel Prize** from 1901, physics and chemistry: ordinarii, emeriti and laureates nominate (by visible work, ×1.5 for friends and students); the player nominates at the end of each year if eligible. Stockholm weighs visible work × (1 + 0.5 × nominations) with noise. The laureate gets 150 prestige, 30,000 marks and 2 Respectability. The living candidate posterity would have chosen (true work 1.5 × the laureate's) is noted and revealed at the Reckoning.
- **UI:** an Offices tab (journals with editor, reputation, papers printed and the editor's leaning; academies; prize questions; Nobel laureates; famous rejections) with "Give up an editorship…". Literature shows each finding's venue; Results shows "in press" and "withdrawn"; problems with an open prize are marked §; the Reckoning lists favors and who was passed over in Stockholm.
- **Headless policies:** everyone accepts editorships except max_research; cautious sends notable papers to referees, the others accept them; school_builder votes, judges and nominates for its school when it can.

### M8: offices (draft)
- **Journals** as content, with NPC editors. Each finding has a venue: prestige and confidence multipliers, possible delays.
- **Editorship,** offered as an event at high prestige:
  - the editor's desk (only submissions involving the lineage, rivals or a paradigm hinge surface);
  - steady months each term;
  - early sight of results;
  - the journal's reputation;
  - influence on paradigm adoption.
- **Academies:** membership by election; prize questions on real open problems; committee votes; favoritism visible to posterity.
- **The Nobel Prize** from 1901, as a yearly event with nominations.
- **Refusing an office** can hand it to a rival.

## Balance testing

The headless runner should support simple policies and report, over many seeds:
- Lineage survival rate to 1914; median generations.
- Distribution of lineage contribution and prestige.
- Correlation between each starting stat and lineage score. **Red flag** if one stat (especially Sitzfleisch or Insight) dominates.
- How often prestige and true contribution disagree (we want meaningful disagreement, not noise).
- Rate of refuted findings; size of cascades.

Example policies:
- `max_research`: all time on research, take no students until forced.
- `school_builder`: heavy advising, many students.
- `cautious`: always publish late, prefer high-Rigor students.
- `prodigy_hunter`: always pick highest Insight signal regardless of cost.

Design targets (initial guesses): no single policy wins more than ~40% of matchups; `max_research` lineages usually die out; `school_builder` produces high prestige and middling contribution; the best runs mix strategies over a career (research early, advising later).
